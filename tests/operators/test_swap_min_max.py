"""Tests for the SwapMinMax operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_min_max import SwapMinMax


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply SwapMinMax to code at the given occurrence."""
    return mutate_code(code, SwapMinMax(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where SwapMinMax produces no mutation."""

    def test_min_not_a_call(self) -> None:
        """A bare ``min`` name that is not a call is not mutated."""
        assert mutate("x = min\n") is None

    def test_other_call(self) -> None:
        """A call to a name other than min/max is not mutated."""
        assert mutate("foo(x)\n") is None

    def test_min_shadowed(self) -> None:
        """A module-level rebinding of ``min`` suppresses the mutation."""
        assert mutate("min = lambda x: x\nmin(y)\n") is None

    def test_max_shadowed(self) -> None:
        """A module-level rebinding of ``max`` suppresses the mutation."""
        assert mutate("max = lambda x: x\nmax(y)\n") is None


class TestSwap:
    """SwapMinMax swaps min↔max."""

    def test_min_to_max(self) -> None:
        """min(x) → max(x)."""
        assert mutate("min(x)\n") == "max(x)\n"

    def test_max_to_min(self) -> None:
        """max(x) → min(x)."""
        assert mutate("max(x)\n") == "min(x)\n"

    def test_other_module_assignment_does_not_suppress(self) -> None:
        """An assignment to a different name does not suppress the swap."""
        assert mutate("x = 1\nmin(x)\n") == "x = 1\nmax(x)\n"

    def test_min_in_expression(self) -> None:
        """min(...) in a larger expression is swapped."""
        code = "y = min(a, b)\n"
        assert mutate(code) == "y = max(a, b)\n"

    def test_multiple_calls(self) -> None:
        """Multiple min/max calls are swapped by occurrence index."""
        code = "min(a)\nmax(b)\n"
        assert mutate(code, occurrence=0) == "max(a)\nmax(b)\n"
        assert mutate(code, occurrence=1) == "min(a)\nmin(b)\n"


class TestProviderRegistration:
    """SwapMinMax is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists SwapMinMax."""
        assert "SwapMinMax" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the SwapMinMax class."""
        assert OperatorProvider()["SwapMinMax"] is SwapMinMax
