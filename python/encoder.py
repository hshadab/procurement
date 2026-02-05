"""
Feature Encoder — converts a procurement quote into a 64-dim one-hot vector.

The vector layout matches the model trained in model/gen.py:

  Index  Feature            Buckets
  0-15   amount             16  (dollar amount bands)
  16-23  vendor_tier         8  (vendor trust tier)
  24-31  category            8  (spend category)
  32-35  contract_status     4  (contract status)
  36-39  urgency             4  (urgency level)
  40-47  budget_remaining    8  (remaining budget %)
  48-51  prior_violations    4  (vendor compliance)
  52-55  sole_source         4  (sourcing type)
  56-63  historical_spend    8  (YTD spend with vendor)
"""

import json
import logging
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger(__name__)

INPUT_SIZE = 64
SCALE = 128  # Must match Jolt Atlas SCALE_MULTIPLIER (2^7)

# ---------------------------------------------------------------------------
# Bucket boundaries — hardcoded defaults (overridden by vocab.json if present)
# ---------------------------------------------------------------------------
_DEFAULT_AMOUNT_BOUNDARIES = [
    500, 1000, 2500, 5000, 7500, 10000, 15000, 25000,
    50000, 75000, 100000, 150000, 250000, 500000, 1000000,
]

_DEFAULT_BUDGET_REMAINING_BOUNDARIES = [5, 10, 20, 35, 50, 70, 90]

_DEFAULT_HISTORICAL_SPEND_BOUNDARIES = [
    10000, 25000, 50000, 100000, 250000, 500000, 1000000,
]

# Default feature layout: (name, num_buckets, start_index)
_DEFAULT_FEATURE_SPEC = [
    ("amount",           16,  0),
    ("vendor_tier",       8, 16),
    ("category",          8, 24),
    ("contract_status",   4, 32),
    ("urgency",           4, 36),
    ("budget_remaining",  8, 40),
    ("prior_violations",  4, 48),
    ("sole_source",       4, 52),
    ("historical_spend",  8, 56),
]

# Default categorical name → index maps
_DEFAULT_CATEGORY_NAMES = [
    "it_hardware", "it_software", "consulting", "facilities",
    "marketing", "travel", "office_supplies", "other",
]
_DEFAULT_VENDOR_TIER_NAMES = [
    "unrated", "blacklisted", "bronze", "silver",
    "gold", "platinum", "strategic", "preferred_platinum",
]
_DEFAULT_CONTRACT_STATUS_NAMES = ["none", "expired", "active", "preferred"]
_DEFAULT_URGENCY_NAMES = ["low", "medium", "high", "emergency"]
_DEFAULT_SOLE_SOURCE_NAMES = ["competitive", "limited", "sole_source", "emergency_sole"]


def _names_to_map(names: list) -> dict:
    """Convert a list of names to a {name: index} dict."""
    return {name: i for i, name in enumerate(names)}


def _load_vocab():
    """Load definitions from vocab.json, falling back to hardcoded defaults."""
    from python.config import VOCAB_PATH
    try:
        with open(VOCAB_PATH) as f:
            vocab = json.load(f)
        logger.debug("Loaded vocab.json from %s", VOCAB_PATH)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.debug("vocab.json not found or invalid (%s), using defaults", exc)
        return (
            _DEFAULT_AMOUNT_BOUNDARIES,
            _DEFAULT_BUDGET_REMAINING_BOUNDARIES,
            _DEFAULT_HISTORICAL_SPEND_BOUNDARIES,
            _DEFAULT_FEATURE_SPEC,
            _names_to_map(_DEFAULT_CATEGORY_NAMES),
            _names_to_map(_DEFAULT_VENDOR_TIER_NAMES),
            _names_to_map(_DEFAULT_CONTRACT_STATUS_NAMES),
            _names_to_map(_DEFAULT_URGENCY_NAMES),
            _names_to_map(_DEFAULT_SOLE_SOURCE_NAMES),
        )

    amount_b = vocab.get("amount_boundaries", _DEFAULT_AMOUNT_BOUNDARIES)
    budget_b = vocab.get("budget_remaining_boundaries", _DEFAULT_BUDGET_REMAINING_BOUNDARIES)
    hist_b = vocab.get("historical_spend_boundaries", _DEFAULT_HISTORICAL_SPEND_BOUNDARIES)

    # Reconstruct FEATURE_SPEC from feature_mapping if present
    fm = vocab.get("feature_mapping")
    if fm:
        spec = []
        idx = 0
        for name, _buckets, _start in _DEFAULT_FEATURE_SPEC:
            buckets = len(fm.get(name, [""] * _buckets))
            spec.append((name, buckets, idx))
            idx += buckets
    else:
        spec = list(_DEFAULT_FEATURE_SPEC)

    cat_map = _names_to_map(vocab.get("category_names", _DEFAULT_CATEGORY_NAMES))
    tier_map = _names_to_map(vocab.get("vendor_tier_names", _DEFAULT_VENDOR_TIER_NAMES))
    cs_map = _names_to_map(vocab.get("contract_status_names", _DEFAULT_CONTRACT_STATUS_NAMES))
    urg_map = _names_to_map(vocab.get("urgency_names", _DEFAULT_URGENCY_NAMES))
    ss_map = _names_to_map(vocab.get("sole_source_names", _DEFAULT_SOLE_SOURCE_NAMES))

    return amount_b, budget_b, hist_b, spec, cat_map, tier_map, cs_map, urg_map, ss_map


(
    AMOUNT_BOUNDARIES,
    BUDGET_REMAINING_BOUNDARIES,
    HISTORICAL_SPEND_BOUNDARIES,
    FEATURE_SPEC,
    CATEGORY_MAP,
    VENDOR_TIER_MAP,
    CONTRACT_STATUS_MAP,
    URGENCY_MAP,
    SOLE_SOURCE_MAP,
) = _load_vocab()

# Violation count → index
VIOLATION_MAP = {
    0: 0, 1: 1, 2: 2,  # 3+ is capped at index 3
}


@dataclass
class QuoteData:
    """Structured procurement quote data."""
    vendor_name: str
    amount: float                     # Dollar amount
    category: str                     # One of CATEGORY_MAP keys
    vendor_tier: str                  # One of VENDOR_TIER_MAP keys
    contract_status: str              # One of CONTRACT_STATUS_MAP keys
    urgency: str                      # One of URGENCY_MAP keys
    budget_remaining_pct: float       # 0-100
    prior_violations: int             # 0, 1, 2, or 3+
    sole_source: str                  # One of SOLE_SOURCE_MAP keys
    historical_spend_ytd: float       # Dollar amount YTD with this vendor
    description: Optional[str] = None


def _map_lookup(mapping: dict, key, default, field_name: str):
    """Look up *key* in *mapping*, logging a warning on miss."""
    if key in mapping:
        return mapping[key]
    logger.warning("Unknown %s %r — falling back to default index %s", field_name, key, default)
    return default


def _bucket(value: float, boundaries: List[float]) -> int:
    """Return the bucket index for a continuous value."""
    for i, b in enumerate(boundaries):
        if value < b:
            return i
    return len(boundaries)


def encode(quote: QuoteData) -> List[int]:
    """
    Encode a QuoteData into a 64-element integer vector.

    Active one-hot positions use SCALE (128) to match Jolt Atlas integer
    arithmetic. Inactive positions are 0.

    Returns a list of 64 ints suitable for passing to Jolt Atlas raw encoding.
    """
    vec = [0] * INPUT_SIZE

    # Amount bucket
    amount_idx = _bucket(quote.amount, AMOUNT_BOUNDARIES)
    vec[0 + amount_idx] = SCALE

    # Vendor tier
    tier_idx = _map_lookup(VENDOR_TIER_MAP, quote.vendor_tier, 0, "vendor_tier")
    vec[16 + tier_idx] = SCALE

    # Category
    cat_idx = _map_lookup(CATEGORY_MAP, quote.category, 7, "category")
    vec[24 + cat_idx] = SCALE

    # Contract status
    cs_idx = _map_lookup(CONTRACT_STATUS_MAP, quote.contract_status, 0, "contract_status")
    vec[32 + cs_idx] = SCALE

    # Urgency
    urg_idx = _map_lookup(URGENCY_MAP, quote.urgency, 0, "urgency")
    vec[36 + urg_idx] = SCALE

    # Budget remaining
    budget_idx = _bucket(quote.budget_remaining_pct, BUDGET_REMAINING_BOUNDARIES)
    vec[40 + budget_idx] = SCALE

    # Prior violations (cap at 3)
    viol_idx = min(quote.prior_violations, 3)
    vec[48 + viol_idx] = SCALE

    # Sole source
    ss_idx = _map_lookup(SOLE_SOURCE_MAP, quote.sole_source, 0, "sole_source")
    vec[52 + ss_idx] = SCALE

    # Historical spend
    hist_idx = _bucket(quote.historical_spend_ytd, HISTORICAL_SPEND_BOUNDARIES)
    vec[56 + hist_idx] = SCALE

    if len(vec) != INPUT_SIZE:
        raise ValueError(f"Expected vector length {INPUT_SIZE}, got {len(vec)}")
    active = sum(1 for v in vec if v == SCALE)
    if active != 9:
        raise ValueError(f"Expected 9 active features, got {active}")
    return vec


def encode_to_json(quote: QuoteData) -> str:
    """Encode and return as a JSON string (for --context arg)."""
    return json.dumps(encode(quote))


def describe_encoding(quote: QuoteData) -> str:
    """Return a human-readable description of the encoding."""
    vec = encode(quote)
    lines = [f"Vendor: {quote.vendor_name}",
             f"Amount: ${quote.amount:,.2f}"]
    for name, buckets, start in FEATURE_SPEC:
        active = None
        for i in range(buckets):
            if vec[start + i] == SCALE:
                active = i
                break
        lines.append(f"  {name}: bucket {active}/{buckets-1}  (indices {start}-{start+buckets-1})")
    lines.append(f"Vector (64-dim): {vec}")
    return "\n".join(lines)
