"""
Demo Scenario Provider — pre-built scenarios and quote data merger.

In production this would call an LLM to parse vendor quote PDFs.
Here we provide four canonical scenarios that exercise each decision path.

Scenarios can be loaded from config/scenarios.json or fall back to
hardcoded defaults if the file is not found.
"""

import json
import logging
from typing import List, Optional

from python.encoder import QuoteData
from python.config import SCENARIOS_PATH

logger = logging.getLogger(__name__)


def _load_scenarios_from_json() -> tuple[List[QuoteData], List[str]] | None:
    """Load scenarios from JSON config file.

    Returns:
        Tuple of (scenarios list, expected decisions list) or None if file not found.
    """
    try:
        with open(SCENARIOS_PATH) as f:
            data = json.load(f)

        scenarios = []
        expected = []

        for item in data.get("scenarios", []):
            scenarios.append(QuoteData(
                vendor_name=item["vendor_name"],
                amount=float(item["amount"]),
                category=item["category"],
                vendor_tier=item["vendor_tier"],
                contract_status=item["contract_status"],
                urgency=item["urgency"],
                budget_remaining_pct=float(item["budget_remaining_pct"]),
                prior_violations=int(item["prior_violations"]),
                sole_source=item["sole_source"],
                historical_spend_ytd=float(item["historical_spend_ytd"]),
                description=item.get("description"),
            ))
            expected.append(item["expected_decision"])

        logger.debug("Loaded %d scenarios from %s", len(scenarios), SCENARIOS_PATH)
        return scenarios, expected

    except FileNotFoundError:
        logger.debug("Scenarios file not found at %s, using defaults", SCENARIOS_PATH)
        return None
    except (json.JSONDecodeError, KeyError) as e:
        logger.warning("Error loading scenarios from %s: %s, using defaults", SCENARIOS_PATH, e)
        return None


# Default hardcoded scenarios (fallback if JSON not found)
_DEFAULT_SCENARIOS = [
    # Scenario 0: Small SaaS renewal, gold vendor, active contract
    # Expected: AUTO_APPROVE
    QuoteData(
        vendor_name="Atlassian Pty Ltd",
        amount=4500.00,
        category="it_software",
        vendor_tier="gold",
        contract_status="preferred",
        urgency="low",
        budget_remaining_pct=72.0,
        prior_violations=0,
        sole_source="competitive",
        historical_spend_ytd=38000.00,
        description="Annual Jira Cloud renewal — 25 seats",
    ),

    # Scenario 1: Large consulting, unknown vendor, sole source, low budget
    # Expected: BLOCK
    QuoteData(
        vendor_name="Shadowy Consulting LLC",
        amount=285000.00,
        category="consulting",
        vendor_tier="unrated",
        contract_status="none",
        urgency="high",
        budget_remaining_pct=3.0,
        prior_violations=3,
        sole_source="emergency_sole",
        historical_spend_ytd=0.00,
        description="Emergency IT transformation advisory — 6 month engagement",
    ),

    # Scenario 2: Medium IT hardware, silver vendor, no contract
    # Expected: NEEDS_MANAGER
    QuoteData(
        vendor_name="Acme Corp",
        amount=47000.00,
        category="it_hardware",
        vendor_tier="silver",
        contract_status="none",
        urgency="medium",
        budget_remaining_pct=45.0,
        prior_violations=0,
        sole_source="limited",
        historical_spend_ytd=120000.00,
        description="Rack servers for ML training cluster — 4x Dell PowerEdge R760",
    ),

    # Scenario 3: Large marketing spend, bronze vendor, high urgency
    # Expected: NEEDS_VP
    QuoteData(
        vendor_name="BigBrand Agency",
        amount=180000.00,
        category="marketing",
        vendor_tier="bronze",
        contract_status="active",
        urgency="high",
        budget_remaining_pct=55.0,
        prior_violations=1,
        sole_source="sole_source",
        historical_spend_ytd=95000.00,
        description="Q3 product launch campaign — digital + print media buy",
    ),
]

_DEFAULT_EXPECTED_DECISIONS = ["AUTO_APPROVE", "BLOCK", "NEEDS_MANAGER", "NEEDS_VP"]

# Load from JSON or use defaults
_loaded = _load_scenarios_from_json()
if _loaded:
    SCENARIOS, SCENARIO_EXPECTED_DECISIONS = _loaded
else:
    SCENARIOS = _DEFAULT_SCENARIOS
    SCENARIO_EXPECTED_DECISIONS = _DEFAULT_EXPECTED_DECISIONS


def build_quote_from_parts(pdf_data: dict, vendor_record: dict,
                           dept_record: dict,
                           urgency_override: Optional[str] = None) -> QuoteData:
    """
    Merge Claude-extracted fields with DB-looked-up fields into a QuoteData.

    - pdf_data: dict from parse_quote() (vendor_name, amount, category, etc.)
    - vendor_record: dict from lookup_vendor() or None (uses safe defaults)
    - dept_record: dict from lookup_department_budget() or None
    - urgency_override: optional CLI override for urgency
    """
    # Unknown vendor defaults
    if vendor_record is None:
        vendor_record = {
            "vendor_tier": "unrated",
            "contract_status": "none",
            "prior_violations": 0,
            "historical_spend_ytd": 0.0,
            "sole_source": "competitive",
        }

    # Unknown department defaults
    if dept_record is None:
        dept_record = {"budget_remaining_pct": 50.0}

    urgency = urgency_override or pdf_data.get("urgency", "medium")

    return QuoteData(
        vendor_name=pdf_data.get("vendor_name", "Unknown Vendor"),
        amount=float(pdf_data.get("amount", 0)),
        category=pdf_data.get("category", "other"),
        vendor_tier=vendor_record.get("vendor_tier", "unrated"),
        contract_status=vendor_record.get("contract_status", "none"),
        urgency=urgency,
        budget_remaining_pct=dept_record.get("budget_remaining_pct", 50.0),
        prior_violations=int(vendor_record.get("prior_violations", 0)),
        sole_source=vendor_record.get("sole_source", "competitive"),
        historical_spend_ytd=float(vendor_record.get("historical_spend_ytd", 0.0)),
        description=pdf_data.get("description"),
    )


def get_scenario(index: int) -> QuoteData:
    """Return a demo scenario by index (0-3)."""
    if index < 0 or index >= len(SCENARIOS):
        raise ValueError(f"Scenario index must be 0-{len(SCENARIOS)-1}, got {index}")
    return SCENARIOS[index]


def list_scenarios() -> str:
    """Return a formatted summary of all scenarios."""
    lines = []
    for i, s in enumerate(SCENARIOS):
        lines.append(
            f"  [{i}] ${s.amount:>10,.2f}  {s.vendor_name:<30s}  "
            f"{s.category:<15s}  expected: {SCENARIO_EXPECTED_DECISIONS[i]}"
        )
    return "\n".join(lines)
