"""Shared helpers for marking Cosmic Ray work items as SKIPPED."""

import io
import tokenize
from collections.abc import Callable, Iterable
from functools import cache
from pathlib import Path
from typing import Protocol

from cosmic_ray.work_item import MutationSpec, WorkerOutcome, WorkItem, WorkResult

from cr_additions.utils.spor import is_mutation_in_mutate_true_anchor

_PRAGMA_TEXT = "pragma: mutate"
"""Substring that marks a line as opted out of being filtered."""


class WorkDBLike(Protocol):
    """The subset of the Cosmic Ray WorkDB interface that filters require."""

    @property
    def work_items(self) -> Iterable[WorkItem]:
        """All work items in the database."""
        ...

    def set_result(self, job_id: str, result: WorkResult) -> None:
        """Set the result for a job."""
        ...


FilterApplier = Callable[[WorkDBLike], None]
"""A function that applies a filter to a Cosmic Ray WorkDB."""


@cache
def _pragma_lines(module_path: Path) -> frozenset[int]:
    """
    Return 1-based line numbers that carry a ``# pragma: mutate`` comment.

    Uses Python's tokenizer to distinguish real comments from strings that
    happen to contain the pragma text.  Returns an empty set when the file
    cannot be tokenized.
    """
    try:
        source = module_path.read_bytes()
        lines: set[int] = set()
        for tok in tokenize.tokenize(io.BytesIO(source).readline):
            if tok.type == tokenize.COMMENT and _PRAGMA_TEXT in tok.string:
                lines.add(tok.start[0])
        return frozenset(lines)
    except (OSError, tokenize.TokenError):
        return frozenset()


def _has_pragma(mutation: MutationSpec) -> bool:
    """Return True when the mutation's start line should stay mutable."""
    return mutation.start_pos[0] in _pragma_lines(Path(mutation.module_path))


def _has_mutate_true_anchor(mutation: MutationSpec) -> bool:
    """
    Return True when the mutation's character range is covered by a mutate=true anchor.

    Only full containment qualifies; partial overlaps do not.
    """
    return is_mutation_in_mutate_true_anchor(
        Path(mutation.module_path), mutation.start_pos, mutation.end_pos
    )


def skip_item(work_db: WorkDBLike, item: WorkItem, output: str) -> None:
    """Mark ``item`` as SKIPPED in ``work_db`` with the given output label."""
    work_db.set_result(
        item.job_id,
        WorkResult(
            output=output,
            test_outcome=None,
            diff=None,
            worker_outcome=WorkerOutcome.SKIPPED,
        ),
    )


def apply_matching_mutation_filter(
    work_db: WorkDBLike,
    predicate: Callable[[MutationSpec], bool],
    output: str,
) -> None:
    """Skip work items where every mutation satisfies ``predicate``."""
    for item in work_db.work_items:
        if all(predicate(mutation) for mutation in item.mutations):
            skip_item(work_db, item, output)


def apply_mutation_filter(
    work_db: WorkDBLike,
    predicate: Callable[[MutationSpec], bool],
    output: str,
) -> None:
    """
    Skip work items where every mutation satisfies ``predicate`` and lacks a pragma.

    This allows uniform opt-out across all filters that use this helper.
    """

    def _pragma_aware_predicate(mutation: MutationSpec) -> bool:
        """Return whether the mutation should be filtered after pragma checks."""
        return (
            not _has_pragma(mutation)
            and predicate(mutation)
            and not _has_mutate_true_anchor(mutation)
        )

    apply_matching_mutation_filter(work_db, _pragma_aware_predicate, output)


def apply_mutation_filter_without_pragma(
    work_db: WorkDBLike,
    predicate: Callable[[MutationSpec], bool],
    output: str,
) -> None:
    """Skip work items by mutation without checking ``# pragma: mutate``."""
    apply_matching_mutation_filter(work_db, predicate, output)


def _adapt_position_predicate(
    predicate: Callable[[Path, int, int], bool],
) -> Callable[[MutationSpec], bool]:
    """Return a mutation predicate backed by a start-position predicate."""

    def _position_predicate(mutation: MutationSpec) -> bool:
        """Adapt a position predicate to accept a full MutationSpec."""
        return predicate(Path(mutation.module_path), *mutation.start_pos)

    return _position_predicate


def apply_position_filter(
    work_db: WorkDBLike,
    predicate: Callable[[Path, int, int], bool],
    output: str,
) -> None:
    """Skip work items by position while respecting ``# pragma: mutate``."""
    apply_mutation_filter(work_db, _adapt_position_predicate(predicate), output)


def apply_position_filter_without_pragma(
    work_db: WorkDBLike,
    predicate: Callable[[Path, int, int], bool],
    output: str,
) -> None:
    """Skip work items by position without checking ``# pragma: mutate``."""
    apply_mutation_filter_without_pragma(
        work_db,
        _adapt_position_predicate(predicate),
        output,
    )
