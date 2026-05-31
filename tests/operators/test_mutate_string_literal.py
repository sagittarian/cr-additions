"""Tests for the MutateStringLiteral operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.mutate_string_literal import MutateStringLiteral
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply MutateStringLiteral to code at the given occurrence."""
    return mutate_code(code, MutateStringLiteral(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where MutateStringLiteral produces no mutation."""

    def test_already_lowercase_skips_lower_variant(self) -> None:
        """The 'lowercase' variant is skipped when content is already lowercase."""
        # "hello" content → lower is no-op; affix and upper are still valid.
        # occurrence 0: affix; occurrence 1: upper; occurrence 2: None
        assert mutate('x = "hello"\n', occurrence=1) == 'x = "HELLO"\n'
        assert mutate('x = "hello"\n', occurrence=2) is None

    def test_already_uppercase_skips_upper_variant(self) -> None:
        """The 'uppercase' variant is skipped when content is already uppercase."""
        assert mutate('x = "HELLO"\n', occurrence=0) == 'x = "XXHELLOXX"\n'
        assert mutate('x = "HELLO"\n', occurrence=1) == 'x = "hello"\n'
        assert mutate('x = "HELLO"\n', occurrence=2) is None

    def test_docstring_skipped(self) -> None:
        """A string in docstring position is not mutated."""
        assert mutate('def foo():\n    "docstring"\n    pass\n') is None

    def test_triple_quoted_skipped(self) -> None:
        """Triple-quoted strings are skipped."""
        assert mutate('x = """hello"""\n') is None

    def test_fstring_skipped(self) -> None:
        """F-strings are skipped (different parso node type)."""
        assert mutate('x = f"hello"\n') is None


class TestMutations:
    """MutateStringLiteral emits up to three mutations per string."""

    def test_affix_xx(self) -> None:
        """Occurrence 0 affixes XX around the content."""
        assert mutate('x = "hello"\n', occurrence=0) == 'x = "XXhelloXX"\n'

    def test_lowercase(self) -> None:
        """Occurrence 1 lowercases the content."""
        assert mutate('x = "HELLO"\n', occurrence=1) == 'x = "hello"\n'

    def test_uppercase(self) -> None:
        """Uppercase variant is occurrence 1 for 'HELLO'."""
        assert mutate('x = "HELLO"\n', occurrence=1) == 'x = "hello"\n'

    def test_single_quoted(self) -> None:
        """Single-quoted strings are mutated correctly."""
        assert mutate("x = 'hello'\n", occurrence=0) == "x = 'XXhelloXX'\n"

    def test_bytes_literal(self) -> None:
        """Bytes literals are mutated with the b prefix preserved."""
        assert mutate('x = b"hello"\n', occurrence=0) == 'x = b"XXhelloXX"\n'

    def test_preserves_prefix(self) -> None:
        """The string's original prefix (b) is preserved in the affix mutation."""
        assert mutate('x = b"data"\n', occurrence=0) == 'x = b"XXdataXX"\n'

    def test_multiple_strings(self) -> None:
        """Multiple strings each emit mutations indexed across all of them."""
        code = 'x = "Hi"\ny = "LO"\n'
        # "Hi": affix=0, lower=1, upper=2; "LO": affix=3, lower=4
        assert mutate(code, occurrence=0) == 'x = "XXHiXX"\ny = "LO"\n'
        assert mutate(code, occurrence=3) == 'x = "Hi"\ny = "XXLOXX"\n'


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each Example produces the expected mutant at the stated occurrence."""
        for ex in MutateStringLiteral.examples():
            result = mutate(ex.pre_mutation_code, occurrence=ex.occurrence)
            assert result == ex.post_mutation_code


class TestProviderRegistration:
    """MutateStringLiteral is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists MutateStringLiteral."""
        assert "MutateStringLiteral" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the MutateStringLiteral class."""
        assert OperatorProvider()["MutateStringLiteral"] is MutateStringLiteral
