"""DropCallArgument operator: remove one argument from a function call."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _is_unpacking_arg(node: t.BaseNode) -> bool:
    """Return True if node is a *args or **kwargs unpacking argument."""
    if not (isinstance(node, pt.PythonNode) and node.type == "argument"):
        return False
    first = node.children[0] if node.children else None
    return isinstance(first, pt.Operator) and first.value in ("*", "**")


def _call_args(trailer: pt.PythonNode) -> list[t.BaseNode]:
    """
    Return the droppable argument nodes from a call trailer.

    Arguments preceded by ``*`` or ``**`` unpacking operators are excluded
    because they form a distinct syntactic category; removing them can change
    call semantics in non-obvious ways and is covered by separate operators.
    """
    children = trailer.children
    # A call trailer has at least '(', content, ')'.
    if len(children) < 3:  # noqa: PLR2004
        return []
    inner = children[1]
    if isinstance(inner, pt.PythonNode) and inner.type == "arglist":
        args = [
            c
            for c in inner.children
            if not (isinstance(c, pt.Operator) and c.value == ",")
        ]
        return [a for a in args if not _is_unpacking_arg(a)]
    if _is_unpacking_arg(inner):
        return []
    return [inner]


def _remove_from_arglist(arglist: pt.PythonNode, arg: t.BaseNode) -> None:
    """Remove arg and its adjacent comma from arglist.children."""
    children = list(arglist.children)
    idx = children.index(arg)
    if idx == 0:
        # Remove arg and the following comma (idx+1).
        # Transfer the leading whitespace to the new first child so
        # the remaining argument keeps the original indentation context.
        new_first = children[2] if len(children) > 2 else None  # noqa: PLR2004
        del children[: idx + 2]
        if new_first is not None and new_first in children:
            new_first.get_first_leaf().prefix = ""
    else:
        # Remove the preceding comma and arg.
        del children[idx - 1 : idx + 1]
    arglist.children = children


class DropCallArgument(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Remove one argument from a function call.

    Targets call trailers (``(…)`` forms) and yields one mutation position per
    droppable argument.  ``*args`` and ``**kwargs`` unpacking arguments are
    skipped.  For single-argument calls the argument is removed directly from
    the trailer; for multi-argument calls the argument and its adjacent comma
    are removed from the ``arglist``.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per droppable argument in a call trailer."""
        if not (isinstance(node, pt.PythonNode) and node.type == "trailer"):
            return
        children = node.children
        if not (
            children
            and isinstance(children[0], pt.Operator)
            and children[0].value == "("
        ):
            return
        for arg in _call_args(node):
            yield (arg.start_pos, arg.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Remove the index-th droppable argument from the call trailer."""
        if not isinstance(node, pt.PythonNode):
            return node  # pragma: no cover  # mutation_positions guards this
        args = _call_args(node)
        arg = args[index]
        inner = node.children[1]

        if isinstance(inner, pt.PythonNode) and inner.type == "arglist":
            _remove_from_arglist(inner, arg)
            if len(inner.children) == 1:
                # arglist reduced to a single child — inline it into the trailer.
                sole = inner.children[0]
                sole.parent = node
                node.children = [node.children[0], sole, node.children[-1]]
        else:
            # Single-argument trailer: remove the argument, leaving an empty call.
            close_paren = node.children[-1]
            close_paren.prefix = ""
            node.children = [node.children[0], close_paren]

        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("foo(a)\n", "foo()\n"),
            Example("foo(a, b)\n", "foo(b)\n"),
            Example("foo(a, b)\n", "foo(a)\n", occurrence=1),
        )
