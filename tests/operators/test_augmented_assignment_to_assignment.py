"""Tests for the AugmentedAssignmentToAssignment operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.augmented_assignment_to_assignment import (
    AugmentedAssignmentToAssignment,
)
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def op() -> AugmentedAssignmentToAssignment:
    """Return an AugmentedAssignmentToAssignment operator instance."""
    return AugmentedAssignmentToAssignment()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply AugmentedAssignmentToAssignment to code at the given occurrence."""
    return mutate_code(  # type: ignore[no-any-return]
        code, AugmentedAssignmentToAssignment(), occurrence
    )


class TestNoMutation:
    """Cases where the operator produces no mutation."""

    def test_plain_assignment_not_targeted(self) -> None:
        """A plain assignment is not an augmented assignment."""
        assert mutate("x = y\n") is None

    def test_annotated_assignment_not_targeted(self) -> None:
        """An annotated assignment is not an augmented assignment."""
        assert mutate("x: int = 5\n") is None

    def test_bare_call_not_targeted(self) -> None:
        """A bare function call is not an augmented assignment."""
        assert mutate("foo()\n") is None


class TestConversionBehavior:
    """Each augmented operator is converted to plain assignment."""

    def test_add_assign_to_assign(self) -> None:
        """X += y becomes x = y."""
        assert mutate("x += y\n") == "x = y\n"

    def test_sub_assign_to_assign(self) -> None:
        """X -= y becomes x = y."""
        assert mutate("x -= y\n") == "x = y\n"

    def test_mul_assign_to_assign(self) -> None:
        """X *= y becomes x = y."""
        assert mutate("x *= y\n") == "x = y\n"

    def test_floor_div_assign_to_assign(self) -> None:
        """X //= y becomes x = y."""
        assert mutate("x //= y\n") == "x = y\n"

    def test_or_assign_to_assign(self) -> None:
        """X |= y becomes x = y."""
        assert mutate("x |= y\n") == "x = y\n"

    def test_matmul_assign_to_assign(self) -> None:
        """X @= y becomes x = y."""
        assert mutate("x @= y\n") == "x = y\n"

    def test_preserves_surrounding_code(self) -> None:
        """Conversion preserves surrounding code."""
        code = "def foo():\n    x += y\n    z = w\n"
        expected = "def foo():\n    x = y\n    z = w\n"
        assert mutate(code) == expected


class TestOccurrenceSelection:
    """Occurrence indexing selects the correct mutation."""

    def test_multiple_augmented_assignments(self) -> None:
        """Multiple augmented assignments are each independently convertible."""
        code = "x += 1\ny -= 2\n"
        assert mutate(code, occurrence=0) == "x = 1\ny -= 2\n"
        assert mutate(code, occurrence=1) == "x += 1\ny = 2\n"


class TestProviderRegistration:
    """AugmentedAssignmentToAssignment is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists AugmentedAssignmentToAssignment."""
        assert "AugmentedAssignmentToAssignment" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the correct class."""
        assert (
            OperatorProvider()["AugmentedAssignmentToAssignment"]
            is AugmentedAssignmentToAssignment
        )
