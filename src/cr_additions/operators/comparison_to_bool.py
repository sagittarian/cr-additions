"""ComparisonToBool operator: replace a comparison expression with True or False."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_BOOL_VALUES = ("True", "False")
"""The two boolean literal values emitted as replacements."""


class ComparisonToBool(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace a comparison expression with the literal ``True`` or ``False``.

    Two mutations are emitted per ``comparison`` node — one replacing the whole
    node with ``True`` (index 0) and one with ``False`` (index 1).  This forces
    each branch of conditional code to be exercised independently of the
    actual operand values, surfacing tests that never drive one branch.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield two positions (True and False) for each comparison node."""
        if not (isinstance(node, pt.PythonNode) and node.type == "comparison"):
            return
        yield (node.start_pos, node.end_pos)
        yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the comparison with True (index 0) or False (index 1)."""
        if not isinstance(node, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        bool_value = _BOOL_VALUES[index]
        # Preserve the leading whitespace of the original comparison.
        prefix: str = node.get_first_leaf().prefix  # type: ignore[no-untyped-call]
        keyword = pt.Keyword(bool_value, node.start_pos, prefix)
        # Replace the comparison node's children with the single keyword.
        node.children = [keyword]
        keyword.parent = node
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x < y\n", "True\n"),
            Example("x < y\n", "False\n", occurrence=1),
        )
