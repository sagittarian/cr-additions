"""
Tests for the UnwrapSingleArgCall operator.

UnwrapSingleArgCall replaces a single-argument call ``func(arg)`` with just
its argument ``arg`` (e.g. ``escape_html(x)`` -> ``x``).

It only mutates a call whose RESULT IS USED -- the call is assigned to a
variable, passed as an argument, returned, used in a condition/expression,
etc. It must NOT mutate a call that is a bare expression statement (the call
standing alone on its own line, its result discarded).

It still only targets calls whose callee is a bare name or attribute chain
(``foo``, ``obj.method``) and whose call has exactly one positional argument
(no keyword args, no ``*``/``**`` unpacking, not multiple args).
"""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.unwrap_single_arg_call import UnwrapSingleArgCall


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply UnwrapSingleArgCall to code at the given occurrence."""
    return mutate_code(code, UnwrapSingleArgCall(), occurrence)  # type: ignore[no-any-return]


class TestResultDiscarded:
    """A call that is a bare expression statement is not unwrapped."""

    def test_bare_name_call(self) -> None:
        """A bare-statement call on a simple name is not a site."""
        assert mutate("foo(a)\n") is None

    def test_bare_attribute_call(self) -> None:
        """A bare-statement call via attribute access is not a site."""
        assert mutate("obj.foo(a)\n") is None

    def test_bare_builtin_call(self) -> None:
        """A bare-statement builtin call is not a site."""
        assert mutate("int(x)\n") is None

    def test_bare_call_with_expression_argument(self) -> None:
        """A bare-statement call with an expression argument is not a site."""
        assert mutate("foo(a + b)\n") is None


class TestUnsupportedCallShape:
    """
    Calls whose shape is unsupported are never unwrapped.

    These are placed in a result-used position (assignment) so they would be
    valid sites if not for their shape -- proving the shape, not the discarded
    result, is what prevents the mutation.
    """

    def test_no_args_call(self) -> None:
        """A call with no arguments is not unwrapped."""
        assert mutate("y = foo()\n") is None

    def test_two_arg_call(self) -> None:
        """A call with two positional arguments is not unwrapped."""
        assert mutate("y = foo(a, b)\n") is None

    def test_keyword_arg(self) -> None:
        """A call with a keyword argument is not unwrapped."""
        assert mutate("y = foo(k=v)\n") is None

    def test_star_arg(self) -> None:
        """A call with *args is not unwrapped."""
        assert mutate("y = foo(*args)\n") is None

    def test_double_star_arg(self) -> None:
        """A call with **kwargs is not unwrapped."""
        assert mutate("y = foo(**kw)\n") is None

    def test_callee_is_complex_expression(self) -> None:
        """A call where the callee is a complex expression is not unwrapped."""
        assert mutate("y = (lambda x: x)(a)\n") is None


class TestResultUsed:
    """UnwrapSingleArgCall replaces func(arg) with arg when the result is used."""

    def test_assigned_name_argument(self) -> None:
        """An assigned single-arg call is replaced with its argument."""
        assert (
            mutate("output_str = escape_html(unescaped_str)\n")
            == "output_str = unescaped_str\n"
        )

    def test_assigned_expression_argument(self) -> None:
        """The argument can be an expression, not just a name."""
        assert mutate("y = foo(a + b)\n") == "y = a + b\n"

    def test_passed_as_argument(self) -> None:
        """
        A call passed as an argument to another call is unwrapped.

        The outer ``print(...)`` is a bare statement and is not a site; the
        inner ``int(x)`` is passed as an argument, so it is the only site.
        """
        assert mutate("print(int(x))\n") == "print(x)\n"

    def test_returned(self) -> None:
        """A call whose result is returned is unwrapped."""
        assert mutate("def f():\n    return foo(a)\n") == "def f():\n    return a\n"

    def test_used_in_condition(self) -> None:
        """A call used in an if-condition is unwrapped."""
        assert mutate("if bool(x):\n    pass\n") == "if x:\n    pass\n"

    def test_multiple_unwrappable_calls(self) -> None:
        """Multiple used single-arg calls are targeted by occurrence."""
        code = "y = foo(a)\nz = bar(b)\n"
        assert mutate(code, occurrence=0) == "y = a\nz = bar(b)\n"
        assert mutate(code, occurrence=1) == "y = foo(a)\nz = b\n"


class TestProviderRegistration:
    """UnwrapSingleArgCall is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists UnwrapSingleArgCall."""
        assert "UnwrapSingleArgCall" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the UnwrapSingleArgCall class."""
        assert OperatorProvider()["UnwrapSingleArgCall"] is UnwrapSingleArgCall
