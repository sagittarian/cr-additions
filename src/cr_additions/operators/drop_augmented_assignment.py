"""DropAugmentedAssignment operator: removes augmented assignment statements."""

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example

from cr_additions.operators._stmt_utils import DropSimpleStmt

_AUGMENTED_ASSIGN_OPS = frozenset(
    ["+=", "-=", "*=", "/=", "//=", "%=", "**=", ">>=", "<<=", "|=", "&=", "^=", "@="]
)
"""All augmented assignment operator tokens."""


def _is_augmented_assignment(node: t.BaseNode) -> bool:
    """
    Return True if node is an augmented assignment ExprStmt.

    Augmented assignments have the form ``x += y`` — an ``ExprStmt`` whose
    second child is an ``Operator`` with a value like ``+=``, ``-=``, etc.
    """
    if not isinstance(node, pt.ExprStmt):
        return False
    return any(
        isinstance(child, pt.Operator) and child.value in _AUGMENTED_ASSIGN_OPS
        for child in node.children
    )


class DropAugmentedAssignment(DropSimpleStmt):
    """
    Remove an augmented assignment statement (``x += y``, ``x //= y``, etc.).

    Uses the same drop/pass/semicolon machinery as ``DropAssignment``.  All
    standard augmented assignment operators are targeted:
    ``+= -= *= /= //= %= **= >>= <<= |= &= ^= @=``.
    """

    def _is_target(self, node: t.BaseNode) -> bool:
        """Return True if node is an augmented assignment."""
        return _is_augmented_assignment(node)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x += y\n", ""),
            Example("x += y; z -= w\n", "z -= w\n"),
            Example("x += y; z -= w\n", "x += y\n", occurrence=1),
        )
