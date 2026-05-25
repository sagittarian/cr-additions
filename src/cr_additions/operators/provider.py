"""Operator provider for cr-additions custom mutation operators."""

from collections.abc import Iterator

_OPERATORS: dict[str, type] = {}
"""Registry mapping operator name to class, populated as operators are added."""


class OperatorProvider:
    """Provides all cr-additions custom mutation operators to Cosmic Ray."""

    def __iter__(self) -> Iterator[str]:
        """Yield the name of each registered operator."""
        return iter(_OPERATORS)

    def __getitem__(self, name: str) -> type:
        """Return the operator class for the given name."""
        return _OPERATORS[name]
