"""EmptyLiteralToNonEmpty: replace empty/zero literals with non-empty counterparts."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator


def _is_docstring_position(node: pt.String) -> bool:
    """
    Return True if node is in the docstring position of a suite or file_input.

    A docstring is the first statement of a function, class, or module body,
    represented as a bare string literal.
    """
    parent = node.parent
    if not isinstance(parent, pt.PythonNode):
        return False
    if parent.type != "simple_stmt":
        return False
    grandparent = parent.parent
    gp_type = getattr(grandparent, "type", None)
    if gp_type not in ("suite", "file_input"):
        return False
    gp_children = getattr(grandparent, "children", [])
    first_stmt = next((c for c in gp_children if not isinstance(c, pt.Newline)), None)
    return first_stmt is parent


def _string_non_empty_equivalent(node: pt.String) -> str | None:
    """
    Return a non-empty version of an empty string literal.

    Returns None if the string is already non-empty or is in docstring position.
    Preserves prefix (b/B) and quote style.
    """
    value = node.value
    i = 0
    while i < len(value) and value[i] in "bBrRuU":
        i += 1
    raw_prefix = value[:i]
    non_f_prefix = "".join(c for c in raw_prefix if c in "bB")
    quote = value[i : i + 3] if value[i : i + 3] in ('"""', "'''") else value[i : i + 1]
    empty_val = non_f_prefix + quote + quote
    if value != empty_val:
        return None  # not empty
    if _is_docstring_position(node):
        return None
    return non_f_prefix + quote + "XX" + quote


def _number_non_empty_equivalent(node: pt.Number) -> str | None:
    """Return '1' or '1.0' for a zero numeric literal, or None if non-zero."""
    value = node.value
    is_float = "." in value or "e" in value.lower()
    if is_float:
        try:
            return "1.0" if float(value) == 0.0 else None
        except ValueError:
            return None  # pragma: no cover  # parso never emits invalid floats
    try:
        return "1" if int(value, 0) == 0 else None
    except ValueError:
        return None  # pragma: no cover  # invalid int literals not produced by parso


def _atom_non_empty_equivalent(node: pt.PythonNode) -> str | None:
    """
    Return a non-empty version of an empty collection atom literal.

    Handles empty ``[]`` → ``[None]``, ``()`` → ``(None,)``, ``{}`` → ``{0: 0}``.
    Returns None for non-empty collections or non-collection atoms.
    """
    children = node.children
    if len(children) != 2:  # noqa: PLR2004  # empty literals have exactly 2 children
        return None
    opener = children[0]
    if not isinstance(opener, pt.Operator):
        return None  # pragma: no cover  # atom openers are always operators
    match opener.value:
        case "[":
            return "[None]"
        case "(":
            return "(None,)"
        case "{":
            return "{0: 0}"
        case _:
            return None  # pragma: no cover  # other atoms don't match empty literals


def _is_mutable_empty(node: t.BaseNode) -> bool:
    """Return True if node is an empty literal that can be filled."""
    if isinstance(node, pt.String):
        return _string_non_empty_equivalent(node) is not None
    if isinstance(node, pt.Number):
        return _number_non_empty_equivalent(node) is not None
    if isinstance(node, pt.PythonNode) and node.type == "atom":
        return _atom_non_empty_equivalent(node) is not None
    return False


def _insert_children(node: pt.PythonNode, opener_value: str, new_text: str) -> None:
    """
    Replace the children of an empty atom with the children parsed from new_text.

    This creates a new parso node from the target text and transplants its
    atom children, preserving the original opener's prefix.
    """
    import parso  # noqa: PLC0415  # avoid top-level circular dependency risk

    orig_prefix: str = node.children[0].prefix
    new_tree = parso.parse(new_text)  # type: ignore[no-untyped-call]
    # The parsed atom is the first (and only) child of file_input.
    new_atom = new_tree.children[0]
    new_children = list(getattr(new_atom, "children", []))
    if new_children:
        new_children[0].prefix = orig_prefix
    node.children = new_children
    for child in new_children:
        child.parent = node


class EmptyLiteralToNonEmpty(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace an empty or zero literal with a non-empty counterpart.

    Targets:
    - Empty strings ``""`` → ``"XX"`` (bytes: ``b"XX"``).
    - Zero integers ``0`` → ``1``.
    - Zero floats ``0.0`` → ``1.0``.
    - Empty lists ``[]`` → ``[None]``.
    - Empty tuples ``()`` → ``(None,)``.
    - Empty dicts ``{}`` → ``{0: 0}``.

    Docstring positions (bare string as first statement of a suite or module) are
    excluded.  Non-empty/non-zero literals are skipped.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position for each mutable empty literal node."""
        if _is_mutable_empty(node):
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the empty literal with a non-empty equivalent."""
        if isinstance(node, pt.String):
            replacement = _string_non_empty_equivalent(node)
            if replacement is not None:
                node.value = replacement
        elif isinstance(node, pt.Number):
            replacement = _number_non_empty_equivalent(node)
            if replacement is not None:
                node.value = replacement
        elif isinstance(node, pt.PythonNode) and node.type == "atom":
            replacement = _atom_non_empty_equivalent(node)
            if replacement is not None:
                _insert_children(node, node.children[0].value, replacement)
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example('x = ""\n', 'x = "XX"\n'),
            Example("x = 0\n", "x = 1\n"),
            Example("x = []\n", "x = [None]\n"),
        )
