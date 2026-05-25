"""Literal-comparison filter for proven string-literal ordering equivalences."""

import ast
from pathlib import Path

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.mypy import (
    str_left_operand_positions,
)
from cr_additions.utils.parso import ParsoNode, parse_module
from cr_additions.utils.work_db import WorkDBLike, apply_mutation_filter

_EMPTY_STRING_RIGHT_SIDE_OPERATORS: frozenset[str] = frozenset(
    {
        "core/ReplaceComparisonOperator_Eq_LtE",
    }
)
"""Operators equivalent only when a string literal is compared to ``""``.

``s <= ""`` iff ``s == ""`` only for known string values because the empty
string is the minimum string value. The check is asymmetric: ``"" <= s`` is
always True and not equivalent to ``"" == s``.
"""


def is_literal_comparison_operator(operator_name: str) -> bool:
    """Return True if ``operator_name`` is a literal-comparison equivalence operator."""
    return operator_name in _EMPTY_STRING_RIGHT_SIDE_OPERATORS


def _string_literal_value(node: ParsoNode | None) -> str | None:
    """Return the Python ``str`` value of a string literal node, if it has one."""
    if node is None or node.type != "string":
        return None
    try:
        value = ast.literal_eval(node.value)
    except (SyntaxError, ValueError):
        return None
    return value if isinstance(value, str) else None


def _is_string_literal(node: ParsoNode | None) -> bool:
    """Return whether a parso node is any string literal."""
    return _string_literal_value(node) is not None


def _is_empty_string_literal(node: ParsoNode | None) -> bool:
    """Return whether a parso node is any source spelling of an empty string."""
    return _string_literal_value(node) == ""


def _comparison_operands(
    leaf: ParsoNode,
) -> tuple[ParsoNode | None, ParsoNode | None]:
    """
    Return the ``(left, right)`` siblings of a comparison operator leaf.

    Expects ``leaf`` to be a comparison operator (e.g. ``==``) that is a direct
    child of a ``comparison`` node. Returns ``(None, None)`` when the parent is
    not a ``comparison`` node or the leaf cannot be located among siblings.
    """
    parent = leaf.parent
    if parent is None or parent.type != "comparison":
        return None, None
    children = parent.children
    try:
        idx = children.index(leaf)
    except ValueError:
        return None, None
    left = children[idx - 1] if idx > 0 else None
    right = children[idx + 1] if idx < len(children) - 1 else None
    return left, right


def _is_str_left_empty_right(
    left: ParsoNode | None,
    right: ParsoNode | None,
    module_path: Path,
) -> bool:
    """
    Return whether ``left`` is a string-typed operand and ``right`` is ``""``.

    Tries the syntactic fast path first (string literal on the left), then falls
    back to the mypy-backed position lookup for annotated ``str`` variables.
    """
    if not _is_empty_string_literal(right):
        return False
    if _is_string_literal(left):
        return True
    if left is None:
        return False
    return left.start_pos in str_left_operand_positions(module_path)


def is_literal_comparison(
    module_path: Path, line: int, column: int, operator_name: str
) -> bool:
    """
    Return whether the comparison at ``(line, column)`` is a supported equivalence.

    For ``Eq_LtE``, the check is asymmetric: only a string-typed left operand
    with ``""`` on the right qualifies.  String-typed means either a syntactic
    string literal (fast path, works even without mypy) or a left operand proven
    by mypy to be ``str``.  Falls back to syntactic behavior when mypy cannot
    build the file.
    """
    if operator_name not in _EMPTY_STRING_RIGHT_SIDE_OPERATORS:
        return False
    tree = parse_module(module_path)
    leaf = tree.get_leaf_for_position((line, column))
    if leaf is None:
        return False
    left, right = _comparison_operands(leaf)
    return _is_str_left_empty_right(left, right, module_path)


def filter_literal_comparison(work_db: WorkDBLike) -> None:
    """
    Skip comparison mutations equivalent due to empty-string ordering.

    ``s == ""`` ↔ ``s <= ""`` only when ``s`` is known to be a string because
    no string sorts before the empty string. Other objects can define equality
    and ordering differently, so untyped operands are kept.
    """

    def _predicate(mutation: MutationSpec) -> bool:
        """Return True when the mutation is an equivalent literal comparison."""
        return is_literal_comparison_operator(
            mutation.operator_name
        ) and is_literal_comparison(
            Path(mutation.module_path),
            mutation.start_pos[0],
            mutation.start_pos[1],
            mutation.operator_name,
        )

    apply_mutation_filter(work_db, _predicate, "Filtered by literal comparison filter")
