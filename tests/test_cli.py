"""Tests for cr_additions._cli."""

import re
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from click.testing import CliRunner
from pytest_mock import MockerFixture

from cr_additions._cli import (
    AllFilters,
    DefinitionRegex,
    LineRanges,
    NamedFilter,
    _compile_definition_regex,
    _parse_line_range_specs,
    filter_,
)
from cr_additions.filters import FILTERS
from cr_additions.filters.line_ranges import LineRangeSpec
from tests.filters.conftest import FakeWorkDB, assert_skipped, make_item, make_mutation

_TWO_SPECS = 2
"""Expected count of specs when two are provided."""


@contextmanager
def _fake_use_db(session: str) -> Generator[MagicMock, None, None]:
    """Yield a fake work_db for testing."""
    yield MagicMock()


class TestParseLineRangeSpecs:
    """Tests for _parse_line_range_specs."""

    def test_empty_returns_empty(self) -> None:
        """Passing an empty tuple returns an empty tuple."""
        assert _parse_line_range_specs(()) == ()

    def test_single_spec_is_parsed(self) -> None:
        """A single spec string is parsed into a tuple with one entry."""
        specs = _parse_line_range_specs(("m.py:1-10",))
        assert len(specs) == 1
        assert isinstance(specs[0], LineRangeSpec)

    def test_multiple_specs_are_parsed(self) -> None:
        """Multiple spec strings yield multiple entries."""
        specs = _parse_line_range_specs(("m.py:1-10", "n.py:5"))
        assert len(specs) == _TWO_SPECS

    def test_invalid_spec_raises_value_error(self) -> None:
        """An invalid spec raises ValueError."""
        with pytest.raises(ValueError, match="FILE:RANGES"):
            _parse_line_range_specs(("bad-format",))


class TestCompileDefinitionRegex:
    """Tests for _compile_definition_regex."""

    def test_none_returns_none(self) -> None:
        """Passing None returns None."""
        assert _compile_definition_regex(None) is None

    def test_valid_pattern_compiles(self) -> None:
        """A valid pattern string is compiled into a Pattern."""
        pattern = _compile_definition_regex("^test_")
        assert isinstance(pattern, re.Pattern)

    def test_invalid_pattern_raises_re_error(self) -> None:
        """An invalid regex pattern raises re.error."""
        with pytest.raises(re.error):
            _compile_definition_regex("[invalid")


class TestFilterArgs:
    """Tests for FilterArgs dataclasses."""

    def test_named_filter_yields_filter_function(self) -> None:
        """NamedFilter.filters() yields the corresponding filter function."""
        assert list(NamedFilter("top-level", ()).filters()) == [FILTERS["top-level"]]

    def test_all_includes_all_named_filters(self) -> None:
        """AllFilters.filters() yields all named filters."""
        result = list(AllFilters((), None, ()).filters())
        for func in FILTERS.values():
            assert func in result

    def test_all_with_line_ranges_adds_filter(self) -> None:
        """AllFilters with line range specs includes an extra line-ranges applier."""
        specs = _parse_line_range_specs(("m.py:1-10",))
        result = list(AllFilters(specs, None, ()).filters())
        assert len(result) == len(FILTERS) + 1

    def test_all_with_definition_regex_adds_filter(self) -> None:
        """AllFilters with a definition regex includes an extra applier."""
        result = list(AllFilters((), re.compile("^test"), ()).filters())
        assert len(result) == len(FILTERS) + 1

    def test_line_ranges_yields_single_filter(self) -> None:
        """LineRanges.filters() yields a single callable."""
        specs = _parse_line_range_specs(("m.py:1-5",))
        assert len(list(LineRanges(specs).filters())) == 1

    def test_definition_regex_yields_single_filter(self) -> None:
        """DefinitionRegex.filters() yields a single callable."""
        assert len(list(DefinitionRegex(re.compile("^test")).filters())) == 1

    def test_named_logging_filter_accepts_extra_receiver_names(
        self, tmp_path: Path
    ) -> None:
        """NamedFilter for logging with extra receiver names applies the filter."""
        source_path = tmp_path / "m.py"
        source_path.write_text('audit_log.info("x %s", val)\n')
        item = make_item(make_mutation(str(source_path), 1, start_col=15))
        db = FakeWorkDB([item])

        filters = list(NamedFilter("logging", ("audit_log",)).filters())
        filters[0](db)

        assert_skipped(db)

    def test_all_wraps_only_logging_for_extra_receiver_names(self) -> None:
        """AllFilters passes configured receiver names only to the logging filter."""
        result = list(AllFilters((), None, ("audit_log",)).filters())

        for filter_name, filter_func in zip(FILTERS, result, strict=True):
            if filter_name == "logging":
                assert filter_func is not FILTERS[filter_name]
            else:
                assert filter_func is FILTERS[filter_name]


class TestFilterCommand:
    """Tests for filter_ (CLI entry point)."""

    def test_single_filter_invokes_db(self, mocker: MockerFixture) -> None:
        """Running a single named filter calls use_db and the filter."""
        mock_use_db = mocker.patch(
            "cr_additions._cli.use_db",
            side_effect=_fake_use_db,
        )
        mocker.patch(
            "cr_additions._cli.FILTERS",
            {"top-level": MagicMock()},
        )
        CliRunner().invoke(filter_, ["top-level", "session.sqlite"])
        mock_use_db.assert_called_once_with("session.sqlite")

    def test_returns_zero_on_success(self, mocker: MockerFixture) -> None:
        """Main exits with code 0 on a successful run."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(filter_, ["top-level", "session.sqlite"])
        assert result.exit_code == 0

    def test_line_ranges_requires_flag(self, mocker: MockerFixture) -> None:
        """'line-ranges' without --line-range exits with a non-zero code."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(filter_, ["line-ranges", "session.sqlite"])
        assert result.exit_code != 0

    def test_definition_regex_requires_flag(self, mocker: MockerFixture) -> None:
        """'definition-regex' without --definition-regex exits with a non-zero code."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(filter_, ["definition-regex", "session.sqlite"])
        assert result.exit_code != 0

    def test_invalid_line_range_exits_with_error(self, mocker: MockerFixture) -> None:
        """An invalid --line-range format exits with a non-zero code."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(
            filter_, ["line-ranges", "session.sqlite", "--line-range", "badformat"]
        )
        assert result.exit_code != 0

    def test_invalid_regex_exits_with_error(self, mocker: MockerFixture) -> None:
        """An invalid --definition-regex exits with a non-zero code."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(
            filter_,
            [
                "definition-regex",
                "session.sqlite",
                "--definition-regex",
                "[invalid",
            ],
        )
        assert result.exit_code != 0

    def test_log_receiver_requires_logging_filter(self, mocker: MockerFixture) -> None:
        """--log-receiver is rejected when the logging filter is not selected."""
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        result = CliRunner().invoke(
            filter_,
            ["top-level", "session.sqlite", "--log-receiver", "audit_log"],
        )
        assert result.exit_code != 0
        assert "--log-receiver can only be used with logging or all" in result.output

    def test_log_receiver_configures_logging_filter(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """--log-receiver configures the logging filter from the CLI."""
        source_path = tmp_path / "m.py"
        source_path.write_text('audit_log.info("x %s", val)\n')
        item = make_item(make_mutation(str(source_path), 1, start_col=15))
        db = FakeWorkDB([item])

        @contextmanager
        def _fake_custom_db(session: str) -> Generator[FakeWorkDB, None, None]:
            """Yield the fake work_db configured for this test."""
            yield db

        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_custom_db)
        result = CliRunner().invoke(
            filter_,
            ["logging", "session.sqlite", "--log-receiver", "audit_log"],
        )

        assert result.exit_code == 0
        assert_skipped(db)

    def test_all_filter_runs_all(self, mocker: MockerFixture) -> None:
        """'all' with no extra flags runs all named filters."""
        filter_mock = MagicMock()
        mocker.patch(
            "cr_additions._cli.FILTERS",
            {"top-level": filter_mock},
        )
        mocker.patch("cr_additions._cli.use_db", side_effect=_fake_use_db)
        CliRunner().invoke(filter_, ["all", "session.sqlite"])
        filter_mock.assert_called_once()
