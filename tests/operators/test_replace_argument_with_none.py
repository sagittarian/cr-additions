"""Tests for the ReplaceArgumentWithNone operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.replace_argument_with_none import ReplaceArgumentWithNone


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply ReplaceArgumentWithNone to code at the given occurrence."""
    return mutate_code(code, ReplaceArgumentWithNone(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where ReplaceArgumentWithNone produces no mutation."""

    def test_no_args(self) -> None:
        """A call with no arguments yields no positions."""
        assert mutate("foo()\n") is None

    def test_arg_already_none(self) -> None:
        """An argument already equal to None is not replaced."""
        assert mutate("foo(None)\n") is None

    def test_all_none_args(self) -> None:
        """A call where all args are None yields no positions."""
        assert mutate("foo(None, None)\n") is None

    def test_non_call(self) -> None:
        """An attribute access trailer yields no positions."""
        assert mutate("x.y\n") is None


class TestReplacePositional:
    """Replacing positional arguments with None."""

    def test_single_arg(self) -> None:
        """A single positional argument is replaced with None."""
        assert mutate("foo(a)\n") == "foo(None)\n"

    def test_first_of_two(self) -> None:
        """The first of two positional arguments is replaced."""
        assert mutate("foo(a, b)\n", occurrence=0) == "foo(None, b)\n"

    def test_second_of_two(self) -> None:
        """The second of two positional arguments is replaced."""
        assert mutate("foo(a, b)\n", occurrence=1) == "foo(a, None)\n"

    def test_skips_none_arg(self) -> None:
        """None arguments are skipped and other args are still targeted."""
        code = "foo(None, b)\n"
        assert mutate(code, occurrence=0) == "foo(None, None)\n"


class TestReplaceKeyword:
    """Replacing keyword arguments with None."""

    def test_keyword_arg_value_replaced(self) -> None:
        """A keyword arg's value is replaced; the name is preserved."""
        assert mutate("foo(k=v)\n") == "foo(k=None)\n"

    def test_keyword_in_mixed_call(self) -> None:
        """A keyword arg in a mixed call is targeted."""
        assert mutate("foo(a, k=v)\n", occurrence=1) == "foo(a, k=None)\n"


class TestProviderRegistration:
    """ReplaceArgumentWithNone is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists ReplaceArgumentWithNone."""
        assert "ReplaceArgumentWithNone" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the ReplaceArgumentWithNone class."""
        assert OperatorProvider()["ReplaceArgumentWithNone"] is ReplaceArgumentWithNone
