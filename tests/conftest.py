"""Pytest fixtures for the Verifiable Procurement tests."""

import os
import tempfile
from typing import Generator

import pytest

# Ensure python package is importable
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from python.encoder import QuoteData


@pytest.fixture
def sample_quote() -> QuoteData:
    """Return a sample QuoteData for testing."""
    return QuoteData(
        vendor_name="Test Vendor Inc",
        amount=5000.00,
        category="it_software",
        vendor_tier="gold",
        contract_status="preferred",
        urgency="low",
        budget_remaining_pct=72.0,
        prior_violations=0,
        sole_source="competitive",
        historical_spend_ytd=10000.00,
        description="Test software license",
    )


@pytest.fixture
def sample_quote_high_risk() -> QuoteData:
    """Return a high-risk QuoteData for testing BLOCK decisions."""
    return QuoteData(
        vendor_name="Risky Vendor LLC",
        amount=500000.00,
        category="consulting",
        vendor_tier="unrated",
        contract_status="none",
        urgency="emergency",
        budget_remaining_pct=5.0,
        prior_violations=3,
        sole_source="emergency_sole",
        historical_spend_ytd=0.00,
        description="Emergency consulting engagement",
    )


@pytest.fixture
def temp_db_path() -> Generator[str, None, None]:
    """Create a temporary database path for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    yield db_path
    # Cleanup
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.fixture
def temp_quote_file() -> Generator[str, None, None]:
    """Create a temporary quote file for testing."""
    content = """
    VENDOR QUOTE
    ============
    Vendor: Test Company LLC
    Date: 2024-01-15

    Items:
    - Software License (Annual): $4,500.00

    Total: $4,500.00

    Payment Terms: Net 30
    Delivery: Standard (5-7 business days)
    """
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(content)
        path = f.name
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def mock_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set up mock environment variables for ServiceNow testing."""
    monkeypatch.setenv("SNOW_INSTANCE", "https://test.service-now.com")
    monkeypatch.setenv("SNOW_USER", "test_user")
    monkeypatch.setenv("SNOW_PASSWORD", "test_password")
