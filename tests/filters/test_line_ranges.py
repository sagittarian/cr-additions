"""Tests for cr_additions.filters.line_ranges."""

from pathlib import Path

import pytest
from cosmic_ray.work_item import WorkerOutcome

from cr_additions.filters.line_ranges import (
    LineRangeSpec,
    _module_path_matches,
    _normalize_module_path,
    _parse_source_line_range,
    _SourceLineRange,
    filter_line_ranges,
    is_file_in_any_spec,
    is_in_line_range,
    parse_line_range_spec,
)
from tests.filters.conftest import FakeWorkDB, make_item, make_mutation


def line_range(start: int, end: int | None = None) -> _SourceLineRange:
    """Build an expected source line range for assertions."""
    return _SourceLineRange(start=start, end=start if end is None else end)


def line_range_spec(module_path: str, *raw_ranges: str) -> LineRangeSpec:
    """Build a line-range spec from concise range strings."""
    return LineRangeSpec(
        module_path=module_path,
        ranges=tuple(_parse_source_line_range(raw_range) for raw_range in raw_ranges),
    )


def assert_work_item_skipped(db: FakeWorkDB) -> None:
    """Assert that exactly one work item was marked skipped."""
    assert len(db.results) == 1
    assert next(iter(db.results.values())).worker_outcome == WorkerOutcome.SKIPPED


def assert_work_item_kept(db: FakeWorkDB) -> None:
    """Assert that no skip result was recorded for the work item."""
    assert db.results == {}


class TestSourceLineRange:
    """Tests for _SourceLineRange.contains."""

    @pytest.mark.parametrize("line", [5, 7, 10])
    def test_contains_lines_inside_inclusive_range(self, line: int) -> None:
        """Include the start, interior, and end lines."""
        assert line_range(5, 10).contains(line)

    @pytest.mark.parametrize("line", [4, 11])
    def test_does_not_contain_lines_outside_inclusive_range(self, line: int) -> None:
        """Exclude lines before the start and after the end."""
        assert not line_range(5, 10).contains(line)

    def test_single_line_range_contains_only_that_line(self) -> None:
        """Treat a range with the same start and end as one line."""
        source_line_range = line_range(3)

        assert source_line_range.contains(3)
        assert not source_line_range.contains(2)
        assert not source_line_range.contains(4)


class TestNormalizeModulePath:
    """Tests for _normalize_module_path."""

    @pytest.mark.parametrize(
        ("module_path", "expected"),
        [
            pytest.param("./foo/bar.py", "foo/bar.py", id="dot-slash-string"),
            pytest.param("foo/bar.py", "foo/bar.py", id="plain-string"),
            pytest.param(Path("./foo/bar.py"), "foo/bar.py", id="path-object"),
        ],
    )
    def test_normalizes_module_path(
        self, module_path: str | Path, expected: str
    ) -> None:
        """Return a stable relative-looking module path."""
        assert _normalize_module_path(module_path) == expected


class TestModulePathMatches:
    """Tests for _module_path_matches."""

    @pytest.mark.parametrize(
        ("spec_path", "module_path"),
        [
            pytest.param("foo/bar.py", Path("foo/bar.py"), id="exact"),
            pytest.param(
                "foo/bar.py",
                Path("src/pkg/foo/bar.py"),
                id="suffix-with-segment-boundary",
            ),
        ],
    )
    def test_matches_exact_paths_or_segment_suffixes(
        self, spec_path: str, module_path: Path
    ) -> None:
        """Match exact paths and suffixes at path-segment boundaries."""
        assert _module_path_matches(spec_path, module_path)

    @pytest.mark.parametrize(
        ("spec_path", "module_path"),
        [
            pytest.param("foo/bar.py", Path("foo/baz.py"), id="unrelated"),
            pytest.param(
                "bar.py",
                Path("foobar.py"),
                id="partial-segment",
            ),
        ],
    )
    def test_does_not_match_unrelated_paths_or_partial_segments(
        self, spec_path: str, module_path: Path
    ) -> None:
        """Reject unrelated paths and partial path-segment suffixes."""
        assert not _module_path_matches(spec_path, module_path)


class TestParseSourceLineRange:
    """Tests for _parse_source_line_range."""

    @pytest.mark.parametrize(
        ("raw_range", "expected"),
        [
            pytest.param("5", line_range(5), id="single-line"),
            pytest.param("3-7", line_range(3, 7), id="inclusive-range"),
            pytest.param("1-1", line_range(1), id="equal-start-and-end"),
            pytest.param("5-5", line_range(5), id="larger-equal-start-and-end"),
            pytest.param("1", line_range(1), id="smallest-valid-line"),
        ],
    )
    def test_parses_valid_line_ranges(
        self, raw_range: str, expected: _SourceLineRange
    ) -> None:
        """Parse a valid line number or inclusive range."""
        assert _parse_source_line_range(raw_range) == expected

    @pytest.mark.parametrize(
        ("raw_range", "message"),
        [
            pytest.param("0", "positive", id="zero-line"),
            pytest.param("-1", "positive", id="negative-line"),
            pytest.param("0-5", "positive", id="zero-start"),
            pytest.param("5-0", "positive", id="zero-end"),
            pytest.param(
                "10-5",
                "greater than or equal",
                id="reversed-range",
            ),
            pytest.param("abc", "invalid literal", id="non-integer"),
        ],
    )
    def test_rejects_invalid_line_ranges(self, raw_range: str, message: str) -> None:
        """Raise ValueError when a line range is malformed."""
        with pytest.raises(ValueError, match=message):
            _parse_source_line_range(raw_range)


class TestParseLineRangeSpec:
    """Tests for parse_line_range_spec."""

    @pytest.mark.parametrize(
        ("raw_spec", "expected_module_path", "expected_ranges"),
        [
            pytest.param(
                "foo.py:5",
                "foo.py",
                (line_range(5),),
                id="single-line",
            ),
            pytest.param(
                "foo.py:1-10,20,30-40",
                "foo.py",
                (line_range(1, 10), line_range(20), line_range(30, 40)),
                id="multiple-ranges",
            ),
            pytest.param(
                "fo:o.py:1-5",
                "fo:o.py",
                (line_range(1, 5),),
                id="colon-in-file-path",
            ),
            pytest.param(
                "  foo.py  : 5 , 10 ",
                "foo.py",
                (line_range(5), line_range(10)),
                id="whitespace-trimmed",
            ),
        ],
    )
    def test_parses_valid_specs(
        self,
        raw_spec: str,
        expected_module_path: str,
        expected_ranges: tuple[_SourceLineRange, ...],
    ) -> None:
        """Parse a valid file path and one or more line ranges."""
        spec = parse_line_range_spec(raw_spec)

        assert spec.module_path == expected_module_path
        assert spec.ranges == expected_ranges

    @pytest.mark.parametrize(
        ("raw_spec", "message"),
        [
            pytest.param("foo.py", "FILE:RANGES", id="missing-colon"),
            pytest.param(":5", "file path", id="empty-file"),
            pytest.param("foo.py:", "at least one", id="empty-ranges"),
            pytest.param("foo.py:1,", "at least one", id="trailing-comma"),
        ],
    )
    def test_rejects_invalid_specs(self, raw_spec: str, message: str) -> None:
        """Raise ValueError when a line-range spec is malformed."""
        with pytest.raises(ValueError, match=message):
            parse_line_range_spec(raw_spec)


class TestIsInLineRange:
    """Tests for is_in_line_range."""

    def test_matches_spec(self) -> None:
        """Return True when the module path and line match a spec."""
        specs = (line_range_spec("foo.py", "1-10"),)

        assert is_in_line_range(Path("foo.py"), 5, specs)

    def test_matches_later_range_in_spec(self) -> None:
        """Return True when any range in a matching spec contains the line."""
        specs = (line_range_spec("foo.py", "1-5", "10-20"),)

        assert is_in_line_range(Path("foo.py"), 15, specs)

    def test_matches_later_spec(self) -> None:
        """Return True when any spec matches the module path and line."""
        specs = (
            line_range_spec("bar.py", "1-100"),
            line_range_spec("foo.py", "1-10"),
        )

        assert is_in_line_range(Path("foo.py"), 5, specs)

    def test_no_specs(self) -> None:
        """Return False when there are no specs."""
        assert not is_in_line_range(Path("foo.py"), 5, ())

    def test_line_outside_range(self) -> None:
        """Return False when the line is outside all spec ranges."""
        specs = (line_range_spec("foo.py", "1-5"),)

        assert not is_in_line_range(Path("foo.py"), 10, specs)

    def test_file_not_in_any_spec(self) -> None:
        """Return False when the module path is not covered by any spec."""
        specs = (line_range_spec("bar.py", "1-100"),)

        assert not is_in_line_range(Path("foo.py"), 5, specs)


class TestIsFileInAnySpec:
    """Tests for is_file_in_any_spec."""

    def test_exactly_named_file(self) -> None:
        """Return True when a spec names the module path exactly."""
        specs = (line_range_spec("foo.py", "1-10"),)

        assert is_file_in_any_spec(Path("foo.py"), specs)

    def test_segment_suffix_match(self) -> None:
        """Return True when a spec path is a segment suffix of the module path."""
        specs = (line_range_spec("foo/bar.py", "1-10"),)

        assert is_file_in_any_spec(Path("src/pkg/foo/bar.py"), specs)

    def test_unnamed_file(self) -> None:
        """Return False when no spec names the module path."""
        specs = (line_range_spec("foo.py", "1-10"),)

        assert not is_file_in_any_spec(Path("bar.py"), specs)

    def test_empty_specs(self) -> None:
        """Return False when there are no specs."""
        assert not is_file_in_any_spec(Path("foo.py"), ())

    def test_named_file_outside_all_ranges_still_matches(self) -> None:
        """Match on file name alone; lines are ignored even when out of range."""
        specs = (line_range_spec("foo.py", "1-10"),)

        # The file is named even though a line like 999 lies outside every range.
        assert is_file_in_any_spec(Path("foo.py"), specs)


class TestFilterLineRanges:
    """Tests for filter_line_ranges."""

    def test_skips_items_outside_spec(self) -> None:
        """Skip items whose mutations fall outside all specs."""
        item = make_item(make_mutation("foo.py", 20))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("foo.py", "1-10"),))

        assert_work_item_skipped(db)

    def test_skips_items_outside_spec_with_pragma(self, tmp_path: Path) -> None:
        """Skip items outside the specs even when their source line has a pragma."""
        src = tmp_path / "foo.py"
        src.write_text("x = 1  # pragma: mutate\n")
        item = make_item(make_mutation(str(src), 1))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec(str(src), "2-10"),))

        assert_work_item_skipped(db)

    def test_keeps_items_inside_spec(self) -> None:
        """Keep items whose mutations fall inside a spec."""
        item = make_item(make_mutation("foo.py", 5))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("foo.py", "1-10"),))

        assert_work_item_kept(db)

    def test_keeps_items_in_unspecified_file(self) -> None:
        """Keep items in files not named by any spec."""
        item = make_item(make_mutation("bar.py", 5))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("foo.py", "1-100"),))

        assert_work_item_kept(db)

    def test_keeps_mutation_in_unnamed_file_when_other_file_specced(self) -> None:
        """Keep a mutation in file B when specs name only file A."""
        item = make_item(make_mutation("b.py", 999))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("a.py", "1-10"),))

        assert_work_item_kept(db)

    def test_skips_mutation_in_named_file_outside_its_ranges(self) -> None:
        """Skip a mutation in named file A when it is outside file A's ranges."""
        item = make_item(make_mutation("a.py", 50))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("a.py", "1-10"),))

        assert_work_item_skipped(db)

    def test_keeps_mutation_in_named_file_inside_its_range(self) -> None:
        """Keep a mutation in named file A when it is inside file A's range."""
        item = make_item(make_mutation("a.py", 5))
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("a.py", "1-10"),))

        assert_work_item_kept(db)

    def test_item_kept_when_any_mutation_in_range(self) -> None:
        """Keep an item when at least one mutation is inside a spec."""
        item = make_item(
            make_mutation("foo.py", 5),
            make_mutation("foo.py", 20),
        )
        db = FakeWorkDB([item])

        filter_line_ranges(db, (line_range_spec("foo.py", "1-10"),))

        assert_work_item_kept(db)
