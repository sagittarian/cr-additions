"""Tests for the ComparisonToBool operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.comparison_to_bool import ComparisonToBool
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply ComparisonToBool to code at the given occurrence."""
    return mutate_code(code, ComparisonToBool(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where ComparisonToBool produces no mutation."""

    def test_arithmetic_expression(self) -> None:
        """A bare arithmetic expression is not a comparison."""
        assert mutate("x + y\n") is None

    def test_name(self) -> None:
        """A bare name is not a comparison."""
        assert mutate("x\n") is None

    def test_not_expression(self) -> None:
        """A ``not`` expression is not a comparison node."""
        assert mutate("not x\n") is None


class TestReplaceWithTrue:
    """Replacing a comparison with True (occurrence 0 → True, 1 → False)."""

    def test_less_than_to_true(self) -> None:
        """X < y → True at occurrence 0."""
        assert mutate("x < y\n", occurrence=0) == "True\n"

    def test_less_than_to_false(self) -> None:
        """X < y → False at occurrence 1."""
        assert mutate("x < y\n", occurrence=1) == "False\n"

    def test_equality_to_true(self) -> None:
        """A == b → True."""
        assert mutate("a == b\n", occurrence=0) == "True\n"

    def test_equality_to_false(self) -> None:
        """A == b → False."""
        assert mutate("a == b\n", occurrence=1) == "False\n"

    def test_not_equal(self) -> None:
        """A != b → True."""
        assert mutate("a != b\n", occurrence=0) == "True\n"

    def test_in_operator(self) -> None:
        """X in y → True."""
        assert mutate("x in y\n", occurrence=0) == "True\n"

    def test_not_in_operator(self) -> None:
        """X not in y → True."""
        assert mutate("x not in y\n", occurrence=0) == "True\n"

    def test_is_operator(self) -> None:
        """X is y → True."""
        assert mutate("x is y\n", occurrence=0) == "True\n"

    def test_is_not_operator(self) -> None:
        """X is not y → True."""
        assert mutate("x is not y\n", occurrence=0) == "True\n"

    def test_chained_comparison(self) -> None:
        """A < b < c → True."""
        assert mutate("a < b < c\n", occurrence=0) == "True\n"


class TestInContext:
    """ComparisonToBool works inside larger expressions."""

    def test_in_if_condition(self) -> None:
        """A comparison in an if condition is replaced."""
        code = "if x > 0:\n    pass\n"
        assert mutate(code, occurrence=0) == "if True:\n    pass\n"
        assert mutate(code, occurrence=1) == "if False:\n    pass\n"

    def test_in_assignment(self) -> None:
        """A comparison used as an assignment value is replaced."""
        code = "y = x == 0\n"
        assert mutate(code, occurrence=0) == "y = True\n"
        assert mutate(code, occurrence=1) == "y = False\n"

    def test_multiple_comparisons(self) -> None:
        """With two comparisons occurrence selects among all four mutations."""
        code = "a < b\nc > d\n"
        assert mutate(code, occurrence=0) == "True\nc > d\n"
        assert mutate(code, occurrence=1) == "False\nc > d\n"
        assert mutate(code, occurrence=2) == "a < b\nTrue\n"
        assert mutate(code, occurrence=3) == "a < b\nFalse\n"


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each Example produces the expected mutant at the stated occurrence."""
        for ex in ComparisonToBool.examples():
            result = mutate(ex.pre_mutation_code, occurrence=ex.occurrence)
            assert result == ex.post_mutation_code


class TestProviderRegistration:
    """ComparisonToBool is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists ComparisonToBool."""
        assert "ComparisonToBool" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider by name returns the ComparisonToBool class."""
        assert OperatorProvider()["ComparisonToBool"] is ComparisonToBool
