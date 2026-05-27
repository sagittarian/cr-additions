"""Tests for cr_additions.filters.spor."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cr_additions.filters.spor import filter_spor
from cr_additions.utils.spor import _AnchorRange
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)


def write(path: Path, source: str) -> Path:
    """Write ``source`` to ``path`` and return the path."""
    path.write_text(source, encoding="utf-8")
    return path


class TestFilterSpor:
    """Tests for filter_spor."""

    @pytest.fixture
    def src(self, tmp_path: Path) -> Path:
        """Write a minimal Python source file for the test."""
        return write(tmp_path / "m.py", "x = 1\n")

    def test_skips_anchored_mutation(self, src: Path, mocker: MagicMock) -> None:
        """Mutation covered by a no-mutate anchor is skipped."""
        mocker.patch(
            "cr_additions.utils.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=10, mutate=False),),
        )
        item = make_item(make_mutation(str(src), 1, start_col=0))
        db = FakeWorkDB([item])

        filter_spor(db)

        assert_skipped(db)

    def test_keeps_unanchored_mutation(self, src: Path, mocker: MagicMock) -> None:
        """Mutation not covered by any anchor is kept."""
        mocker.patch(
            "cr_additions.utils.spor._no_mutate_anchors",
            return_value=(),
        )
        item = make_item(make_mutation(str(src), 1, start_col=0))
        db = FakeWorkDB([item])

        filter_spor(db)

        assert_not_skipped(db)
