"""LiteralToEmpty operator: replace literals with their empty/zero counterparts."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _is_fstring(node: pt.String) -> bool:
    """Return True if node is an f-string."""
    return node.value.startswith(("f'", 'f"', "f'''", 'f"""', "F'", 'F"'))


def _string_empty_equivalent(node: pt.String) -> str | None:
    """
    Return the empty version of a string literal, preserving prefix and quotes.

    Returns None for f-strings or if the string is already empty.
    """
    value = node.value
    if _is_fstring(node):
        return None  # pragma: no cover  # parso uses fstring nodes, not pt.String
    # Determine the prefix (b, B, r, u, etc.) and the opening quote.
    i = 0
    while i < len(value) and value[i] in "bBrRuU":
        i += 1
    raw_prefix = value[:i]
    non_f_prefix = "".join(c for c in raw_prefix if c in "bB")
    quote = value[i : i + 3] if value[i : i + 3] in ('"""', "'''") else value[i : i + 1]
    empty_val = non_f_prefix + quote + quote
    return None if value == empty_val else empty_val


def _number_empty_equivalent(node: pt.Number) -> str | None:
    """Return '0' or '0.0' for a non-zero numeric literal, or None if already zero."""
    value = node.value
    is_float = "." in value or "e" in value.lower() or "j" in value.lower()
    if is_float:
        try:
            return None if float(value) == 0.0 else "0.0"
        except ValueError:
            return None  # pragma: no cover  # invalid float literals are not targeted
    try:
        return None if int(value, 0) == 0 else "0"
    except ValueError:
        return None  # pragma: no cover  # invalid int literals are not targeted


def _is_dict_inner(inner: t.BaseNode) -> bool:
    """Return True if inner is a dictorsetmaker containing a colon (i.e. a dict)."""
    return (
        isinstance(inner, pt.PythonNode)
        and inner.type == "dictorsetmaker"
        and any(isinstance(c, pt.Operator) and c.value == ":" for c in inner.children)
    )


_EMPTY_FOR_OPENER: dict[str, str] = {"[": "[]", "(": "()", "{": "{}"}
"""Mapping from opener character to the corresponding empty literal string."""


def _is_tuple_inner(inner: t.BaseNode) -> bool:
    """Return True if inner is a testlist_comp (a comma-separated tuple body)."""
    return isinstance(inner, pt.PythonNode) and inner.type == "testlist_comp"


def _atom_empty_equivalent(node: pt.PythonNode) -> str | None:
    """
    Return the empty form of a collection atom literal.

    Handles lists ``[...]``, tuples ``(...)``, and dicts ``{...}``.
    Returns None for empty collections, set literals, parenthesised expressions,
    or non-collection atoms.
    """
    children = node.children
    if len(children) < 2:  # noqa: PLR2004
        return None  # pragma: no cover  # atom nodes always have delimiters
    opener = children[0]
    if not isinstance(opener, pt.Operator) or opener.value not in _EMPTY_FOR_OPENER:
        return None  # pragma: no cover  # atom openers are always '(', '[', or '{'
    if len(children) == 2:  # noqa: PLR2004
        return None  # already empty
    inner = children[1]
    if opener.value == "(":
        return "()" if _is_tuple_inner(inner) else None
    if opener.value == "{":
        return "{}" if _is_dict_inner(inner) else None
    # list: any non-empty content → []
    return "[]"


def _is_bare_string_statement(node: pt.String) -> bool:
    """
    Return True if a string literal is a standalone statement (a docstring).

    A bare string sits directly inside a ``simple_stmt``, or inside a
    ``strings`` concatenation node that is itself the statement.  Emptying such
    strings is never observable by tests, so they are excluded.
    """
    parent = node.parent
    if getattr(parent, "type", None) == "simple_stmt":
        return True
    return (
        isinstance(parent, pt.PythonNode)
        and parent.type == "strings"
        and getattr(parent.parent, "type", None) == "simple_stmt"
    )


def _is_mutable_literal(node: t.BaseNode) -> bool:
    """Return True if node is a non-trivially-empty literal that can be zeroed."""
    if isinstance(node, pt.String):
        return (
            not _is_bare_string_statement(node)
            and _string_empty_equivalent(node) is not None
        )
    if isinstance(node, pt.Number):
        return _number_empty_equivalent(node) is not None
    return (
        isinstance(node, pt.PythonNode)
        and node.type == "atom"
        and _atom_empty_equivalent(node) is not None
    )


def _replace_atom_with_empty(node: pt.PythonNode) -> None:
    """Replace the children of a collection atom with empty delimiters."""
    opener = node.children[0]
    closer = node.children[-1]
    closer.prefix = ""
    node.children = [opener, closer]
    opener.parent = node
    closer.parent = node


class LiteralToEmpty(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace a literal with its empty or zero counterpart.

    Targets:
    - String literals → empty string with the same prefix/quote style.
    - Byte string literals → empty bytes literal.
    - Non-zero integer literals → ``0``.
    - Non-zero float literals → ``0.0``.
    - Non-empty list literals → ``[]``.
    - Non-empty tuple literals → ``()``.
    - Non-empty dict literals → ``{}``.

    Set literals and f-strings are excluded.  Literals already at the empty or
    zero value are skipped to avoid no-op mutations.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position for each mutable literal node."""
        if _is_mutable_literal(node):
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the literal with its empty/zero equivalent."""
        if isinstance(node, pt.String):
            empty = _string_empty_equivalent(node)
            if empty is not None:
                node.value = empty
        elif isinstance(node, pt.Number):
            empty = _number_empty_equivalent(node)
            if empty is not None:
                node.value = empty
        elif isinstance(node, pt.PythonNode) and node.type == "atom":
            if _atom_empty_equivalent(node) is not None:
                _replace_atom_with_empty(node)
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example('x = "hello"\n', 'x = ""\n'),
            Example("x = 42\n", "x = 0\n"),
            Example("x = [1, 2]\n", "x = []\n"),
        )
