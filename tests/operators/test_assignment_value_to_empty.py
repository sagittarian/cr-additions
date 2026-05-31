"""Tests for the AssignmentValueToEmpty operator family."""

from cosmic_ray.mutating import mutate_code
from cosmic_ray.operators.operator import Operator

from cr_additions.operators.assignment_value_to_empty import (
    _CANDIDATE_NAMES,
    _CANDIDATES,
    _create_assignment_value_to_empty,
    _generate_all_assignment_value_ops,
)
from cr_additions.operators.provider import OperatorProvider


def make_operator(candidate: str) -> Operator:
    """Return an AssignmentValueToEmpty operator for the given candidate."""
    name = _CANDIDATE_NAMES[candidate]
    return _create_assignment_value_to_empty(candidate, name)()


def mutate(code: str, candidate: str, occurrence: int = 0) -> str | None:
    """Apply the candidate-specific operator to code at the given occurrence."""
    return mutate_code(  # type: ignore[no-any-return]
        code, make_operator(candidate), occurrence
    )


class TestNoMutation:
    """Cases where no mutation is emitted."""

    def test_bare_expression_not_targeted(self) -> None:
        """A bare expression statement is not an assignment."""
        assert mutate("foo()\n", "None") is None

    def test_augmented_assignment_not_targeted(self) -> None:
        """Augmented assignments (+=, etc.) are not targeted."""
        assert mutate("x += 1\n", "None") is None

    def test_annotation_only_not_targeted(self) -> None:
        """An annotation-only statement has no value to replace."""
        assert mutate("x: int\n", "None") is None

    def test_already_none_skipped_for_none_candidate(self) -> None:
        """Assigning None is a no-op for the None candidate."""
        assert mutate("x = None\n", "None") is None

    def test_already_empty_list_skipped(self) -> None:
        """Assigning [] is a no-op for the [] candidate."""
        assert mutate("x = []\n", "[]") is None

    def test_already_set_skipped(self) -> None:
        """Assigning set() is a no-op for the set() candidate."""
        assert mutate("x = set()\n", "set()") is None


class TestPlainAssignment:
    """Plain assignment values are replaced with the candidate."""

    def test_replace_with_none(self) -> None:
        """A value is replaced with None."""
        assert mutate("x = 42\n", "None") == "x = None\n"

    def test_replace_with_zero(self) -> None:
        """A value is replaced with 0."""
        assert mutate("x = 42\n", "0") == "x = 0\n"

    def test_replace_with_empty_list(self) -> None:
        """A value is replaced with []."""
        assert mutate("x = [1, 2]\n", "[]") == "x = []\n"

    def test_replace_with_empty_dict(self) -> None:
        """A value is replaced with {}."""
        assert mutate('x = {"a": 1}\n', "{}") == "x = {}\n"

    def test_replace_with_empty_tuple(self) -> None:
        """A value is replaced with ()."""
        assert mutate("x = (1, 2)\n", "()") == "x = ()\n"

    def test_replace_with_empty_string(self) -> None:
        """A value is replaced with an empty string."""
        assert mutate('x = "hello"\n', '""') == 'x = ""\n'

    def test_replace_with_false(self) -> None:
        """A value is replaced with False."""
        assert mutate("x = True\n", "False") == "x = False\n"

    def test_replace_with_set(self) -> None:
        """A value is replaced with set()."""
        assert mutate("x = {1, 2}\n", "set()") == "x = set()\n"

    def test_replace_with_zero_float(self) -> None:
        """A value is replaced with 0.0."""
        assert mutate("x = 3.14\n", "0.0") == "x = 0.0\n"


class TestAnnotatedAssignment:
    """Annotated assignments also have their values replaced."""

    def test_annotated_replace_with_none(self) -> None:
        """A typed assignment value is replaced with None."""
        assert mutate("x: int = 42\n", "None") == "x: int = None\n"

    def test_annotated_replace_with_zero(self) -> None:
        """A typed assignment value is replaced with 0."""
        assert mutate("x: int = 42\n", "0") == "x: int = 0\n"

    def test_annotation_only_not_mutated(self) -> None:
        """An annotation without a value is not mutated."""
        assert mutate("x: int\n", "0") is None


class TestChainedAssignment:
    """Chained assignments have their last value replaced."""

    def test_chained_assignment(self) -> None:
        """The final value in a chained assignment is replaced."""
        assert mutate("a = b = 42\n", "None") == "a = b = None\n"


class TestMultipleAssignments:
    """Multiple assignments in a module are indexed."""

    def test_first_occurrence(self) -> None:
        """Occurrence 0 targets the first assignment."""
        code = "x = 1\ny = 2\n"
        assert mutate(code, "None", occurrence=0) == "x = None\ny = 2\n"

    def test_second_occurrence(self) -> None:
        """Occurrence 1 targets the second assignment."""
        code = "x = 1\ny = 2\n"
        assert mutate(code, "None", occurrence=1) == "x = 1\ny = None\n"


class TestExamples:
    """The examples() method returns valid, reproducible mutations."""

    def test_examples_are_valid(self) -> None:
        """Each generated class has valid examples."""
        for candidate in _CANDIDATES:
            name = _CANDIDATE_NAMES[candidate]
            op_class = _create_assignment_value_to_empty(candidate, name)
            for ex in op_class.examples():  # type: ignore[attr-defined]  # dynamic class
                result = mutate_code(ex.pre_mutation_code, op_class(), ex.occurrence)
                assert result == ex.post_mutation_code


class TestProviderRegistration:
    """AssignmentValueToEmpty operators are accessible through OperatorProvider."""

    def test_all_candidates_in_provider(self) -> None:
        """Each candidate class is registered in the provider."""
        provider = OperatorProvider()
        for candidate in _CANDIDATES:
            name = _CANDIDATE_NAMES[candidate]
            class_name = f"AssignmentValueToEmpty_{name}"
            assert class_name in list(provider)

    def test_generated_dict_has_all_candidates(self) -> None:
        """_generate_all_assignment_value_ops returns one entry per candidate."""
        ops = _generate_all_assignment_value_ops()
        assert len(ops) == len(_CANDIDATES)
        for candidate in _CANDIDATES:
            name = _CANDIDATE_NAMES[candidate]
            assert f"AssignmentValueToEmpty_{name}" in ops
