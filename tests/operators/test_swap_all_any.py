"""Tests for the SwapAllAny operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_all_any import SwapAllAny


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply SwapAllAny to code at the given occurrence."""
    return mutate_code(code, SwapAllAny(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where SwapAllAny produces no mutation."""

    def test_all_not_a_call(self) -> None:
        """A bare ``all`` name that is not a call is not mutated."""
        assert mutate("x = all\n") is None

    def test_other_call(self) -> None:
        """A call to a name other than all/any is not mutated."""
        assert mutate("foo(x)\n") is None

    def test_all_shadowed(self) -> None:
        """A module-level rebinding of ``all`` suppresses the mutation."""
        assert mutate("all = lambda x: x\nall(y)\n") is None

    def test_any_shadowed(self) -> None:
        """A module-level rebinding of ``any`` suppresses the mutation."""
        assert mutate("any = lambda x: x\nany(y)\n") is None


class TestSwap:
    """SwapAllAny swaps all↔any."""

    def test_all_to_any(self) -> None:
        """all(x) → any(x)."""
        assert mutate("all(x)\n") == "any(x)\n"

    def test_other_module_assignment_does_not_suppress(self) -> None:
        """An assignment to a different name does not suppress the swap."""
        assert mutate("x = 1\nall(x)\n") == "x = 1\nany(x)\n"

    def test_any_to_all(self) -> None:
        """any(x) → all(x)."""
        assert mutate("any(x)\n") == "all(x)\n"

    def test_all_in_if(self) -> None:
        """all(...) in an if condition is swapped."""
        code = "if all(x for x in y):\n    pass\n"
        expected = "if any(x for x in y):\n    pass\n"
        assert mutate(code) == expected

    def test_multiple_calls(self) -> None:
        """Multiple all/any calls are swapped by occurrence index."""
        code = "all(a)\nany(b)\n"
        assert mutate(code, occurrence=0) == "any(a)\nany(b)\n"
        assert mutate(code, occurrence=1) == "all(a)\nall(b)\n"


class TestProviderRegistration:
    """SwapAllAny is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists SwapAllAny."""
        assert "SwapAllAny" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the SwapAllAny class."""
        assert OperatorProvider()["SwapAllAny"] is SwapAllAny
