"""SwapAllAny operator: swap the built-in names ``all`` and ``any`` in calls."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_PAIR = {"all": "any", "any": "all"}
"""Swap mapping between all and any."""


def _is_call_trailer(node: t.BaseNode) -> bool:
    """Return True if node is a call trailer (starts with '(')."""
    if not (isinstance(node, pt.PythonNode) and node.type == "trailer"):
        return False
    children = node.children
    return (
        bool(children)
        and isinstance(children[0], pt.Operator)
        and children[0].value == "("
    )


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


def _expr_assigns_name(stmt: pt.ExprStmt, name: str) -> bool:
    """Return True if stmt is a plain assignment whose LHS is name."""
    lhs = stmt.children[0] if stmt.children else None
    if not (isinstance(lhs, pt.Name) and lhs.value == name):
        return False
    return any(isinstance(c, pt.Operator) and c.value == "=" for c in stmt.children)


def _module_rebinds(name: str, root: t.BaseNode) -> bool:
    """Return True if the module top-level contains an assignment to name."""
    for child in getattr(root, "children", []):
        if not (isinstance(child, pt.PythonNode) and child.type == "simple_stmt"):
            continue
        stmts = (s for s in child.children if isinstance(s, pt.ExprStmt))
        if any(_expr_assigns_name(s, name) for s in stmts):
            return True
    return False


class SwapAllAny(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Swap ``all(...)`` and ``any(...)`` calls.

    Targets ``Name`` nodes with value ``all`` or ``any`` that are used as the
    callee of a call expression.  Skips positions where the module contains a
    top-level assignment to the same name, to avoid mutating user-defined
    rebindings.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per all/any call-callee name node."""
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
        """Replace all with any or any with all."""
        if not isinstance(node, pt.Name):
            return node  # pragma: no cover  # mutation_positions guards this
        node.value = _PAIR[node.value]
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("all(x)\n", "any(x)\n"),
            Example("any(x)\n", "all(x)\n"),
        )
