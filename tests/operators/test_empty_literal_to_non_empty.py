"""Tests for the EmptyLiteralToNonEmpty operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.empty_literal_to_non_empty import EmptyLiteralToNonEmpty
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply EmptyLiteralToNonEmpty to code at the given occurrence."""
    return mutate_code(code, EmptyLiteralToNonEmpty(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where EmptyLiteralToNonEmpty produces no mutation."""

    def test_non_empty_string(self) -> None:
        """A non-empty string is not mutated."""
        assert mutate('x = "hello"\n') is None

    def test_non_empty_list(self) -> None:
        """A non-empty list is not mutated."""
        assert mutate("x = [1]\n") is None

    def test_non_zero_int(self) -> None:
        """A non-zero integer is not mutated."""
        assert mutate("x = 42\n") is None

    def test_non_empty_tuple(self) -> None:
        """A non-empty tuple literal is not mutated."""
        assert mutate("x = (1, 2)\n") is None

    def test_docstring_skipped(self) -> None:
        """An empty string in docstring position is not mutated."""
        assert mutate('def foo():\n    ""\n    pass\n') is None


class TestStringMutation:
    """EmptyLiteralToNonEmpty fills empty strings."""

    def test_double_quoted_empty_string(self) -> None:
        """An empty double-quoted string becomes 'XX'."""
        assert mutate('x = ""\n') == 'x = "XX"\n'

    def test_single_quoted_empty_string(self) -> None:
        """An empty single-quoted string becomes 'XX'."""
        assert mutate("x = ''\n") == "x = 'XX'\n"

    def test_empty_bytes(self) -> None:
        """An empty bytes literal becomes b'XX'."""
        assert mutate('x = b""\n') == 'x = b"XX"\n'


class TestNumberMutation:
    """EmptyLiteralToNonEmpty fills zero numerics."""

    def test_zero_int(self) -> None:
        """Zero integer becomes 1."""
        assert mutate("x = 0\n") == "x = 1\n"

    def test_zero_float(self) -> None:
        """Zero float becomes 1.0."""
        assert mutate("x = 0.0\n") == "x = 1.0\n"


class TestCollectionMutation:
    """EmptyLiteralToNonEmpty fills empty collection literals."""

    def test_empty_list(self) -> None:
        """An empty list becomes [None]."""
        assert mutate("x = []\n") == "x = [None]\n"

    def test_empty_tuple(self) -> None:
        """An empty tuple becomes (None,)."""
        assert mutate("x = ()\n") == "x = (None,)\n"

    def test_empty_dict(self) -> None:
        """An empty dict becomes {0: 0}."""
        assert mutate("x = {}\n") == "x = {0: 0}\n"


class TestProviderRegistration:
    """EmptyLiteralToNonEmpty is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists EmptyLiteralToNonEmpty."""
        assert "EmptyLiteralToNonEmpty" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the EmptyLiteralToNonEmpty class."""
        assert OperatorProvider()["EmptyLiteralToNonEmpty"] is EmptyLiteralToNonEmpty
