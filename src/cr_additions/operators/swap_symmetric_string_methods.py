"""SwapSymmetricStringMethods: swap paired string-method names in calls."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_PAIRS: dict[str, str] = {
    "lower": "upper",
    "upper": "lower",
    "lstrip": "rstrip",
    "rstrip": "lstrip",
    "find": "rfind",
    "rfind": "find",
    "ljust": "rjust",
    "rjust": "ljust",
    "index": "rindex",
    "rindex": "index",
    "removeprefix": "removesuffix",
    "removesuffix": "removeprefix",
    "partition": "rpartition",
    "rpartition": "partition",
    "split": "rsplit",
    "rsplit": "split",
}
"""Mapping from each method name to its symmetric counterpart."""


def _has_call_trailer_after(parent: pt.PythonNode, attr_trailer: pt.PythonNode) -> bool:
    """Return True if the sibling after attr_trailer in parent is a call trailer."""
    gp_children = parent.children
    try:
        attr_idx = gp_children.index(attr_trailer)
    except ValueError:
        return False  # pragma: no cover  # attr_trailer is always in parent.children
    if attr_idx + 1 >= len(gp_children):
        return False
    next_t = gp_children[attr_idx + 1]
    if not (isinstance(next_t, pt.PythonNode) and next_t.type == "trailer"):
        return False  # pragma: no cover  # atom_expr children are always trailers
    c = next_t.children
    return bool(c) and isinstance(c[0], pt.Operator) and c[0].value == "("


def _is_method_call_name(name_node: pt.Name) -> bool:
    """Return True if name_node is the method name in an attribute-call trailer."""
    parent = name_node.parent
    if not (isinstance(parent, pt.PythonNode) and parent.type == "trailer"):
        return False
    trailer_children = parent.children
    if not (
        len(trailer_children) == 2  # noqa: PLR2004  # '.' + name
        and isinstance(trailer_children[0], pt.Operator)
        and trailer_children[0].value == "."
    ):
        return False
    grandparent = parent.parent
    if not isinstance(grandparent, pt.PythonNode):
        return False  # pragma: no cover  # attr trailers always live in atom_expr
    return _has_call_trailer_after(grandparent, parent)


class SwapSymmetricStringMethods(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Swap paired string-method names in method calls.

    Targets ``Name`` nodes that are the method name in a ``receiver.method(…)``
    attribute-call expression, where the name is one of a symmetric pair:
    ``lower``/``upper``, ``lstrip``/``rstrip``, ``find``/``rfind``,
    ``ljust``/``rjust``, ``index``/``rindex``, ``removeprefix``/``removesuffix``,
    ``partition``/``rpartition``, and ``split``/``rsplit``.

    No type information is used, so this operator matches any receiver that
    exposes these method names, not only ``str``.  Surviving mutants that result
    from non-string receivers represent genuine test gaps.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per symmetric method name in a method call."""
        if not isinstance(node, pt.Name):
            return
        if node.value not in _PAIRS:
            return
        if not _is_method_call_name(node):
            return
        yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the method name with its symmetric counterpart."""
        if not isinstance(node, pt.Name):
            return node  # pragma: no cover  # mutation_positions guards this
        node.value = _PAIRS[node.value]
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("s.lower()\n", "s.upper()\n"),
            Example("s.lstrip()\n", "s.rstrip()\n"),
        )
