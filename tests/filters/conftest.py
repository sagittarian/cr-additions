"""Shared fixtures for filter tests."""

import itertools
from collections.abc import Iterable

import pytest
from cosmic_ray.work_item import MutationSpec, WorkItem, WorkResult

_job_id_counter = itertools.count()


class FakeWorkDB:
    """In-memory WorkDB stand-in that records set_result calls."""

    def __init__(self, items: list[WorkItem]) -> None:
        """Initialise with the given work items."""
        self._items = items
        self.results: dict[str, WorkResult] = {}

    @property
    def work_items(self) -> Iterable[WorkItem]:
        """Return all work items."""
        return self._items

    def set_result(self, job_id: str, result: WorkResult) -> None:
        """Record the result for a job."""
        self.results[job_id] = result


def make_mutation(
    module_path: str,
    start_line: int,
    start_col: int = 0,
    operator_name: str = "core/TestOp",
    definition_name: str | None = None,
) -> MutationSpec:
    """Build a MutationSpec for use in tests."""
    return MutationSpec(
        module_path=module_path,
        operator_name=operator_name,
        occurrence=0,
        start_pos=(start_line, start_col),
        end_pos=(start_line, start_col + 1),
        definition_name=definition_name,
    )


def make_item(*mutations: MutationSpec) -> WorkItem:
    """Build a WorkItem containing the given mutations."""
    job_id = str(next(_job_id_counter))
    if len(mutations) == 1:
        return WorkItem.single(job_id, mutations[0])
    return WorkItem(job_id=job_id, mutations=list(mutations))


@pytest.fixture
def fake_work_db() -> type[FakeWorkDB]:
    """Return the FakeWorkDB class for use in tests."""
    return FakeWorkDB
