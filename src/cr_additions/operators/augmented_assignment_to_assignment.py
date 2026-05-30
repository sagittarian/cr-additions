"""AugmentedAssignmentToAssignment operator: converts x += y to x = y."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_AUGMENTED_ASSIGN_OPS = frozenset(
    ["+=", "-=", "*=", "/=", "//=", "%=", "**=", ">>=", "<<=", "|=", "&=", "^=", "@="]
)
"""All augmented assignment operator tokens."""


def _find_aug_op_in_stmt(node: t.BaseNode) -> pt.Operator | None:
    """
    Return the augmented-assign operator token in an ExprStmt, or None.

    Scans the direct children of an ``ExprStmt`` for an ``Operator`` node
    whose value is an augmented assignment operator.
    """
    if not isinstance(node, pt.ExprStmt):
        return None
    for child in node.children:
        if isinstance(child, pt.Operator) and child.value in _AUGMENTED_ASSIGN_OPS:
            return child
    return None


def _matching_aug_ops(node: pt.PythonNode) -> list[pt.Operator]:
    """Return all augmented-assign tokens in a simple_stmt node."""
    result = []
    for child in node.children:
        op_token = _find_aug_op_in_stmt(child)
        if op_token is not None:
            result.append(op_token)
    return result


class AugmentedAssignmentToAssignment(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Convert an augmented assignment to a plain assignment.

    Replaces the augmented-assign operator token (e.g. ``+=``) with ``=``,
    turning ``x += y`` into ``x = y``.  This removes the compound operation
    and tests whether the code depends on the accumulation semantics.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per augmented-assign operator token in a simple_stmt."""
        if not isinstance(node, pt.PythonNode) or node.type != "simple_stmt":
            return
        for op_token in _matching_aug_ops(node):
            yield (op_token.start_pos, op_token.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the index-th augmented-assign operator with ``=``."""
        if not isinstance(node, pt.PythonNode):
            return node
        op_token = _matching_aug_ops(node)[index]
        op_token.value = "="
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x += y\n", "x = y\n"),
            Example("x -= y\n", "x = y\n"),
        )
