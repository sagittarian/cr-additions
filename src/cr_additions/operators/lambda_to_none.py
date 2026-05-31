"""LambdaToNone operator: replace a lambda body with None (or 0 if already None)."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _body_is_none(node: pt.Lambda) -> bool:
    """Return True if the lambda body is already the literal None."""
    body = node.children[-1]
    return isinstance(body, pt.Keyword) and body.value == "None"


def _make_replacement(node: pt.Lambda) -> t.Leaf:
    """Return a new leaf to replace the lambda body."""
    body = node.children[-1]
    prefix = body.get_first_leaf().prefix
    if _body_is_none(node):
        return pt.Number("0", body.start_pos, prefix)
    return pt.Keyword("None", body.start_pos, prefix)


class LambdaToNone(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace a lambda body with ``None`` to surface missing None-checks.

    If the body is already ``None``, it is replaced with ``0`` to avoid a no-op
    mutation. This targets code paths that assume a lambda returns a meaningful
    value without testing the None case.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per lambda node."""
        if isinstance(node, pt.Lambda):
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the lambda body with None (or 0 if already None)."""
        if not isinstance(node, pt.Lambda):
            return node  # pragma: no cover  # mutation_positions guards this
        replacement = _make_replacement(node)
        node.children[-1] = replacement
        replacement.parent = node
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("f = lambda x: x + 1\n", "f = lambda x: None\n"),
            Example("f = lambda: None\n", "f = lambda: 0\n"),
        )
