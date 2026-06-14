"""Tests for the DropStatement operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_statement import DropStatement
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def op() -> DropStatement:
    """Return a DropStatement operator instance."""
    return DropStatement()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropStatement to code at the given occurrence."""
    return mutate_code(code, DropStatement(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropStatement produces no mutation."""

    def test_plain_assignment_not_targeted(self) -> None:
        """A plain assignment statement is not a drop target."""
        assert mutate("x = y\n") is None

    def test_annotated_assignment_not_targeted(self) -> None:
        """An annotated assignment is not a drop target."""
        assert mutate("x: int = 5\n") is None

    def test_augmented_assignment_not_targeted(self) -> None:
        """An augmented assignment is not a drop target."""
        assert mutate("x += y\n") is None

    def test_docstring_at_function_top_not_targeted(self) -> None:
        """A docstring at function top is skipped; subsequent calls are targeted."""
        # occurrence=0 targets foo() (docstring is skipped), leaving docstring in place
        assert mutate('def foo():\n    "docstring"\n    foo()\n') is not None
        assert mutate('def foo():\n    "docstring"\n    foo()\n', occurrence=0) == (
            'def foo():\n    "docstring"\n'
        )

    def test_docstring_at_module_top_not_targeted(self) -> None:
        """A module-level docstring is skipped; subsequent calls are targeted."""
        # The docstring is skipped; foo() is occurrence=0
        assert mutate('"module doc"\nfoo()\n', occurrence=0) == '"module doc"\n'

    def test_docstring_at_class_top_not_targeted(self) -> None:
        """A docstring at class top is skipped; subsequent calls are targeted."""
        # occurrence=0 targets foo() (docstring is skipped), leaving docstring in place
        assert mutate('class Foo:\n    "docstring"\n    foo()\n', occurrence=0) == (
            'class Foo:\n    "docstring"\n'
        )

    def test_empty_input(self) -> None:
        """Empty input produces no mutations."""
        assert mutate("") is None


class TestSimpleStatement:
    """Removing a bare expression statement."""

    def test_removes_function_call(self) -> None:
        """A bare function call statement is removed."""
        assert mutate("foo()\n") == ""

    def test_removes_method_call(self) -> None:
        """A method call used as a statement is removed."""
        assert mutate("obj.method()\n") == ""

    def test_removes_after_assignment(self) -> None:
        """A function call after an assignment is removed."""
        # The assignment is not a target; foo() is occurrence=0
        assert mutate("x = 1\nfoo()\n", occurrence=0) == "x = 1\n"

    def test_removes_bare_name_expr(self) -> None:
        """A bare name expression statement is removed."""
        assert mutate("x\n") == ""

    def test_only_statement_in_block_becomes_pass(self) -> None:
        """A required block is kept syntactically valid when emptied."""
        code = "if ready:\n    foo()\nz = w\n"
        expected = "if ready:\n    pass\nz = w\n"
        assert mutate(code) == expected

    def test_function_body_call_removed(self) -> None:
        """A call inside a function body is removed."""
        code = "def foo():\n    bar()\n    baz()\n"
        expected = "def foo():\n    baz()\n"
        assert mutate(code) == expected


class TestSemicolonSeparated:
    """Removing one statement from a semicolon-separated list."""

    def test_remove_first_of_two(self) -> None:
        """The first call in a pair is removed."""
        assert mutate("foo(); bar()\n") == "bar()\n"

    def test_remove_last_of_two(self) -> None:
        """The second (last) call in a pair is removed."""
        assert mutate("foo(); bar()\n", occurrence=1) == "foo()\n"

    def test_mixed_assignment_and_call(self) -> None:
        """Only the call is targeted; the assignment remains."""
        assert mutate("x = y; foo()\n", occurrence=0) == "x = y\n"


class TestStringLiteralSkip:
    """Bare string-literal statements are skipped regardless of position."""

    def test_first_stmt_string_literal_in_suite_skipped(self) -> None:
        """A string-literal first stmt of a suite is not targeted as a call."""
        code = 'def foo():\n    "docstring"\n'
        assert mutate(code) is None

    def test_non_first_string_literal_skipped(self) -> None:
        """A standalone string literal is skipped even outside docstring position."""
        # The assignment is never a target and the string is now skipped, so
        # there is no drop target at all.
        code = "x = 1\n'not a docstring'\n"
        assert mutate(code) is None

    def test_string_in_function_body_skipped_but_calls_dropped(self) -> None:
        """A bare string mid-body is never a target; surrounding calls still are."""
        code = 'def foo():\n    bar()\n    "note"\n    baz()\n'
        # Only the two calls are drop targets; the string is skipped entirely.
        assert mutate(code, occurrence=0) == 'def foo():\n    "note"\n    baz()\n'
        assert mutate(code, occurrence=1) == 'def foo():\n    bar()\n    "note"\n'
        # No third occurrence exists because the string is never targeted.
        assert mutate(code, occurrence=2) is None

    def test_implicitly_concatenated_string_skipped(self) -> None:
        """An implicitly-concatenated string statement is not a drop target."""
        assert mutate('"a" "b"\n') is None


class TestOccurrenceSelection:
    """Occurrence indexing selects the correct mutation."""

    def test_occurrence_zero_is_first(self) -> None:
        """Occurrence 0 targets the first matching statement."""
        code = "foo()\nbar()\n"
        assert mutate(code, occurrence=0) == "bar()\n"

    def test_occurrence_one_is_second(self) -> None:
        """Occurrence 1 targets the second matching statement."""
        code = "foo()\nbar()\n"
        assert mutate(code, occurrence=1) == "foo()\n"


class TestProviderRegistration:
    """DropStatement is accessible through the OperatorProvider."""

    def test_drop_statement_in_provider(self) -> None:
        """The provider lists DropStatement."""
        assert "DropStatement" in list(OperatorProvider())

    def test_provider_returns_drop_statement_class(self) -> None:
        """Indexing the provider by name returns the DropStatement class."""
        assert OperatorProvider()["DropStatement"] is DropStatement
