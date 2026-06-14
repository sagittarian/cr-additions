"""SwapAdjacentStatements operator: swap two consecutive statements in a suite."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators._stmt_utils import is_plain_string

_DEFINITION_TYPES = frozenset({"funcdef", "classdef", "async_funcdef", "decorated"})
"""Statement node types whose reordering is never observable by tests."""


def _get_stmts(node: t.BaseNode) -> list[t.BaseNode]:
    """Return non-separator children of a suite or file_input node."""
    return [
        child
        for child in getattr(node, "children", [])
        if not isinstance(child, (pt.Newline, pt.EndMarker))
    ]


def _is_definition(stmt: t.BaseNode) -> bool:
    """
    Return True if stmt is a function, class, or decorated definition.

    Covers ``def``, ``class``, decorated definitions, and ``async def`` (which
    parso wraps in an ``async_stmt`` around a ``funcdef``).  Reordering a
    definition does not change observable behavior, so such pairs are skipped.
    """
    stmt_type = getattr(stmt, "type", None)
    if stmt_type in _DEFINITION_TYPES:
        return True
    if stmt_type == "async_stmt":
        return any(
            getattr(child, "type", None) == "funcdef"
            for child in getattr(stmt, "children", [])
        )
    return False


def _is_string_statement(stmt: t.BaseNode) -> bool:
    """Return True if stmt is a simple_stmt whose sole content is a bare string."""
    if not (isinstance(stmt, pt.PythonNode) and stmt.type == "simple_stmt"):
        return False
    contents = [
        child
        for child in stmt.children
        if not isinstance(child, pt.Newline)
        and not (isinstance(child, pt.Operator) and child.value == ";")
    ]
    return len(contents) == 1 and is_plain_string(contents[0])


def _is_swappable(stmt: t.BaseNode) -> bool:
    """Return True if stmt may take part in a swap (not a definition or docstring)."""
    return not _is_definition(stmt) and not _is_string_statement(stmt)


def _collect_name_leaves(node: t.BaseNode, result: set[str]) -> None:
    """Recursively collect the string values of all Name leaves into result."""
    if isinstance(node, pt.Name):
        result.add(node.value)
    for child in getattr(node, "children", []):
        _collect_name_leaves(child, result)


def _defined_names(stmt: t.BaseNode) -> set[str]:
    """
    Return names defined on the left-hand side of assignments in stmt.

    Only simple_stmt nodes are scanned; compound statements and
    augmented-assignment targets are intentionally excluded so that we do not
    over-approximate and suppress too many swaps.
    """
    names: set[str] = set()
    if not (isinstance(stmt, pt.PythonNode) and stmt.type == "simple_stmt"):
        return names
    for child in stmt.children:
        if not isinstance(child, pt.ExprStmt):
            continue
        if not child.children:
            continue
        # Only collect names when there is a plain '=' in the statement.
        has_equals = any(
            isinstance(c, pt.Operator) and c.value == "=" for c in child.children
        )
        if has_equals:
            _collect_name_leaves(child.children[0], names)
    return names


def _all_names(node: t.BaseNode) -> set[str]:
    """Return all Name token values appearing anywhere in node."""
    names: set[str] = set()
    _collect_name_leaves(node, names)
    return names


def _is_safe_to_swap(stmt_a: t.BaseNode, stmt_b: t.BaseNode) -> bool:
    """
    Return True when swapping stmt_a before stmt_b is unlikely to introduce a NameError.

    The heuristic skips the pair when any name assigned in stmt_a also appears
    anywhere in stmt_b.  This is an over-approximation (it will miss swaps that
    would actually be fine) but keeps the operator from emitting obvious
    name-error mutants.
    """
    defined = _defined_names(stmt_a)
    if not defined:
        return True
    return not (defined & _all_names(stmt_b))


def _safe_pairs(stmts: list[t.BaseNode]) -> list[tuple[int, t.BaseNode, t.BaseNode]]:
    """Return (pair_index_in_stmts, stmt_a, stmt_b) for each safe swap pair."""
    return [
        (i, stmts[i], stmts[i + 1])
        for i in range(len(stmts) - 1)
        if _is_swappable(stmts[i])
        and _is_swappable(stmts[i + 1])
        and _is_safe_to_swap(stmts[i], stmts[i + 1])
    ]


class SwapAdjacentStatements(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Swap two consecutive statements in a suite or module body.

    One mutation position is yielded per adjacent pair of statements that
    survives all of the following filters:

    - Neither statement is a definition (``def``, ``async def``, method,
      ``class``, or decorated definition).  Reordering a definition does not
      change observable behavior, so such pairs would produce equivalent
      mutants.
    - Neither statement is a bare string statement (typically a docstring).
    - The first statement does not assign a name that the second statement
      references.  Such a swap would almost certainly raise ``NameError`` at
      runtime, so this cheap heuristic suppresses obvious name-error mutants.

    Indentation is preserved by transferring each statement's leading prefix to
    the other.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per safe adjacent swap pair in suite or file_input."""
        node_type = getattr(node, "type", None)
        if node_type not in ("suite", "file_input"):
            return
        stmts = _get_stmts(node)
        for _, stmt_a, stmt_b in _safe_pairs(stmts):
            yield (stmt_a.start_pos, stmt_b.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Swap the index-th safe adjacent statement pair in node."""
        if getattr(node, "type", None) not in ("suite", "file_input"):
            return node
        stmts = _get_stmts(node)
        pairs = _safe_pairs(stmts)
        _, stmt_a, stmt_b = pairs[index]

        children = list(getattr(node, "children", []))
        a_idx = children.index(stmt_a)
        b_idx = children.index(stmt_b)

        # Capture each statement's leading whitespace before the swap.
        a_prefix: str = stmt_a.get_first_leaf().prefix  # type: ignore[no-untyped-call]
        b_prefix: str = stmt_b.get_first_leaf().prefix  # type: ignore[no-untyped-call]

        children[a_idx], children[b_idx] = children[b_idx], children[a_idx]
        node.children = children

        # Restore prefixes so indentation is unchanged.
        stmt_b.get_first_leaf().prefix = a_prefix  # type: ignore[no-untyped-call]
        stmt_a.get_first_leaf().prefix = b_prefix  # type: ignore[no-untyped-call]

        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x = 1\ny = 2\n", "y = 2\nx = 1\n"),
            Example(
                "def foo():\n    a = 1\n    b = 2\n",
                "def foo():\n    b = 2\n    a = 1\n",
            ),
        )
