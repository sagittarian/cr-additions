"""Tests for the MutateDictKeys operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.mutate_dict_keys import MutateDictKeys
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply MutateDictKeys to code at the given occurrence."""
    return mutate_code(code, MutateDictKeys(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where MutateDictKeys produces no mutation."""

    def test_set_display_not_mutated(self) -> None:
        """String elements in a set display are not dict keys."""
        assert mutate('x = {"a", "b"}\n') is None

    def test_dict_value_not_mutated(self) -> None:
        """String values (not keys) in a dict display are not mutated."""
        assert mutate('x = {1: "value"}\n') is None

    def test_non_string_key_not_mutated(self) -> None:
        """Non-string-literal keys are not mutated."""
        assert mutate("x = {1: 2}\n") is None

    def test_non_dict_call_kwarg_not_mutated(self) -> None:
        """Keyword arguments in non-dict() calls are not mutated."""
        assert mutate("f(a=1)\n") is None

    def test_triple_quoted_key_not_mutated(self) -> None:
        """Triple-quoted string keys are not mutated."""
        assert mutate('x = {"""a""": 1}\n') is None

    def test_standalone_string_not_mutated(self) -> None:
        """A string not inside a dict display is not a dict key."""
        assert mutate('x = "hello"\n') is None

    def test_name_value_in_dict_call_not_mutated(self) -> None:
        """A Name used as a kwarg value (not the key) is not mutated."""
        assert mutate("x = dict(a=b)\n") == "x = dict(aXX=b)\n"


class TestDictDisplayStringKey:
    """String-literal keys in dict displays are affixed with XX."""

    def test_simple_string_key(self) -> None:
        """A string key is affixed with XX."""
        assert mutate('x = {"a": 1}\n') == 'x = {"XXaXX": 1}\n'

    def test_second_key(self) -> None:
        """Occurrence 1 targets the second key."""
        result = mutate('x = {"a": 1, "b": 2}\n', occurrence=1)
        assert result == 'x = {"a": 1, "XXbXX": 2}\n'

    def test_first_key_with_unpack(self) -> None:
        """A string key following ** unpacking is still mutated."""
        assert mutate('x = {**d, "a": 1}\n') == 'x = {**d, "XXaXX": 1}\n'

    def test_single_quoted_key(self) -> None:
        """Single-quoted string keys are handled correctly."""
        assert mutate("x = {'a': 1}\n") == "x = {'XXaXX': 1}\n"


class TestDictCallKwargName:
    """Keyword argument names in dict() calls are affixed with XX."""

    def test_single_kwarg(self) -> None:
        """A single keyword argument name is affixed with XX."""
        assert mutate("x = dict(a=1)\n") == "x = dict(aXX=1)\n"

    def test_second_kwarg(self) -> None:
        """Occurrence 1 targets the second kwarg name."""
        assert mutate("x = dict(a=1, b=2)\n", occurrence=1) == "x = dict(a=1, bXX=2)\n"

    def test_multiple_kwargs_first(self) -> None:
        """Occurrence 0 targets the first kwarg with multiple kwargs."""
        assert mutate("x = dict(a=1, b=2)\n", occurrence=0) == "x = dict(aXX=1, b=2)\n"


class TestMixedOccurrences:
    """Dict display keys and dict() kwarg names are indexed together."""

    def test_display_key_then_kwarg(self) -> None:
        """Occurrence 0 is the display key, occurrence 1 is the kwarg name."""
        code = 'x = {"a": 1}\ny = dict(b=2)\n'
        assert mutate(code, occurrence=0) == 'x = {"XXaXX": 1}\ny = dict(b=2)\n'
        assert mutate(code, occurrence=1) == 'x = {"a": 1}\ny = dict(bXX=2)\n'


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each Example produces the expected mutant at the stated occurrence."""
        for ex in MutateDictKeys.examples():
            result = mutate(ex.pre_mutation_code, occurrence=ex.occurrence)
            assert result == ex.post_mutation_code


class TestProviderRegistration:
    """MutateDictKeys is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists MutateDictKeys."""
        assert "MutateDictKeys" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the MutateDictKeys class."""
        assert OperatorProvider()["MutateDictKeys"] is MutateDictKeys
