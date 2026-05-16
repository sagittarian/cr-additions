"""Tests for cr_additions.filters.top_level."""

from pathlib import Path

import pytest

from cr_additions.filters.top_level import filter_top_level, is_top_level
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)


@pytest.fixture
def module_file(tmp_path: Path) -> Path:
    """Return a writable path under tmp_path for a test module."""
    return tmp_path / "module.py"


class TestIsTopLevel:
    """Tests for is_top_level."""

    @pytest.mark.parametrize(
        ("source", "line", "col"),
        [
            pytest.param("x = 1\n", 1, 0, id="module_level_assignment"),
        ],
    )
    def test_returns_true_when_at_module_top_level(
        self, module_file: Path, source: str, line: int, col: int
    ) -> None:
        """Module scope positions (not inside any function or class) are top-level."""
        module_file.write_text(source)
        assert is_top_level(module_file, line, col)

    @pytest.mark.parametrize(
        ("source", "line", "col"),
        [
            pytest.param("def foo():\n    x = 1\n", 2, 4, id="inside_function"),
            pytest.param("class Foo:\n    x = 1\n", 2, 4, id="inside_class"),
            pytest.param(
                "def outer():\n    def inner():\n        x = 1\n",
                3,
                8,
                id="inside_nested_function",
            ),
            pytest.param("def foo():\n    pass\n", 1, 0, id="funcdef_keyword"),
            pytest.param("class Foo:\n    pass\n", 1, 0, id="classdef_keyword"),
            pytest.param(
                "class Foo:\n    def bar(self):\n        pass\n",
                2,
                4,
                id="method_inside_class",
            ),
        ],
    )
    def test_returns_false_when_inside_function_or_class(
        self, module_file: Path, source: str, line: int, col: int
    ) -> None:
        """Positions inside any function or class definition are not top-level."""
        module_file.write_text(source)
        assert not is_top_level(module_file, line, col)

    def test_returns_false_when_position_is_outside_source(
        self, module_file: Path
    ) -> None:
        """A position past the end of the file does not classify as top-level."""
        module_file.write_text("x = 1\n")
        # Line 99 lies far past the file's single line; parso returns no leaf
        # for the position, so the result must default to "not top-level" to
        # avoid silently skipping an unresolved mutation.
        assert not is_top_level(module_file, 99, 0)


class TestFilterTopLevel:
    """Tests for filter_top_level."""

    def test_skips_top_level_mutation(self, tmp_path: Path) -> None:
        """A mutation at module top level is skipped."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")

        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])
        filter_top_level(db)

        assert_skipped(db)

    def test_keeps_function_body_mutation(self, tmp_path: Path) -> None:
        """A mutation inside a function body is not skipped."""
        src = tmp_path / "m.py"
        src.write_text("def foo():\n    x = 1\n")

        item = make_item(make_mutation(str(src), 2, start_col=4))
        db = FakeWorkDB([item])
        filter_top_level(db)

        assert_not_skipped(db)
