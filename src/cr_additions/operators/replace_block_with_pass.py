"""ReplaceBlockWithPass operator: replaces a suite body with a single pass."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _is_pass_only(stmts: list[t.BaseNode]) -> bool:
    """
    Return True if stmts represents a sole ``pass`` statement.

    ``stmts`` should be the non-newline children of a suite.
    """
    if len(stmts) != 1:
        return False
    stmt = stmts[0]
    if not isinstance(stmt, pt.PythonNode) or stmt.type != "simple_stmt":
        return False
    non_newline = [c for c in stmt.children if not isinstance(c, pt.Newline)]
    if len(non_newline) != 1:
        return False
    kw = non_newline[0]
    return isinstance(kw, pt.Keyword) and kw.value == "pass"


def _is_docstring_only(stmts: list[t.BaseNode]) -> bool:
    """
    Return True if stmts represents a sole bare string literal (docstring).

    Mutating a docstring-only body is a near-equivalent mutation, so we skip it.
    ``stmts`` should be the non-newline children of a suite.
    """
    if len(stmts) != 1:
        return False
    stmt = stmts[0]
    if not isinstance(stmt, pt.PythonNode) or stmt.type != "simple_stmt":
        return False
    non_newline = [c for c in stmt.children if not isinstance(c, pt.Newline)]
    return len(non_newline) == 1 and isinstance(non_newline[0], pt.String)


def _is_func_or_class_suite(node: pt.PythonNode) -> bool:
    """Return True if the suite is the body of a function or class definition."""
    parent_type = getattr(node.parent, "type", None)
    return parent_type in ("funcdef", "classdef")


def _replace_with_pass(suite: pt.PythonNode) -> pt.PythonNode:
    """
    Replace the contents of a suite with a single ``pass`` statement.

    Preserves the indentation from the first existing statement.
    """
    # Determine indentation from the first non-newline statement's first leaf.
    stmts = [c for c in suite.children if not isinstance(c, pt.Newline)]
    indent = ""
    if stmts:
        first_leaf = stmts[0].get_first_leaf()
        indent = first_leaf.prefix

    # Retain the leading newline from the original suite structure.
    newline_token = next(c for c in suite.children if isinstance(c, pt.Newline))

    # Build a new simple_stmt containing just ``pass``.
    pass_kw = pt.Keyword("pass", (0, 0), indent)
    pass_newline = pt.Newline("\n", (0, 0), "")
    pass_stmt = pt.PythonNode(  # type: ignore[no-untyped-call]
        "simple_stmt", [pass_kw, pass_newline]
    )
    pass_kw.parent = pass_stmt
    pass_newline.parent = pass_stmt

    suite.children = [newline_token, pass_stmt]
    newline_token.parent = suite
    pass_stmt.parent = suite
    return suite


class ReplaceBlockWithPass(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace the body of a compound statement with a single ``pass``.

    Targets indented ``suite`` nodes that are the bodies of ``if``, ``elif``,
    ``else``, ``for``, ``while``, ``try``, ``except``, ``finally``, ``with``,
    ``funcdef``, or ``classdef`` statements.

    Skips suites that already contain only ``pass`` (no-op), and function or
    class suites whose first statement is a docstring with no other statements
    (near-equivalent mutation).
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per non-trivial suite node."""
        if not isinstance(node, pt.PythonNode) or node.type != "suite":
            return
        stmts = [c for c in node.children if not isinstance(c, pt.Newline)]
        if _is_pass_only(stmts):
            return
        # Skip function/class suites that contain only a docstring.
        if _is_func_or_class_suite(node) and _is_docstring_only(stmts):
            return
        yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the suite body with ``pass``."""
        if not isinstance(node, pt.PythonNode) or node.type != "suite":
            return node  # pragma: no cover -- mutation_positions guards this
        return _replace_with_pass(node)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("if x:\n    a()\n    b()\n", "if x:\n    pass\n"),
            Example("def foo():\n    x = 1\n    return x\n", "def foo():\n    pass\n"),
        )
