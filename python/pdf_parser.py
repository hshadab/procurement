"""
Quote parser using the Claude API.

Reads a vendor quote file (text or PDF) and extracts structured procurement
fields via Claude claude-sonnet-4-20250514.
"""

import json
import os
import re
from typing import Any

# Maximum file size for quote files (10 MB)
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024

# Allowed file extensions
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".doc", ".docx", ".rtf"}

# Maximum string length for extracted fields
MAX_STRING_LENGTH = 1000

VALID_CATEGORIES = [
    "it_hardware",
    "it_software",
    "consulting",
    "facilities",
    "marketing",
    "travel",
    "office_supplies",
    "other",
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


def _validate_file_path(file_path: str) -> None:
    """Validate that the file path is safe and the file is readable.

    Args:
        file_path: Path to the quote file.

    Raises:
        ValueError: If the file path is invalid or unsafe.
        FileNotFoundError: If the file does not exist.
    """
    # Check file exists
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Quote file not found: {file_path}")

    # Check file extension
    _, ext = os.path.splitext(file_path)
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type: {ext}. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    # Check file size
    file_size = os.path.getsize(file_path)
    if file_size > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File too large: {file_size / (1024 * 1024):.1f} MB. "
            f"Maximum: {MAX_FILE_SIZE_BYTES / (1024 * 1024):.0f} MB"
        )

    if file_size == 0:
        raise ValueError(f"Quote file is empty: {file_path}")


def _sanitize_string(value: Any, max_length: int = MAX_STRING_LENGTH) -> str:
    """Sanitize a string value extracted from Claude response.

    Args:
        value: The value to sanitize.
        max_length: Maximum allowed string length.

    Returns:
        Sanitized string.
    """
    if value is None:
        return ""

    # Convert to string
    s = str(value)

    # Remove null bytes and control characters (except newlines)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)

    # Truncate to max length
    if len(s) > max_length:
        s = s[:max_length]

    return s.strip()


def _sanitize_number(value: Any, min_val: float = 0.0, max_val: float = 1e12) -> float:
    """Sanitize a numeric value extracted from Claude response.

    Args:
        value: The value to sanitize.
        min_val: Minimum allowed value.
        max_val: Maximum allowed value.

    Returns:
        Sanitized float value.

    Raises:
        ValueError: If the value cannot be converted to a number.
    """
    if value is None:
        raise ValueError("Amount is required")

    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid number: {value}") from None

    if num < min_val or num > max_val:
        raise ValueError(f"Number out of range: {num} (allowed: {min_val} to {max_val})")

    return num


def _sanitize_extracted_data(data: dict) -> dict:
    """Sanitize all fields in the extracted data dictionary.

    Args:
        data: Raw extracted data from Claude.

    Returns:
        Sanitized data dictionary.
    """
    sanitized = {}

    # Required string fields
    sanitized["vendor_name"] = _sanitize_string(data.get("vendor_name"))
    sanitized["category"] = _sanitize_string(data.get("category"), max_length=50)
    sanitized["description"] = _sanitize_string(data.get("description"), max_length=500)
    sanitized["urgency"] = _sanitize_string(data.get("urgency"), max_length=20)

    # Required numeric field
    sanitized["amount"] = _sanitize_number(data.get("amount"))

    # Optional line items
    line_items = data.get("line_items", [])
    if isinstance(line_items, list):
        sanitized_items = []
        for item in line_items[:50]:  # Limit to 50 line items
            if isinstance(item, dict):
                sanitized_items.append(
                    {
                        "description": _sanitize_string(item.get("description"), max_length=200),
                        "quantity": int(_sanitize_number(item.get("quantity", 1), 0, 1e6)),
                        "unit_price": _sanitize_number(item.get("unit_price", 0), 0, 1e9),
                        "total": _sanitize_number(item.get("total", 0), 0, 1e9),
                    }
                )
        sanitized["line_items"] = sanitized_items
    else:
        sanitized["line_items"] = []

    return sanitized


def parse_quote(file_path: str, api_key: str | None = None) -> dict:
    """
    Parse a vendor quote file using Claude API.

    Args:
        file_path: Path to the quote file (text or PDF).
        api_key: Anthropic API key. Falls back to ANTHROPIC_API_KEY env var.

    Returns:
        dict with extracted fields: vendor_name, amount, category,
        description, urgency, line_items.

    Raises:
        FileNotFoundError: If the quote file does not exist.
        ValueError: If the file is invalid or extraction fails.
        RuntimeError: If the API call fails.
    """
    # Validate file path
    _validate_file_path(file_path)

    try:
        import anthropic
    except ImportError:
        raise RuntimeError("anthropic library not installed — run: pip install anthropic") from None

    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set. Export it or pass api_key argument.")

    # Read quote content
    with open(file_path) as f:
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
            {
                "role": "user",
                "content": f"Extract procurement data from this vendor quote:\n\n{content}",
            }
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
        lines = [line for line in lines if not line.startswith("```")]
        raw_text = "\n".join(lines)

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse Claude response as JSON: {e}\nRaw: {raw_text}") from e

    # Sanitize and validate
    data = _sanitize_extracted_data(data)
    data = _normalize(data)
    return data


def _normalize(data: dict) -> dict:
    """Validate required fields and normalize category."""
    required = ["vendor_name", "amount", "category"]
    for field in required:
        if field not in data or not data[field]:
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
    if "description" not in data or not data["description"]:
        data["description"] = f"{data['vendor_name']} — ${data['amount']:,.2f}"

    # Ensure line_items is a list
    if "line_items" not in data or not isinstance(data["line_items"], list):
        data["line_items"] = []

    return data
