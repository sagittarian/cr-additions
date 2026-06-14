"""Line-range filter: keep only mutations in user-specified file/line ranges."""

from dataclasses import dataclass
from pathlib import Path

from cr_additions.utils.work_db import (
    WorkDBLike,
    apply_position_filter_without_pragma,
)


@dataclass(frozen=True)
class _SourceLineRange:
    """An inclusive range of source line numbers."""

    start: int
    """First line included in the range (1-based)."""

    end: int
    """Last line included in the range (1-based, inclusive)."""

    def contains(self, line: int) -> bool:
        """Return whether ``line`` falls inside this inclusive range."""
        return self.start <= line <= self.end


@dataclass(frozen=True)
class LineRangeSpec:
    """A set of source line ranges for one Cosmic Ray module path."""

    module_path: str
    """File path as provided by the user (relative or partial)."""

    ranges: tuple[_SourceLineRange, ...]
    """The set of line ranges that should be kept for this file."""

    def matches_path(self, module_path: Path) -> bool:
        """Return whether ``module_path`` is named by this spec (ignoring line)."""
        return _module_path_matches(self.module_path, module_path)

    def matches(self, module_path: Path, line: int) -> bool:
        """Return whether ``module_path`` and ``line`` match this spec."""
        return self.matches_path(module_path) and any(
            line_range.contains(line) for line_range in self.ranges
        )


def _normalize_module_path(module_path: str | Path) -> str:
    """Return a stable, relative-looking module path string for comparison."""
    return Path(module_path).as_posix().removeprefix("./")


def _module_path_matches(spec_path: str, module_path: Path) -> bool:
    """
    Return whether a line-range file spec matches a mutation module path.

    Accepts an exact match or a suffix match at a path-segment boundary so
    that specs like ``foo/bar.py`` match ``src/pkg/foo/bar.py``.
    """
    normalized_spec = _normalize_module_path(spec_path)
    normalized_module = _normalize_module_path(module_path)
    return normalized_spec == normalized_module or normalized_module.endswith(
        f"/{normalized_spec}"
    )


def _parse_source_line_range(raw_range: str) -> _SourceLineRange:
    """Parse one line number or inclusive ``START-END`` range string."""
    if "-" not in raw_range or raw_range.startswith("-"):
        line = int(raw_range)
        if line < 1:
            raise ValueError("line numbers must be positive")
        return _SourceLineRange(start=line, end=line)

    start_text, end_text = raw_range.split("-", 1)
    start = int(start_text)
    end = int(end_text)
    if start < 1 or end < 1:
        raise ValueError("line numbers must be positive")
    if end < start:
        raise ValueError("line range end must be greater than or equal to start")
    return _SourceLineRange(start=start, end=end)


def parse_line_range_spec(raw_spec: str) -> LineRangeSpec:
    """
    Parse a ``FILE:RANGES`` line-range filter argument.

    ``RANGES`` is a comma-separated list of line numbers or inclusive
    ``START-END`` ranges, e.g. ``src/foo.py:1-10,20,30-40``.

    Raises :exc:`ValueError` on malformed input.
    """
    try:
        module_path_text, raw_ranges = raw_spec.rsplit(":", 1)
    except ValueError as error:
        raise ValueError("expected FILE:RANGES") from error

    module_path = module_path_text.strip()
    if not module_path:
        raise ValueError("file path is required")

    range_texts = [t.strip() for t in raw_ranges.split(",")]
    if not range_texts or any(t == "" for t in range_texts):
        raise ValueError("at least one line range is required")

    return LineRangeSpec(
        module_path=module_path,
        ranges=tuple(_parse_source_line_range(t) for t in range_texts),
    )


def is_in_line_range(
    module_path: Path, line: int, specs: tuple[LineRangeSpec, ...]
) -> bool:
    """Return whether a mutation location matches any line-range spec."""
    return any(spec.matches(module_path, line) for spec in specs)


def is_file_in_any_spec(module_path: Path, specs: tuple[LineRangeSpec, ...]) -> bool:
    """Return whether any spec names this module path (ignoring line)."""
    return any(spec.matches_path(module_path) for spec in specs)


def filter_line_ranges(work_db: WorkDBLike, specs: tuple[LineRangeSpec, ...]) -> None:
    """
    Skip mutations that fall outside the line ranges of files they name.

    For a file named by at least one spec, a mutation is kept only when some
    spec covers both its module path and its start line. Mutations in files
    not named by any spec are left untouched (never skipped by this filter).
    """
    apply_position_filter_without_pragma(
        work_db,
        lambda module_path, line, _column: (
            is_file_in_any_spec(module_path, specs)
            and not is_in_line_range(module_path, line, specs)
        ),
        "Filtered by line range (outside include spec)",
    )


__all__ = [
    "LineRangeSpec",
    "_SourceLineRange",
    "_module_path_matches",
    "_normalize_module_path",
    "_parse_source_line_range",
    "filter_line_ranges",
    "is_file_in_any_spec",
    "is_in_line_range",
    "parse_line_range_spec",
]
