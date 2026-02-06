"""Tests for the database module."""

import os
import pytest
from python.db import (
    init_db,
    lookup_vendor,
    lookup_department_budget,
    deduct_budget,
    add_vendor_spend,
)


class TestInitDb:
    """Tests for init_db function."""

    def test_init_db_creates_file(self, temp_db_path: str) -> None:
        """init_db should create a database file."""
        init_db(temp_db_path)
        assert os.path.exists(temp_db_path)

    def test_init_db_is_idempotent(self, temp_db_path: str) -> None:
        """init_db should be safe to call multiple times."""
        init_db(temp_db_path)
        init_db(temp_db_path)
        assert os.path.exists(temp_db_path)


class TestLookupVendor:
    """Tests for lookup_vendor function."""

    def test_lookup_vendor_exact_match(self, temp_db_path: str) -> None:
        """lookup_vendor should find vendor by exact name."""
        init_db(temp_db_path)
        result = lookup_vendor(temp_db_path, "Atlassian Pty Ltd")
        assert result is not None
        assert result["vendor_name"] == "Atlassian Pty Ltd"
        assert result["vendor_tier"] == "gold"

    def test_lookup_vendor_alias_match(self, temp_db_path: str) -> None:
        """lookup_vendor should find vendor by alias."""
        init_db(temp_db_path)
        result = lookup_vendor(temp_db_path, "atlassian")
        assert result is not None
        assert result["vendor_name"] == "Atlassian Pty Ltd"

    def test_lookup_vendor_case_insensitive(self, temp_db_path: str) -> None:
        """lookup_vendor should be case-insensitive."""
        init_db(temp_db_path)
        result = lookup_vendor(temp_db_path, "ATLASSIAN PTY LTD")
        assert result is not None
        assert result["vendor_name"] == "Atlassian Pty Ltd"

    def test_lookup_vendor_not_found(self, temp_db_path: str) -> None:
        """lookup_vendor should return None for unknown vendor."""
        init_db(temp_db_path)
        result = lookup_vendor(temp_db_path, "Unknown Vendor XYZ")
        assert result is None

    def test_lookup_vendor_returns_all_fields(self, temp_db_path: str) -> None:
        """lookup_vendor should return all vendor fields."""
        init_db(temp_db_path)
        result = lookup_vendor(temp_db_path, "Atlassian Pty Ltd")
        assert result is not None
        expected_fields = [
            "vendor_id",
            "vendor_name",
            "vendor_tier",
            "contract_status",
            "prior_violations",
            "historical_spend_ytd",
            "sole_source",
        ]
        for field in expected_fields:
            assert field in result


class TestLookupDepartmentBudget:
    """Tests for lookup_department_budget function."""

    def test_lookup_department_found(self, temp_db_path: str) -> None:
        """lookup_department_budget should find existing department."""
        init_db(temp_db_path)
        result = lookup_department_budget(temp_db_path, "engineering")
        assert result is not None
        assert result["dept_id"] == "engineering"

    def test_lookup_department_not_found(self, temp_db_path: str) -> None:
        """lookup_department_budget should return None for unknown dept."""
        init_db(temp_db_path)
        result = lookup_department_budget(temp_db_path, "unknown_dept")
        assert result is None

    def test_lookup_department_computes_remaining(self, temp_db_path: str) -> None:
        """lookup_department_budget should compute budget_remaining fields."""
        init_db(temp_db_path)
        result = lookup_department_budget(temp_db_path, "engineering")
        assert result is not None
        assert "budget_remaining" in result
        assert "budget_remaining_pct" in result
        assert result["budget_remaining"] == result["total_budget"] - result["spent_ytd"]


class TestDeductBudget:
    """Tests for deduct_budget function."""

    def test_deduct_budget_updates_spent(self, temp_db_path: str) -> None:
        """deduct_budget should increase spent_ytd."""
        init_db(temp_db_path)
        before = lookup_department_budget(temp_db_path, "engineering")
        assert before is not None
        original_spent = before["spent_ytd"]

        deduct_budget(temp_db_path, "engineering", 1000.00)

        after = lookup_department_budget(temp_db_path, "engineering")
        assert after is not None
        assert after["spent_ytd"] == original_spent + 1000.00

    def test_deduct_budget_unknown_dept_raises(self, temp_db_path: str) -> None:
        """deduct_budget should raise for unknown department."""
        init_db(temp_db_path)
        with pytest.raises(ValueError, match="Department not found"):
            deduct_budget(temp_db_path, "unknown_dept", 100.00)


class TestAddVendorSpend:
    """Tests for add_vendor_spend function."""

    def test_add_vendor_spend_updates_ytd(self, temp_db_path: str) -> None:
        """add_vendor_spend should increase historical_spend_ytd."""
        init_db(temp_db_path)
        before = lookup_vendor(temp_db_path, "Atlassian Pty Ltd")
        assert before is not None
        original_spend = before["historical_spend_ytd"]

        add_vendor_spend(temp_db_path, "Atlassian Pty Ltd", 5000.00)

        after = lookup_vendor(temp_db_path, "Atlassian Pty Ltd")
        assert after is not None
        assert after["historical_spend_ytd"] == original_spend + 5000.00
