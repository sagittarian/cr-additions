"""Tests for cr_additions.filters.type_annotation_bitor."""

from pathlib import Path

import pytest

from cr_additions.filters.type_annotation_bitor import (
    filter_type_annotation_bitor,
    is_bitor_operator,
    is_in_type_annotation,
)
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)

_BITOR_OP = "core/BinaryOperatorReplacement_BitOr_BitAnd"
"""Operator name used in filter tests to trigger the BitOr branch."""


def write(path: Path, source: str) -> Path:
    """Write ``source`` to ``path`` and return the path."""
    path.write_text(source)
    return path


class TestIsBitorOperator:
    """Tests for is_bitor_operator."""

    def test_bitor_operator_name_matches(self) -> None:
        """An operator name starting with the BitOr prefix is matched."""
        assert is_bitor_operator("core/BinaryOperatorReplacement_BitOr_BitAnd")

    def test_different_binary_operator_not_matched(self) -> None:
        """An operator name for a different binary operator is not matched."""
        assert not is_bitor_operator("core/BinaryOperatorReplacement_Add_Mul")

    def test_unrelated_operator_not_matched(self) -> None:
        """An unrelated operator name is not matched."""
        assert not is_bitor_operator("core/NumericConstantReplacement")

    def test_empty_string_not_matched(self) -> None:
        """An empty string is not matched."""
        assert not is_bitor_operator("")


class TestIsInTypeAnnotation:
    """Tests for is_in_type_annotation."""

    @pytest.mark.parametrize(
        ("source", "line", "col"),
        [
            pytest.param("x: int = 1\n", 1, 3, id="variable_annotation"),
            pytest.param(
                "def f(x: int) -> None: pass\n", 1, 9, id="parameter_annotation"
            ),
            pytest.param(
                "def f(x: int) -> None: pass\n", 1, 17, id="return_type_annotation"
            ),
        ],
    )
    def test_in_annotation(
        self, tmp_path: Path, source: str, line: int, col: int
    ) -> None:
        """Position inside a type annotation is detected."""
        src = write(tmp_path / "m.py", source)
        assert is_in_type_annotation(src, line, col)

    @pytest.mark.parametrize(
        ("source", "line", "col"),
        [
            pytest.param("x: int = 1\n", 1, 9, id="variable_value"),
            pytest.param("def f() -> None:\n    x = 1\n", 2, 4, id="function_body"),
            pytest.param("x = 1 + 2\n", 1, 4, id="plain_expression"),
            pytest.param(
                "def f():\n    x = 1\n", 2, 4, id="function_no_return_annotation"
            ),
            pytest.param("x: int = 1\n", 1, 1, id="annassign_colon"),
            pytest.param("def f(x: int): pass\n", 1, 6, id="parameter_name"),
            pytest.param("def f() -> None: pass\n", 1, 8, id="return_arrow"),
        ],
    )
    def test_not_in_annotation(
        self, tmp_path: Path, source: str, line: int, col: int
    ) -> None:
        """Position outside any type annotation is not detected as annotated."""
        src = write(tmp_path / "m.py", source)
        assert not is_in_type_annotation(src, line, col)


class TestFilterTypeAnnotationBitor:
    """Tests for filter_type_annotation_bitor."""

    def test_skips_bitor_in_type_annotation(self, tmp_path: Path) -> None:
        """BitOr mutation inside a type annotation is skipped."""
        src = write(tmp_path / "m.py", "x: int | str = 1\n")
        item = make_item(
            make_mutation(str(src), 1, start_col=7, operator_name=_BITOR_OP)
        )
        db = FakeWorkDB([item])

        filter_type_annotation_bitor(db)

        assert_skipped(db)

    def test_keeps_bitor_outside_annotation(self, tmp_path: Path) -> None:
        """BitOr mutation outside a type annotation is kept."""
        src = write(tmp_path / "m.py", "x = a | b\n")
        item = make_item(
            make_mutation(str(src), 1, start_col=6, operator_name=_BITOR_OP)
        )
        db = FakeWorkDB([item])

        filter_type_annotation_bitor(db)

        assert_not_skipped(db)

    def test_keeps_non_bitor_in_annotation(self, tmp_path: Path) -> None:
        """Non-BitOr mutation in a type annotation is kept."""
        src = write(tmp_path / "m.py", "x: int = 1\n")
        item = make_item(make_mutation(str(src), 1, start_col=3))
        db = FakeWorkDB([item])

        filter_type_annotation_bitor(db)

        assert_not_skipped(db)
