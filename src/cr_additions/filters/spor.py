"""Spor filter: skip mutations covered by a no-mutate spor anchor."""

import json
import logging
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import TypeGuard

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.work_db import WorkDBLike, apply_mutation_filter

log = logging.getLogger(__name__)

_SPOR_SUBPROCESS_TIMEOUT_SECONDS = 30.0
"""Hard limit on a single ``spor list`` invocation.

Bounds the time the filter waits if spor hangs (lock contention, unexpected
prompt) so the overall filter pass never blocks indefinitely.
"""


@dataclass(frozen=True)
class _AnchorRange:
    """
    A character offset range within a source file covered by a spor anchor.

    ``start`` is inclusive and ``end`` is exclusive, both measured in Unicode
    characters (code points) of the file. Spor reports its ``offset`` values
    as character positions, not byte positions, so all comparisons stay in
    character space to keep non-ASCII source correct.
    """

    start: int
    """Inclusive start character offset."""

    end: int
    """Exclusive end character offset."""


@cache
def _read_file_text(module_path: Path) -> str:
    """Read and cache the decoded text of ``module_path``."""
    return module_path.read_text(encoding="utf-8")


@cache
def _file_line_char_offsets(module_path: Path) -> tuple[int, ...]:
    """
    Return character offsets of the start of each line in ``module_path``.

    Index ``i`` (0-based) gives the character offset of line ``i + 1``.
    Used to convert a ``(line, column)`` mutation position into a character
    offset that can be compared against spor's offsets.
    """
    text = _read_file_text(module_path)
    offsets = [0]
    for index, char in enumerate(text):
        if char == "\n":
            offsets.append(index + 1)
    return tuple(offsets)


def _position_to_char_offset(module_path: Path, line: int, column: int) -> int:
    """
    Convert a 1-based line / 0-based column pair to a character offset.

    Both ``column`` and the returned offset are measured in Unicode characters
    (code points), matching spor's offset convention so the result can be
    compared directly against anchor offsets even for non-ASCII source.
    """
    text = _read_file_text(module_path)
    line_offsets = _file_line_char_offsets(module_path)
    if line - 1 >= len(line_offsets):
        return len(text)
    line_start = line_offsets[line - 1]
    line_end = line_offsets[line] if line < len(line_offsets) else len(text)
    return min(line_start + column, line_end)


def _spor_list_json() -> list[object] | None:
    """
    Invoke ``spor list --json .`` once and return parsed records, or None on error.

    Spor returns every anchor in the repository regardless of the source-file
    argument, so passing ``.`` is the most efficient way to enumerate the
    project: a single subprocess instead of one per Python file.
    """
    try:
        completed = subprocess.run(
            # Reason: spor is a project tool resolved via PATH; a full path
            # would be brittle and wrong here.
            ["spor", "list", "--json", "."],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
            timeout=_SPOR_SUBPROCESS_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        log.warning("spor binary not found on PATH; no anchors applied")
        return None
    except subprocess.TimeoutExpired:
        log.warning(
            "spor list timed out after %s seconds; no anchors applied",
            _SPOR_SUBPROCESS_TIMEOUT_SECONDS,
        )
        return None
    except subprocess.CalledProcessError as error:
        log.info(
            "spor list failed (exit %s): %s",
            error.returncode,
            error.stderr.strip(),
        )
        return None

    try:
        records: object = (
            json.loads(completed.stdout) if completed.stdout.strip() else []
        )
    except json.JSONDecodeError:
        log.warning("Could not parse spor output")
        return None

    if not _is_object_list(records):
        log.warning("Ignoring spor output: spor output is not a list")
        return []
    return records


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    """Return whether ``value`` is a list of JSON-like record objects."""
    return isinstance(value, list)


def _is_string_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    """Return whether ``value`` is a dict whose keys can be queried by name."""
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def _warn_malformed_spor_record(reason: str) -> None:
    """Log that an unusable spor record had an invalid shape."""
    log.warning("Ignoring malformed spor record: %s", reason)


def _anchor_from_record(record: object) -> dict[str, object] | None:
    """Return the anchor object from ``record``, or None when malformed."""
    if not _is_string_object_dict(record):
        _warn_malformed_spor_record("record is not an object")
        return None

    anchor = record.get("anchor")
    if not _is_string_object_dict(anchor):
        _warn_malformed_spor_record("anchor is not an object")
        return None

    return anchor


def _anchor_file_path(anchor: dict[str, object]) -> Path | None:
    """Return the resolved file path declared by ``anchor``, or None when malformed."""
    file_path = anchor.get("file_path")
    if not isinstance(file_path, str):
        _warn_malformed_spor_record("anchor file_path is not a string")
        return None

    return Path(file_path).resolve()


def _anchor_disables_mutation(anchor: dict[str, object]) -> bool | None:
    """Return whether ``anchor`` explicitly disables mutation, or None if malformed."""
    metadata = anchor.get("metadata")
    if not _is_string_object_dict(metadata):
        _warn_malformed_spor_record("anchor metadata is not an object")
        return None

    return metadata.get("mutate") is False


def _anchor_context(anchor: dict[str, object]) -> tuple[int, str] | None:
    """Return the byte offset and topic for ``anchor``, or None when malformed."""
    context = anchor.get("context")
    if not _is_string_object_dict(context):
        _warn_malformed_spor_record("anchor context is not an object")
        return None

    offset = context.get("offset")
    if isinstance(offset, bool) or not isinstance(offset, int):
        _warn_malformed_spor_record("anchor context offset is not an integer")
        return None

    topic = context.get("topic")
    if not isinstance(topic, str):
        _warn_malformed_spor_record("anchor context topic is not a string")
        return None

    return offset, topic


def _anchor_entry_from_record(
    record: object,
) -> tuple[Path, _AnchorRange] | None:
    """
    Extract ``(resolved_file_path, range)`` from a no-mutate spor record.

    Returns None to skip the record when the record is malformed or its
    metadata does not explicitly disable mutation.
    """
    anchor = _anchor_from_record(record)
    if anchor is None:
        return None

    file_path = _anchor_file_path(anchor)
    if file_path is None:
        return None

    disables_mutation = _anchor_disables_mutation(anchor)
    if disables_mutation is not True:
        return None

    context = _anchor_context(anchor)
    if context is None:
        return None

    offset, topic = context
    return file_path, _AnchorRange(start=offset, end=offset + len(topic))


@cache
def _all_no_mutate_anchors() -> dict[Path, tuple[_AnchorRange, ...]]:
    """
    Return every no-mutate spor anchor in the project, indexed by resolved file.

    Invokes ``spor list --json .`` once; if spor exits non-zero or is not on
    PATH, returns an empty map. Cached so the subprocess runs at most once per
    filter session even when many mutations are checked.
    """
    records = _spor_list_json()
    if records is None:
        return {}
    by_file: dict[Path, list[_AnchorRange]] = {}
    for record in records:
        entry = _anchor_entry_from_record(record)
        if entry is None:
            continue
        file_path, anchor_range = entry
        by_file.setdefault(file_path, []).append(anchor_range)
    return {path: tuple(ranges) for path, ranges in by_file.items()}


def _no_mutate_anchors(module_path: Path) -> tuple[_AnchorRange, ...]:
    """Return no-mutate anchors for ``module_path`` from the project listing."""
    return _all_no_mutate_anchors().get(module_path.resolve(), ())


def is_mutation_anchored(
    module_path: Path,
    start_pos: tuple[int, int],
    end_pos: tuple[int, int],
) -> bool:
    """
    Return whether the mutation range is fully inside a no-mutate anchor.

    The mutation is treated as anchored only when its character range is
    completely covered by an anchor; partial overlaps do not qualify.
    """
    anchors = _no_mutate_anchors(module_path)
    if not anchors:
        return False
    start_offset = _position_to_char_offset(module_path, *start_pos)
    end_offset = _position_to_char_offset(module_path, *end_pos)
    return any(
        anchor.start <= start_offset and end_offset <= anchor.end for anchor in anchors
    )


def filter_spor(work_db: WorkDBLike) -> None:
    """Skip mutations covered by a spor anchor with ``{"mutate": false}``."""

    def _predicate(mutation: MutationSpec) -> bool:
        """Return True when the mutation falls inside a no-mutate spor anchor."""
        return is_mutation_anchored(
            Path(mutation.module_path),
            mutation.start_pos,
            mutation.end_pos,
        )

    apply_mutation_filter(work_db, _predicate, "Filtered by spor")
