"""CLI for applying Cosmic Ray mutation filters to a session database."""

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TypeAlias

import click
from cosmic_ray.work_db import use_db

from cr_additions.filters import FILTER_CHOICES, FILTERS, FilterApplier
from cr_additions.filters.definition_regex import filter_definition_regex
from cr_additions.filters.line_ranges import (
    LineRangeSpec,
    filter_line_ranges,
    parse_line_range_spec,
)
from cr_additions.filters.log_calls import filter_logging
from cr_additions.utils.work_db import WorkDBLike

_LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
"""Valid logging level names accepted by the --verbosity option."""


def _parse_line_range_specs(raw_specs: tuple[str, ...]) -> tuple[LineRangeSpec, ...]:
    """Parse all line-range arguments into filter specs."""
    return tuple(parse_line_range_spec(raw_spec) for raw_spec in raw_specs)


def _compile_definition_regex(raw_pattern: str | None) -> re.Pattern[str] | None:
    """Compile the definition-name regex argument when one is provided."""
    if raw_pattern is None:
        return None
    return re.compile(raw_pattern)


def _build_logging_filter(log_receiver_names: tuple[str, ...]) -> FilterApplier:
    """Return a logging filter configured with additional receiver names."""

    def _apply_logging_filter(work_db: WorkDBLike) -> None:
        """Apply the logging filter with configured receiver names."""
        filter_logging(work_db, extra_receiver_names=log_receiver_names)

    return _apply_logging_filter


def _build_named_filter(
    filter_name: str,
    log_receiver_names: tuple[str, ...],
) -> FilterApplier:
    """Return the selected named filter with any relevant CLI configuration."""
    if filter_name == "logging" and log_receiver_names:
        return _build_logging_filter(log_receiver_names)
    return FILTERS[filter_name]


@dataclass
class LineRanges:
    line_range_specs: tuple[LineRangeSpec, ...]

    def filters(self) -> Iterator[FilterApplier]:
        yield lambda work_db: filter_line_ranges(work_db, self.line_range_specs)


@dataclass
class DefinitionRegex:
    definition_regex: re.Pattern[str]

    def filters(self) -> Iterator[FilterApplier]:
        yield lambda work_db: filter_definition_regex(work_db, self.definition_regex)


@dataclass
class NamedFilter:
    name: str
    log_receiver_names: tuple[str, ...]

    def filters(self) -> Iterator[FilterApplier]:
        yield _build_named_filter(self.name, self.log_receiver_names)


@dataclass
class AllFilters:
    line_range_specs: tuple[LineRangeSpec, ...] | None
    definition_regex: re.Pattern[str] | None
    log_receiver_names: tuple[str, ...]

    def filters(self) -> Iterator[FilterApplier]:
        for name in FILTERS:
            yield _build_named_filter(name, self.log_receiver_names)
        if self.line_range_specs:
            yield from LineRanges(self.line_range_specs).filters()
        if self.definition_regex is not None:
            yield from DefinitionRegex(self.definition_regex).filters()


FilterArgs: TypeAlias = LineRanges | DefinitionRegex | NamedFilter | AllFilters


def _build_filter_args(
    filter_name: str,
    line_range_specs: tuple[LineRangeSpec, ...],
    compiled_regex: re.Pattern[str] | None,
    log_receivers: tuple[str, ...],
) -> FilterArgs:
    """Build the FilterArgs for the selected filter, validating filter-specific args."""
    if filter_name == "all":
        return AllFilters(line_range_specs, compiled_regex, log_receivers)
    if filter_name == "line-ranges":
        if not line_range_specs:
            raise click.UsageError(
                "line-ranges requires at least one --line-range FILE:RANGES"
            )
        return LineRanges(line_range_specs)
    if filter_name == "definition-regex":
        if compiled_regex is None:
            raise click.UsageError("definition-regex requires --definition-regex REGEX")
        return DefinitionRegex(compiled_regex)
    return NamedFilter(filter_name, log_receivers)


@click.group()
def app() -> None:
    """CLI tools for the Cosmic Ray mutation testing framework."""


@app.command("filter")
@click.argument("filter_name", metavar="FILTER", type=click.Choice(FILTER_CHOICES))
@click.argument("session")
@click.option(
    "--line-range",
    "line_ranges",
    multiple=True,
    metavar="FILE:RANGES",
    help=(
        "Restrict mutations in FILE to the comma-separated lines or inclusive "
        "ranges given (e.g. 'src/foo.py:1-113,150'). Repeat for multiple files. "
        "Files without a --line-range are left untouched."
    ),
)
@click.option(
    "--definition-regex",
    "definition_regex",
    default=None,
    metavar="REGEX",
    help=(
        "Skip mutations whose definition_name does not match REGEX. "
        "Matching uses re.search, so REGEX only has to match somewhere "
        "inside the name (e.g. 'foo' matches 'barfoo' and 'foobar'); "
        "anchor with ^ or \\Z for a full match."
    ),
)
@click.option(
    "--log-receiver",
    "log_receivers",
    multiple=True,
    metavar="NAME",
    help="Treat NAME as an additional logging receiver. Repeat for multiple names.",
)
@click.option(
    "--verbosity",
    default="WARNING",
    type=click.Choice(_LOG_LEVELS),
    help="Logging level (default: WARNING).",
)
# Keep Click's callback signature aligned with the declared CLI parameters.
def filter_(  # noqa: PLR0913
    filter_name: str,
    session: str,
    line_ranges: tuple[str, ...],
    definition_regex: str | None,
    log_receivers: tuple[str, ...],
    verbosity: str,
) -> None:
    """Apply Cosmic Ray mutation filters to SESSION using the named FILTER."""
    logging.basicConfig(level=getattr(logging, verbosity))

    try:
        line_range_specs = _parse_line_range_specs(line_ranges)
        compiled_regex = _compile_definition_regex(definition_regex)
    except (ValueError, re.error) as error:
        raise click.UsageError(str(error)) from error

    if log_receivers and filter_name not in ("logging", "all"):
        raise click.UsageError("--log-receiver can only be used with logging or all")

    filter_args = _build_filter_args(
        filter_name, line_range_specs, compiled_regex, log_receivers
    )

    with use_db(session) as work_db:
        for filter_func in filter_args.filters():
            filter_func(work_db)
