"""MutateDictKeys operator: perturb dict keys to break key-sensitive lookups."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

from cr_additions.operators.mutate_string_literal import _parse_string_parts


def _is_dict_string_key(node: pt.String) -> bool:
    """Return True if this string literal is a key in a dict display."""
    parent = node.parent
    if not (isinstance(parent, pt.PythonNode) and parent.type == "dictorsetmaker"):
        return False
    children = parent.children
    idx = children.index(node)
    # A dict key is immediately followed by ':', distinguishing it from set elements.
    return (
        idx + 1 < len(children)
        and isinstance(children[idx + 1], pt.Operator)
        and children[idx + 1].value == ":"
    )


def _is_mutable_string_key(node: pt.String) -> bool:
    """Return True if this string is a dict key that can be affixed with XX."""
    return _is_dict_string_key(node) and _parse_string_parts(node.value) is not None


def _find_call_trailer(argument: pt.PythonNode) -> pt.PythonNode | None:
    """Walk up from a keyword argument node to find the enclosing call trailer."""
    container = argument.parent
    if isinstance(container, pt.PythonNode) and container.type == "arglist":
        container = container.parent
    if not (isinstance(container, pt.PythonNode) and container.type == "trailer"):
        return None  # pragma: no cover  # arguments are always inside call trailers
    return container


def _is_kwarg_name_in_dict_call(node: pt.Name) -> bool:
    """Return True if this Name is the key of a keyword argument in a dict() call."""
    parent = node.parent
    if not (isinstance(parent, pt.PythonNode) and parent.type == "argument"):
        return False
    if parent.children[0] is not node:
        return False
    trailer = _find_call_trailer(parent)
    if trailer is None:
        return False  # pragma: no cover  # see _find_call_trailer
    atom_expr = trailer.parent
    if not isinstance(atom_expr, pt.PythonNode):
        return False  # pragma: no cover  # trailers are always inside atom_expr
    callee = atom_expr.children[0]
    return isinstance(callee, pt.Name) and callee.value == "dict"


def _affix_string_key(node: pt.String) -> None:
    """Mutate a string literal dict key by affixing XX around its content."""
    parts = _parse_string_parts(node.value)
    if parts is None:
        return  # pragma: no cover  # mutation_positions guards this
    prefix, quote, content = parts
    node.value = prefix + quote + "XX" + content + "XX" + quote


class MutateDictKeys(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Perturb dict keys to surface key-sensitive lookup bugs.

    Two target forms:
    - **Dict display**: string-literal keys in ``{"key": value}`` are affixed with
      ``XX`` markers (e.g., ``"key"`` → ``"XXkeyXX"``).
    - **Dict call**: keyword argument names in ``dict(key=value)`` calls get ``XX``
      appended (e.g., ``dict(key=value)`` → ``dict(keyXX=value)``).

    Non-string literal keys, set displays, triple-quoted strings, and keyword
    arguments in non-``dict`` calls are not targeted.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position per mutable dict key."""
        is_dict_key = isinstance(node, pt.String) and _is_mutable_string_key(node)
        is_kwarg_name = isinstance(node, pt.Name) and _is_kwarg_name_in_dict_call(node)
        if is_dict_key or is_kwarg_name:
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Affix XX to the dict key (string key or kwarg name)."""
        if isinstance(node, pt.String):
            _affix_string_key(node)
        elif isinstance(node, pt.Name):
            node.value = node.value + "XX"
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example('x = {"a": 1}\n', 'x = {"XXaXX": 1}\n'),
            Example("x = dict(a=1)\n", "x = dict(aXX=1)\n"),
        )
