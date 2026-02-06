"""Tests for the quote_extractor module."""

import pytest
from python.quote_extractor import (
    SCENARIOS,
    SCENARIO_EXPECTED_DECISIONS,
    get_scenario,
    build_quote_from_parts,
    list_scenarios,
)
from python.encoder import QuoteData


class TestScenarios:
    """Tests for scenario data."""

    def test_scenarios_count(self) -> None:
        """Should have 4 demo scenarios."""
        assert len(SCENARIOS) == 4
        assert len(SCENARIO_EXPECTED_DECISIONS) == 4

    def test_scenarios_are_quote_data(self) -> None:
        """All scenarios should be QuoteData instances."""
        for scenario in SCENARIOS:
            assert isinstance(scenario, QuoteData)

    def test_expected_decisions_are_valid(self) -> None:
        """All expected decisions should be valid decision types."""
        valid_decisions = {"AUTO_APPROVE", "NEEDS_MANAGER", "NEEDS_VP", "BLOCK"}
        for decision in SCENARIO_EXPECTED_DECISIONS:
            assert decision in valid_decisions

    def test_scenario_0_is_auto_approve(self) -> None:
        """Scenario 0 (Atlassian) should be AUTO_APPROVE."""
        assert SCENARIO_EXPECTED_DECISIONS[0] == "AUTO_APPROVE"
        assert SCENARIOS[0].vendor_name == "Atlassian Pty Ltd"
        assert SCENARIOS[0].amount == 4500.00

    def test_scenario_1_is_block(self) -> None:
        """Scenario 1 (Shadowy) should be BLOCK."""
        assert SCENARIO_EXPECTED_DECISIONS[1] == "BLOCK"
        assert SCENARIOS[1].vendor_name == "Shadowy Consulting LLC"

    def test_scenario_2_is_needs_manager(self) -> None:
        """Scenario 2 (Acme) should be NEEDS_MANAGER."""
        assert SCENARIO_EXPECTED_DECISIONS[2] == "NEEDS_MANAGER"
        assert SCENARIOS[2].vendor_name == "Acme Corp"

    def test_scenario_3_is_needs_vp(self) -> None:
        """Scenario 3 (BigBrand) should be NEEDS_VP."""
        assert SCENARIO_EXPECTED_DECISIONS[3] == "NEEDS_VP"
        assert SCENARIOS[3].vendor_name == "BigBrand Agency"


class TestGetScenario:
    """Tests for get_scenario function."""

    def test_get_scenario_valid_indices(self) -> None:
        """get_scenario should return correct scenario for valid indices."""
        for i in range(4):
            scenario = get_scenario(i)
            assert scenario == SCENARIOS[i]

    def test_get_scenario_negative_index_raises(self) -> None:
        """get_scenario should raise for negative index."""
        with pytest.raises(ValueError, match="Scenario index must be"):
            get_scenario(-1)

    def test_get_scenario_out_of_range_raises(self) -> None:
        """get_scenario should raise for index >= 4."""
        with pytest.raises(ValueError, match="Scenario index must be"):
            get_scenario(4)
        with pytest.raises(ValueError, match="Scenario index must be"):
            get_scenario(100)


class TestBuildQuoteFromParts:
    """Tests for build_quote_from_parts function."""

    def test_build_quote_all_fields(self) -> None:
        """build_quote_from_parts should combine all inputs correctly."""
        pdf_data = {
            "vendor_name": "Test Vendor",
            "amount": 10000.00,
            "category": "it_software",
            "description": "Test purchase",
            "urgency": "medium",
        }
        vendor_record = {
            "vendor_tier": "silver",
            "contract_status": "active",
            "prior_violations": 1,
            "historical_spend_ytd": 50000.00,
            "sole_source": "limited",
        }
        dept_record = {
            "budget_remaining_pct": 60.0,
        }

        result = build_quote_from_parts(pdf_data, vendor_record, dept_record)

        assert result.vendor_name == "Test Vendor"
        assert result.amount == 10000.00
        assert result.category == "it_software"
        assert result.vendor_tier == "silver"
        assert result.contract_status == "active"
        assert result.urgency == "medium"
        assert result.budget_remaining_pct == 60.0
        assert result.prior_violations == 1
        assert result.sole_source == "limited"
        assert result.historical_spend_ytd == 50000.00
        assert result.description == "Test purchase"

    def test_build_quote_unknown_vendor_defaults(self) -> None:
        """build_quote_from_parts should use defaults for unknown vendor."""
        pdf_data = {
            "vendor_name": "Unknown Vendor",
            "amount": 5000.00,
            "category": "other",
        }
        result = build_quote_from_parts(pdf_data, None, None)

        assert result.vendor_tier == "unrated"
        assert result.contract_status == "none"
        assert result.prior_violations == 0
        assert result.sole_source == "competitive"
        assert result.historical_spend_ytd == 0.0
        assert result.budget_remaining_pct == 50.0

    def test_build_quote_urgency_override(self) -> None:
        """build_quote_from_parts should respect urgency override."""
        pdf_data = {
            "vendor_name": "Test",
            "amount": 1000.00,
            "category": "other",
            "urgency": "low",
        }
        result = build_quote_from_parts(
            pdf_data, None, None, urgency_override="emergency"
        )
        assert result.urgency == "emergency"


class TestListScenarios:
    """Tests for list_scenarios function."""

    def test_list_scenarios_returns_string(self) -> None:
        """list_scenarios should return a formatted string."""
        result = list_scenarios()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_list_scenarios_contains_all_vendors(self) -> None:
        """list_scenarios should mention all vendors."""
        result = list_scenarios()
        assert "Atlassian" in result
        assert "Shadowy" in result
        assert "Acme" in result
        assert "BigBrand" in result

    def test_list_scenarios_contains_expected_decisions(self) -> None:
        """list_scenarios should show expected decisions."""
        result = list_scenarios()
        assert "AUTO_APPROVE" in result
        assert "BLOCK" in result
        assert "NEEDS_MANAGER" in result
        assert "NEEDS_VP" in result
