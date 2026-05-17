"""Shared parso parsing helper for filters."""

from functools import cache
from pathlib import Path
from typing import Protocol

from parso import parse


class ParsoNode(Protocol):
    """Structural interface for a parso syntax tree node."""

    type: str
    """The node type string, e.g. ``'funcdef'``, ``'operator'``."""

    value: str
    """The token value for leaf nodes."""

    parent: "ParsoNode | None"
    """The parent node, or None for the root."""

    children: "list[ParsoNode]"
    """Child nodes (empty for leaves)."""

    start_pos: tuple[int, int]
    """1-based ``(line, column)`` start position of this node in the source."""

    def get_leaf_for_position(self, position: tuple[int, int]) -> "ParsoNode | None":
        """Return the leaf at the given 1-based (line, column) position."""
        ...

    def get_code(self) -> str:
        """Return the source text covered by this node."""
        ...


@cache
def parse_module(module_path: Path) -> ParsoNode:
    """Parse the source of a module and cache the resulting parso tree."""
    with module_path.open("rt") as handle:
        return parse(handle.read())
