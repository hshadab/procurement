"""
Quote parser using the Claude API.

Reads a vendor quote file (text or PDF) and extracts structured procurement
fields via Claude claude-sonnet-4-20250514.
"""

import json
import os
from typing import Optional

VALID_CATEGORIES = [
    "it_hardware", "it_software", "consulting", "facilities",
    "marketing", "travel", "office_supplies", "other",
]

SYSTEM_PROMPT = """\
You are a procurement data extraction assistant. Given a vendor quote document,
extract the following fields and return ONLY a JSON object (no markdown fences):

{
  "vendor_name": "<legal entity name>",
  "amount": <total USD amount as a number>,
  "category": "<one of: it_hardware, it_software, consulting, facilities, marketing, travel, office_supplies, other>",
  "description": "<one-line summary of what is being purchased>",
  "urgency": "<one of: low, medium, high, emergency — infer from delivery/timeline language>",
  "line_items": [
    {"description": "<item>", "quantity": <n>, "unit_price": <n>, "total": <n>}
  ]
}

Rules:
- vendor_name must be the legal entity name as it appears on the quote.
- amount is the grand total in USD. If multiple currencies, convert to USD.
- category must be exactly one of the 8 allowed values listed above.
- urgency defaults to "medium" unless the quote mentions rush, expedited,
  emergency, ASAP, or tight deadlines (→ "high" or "emergency"), or
  explicitly states standard/flexible timeline (→ "low").
- line_items should capture individual items if present; omit if not itemized.
- Return ONLY valid JSON. No explanation, no markdown.
"""


def parse_quote(file_path: str, api_key: Optional[str] = None) -> dict:
    """
    Parse a vendor quote file using Claude API.

    Args:
        file_path: Path to the quote file (text or PDF).
        api_key: Anthropic API key. Falls back to ANTHROPIC_API_KEY env var.

    Returns:
        dict with extracted fields: vendor_name, amount, category,
        description, urgency, line_items.
    """
    try:
        import anthropic
    except ImportError:
        raise RuntimeError(
            "anthropic library not installed — run: pip install anthropic"
        )

    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY not set. Export it or pass api_key argument."
        )

    # Read quote content
    with open(file_path, "r") as f:
        content = f.read()

    if not content.strip():
        raise ValueError(f"Quote file is empty: {file_path}")

    client = anthropic.Anthropic(api_key=api_key)

    from python.config import ANTHROPIC_MODEL
    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": f"Extract procurement data from this vendor quote:\n\n{content}"}
        ],
    )

    # Extract text from response
    if not response.content or not hasattr(response.content[0], "text"):
        raise RuntimeError(
            "Claude returned an unexpected response format "
            f"(content length={len(response.content) if response.content else 0})"
        )
    raw_text = response.content[0].text.strip()

    # Parse JSON (handle possible markdown fences)
    if raw_text.startswith("```"):
        # Strip markdown code fences
        lines = raw_text.split("\n")
        lines = [l for l in lines if not l.startswith("```")]
        raw_text = "\n".join(lines)

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse Claude response as JSON: {e}\nRaw: {raw_text}")

    # Validate and normalize
    data = _normalize(data)
    return data


def _normalize(data: dict) -> dict:
    """Validate required fields and normalize category."""
    required = ["vendor_name", "amount", "category"]
    for field in required:
        if field not in data:
            raise ValueError(f"Missing required field from Claude extraction: {field}")

    # Normalize amount to float
    data["amount"] = float(data["amount"])

    # Normalize category
    cat = data["category"].lower().strip()
    if cat not in VALID_CATEGORIES:
        data["category"] = "other"
    else:
        data["category"] = cat

    # Ensure urgency
    if "urgency" not in data or data["urgency"] not in ("low", "medium", "high", "emergency"):
        data["urgency"] = "medium"

    # Ensure description
    if "description" not in data:
        data["description"] = f"{data['vendor_name']} — ${data['amount']:,.2f}"

    # Ensure line_items is a list
    if "line_items" not in data or not isinstance(data["line_items"], list):
        data["line_items"] = []

    return data
