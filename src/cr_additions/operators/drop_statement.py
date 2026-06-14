"""DropStatement operator: removes bare expression statements (non-assignment)."""

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example

from cr_additions.operators._stmt_utils import DropSimpleStmt, is_plain_string


def _is_drop_statement_target(node: t.BaseNode) -> bool:
    """
    Return True if node is a bare expression statement that can be dropped.

    In parso's AST, assignments are ``ExprStmt`` nodes.  Bare expression
    statements — calls, attribute accesses, ``await`` expressions, bare names,
    etc. — are represented as their expression node type directly inside
    ``simple_stmt`` (e.g. ``atom_expr``, ``Name``).  We exclude:
    - ``ExprStmt`` nodes (assignments: plain, annotated, augmented).
    - ``Newline`` and semicolon ``Operator`` nodes (not statements at all).
    - Bare string-literal statements (almost always docstrings), regardless of
      their position, to avoid near-equivalent mutations.
    """
    if isinstance(node, pt.ExprStmt):
        return False
    if isinstance(node, pt.Newline):
        return False
    if isinstance(node, pt.Operator) and node.value == ";":
        return False
    return not is_plain_string(node)


class DropStatement(DropSimpleStmt):
    """
    Remove a bare expression statement (non-assignment) from a simple_stmt.

    Targets include function calls (``foo()``), method calls (``obj.m()``),
    ``await`` expressions, and other expressions used only for side effects.
    Assignments (plain, annotated, and augmented) are excluded — those are
    handled by ``DropAssignment`` and ``DropAugmentedAssignment``.  Bare
    string-literal statements (almost always docstrings) are also excluded to
    avoid near-equivalent mutations.
    """

    def _is_target(self, node: t.BaseNode) -> bool:
        """Return True if node is a bare expression statement."""
        return _is_drop_statement_target(node)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("foo()\n", ""),
            Example("x = 1\nfoo()\n", "x = 1\n", occurrence=1),
        )
