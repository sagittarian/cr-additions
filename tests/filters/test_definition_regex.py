"""Tests for cr_additions.filters.definition_regex."""

import re

import pytest
from cosmic_ray.work_item import WorkerOutcome

from cr_additions.filters.definition_regex import (
    filter_definition_regex,
    is_definition_name_match,
)
from tests.filters.conftest import FakeWorkDB, make_item, make_mutation


def assert_skipped(db: FakeWorkDB) -> None:
    """Assert that the single item in db was marked as skipped."""
    assert next(iter(db.results.values())).worker_outcome == WorkerOutcome.SKIPPED


def assert_not_skipped(db: FakeWorkDB) -> None:
    """Assert that no items in db were marked as skipped."""
    assert len(db.results) == 0


class TestIsDefinitionNameMatch:
    """Tests for is_definition_name_match."""

    @pytest.mark.parametrize(
        ("name", "pattern_str"),
        [
            pytest.param("MyClass.my_method", "my_method", id="full_name"),
            pytest.param("MyClass.my_method", "Class", id="partial_name"),
            pytest.param("", "", id="empty_string_with_empty_pattern"),
        ],
    )
    def test_returns_true_when_name_matches(self, name: str, pattern_str: str) -> None:
        """Pattern matching the definition name returns True."""
        assert is_definition_name_match(name, re.compile(pattern_str))

    @pytest.mark.parametrize(
        ("name", "pattern_str"),
        [
            pytest.param("MyClass.my_method", "other", id="no_match"),
            pytest.param(None, ".*", id="none_definition_name"),
            pytest.param("MyClass", "myclass", id="case_mismatch"),
        ],
    )
    def test_returns_false_when_name_does_not_match(
        self, name: str | None, pattern_str: str
    ) -> None:
        """Pattern not matching, or None name, returns False."""
        assert not is_definition_name_match(name, re.compile(pattern_str))


class TestFilterDefinitionRegex:
    """Tests for filter_definition_regex."""

    def test_skips_item_when_definition_name_does_not_match(self) -> None:
        """Items whose definition_name does not match the pattern are skipped."""
        item = make_item(make_mutation("foo.py", 1, definition_name="other_func"))
        db = FakeWorkDB([item])

        filter_definition_regex(db, re.compile("my_func"))

        assert_skipped(db)

    def test_keeps_item_when_definition_name_matches(self) -> None:
        """Items whose definition_name matches the pattern are left unchanged."""
        item = make_item(make_mutation("foo.py", 1, definition_name="my_func"))
        db = FakeWorkDB([item])

        filter_definition_regex(db, re.compile("my_func"))

        assert_not_skipped(db)

    def test_skips_item_when_definition_name_is_none(self) -> None:
        """Items with a None definition_name are skipped regardless of pattern."""
        item = make_item(make_mutation("foo.py", 1, definition_name=None))
        db = FakeWorkDB([item])

        filter_definition_regex(db, re.compile(".*"))

        assert_skipped(db)

    def test_keeps_item_when_any_mutation_matches(self) -> None:
        """Items with at least one matching mutation are left unchanged."""
        item = make_item(
            make_mutation("foo.py", 1, definition_name="my_func"),
            make_mutation("foo.py", 2, definition_name="other_func"),
        )
        db = FakeWorkDB([item])

        filter_definition_regex(db, re.compile("my_func"))

        assert_not_skipped(db)

    def test_empty_work_db_produces_no_results(self) -> None:
        """An empty work_db produces no results and no errors."""
        db = FakeWorkDB([])

        filter_definition_regex(db, re.compile("anything"))

        assert_not_skipped(db)
