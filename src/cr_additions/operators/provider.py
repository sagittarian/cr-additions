"""Operator provider for cr-additions custom mutation operators."""

from collections.abc import Iterator

from cr_additions.operators.drop_assignment import DropAssignment
from cr_additions.operators.drop_augmented_assignment import DropAugmentedAssignment
from cr_additions.operators.drop_statement import DropStatement

_OPERATORS: dict[str, type] = {
    "DropAssignment": DropAssignment,
    "DropAugmentedAssignment": DropAugmentedAssignment,
    "DropStatement": DropStatement,
}
"""Registry mapping operator name to class."""


class OperatorProvider:
    """Provides all cr-additions custom mutation operators to Cosmic Ray."""

    def __iter__(self) -> Iterator[str]:
        """Yield the name of each registered operator."""
        return iter(_OPERATORS)

    def __getitem__(self, name: str) -> type:
        """Return the operator class for the given name."""
        return _OPERATORS[name]
