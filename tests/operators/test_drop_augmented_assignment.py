"""Tests for the DropAugmentedAssignment operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_augmented_assignment import DropAugmentedAssignment
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def op() -> DropAugmentedAssignment:
    """Return a DropAugmentedAssignment operator instance."""
    return DropAugmentedAssignment()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropAugmentedAssignment to code at the given occurrence."""
    return mutate_code(code, DropAugmentedAssignment(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropAugmentedAssignment produces no mutation."""

    def test_plain_assignment_not_targeted(self) -> None:
        """A plain assignment is not an augmented assignment."""
        assert mutate("x = y\n") is None

    def test_annotated_assignment_not_targeted(self) -> None:
        """An annotated assignment is not an augmented assignment."""
        assert mutate("x: int = 5\n") is None

    def test_bare_call_not_targeted(self) -> None:
        """A bare function call is not an augmented assignment."""
        assert mutate("foo()\n") is None

    def test_annotation_only_not_targeted(self) -> None:
        """An annotation-only statement is not targeted."""
        assert mutate("x: int\n") is None


class TestAugmentedAssignmentOperators:
    """Each augmented assignment operator is dropped."""

    def test_add_assign(self) -> None:
        """X += y is dropped."""
        assert mutate("x += y\n") == ""

    def test_sub_assign(self) -> None:
        """X -= y is dropped."""
        assert mutate("x -= y\n") == ""

    def test_mul_assign(self) -> None:
        """X *= y is dropped."""
        assert mutate("x *= y\n") == ""

    def test_div_assign(self) -> None:
        """X /= y is dropped."""
        assert mutate("x /= y\n") == ""

    def test_floor_div_assign(self) -> None:
        """X //= y is dropped."""
        assert mutate("x //= y\n") == ""

    def test_mod_assign(self) -> None:
        """X %= y is dropped."""
        assert mutate("x %= y\n") == ""

    def test_pow_assign(self) -> None:
        """X **= y is dropped."""
        assert mutate("x **= y\n") == ""

    def test_rshift_assign(self) -> None:
        """X >>= y is dropped."""
        assert mutate("x >>= y\n") == ""

    def test_lshift_assign(self) -> None:
        """X <<= y is dropped."""
        assert mutate("x <<= y\n") == ""

    def test_or_assign(self) -> None:
        """X |= y is dropped."""
        assert mutate("x |= y\n") == ""

    def test_and_assign(self) -> None:
        """X &= y is dropped."""
        assert mutate("x &= y\n") == ""

    def test_xor_assign(self) -> None:
        """X ^= y is dropped."""
        assert mutate("x ^= y\n") == ""

    def test_matmul_assign(self) -> None:
        """X @= y is dropped."""
        assert mutate("x @= y\n") == ""


class TestRequiredBlock:
    """Required blocks get pass replacement."""

    def test_only_stmt_in_block_becomes_pass(self) -> None:
        """A required block is kept syntactically valid when emptied."""
        code = "if ready:\n    x += 1\nz = w\n"
        expected = "if ready:\n    pass\nz = w\n"
        assert mutate(code) == expected

    def test_function_body_augmented_removed(self) -> None:
        """An augmented assignment inside a function body is removed."""
        code = "def foo():\n    x += 1\n    z = w\n"
        expected = "def foo():\n    z = w\n"
        assert mutate(code) == expected


class TestSemicolonSeparated:
    """Removing one augmented assignment from a semicolon list."""

    def test_remove_first_of_two(self) -> None:
        """The first augmented assignment in a pair is removed."""
        assert mutate("x += 1; y -= 2\n") == "y -= 2\n"

    def test_remove_last_of_two(self) -> None:
        """The second augmented assignment in a pair is removed."""
        assert mutate("x += 1; y -= 2\n", occurrence=1) == "x += 1\n"


class TestProviderRegistration:
    """DropAugmentedAssignment is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists DropAugmentedAssignment."""
        assert "DropAugmentedAssignment" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the correct class."""
        assert OperatorProvider()["DropAugmentedAssignment"] is DropAugmentedAssignment
