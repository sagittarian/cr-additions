"""Definition-regex filter: keep only mutations matching a name pattern."""

import re

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.work_db import (
    WorkDBLike,
    apply_mutation_filter_without_pragma,
)


def is_definition_name_match(
    definition_name: str | None,
    pattern: re.Pattern[str],
) -> bool:
    r"""
    Return whether ``definition_name`` contains a substring matching ``pattern``.

    Uses :meth:`re.Pattern.search`, so the pattern only has to match somewhere
    inside ``definition_name`` (not the whole name). Anchor with ``^``/``\Z``
    if a full match is required.

    Returns False when ``definition_name`` is None so callers can treat
    missing names as non-matching without a separate guard.
    """
    return definition_name is not None and pattern.search(definition_name) is not None


def filter_definition_regex(work_db: WorkDBLike, pattern: re.Pattern[str]) -> None:
    r"""
    Skip mutations whose ``definition_name`` does not match ``pattern``.

    Matching uses :func:`re.Pattern.search`, so the pattern only has to match
    somewhere inside the name (e.g. ``foo`` matches ``barfoo`` and ``foobar``);
    anchor with ``^``/``\Z`` for a full match. A mutation is kept only when
    its ``definition_name`` is present and matches ``pattern``; mutations with
    a missing ``definition_name`` are skipped along with mutations whose name
    fails to match.
    """

    def _predicate(mutation: MutationSpec) -> bool:
        """Return whether the mutation's definition name should be filtered."""
        return not is_definition_name_match(mutation.definition_name, pattern)

    apply_mutation_filter_without_pragma(
        work_db,
        _predicate,
        "Filtered by definition regex (no match)",
    )
