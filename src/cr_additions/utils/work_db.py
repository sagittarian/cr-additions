"""Shared helpers for marking Cosmic Ray work items as SKIPPED."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol

from cosmic_ray.work_item import MutationSpec, WorkerOutcome, WorkItem, WorkResult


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


def apply_mutation_filter(
    work_db: WorkDBLike,
    predicate: Callable[[MutationSpec], bool],
    output: str,
) -> None:
    """Skip work items where every mutation satisfies ``predicate``."""
    for item in work_db.work_items:
        if all(predicate(mutation) for mutation in item.mutations):
            skip_item(work_db, item, output)


def apply_position_filter(
    work_db: WorkDBLike,
    predicate: Callable[[Path, int, int], bool],
    output: str,
) -> None:
    """Skip work items where every mutation's start position satisfies ``predicate``."""

    def _position_predicate(mutation: MutationSpec) -> bool:
        """Adapt a position predicate to accept a full MutationSpec."""
        return predicate(Path(mutation.module_path), *mutation.start_pos)

    apply_mutation_filter(work_db, _position_predicate, output)
