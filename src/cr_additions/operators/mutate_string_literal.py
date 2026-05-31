"""MutateStringLiteral operator: perturb string literal contents."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators.empty_literal_to_non_empty import _is_docstring_position


def _is_triple_quoted(value: str, prefix_end: int) -> bool:
    """Return True if the string uses triple-quote style."""
    rest = value[prefix_end:]
    return rest.startswith(('"""', "'''"))


def _parse_string_parts(value: str) -> tuple[str, str, str] | None:
    """
    Split a string literal value into (prefix, quote, content).

    Returns None for triple-quoted strings, f-strings, or unparseable values.
    The prefix contains b/B (other prefixes like r, u are ignored for mutation).
    """
    i = 0
    while i < len(value) and value[i] in "bBrRuU":
        i += 1
    raw_prefix = value[:i]
    if any(c in raw_prefix for c in "fF"):
        return None  # pragma: no cover  # f-strings come as PythonNode, not pt.String
    if _is_triple_quoted(value, i):
        return None  # triple-quoted
    non_f_prefix = "".join(c for c in raw_prefix if c in "bB")
    quote = value[i : i + 1]
    content = value[i + 1 : -1]
    return non_f_prefix, quote, content


def _valid_mutations(node: pt.String) -> list[str]:
    """
    Return the list of valid (non-no-op) mutation values for this string.

    Mutations:
    - affix: ``"XX" + content + "XX"``
    - lower: all-lowercase content
    - upper: all-uppercase content

    A mutation that would produce the original value is omitted.
    """
    parts = _parse_string_parts(node.value)
    if parts is None:
        return []
    prefix, quote, content = parts
    candidates: list[str] = []
    affix = prefix + quote + "XX" + content + "XX" + quote
    if affix != node.value:
        candidates.append(affix)
    lower = prefix + quote + content.lower() + quote
    if lower != node.value:
        candidates.append(lower)
    upper = prefix + quote + content.upper() + quote
    if upper != node.value:
        candidates.append(upper)
    return candidates


class MutateStringLiteral(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Perturb string literal contents with up to three mutations per literal.

    For each non-docstring, non-triple-quoted string literal, emits:
    - **Affix marker**: ``"XX" + contents + "XX"`` — catches exact-match assertions.
    - **Lowercase**: ``contents.lower()`` — catches case-sensitive comparisons.
    - **Uppercase**: ``contents.upper()`` — same.

    F-strings produce a different parso node type and are automatically excluded.
    Variants that would be identical to the original are skipped.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per valid string mutation."""
        if not isinstance(node, pt.String):
            return
        mutations = _valid_mutations(node)
        if not mutations or _is_docstring_position(node):
            return
        for _ in mutations:
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Apply the index-th valid mutation to the string literal."""
        if not isinstance(node, pt.String):
            return node  # pragma: no cover  # mutation_positions guards this
        mutations = _valid_mutations(node)
        node.value = mutations[index]
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example('x = "hello"\n', 'x = "XXhelloXX"\n'),
            Example('x = "hello"\n', 'x = "HELLO"\n', occurrence=1),
        )
