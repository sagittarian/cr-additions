"""Tests for the SwapAugmentedAssignment operator family."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.provider import OperatorProvider
from cr_additions.operators.swap_augmented_assignment import (
    _OP_NAMES,
    _OPS,
    _create_swap_augmented_assignment,
    _generate_all_swap_ops,
)

_ADD_EQ_CLS = _create_swap_augmented_assignment("+=", "-=", "AddEq", "SubEq")
"""Reusable AddEq→SubEq operator class for testing."""

_N_OPS = 12
"""Number of augmented assignment operators subject to swapping."""


def mutate_with(op_class: type, code: str, occurrence: int = 0) -> str | None:
    """Apply the given operator class to code at the given occurrence."""
    return mutate_code(code, op_class(), occurrence)  # type: ignore[no-any-return]


class TestOpMetadata:
    """Operator set and name mapping are complete."""

    def test_twelve_operators(self) -> None:
        """Exactly 12 augmented assignment operators are covered."""
        assert len(_OPS) == _N_OPS

    def test_all_ops_have_names(self) -> None:
        """Every operator token has a corresponding name."""
        assert set(_OPS) == set(_OP_NAMES)

    def test_generated_class_count(self) -> None:
        """Factory generates 12*11 = 132 swap operator classes."""
        classes = _generate_all_swap_ops()
        assert len(classes) == _N_OPS * (_N_OPS - 1)


class TestNoMutation:
    """Cases where a specific swap operator produces no mutation."""

    def test_wrong_operator_not_targeted(self) -> None:
        """A swap operator for += does not target -= statements."""
        assert mutate_with(_ADD_EQ_CLS, "x -= y\n") is None

    def test_plain_assignment_not_targeted(self) -> None:
        """A plain assignment is not targeted by any swap operator."""
        assert mutate_with(_ADD_EQ_CLS, "x = y\n") is None


class TestSwapBehavior:
    """Swap operators correctly replace the augmented operator."""

    def test_add_eq_to_sub_eq(self) -> None:
        """SwapAugmentedAssignment_AddEq_SubEq replaces += with -=."""
        assert mutate_with(_ADD_EQ_CLS, "x += y\n") == "x -= y\n"

    def test_sub_eq_to_mul_eq(self) -> None:
        """SwapAugmentedAssignment_SubEq_MulEq replaces -= with *=."""
        cls = _create_swap_augmented_assignment("-=", "*=", "SubEq", "MulEq")
        assert mutate_with(cls, "x -= y\n") == "x *= y\n"

    def test_floor_div_eq_to_mod_eq(self) -> None:
        """SwapAugmentedAssignment_FloorDivEq_ModEq replaces //= with %=."""
        cls = _create_swap_augmented_assignment("//=", "%=", "FloorDivEq", "ModEq")
        assert mutate_with(cls, "x //= y\n") == "x %= y\n"

    def test_preserves_surrounding_code(self) -> None:
        """A swap preserves surrounding code."""
        code = "def foo():\n    x += y\n    z = w\n"
        expected = "def foo():\n    x -= y\n    z = w\n"
        assert mutate_with(_ADD_EQ_CLS, code) == expected


class TestClassNaming:
    """Generated classes have the correct names."""

    def test_add_eq_sub_eq_name(self) -> None:
        """AddEq->SubEq class has the expected name."""
        assert _ADD_EQ_CLS.__name__ == "SwapAugmentedAssignment_AddEq_SubEq"

    def test_generate_all_names(self) -> None:
        """All generated classes are named correctly."""
        classes = _generate_all_swap_ops()
        for name, cls in classes.items():
            assert name == cls.__name__
            assert name.startswith("SwapAugmentedAssignment_")


class TestProviderRegistration:
    """All swap operators are accessible through the OperatorProvider."""

    def test_all_in_provider(self) -> None:
        """All 132 swap operators appear in the provider."""
        provider = OperatorProvider()
        names = list(provider)
        swap_names = [n for n in names if n.startswith("SwapAugmentedAssignment_")]
        assert len(swap_names) == _N_OPS * (_N_OPS - 1)

    def test_specific_class_in_provider(self) -> None:
        """A specific swap operator class is accessible by name."""
        provider = OperatorProvider()
        cls = provider["SwapAugmentedAssignment_AddEq_SubEq"]
        assert cls.__name__ == "SwapAugmentedAssignment_AddEq_SubEq"
