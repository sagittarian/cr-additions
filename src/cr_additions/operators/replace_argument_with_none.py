"""ReplaceArgumentWithNone operator: replace a call argument's value with None."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators.drop_call_argument import _call_args


def _is_none_value(node: t.BaseNode) -> bool:
    """Return True if node is the keyword ``None``."""
    return isinstance(node, pt.Keyword) and node.value == "None"


def _mutable_args(trailer: pt.PythonNode) -> list[t.BaseNode]:
    """Return arguments whose value is not already None."""
    result: list[t.BaseNode] = []
    for arg in _call_args(trailer):
        if isinstance(arg, pt.PythonNode) and arg.type == "argument":
            # Keyword argument: value is the last child.
            value = arg.children[-1] if arg.children else None
            if value is not None and not _is_none_value(value):
                result.append(arg)
        elif not _is_none_value(arg):
            result.append(arg)
    return result


def _replace_value_with_none(arg: t.BaseNode, pos: tuple[int, int]) -> None:
    """Replace the value portion of arg with a None keyword in place."""
    if isinstance(arg, pt.PythonNode) and arg.type == "argument":
        # Keyword argument: replace only the value node (last child).
        value = arg.children[-1]
        none_kw = pt.Keyword("None", value.start_pos, value.get_first_leaf().prefix)
        arg.children[-1] = none_kw
        none_kw.parent = arg
    else:
        # Positional argument: replace the whole node with None.
        # The parent must update its children list.
        parent = arg.parent
        if parent is None:
            return  # pragma: no cover  # all nodes in a parsed tree have a parent
        parent_children = list(getattr(parent, "children", []))
        idx = parent_children.index(arg)
        none_kw = pt.Keyword("None", arg.start_pos, arg.get_first_leaf().prefix)  # type: ignore[no-untyped-call]
        parent_children[idx] = none_kw
        none_kw.parent = parent
        parent.children = parent_children


class ReplaceArgumentWithNone(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace a call argument's value with ``None``.

    For keyword arguments the name is preserved (``f(k=expr)`` → ``f(k=None)``).
    For positional arguments the whole argument is replaced.  Arguments whose
    value is already ``None`` are skipped.  ``*args``/``**kwargs`` unpacking
    arguments are also skipped (handled by ``DropCallArgument``).
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per non-None argument in a call trailer."""
        if not (isinstance(node, pt.PythonNode) and node.type == "trailer"):
            return
        children = node.children
        if not (
            children
            and isinstance(children[0], pt.Operator)
            and children[0].value == "("
        ):
            return
        for arg in _mutable_args(node):
            yield (arg.start_pos, arg.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the index-th mutable argument's value with None."""
        if not isinstance(node, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        args = _mutable_args(node)
        arg = args[index]
        _replace_value_with_none(arg, arg.start_pos)
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("foo(a)\n", "foo(None)\n"),
            Example("foo(k=v)\n", "foo(k=None)\n"),
        )
