"""Keyword-only marker filter: skip mutations of the bare ``*`` separator."""

from pathlib import Path

from cr_additions.utils.parso import parse_module
from cr_additions.utils.work_db import WorkDBLike, apply_position_filter


def is_keyword_only_marker(module_path: Path, line: int, column: int) -> bool:
    """
    Return whether the leaf at ``(line, column)`` is the bare ``*`` marker.

    The keyword-only marker appears in parso as an ``operator`` leaf with
    value ``*`` whose immediate parent is the ``parameters`` node. A
    ``*args`` parameter is wrapped in its own ``param`` node, correctly
    excluding it.
    """
    tree = parse_module(module_path)
    leaf = tree.get_leaf_for_position((line, column))
    if leaf is None or leaf.value != "*":
        return False
    parent = leaf.parent
    return parent is not None and parent.type == "parameters"


def filter_keyword_only(work_db: WorkDBLike) -> None:
    """Skip mutations at the bare ``*`` keyword-only parameter marker."""
    apply_position_filter(
        work_db,
        is_keyword_only_marker,
        "Filtered by keyword-only marker filter",
    )
