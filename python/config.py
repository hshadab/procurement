"""
Configuration for the Verifiable Procurement Demo.

Paths, ServiceNow credentials, and Jolt Atlas settings.
"""

import os


def _load_dotenv(path: str) -> None:
    """Load a .env file into os.environ (setdefault — won't overwrite)."""
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())
    except FileNotFoundError:
        pass


_load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(PROJECT_ROOT, "model")
ONNX_MODEL_PATH = os.path.join(MODEL_DIR, "network.onnx")
VOCAB_PATH = os.path.join(MODEL_DIR, "vocab.json")
META_PATH = os.path.join(MODEL_DIR, "meta.json")
META_TOML_PATH = os.path.join(MODEL_DIR, "network.meta.toml")

DB_PATH = os.path.join(PROJECT_ROOT, "data", "procurement.db")
QUOTES_DIR = os.path.join(PROJECT_ROOT, "sample_quotes")

JOLT_ATLAS_DIR = os.environ.get(
    "JOLT_ATLAS_DIR",
    os.path.join(os.path.dirname(PROJECT_ROOT), "jolt-atlas"),
)
JOLT_ATLAS_BIN = os.path.join(JOLT_ATLAS_DIR, "target", "release", "clawguard")
SRS_FILE = os.path.join(JOLT_ATLAS_DIR, "dory_srs_22_variables.srs")

# ---------------------------------------------------------------------------
# Claude API (for quote parsing)
# ---------------------------------------------------------------------------
ANTHROPIC_MODEL = "claude-sonnet-4-20250514"

# ---------------------------------------------------------------------------
# ServiceNow (override via environment variables for real instances)
# ---------------------------------------------------------------------------
SNOW_INSTANCE = os.environ.get("SNOW_INSTANCE")
SNOW_USER = os.environ.get("SNOW_USER")
SNOW_PASSWORD = os.environ.get("SNOW_PASSWORD")

# ServiceNow table for procurement requests
SNOW_TABLE = "sc_req_item"

# ---------------------------------------------------------------------------
# Decision → ServiceNow approval state mapping
# ---------------------------------------------------------------------------
DECISION_TO_APPROVAL = {
    "AUTO_APPROVE": "approved",
    "NEEDS_MANAGER": "requested",
    "NEEDS_VP": "requested",
    "BLOCK": "rejected",
}

# Decision → human-readable description
DECISION_DESCRIPTION = {
    "AUTO_APPROVE": "Auto-approved by policy gate (zkML verified)",
    "NEEDS_MANAGER": "Routed for manager approval (zkML verified)",
    "NEEDS_VP": "Routed for VP approval (zkML verified)",
    "BLOCK": "Blocked by policy gate (zkML verified)",
}


# ---------------------------------------------------------------------------
# Startup validation (call explicitly — not invoked at import time)
# ---------------------------------------------------------------------------
def validate_paths() -> None:
    """Log warnings if critical paths (ONNX model, Jolt Atlas binary) are missing."""
    import logging
    _logger = logging.getLogger(__name__)
    if not os.path.isfile(ONNX_MODEL_PATH):
        _logger.warning("ONNX model not found: %s", ONNX_MODEL_PATH)
    if not os.path.isfile(JOLT_ATLAS_BIN):
        _logger.warning("Jolt Atlas binary not found: %s", JOLT_ATLAS_BIN)
