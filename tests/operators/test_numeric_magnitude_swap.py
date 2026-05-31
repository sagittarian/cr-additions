"""Tests for the NumericMagnitudeSwap operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.numeric_magnitude_swap import NumericMagnitudeSwap
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply NumericMagnitudeSwap to code at the given occurrence."""
    return mutate_code(code, NumericMagnitudeSwap(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where NumericMagnitudeSwap produces no mutation."""

    def test_medium_int(self) -> None:
        """An integer in the range 10-99 is not mutated."""
        assert mutate("x = 50\n") is None

    def test_medium_float(self) -> None:
        """A float in the range 10.0-99.9 is not mutated."""
        assert mutate("x = 50.0\n") is None

    def test_zero(self) -> None:
        """Zero is not mutated (already covered by EmptyLiteralToNonEmpty)."""
        assert mutate("x = 0\n") is None

    def test_zero_float(self) -> None:
        """Zero as a float is not mutated."""
        assert mutate("x = 0.0\n") is None


class TestSmallToLarge:
    """Small literals become a large value."""

    def test_small_positive_int(self) -> None:
        """An integer ≤ 9 becomes 1000000."""
        assert mutate("x = 5\n") == "x = 1000000\n"

    def test_small_int_boundary(self) -> None:
        """Integer 9 (boundary) becomes 1000000."""
        assert mutate("x = 9\n") == "x = 1000000\n"

    def test_one(self) -> None:
        """Integer 1 becomes 1000000."""
        assert mutate("x = 1\n") == "x = 1000000\n"

    def test_small_float(self) -> None:
        """A float ≤ 9.0 (abs) becomes 1e6."""
        assert mutate("x = 3.14\n") == "x = 1e6\n"


class TestLargeToSmall:
    """Large literals become a small value."""

    def test_large_int(self) -> None:
        """An integer ≥ 100 becomes 1."""
        assert mutate("x = 1000\n") == "x = 1\n"

    def test_large_int_boundary(self) -> None:
        """Integer 100 (boundary) becomes 1."""
        assert mutate("x = 100\n") == "x = 1\n"

    def test_large_float(self) -> None:
        """A float ≥ 100.0 becomes 1.0."""
        assert mutate("x = 1000.0\n") == "x = 1.0\n"


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each Example produces the expected mutant at the stated occurrence."""
        for ex in NumericMagnitudeSwap.examples():
            result = mutate(ex.pre_mutation_code, occurrence=ex.occurrence)
            assert result == ex.post_mutation_code


class TestProviderRegistration:
    """NumericMagnitudeSwap is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists NumericMagnitudeSwap."""
        assert "NumericMagnitudeSwap" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the NumericMagnitudeSwap class."""
        assert OperatorProvider()["NumericMagnitudeSwap"] is NumericMagnitudeSwap
