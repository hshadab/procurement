#!/usr/bin/env bash
# Train the procurement policy gate model and export to ONNX.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
MODEL_DIR="$PROJECT_ROOT/model"

echo "=== Training Procurement Policy Gate ==="
echo "Model dir: $MODEL_DIR"

cd "$MODEL_DIR"
python3 gen.py

echo ""
echo "=== Generated files ==="
ls -lh network.onnx vocab.json meta.json 2>/dev/null || echo "(some files missing)"
echo ""
echo "=== Copying meta sidecar next to ONNX ==="
# network.meta.toml should already be in model/ alongside network.onnx
if [ -f network.meta.toml ]; then
    echo "network.meta.toml already present"
else
    echo "WARNING: network.meta.toml not found in $MODEL_DIR"
fi

echo ""
echo "Done. Model ready for Jolt Atlas."
