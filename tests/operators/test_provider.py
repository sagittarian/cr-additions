"""Tests for the cr-additions OperatorProvider."""

import pytest

from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def provider() -> OperatorProvider:
    """Return a fresh OperatorProvider instance."""
    return OperatorProvider()


class TestEmptyProvider:
    """The provider before any operators are registered."""

    def test_iterates_to_nothing(self, provider: OperatorProvider) -> None:
        """An empty provider yields no operator names."""
        assert list(provider) == []
