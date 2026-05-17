"""Tests for cr_additions.filters.literal_comparison."""

from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from cr_additions.filters.literal_comparison import (
    _comparison_operands,
    _is_empty_string_literal,
    _is_string_literal,
    filter_literal_comparison,
    is_literal_comparison,
    is_literal_comparison_operator,
)
from cr_additions.utils.mypy import (
    _build_types_cache,
    mypy_build,
    str_left_operand_positions,
)
from cr_additions.utils.parso import ParsoNode
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)


@pytest.fixture(autouse=True)
def _clear_caches() -> Generator[None, None, None]:
    """Clear LRU caches before and after each test to prevent cross-test pollution."""
    str_left_operand_positions.cache_clear()
    mypy_build.cache_clear()
    _build_types_cache.clear()
    yield
    str_left_operand_positions.cache_clear()
    mypy_build.cache_clear()
    _build_types_cache.clear()


_EQ_IS = "core/ReplaceComparisonOperator_Eq_Is"
"""Operator name for ``==`` → ``is`` mutation."""

_IS_EQ = "core/ReplaceComparisonOperator_Is_Eq"
"""Operator name for ``is`` → ``==`` mutation."""

_NOTEQ_ISNOT = "core/ReplaceComparisonOperator_NotEq_IsNot"
"""Operator name for ``!=`` → ``is not`` mutation."""

_ISNOT_NOTEQ = "core/ReplaceComparisonOperator_IsNot_NotEq"
"""Operator name for ``is not`` → ``!=`` mutation."""

_EQ_LTE = "core/ReplaceComparisonOperator_Eq_LtE"
"""Operator name for ``==`` → ``<=`` mutation."""

_EITHER_SIDE_OPS = [_EQ_IS, _IS_EQ, _NOTEQ_ISNOT, _ISNOT_NOTEQ]
"""Identity-swap operators that are not semantic literal-comparison equivalences."""


# ---------------------------------------------------------------------------
# Fake parso node for unit-testing internal helpers
# ---------------------------------------------------------------------------


@dataclass
class _FakeNode:
    """Minimal stand-in for a parso syntax node that satisfies ParsoNode."""

    type: str = ""
    """The node type string (e.g. ``'string'``, ``'number'``, ``'comparison'``)."""

    value: str = ""
    """The token value for leaf nodes."""

    # ``parent`` and ``children`` are typed against the ParsoNode Protocol so
    # _FakeNode satisfies its structural contract under invariant generics.
    parent: ParsoNode | None = None
    """The parent node, or None for root."""

    children: list[ParsoNode] = field(default_factory=list)
    """Child nodes."""

    start_pos: tuple[int, int] = (0, 0)
    """1-based ``(line, column)`` start position, unused by these tests."""

    def get_leaf_for_position(self, position: tuple[int, int]) -> ParsoNode | None:
        """Protocol stub; never called by the helpers under test."""
        raise NotImplementedError

    def get_code(self) -> str:
        """Protocol stub; never called by the helpers under test."""
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Helper to write source and return the path
# ---------------------------------------------------------------------------


def write(path: Path, source: str) -> Path:
    """Write ``source`` to ``path`` and return it."""
    path.write_text(source)
    return path


# ---------------------------------------------------------------------------
# Shared fixture — prevent real mypy calls in syntactic tests
# ---------------------------------------------------------------------------


@pytest.fixture
def patch_str_positions_empty(mocker: MockerFixture) -> None:
    """Patch str_left_operand_positions to return an empty set (no mypy)."""
    mocker.patch(
        "cr_additions.filters.literal_comparison.str_left_operand_positions",
        return_value=frozenset(),
    )


# ---------------------------------------------------------------------------
# Tests for is_literal_comparison_operator
# ---------------------------------------------------------------------------


class TestIsLiteralComparisonOperator:
    """Tests for is_literal_comparison_operator."""

    @pytest.mark.parametrize("operator_name", _EITHER_SIDE_OPS)
    def test_identity_swap_operators_do_not_match(self, operator_name: str) -> None:
        """Identity-swap operators are not proven literal-comparison equivalences."""
        assert not is_literal_comparison_operator(operator_name)

    def test_eq_lte_matches(self) -> None:
        """The Eq_LtE operator is recognised."""
        assert is_literal_comparison_operator(_EQ_LTE)

    @pytest.mark.parametrize(
        "operator_name",
        [
            "core/ReplaceComparisonOperator_Lt_LtE",
            "core/BinaryOperatorReplacement_Add_Mul",
            "",
        ],
    )
    def test_unrelated_operators_do_not_match(self, operator_name: str) -> None:
        """Operators unrelated to literal-comparison equivalences are not matched."""
        assert not is_literal_comparison_operator(operator_name)


# ---------------------------------------------------------------------------
# Tests for parso node helpers
# ---------------------------------------------------------------------------


class TestIsStringLiteral:
    """Tests for _is_string_literal."""

    def test_string_node_returns_true(self) -> None:
        """A parso node with type ``'string'`` is a string literal."""
        assert _is_string_literal(_FakeNode(type="string", value='"hello"'))

    def test_bytes_node_returns_false(self) -> None:
        """A bytes literal is not a string value for ordering equivalence."""
        assert not _is_string_literal(_FakeNode(type="string", value='b"hello"'))

    def test_number_node_returns_false(self) -> None:
        """A number node is not a string literal."""
        assert not _is_string_literal(_FakeNode(type="number", value="42"))

    def test_none_returns_false(self) -> None:
        """None is not a string literal."""
        assert not _is_string_literal(None)


class TestIsEmptyStringLiteral:
    """Tests for _is_empty_string_literal."""

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param('""', id="double-quoted"),
            pytest.param("''", id="single-quoted"),
            pytest.param('r""', id="raw-prefixed"),
            pytest.param('u""', id="unicode-prefixed"),
            pytest.param('""""""', id="triple-double-quoted"),
        ],
    )
    def test_empty_string_returns_true(self, value: str) -> None:
        """Any source spelling that evaluates to empty ``str`` is detected."""
        assert _is_empty_string_literal(_FakeNode(type="string", value=value))

    def test_non_empty_string_returns_false(self) -> None:
        """A non-empty string literal is not an empty string literal."""
        assert not _is_empty_string_literal(_FakeNode(type="string", value='"hello"'))

    def test_number_node_returns_false(self) -> None:
        """A number node is not a string literal at all."""
        assert not _is_empty_string_literal(_FakeNode(type="number", value="0"))

    def test_none_returns_false(self) -> None:
        """None is not an empty string literal."""
        assert not _is_empty_string_literal(None)


# ---------------------------------------------------------------------------
# Tests for _comparison_operands
# ---------------------------------------------------------------------------


class TestComparisonOperands:
    """Tests for _comparison_operands."""

    def test_returns_left_and_right_for_operator_in_comparison(self) -> None:
        """Operator leaf in a comparison node returns its left and right siblings."""
        left = _FakeNode(type="name", value="x")
        op = _FakeNode(type="operator", value="==")
        right = _FakeNode(type="string", value='"hello"')
        op.parent = _FakeNode(type="comparison", children=[left, op, right])

        result_left, result_right = _comparison_operands(op)

        assert result_left is left
        assert result_right is right

    def test_returns_none_none_when_parent_is_not_comparison(self) -> None:
        """Leaf whose parent is not a comparison node returns (None, None)."""
        op = _FakeNode(type="operator", value="==")
        op.parent = _FakeNode(type="expr_stmt")

        assert _comparison_operands(op) == (None, None)

    def test_returns_none_none_when_no_parent(self) -> None:
        """Leaf with no parent returns (None, None)."""
        op = _FakeNode(type="operator", value="==")

        assert _comparison_operands(op) == (None, None)

    def test_left_is_none_when_operator_is_first_child(self) -> None:
        """When the operator is the first child, the left sibling is None."""
        op = _FakeNode(type="operator", value="==")
        right = _FakeNode(type="name", value="x")
        parent = _FakeNode(type="comparison", children=[op, right])
        op.parent = parent

        result_left, result_right = _comparison_operands(op)

        assert result_left is None
        assert result_right is right

    def test_right_is_none_when_operator_is_last_child(self) -> None:
        """When the operator is the last child, the right sibling is None."""
        left = _FakeNode(type="name", value="x")
        op = _FakeNode(type="operator", value="==")
        parent = _FakeNode(type="comparison", children=[left, op])
        op.parent = parent

        result_left, result_right = _comparison_operands(op)

        assert result_left is left
        assert result_right is None


# ---------------------------------------------------------------------------
# Tests for is_literal_comparison (integration, uses real parso)
# ---------------------------------------------------------------------------


class TestIsLiteralComparison:
    """Tests for is_literal_comparison."""

    @pytest.fixture(autouse=True)
    def _no_mypy(self, patch_str_positions_empty: None) -> None:
        """Prevent real mypy calls for all syntactic tests in this class."""

    def test_string_literal_on_right_with_eq_is(self, tmp_path: Path) -> None:
        """Eq_Is is not filtered for a right-hand string (``x == "hello"``)."""
        # `==` is at column 2 in `x == "hello"\n`
        src = write(tmp_path / "m.py", 'x == "hello"\n')
        assert not is_literal_comparison(src, 1, 2, _EQ_IS)

    def test_string_literal_on_left_with_eq_is(self, tmp_path: Path) -> None:
        """Eq_Is is not filtered for a left-hand string (``"hello" == x``)."""
        # `"hello"` is 7 chars, space, then `==` at column 8
        src = write(tmp_path / "m.py", '"hello" == x\n')
        assert not is_literal_comparison(src, 1, 8, _EQ_IS)

    def test_number_literal_on_right_with_eq_is(self, tmp_path: Path) -> None:
        """Eq_Is is not filtered for a right-hand number (``x == 42``)."""
        # `==` at column 2 in `x == 42\n`
        src = write(tmp_path / "m.py", "x == 42\n")
        assert not is_literal_comparison(src, 1, 2, _EQ_IS)

    def test_number_literal_on_left_with_eq_is(self, tmp_path: Path) -> None:
        """Eq_Is is not filtered for a left-hand number (``42 == x``)."""
        # `42` is 2 chars, space, then `==` at column 3
        src = write(tmp_path / "m.py", "42 == x\n")
        assert not is_literal_comparison(src, 1, 3, _EQ_IS)

    @pytest.mark.parametrize("operator_name", _EITHER_SIDE_OPS)
    def test_identity_swap_operators_return_false_with_literal(
        self, tmp_path: Path, operator_name: str
    ) -> None:
        """Identity-swap operators are not filtered when a literal is present."""
        src = write(tmp_path / "m.py", 'x == "hello"\n')
        assert not is_literal_comparison(src, 1, 2, operator_name)

    def test_no_literal_returns_false(self, tmp_path: Path) -> None:
        """No literal on either side: the mutation is not equivalent (``x == y``)."""
        src = write(tmp_path / "m.py", "x == y\n")
        assert not is_literal_comparison(src, 1, 2, _EQ_IS)

    def test_empty_string_right_with_eq_lte(self, tmp_path: Path) -> None:
        """String literal on the left and empty string on the right is detected."""
        # `==` at column 2
        src = write(tmp_path / "m.py", '"x" == ""\n')
        assert is_literal_comparison(src, 1, 4, _EQ_LTE)

    def test_unknown_left_with_empty_string_right_returns_false(
        self, tmp_path: Path
    ) -> None:
        """An untyped left operand is not proven equivalent to the Eq_LtE mutant."""
        src = write(tmp_path / "m.py", 'x == ""\n')
        assert not is_literal_comparison(src, 1, 2, _EQ_LTE)

    def test_single_quote_empty_string_right_with_eq_lte(self, tmp_path: Path) -> None:
        """Single-quoted empty string on the right is detected for ``Eq_LtE``."""
        src = write(tmp_path / "m.py", "\"x\" == ''\n")
        assert is_literal_comparison(src, 1, 4, _EQ_LTE)

    @pytest.mark.parametrize(
        ("source", "col"),
        [
            pytest.param('"x" == r""\n', 4, id="raw-empty-string"),
            pytest.param('"x" == u""\n', 4, id="unicode-empty-string"),
            pytest.param('"x" == """"""\n', 4, id="triple-empty-string"),
        ],
    )
    def test_other_empty_string_spellings_right_with_eq_lte(
        self, tmp_path: Path, source: str, col: int
    ) -> None:
        """Equivalent Eq_LtE mutations are detected for valid empty string spellings."""
        src = write(tmp_path / "m.py", source)
        assert is_literal_comparison(src, 1, col, _EQ_LTE)

    def test_number_left_with_empty_string_right_returns_false(
        self, tmp_path: Path
    ) -> None:
        """A non-string left operand is not equivalent to the Eq_LtE mutant."""
        src = write(tmp_path / "m.py", '1 == ""\n')
        assert not is_literal_comparison(src, 1, 2, _EQ_LTE)

    def test_bytes_left_with_empty_string_right_returns_false(
        self, tmp_path: Path
    ) -> None:
        """A bytes left operand is not equivalent to the Eq_LtE mutant."""
        src = write(tmp_path / "m.py", 'b"x" == ""\n')
        assert not is_literal_comparison(src, 1, 5, _EQ_LTE)

    def test_non_empty_string_right_with_eq_lte_returns_false(
        self, tmp_path: Path
    ) -> None:
        """Non-empty string on the right does not match Eq_LtE (``x == "foo"``)."""
        src = write(tmp_path / "m.py", 'x == "foo"\n')
        assert not is_literal_comparison(src, 1, 2, _EQ_LTE)

    def test_empty_string_left_with_eq_lte_returns_false(self, tmp_path: Path) -> None:
        """
        Empty string on the LEFT does not match Eq_LtE — check is asymmetric.

        ``"" <= s`` is always True, which is not equivalent to ``"" == s``;
        only ``s <= ""`` ↔ ``s == ""`` when ``""`` is on the right.
        ``""`` is 2 chars, space, then ``==`` at column 3.
        """
        src = write(tmp_path / "m.py", '"" == x\n')
        assert not is_literal_comparison(src, 1, 3, _EQ_LTE)

    def test_unrelated_operator_with_literal_returns_false(
        self, tmp_path: Path
    ) -> None:
        """Unrelated operator is not recognised even when a literal is present."""
        src = write(tmp_path / "m.py", 'x == "hello"\n')
        assert not is_literal_comparison(src, 1, 2, "core/TestOp")

    def test_leaf_not_in_comparison_returns_false(self, tmp_path: Path) -> None:
        """A position resolving to a non-comparison leaf returns False."""
        # `x` in `x = 1` is a name leaf whose parent is expr_stmt, not comparison.
        src = write(tmp_path / "m.py", "x = 1\n")
        assert not is_literal_comparison(src, 1, 0, _EQ_IS)


# ---------------------------------------------------------------------------
# Tests for filter_literal_comparison
# ---------------------------------------------------------------------------


class TestFilterLiteralComparison:
    """Tests for filter_literal_comparison."""

    @pytest.fixture(autouse=True)
    def _no_mypy(self, patch_str_positions_empty: None) -> None:
        """Prevent real mypy calls for all syntactic tests in this class."""

    @pytest.mark.parametrize(
        ("source", "col", "operator_name", "assert_outcome"),
        [
            pytest.param(
                'x == "hello"\n',
                2,
                _EQ_IS,
                assert_not_skipped,
                id="keeps-eq-is-with-string-literal",
            ),
            pytest.param(
                "x == 42\n",
                2,
                _EQ_IS,
                assert_not_skipped,
                id="keeps-eq-is-with-number-literal",
            ),
            pytest.param(
                'x == "hello"\n',
                2,
                _IS_EQ,
                assert_not_skipped,
                id="keeps-is-eq-with-string-literal",
            ),
            pytest.param(
                'x == "hello"\n',
                2,
                _NOTEQ_ISNOT,
                assert_not_skipped,
                id="keeps-noteq-isnot-with-string-literal",
            ),
            pytest.param(
                'x == "hello"\n',
                2,
                _ISNOT_NOTEQ,
                assert_not_skipped,
                id="keeps-isnot-noteq-with-string-literal",
            ),
            pytest.param(
                '"x" == ""\n',
                4,
                _EQ_LTE,
                assert_skipped,
                id="skips-eq-lte-with-string-left-empty-string-right",
            ),
            pytest.param(
                'x == ""\n',
                2,
                _EQ_LTE,
                assert_not_skipped,
                id="keeps-eq-lte-with-unknown-left-empty-string-right",
            ),
            pytest.param(
                '1 == ""\n',
                2,
                _EQ_LTE,
                assert_not_skipped,
                id="keeps-eq-lte-with-number-left-empty-string-right",
            ),
            pytest.param(
                'b"x" == ""\n',
                5,
                _EQ_LTE,
                assert_not_skipped,
                id="keeps-eq-lte-with-bytes-left-empty-string-right",
            ),
            pytest.param(
                '"x" == r""\n',
                4,
                _EQ_LTE,
                assert_skipped,
                id="skips-eq-lte-with-raw-empty-string-right",
            ),
            pytest.param(
                '"x" == u""\n',
                4,
                _EQ_LTE,
                assert_skipped,
                id="skips-eq-lte-with-unicode-empty-string-right",
            ),
            pytest.param(
                '"x" == """"""\n',
                4,
                _EQ_LTE,
                assert_skipped,
                id="skips-eq-lte-with-triple-empty-string-right",
            ),
            pytest.param(
                "x == y\n",
                2,
                _EQ_IS,
                assert_not_skipped,
                id="keeps-eq-is-no-literal",
            ),
            pytest.param(
                'x == "foo"\n',
                2,
                _EQ_LTE,
                assert_not_skipped,
                id="keeps-eq-lte-non-empty-string-on-right",
            ),
            # `""` is 2 chars so `==` lands at column 3; check is asymmetric for Eq_LtE.
            pytest.param(
                '"" == x\n',
                3,
                _EQ_LTE,
                assert_not_skipped,
                id="keeps-eq-lte-empty-string-on-left",
            ),
            pytest.param(
                'x == "hello"\n',
                2,
                "core/TestOp",
                assert_not_skipped,
                id="keeps-unrelated-operator-with-literal",
            ),
        ],
    )
    def test_filter_outcome(
        self,
        tmp_path: Path,
        source: str,
        col: int,
        operator_name: str,
        assert_outcome: Callable[[FakeWorkDB], None],
    ) -> None:
        """Skips mutations equivalent due to a literal operand; keeps all others."""
        src = write(tmp_path / "m.py", source)
        item = make_item(
            make_mutation(str(src), 1, start_col=col, operator_name=operator_name)
        )
        db = FakeWorkDB([item])

        filter_literal_comparison(db)

        assert_outcome(db)


# ---------------------------------------------------------------------------
# Tests covering the mypy-backed branch via a mocked str_left_operand_positions
#
# Type-classification correctness is covered by tests of
# ``str_left_operand_positions`` in tests/utils/test_mypy.py.  Here we only
# verify that the filter wiring passes the left operand's position through to
# the lookup and acts on the result.
# ---------------------------------------------------------------------------


def _patch_str_positions(
    mocker: MockerFixture, positions: frozenset[tuple[int, int]]
) -> None:
    """Patch str_left_operand_positions in literal_comparison's namespace."""
    mocker.patch(
        "cr_additions.filters.literal_comparison.str_left_operand_positions",
        return_value=positions,
    )


class TestIsLiteralComparisonWithMypyPositions:
    """Tests for is_literal_comparison's use of the mypy-backed positions set."""

    def test_returns_true_when_left_position_is_in_str_set(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """A name left operand is detected when its position is in the str set."""
        # `name` at (1, 0); `==` at (1, 5).
        src = write(tmp_path / "m.py", 'name == ""\n')
        _patch_str_positions(mocker, frozenset({(1, 0)}))

        assert is_literal_comparison(src, 1, 5, _EQ_LTE)

    def test_returns_false_when_left_position_is_not_in_str_set(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """A name left operand is not detected when its position is absent."""
        src = write(tmp_path / "m.py", 'name == ""\n')
        _patch_str_positions(mocker, frozenset({(99, 99)}))

        assert not is_literal_comparison(src, 1, 5, _EQ_LTE)


class TestFilterLiteralComparisonWithMypyPositions:
    """Tests for filter_literal_comparison's use of the mypy-backed positions set."""

    def test_skips_when_left_position_is_in_str_set(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """The filter skips a name == "" mutation when mypy reports the left as str."""
        # `name` at (1, 0); `==` at (1, 5).
        src = write(tmp_path / "m.py", 'name == ""\n')
        _patch_str_positions(mocker, frozenset({(1, 0)}))
        item = make_item(make_mutation(str(src), 1, start_col=5, operator_name=_EQ_LTE))
        db = FakeWorkDB([item])

        filter_literal_comparison(db)

        assert_skipped(db)

    def test_keeps_when_left_position_is_not_in_str_set(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """The filter keeps a name == "" mutation when mypy does not prove str."""
        src = write(tmp_path / "m.py", 'name == ""\n')
        _patch_str_positions(mocker, frozenset())
        item = make_item(make_mutation(str(src), 1, start_col=5, operator_name=_EQ_LTE))
        db = FakeWorkDB([item])

        filter_literal_comparison(db)

        assert_not_skipped(db)
