"""AssignmentValueToEmpty: replace an assignment's value with an empty/zero literal."""

from collections.abc import Iterator

import parso
import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_CANDIDATES: list[str] = ["None", "0", "0.0", "False", '""', "[]", "()", "{}", "set()"]
"""All replacement candidates, one per generated operator class."""

_CANDIDATE_NAMES: dict[str, str] = {
    "None": "None",
    "0": "Zero",
    "0.0": "ZeroFloat",
    "False": "False",
    '""': "EmptyStr",
    "[]": "EmptyList",
    "()": "EmptyTuple",
    "{}": "EmptyDict",
    "set()": "EmptySet",
}
"""Human-readable name suffix for each candidate, used in class names."""

_MIN_ANN_CHILDREN = 2
"""Minimum children for ExprStmt to be an annotated assignment: [target, annassign]."""

_MIN_ANNASSIGN_WITH_VALUE = 4
"""Minimum annassign children to have a value: [:, type, =, value]."""

_MIN_PLAIN_ASSIGN_CHILDREN = 3
"""Minimum children for plain assignment ExprStmt: [target, =, value]."""


def _get_assignment_value(node: pt.ExprStmt) -> t.NodeOrLeaf | None:
    """
    Return the RHS value node of a plain or annotated assignment.

    Returns None for non-assignment ExprStmt (e.g. bare expressions,
    annotation-only ``x: int``, augmented ``+=``, or unchained assignments).
    """
    children = node.children
    if (
        len(children) >= _MIN_ANN_CHILDREN
        and isinstance(children[1], pt.PythonNode)
        and children[1].type == "annassign"
    ):
        ann = children[1]
        ann_children = ann.children
        if (
            len(ann_children) >= _MIN_ANNASSIGN_WITH_VALUE
            and isinstance(ann_children[-2], pt.Operator)
            and ann_children[-2].value == "="
        ):
            return ann_children[-1]  # type: ignore[no-any-return]  # parso untyped
        return None
    if (
        len(children) >= _MIN_PLAIN_ASSIGN_CHILDREN
        and isinstance(children[-2], pt.Operator)
        and children[-2].value == "="
    ):
        return children[-1]  # type: ignore[no-any-return]  # parso untyped
    return None


def _replace_value(value_node: t.NodeOrLeaf, candidate: str) -> None:
    """Replace *value_node* in its parent's children list with a freshly parsed node."""
    parent = value_node.parent
    if parent is None:
        return  # pragma: no cover  # value always has a parent in a parsed module
    prefix = value_node.get_first_leaf().prefix  # type: ignore[no-untyped-call]
    new_tree = parso.parse(candidate)  # type: ignore[no-untyped-call]
    new_node = new_tree.children[0]
    new_node.get_first_leaf().prefix = prefix
    new_node.parent = parent
    idx = parent.children.index(value_node)
    parent.children[idx] = new_node


def _should_mutate(node: pt.ExprStmt, candidate: str) -> bool:
    """Return True if the assignment's value differs from the candidate."""
    value = _get_assignment_value(node)
    if value is None:
        return False
    return bool(value.get_code().strip() != candidate)  # type: ignore[no-untyped-call]


def _do_mutate(node: pt.ExprStmt, candidate: str) -> None:
    """Replace the assignment value with the candidate literal."""
    value = _get_assignment_value(node)
    if value is not None:
        _replace_value(value, candidate)


def _create_assignment_value_to_empty(candidate: str, name: str) -> type:
    """
    Return a new ``AssignmentValueToEmpty_{name}`` class for the given candidate.

    The generated class replaces assignment values not already equal to *candidate*
    with the *candidate* text.
    """
    class_name = f"AssignmentValueToEmpty_{name}"
    docstring = f"Replace an assignment value with {candidate!r}."

    class AssignmentValueToEmpty(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
        __doc__ = docstring

        def mutation_positions(
            self, node: t.BaseNode
        ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
            """Yield one position if this assignment's value differs from candidate."""
            if not isinstance(node, pt.ExprStmt) or not _should_mutate(node, candidate):
                return
            value = _get_assignment_value(node)
            if value is not None:
                yield (value.start_pos, value.end_pos)

        def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
            """Replace the assignment value with the candidate."""
            if not isinstance(node, pt.ExprStmt):
                return node  # pragma: no cover  # mutation_positions guards this
            _do_mutate(node, candidate)
            return node

        @classmethod
        def examples(cls) -> tuple[Example, ...]:
            """Return example mutations for documentation and testing."""
            return (Example("x = expr\n", f"x = {candidate}\n"),)

    AssignmentValueToEmpty.__name__ = class_name
    AssignmentValueToEmpty.__qualname__ = class_name
    return AssignmentValueToEmpty


def _generate_all_assignment_value_ops() -> dict[str, type]:
    """Return a dict of all AssignmentValueToEmpty classes keyed by class name."""
    return {
        cls.__name__: cls
        for candidate in _CANDIDATES
        for cls in [
            _create_assignment_value_to_empty(candidate, _CANDIDATE_NAMES[candidate])
        ]
    }
