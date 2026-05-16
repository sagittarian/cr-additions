"""CLI for applying Cosmic Ray mutation filters to a session database."""

import logging
import re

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


def _build_selected_filters(
    filter_name: str,
    line_range_specs: tuple[LineRangeSpec, ...],
    definition_regex: re.Pattern[str] | None,
    log_receiver_names: tuple[str, ...] = (),
) -> list[FilterApplier]:
    """Return the filter functions selected by the CLI arguments."""
    if filter_name == "all":
        selected: list[FilterApplier] = [
            _build_named_filter(name, log_receiver_names) for name in FILTERS
        ]
        if line_range_specs:
            selected.append(
                lambda work_db: filter_line_ranges(work_db, line_range_specs)
            )
        if definition_regex is not None:
            selected.append(
                lambda work_db: filter_definition_regex(work_db, definition_regex)
            )
        return selected

    if filter_name == "line-ranges":
        return [lambda work_db: filter_line_ranges(work_db, line_range_specs)]

    if filter_name == "definition-regex":
        if definition_regex is None:  # pragma: no cover
            return []
        return [lambda work_db: filter_definition_regex(work_db, definition_regex)]

    return [_build_named_filter(filter_name, log_receiver_names)]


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
        "Restrict mutations to FILE at the comma-separated lines or inclusive "
        "ranges given (e.g. 'src/foo.py:1-113,150'). Repeat for multiple files."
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

    if filter_name == "line-ranges" and not line_range_specs:
        raise click.UsageError(
            "line-ranges requires at least one --line-range FILE:RANGES"
        )
    if filter_name == "definition-regex" and compiled_regex is None:
        raise click.UsageError("definition-regex requires --definition-regex REGEX")
    if log_receivers and filter_name not in ("logging", "all"):
        raise click.UsageError("--log-receiver can only be used with logging or all")

    selected = _build_selected_filters(
        filter_name, line_range_specs, compiled_regex, log_receivers
    )

    with use_db(session) as work_db:
        for filter_func in selected:
            filter_func(work_db)
