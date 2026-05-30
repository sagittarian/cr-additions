"""Tests for the ReplaceBlockWithPass operator."""

import pytest
from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.replace_block_with_pass import ReplaceBlockWithPass


@pytest.fixture
def op() -> ReplaceBlockWithPass:
    """Return a ReplaceBlockWithPass operator instance."""
    return ReplaceBlockWithPass()


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply ReplaceBlockWithPass to code at the given occurrence."""
    return mutate_code(code, ReplaceBlockWithPass(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where ReplaceBlockWithPass produces no mutation."""

    def test_already_pass(self) -> None:
        """A suite already containing only pass is not targeted."""
        assert mutate("if x:\n    pass\n") is None

    def test_function_with_docstring_only(self) -> None:
        """A function suite with only a docstring is not targeted."""
        assert mutate('def foo():\n    "docstring"\n') is None

    def test_class_with_docstring_only(self) -> None:
        """A class suite with only a docstring is not targeted."""
        assert mutate('class Foo:\n    "docstring"\n') is None

    def test_plain_statement_not_targeted(self) -> None:
        """A plain statement produces no mutation."""
        assert mutate("x = 1\n") is None

    def test_suite_with_single_compound_stmt_not_skipped(self) -> None:
        """A suite with a single compound statement (not simple_stmt) is targeted."""
        # A nested if is a compound statement (IfStmt), not a simple_stmt
        code = "if x:\n    if y:\n        z()\n"
        result = mutate(code, occurrence=0)
        # The outer if body contains one compound stmt, it should be replaced with pass
        assert result == "if x:\n    pass\n"


class TestIfStatement:
    """ReplaceBlockWithPass on if/elif/else suites."""

    def test_if_body(self) -> None:
        """The if body is replaced with pass."""
        code = "if x:\n    a()\n    b()\n"
        expected = "if x:\n    pass\n"
        assert mutate(code) == expected

    def test_else_body(self) -> None:
        """The else body is replaced with pass."""
        code = "if x:\n    a()\nelse:\n    b()\n"
        # occurrence=0 targets the if body, occurrence=1 targets the else body
        assert mutate(code, occurrence=1) == "if x:\n    a()\nelse:\n    pass\n"

    def test_if_and_else_are_independent_targets(self) -> None:
        """The if and else bodies are independently targeted."""
        code = "if x:\n    a()\nelse:\n    b()\n"
        assert mutate(code, occurrence=0) == "if x:\n    pass\nelse:\n    b()\n"
        assert mutate(code, occurrence=1) == "if x:\n    a()\nelse:\n    pass\n"


class TestForStatement:
    """ReplaceBlockWithPass on for loop suites."""

    def test_for_body(self) -> None:
        """The for body is replaced with pass."""
        code = "for i in x:\n    a()\n"
        expected = "for i in x:\n    pass\n"
        assert mutate(code) == expected


class TestWhileStatement:
    """ReplaceBlockWithPass on while loop suites."""

    def test_while_body(self) -> None:
        """The while body is replaced with pass."""
        code = "while x:\n    a()\n"
        expected = "while x:\n    pass\n"
        assert mutate(code) == expected


class TestFunctionAndClass:
    """ReplaceBlockWithPass on function and class bodies."""

    def test_function_body(self) -> None:
        """The function body is replaced with pass."""
        code = "def foo():\n    x = 1\n    return x\n"
        expected = "def foo():\n    pass\n"
        assert mutate(code) == expected

    def test_function_with_docstring_and_body(self) -> None:
        """A function with a docstring is not targeted at occurrence=0."""
        # The docstring alone would be skipped, but the body below it is targeted
        code = 'def foo():\n    "docstring"\n    x = 1\n'
        # occurrence=0 is the function body (docstring does NOT skip the whole suite)
        # because the suite has more than just a docstring
        result = mutate(code, occurrence=0)
        assert result == "def foo():\n    pass\n"

    def test_class_body(self) -> None:
        """The class body is replaced with pass."""
        code = "class Foo:\n    x = 1\n"
        expected = "class Foo:\n    pass\n"
        assert mutate(code) == expected


class TestTryStatement:
    """ReplaceBlockWithPass on try/except/finally suites."""

    def test_try_body(self) -> None:
        """The try body is replaced with pass."""
        code = "try:\n    a()\nexcept:\n    b()\n"
        assert mutate(code, occurrence=0) == "try:\n    pass\nexcept:\n    b()\n"

    def test_except_body(self) -> None:
        """The except body is replaced with pass."""
        code = "try:\n    a()\nexcept:\n    b()\n"
        assert mutate(code, occurrence=1) == "try:\n    a()\nexcept:\n    pass\n"


class TestWithStatement:
    """ReplaceBlockWithPass on with statement suites."""

    def test_with_body(self) -> None:
        """The with body is replaced with pass."""
        code = "with ctx:\n    a()\n"
        expected = "with ctx:\n    pass\n"
        assert mutate(code) == expected


class TestProviderRegistration:
    """ReplaceBlockWithPass is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists ReplaceBlockWithPass."""
        assert "ReplaceBlockWithPass" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the correct class."""
        assert OperatorProvider()["ReplaceBlockWithPass"] is ReplaceBlockWithPass
