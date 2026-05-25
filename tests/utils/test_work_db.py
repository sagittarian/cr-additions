"""Tests for cr_additions.utils.work_db."""

from pathlib import Path

import pytest
from cosmic_ray.work_item import MutationSpec, WorkerOutcome, WorkItem

from cr_additions.utils.work_db import (
    apply_mutation_filter,
    apply_position_filter,
    skip_item,
)
from tests.filters.conftest import FakeWorkDB, make_item, make_mutation


class TestSkipItem:
    """Tests for skip_item."""

    @pytest.fixture
    def item(self) -> WorkItem:
        """Return a single-mutation work item."""
        return make_item(make_mutation("foo.py", 1))

    @pytest.fixture
    def db(self, item: WorkItem) -> FakeWorkDB:
        """Return a FakeWorkDB containing the single item."""
        return FakeWorkDB([item])

    def test_sets_skipped_result(self, db: FakeWorkDB, item: WorkItem) -> None:
        """Record a SKIPPED WorkResult with the output label; other fields are None."""
        skip_item(db, item, "my label")

        result = db.results[item.job_id]
        assert result.worker_outcome == WorkerOutcome.SKIPPED
        assert result.output == "my label"
        assert result.test_outcome is None
        assert result.diff is None


class TestApplyMutationFilter:
    """Tests for _apply_mutation_filter."""

    def test_skips_when_predicate_true_for_all(self) -> None:
        """Item is skipped when the predicate returns True for every mutation."""
        item = make_item(make_mutation("foo.py", 5))
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert db.results[item.job_id].worker_outcome == WorkerOutcome.SKIPPED

    def test_keeps_when_any_mutation_fails_predicate(self) -> None:
        """Item is kept when at least one mutation does not satisfy the predicate."""
        item = make_item(
            make_mutation("foo.py", 1),
            make_mutation("foo.py", 2),
        )
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda m: m.start_pos[0] == 1, "skipped")

        assert item.job_id not in db.results

    def test_predicate_can_inspect_operator_name(self) -> None:
        """The predicate receives the full MutationSpec and can filter by operator."""
        item = make_item(make_mutation("foo.py", 3, operator_name="core/MyOp"))
        db = FakeWorkDB([item])

        received: list[str] = []

        def record(m: MutationSpec) -> bool:
            """Record the operator name and skip the mutation."""
            received.append(m.operator_name)
            return True

        apply_mutation_filter(db, record, "skipped")

        assert received == ["core/MyOp"]

    def test_predicate_can_inspect_end_pos(self) -> None:
        """The predicate receives the full MutationSpec and can filter by end_pos."""
        mutation = make_mutation("foo.py", 7, start_col=3)
        item = make_item(mutation)
        db = FakeWorkDB([item])

        received: list[tuple[int, int]] = []

        def record(m: MutationSpec) -> bool:
            """Record end_pos and keep the item."""
            received.append(m.end_pos)
            return False

        apply_mutation_filter(db, record, "skipped")

        assert received == [mutation.end_pos]

    def test_with_empty_db_produces_no_results(self) -> None:
        """An empty work_db produces no results and no errors."""
        db = FakeWorkDB([])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert len(db.results) == 0

    def test_each_item_evaluated_independently(self) -> None:
        """The predicate is applied to every item independently."""
        item1 = make_item(make_mutation("foo.py", 1))
        item2 = make_item(make_mutation("foo.py", 2))
        db = FakeWorkDB([item1, item2])

        apply_mutation_filter(db, lambda m: m.start_pos[0] == 1, "skipped")

        assert item1.job_id in db.results
        assert item2.job_id not in db.results


class TestApplyPositionFilter:
    """Tests for apply_position_filter."""

    def test_skips_when_predicate_true_for_all(self) -> None:
        """Item is skipped when the predicate returns True for every mutation."""
        item = make_item(make_mutation("foo.py", 5))
        db = FakeWorkDB([item])

        apply_position_filter(db, lambda _p, _l, _c: True, "skipped")

        assert db.results[item.job_id].worker_outcome == WorkerOutcome.SKIPPED

    def test_keeps_when_any_mutation_fails_predicate(self) -> None:
        """Item is kept when at least one mutation does not satisfy the predicate."""
        item = make_item(
            make_mutation("foo.py", 1),
            make_mutation("foo.py", 2),
        )
        db = FakeWorkDB([item])

        apply_position_filter(db, lambda _p, line, _c: line == 1, "skipped")

        assert item.job_id not in db.results

    def test_predicate_receives_path_line_and_column(self) -> None:
        """The predicate is called with Path, line, and column from start_pos."""
        item = make_item(make_mutation("foo.py", 7, start_col=3))
        db = FakeWorkDB([item])

        received: list[tuple[Path, int, int]] = []

        def record(p: Path, line: int, col: int) -> bool:
            """Record call arguments and keep the item."""
            received.append((p, line, col))
            return False

        apply_position_filter(db, record, "skipped")

        assert received == [(Path("foo.py"), 7, 3)]

    def test_with_empty_db_produces_no_results(self) -> None:
        """An empty work_db produces no results and no errors."""
        db = FakeWorkDB([])

        apply_position_filter(db, lambda _p, _l, _c: True, "skipped")

        assert len(db.results) == 0

    def test_each_item_evaluated_independently(self) -> None:
        """The predicate is applied to every item independently."""
        item1 = make_item(make_mutation("foo.py", 1))
        item2 = make_item(make_mutation("foo.py", 2))
        db = FakeWorkDB([item1, item2])

        apply_position_filter(db, lambda _p, line, _c: line == 1, "skipped")

        assert item1.job_id in db.results
        assert item2.job_id not in db.results
