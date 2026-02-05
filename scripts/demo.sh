#!/usr/bin/env bash
# End-to-end demo runner for the Verifiable Procurement Demo.
#
# Usage:
#   ./scripts/demo.sh                  # Run all scenarios, dry-run
#   ./scripts/demo.sh --prove          # Run all scenarios with proofs
#   ./scripts/demo.sh --prove --snow   # Run all scenarios with proofs + ServiceNow
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

EXTRA_ARGS="${*:---no-snow}"

echo "============================================================"
echo " VERIFIABLE PROCUREMENT DEMO"
echo " Using zkML to prove AI procurement decisions follow policy"
echo "============================================================"
echo ""
echo "Available scenarios:"
cd "$PROJECT_ROOT"
python3 -m python.orchestrator --list
echo ""

EXPECTED=("AUTO_APPROVE" "BLOCK" "NEEDS_MANAGER" "NEEDS_VP")

for i in 0 1 2 3; do
    echo ""
    echo "============================================================"
    echo " SCENARIO $i — expected: ${EXPECTED[$i]}"
    echo "============================================================"

    START=$(date +%s%N)
    python3 -m python.orchestrator --scenario "$i" $EXTRA_ARGS
    END=$(date +%s%N)

    ELAPSED=$(( (END - START) / 1000000 ))
    echo ""
    echo "  Wall time: ${ELAPSED}ms"
    echo ""
done

echo "============================================================"
echo " DEMO COMPLETE"
echo "============================================================"
