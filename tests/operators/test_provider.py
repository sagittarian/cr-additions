"""Tests for the cr-additions OperatorProvider."""

import pytest

from cr_additions.operators.drop_assignment import DropAssignment
from cr_additions.operators.provider import OperatorProvider


@pytest.fixture
def provider() -> OperatorProvider:
    """Return a fresh OperatorProvider instance."""
    return OperatorProvider()


class TestOperatorProvider:
    """Behaviour of the operator registry and provider lookup."""

    def test_drop_assignment_is_registered(self, provider: OperatorProvider) -> None:
        """DropAssignment appears in the set of registered operator names."""
        assert "DropAssignment" in list(provider)

    def test_get_item_returns_drop_assignment_class(
        self, provider: OperatorProvider
    ) -> None:
        """Looking up DropAssignment by name returns the correct class."""
        assert provider["DropAssignment"] is DropAssignment

    def test_get_item_unknown_raises_key_error(
        self, provider: OperatorProvider
    ) -> None:
        """Looking up an unregistered name raises KeyError."""
        with pytest.raises(KeyError):
            provider["DoesNotExist"]
