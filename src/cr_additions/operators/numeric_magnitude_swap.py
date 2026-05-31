"""NumericMagnitudeSwap: push small literals up and large ones down."""

from collections.abc import Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

_SMALL_THRESHOLD = 9
"""Integers with abs(n) <= this value are considered 'small'."""

_LARGE_THRESHOLD = 100
"""Integers with abs(n) >= this value are considered 'large'."""

_LARGE_INT_REPLACEMENT = "1000000"
"""Replacement value for small integers."""

_SMALL_INT_REPLACEMENT = "1"
"""Replacement value for large integers."""

_LARGE_FLOAT_REPLACEMENT = "1e6"
"""Replacement value for small floats."""

_SMALL_FLOAT_REPLACEMENT = "1.0"
"""Replacement value for large floats."""


def _float_replacement(n: float) -> str | None:
    """Return the replacement for a float magnitude, or None if in the middle range."""
    if n == 0.0:
        return None
    if n <= _SMALL_THRESHOLD:
        return _LARGE_FLOAT_REPLACEMENT
    if n >= _LARGE_THRESHOLD:
        return _SMALL_FLOAT_REPLACEMENT
    return None


def _int_replacement(n: int) -> str | None:
    """Return the replacement for an integer magnitude, or None if in middle range."""
    if n == 0:
        return None
    if n <= _SMALL_THRESHOLD:
        return _LARGE_INT_REPLACEMENT
    if n >= _LARGE_THRESHOLD:
        return _SMALL_INT_REPLACEMENT
    return None


def _numeric_magnitude_replacement(node: pt.Number) -> str | None:
    """
    Return the magnitude-swapped replacement for a numeric literal, or None.

    Small integers (abs <= 9) become 1_000_000; large integers (abs >= 100)
    become 1.  The same thresholds apply to floats.  Values in 10-99 are left
    unchanged.  Zero is excluded.
    """
    value = node.value
    is_float = "." in value or ("e" in value.lower() and not value.startswith("0x"))
    if is_float:
        try:
            return _float_replacement(abs(float(value)))
        except ValueError:  # pragma: no cover  # parso never emits invalid floats
            return None
    try:
        return _int_replacement(abs(int(value, 0)))
    except ValueError:  # pragma: no cover  # parso never emits invalid int literals
        return None


class NumericMagnitudeSwap(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
    """
    Replace small numeric literals with a large value and vice versa.

    Small (``abs(n) <= 9``) integer or float literals become ``1000000`` or
    ``1e6`` respectively.  Large (``abs(n) >= 100``) integers or floats become
    ``1`` or ``1.0``.  Values in the range 10-99 are left unchanged.

    Zero is excluded (already covered by ``EmptyLiteralToNonEmpty``).

    This operator targets a different bug class than Cosmic Ray's
    ``NumberReplacer`` (+-1): it surfaces timeouts, retry counts, batch sizes,
    and buffer limits that aren't tested across very different magnitudes.
    """

    def mutation_positions(
        self, node: t.BaseNode
    ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
        """Yield one position for each magnitude-swappable numeric literal."""
        if (
            isinstance(node, pt.Number)
            and _numeric_magnitude_replacement(node) is not None
        ):
            yield (node.start_pos, node.end_pos)

    def mutate(self, node: t.BaseNode, index: int) -> t.BaseNode | None:
        """Replace the numeric literal with its magnitude-swapped counterpart."""
        if not isinstance(node, pt.Number):
            return node  # pragma: no cover  # mutation_positions guards this
        replacement = _numeric_magnitude_replacement(node)
        if replacement is not None:
            node.value = replacement
        return node

    @classmethod
    def examples(cls) -> tuple[Example, ...]:
        """Return example mutations for documentation and testing."""
        return (
            Example("x = 5\n", "x = 1000000\n"),
            Example("x = 1000\n", "x = 1\n"),
        )
