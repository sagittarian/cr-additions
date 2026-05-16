"""Tests for cr_additions.filters.enum_comparison."""

from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from cr_additions.filters.enum_comparison import (
    PositionRange,
    filter_enum_comparison,
    is_enum_comparison,
    is_enum_comparison_operator,
)
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)

_ENUM_COMPARISON_OPERATORS = [
    "core/ReplaceComparisonOperator_Eq_Is",
    "core/ReplaceComparisonOperator_Is_Eq",
    "core/ReplaceComparisonOperator_NotEq_IsNot",
    "core/ReplaceComparisonOperator_IsNot_NotEq",
]
"""All operators that swap ``==``/``is`` or ``!=``/``is not``."""


@pytest.fixture
def patch_enum_ranges(
    mocker: MockerFixture,
) -> Callable[[tuple[PositionRange, ...]], None]:
    """Return a callable that patches _enum_comparison_ranges to return given ranges."""

    def apply(ranges: tuple[PositionRange, ...]) -> None:
        """Patch _enum_comparison_ranges to return ``ranges`` for any path."""
        mocker.patch(
            "cr_additions.filters.enum_comparison._enum_comparison_ranges",
            return_value=ranges,
        )

    return apply


@pytest.fixture
def patch_mypy_build_none(mocker: MockerFixture) -> None:
    """Patch mypy_build to return None, simulating a build failure."""
    mocker.patch(
        "cr_additions.filters.enum_comparison.mypy_build",
        return_value=None,
    )


class TestIsEnumComparisonOperator:
    """Tests for is_enum_comparison_operator."""

    @pytest.mark.parametrize("operator_name", _ENUM_COMPARISON_OPERATORS)
    def test_enum_comparison_operators_match(self, operator_name: str) -> None:
        """Each ``==``/``is`` or ``!=``/``is not`` swap operator is recognised."""
        assert is_enum_comparison_operator(operator_name)

    @pytest.mark.parametrize(
        "operator_name",
        [
            "core/BinaryOperatorReplacement_Add_Mul",
            "",
        ],
    )
    def test_non_enum_operators_do_not_match(self, operator_name: str) -> None:
        """Operators unrelated to ``==``/``is`` swapping are not recognised."""
        assert not is_enum_comparison_operator(operator_name)


class TestIsEnumComparison:
    """Tests for is_enum_comparison."""

    def test_enum_member_eq_comparison(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        tmp_path: Path,
    ) -> None:
        """
        Position at ``==`` comparing Enum members is an enum comparison.

        Mock range ``(4, 4, 4, 26)`` covers ``Color.RED == Color.RED`` on line 4
        (comparison starts at col 4, the ``C`` of the first ``Color``).
        """
        patch_enum_ranges(((4, 4, 4, 26),))
        assert is_enum_comparison(tmp_path / "m.py", 4, 13)

    def test_plain_int_eq_not_enum_comparison(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        tmp_path: Path,
    ) -> None:
        """Position at ``==`` comparing plain ints is not an enum comparison."""
        patch_enum_ranges(())
        assert not is_enum_comparison(tmp_path / "m.py", 1, 6)

    def test_annotated_enum_variable(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        tmp_path: Path,
    ) -> None:
        """
        Variable annotated with an Enum type is treated as an Enum operand.

        Mock range ``(5, 11, 5, 17)`` covers ``x == y`` on line 5
        (``x`` starts at col 11 after ``    return ``).
        """
        patch_enum_ranges(((5, 11, 5, 17),))
        assert is_enum_comparison(tmp_path / "m.py", 5, 13)

    def test_class_attribute_enum_comparison(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        tmp_path: Path,
    ) -> None:
        """
        Attribute access on an instance whose declared type is Enum is detected.

        Mock range ``(7, 11, 7, 33)`` covers ``foo.color == Color.RED`` on line 7
        (``foo`` starts at col 11 after ``    return ``).
        """
        patch_enum_ranges(((7, 11, 7, 33),))
        assert is_enum_comparison(tmp_path / "m.py", 7, 19)

    def test_mypy_build_failure_returns_false(
        self, patch_mypy_build_none: None, tmp_path: Path
    ) -> None:
        """Returns False when mypy cannot parse the file."""
        assert not is_enum_comparison(tmp_path / "m.py", 1, 0)

    class TestPositionBoundaries:
        """Boundary behaviour for position matching within a comparison range."""

        @pytest.fixture(autouse=True)
        def _mock_enum_ranges(self, mocker: MockerFixture) -> None:
            """
            Patch _enum_comparison_ranges with a fixed range for boundary tests.

            Range ``(4, 0, 4, 10)`` covers ``C.A == C.A`` on line 4.
            Position (4, 0) lands at the start; (4, 100) is past the end.
            """
            mocker.patch(
                "cr_additions.filters.enum_comparison._enum_comparison_ranges",
                return_value=((4, 0, 4, 10),),
            )

        def test_start_boundary_is_inside_range(self, tmp_path: Path) -> None:
            """Position at the start column of a comparison is inside the range."""
            assert is_enum_comparison(tmp_path / "m.py", 4, 0)

        def test_past_end_boundary_is_outside_range(self, tmp_path: Path) -> None:
            """Position past the end column of a comparison is outside the range."""
            assert not is_enum_comparison(tmp_path / "m.py", 4, 100)


class TestFilterEnumComparison:
    """Tests for filter_enum_comparison."""

    @pytest.fixture
    def enum_src(self, tmp_path: Path) -> Path:
        """Return a path used as the module path in mutation specs."""
        return tmp_path / "m.py"

    def test_skips_enum_eq_is_mutation(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        enum_src: Path,
    ) -> None:
        """
        A ``==``→``is`` mutation on an Enum comparison is skipped.

        Mock range ``(4, 0, 4, 10)`` covers the ``C.A == C.A`` comparison;
        the mutation's start column 8 falls inside.
        """
        patch_enum_ranges(((4, 0, 4, 10),))
        item = make_item(
            make_mutation(
                str(enum_src),
                4,
                start_col=8,
                operator_name="core/ReplaceComparisonOperator_Eq_Is",
            )
        )
        db = FakeWorkDB([item])

        filter_enum_comparison(db)

        assert_skipped(db)

    def test_keeps_non_enum_eq_is_mutation(
        self,
        patch_enum_ranges: Callable[[tuple[PositionRange, ...]], None],
        tmp_path: Path,
    ) -> None:
        """A ``==``→``is`` mutation on non-Enum types is kept."""
        patch_enum_ranges(())
        item = make_item(
            make_mutation(
                str(tmp_path / "m.py"),
                1,
                start_col=6,
                operator_name="core/ReplaceComparisonOperator_Eq_Is",
            )
        )
        db = FakeWorkDB([item])

        filter_enum_comparison(db)

        assert_not_skipped(db)

    def test_keeps_non_enum_operator(self, enum_src: Path) -> None:
        """
        A non-enum-comparison operator is not filtered even on Enum types.

        ``is_enum_comparison_operator`` returns False for the default operator,
        so ``is_enum_comparison`` is never called — no mock is needed.
        """
        item = make_item(make_mutation(str(enum_src), 4, start_col=8))
        db = FakeWorkDB([item])

        filter_enum_comparison(db)

        assert_not_skipped(db)
