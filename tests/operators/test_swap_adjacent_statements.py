"""Tests for the SwapAdjacentStatements operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_adjacent_statements import SwapAdjacentStatements


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply SwapAdjacentStatements to code at the given occurrence."""
    return mutate_code(code, SwapAdjacentStatements(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where SwapAdjacentStatements produces no mutation."""

    def test_single_statement(self) -> None:
        """A module with one statement has no adjacent pair to swap."""
        assert mutate("x = 1\n") is None

    def test_empty_function(self) -> None:
        """A function with only a pass has no adjacent pair to swap."""
        assert mutate("def foo():\n    pass\n") is None

    def test_first_defines_name_used_by_second(self) -> None:
        """Skip pair when the first statement defines a name the second uses."""
        assert mutate("x = 1\ny = x + 1\n") is None

    def test_first_defines_name_used_in_call(self) -> None:
        """Skip pair when the defined name appears in a call argument."""
        assert mutate("x = 1\nfoo(x)\n") is None


class TestSwapInFileInput:
    """Swapping adjacent statements at the module (file_input) level."""

    def test_swaps_two_simple_stmts(self) -> None:
        """Two module-level assignments are swapped."""
        assert mutate("x = 1\ny = 2\n") == "y = 2\nx = 1\n"

    def test_swaps_first_of_three(self) -> None:
        """The first pair of three module-level stmts is swapped at occurrence 0."""
        code = "a = 1\nb = 2\nc = 3\n"
        assert mutate(code, occurrence=0) == "b = 2\na = 1\nc = 3\n"

    def test_swaps_second_of_three(self) -> None:
        """The second pair of three module-level stmts is swapped at occurrence 1."""
        code = "a = 1\nb = 2\nc = 3\n"
        assert mutate(code, occurrence=1) == "a = 1\nc = 3\nb = 2\n"

    def test_skips_unsafe_pair_selects_next(self) -> None:
        """When the first pair is unsafe, occurrence 0 swaps the second safe pair."""
        code = "x = 1\ny = x\nz = 2\n"
        # pair (x=1, y=x) is unsafe; pair (y=x, z=2) is safe → occurrence 0 swaps those
        assert mutate(code, occurrence=0) == "x = 1\nz = 2\ny = x\n"


class TestSwapInSuite:
    """Swapping adjacent statements inside a function suite."""

    def test_swaps_two_stmts_in_function(self) -> None:
        """Two adjacent stmts in a function body are swapped."""
        code = "def foo():\n    a = 1\n    b = 2\n"
        expected = "def foo():\n    b = 2\n    a = 1\n"
        assert mutate(code) == expected

    def test_swaps_first_pair_of_three(self) -> None:
        """The first adjacent pair in a function is swapped at occurrence 0."""
        code = "def foo():\n    a = 1\n    b = 2\n    c = 3\n"
        expected = "def foo():\n    b = 2\n    a = 1\n    c = 3\n"
        assert mutate(code, occurrence=0) == expected

    def test_preserves_indentation(self) -> None:
        """Swapping preserves the indentation of both statements."""
        code = "def foo():\n    x = 1\n    foo()\n"
        expected = "def foo():\n    foo()\n    x = 1\n"
        assert mutate(code) == expected

    def test_swaps_compound_and_simple(self) -> None:
        """A compound statement can be swapped with a simple statement."""
        code = "def foo():\n    if True:\n        pass\n    x = 1\n"
        expected = "def foo():\n    x = 1\n    if True:\n        pass\n"
        assert mutate(code) == expected


class TestExcludesDefinitions:
    """A pair is not swappable when either statement is a definition."""

    def test_two_module_level_function_defs(self) -> None:
        """Two adjacent module-level function defs are not swapped."""
        assert mutate("def a():\n    pass\ndef b():\n    pass\n") is None

    def test_two_async_function_defs(self) -> None:
        """Two adjacent async function defs are not swapped."""
        assert mutate("async def a():\n    pass\nasync def b():\n    pass\n") is None

    def test_two_methods_in_class_body(self) -> None:
        """Two adjacent methods in a class body are not swapped."""
        code = (
            "class C:\n    def a(self):\n        pass\n    def b(self):\n        pass\n"
        )
        assert mutate(code) is None

    def test_two_class_defs(self) -> None:
        """Two adjacent class defs are not swapped."""
        assert mutate("class A:\n    pass\nclass B:\n    pass\n") is None

    def test_decorated_def_and_plain_def(self) -> None:
        """A decorated def adjacent to a plain def is not swapped."""
        assert mutate("@deco\ndef a():\n    pass\ndef b():\n    pass\n") is None

    def test_def_before_assignment(self) -> None:
        """A def followed by an assignment is not swapped (def involved)."""
        assert mutate("def a():\n    pass\nx = 1\n") is None

    def test_assignment_before_def(self) -> None:
        """An assignment followed by a def is not swapped (def involved)."""
        assert mutate("x = 1\ndef a():\n    pass\n") is None


class TestExcludesBareStrings:
    """A pair is not swappable when either statement is a bare string."""

    def test_bare_string_before_assignment(self) -> None:
        """A bare string followed by an assignment is not swapped."""
        assert mutate("'doc'\nx = 1\n") is None

    def test_assignment_before_bare_string(self) -> None:
        """An assignment followed by a bare string is not swapped."""
        assert mutate("x = 1\n'doc'\n") is None

    def test_bare_string_before_call(self) -> None:
        """A bare string followed by a call is not swapped."""
        assert mutate('"doc"\nfoo()\n') is None

    def test_implicitly_concatenated_string_before_assignment(self) -> None:
        """An implicitly-concatenated bare string before an assignment is skipped."""
        assert mutate('"a" "b"\nx = 1\n') is None


class TestExclusionsAmongSwappablePairs:
    """Non-swappable statements between swappable ones are skipped."""

    def test_only_genuinely_swappable_pair_is_offered(self) -> None:
        """A def between/around assignments blocks its pairs; only y/z swap."""
        code = "x = 1\ndef f():\n    pass\ny = 2\nz = 3\n"
        # Pairs (x=1, def f) and (def f, y=2) are excluded because a def is
        # involved; only (y=2, z=3) is swappable.
        expected = "x = 1\ndef f():\n    pass\nz = 3\ny = 2\n"
        assert mutate(code, occurrence=0) == expected


class TestProviderRegistration:
    """SwapAdjacentStatements is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists SwapAdjacentStatements."""
        assert "SwapAdjacentStatements" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the SwapAdjacentStatements class."""
        assert OperatorProvider()["SwapAdjacentStatements"] is SwapAdjacentStatements
