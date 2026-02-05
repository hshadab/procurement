#!/usr/bin/env bash
# Smoke test: encode a scenario, run Jolt Atlas dry-run, then optionally prove.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
JOLT_ATLAS_DIR="${JOLT_ATLAS_DIR:-$(dirname "$PROJECT_ROOT")/jolt-atlas}"
JOLT_ATLAS_BIN="$JOLT_ATLAS_DIR/target/release/clawguard"
MODEL="$PROJECT_ROOT/model/network.onnx"

SCENARIO="${1:-0}"
PROVE="${2:-false}"

echo "=== Roundtrip Test ==="
echo "Scenario: $SCENARIO"
echo "Model: $MODEL"
echo "Jolt Atlas: $JOLT_ATLAS_BIN"
echo ""

# Encode scenario to context vector
echo "--- Step 1: Encode scenario $SCENARIO ---"
CONTEXT=$(cd "$PROJECT_ROOT" && python3 -c "
from python.encoder import encode_to_json
from python.quote_extractor import get_scenario
q = get_scenario($SCENARIO)
print(encode_to_json(q))
")
echo "Context vector: $CONTEXT"
echo ""

# Dry run (instant, no proof)
echo "--- Step 2: Jolt Atlas dry-run ---"
cd "$JOLT_ATLAS_DIR"
$JOLT_ATLAS_BIN check \
    --model "$MODEL" \
    --action procurement_request \
    --context "$CONTEXT" \
    --dry-run
echo ""

# Optional: full proof
if [ "$PROVE" = "true" ] || [ "$PROVE" = "--prove" ]; then
    echo "--- Step 3: Jolt Atlas with proof ---"
    time $JOLT_ATLAS_BIN check \
        --model "$MODEL" \
        --action procurement_request \
        --context "$CONTEXT" \
        --prove
    echo ""
    echo "Proof generation complete."
else
    echo "--- Step 3: Skipped (pass 'true' or '--prove' as second arg to enable) ---"
fi

echo ""
echo "=== Roundtrip test complete ==="
