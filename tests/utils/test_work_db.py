"""Tests for cr_additions.utils.work_db."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from cosmic_ray.work_item import MutationSpec, WorkerOutcome, WorkItem

from cr_additions.filters.enum_comparison import filter_enum_comparison
from cr_additions.filters.spor import filter_spor
from cr_additions.utils.work_db import (
    apply_mutation_filter,
    apply_position_filter,
    apply_position_filter_without_pragma,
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


class TestPragmaMutate:
    """Tests for # pragma: mutate opt-out in apply_mutation_filter."""

    def test_single_mutation_with_pragma_is_not_skipped(self, tmp_path: Path) -> None:
        """A mutation whose start line has # pragma: mutate is not skipped."""
        src = tmp_path / "m.py"
        src.write_text("x = 1  # pragma: mutate\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert item.job_id not in db.results

    def test_mutation_without_pragma_is_not_skipped_by_pragma(
        self, tmp_path: Path
    ) -> None:
        """A mutation whose line has no pragma is not skipped by the pragma check."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: False, "skipped")

        assert item.job_id not in db.results

    def test_multi_mutation_item_kept_when_only_one_has_pragma(
        self, tmp_path: Path
    ) -> None:
        """Item is kept when one matching mutation has pragma but another does not."""
        src = tmp_path / "m.py"
        src.write_text("x = 1  # pragma: mutate\ny = 2\n")
        item = make_item(
            make_mutation(str(src), 1),
            make_mutation(str(src), 2),
        )
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert item.job_id not in db.results

    def test_pragma_in_string_literal_is_not_treated_as_pragma(
        self, tmp_path: Path
    ) -> None:
        """A string containing '# pragma: mutate' does not count as a pragma."""
        src = tmp_path / "m.py"
        src.write_text('x = "# pragma: mutate"\n')
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert db.results[item.job_id].worker_outcome == WorkerOutcome.SKIPPED

    def test_pragma_keeps_mutation_regardless_of_predicate(
        self, tmp_path: Path
    ) -> None:
        """Pragma opt-out prevents the predicate from filtering the mutation."""
        src = tmp_path / "m.py"
        src.write_text("x = 1  # pragma: mutate\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert item.job_id not in db.results

    def test_enum_comparison_filter_respects_pragma(self, tmp_path: Path) -> None:
        """Enum-comparison filter keeps mutations on pragma-marked lines."""
        src = tmp_path / "m.py"
        src.write_text("x == y  # pragma: mutate\n")
        item = make_item(
            make_mutation(
                str(src),
                1,
                operator_name="core/ReplaceComparisonOperator_Eq_Is",
            )
        )
        db = FakeWorkDB([item])

        filter_enum_comparison(db)

        assert item.job_id not in db.results

    def test_spor_filter_respects_pragma(self, tmp_path: Path) -> None:
        """Spor filter keeps mutations on pragma-marked lines."""
        src = tmp_path / "m.py"
        src.write_text("x = 1  # pragma: mutate\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        filter_spor(db)

        assert item.job_id not in db.results


class TestApplyMutationFilter:
    """Tests for apply_mutation_filter."""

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


class TestApplyPositionFilterWithoutPragma:
    """Tests for apply_position_filter_without_pragma."""

    def test_skips_even_when_mutation_has_pragma(self, tmp_path: Path) -> None:
        """A matching position is skipped without checking source pragmas."""
        src = tmp_path / "m.py"
        src.write_text("x = 1  # pragma: mutate\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        apply_position_filter_without_pragma(
            db,
            lambda _p, _l, _c: True,
            "skipped",
        )

        assert db.results[item.job_id].worker_outcome == WorkerOutcome.SKIPPED


class TestMutateTrueAnchorOptOut:
    """Tests for spor mutate=true anchor opt-out in apply_mutation_filter."""

    def test_mutation_covered_by_mutate_true_anchor_is_kept(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """A mutation fully covered by a mutate=true anchor is not skipped."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")
        item = make_item(make_mutation(str(src), 1, start_col=0))
        db = FakeWorkDB([item])

        mocker.patch(
            "cr_additions.utils.work_db.is_mutation_in_mutate_true_anchor",
            return_value=True,
        )

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert item.job_id not in db.results

    def test_mutate_false_anchor_does_not_trigger_shared_opt_out(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """A matching mutation without mutate=true coverage is skipped."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        mocker.patch(
            "cr_additions.utils.work_db.is_mutation_in_mutate_true_anchor",
            return_value=False,
        )

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert db.results[item.job_id].worker_outcome == WorkerOutcome.SKIPPED

    def test_multi_mutation_item_kept_when_only_one_has_mutate_true_anchor(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """Keep item when only some mutations are covered by mutate=true anchor."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\ny = 2\n")
        item = make_item(
            make_mutation(str(src), 1),
            make_mutation(str(src), 2),
        )
        db = FakeWorkDB([item])

        def mock_anchor(
            _module_path: Path, start_pos: tuple[int, int], _end_pos: tuple[int, int]
        ) -> bool:
            """Return True only for the first mutation."""
            return start_pos[0] == 1

        mocker.patch(
            "cr_additions.utils.work_db.is_mutation_in_mutate_true_anchor",
            side_effect=mock_anchor,
        )

        apply_mutation_filter(db, lambda _m: True, "skipped")

        assert item.job_id not in db.results

    def test_non_matching_mutation_does_not_check_mutate_true_anchor(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """Do not query spor anchors after the filter predicate keeps a mutation."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        mock_anchor = mocker.patch(
            "cr_additions.utils.work_db.is_mutation_in_mutate_true_anchor",
        )

        apply_mutation_filter(db, lambda _m: False, "skipped")

        assert item.job_id not in db.results
        mock_anchor.assert_not_called()
