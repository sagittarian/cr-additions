"""Tests for the SwapLenSum operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_len_sum import SwapLenSum


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply SwapLenSum to code at the given occurrence."""
    return mutate_code(code, SwapLenSum(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where SwapLenSum produces no mutation."""

    def test_not_a_call(self) -> None:
        """A bare ``len`` name that is not a call is not mutated."""
        assert mutate("x = len\n") is None

    def test_other_call(self) -> None:
        """A call to a name other than len/sum is not mutated."""
        assert mutate("foo(x)\n") is None

    def test_len_shadowed(self) -> None:
        """A module-level rebinding of ``len`` suppresses the mutation."""
        assert mutate("len = lambda x: x\nlen(y)\n") is None

    def test_sum_shadowed(self) -> None:
        """A module-level rebinding of ``sum`` suppresses the mutation."""
        assert mutate("sum = lambda x: x\nsum(y)\n") is None


class TestSwap:
    """SwapLenSum swaps len↔sum."""

    def test_len_to_sum(self) -> None:
        """len(x) → sum(x)."""
        assert mutate("len(x)\n") == "sum(x)\n"

    def test_sum_to_len(self) -> None:
        """sum(x) → len(x)."""
        assert mutate("sum(x)\n") == "len(x)\n"

    def test_other_module_assignment_does_not_suppress(self) -> None:
        """An assignment to a different name does not suppress the swap."""
        assert mutate("x = 1\nlen(x)\n") == "x = 1\nsum(x)\n"

    def test_len_in_expression(self) -> None:
        """len(...) used in a larger expression is swapped."""
        code = "y = len(a)\n"
        assert mutate(code) == "y = sum(a)\n"

    def test_multiple_calls(self) -> None:
        """Multiple len/sum calls are swapped by occurrence index."""
        code = "len(a)\nsum(b)\n"
        assert mutate(code, occurrence=0) == "sum(a)\nsum(b)\n"
        assert mutate(code, occurrence=1) == "len(a)\nlen(b)\n"


class TestProviderRegistration:
    """SwapLenSum is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists SwapLenSum."""
        assert "SwapLenSum" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the SwapLenSum class."""
        assert OperatorProvider()["SwapLenSum"] is SwapLenSum
