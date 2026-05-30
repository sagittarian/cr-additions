"""Tests for the SwapSymmetricStringMethods operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_symmetric_string_methods import (
    SwapSymmetricStringMethods,
)


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply SwapSymmetricStringMethods to code at the given occurrence."""
    return mutate_code(code, SwapSymmetricStringMethods(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where SwapSymmetricStringMethods produces no mutation."""

    def test_non_symmetric_method(self) -> None:
        """A method not in any symmetric pair is not swapped."""
        assert mutate("s.replace(a, b)\n") is None

    def test_attribute_only(self) -> None:
        """An attribute access without a call is not swapped."""
        assert mutate("s.lower\n") is None

    def test_name_used_as_variable_not_method(self) -> None:
        """A pair name used as a variable (not a method) is not swapped."""
        assert mutate("lower = x\n") is None

    def test_name_used_as_subscript_key(self) -> None:
        """A pair name inside a subscript is not swapped."""
        assert mutate("x[lower]\n") is None

    def test_method_with_wrong_receiver(self) -> None:
        """A method on a raw name is still targeted (type-blind operator)."""
        # This confirms the type-blind nature: `x.lower()` is targeted
        # even if x is not a string.
        assert mutate("x.lower()\n") == "x.upper()\n"


class TestPairs:
    """Each symmetric pair is swapped in both directions."""

    def test_lower_to_upper(self) -> None:
        """s.lower() → s.upper()."""
        assert mutate("s.lower()\n") == "s.upper()\n"

    def test_upper_to_lower(self) -> None:
        """s.upper() → s.lower()."""
        assert mutate("s.upper()\n") == "s.lower()\n"

    def test_lstrip_to_rstrip(self) -> None:
        """s.lstrip() → s.rstrip()."""
        assert mutate("s.lstrip()\n") == "s.rstrip()\n"

    def test_rstrip_to_lstrip(self) -> None:
        """s.rstrip() → s.lstrip()."""
        assert mutate("s.rstrip()\n") == "s.lstrip()\n"

    def test_find_to_rfind(self) -> None:
        """s.find(x) → s.rfind(x)."""
        assert mutate("s.find(x)\n") == "s.rfind(x)\n"

    def test_rfind_to_find(self) -> None:
        """s.rfind(x) → s.find(x)."""
        assert mutate("s.rfind(x)\n") == "s.find(x)\n"

    def test_ljust_to_rjust(self) -> None:
        """s.ljust(n) → s.rjust(n)."""
        assert mutate("s.ljust(n)\n") == "s.rjust(n)\n"

    def test_index_to_rindex(self) -> None:
        """s.index(x) → s.rindex(x)."""
        assert mutate("s.index(x)\n") == "s.rindex(x)\n"

    def test_removeprefix_to_removesuffix(self) -> None:
        """s.removeprefix(x) → s.removesuffix(x)."""
        assert mutate("s.removeprefix(x)\n") == "s.removesuffix(x)\n"

    def test_partition_to_rpartition(self) -> None:
        """s.partition(x) → s.rpartition(x)."""
        assert mutate("s.partition(x)\n") == "s.rpartition(x)\n"

    def test_split_to_rsplit(self) -> None:
        """s.split() → s.rsplit()."""
        assert mutate("s.split()\n") == "s.rsplit()\n"

    def test_rsplit_to_split(self) -> None:
        """s.rsplit() → s.split()."""
        assert mutate("s.rsplit()\n") == "s.split()\n"


class TestInContext:
    """SwapSymmetricStringMethods works in various expression contexts."""

    def test_in_assignment(self) -> None:
        """A method swap in an assignment target value."""
        assert mutate("x = s.lower()\n") == "x = s.upper()\n"

    def test_multiple_methods(self) -> None:
        """Multiple symmetric calls are targeted by occurrence."""
        code = "s.lower()\ns.upper()\n"
        assert mutate(code, occurrence=0) == "s.upper()\ns.upper()\n"
        assert mutate(code, occurrence=1) == "s.lower()\ns.lower()\n"


class TestProviderRegistration:
    """SwapSymmetricStringMethods is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists SwapSymmetricStringMethods."""
        assert "SwapSymmetricStringMethods" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the SwapSymmetricStringMethods class."""
        provider = OperatorProvider()
        assert provider["SwapSymmetricStringMethods"] is SwapSymmetricStringMethods
