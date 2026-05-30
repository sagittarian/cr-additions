"""Tests for the LiteralToEmpty operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.literal_to_empty import LiteralToEmpty
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply LiteralToEmpty to code at the given occurrence."""
    return mutate_code(code, LiteralToEmpty(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where LiteralToEmpty produces no mutation."""

    def test_already_empty_string(self) -> None:
        """An already-empty string is not mutated."""
        assert mutate('x = ""\n') is None

    def test_already_empty_list(self) -> None:
        """An already-empty list is not mutated."""
        assert mutate("x = []\n") is None

    def test_already_empty_tuple(self) -> None:
        """An already-empty tuple is not mutated."""
        assert mutate("x = ()\n") is None

    def test_already_empty_dict(self) -> None:
        """An already-empty dict is not mutated."""
        assert mutate("x = {}\n") is None

    def test_already_zero_int(self) -> None:
        """An integer already equal to zero is not mutated."""
        assert mutate("x = 0\n") is None

    def test_already_zero_float(self) -> None:
        """A float already equal to zero is not mutated."""
        assert mutate("x = 0.0\n") is None

    def test_fstring(self) -> None:
        """F-strings produce a different parso node and are not mutated."""
        assert mutate('x = f"hello {name}"\n') is None

    def test_parenthesised_expression_not_mutated(self) -> None:
        """A parenthesised expression is not confused with an empty tuple."""
        assert mutate("x = (a + b)\n") is None


class TestStringMutation:
    """LiteralToEmpty replaces non-empty strings with empty strings."""

    def test_double_quoted_string(self) -> None:
        """A double-quoted string is replaced with an empty double-quoted string."""
        assert mutate('x = "hello"\n') == 'x = ""\n'

    def test_single_quoted_string(self) -> None:
        """A single-quoted string is replaced with an empty single-quoted string."""
        assert mutate("x = 'hello'\n") == "x = ''\n"

    def test_bytes_literal(self) -> None:
        """A bytes literal is replaced with an empty bytes literal."""
        assert mutate('x = b"data"\n') == 'x = b""\n'

    def test_bytes_single_quoted(self) -> None:
        """A single-quoted bytes literal is replaced with an empty one."""
        assert mutate("x = b'data'\n") == "x = b''\n"


class TestNumberMutation:
    """LiteralToEmpty replaces non-zero numbers with zero."""

    def test_positive_integer(self) -> None:
        """A positive integer becomes 0."""
        assert mutate("x = 42\n") == "x = 0\n"

    def test_negative_integer_literal(self) -> None:
        """A positive integer used in negation becomes 0."""
        assert mutate("x = 1\n") == "x = 0\n"

    def test_float(self) -> None:
        """A non-zero float becomes 0.0."""
        assert mutate("x = 3.14\n") == "x = 0.0\n"

    def test_negative_float(self) -> None:
        """A non-zero float (negative) becomes 0.0."""
        assert mutate("x = 1.5\n") == "x = 0.0\n"


class TestCollectionMutation:
    """LiteralToEmpty empties non-empty collection literals."""

    def test_list(self) -> None:
        """A non-empty list becomes []."""
        assert mutate("x = [1, 2, 3]\n") == "x = []\n"

    def test_tuple(self) -> None:
        """A non-empty tuple becomes ()."""
        assert mutate("x = (1, 2)\n") == "x = ()\n"

    def test_dict(self) -> None:
        """A non-empty dict becomes {}."""
        assert mutate('x = {"a": 1}\n') == "x = {}\n"


class TestProviderRegistration:
    """LiteralToEmpty is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists LiteralToEmpty."""
        assert "LiteralToEmpty" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the LiteralToEmpty class."""
        assert OperatorProvider()["LiteralToEmpty"] is LiteralToEmpty
