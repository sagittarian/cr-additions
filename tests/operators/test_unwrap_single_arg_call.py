"""Tests for the UnwrapSingleArgCall operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.unwrap_single_arg_call import UnwrapSingleArgCall


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply UnwrapSingleArgCall to code at the given occurrence."""
    return mutate_code(code, UnwrapSingleArgCall(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where UnwrapSingleArgCall produces no mutation."""

    def test_no_args_call(self) -> None:
        """A call with no arguments is not unwrapped."""
        assert mutate("foo()\n") is None

    def test_two_arg_call(self) -> None:
        """A call with two positional arguments is not unwrapped."""
        assert mutate("foo(a, b)\n") is None

    def test_keyword_arg(self) -> None:
        """A call with a keyword argument is not unwrapped."""
        assert mutate("foo(k=v)\n") is None

    def test_star_arg(self) -> None:
        """A call with *args is not unwrapped."""
        assert mutate("foo(*args)\n") is None

    def test_double_star_arg(self) -> None:
        """A call with **kwargs is not unwrapped."""
        assert mutate("foo(**kw)\n") is None

    def test_callee_is_complex_expression(self) -> None:
        """A call where the callee is a complex expression is not unwrapped."""
        assert mutate("(lambda x: x)(a)\n") is None


class TestUnwrap:
    """UnwrapSingleArgCall replaces func(arg) with arg."""

    def test_simple_name_call(self) -> None:
        """A call on a simple name is replaced with its argument."""
        assert mutate("foo(a)\n") == "a\n"

    def test_attribute_call(self) -> None:
        """A call via attribute access is replaced with its argument."""
        assert mutate("obj.foo(a)\n") == "a\n"

    def test_builtin_int(self) -> None:
        """int(x) → x."""
        assert mutate("int(x)\n") == "x\n"

    def test_expression_argument(self) -> None:
        """The argument can be an expression, not just a name."""
        assert mutate("foo(a + b)\n") == "a + b\n"

    def test_multiple_unwrappable_calls(self) -> None:
        """Multiple single-arg calls are targeted by occurrence."""
        code = "foo(a)\nbar(b)\n"
        assert mutate(code, occurrence=0) == "a\nbar(b)\n"
        assert mutate(code, occurrence=1) == "foo(a)\nb\n"


class TestProviderRegistration:
    """UnwrapSingleArgCall is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists UnwrapSingleArgCall."""
        assert "UnwrapSingleArgCall" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the UnwrapSingleArgCall class."""
        assert OperatorProvider()["UnwrapSingleArgCall"] is UnwrapSingleArgCall
