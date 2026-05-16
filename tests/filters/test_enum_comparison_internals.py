"""
Tests for cr_additions.filters.enum_comparison internal helpers.

These tests cover the logic in _collect_enum_comparison_ranges and
_enum_comparison_ranges that is bypassed by the mocking strategy in
test_enum_comparison.py.  All tests use pure-Python fakes that implement the
_ComparisonSource / _ComparisonFact / _EnumOperand protocols, so no mypy build
is required.
"""

from collections.abc import Generator, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from cr_additions.filters.enum_comparison import (
    _collect_enum_comparison_ranges,
    _enum_comparison_ranges,
)
from cr_additions.utils.mypy import mypy_build


@pytest.fixture(autouse=True)
def _clear_caches() -> Generator[None, None, None]:
    """Clear LRU caches before and after each test to prevent cross-test pollution."""
    _enum_comparison_ranges.cache_clear()
    mypy_build.cache_clear()
    yield
    _enum_comparison_ranges.cache_clear()
    mypy_build.cache_clear()


# ---------------------------------------------------------------------------
# Pure-Python fakes that implement the _ComparisonSource protocol family.
# ---------------------------------------------------------------------------


@dataclass
class _FakeOperand:
    """Test double for _EnumOperand."""

    enum_type_name: str | None
    """Fully qualified enum type name for the fake operand, if any."""

    @property
    def is_enum_operand(self) -> bool:
        """Return whether the fake operand is enum-typed."""
        return self.enum_type_name is not None


@dataclass
class _FakeComparisonFact:
    """Test double for _ComparisonFact."""

    line: int
    column: int
    end_line: int
    end_column: int

    operands: list[_FakeOperand] = field(default_factory=list)


class _FakeComparisonSource:
    """Test double for _ComparisonSource."""

    def __init__(self, facts: list[_FakeComparisonFact]) -> None:
        """Initialise with the given comparison facts."""
        self._facts = facts

    def comparisons(self) -> Iterable[_FakeComparisonFact]:
        """Return the pre-built comparison facts."""
        return self._facts


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestEnumComparisonRangesSuccessBranch:
    """Tests for the _enum_comparison_ranges success path (mypy_file is not None)."""

    def test_returns_tuple_of_ranges_from_collect(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Wraps the list returned by _collect_enum_comparison_ranges in a tuple."""
        mocker.patch(
            "cr_additions.filters.enum_comparison.mypy_build",
            return_value=mocker.MagicMock(),
        )
        mocker.patch(
            "cr_additions.filters.enum_comparison._collect_enum_comparison_ranges",
            return_value=[(4, 0, 4, 10)],
        )

        assert _enum_comparison_ranges(tmp_path / "m.py") == ((4, 0, 4, 10),)


class TestCollectEnumComparisonRanges:
    """Tests for _collect_enum_comparison_ranges using _FakeComparisonSource."""

    def test_returns_empty_when_source_has_no_comparisons(self) -> None:
        """Produces no ranges when the source yields no comparison facts."""
        assert _collect_enum_comparison_ranges(_FakeComparisonSource([])) == []

    def test_returns_range_for_comparison_with_enum_operand(self) -> None:
        """Produces one range when both operands have the same Enum type."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    3,
                    0,
                    3,
                    10,
                    [
                        _FakeOperand(enum_type_name="m.Color"),
                        _FakeOperand(enum_type_name="m.Color"),
                    ],
                )
            ]
        )

        assert _collect_enum_comparison_ranges(source) == [(3, 0, 3, 10)]

    def test_excludes_comparison_without_enum_operand(self) -> None:
        """Produces no ranges when no operand is Enum-typed."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    1,
                    0,
                    1,
                    5,
                    [
                        _FakeOperand(enum_type_name=None),
                        _FakeOperand(enum_type_name=None),
                    ],
                )
            ]
        )

        assert _collect_enum_comparison_ranges(source) == []

    def test_excludes_comparison_with_one_enum_operand(self) -> None:
        """Exclude enum/non-enum comparisons because equality can differ."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    1,
                    0,
                    1,
                    8,
                    [
                        _FakeOperand(enum_type_name="m.Number"),
                        _FakeOperand(enum_type_name=None),
                    ],
                )
            ]
        )

        assert _collect_enum_comparison_ranges(source) == []

    def test_excludes_comparison_with_different_enum_types(self) -> None:
        """Exclude different enum types because IntEnum can compare equal by value."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    1,
                    0,
                    1,
                    12,
                    [
                        _FakeOperand(enum_type_name="m.Left"),
                        _FakeOperand(enum_type_name="m.Right"),
                    ],
                )
            ]
        )

        assert _collect_enum_comparison_ranges(source) == []

    def test_filters_selectively_across_multiple_comparisons(self) -> None:
        """Includes only comparisons whose operands have the same Enum type."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    1,
                    0,
                    1,
                    5,
                    [
                        _FakeOperand(enum_type_name="m.Color"),
                        _FakeOperand(enum_type_name="m.Color"),
                    ],
                ),
                _FakeComparisonFact(
                    2,
                    0,
                    2,
                    5,
                    [
                        _FakeOperand(enum_type_name=None),
                        _FakeOperand(enum_type_name=None),
                    ],
                ),
                _FakeComparisonFact(
                    3,
                    0,
                    3,
                    5,
                    [
                        _FakeOperand(enum_type_name="m.Shape"),
                        _FakeOperand(enum_type_name="m.Shape"),
                    ],
                ),
            ]
        )

        assert _collect_enum_comparison_ranges(source) == [(1, 0, 1, 5), (3, 0, 3, 5)]

    def test_includes_chained_comparison_when_all_operands_are_same_enum(self) -> None:
        """Include chained comparisons when every operand has the same Enum type."""
        source = _FakeComparisonSource(
            [
                _FakeComparisonFact(
                    1,
                    0,
                    1,
                    20,
                    [
                        _FakeOperand(enum_type_name="m.Color"),
                        _FakeOperand(enum_type_name="m.Color"),
                        _FakeOperand(enum_type_name="m.Color"),
                    ],
                )
            ]
        )

        assert _collect_enum_comparison_ranges(source) == [(1, 0, 1, 20)]
