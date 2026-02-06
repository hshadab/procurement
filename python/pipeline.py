"""
Pipeline generator — yields step-event dicts for the Web UI.

This module provides the core pipeline logic for the Verifiable Procurement Demo.
It orchestrates the 6-step workflow: Quote → Extract → Enrich → Classify → Prove → Deliver.

Each step dict has:
    step        Unique step key (quote, extract, enrich, classify, prove, snow)
    title       Human-readable title
    detail      Description of what happened
    annotation  Business insight (title + takeaway)
    metric      Hero number for the step (e.g. "$4,500", "9", "96%")
    metricLabel Short context for the metric
    color       Annotation color category: intake | ai | enterprise | decision | zkml | servicenow
    data        Step-specific payload (varies by step)

Functions:
    list_scenario_options: Return JSON-serializable list of scenario summaries.
    run_pipeline: Generator yielding step events for a single scenario.
    run_all_scenarios: Generator yielding events for all 4 scenarios sequentially.

Example:
    >>> for step in run_pipeline(scenario_idx=0, prove=False, snow=False):
    ...     print(step["step"], step["title"])
    quote Vendor Quote Received
    extract Structured Fields Extracted
    ...
"""

import os

from python.config import (
    DB_PATH,
    DECISION_DESCRIPTION,
)
from python.db import (
    add_vendor_spend,
    deduct_budget,
    init_db,
    lookup_department_budget,
    lookup_vendor,
)
from python.encoder import QuoteData, encode_to_json
from python.orchestrator import run_jolt_atlas
from python.quote_extractor import SCENARIO_EXPECTED_DECISIONS, SCENARIOS, get_scenario

# ---------------------------------------------------------------------------
# Module-level narrative constants (Item 9)
# ---------------------------------------------------------------------------
DECISION_NARRATIVES = {
    "AUTO_APPROVE": (
        "This purchase meets all policy thresholds. The system auto-approves "
        "it without human intervention \u2014 no bottleneck, no delay."
    ),
    "NEEDS_MANAGER": (
        "This purchase falls within policy but exceeds the auto-approval "
        "threshold. It is routed to a manager for review \u2014 the system "
        "does the analysis, a human makes the call."
    ),
    "NEEDS_VP": (
        "The amount and risk profile require executive oversight. The request "
        "is escalated to VP-level approval with a complete risk summary attached."
    ),
    "BLOCK": (
        "Multiple risk factors triggered: the system blocks this request. "
        "No amount of approval routing can override a policy violation \u2014 "
        "the vendor must be reviewed before proceeding."
    ),
}

SCENARIO_PREVIEW_NARRATIVES = {
    "AUTO_APPROVE": (
        "A routine, low-risk purchase from a trusted vendor. "
        "Watch the system auto-approve it with no human in the loop."
    ),
    "BLOCK": (
        "A high-risk request from an unrated vendor with prior violations "
        "and almost no budget left. Watch the system block it outright."
    ),
    "NEEDS_MANAGER": (
        "A mid-range purchase that exceeds the auto-approval threshold. "
        "Watch the system route it for manager review."
    ),
    "NEEDS_VP": (
        "A large purchase with a sole-source vendor and high urgency. "
        "Watch the system escalate it to VP-level approval."
    ),
}


def list_scenario_options() -> list[dict]:
    """Return a JSON-serializable list of scenario summaries.

    Each scenario dict contains:
        index: Scenario index (0-3)
        label: Human-readable label (vendor name + amount)
        vendor: Vendor name
        amount: Dollar amount
        category: Spend category
        expected: Expected decision (AUTO_APPROVE, NEEDS_MANAGER, NEEDS_VP, BLOCK)

    Returns:
        List of scenario summary dicts for UI display.
    """
    out = []
    for i, s in enumerate(SCENARIOS):
        out.append(
            {
                "index": i,
                "label": f"{s.vendor_name} \u2014 ${s.amount:,.0f}",
                "vendor": s.vendor_name,
                "amount": s.amount,
                "category": s.category,
                "expected": SCENARIO_EXPECTED_DECISIONS[i],
            }
        )
    return out


# ---------------------------------------------------------------------------
# Step helper functions (Item 10)
# ---------------------------------------------------------------------------


def _step_quote(quote: QuoteData) -> dict:
    """Step 1: Vendor Quote Received."""
    return {
        "step": "quote",
        "title": "Vendor Quote Received",
        "detail": (
            f"A purchase request has arrived from {quote.vendor_name} "
            f"for ${quote.amount:,.2f}.\n\n"
            f"\u201c{quote.description}\u201d\n\n"
            f"Category: {quote.category.replace('_', ' ').title()}\n\n"
            f"The system ingests the vendor quote directly \u2014 "
            f"no human needs to re-key data into a form."
        ),
        "annotation": {
            "title": "Reimagined Intake",
            "takeaway": (
                "Traditional procurement starts with a human copying data from "
                "a PDF into a web form. Here, AI reads the vendor quote directly "
                "and extracts structured data in seconds, not hours."
            ),
        },
        "metric": f"${quote.amount:,.0f}",
        "metricLabel": "purchase amount",
        "color": "intake",
        "data": {
            "vendor": quote.vendor_name,
            "amount": quote.amount,
            "description": quote.description,
            "category": quote.category,
        },
    }


def _step_extract(quote: QuoteData) -> dict:
    """Step 2: Structured Fields Extracted."""
    urgency_desc = {
        "low": "routine, no rush",
        "medium": "standard timeline",
        "high": "urgent, expedited review needed",
    }.get(quote.urgency, quote.urgency)

    sole_desc = {
        "competitive": "competitively bid \u2014 multiple vendors considered",
        "limited": "limited sourcing \u2014 fewer than 3 vendors available",
        "sole_source": "sole-source \u2014 only this vendor can fulfill the request",
        "emergency_sole": "emergency sole-source \u2014 bypasses normal bidding",
    }.get(quote.sole_source, quote.sole_source)

    return {
        "step": "extract",
        "title": "Structured Fields Extracted",
        "detail": (
            f"The system extracts 9 policy-relevant features:\n\n"
            f"  Vendor:      {quote.vendor_name}\n"
            f"  Amount:      ${quote.amount:,.2f}\n"
            f"  Category:    {quote.category.replace('_', ' ').title()}\n"
            f"  Urgency:     {quote.urgency} \u2014 {urgency_desc}\n"
            f"  Sourcing:    {sole_desc}\n\n"
            f"These features become the input to the policy-gate model."
        ),
        "annotation": {
            "title": "Agentic Orchestration",
            "takeaway": (
                "Purpose-built AI extracts structured fields from unstructured "
                "documents. Every field the policy gate needs \u2014 vendor, amount, "
                "category, urgency, sole-source status \u2014 is captured "
                "automatically with no manual data entry."
            ),
        },
        "metric": "9",
        "metricLabel": "features extracted",
        "color": "ai",
        "data": {
            "vendor": quote.vendor_name,
            "amount": quote.amount,
            "category": quote.category,
            "urgency": quote.urgency,
            "sole_source": quote.sole_source,
        },
    }


def _step_enrich(quote: QuoteData):
    """Step 3: Internal Data Enrichment.

    Returns (step_dict, vendor_rec, dept_id, dept_rec).
    """
    vendor_rec = lookup_vendor(DB_PATH, quote.vendor_name)
    dept_id = (vendor_rec or {}).get("default_dept_id", "it_ops")
    dept_rec = lookup_department_budget(DB_PATH, dept_id)

    enrich_lines = [
        "The system cross-references the request against internal databases "
        "to build a complete risk picture:\n",
    ]
    if vendor_rec:
        tier = vendor_rec["vendor_tier"]
        tier_meaning = {
            "gold": "trusted, long-standing relationship",
            "silver": "established vendor, standard terms",
            "bronze": "newer relationship, limited history",
            "unrated": "no prior relationship on file",
        }.get(tier, tier)
        contract = vendor_rec["contract_status"]
        contract_meaning = {
            "preferred": "active preferred-vendor agreement",
            "active": "current contract in place",
            "none": "no contract on file",
        }.get(contract, contract)
        violations = vendor_rec["prior_violations"]
        enrich_lines.append(f"  Vendor tier:    {tier} \u2014 {tier_meaning}")
        enrich_lines.append(f"  Contract:       {contract} \u2014 {contract_meaning}")
        enrich_lines.append(
            f"  Violations:     {violations} prior policy violation{'s' if violations != 1 else ''}"
        )
        enrich_lines.append(
            f"  YTD spend:      ${vendor_rec['historical_spend_ytd']:,.0f} already spent with this vendor"
        )
    else:
        enrich_lines.append(
            "  Vendor not found in master data \u2014 treated as unrated, no contract"
        )
    if dept_rec:
        enrich_lines.append(
            f"  Dept. budget:   {dept_rec['budget_remaining_pct']:.1f}% remaining "
            f"(${dept_rec['budget_remaining']:,.0f} of ${dept_rec.get('total_budget', 0):,.0f})"
        )

    budget_pct = (dept_rec or {}).get("budget_remaining_pct", 50)

    step_dict = {
        "step": "enrich",
        "title": "Internal Data Enrichment",
        "detail": "\n".join(enrich_lines),
        "annotation": {
            "title": "Grounded in Your Data",
            "takeaway": (
                "Every request is enriched with the organization\u2019s own vendor "
                "master, contract history, violation records, and live budget data. "
                "The policy gate decides based on internal reality \u2014 not just "
                "what the vendor wrote on the quote."
            ),
        },
        "metric": f"{budget_pct:.0f}%",
        "metricLabel": "budget remaining",
        "color": "enterprise",
        "data": {
            "vendor_tier": (vendor_rec or {}).get("vendor_tier", "unrated"),
            "contract_status": (vendor_rec or {}).get("contract_status", "none"),
            "prior_violations": (vendor_rec or {}).get("prior_violations", 0),
            "historical_spend_ytd": (vendor_rec or {}).get("historical_spend_ytd", 0),
            "budget_remaining_pct": budget_pct,
            "department": dept_id,
        },
    }
    return step_dict, vendor_rec, dept_id, dept_rec


def _step_classify(quote: QuoteData, prove: bool):
    """Step 4: Policy Gate Decision.

    Returns (step_dict, decision, confidence, model_hash, proof_file).
    """
    context_json = encode_to_json(quote)
    cg_output = run_jolt_atlas(context_json, prove=prove, dry_run=(not prove))

    decision = cg_output.get("decision", "UNKNOWN")
    confidence = cg_output.get("confidence", 0.0)
    model_hash = cg_output.get("model_hash", "")
    proof_file = cg_output.get("proof_file")
    elapsed = cg_output.get("elapsed_seconds", 0)

    guarantees = [
        "Amount was within policy thresholds",
        "Vendor tier and contract status were evaluated",
        "Budget availability was confirmed",
        "Violation history was checked",
        "Sole-source justification was assessed",
    ]

    step_dict = {
        "step": "classify",
        "title": "Policy Gate Decision",
        "detail": (
            f"The policy-gate MLP evaluated all 9 features and returned:\n\n"
            f"  Decision:    {decision}\n"
            f"  Confidence:  {confidence:.2%}\n"
            f"  Model hash:  {model_hash[:16]}{'...' if model_hash else ''}\n\n"
            f"{DECISION_NARRATIVES.get(decision, DECISION_DESCRIPTION.get(decision, decision))}"
        ),
        "annotation": {
            "title": "Autonomous Where Safe, Human Where It Matters",
            "takeaway": (
                "A trained policy-gate model evaluates 9 risk factors in "
                "milliseconds and routes the decision: auto-approve routine "
                "purchases, escalate exceptions to the right level of authority, "
                "and block policy violations outright."
            ),
        },
        "metric": f"{confidence:.0%}",
        "metricLabel": "confidence",
        "color": "decision",
        "data": {
            "decision": decision,
            "confidence": confidence,
            "model_hash": model_hash,
            "elapsed": elapsed,
            "description": DECISION_DESCRIPTION.get(decision, decision),
            "guarantees": guarantees,
        },
    }
    return step_dict, decision, confidence, model_hash, proof_file


def _step_prove(proof_file, prove: bool) -> dict:
    """Step 5: zkML Proof."""
    if prove and proof_file:
        proof_size_kb = 0
        if os.path.isfile(proof_file):
            proof_size_kb = os.path.getsize(proof_file) / 1024
        return {
            "step": "prove",
            "title": "zkML Proof Generated",
            "detail": (
                f"A cryptographic zero-knowledge proof has been generated "
                f"for this decision.\n\n"
                f"  Proof file:  {os.path.basename(proof_file)}\n"
                f"  Size:        {proof_size_kb:.1f} KB\n\n"
                f"This proof mathematically guarantees that the policy-gate "
                f"model evaluated all 9 factors correctly. Anyone can verify "
                f"the proof independently \u2014 without seeing the underlying "
                f"data. Budget thresholds and vendor scores remain private."
            ),
            "annotation": {
                "title": "Compliance by Design",
                "takeaway": (
                    "This is not a log entry or an audit trail \u2014 it\u2019s a "
                    "cryptographic SNARK receipt. It proves the AI followed "
                    "the rules, and it\u2019s valid forever. The proof reveals only "
                    "the decision; sensitive data stays private."
                ),
            },
            "metric": f"~{proof_size_kb:.0f}KB",
            "metricLabel": "proof size",
            "color": "zkml",
            "data": {
                "proof_file": proof_file,
                "proof_size_kb": round(proof_size_kb, 1),
            },
        }
    else:
        return {
            "step": "prove",
            "title": "zkML Proof (Dry Run)",
            "detail": (
                "In production, a cryptographic zero-knowledge proof would "
                "be generated here.\n\n"
                "The proof mathematically guarantees the policy model evaluated "
                "all 9 risk factors correctly \u2014 without revealing the "
                "underlying data. Anyone can verify the proof independently.\n\n"
                "This is a dry run: the proof step is shown but the "
                "cryptographic computation is skipped for speed."
            ),
            "annotation": {
                "title": "Compliance by Design",
                "takeaway": (
                    "A SNARK proof provides a mathematical guarantee that the "
                    "policy model ran correctly. It\u2019s not a log entry \u2014 "
                    "it\u2019s a cryptographic receipt that\u2019s valid forever "
                    "and verifiable by anyone."
                ),
            },
            "metric": "zkML",
            "metricLabel": "dry run",
            "color": "zkml",
            "data": {"skipped": False, "dry_run": True},
        }


def _step_snow(
    snow: bool, quote: QuoteData, decision: str, confidence: float, model_hash: str, proof_file
) -> dict:
    """Step 6: ServiceNow delivery."""
    from python.config import DECISION_TO_APPROVAL

    approval = DECISION_TO_APPROVAL.get(decision, "requested")
    if snow:
        try:
            from python.servicenow_client import ServiceNowClient

            client = ServiceNowClient()
            record = client.create_and_attach(
                quote,
                decision,
                confidence,
                model_hash,
                proof_file,
            )
            record_number = record.get("number", "N/A")
            sys_id = record.get("sys_id", "")
            record_url = f"{client.instance}/nav_to.do?uri=sc_req_item.do?sys_id={sys_id}"
            return {
                "step": "snow",
                "title": "ServiceNow Record Created",
                "detail": (
                    f"The decision, confidence score, model hash, and proof file "
                    f"have been pushed to ServiceNow as a procurement request item.\n\n"
                    f"  Record:    {record_number}\n"
                    f"  Instance:  {client.instance}\n\n"
                    f"The complete audit trail \u2014 who requested, what the AI "
                    f"decided, and the cryptographic proof \u2014 is now in "
                    f"your system of record."
                ),
                "annotation": {
                    "title": "Value Delivered",
                    "takeaway": (
                        "Decision, proof, and full audit trail land in "
                        "ServiceNow in seconds. No manual hand-off, no copy-paste "
                        "between systems. Your system of record has everything."
                    ),
                },
                "metric": record_number,
                "metricLabel": "ServiceNow record",
                "color": "servicenow",
                "data": {
                    "record_number": record_number,
                    "sys_id": sys_id,
                    "url": record_url,
                    "instance": client.instance,
                    "approval": approval,
                },
            }
        except Exception as exc:
            from python.config import SNOW_INSTANCE

            instance_display = SNOW_INSTANCE or "not configured"
            return {
                "step": "snow",
                "title": "ServiceNow Delivery (Demo Mode)",
                "detail": (
                    f"The ServiceNow API call failed, so this is a simulated "
                    f"display. The decision, confidence score, model hash, and "
                    f"proof file are ready to push to ServiceNow as a procurement "
                    f"request item.\n\n"
                    f"  Instance:  {instance_display}\n"
                    f"  Table:     sc_req_item\n"
                    f"  Method:    POST + attachment upload\n\n"
                    f"In production, the complete audit trail \u2014 who requested, "
                    f"what the AI decided, and the cryptographic proof \u2014 lands "
                    f"in your system of record automatically."
                ),
                "annotation": {
                    "title": "Value Delivered",
                    "takeaway": (
                        "Decision, proof, and full audit trail push directly into "
                        "a ServiceNow request item. Complete audit trail, zero "
                        "manual hand-offs \u2014 from vendor quote to system of "
                        "record in seconds."
                    ),
                },
                "metric": "SNOW",
                "metricLabel": "demo mode",
                "color": "servicenow",
                "data": {"demo_mode": True, "error": str(exc), "approval": approval},
            }
    else:
        return {
            "step": "snow",
            "title": "ServiceNow Delivery",
            "detail": (
                "In production, this step pushes the decision, confidence "
                "score, model hash, and proof file to ServiceNow as a "
                "procurement request item.\n\n"
                "The complete audit trail \u2014 who requested, what the AI "
                "decided, and the cryptographic proof \u2014 lands in your "
                "system of record with zero manual steps."
            ),
            "annotation": {
                "title": "Value Delivered",
                "takeaway": (
                    "The decision and cryptographic proof push directly into "
                    "a ServiceNow request item. Complete audit trail, zero "
                    "manual hand-offs \u2014 from vendor quote to system of "
                    "record in seconds."
                ),
            },
            "metric": "SNOW",
            "metricLabel": "delivery ready",
            "color": "servicenow",
            "data": {"skipped": False, "demo_mode": True, "approval": approval},
        }


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def run_pipeline(scenario_idx: int = 0, prove: bool = False, snow: bool = False):
    """Generator that yields step-event dicts for each stage of the pipeline.

    This is the core pipeline function that processes a single procurement
    scenario through all 6 steps:
        1. Quote: Ingest the vendor quote document
        2. Extract: Extract structured fields (via Claude API or demo data)
        3. Enrich: Look up vendor/department data from the database
        4. Classify: Run the policy-gate MLP model
        5. Prove: Generate zkML proof (if enabled)
        6. Deliver: Push to ServiceNow (if enabled)

    Args:
        scenario_idx: Which demo scenario to run (0-3). Default 0.
            0 = Atlassian (AUTO_APPROVE)
            1 = Shadowy Consulting (BLOCK)
            2 = Acme Corp (NEEDS_MANAGER)
            3 = BigBrand Agency (NEEDS_VP)
        prove: Whether to generate a cryptographic zkML proof. Default False.
        snow: Whether to push results to ServiceNow. Default False.

    Yields:
        dict: Step event dicts with keys: step, title, detail, annotation,
              metric, metricLabel, color, data.

    Raises:
        ValueError: If scenario_idx is out of range.

    Example:
        >>> for step in run_pipeline(0, prove=False, snow=False):
        ...     print(f"{step['step']}: {step['title']}")
    """

    from python.config import validate_paths

    validate_paths()

    # The DB is intentionally re-initialised on every pipeline run so that
    # each demo request starts from a known state.  This ensures repeatable
    # results regardless of how many times the demo has been executed.
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db(DB_PATH)

    quote = get_scenario(scenario_idx)

    yield _step_quote(quote)
    yield _step_extract(quote)

    enrich_event, vendor_rec, dept_id, dept_rec = _step_enrich(quote)
    yield enrich_event

    classify_event, decision, confidence, model_hash, proof_file = _step_classify(quote, prove)
    yield classify_event

    # If AUTO_APPROVE, deduct budget
    if decision == "AUTO_APPROVE" and dept_rec:
        deduct_budget(DB_PATH, dept_id, quote.amount)
        add_vendor_spend(DB_PATH, quote.vendor_name, quote.amount)

    yield _step_prove(proof_file, prove)
    yield _step_snow(snow, quote, decision, confidence, model_hash, proof_file)


def run_all_scenarios(prove: bool = False, snow: bool = False):
    """Generator that runs all 4 demo scenarios sequentially.

    This function is designed for presentation mode, yielding events in
    a sequence suitable for the Web UI animation:
        1. Intro event for each scenario (shows vendor/amount/expected decision)
        2. Step events for each of the 6 pipeline stages
        3. Summary event at the end (shows all 4 results together)

    Args:
        prove: Whether to generate zkML proofs for each scenario. Default False.
        snow: Whether to push results to ServiceNow. Default False.

    Yields:
        dict: Event dicts with 'type' key indicating event type:
            - 'intro': Scenario introduction card
            - 'step': Pipeline step event (has scenario_idx context)
            - 'summary': Final summary of all 4 scenarios

    Example:
        >>> for event in run_all_scenarios(prove=True, snow=False):
        ...     if event['type'] == 'summary':
        ...         print(f"Completed {len(event['scenarios'])} scenarios")
    """
    results = []

    for idx in range(len(SCENARIOS)):
        quote = get_scenario(idx)

        # Scenario title card
        yield {
            "type": "intro",
            "scenario_idx": idx,
            "scenario_total": len(SCENARIOS),
            "vendor": quote.vendor_name,
            "amount": quote.amount,
            "description": quote.description,
            "category": quote.category,
            "expected": SCENARIO_EXPECTED_DECISIONS[idx],
            "narrative": SCENARIO_PREVIEW_NARRATIVES.get(SCENARIO_EXPECTED_DECISIONS[idx], ""),
        }

        # Run the 6-step pipeline for this scenario
        scenario_result = {
            "vendor": quote.vendor_name,
            "amount": quote.amount,
            "category": quote.category,
            "expected": SCENARIO_EXPECTED_DECISIONS[idx],
        }

        for step_event in run_pipeline(idx, prove=prove, snow=snow):
            step_event["type"] = "step"
            step_event["scenario_idx"] = idx
            step_event["scenario_total"] = len(SCENARIOS)
            yield step_event

            # Capture the classify result for the final summary
            if step_event.get("step") == "classify":
                scenario_result["decision"] = step_event["data"]["decision"]
                scenario_result["confidence"] = step_event["data"]["confidence"]

        results.append(scenario_result)

    # Final summary of all scenarios
    yield {
        "type": "summary",
        "scenarios": results,
    }
