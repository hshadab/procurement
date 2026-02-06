#!/usr/bin/env python3
"""
Orchestrator — main entry point for the Verifiable Procurement Demo.

Usage:
    # Legacy scenario mode
    python -m python.orchestrator --scenario 0 --no-snow          # dry run (no proof)
    python -m python.orchestrator --scenario 0 --no-snow --prove  # with ZK proof
    python -m python.orchestrator --scenario 0 --snow --prove     # full: proof + ServiceNow

    # Quote parsing mode (requires ANTHROPIC_API_KEY)
    python -m python.orchestrator --quote sample_quotes/quote_atlassian.txt --dept engineering
    python -m python.orchestrator --quote sample_quotes/quote_acme.txt --dept it_ops --prove

    # Database management
    python -m python.orchestrator --init-db

Run from the project root (/home/hshadab/procurement).
"""

import argparse
import json
import logging
import os
import subprocess
import time

from python.config import (
    DB_PATH,
    DECISION_DESCRIPTION,
    JOLT_ATLAS_BIN,
    JOLT_ATLAS_DIR,
    ONNX_MODEL_PATH,
)
from python.encoder import describe_encoding, encode_to_json
from python.quote_extractor import build_quote_from_parts, get_scenario, list_scenarios

logger = logging.getLogger(__name__)


def run_jolt_atlas(context_json: str, prove: bool = False, dry_run: bool = False) -> dict:
    """
    Invoke Jolt Atlas check and return the parsed JSON result.

    Must run from the jolt-atlas directory so the SRS file is found.
    """
    cmd = [
        JOLT_ATLAS_BIN,
        "check",
        "--model",
        ONNX_MODEL_PATH,
        "--action",
        "procurement_request",
        "--context",
        context_json,
    ]
    if prove:
        cmd.append("--prove")
    if dry_run:
        cmd.append("--dry-run")

    logger.info("\n--- Jolt Atlas invocation ---")
    logger.debug("  Binary: %s", JOLT_ATLAS_BIN)
    logger.debug("  Model:  %s", ONNX_MODEL_PATH)
    logger.debug("  Prove:  %s", prove)
    logger.debug("  Dry-run: %s", dry_run)

    t0 = time.time()
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=JOLT_ATLAS_DIR,  # so SRS file is found
    )
    elapsed = time.time() - t0

    # Return code 1 indicates a BLOCK decision from Jolt Atlas — this is a
    # valid, expected outcome (not an error).  Both 0 (approve/route) and
    # 1 (block) are normal exit codes.
    if result.returncode not in (0, 1):
        logger.error("  STDERR: %s", result.stderr)
        raise RuntimeError(f"Jolt Atlas exited with code {result.returncode}")

    # Parse JSON from stdout. Jolt Atlas may print non-JSON lines (e.g.
    # "set batch_size to 1") before the JSON object.  We scan backwards
    # from the end to find the outermost JSON object, which is more robust
    # than a forward scan when non-JSON text appears before or after.
    stdout = result.stdout
    json_end = stdout.rfind("}")
    if json_end == -1:
        logger.debug("  Raw stdout: %s", stdout)
        raise RuntimeError("No JSON object found in Jolt Atlas output")

    # Walk backwards from json_end matching braces to find the opening '{'
    depth = 0
    json_start = -1
    for i in range(json_end, -1, -1):
        if stdout[i] == "}":
            depth += 1
        elif stdout[i] == "{":
            depth -= 1
        if depth == 0:
            json_start = i
            break

    if json_start == -1:
        logger.debug("  Raw stdout: %s", stdout)
        raise RuntimeError("No matching opening brace found in Jolt Atlas output")

    try:
        output = json.loads(stdout[json_start : json_end + 1])
    except json.JSONDecodeError:
        logger.debug("  Raw stdout: %s", stdout)
        raise RuntimeError("Failed to parse Jolt Atlas JSON output") from None

    output["elapsed_seconds"] = round(elapsed, 2)
    return output


# ---------------------------------------------------------------------------
# Shared helpers for display and ServiceNow (Item 8)
# ---------------------------------------------------------------------------


def _display_result(
    decision: str, confidence: float, model_hash: str, proof_file, elapsed: float, dry_run: bool
) -> None:
    """Print the result summary block (used in both quote and scenario modes)."""
    logger.info("\n%s", "=" * 60)
    logger.info("RESULT")
    logger.info("%s", "=" * 60)
    logger.info("  Decision:    %s", decision)
    logger.info("  Meaning:     %s", DECISION_DESCRIPTION.get(decision, decision))
    logger.info("  Confidence:  %.2f%%", confidence * 100)
    if model_hash:
        logger.info("  Model hash:  %s...", model_hash[:16])
    else:
        logger.info("  Model hash:  N/A")
    logger.info("  Elapsed:     %.2fs", elapsed)
    if proof_file:
        logger.info("  Proof file:  %s", proof_file)
        if os.path.isfile(proof_file):
            size_kb = os.path.getsize(proof_file) / 1024
            logger.info("  Proof size:  %.1f KB", size_kb)
    else:
        suffix = "(dry-run)" if dry_run else "(use --prove)"
        logger.info("  Proof:       not generated %s", suffix)


def _handle_servicenow(
    args, quote, decision: str, confidence: float, model_hash: str, proof_file
) -> None:
    """Handle ServiceNow integration (used in both quote and scenario modes)."""
    if args.snow and not args.no_snow:
        logger.info("\n--- ServiceNow Integration ---")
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
            logger.info("  Record number: %s", record.get("number", "N/A"))
            logger.info(
                "  Record URL: %s/nav_to.do?uri=sc_req_item.do?sys_id=%s",
                client.instance,
                record.get("sys_id", ""),
            )
        except Exception as e:
            logger.error("  ServiceNow error: %s", e)
            logger.info("  (Set SNOW_INSTANCE, SNOW_USER, SNOW_PASSWORD env vars)")
    elif not args.snow:
        logger.info("\n  ServiceNow: skipped (use --snow to enable)")


def _run_core_pipeline(quote, args) -> dict:
    """Shared encode → Jolt Atlas → display → ServiceNow steps.

    Returns the raw Jolt Atlas output dict (includes decision, confidence, etc.).
    """
    logger.info("\n--- Feature Encoding ---")
    logger.info(describe_encoding(quote))
    context_json = encode_to_json(quote)

    use_prove = args.prove and not args.dry_run
    output = run_jolt_atlas(context_json, prove=use_prove, dry_run=args.dry_run)

    decision = output.get("decision", "UNKNOWN")
    confidence = output.get("confidence", 0.0)
    model_hash = output.get("model_hash", "")
    proof_file = output.get("proof_file")
    elapsed = output.get("elapsed_seconds", 0)

    _display_result(decision, confidence, model_hash, proof_file, elapsed, args.dry_run)
    _handle_servicenow(args, quote, decision, confidence, model_hash, proof_file)

    logger.info("\n--- Raw Jolt Atlas Output ---")
    logger.debug("%s", json.dumps(output, indent=2))
    return output


def handle_quote_mode(args):
    """Handle --quote pipeline: parse -> DB lookup -> encode -> Jolt Atlas."""
    from python.db import (
        add_vendor_spend,
        deduct_budget,
        init_db,
        lookup_department_budget,
        lookup_vendor,
    )
    from python.pdf_parser import parse_quote

    # Ensure DB exists
    if not os.path.isfile(DB_PATH):
        logger.warning("Database not found — initializing with seed data...")
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        init_db(DB_PATH)

    # 1. Parse quote via Claude API
    logger.info("\n%s", "=" * 60)
    logger.info("VERIFIABLE PROCUREMENT DEMO — Quote Mode")
    logger.info("%s", "=" * 60)
    logger.info("\nParsing quote: %s", args.quote)
    pdf_data = parse_quote(args.quote)
    logger.info("  Vendor:   %s", pdf_data.get("vendor_name", "N/A"))
    logger.info("  Amount:   $%s", f"{pdf_data.get('amount', 0):,.2f}")
    logger.info("  Category: %s", pdf_data.get("category", "N/A"))
    logger.info("  Urgency:  %s", pdf_data.get("urgency", "N/A"))
    if pdf_data.get("line_items"):
        logger.info("  Items:    %d line items extracted", len(pdf_data["line_items"]))

    # 2. Look up vendor in DB
    vendor_record = lookup_vendor(DB_PATH, pdf_data["vendor_name"])
    if vendor_record:
        logger.info("\n  DB Match: %s", vendor_record["vendor_name"])
        logger.info("    Tier:       %s", vendor_record["vendor_tier"])
        logger.info("    Contract:   %s", vendor_record["contract_status"])
        logger.info("    Violations: %s", vendor_record["prior_violations"])
        logger.info("    YTD Spend:  $%s", f"{vendor_record['historical_spend_ytd']:,.2f}")
        logger.info("    Sourcing:   %s", vendor_record["sole_source"])
    else:
        logger.info("\n  DB Match: None — using defaults (unrated, no contract)")

    # 3. Resolve department
    dept_id = args.dept
    if not dept_id and vendor_record and vendor_record.get("default_dept_id"):
        dept_id = vendor_record["default_dept_id"]
    if not dept_id:
        dept_id = "it_ops"  # fallback
        logger.info("  No department specified — using fallback: %s", dept_id)

    dept_record = lookup_department_budget(DB_PATH, dept_id)
    if dept_record:
        logger.info("\n  Department: %s", dept_id)
        logger.info("    Budget:    $%s", f"{dept_record['total_budget']:,.2f}")
        logger.info("    Spent YTD: $%s", f"{dept_record['spent_ytd']:,.2f}")
        logger.info("    Remaining: %.1f%%", dept_record["budget_remaining_pct"])
    else:
        logger.info("\n  Department '%s' not found — using 50%% budget default", dept_id)

    # 4. Build QuoteData
    quote = build_quote_from_parts(
        pdf_data,
        vendor_record,
        dept_record,
        urgency_override=args.urgency,
    )
    logger.info("\nQuote: %s", quote.description)
    logger.info("Vendor: %s", quote.vendor_name)
    logger.info("Amount: $%s", f"{quote.amount:,.2f}")
    logger.info("Category: %s", quote.category)

    # 5-9. Encode → Jolt Atlas → display → ServiceNow
    output = _run_core_pipeline(quote, args)

    # If AUTO_APPROVE, deduct budget and record spend
    decision = output.get("decision", "UNKNOWN")
    if decision == "AUTO_APPROVE" and dept_id and dept_record:
        logger.info(
            "\n  Auto-approved — deducting $%s from %s budget", f"{quote.amount:,.2f}", dept_id
        )
        deduct_budget(DB_PATH, dept_id, quote.amount)
        add_vendor_spend(DB_PATH, quote.vendor_name, quote.amount)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from python.config import validate_paths

    validate_paths()

    parser = argparse.ArgumentParser(
        description="Verifiable Procurement Demo — orchestrator",
    )
    parser.add_argument(
        "--scenario",
        type=int,
        default=None,
        help="Demo scenario index (0-3). Use --list to see options.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all available scenarios and exit.",
    )
    parser.add_argument(
        "--prove",
        action="store_true",
        help="Generate a zero-knowledge proof of correct evaluation.",
    )
    parser.add_argument(
        "--snow",
        action="store_true",
        help="Push results to ServiceNow (requires configured instance).",
    )
    parser.add_argument(
        "--no-snow",
        action="store_true",
        help="Skip ServiceNow integration (default if --snow not given).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classify only, no proof generation (fast).",
    )
    # New quote-mode arguments
    parser.add_argument(
        "--quote",
        type=str,
        default=None,
        help="Path to a vendor quote file for Claude API extraction.",
    )
    parser.add_argument(
        "--dept",
        type=str,
        default=None,
        help="Department ID for budget lookup (e.g., engineering, it_ops).",
    )
    parser.add_argument(
        "--urgency",
        type=str,
        default=None,
        choices=["low", "medium", "high", "emergency"],
        help="Override extracted urgency level.",
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Initialize (or reset) the procurement database and exit.",
    )
    args = parser.parse_args()

    # --init-db: initialize database and exit
    if args.init_db:
        from python.db import init_db

        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        init_db(DB_PATH)
        return

    if args.list:
        logger.info("Available demo scenarios:")
        logger.info(list_scenarios())
        return

    # --quote mode: Claude API extraction pipeline
    if args.quote:
        handle_quote_mode(args)
        return

    # Legacy --scenario mode
    scenario_idx = args.scenario if args.scenario is not None else 0

    # ---- 1. Load scenario ----
    quote = get_scenario(scenario_idx)
    logger.info("\n%s", "=" * 60)
    logger.info("VERIFIABLE PROCUREMENT DEMO — Scenario %d", scenario_idx)
    logger.info("%s", "=" * 60)
    logger.info("\nQuote: %s", quote.description)
    logger.info("Vendor: %s", quote.vendor_name)
    logger.info("Amount: $%s", f"{quote.amount:,.2f}")
    logger.info("Category: %s", quote.category)

    # ---- 2-5. Encode → Jolt Atlas → display → ServiceNow ----
    _run_core_pipeline(quote, args)


if __name__ == "__main__":
    main()
