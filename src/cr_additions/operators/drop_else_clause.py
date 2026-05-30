"""DropElseClause operator: removes the else clause of if/for/while/try statements."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_TARGET_TYPES = frozenset(["if_stmt", "for_stmt", "while_stmt", "try_stmt"])
"""Statement types that may have an else clause."""


def _find_else_keyword(node: t.BaseNode) -> pt.Keyword | None:
    """
    Return the ``else`` keyword child of a compound statement, or None.

    Only the literal ``else`` keyword is matched; ``elif`` is not.
    ``node`` must have a ``.children`` attribute.
    """
    children = getattr(node, "children", [])
    for child in children:
        if isinstance(child, pt.Keyword) and child.value == "else":
            return child
    return None


def _drop_else_clause(node: t.BaseNode, else_kw: pt.Keyword) -> t.BaseNode:
    """
    Remove the else clause (keyword, colon, suite) from a compound statement.

    For try/except/else/finally, the finally clause is preserved.  The else
    clause ends just before the ``finally`` keyword (if present) or at the
    end of the children list.
    """
    children = list(node.children)
    else_idx = children.index(else_kw)

    # Find how far the else clause extends.  In a try statement the finally
    # clause follows; in all other cases the else clause extends to the end.
    end_idx = len(children)
    for i in range(else_idx + 1, len(children)):
        if isinstance(children[i], pt.Keyword) and children[i].value == "finally":
            end_idx = i
            break

    # Transfer the prefix of the else keyword to the following node (finally
    # clause if present) to preserve surrounding whitespace.
    if end_idx < len(children):
        children[end_idx].prefix = else_kw.prefix

    node.children = children[:else_idx] + children[end_idx:]
    return node


class DropElseClause(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Remove the ``else:`` clause from ``if``, ``for``, ``while``, or ``try`` statements.

    Targets compound statements that contain an ``else`` keyword and deletes
    the entire else branch (keyword, colon, and suite).  For
    ``try/except/else/finally`` the ``finally`` clause is preserved.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position for each else keyword in a matching compound statement."""
        node_type = getattr(node, "type", None)
        if node_type not in _TARGET_TYPES:
            return
        else_kw = _find_else_keyword(node)
        if else_kw is not None:
            yield (else_kw.start_pos, else_kw.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Remove the else clause from the compound statement."""
        else_kw = _find_else_keyword(node)
        if else_kw is None:
            return node
        return _drop_else_clause(node, else_kw)

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("if x:\n    a()\nelse:\n    b()\n", "if x:\n    a()\n"),
            Example("for i in x:\n    a()\nelse:\n    b()\n", "for i in x:\n    a()\n"),
        )
