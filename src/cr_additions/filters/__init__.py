"""Cosmic Ray mutation filters."""

from cr_additions.filters.definition_regex import filter_definition_regex
from cr_additions.filters.enum_comparison import filter_enum_comparison
from cr_additions.filters.keyword_only import filter_keyword_only
from cr_additions.filters.line_ranges import filter_line_ranges
from cr_additions.filters.literal_comparison import filter_literal_comparison
from cr_additions.filters.log_calls import filter_logging
from cr_additions.filters.spor import filter_spor
from cr_additions.filters.top_level import filter_top_level
from cr_additions.filters.type_annotation_bitor import filter_type_annotation_bitor
from cr_additions.utils.work_db import FilterApplier

FILTERS: dict[str, FilterApplier] = {
    "top-level": filter_top_level,
    "keyword-only": filter_keyword_only,
    "logging": filter_logging,
    "spor": filter_spor,
    "type-annotation-bitor": filter_type_annotation_bitor,
    "enum-comparison": filter_enum_comparison,
    "literal-comparison": filter_literal_comparison,
}
"""Named filters that take only a work_db argument."""

FILTER_CHOICES: tuple[str, ...] = (
    *FILTERS.keys(),
    "line-ranges",
    "definition-regex",
    "all",
)
"""All valid filter names for the CLI."""

__all__ = [
    "FILTERS",
    "FILTER_CHOICES",
    "FilterApplier",
    "filter_definition_regex",
    "filter_enum_comparison",
    "filter_keyword_only",
    "filter_line_ranges",
    "filter_literal_comparison",
    "filter_logging",
    "filter_spor",
    "filter_top_level",
    "filter_type_annotation_bitor",
]
