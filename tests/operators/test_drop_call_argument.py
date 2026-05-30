"""Tests for the DropCallArgument operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_call_argument import DropCallArgument
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropCallArgument to code at the given occurrence."""
    return mutate_code(code, DropCallArgument(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropCallArgument produces no mutation."""

    def test_no_args_call(self) -> None:
        """A call with no arguments yields no positions."""
        assert mutate("foo()\n") is None

    def test_star_args_only(self) -> None:
        """A call with only *args unpacking is skipped."""
        assert mutate("foo(*args)\n") is None

    def test_double_star_only(self) -> None:
        """A call with only **kwargs unpacking is skipped."""
        assert mutate("foo(**kw)\n") is None

    def test_non_call_trailer(self) -> None:
        """An attribute access trailer is not targeted."""
        assert mutate("x.y\n") is None


class TestSingleArg:
    """Dropping the only argument from a single-argument call."""

    def test_single_positional(self) -> None:
        """A single positional argument is removed, leaving an empty call."""
        assert mutate("foo(a)\n") == "foo()\n"

    def test_single_keyword(self) -> None:
        """A single keyword argument is removed."""
        assert mutate("foo(k=v)\n") == "foo()\n"

    def test_single_arg_in_nested_call(self) -> None:
        """The single argument inside a nested call is removed."""
        assert mutate("bar(foo(a))\n", occurrence=1) == "bar(foo())\n"


class TestMultipleArgs:
    """Dropping one argument from a multi-argument call."""

    def test_remove_first_of_two(self) -> None:
        """The first argument of two is removed at occurrence 0."""
        assert mutate("foo(a, b)\n", occurrence=0) == "foo(b)\n"

    def test_remove_second_of_two(self) -> None:
        """The second argument of two is removed at occurrence 1."""
        assert mutate("foo(a, b)\n", occurrence=1) == "foo(a)\n"

    def test_remove_first_of_three(self) -> None:
        """The first argument of three is removed."""
        assert mutate("foo(a, b, c)\n", occurrence=0) == "foo(b, c)\n"

    def test_remove_middle_of_three(self) -> None:
        """The middle argument of three is removed."""
        assert mutate("foo(a, b, c)\n", occurrence=1) == "foo(a, c)\n"

    def test_remove_last_of_three(self) -> None:
        """The last argument of three is removed."""
        assert mutate("foo(a, b, c)\n", occurrence=2) == "foo(a, b)\n"

    def test_remove_keyword_arg(self) -> None:
        """A keyword argument can be removed."""
        assert mutate("foo(a, k=v)\n", occurrence=1) == "foo(a)\n"

    def test_star_args_skipped(self) -> None:
        """*args unpacking arguments are skipped; other args are still targeted."""
        assert mutate("foo(a, *args)\n", occurrence=0) == "foo(*args)\n"


class TestProviderRegistration:
    """DropCallArgument is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists DropCallArgument."""
        assert "DropCallArgument" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the DropCallArgument class."""
        assert OperatorProvider()["DropCallArgument"] is DropCallArgument
