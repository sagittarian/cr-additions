"""DropAssignment operator: removes plain and annotated assignment statements."""

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example

from cr_additions.operators._stmt_utils import DropSimpleStmt


def _is_assignment_expr_stmt(node: t.BaseNode) -> bool:
    """
    Return True if node is a plain or annotated assignment with a value.

    Matches ``x = y``, ``x: T = y``, chained assignments, tuple/list/attribute/
    subscript targets.  Does not match augmented assignments (``x += y``),
    annotation-only statements (``x: T``), or any non-ExprStmt node.
    """
    if not isinstance(node, pt.ExprStmt):
        return False
    for child in node.children:
        if isinstance(child, pt.Operator) and child.value == "=":
            return True
        if isinstance(child, pt.PythonNode) and child.type == "annassign":
            for ann_child in child.children:
                if isinstance(ann_child, pt.Operator) and ann_child.value == "=":
                    return True
    return False


class DropAssignment(DropSimpleStmt):
    """
    Remove a plain or annotated assignment statement.

    For a simple_stmt containing only the target assignment, the whole
    simple_stmt is deleted unless that would empty a required block.  Required
    blocks receive a pass replacement.  For semicolon-separated statements,
    only the target assignment and its adjacent semicolon are removed.
    """

    def _is_target(self, node: t.BaseNode) -> bool:
        """Return True if node is a plain or annotated assignment."""
        return _is_assignment_expr_stmt(node)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x = y\n", ""),
            Example("x: int = 5\n", ""),
            Example("x = y; z = w\n", "z = w\n"),
            Example("x = y; z = w\n", "x = y\n", occurrence=1),
        )
