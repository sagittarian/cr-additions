"""DropNoOpMethodCall operator: drop or replace near-identity method calls."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators._stmt_utils import drop_from_simple_stmt

_ALLOWLIST = frozenset(
    [
        "sort",
        "reverse",
        "strip",
        "lstrip",
        "rstrip",
        "copy",
        "lower",
        "upper",
        "casefold",
        "title",
    ]
)
"""Zero-argument methods whose return value is a near-identity of the receiver."""

_TRAILER_MIN_CHILDREN = 3
"""Minimum child count (receiver + .method + call) for a no-op method call."""

_EMPTY_CALL_CHILDREN = 2
"""Child count of a call trailer with no arguments: '(' and ')'."""

_ATTR_TRAILER_CHILDREN = 2
"""Child count of an attribute trailer: '.' and name."""


def _is_empty_call_trailer(trailer: pt.PythonNode) -> bool:
    """Return True if trailer is an argument-free call trailer ``()``."""
    c = trailer.children
    return (
        len(c) == _EMPTY_CALL_CHILDREN
        and isinstance(c[0], pt.Operator)
        and c[0].value == "("
    )


def _is_attr_trailer_with_allowlisted_name(trailer: pt.PythonNode) -> bool:
    """Return True if trailer is ``.method`` where method is in the allowlist."""
    c = trailer.children
    return (
        len(c) == _ATTR_TRAILER_CHILDREN
        and isinstance(c[0], pt.Operator)
        and c[0].value == "."
        and isinstance(c[1], pt.Name)
        and c[1].value in _ALLOWLIST
    )


def _no_op_method_name(atom_expr: pt.PythonNode) -> str | None:
    """
    Return the allowlisted method name if atom_expr is a zero-arg no-op call.

    Looks for a chain of the form ``receiver.method()`` where ``method`` is in
    the allowlist and the call trailer has no arguments.  Returns None otherwise.
    """
    children = atom_expr.children
    if len(children) < _TRAILER_MIN_CHILDREN:
        return None
    call_t, attr_t = children[-1], children[-2]
    trailers_match = (
        isinstance(call_t, pt.PythonNode)
        and call_t.type == "trailer"
        and _is_empty_call_trailer(call_t)
        and isinstance(attr_t, pt.PythonNode)
        and attr_t.type == "trailer"
        and _is_attr_trailer_with_allowlisted_name(attr_t)
    )
    if not trailers_match:
        return None
    method_node = attr_t.children[1]
    return method_node.value if isinstance(method_node, pt.Name) else None


def _is_statement_form(atom_expr: pt.PythonNode) -> bool:
    """Return True if atom_expr appears as a direct statement (not a value)."""
    parent = atom_expr.parent
    return isinstance(parent, pt.PythonNode) and parent.type == "simple_stmt"


def _receiver_children(atom_expr: pt.PythonNode) -> list[t.BaseNode]:
    """Return the receiver portion of atom_expr (all children except .method())."""
    return list(atom_expr.children[:-2])


def _yield_for_simple_stmt(
    node: pt.PythonNode,
) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
    """Yield positions for no-op method calls that are direct statements."""
    for child in node.children:
        if (
            isinstance(child, pt.PythonNode)
            and child.type == "atom_expr"
            and _no_op_method_name(child) is not None
        ):
            yield (child.start_pos, child.end_pos)


class DropNoOpMethodCall(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Drop or replace calls to near-identity methods from an allowlist.

    The allowlist includes zero-argument methods whose return value is
    essentially the receiver: ``.sort()``, ``.reverse()``, ``.strip()``,
    ``.lstrip()``, ``.rstrip()``, ``.copy()``, ``.lower()``, ``.upper()``,
    ``.casefold()``, and ``.title()``.

    - When used as a **statement** (``lst.sort()``), the whole statement is
      dropped using the shared simple_stmt drop machinery.
    - When used as a **value** (``x = s.strip()``), the call is replaced with
      just the receiver expression (``x = s``).

    Because no type information is used, this operator will also match custom
    classes that define these methods with non-trivial semantics — the surviving
    mutant then surfaces a genuine test gap.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per no-op method call found on the node."""
        if not isinstance(node, pt.PythonNode):
            return
        if node.type == "simple_stmt":
            yield from _yield_for_simple_stmt(node)
        elif (
            node.type == "atom_expr"
            and _no_op_method_name(node) is not None
            and not _is_statement_form(node)
        ):
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Drop or replace the no-op method call."""
        if not isinstance(node, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        if node.type == "simple_stmt":
            # Find the no-op atom_expr child and drop it via shared machinery.
            targets = [
                c
                for c in node.children
                if isinstance(c, pt.PythonNode)
                and c.type == "atom_expr"
                and _no_op_method_name(c) is not None
            ]
            return drop_from_simple_stmt(node, targets[index])
        # Value form: replace atom_expr children with the receiver.
        receiver = _receiver_children(node)
        prefix: str = node.get_first_leaf().prefix  # type: ignore[no-untyped-call]
        if receiver:
            receiver[0].get_first_leaf().prefix = prefix  # type: ignore[no-untyped-call]
        node.children = receiver
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("lst.sort()\n", ""),
            Example("x = s.strip()\n", "x = s\n"),
        )
