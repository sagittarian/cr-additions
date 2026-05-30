"""SwapAugmentedAssignment operator family: swap augmented assignment operators."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_OPS = ["+=", "-=", "*=", "/=", "//=", "%=", "**=", ">>=", "<<=", "|=", "&=", "^="]
"""All augmented assignment operators subject to swapping (matmul @= excluded)."""

_OP_NAMES = {
    "+=": "AddEq",
    "-=": "SubEq",
    "*=": "MulEq",
    "/=": "DivEq",
    "//=": "FloorDivEq",
    "%=": "ModEq",
    "**=": "PowEq",
    ">>=": "RShiftEq",
    "<<=": "LShiftEq",
    "|=": "OrEq",
    "&=": "AndEq",
    "^=": "XorEq",
}
"""Human-readable name for each augmented assignment operator token."""


def _find_aug_op(node: t.BaseNode, from_op: str) -> pt.Operator | None:
    """
    Return the augmented-assign operator token matching ``from_op``, or None.

    Scans the direct children of an ``ExprStmt`` for an ``Operator`` node
    whose value equals ``from_op``.
    """
    if not isinstance(node, pt.ExprStmt):
        return None
    for child in node.children:
        if isinstance(child, pt.Operator) and child.value == from_op:
            return child
    return None


def _matching_aug_ops(node: pt.PythonNode, from_op: str) -> list[pt.Operator]:
    """Return all matching augmented-assign tokens in a simple_stmt node."""
    result = []
    for child in node.children:
        op_token = _find_aug_op(child, from_op)
        if op_token is not None:
            result.append(op_token)
    return result


def _create_swap_augmented_assignment(
    from_op: str, to_op: str, from_name: str, to_name: str
) -> type:
    """
    Return a new ``SwapAugmentedAssignment_{from_name}_{to_name}`` class.

    The generated class replaces all occurrences of ``from_op`` in augmented
    assignments with ``to_op``.  One mutation position is yielded per matching
    operator token.
    """
    class_name = f"SwapAugmentedAssignment_{from_name}_{to_name}"
    docstring = f"Swap augmented assignment operator {from_op!r} to {to_op!r}."

    class SwapAugmentedAssignment(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
        __doc__ = docstring

        def mutation_positions(
            self, node: t.BaseNode
        ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
            """Yield one position per matching augmented-assign operator token."""
            if not isinstance(node, pt.PythonNode) or node.type != "simple_stmt":
                return
            for op_token in _matching_aug_ops(node, from_op):
                yield (op_token.start_pos, op_token.end_pos)

        def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
            """Replace the index-th matching operator token with ``to_op``."""
            if not isinstance(node, pt.PythonNode):
                return node
            op_token = _matching_aug_ops(node, from_op)[index]
            op_token.value = to_op
            return node

        @classmethod
        def examples(cls) -> tuple[Example, ...]:
            """Return example mutations for documentation and testing."""
            return (Example(f"x {from_op} y\n", f"x {to_op} y\n"),)

    SwapAugmentedAssignment.__name__ = class_name
    SwapAugmentedAssignment.__qualname__ = class_name
    return SwapAugmentedAssignment


def _generate_all_swap_ops() -> dict[str, type]:
    """
    Return a dict of all swap operator classes, keyed by class name.

    Generates one class per (from_op, to_op) pair for all pairs where
    ``from_op != to_op`` among the 12 standard augmented assignment operators.
    """
    return {
        cls.__name__: cls
        for from_op in _OPS
        for to_op in _OPS
        if from_op != to_op
        for cls in [
            _create_swap_augmented_assignment(
                from_op, to_op, _OP_NAMES[from_op], _OP_NAMES[to_op]
            )
        ]
    }
