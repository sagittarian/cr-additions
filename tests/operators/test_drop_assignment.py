"""Tests for the DropAssignment operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_assignment import DropAssignment
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def op() -> DropAssignment:
    """Return a DropAssignment operator instance."""
    return DropAssignment()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropAssignment to code at the given occurrence."""
    # mutate_code is untyped in cosmic_ray
    return mutate_code(code, DropAssignment(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropAssignment produces no mutation."""

    def test_no_assignment(self, op: DropAssignment) -> None:
        """A statement with no assignment yields no positions."""
        assert mutate("x + y\n") is None

    def test_augmented_assignment(self, op: DropAssignment) -> None:
        """An augmented assignment (+=) is not a droppable assignment."""
        assert mutate("x += y\n") is None

    def test_annotation_only(self, op: DropAssignment) -> None:
        """An annotation-only statement (no value) is not a droppable assignment."""
        assert mutate("x: int\n") is None

    def test_walrus_in_expression(self, op: DropAssignment) -> None:
        """A walrus operator inside an expression statement is not matched."""
        assert mutate("[x := y for y in z]\n") is None

    def test_function_call(self, op: DropAssignment) -> None:
        """A bare function call is not a droppable assignment."""
        assert mutate("foo()\n") is None


class TestSimpleAssignment:
    """Removing a plain ``x = y`` assignment."""

    def test_removes_simple_stmt(self) -> None:
        """A single assignment statement is removed entirely."""
        assert mutate("x = y\n") == ""

    def test_annotated_assignment_with_value(self) -> None:
        """An annotated assignment with a value is removed."""
        assert mutate("x: int = 5\n") == ""

    def test_tuple_target(self) -> None:
        """An assignment with a parenthesised tuple target is removed."""
        assert mutate("(a, b) = (1, 2)\n") == ""

    def test_bare_tuple_target(self) -> None:
        """An assignment with a bare tuple target is removed."""
        assert mutate("a, b = c\n") == ""

    def test_list_target(self) -> None:
        """An assignment with a list target is removed."""
        assert mutate("[a, b] = c\n") == ""

    def test_attribute_target(self) -> None:
        """An assignment to an attribute is removed."""
        assert mutate("a.b = c\n") == ""

    def test_subscript_target(self) -> None:
        """An assignment to a subscript is removed."""
        assert mutate("a[0] = c\n") == ""

    def test_chained_assignment(self) -> None:
        """A chained assignment (a = b = c) is removed."""
        assert mutate("a = b = c\n") == ""

    def test_function_body_assignment(self) -> None:
        """An assignment inside a function body is removed."""
        code = "def foo():\n    x = y\n    z = w\n"
        expected = "def foo():\n    z = w\n"
        assert mutate(code) == expected

    def test_only_statement_in_nested_block_becomes_pass(self) -> None:
        """A required block is kept syntactically valid when emptied."""
        code = "if ready:\n    x = y\nz = w\n"
        expected = "if ready:\n    pass\nz = w\n"
        assert mutate(code) == expected

    def test_only_statement_in_inline_block_becomes_pass(self) -> None:
        """A single-line required block is kept syntactically valid when emptied."""
        code = "if ready: x = y\nz = w\n"
        expected = "if ready: pass\nz = w\n"
        assert mutate(code) == expected


class TestSemicolonSeparated:
    """Removing one assignment from a semicolon-separated statement list."""

    def test_remove_first_of_two(self) -> None:
        """The first assignment in a pair is removed; indentation is preserved."""
        assert mutate("x = y; z = w\n") == "z = w\n"

    def test_remove_last_of_two(self) -> None:
        """The second (last) assignment in a pair is removed."""
        assert mutate("x = y; z = w\n", occurrence=1) == "x = y\n"

    def test_remove_first_of_three(self) -> None:
        """The first assignment in a triple is removed."""
        assert mutate("x = y; z = w; a = b\n") == "z = w; a = b\n"

    def test_remove_middle_of_three(self) -> None:
        """The second assignment in a triple is removed."""
        assert mutate("x = y; z = w; a = b\n", occurrence=1) == "x = y; a = b\n"

    def test_remove_last_of_three(self) -> None:
        """The third (last) assignment in a triple is removed."""
        assert mutate("x = y; z = w; a = b\n", occurrence=2) == "x = y; z = w\n"

    def test_skips_non_assignment_stmt(self) -> None:
        """A non-assignment statement among semicolons is not targeted."""
        assert mutate("a = b; c += d; e = f\n") == "c += d; e = f\n"
        assert mutate("a = b; c += d; e = f\n", occurrence=1) == "a = b; c += d\n"

    def test_indented_removes_first_preserves_indent(self) -> None:
        """Removing the first indented statement preserves indentation."""
        code = "def foo():\n    x = y; z = w\n"
        expected = "def foo():\n    z = w\n"
        assert mutate(code) == expected


class TestOccurrenceSelection:
    """Occurrence indexing selects the correct mutation when multiple exist."""

    def test_occurrence_zero_is_first(self) -> None:
        """Occurrence 0 targets the first matching assignment."""
        code = "a = 1\nb = 2\n"
        assert mutate(code, occurrence=0) == "b = 2\n"

    def test_occurrence_one_is_second(self) -> None:
        """Occurrence 1 targets the second matching assignment."""
        code = "a = 1\nb = 2\n"
        assert mutate(code, occurrence=1) == "a = 1\n"

    def test_out_of_range_occurrence_returns_none(self) -> None:
        """An occurrence index beyond all assignments produces no mutation."""
        assert mutate("x = y\n", occurrence=1) is None


class TestProviderRegistration:
    """DropAssignment is accessible through the OperatorProvider."""

    def test_drop_assignment_in_provider(self) -> None:
        """The provider lists DropAssignment."""
        assert "DropAssignment" in list(OperatorProvider())

    def test_provider_returns_drop_assignment_class(self) -> None:
        """Indexing the provider by name returns the DropAssignment class."""
        assert OperatorProvider()["DropAssignment"] is DropAssignment
