"""SwapLenSum operator: swap the built-in names ``len`` and ``sum`` in calls."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators.swap_all_any import (
    _expr_assigns_name,
    _is_call_trailer,
)

_PAIR = {"len": "sum", "sum": "len"}
"""Swap mapping between len and sum."""


def _name_is_callee(name_node: pt.Name) -> bool:
    """Return True if name_node is immediately followed by a call trailer."""
    parent = name_node.parent
    if parent is None:
        return False  # pragma: no cover  # Name nodes always have a parent
    children = getattr(parent, "children", [])
    try:
        idx = children.index(name_node)
    except ValueError:
        return False  # pragma: no cover  # name_node came from parent.children
    if idx + 1 >= len(children):
        return False
    return _is_call_trailer(children[idx + 1])


def _module_rebinds(name: str, root: t.BaseNode) -> bool:
    """Return True if the module top-level contains an assignment to name."""
    for child in getattr(root, "children", []):
        if not (isinstance(child, pt.PythonNode) and child.type == "simple_stmt"):
            continue
        stmts = (s for s in child.children if isinstance(s, pt.ExprStmt))
        if any(_expr_assigns_name(s, name) for s in stmts):
            return True
    return False


class SwapLenSum(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Swap ``len(...)`` and ``sum(...)`` calls.

    Targets ``Name`` nodes with value ``len`` or ``sum`` that are used as the
    callee of a call expression.  Skips positions where the module contains a
    top-level assignment to the same name, to avoid mutating user-defined
    rebindings.

    Both directions are emitted as a simple name swap: ``len`` → ``sum`` and
    ``sum`` → ``len``.  This surfaces tests that do not distinguish counting
    elements from summing their values.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per len/sum call-callee name node."""
        if not isinstance(node, pt.Name):
            return
        if node.value not in _PAIR:
            return
        if not _name_is_callee(node):
            return
        root = node.get_root_node()
        if _module_rebinds(node.value, root):
            return
        yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace len with sum or sum with len."""
        if not isinstance(node, pt.Name):
            return node  # pragma: no cover  # mutation_positions guards this
        node.value = _PAIR[node.value]
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("len(x)\n", "sum(x)\n"),
            Example("sum(x)\n", "len(x)\n"),
        )
