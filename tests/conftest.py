"""Top-level pytest configuration and fixtures shared across all tests."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the --real-mypy flag for integration tests against a live mypy build."""
    parser.addoption(
        "--real-mypy",
        action="store_true",
        default=False,
        help="Run mypy-based tests against a real mypy build instead of a mock.",
    )
