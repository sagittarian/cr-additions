"""DropStatement operator: removes bare expression statements (non-assignment)."""

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example

from cr_additions.operators._stmt_utils import DropSimpleStmt


def _is_string_docstring(node: t.BaseNode, simple_stmt: pt.PythonNode) -> bool:
    """
    Return True if node is a bare string literal in the docstring position.

    A docstring is the first statement in a function, class, or module body.
    We skip it to avoid near-equivalent mutations that confuse intent.
    ``node`` is a direct child of ``simple_stmt``; ``simple_stmt`` is the
    containing statement node.

    Note: ``file_input`` (Module) is NOT a ``pt.PythonNode`` in parso; we use
    ``t.BaseNode`` for it.
    """
    if not isinstance(node, pt.String):
        return False

    parent = simple_stmt.parent
    parent_type = getattr(parent, "type", None)
    if parent_type not in ("suite", "file_input"):
        return False

    if not isinstance(parent, t.BaseNode):
        return False

    # Check that simple_stmt is the first statement in the containing block.
    children = parent.children if hasattr(parent, "children") else []
    first_stmt = next(
        (c for c in children if not isinstance(c, pt.Newline)),
        None,
    )
    return first_stmt is simple_stmt


def _is_drop_statement_target(node: t.BaseNode, simple_stmt: pt.PythonNode) -> bool:
    """
    Return True if node is a bare expression statement that can be dropped.

    In parso's AST, assignments are ``ExprStmt`` nodes.  Bare expression
    statements — calls, attribute accesses, ``await`` expressions, bare names,
    etc. — are represented as their expression node type directly inside
    ``simple_stmt`` (e.g. ``atom_expr``, ``Name``).  We exclude:
    - ``ExprStmt`` nodes (assignments: plain, annotated, augmented).
    - ``Newline`` and semicolon ``Operator`` nodes (not statements at all).
    - Bare ``String`` literals in the docstring position of a suite or module.
    """
    if isinstance(node, pt.ExprStmt):
        return False
    if isinstance(node, pt.Newline):
        return False
    if isinstance(node, pt.Operator) and node.value == ";":
        return False
    return not _is_string_docstring(node, simple_stmt)


class DropStatement(DropSimpleStmt):
    """
    Remove a bare expression statement (non-assignment) from a simple_stmt.

    Targets include function calls (``foo()``), method calls (``obj.m()``),
    ``await`` expressions, and other expressions used only for side effects.
    Assignments (plain, annotated, and augmented) are excluded — those are
    handled by ``DropAssignment`` and ``DropAugmentedAssignment``.  Docstrings
    (bare string literal as first statement of a suite or module) are also
    excluded to avoid near-equivalent mutations.
    """

    def _is_target(self, node: t.BaseNode) -> bool:
        """Return True if node is a bare expression statement."""
        parent = node.parent
        if not isinstance(parent, pt.PythonNode):
            return False
        return _is_drop_statement_target(node, parent)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("foo()\n", ""),
            Example("x = 1\nfoo()\n", "x = 1\n", occurrence=1),
        )
