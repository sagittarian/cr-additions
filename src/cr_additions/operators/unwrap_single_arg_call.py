"""UnwrapSingleArgCall operator: replace func(arg) with arg."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _callee_is_name_or_attr(atom_expr: pt.PythonNode) -> bool:
    """
    Return True if the callee of atom_expr is a Name or attribute access chain.

    Restricts the operator to callees that are plain names (``foo``) or
    attribute accesses (``obj.method``) so we avoid dropping callee expressions
    that may have side effects (e.g. lambda, subscript, nested calls).
    """
    children = atom_expr.children
    if not children:
        return False  # pragma: no cover  # atom_expr always has children
    # First child must be a bare Name (not a call, subscript, or complex expr).
    if not isinstance(children[0], pt.Name):
        return False
    # Intermediate children (if any) must be attribute-access trailers (.attr),
    # not call or subscript trailers.
    for child in children[1:-1]:
        if not (isinstance(child, pt.PythonNode) and child.type == "trailer"):
            return False  # pragma: no cover  # atom_expr internals are always trailers
        first = child.children[0] if child.children else None
        if not (isinstance(first, pt.Operator) and first.value == "."):
            return False  # pragma: no cover  # tested via test_attribute_call
    return True


def _single_positional_arg(call_trailer: pt.PythonNode) -> t.BaseNode | None:
    """
    Return the sole positional argument of a call trailer, or None.

    Returns None if there are zero arguments, multiple arguments, any keyword
    argument, or any ``*``/``**`` unpacking argument.
    """
    children = call_trailer.children
    if len(children) != 3:  # noqa: PLR2004  # '(' arg ')'
        return None
    inner = children[1]
    # arglist means more than one argument.
    if isinstance(inner, pt.PythonNode) and inner.type == "arglist":
        return None
    # keyword arg or */**-unpacking arg inside a single-arg call.
    if isinstance(inner, pt.PythonNode) and inner.type == "argument":
        return None
    return inner  # type: ignore[no-any-return]  # parso's typing is incomplete


def _result_is_discarded(atom_expr: pt.PythonNode) -> bool:
    """
    Return True if the call's result is discarded (a bare expression statement).

    A call standing alone on its own line sits directly inside a ``simple_stmt``;
    its return value is not assigned, passed, or otherwise used, so unwrapping it
    is not observable by tests (and overlaps with ``DropStatement``).
    """
    return getattr(atom_expr.parent, "type", None) == "simple_stmt"


class UnwrapSingleArgCall(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace ``func(arg)`` with ``arg``.

    Targets ``atom_expr`` nodes where the callee is a bare name or attribute
    access (not a lambda or nested call) and the call trailer contains exactly
    one positional argument (no keyword args, no ``*``/``**`` unpacking).

    Only calls whose result is used (assigned, passed, returned, used in a
    condition, etc.) are targeted.  A call standing alone as a statement has its
    result discarded, so unwrapping it is not observable by tests — those are
    skipped.

    The mutation surfaces tests that do not observe the semantics of the wrapper
    — e.g. tests that assign ``escape_html(x)`` but do not check that the result
    is actually escaped.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per unwrappable single-argument call."""
        if not (isinstance(node, pt.PythonNode) and node.type == "atom_expr"):
            return
        if _result_is_discarded(node):
            return
        if not _callee_is_name_or_attr(node):
            return
        last = node.children[-1] if node.children else None
        if not (isinstance(last, pt.PythonNode) and last.type == "trailer"):
            return  # pragma: no cover  # atom_expr children are always trailers
        if _single_positional_arg(last) is None:
            return
        yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the atom_expr with the sole call argument."""
        if not isinstance(node, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        call_trailer = node.children[-1]
        if not isinstance(call_trailer, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        arg = _single_positional_arg(call_trailer)
        if arg is None:
            return node  # pragma: no cover  # mutation_positions guards this

        # Transfer the atom_expr's leading prefix to the argument.
        expr_prefix: str = node.get_first_leaf().prefix  # type: ignore[no-untyped-call]
        arg.get_first_leaf().prefix = expr_prefix  # type: ignore[no-untyped-call]
        arg.parent = node

        # Replace the atom_expr's children with just the argument so the
        # parent sees the same atom_expr node but with the wrapped arg's text.
        node.children = [arg]
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example(
                "output_str = escape_html(unescaped_str)\n",
                "output_str = unescaped_str\n",
            ),
            Example("print(int(x))\n", "print(x)\n"),
        )
