"""Tests for the DropElseClause operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_else_clause import DropElseClause
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def op() -> DropElseClause:
    """Return a DropElseClause operator instance."""
    return DropElseClause()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropElseClause to code at the given occurrence."""
    return mutate_code(code, DropElseClause(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropElseClause produces no mutation."""

    def test_if_without_else(self) -> None:
        """An if without else produces no mutation."""
        assert mutate("if x:\n    a()\n") is None

    def test_for_without_else(self) -> None:
        """A for without else produces no mutation."""
        assert mutate("for i in x:\n    a()\n") is None

    def test_while_without_else(self) -> None:
        """A while without else produces no mutation."""
        assert mutate("while x:\n    a()\n") is None

    def test_try_without_else(self) -> None:
        """A try/except without else produces no mutation."""
        assert mutate("try:\n    a()\nexcept:\n    b()\n") is None

    def test_plain_statement_not_targeted(self) -> None:
        """A plain statement produces no mutation."""
        assert mutate("x = 1\n") is None


class TestIfElse:
    """DropElseClause removes the else clause from if statements."""

    def test_if_else(self) -> None:
        """The else clause is removed from an if/else."""
        code = "if x:\n    a()\nelse:\n    b()\n"
        expected = "if x:\n    a()\n"
        assert mutate(code) == expected

    def test_if_elif_else(self) -> None:
        """The else clause is removed from an if/elif/else."""
        code = "if x:\n    a()\nelif y:\n    b()\nelse:\n    c()\n"
        expected = "if x:\n    a()\nelif y:\n    b()\n"
        assert mutate(code) == expected


class TestForElse:
    """DropElseClause removes the else clause from for loops."""

    def test_for_else(self) -> None:
        """The else clause is removed from a for/else."""
        code = "for i in x:\n    a()\nelse:\n    b()\n"
        expected = "for i in x:\n    a()\n"
        assert mutate(code) == expected


class TestWhileElse:
    """DropElseClause removes the else clause from while loops."""

    def test_while_else(self) -> None:
        """The else clause is removed from a while/else."""
        code = "while x:\n    a()\nelse:\n    b()\n"
        expected = "while x:\n    a()\n"
        assert mutate(code) == expected


class TestTryElse:
    """DropElseClause removes the else clause from try statements."""

    def test_try_except_else(self) -> None:
        """The else clause is removed from a try/except/else."""
        code = "try:\n    a()\nexcept:\n    b()\nelse:\n    c()\n"
        expected = "try:\n    a()\nexcept:\n    b()\n"
        assert mutate(code) == expected

    def test_try_except_else_finally(self) -> None:
        """The else clause is removed from try/except/else/finally, keeping finally."""
        code = "try:\n    a()\nexcept:\n    b()\nelse:\n    c()\nfinally:\n    d()\n"
        expected = "try:\n    a()\nexcept:\n    b()\nfinally:\n    d()\n"
        assert mutate(code) == expected


class TestOccurrenceSelection:
    """Multiple else clauses are independently targetable."""

    def test_multiple_if_else(self) -> None:
        """Multiple if/else blocks each have their own else target."""
        code = "if x:\n    a()\nelse:\n    b()\nif y:\n    c()\nelse:\n    d()\n"
        result0 = mutate(code, occurrence=0)
        result1 = mutate(code, occurrence=1)
        assert result0 == "if x:\n    a()\nif y:\n    c()\nelse:\n    d()\n"
        assert result1 == "if x:\n    a()\nelse:\n    b()\nif y:\n    c()\n"


class TestProviderRegistration:
    """DropElseClause is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists DropElseClause."""
        assert "DropElseClause" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the correct class."""
        assert OperatorProvider()["DropElseClause"] is DropElseClause
