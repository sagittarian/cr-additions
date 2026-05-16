"""Tests for cr_additions.filters.keyword_only."""

from pathlib import Path

import pytest

from cr_additions.filters.keyword_only import (
    filter_keyword_only,
    is_keyword_only_marker,
)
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


class TestIsKeywordOnlyMarker:
    """Tests for is_keyword_only_marker."""

    def test_returns_true_for_bare_star_separator(self, module_file: Path) -> None:
        """The bare ``*`` in a parameter list is the keyword-only marker."""
        module_file.write_text("def foo(a, *, b): pass\n")
        assert is_keyword_only_marker(module_file, 1, 11)

    @pytest.mark.parametrize(
        ("source", "line", "col"),
        [
            pytest.param("def foo(*args): pass\n", 1, 9, id="star_in_star_args"),
            pytest.param("def foo(a, *, b): pass\n", 1, 13, id="comma_after_bare_star"),
            pytest.param("x = 2 * 3\n", 1, 6, id="multiply_operator"),
            pytest.param("x = 1\n", 1, 999, id="no_leaf_at_position"),
        ],
    )
    def test_returns_false_for_non_marker_position(
        self, module_file: Path, source: str, line: int, col: int
    ) -> None:
        """Positions that are not the bare ``*`` keyword-only separator return False."""
        module_file.write_text(source)
        assert not is_keyword_only_marker(module_file, line, col)


class TestFilterKeywordOnly:
    """Tests for filter_keyword_only."""

    def test_skips_keyword_only_mutation(self, tmp_path: Path) -> None:
        """A mutation at the bare ``*`` marker is skipped."""
        src = tmp_path / "m.py"
        src.write_text("def foo(a, *, b): pass\n")

        item = make_item(make_mutation(str(src), 1, start_col=11))
        db = FakeWorkDB([item])
        filter_keyword_only(db)

        assert_skipped(db)

    def test_does_not_skip_non_marker_mutation(self, tmp_path: Path) -> None:
        """A mutation not at the bare ``*`` is not skipped."""
        src = tmp_path / "m.py"
        src.write_text("def foo(a, *, b): pass\n")

        item = make_item(make_mutation(str(src), 1, start_col=8))
        db = FakeWorkDB([item])
        filter_keyword_only(db)

        assert_not_skipped(db)
