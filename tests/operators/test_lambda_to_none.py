"""Tests for the LambdaToNone operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.lambda_to_none import LambdaToNone
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply LambdaToNone to code at the given occurrence."""
    return mutate_code(code, LambdaToNone(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where LambdaToNone produces no mutation."""

    def test_non_lambda_not_mutated(self) -> None:
        """A plain function definition is not a lambda."""
        assert mutate("def f(): pass\n") is None


class TestReplaceBodyWithNone:
    """Lambda body is replaced with None when it is not already None."""

    def test_expression_body(self) -> None:
        """A lambda with an expression body becomes lambda: None."""
        assert mutate("f = lambda x: x + 1\n") == "f = lambda x: None\n"

    def test_no_params(self) -> None:
        """A lambda with no parameters becomes lambda: None."""
        assert mutate("f = lambda: 42\n") == "f = lambda: None\n"

    def test_multi_param(self) -> None:
        """A lambda with multiple parameters becomes lambda ...: None."""
        assert mutate("f = lambda x, y: x * y\n") == "f = lambda x, y: None\n"

    def test_name_body(self) -> None:
        """A lambda returning a name is replaced with None."""
        assert mutate("f = lambda x: x\n") == "f = lambda x: None\n"


class TestReplaceNoneBodyWithZero:
    """When body is already None, mutate to 0 to avoid a no-op."""

    def test_none_body_becomes_zero(self) -> None:
        """A lambda: None body is replaced with 0."""
        assert mutate("f = lambda: None\n") == "f = lambda: 0\n"

    def test_none_body_with_params(self) -> None:
        """A lambda with params and None body is replaced with 0."""
        assert mutate("f = lambda x: None\n") == "f = lambda x: 0\n"


class TestMultipleLambdas:
    """Each lambda in a file gets its own occurrence."""

    def test_first_lambda(self) -> None:
        """Occurrence 0 targets the first lambda."""
        code = "f = lambda: 1\ng = lambda: 2\n"
        assert mutate(code, occurrence=0) == "f = lambda: None\ng = lambda: 2\n"

    def test_second_lambda(self) -> None:
        """Occurrence 1 targets the second lambda."""
        code = "f = lambda: 1\ng = lambda: 2\n"
        assert mutate(code, occurrence=1) == "f = lambda: 1\ng = lambda: None\n"


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each Example produces the expected mutant at the stated occurrence."""
        for ex in LambdaToNone.examples():
            result = mutate(ex.pre_mutation_code, occurrence=ex.occurrence)
            assert result == ex.post_mutation_code


class TestProviderRegistration:
    """LambdaToNone is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists LambdaToNone."""
        assert "LambdaToNone" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the LambdaToNone class."""
        assert OperatorProvider()["LambdaToNone"] is LambdaToNone
