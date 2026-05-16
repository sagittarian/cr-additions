"""Top-level filter: skip mutations outside any function or class body."""

from pathlib import Path

from cr_additions.utils.parso import ParsoNode, parse_module
from cr_additions.utils.work_db import WorkDBLike, apply_position_filter


def is_top_level(module_path: Path, line: int, column: int) -> bool:
    """
    Return whether the given position is at module top level.

    A position is at top level when no enclosing parso node is a function
    or class definition.  Returns False when the position lies outside the
    parsed source so an unresolvable position is not falsely classified as
    top-level (which would cause the mutation to be skipped).
    """
    tree = parse_module(module_path)
    try:
        leaf = tree.get_leaf_for_position((line, column))
    except ValueError:
        return False
    if leaf is None:
        return False

    node: ParsoNode | None = leaf
    while node is not None:
        if node.type in ("funcdef", "classdef"):
            return False
        node = node.parent
    return True


def filter_top_level(work_db: WorkDBLike) -> None:
    """Skip mutations that occur at module top level."""
    apply_position_filter(work_db, is_top_level, "Filtered by top-level filter")
