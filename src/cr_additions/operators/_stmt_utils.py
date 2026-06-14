"""Shared simple_stmt utilities for drop-statement mutation operators."""

from abc import abstractmethod
from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def is_plain_string(node: t.BaseNode) -> bool:
    """
    Return True if node is a bare string literal, including implicit concatenation.

    A single literal is a ``String`` leaf; implicitly concatenated literals
    (``"a" "b"``) form a ``strings`` node.
    """
    if isinstance(node, pt.String):
        return True
    return isinstance(node, pt.PythonNode) and node.type == "strings"


def statement_count(node: pt.PythonNode) -> int:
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


def suite_statement_count(node: pt.PythonNode) -> int:
    """
    Return the number of statements directly inside a suite node.

    Suite nodes include an initial newline plus statement children.  Count
    compound statements as well as simple statements because either keeps the
    suite syntactically non-empty.
    """
    return sum(1 for child in node.children if not isinstance(child, pt.Newline))


def is_only_statement_in_required_block(node: pt.PythonNode) -> bool:
    """
    Return True if deleting node would empty a syntactically required block.

    A module may be empty, so top-level statements can still be deleted.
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
    return suite_statement_count(parent) == 1


def replace_statement_with_pass(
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


def drop_from_simple_stmt(node: pt.PythonNode, target: t.BaseNode) -> t.BaseNode | None:
    """
    Remove target from its simple_stmt, applying the correct drop strategy.

    Three strategies are applied based on context:
    - If this is the only statement in a required block, replace the whole
      simple_stmt with ``pass`` and return it.
    - If this is the only statement in a non-required block, return None to
      delete the whole simple_stmt.
    - Otherwise, remove the target and its adjacent semicolon from the
      semicolon-separated list and return the modified node.
    """
    if statement_count(node) == 1 and is_only_statement_in_required_block(node):
        return replace_statement_with_pass(node, target)
    if statement_count(node) == 1:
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


class DropSimpleStmt(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Base class for operators that drop a simple statement from a simple_stmt node.

    Subclasses implement ``_is_target`` to identify which children of a
    ``simple_stmt`` are droppable.  This class provides the generic
    ``mutation_positions`` and ``mutate`` implementations.
    """

    @abstractmethod
    def _is_target(self, node: t.BaseNode) -> bool:
        """Return True if node is a droppable target for this operator."""

    def _matching_targets(self, node: pt.PythonNode) -> list[t.BaseNode]:
        """Return the droppable children of a simple_stmt node."""
        return [c for c in node.children if self._is_target(c)]

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per matching target in a simple_stmt node."""
        if not (isinstance(node, pt.PythonNode) and node.type == "simple_stmt"):
            return
        for target in self._matching_targets(node):
            yield (target.start_pos, target.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """
        Remove the index-th matching target from node.

        Returns None when the whole simple_stmt should be deleted, or the
        modified node when the statement is replaced by pass or one target is
        removed from a semicolon-separated list.
        """
        if not isinstance(node, pt.PythonNode):
            return node
        target = self._matching_targets(node)[index]
        return drop_from_simple_stmt(node, target)

    @classmethod
    @abstractmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
