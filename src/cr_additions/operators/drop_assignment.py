"""DropAssignment operator: removes plain and annotated assignment statements."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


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


def _matching_assignments(node: pt.PythonNode) -> list[t.BaseNode]:
    """Return the assignment ExprStmt children of a simple_stmt node."""
    return [c for c in node.children if _is_assignment_expr_stmt(c)]


def _statement_count(node: pt.PythonNode) -> int:
    """
    Return the number of statement children in a simple_stmt node.

    Excludes semicolon separators and the trailing newline.
    """
    return sum(
        1
        for c in node.children
        if not (isinstance(c, pt.Operator) and c.value == ";")
        and not isinstance(c, pt.Newline)
    )


def _suite_statement_count(node: pt.PythonNode) -> int:
    """
    Return the number of statements directly inside a suite node.

    Suite nodes include an initial newline plus statement children.  Count
    compound statements as well as simple statements because either keeps the
    suite syntactically non-empty.
    """
    return sum(1 for child in node.children if not isinstance(child, pt.Newline))


def _is_only_statement_in_required_block(node: pt.PythonNode) -> bool:
    """
    Return True if deleting node would empty a syntactically required block.

    A module may be empty, so top-level assignments can still be deleted.
    Indented suites cannot be empty, so their final statement needs a pass
    replacement.
    """
    parent = node.parent
    parent_type = getattr(parent, "type", None)
    if parent_type == "file_input":
        return False
    if parent_type != "suite":
        return parent_type is not None
    if not isinstance(parent, pt.PythonNode):
        return False
    return _suite_statement_count(parent) == 1


def _replace_statement_with_pass(
    node: pt.PythonNode, target: t.BaseNode
) -> pt.PythonNode:
    """Replace the simple statement contents with an indented pass statement."""
    indent = target.get_first_leaf().prefix  # type: ignore[no-untyped-call]
    pass_keyword = pt.Keyword("pass", target.start_pos, indent)
    newline = next(child for child in node.children if isinstance(child, pt.Newline))
    node.children = [pass_keyword, newline]
    pass_keyword.parent = node
    newline.parent = node
    return node


class DropAssignment(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Remove a plain or annotated assignment statement.

    For a simple_stmt containing only the target assignment, the whole
    simple_stmt is deleted unless that would empty a required block.  Required
    blocks receive a pass replacement.  For semicolon-separated statements,
    only the target assignment and its adjacent semicolon are removed.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per matching assignment in a simple_stmt node."""
        if not (isinstance(node, pt.PythonNode) and node.type == "simple_stmt"):
            return
        for assignment in _matching_assignments(node):
            yield (assignment.start_pos, assignment.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """
        Remove the index-th matching assignment from node.

        Returns None when the whole simple_stmt should be deleted, or the
        modified node when the statement is replaced by pass or one assignment
        is removed from a semicolon-separated list.
        """
        if not isinstance(node, pt.PythonNode):
            return node  # mutation_positions never yields for non-PythonNode nodes
        target = _matching_assignments(node)[index]

        if _statement_count(node) == 1 and _is_only_statement_in_required_block(node):
            return _replace_statement_with_pass(node, target)
        if _statement_count(node) == 1:
            return None

        children = list(node.children)
        target_idx = children.index(target)

        if target_idx == 0:
            # Transfer the leading whitespace to the new first statement so
            # the remaining code keeps its original indentation.
            # parso's get_first_leaf is untyped
            indent = target.get_first_leaf().prefix  # type: ignore[no-untyped-call]
            node.children = children[2:]
            node.children[0].get_first_leaf().prefix = indent
        else:
            # Remove the preceding semicolon together with the target.
            del children[target_idx - 1 : target_idx + 1]
            node.children = children

        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x = y\n", ""),
            Example("x: int = 5\n", ""),
            Example("x = y; z = w\n", "z = w\n"),
            Example("x = y; z = w\n", "x = y\n", occurrence=1),
        )
