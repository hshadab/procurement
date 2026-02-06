"""
ServiceNow REST API client for the Verifiable Procurement Demo.

Creates sc_req_item records and attaches proof files via the Table API
and Attachment API.
"""

import functools
import json
import logging
import os
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

try:
    import requests

    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

from python.config import (  # noqa: E402
    DECISION_DESCRIPTION,
    DECISION_TO_APPROVAL,
    SNOW_INSTANCE,
    SNOW_PASSWORD,
    SNOW_TABLE,
    SNOW_USER,
)
from python.encoder import QuoteData  # noqa: E402

T = TypeVar("T")


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exponential_base: float = 2.0,
    retryable_exceptions: tuple = (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
    if REQUESTS_AVAILABLE
    else (),
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator that retries a function with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts.
        base_delay: Initial delay between retries in seconds.
        max_delay: Maximum delay between retries.
        exponential_base: Base for exponential backoff calculation.
        retryable_exceptions: Tuple of exception types that should trigger retry.

    Returns:
        Decorated function with retry logic.
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        delay = min(base_delay * (exponential_base**attempt), max_delay)
                        logger.warning(
                            "Attempt %d/%d failed: %s. Retrying in %.1fs...",
                            attempt + 1,
                            max_retries + 1,
                            str(e),
                            delay,
                        )
                        time.sleep(delay)
                    else:
                        logger.error(
                            "All %d attempts failed. Last error: %s", max_retries + 1, str(e)
                        )
            raise last_exception  # type: ignore

        return wrapper

    return decorator


class ServiceNowClient:
    """Thin wrapper around ServiceNow Table + Attachment REST APIs."""

    REQUEST_TIMEOUT = 30

    def __init__(
        self, instance: str | None = None, user: str | None = None, password: str | None = None
    ):
        if not REQUESTS_AVAILABLE:
            raise RuntimeError("requests library not installed — run: pip install requests")
        resolved_instance = instance or SNOW_INSTANCE
        resolved_user = user or SNOW_USER
        resolved_password = password or SNOW_PASSWORD
        if not resolved_instance or not resolved_user or not resolved_password:
            raise ValueError(
                "ServiceNow credentials are not configured. "
                "Set SNOW_INSTANCE, SNOW_USER, and SNOW_PASSWORD environment variables."
            )
        self.instance = resolved_instance.rstrip("/")
        self.auth = (resolved_user, resolved_password)
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ------------------------------------------------------------------
    # Verify connectivity
    # ------------------------------------------------------------------
    def verify_connection(self) -> dict:
        """
        Check connectivity and authentication against the ServiceNow instance.

        Returns dict with 'success' (bool) and optionally 'user' or 'error'.
        """
        url = f"{self.instance}/api/now/table/sys_user?sysparm_limit=1"
        try:
            resp = requests.get(url, auth=self.auth, headers=self.headers, timeout=15)
            resp.raise_for_status()
            result = resp.json().get("result", [])
            user_name = result[0].get("user_name", "unknown") if result else "unknown"
            return {"success": True, "user": user_name}
        except requests.exceptions.ConnectionError as e:
            return {"success": False, "error": f"Connection failed: {e}"}
        except requests.exceptions.Timeout:
            return {"success": False, "error": "Connection timed out (15s)"}
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response else "N/A"
            if status == 401:
                return {
                    "success": False,
                    "error": "Authentication failed (401) — check username/password",
                }
            return {"success": False, "error": f"HTTP {status}: {e}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ------------------------------------------------------------------
    # Create procurement request
    # ------------------------------------------------------------------
    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def create_request(
        self,
        quote: QuoteData,
        decision: str,
        confidence: float,
        model_hash: str,
        proof_file: str | None = None,
    ) -> dict:
        """
        Create an sc_req_item record in ServiceNow.

        This method is decorated with retry logic for transient network errors.

        Returns the created record dict (includes sys_id, number, etc.).
        """
        approval = DECISION_TO_APPROVAL.get(decision, "not_requested")
        desc = DECISION_DESCRIPTION.get(decision, decision)

        short_desc = f"Procurement: {quote.vendor_name} — ${quote.amount:,.2f} ({quote.category})"

        work_notes = (
            f"[zkML Policy Gate]\n"
            f"Decision: {decision}\n"
            f"Confidence: {confidence:.2%}\n"
            f"Model hash: {model_hash}\n"
            f"Description: {desc}\n"
        )
        if proof_file:
            work_notes += f"Proof file: {os.path.basename(proof_file)}\n"

        payload = {
            "short_description": short_desc,
            "description": (
                f"Vendor: {quote.vendor_name}\n"
                f"Amount: ${quote.amount:,.2f}\n"
                f"Category: {quote.category}\n"
                f"Vendor tier: {quote.vendor_tier}\n"
                f"Contract: {quote.contract_status}\n"
                f"Urgency: {quote.urgency}\n"
                f"Quote: {quote.description or 'N/A'}\n"
            ),
            "approval": approval,
            "work_notes": work_notes,
            "quantity": "1",
        }

        url = f"{self.instance}/api/now/table/{SNOW_TABLE}"
        resp = requests.post(
            url,
            auth=self.auth,
            headers=self.headers,
            data=json.dumps(payload),
            timeout=self.REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        result = resp.json().get("result", {})
        logger.info(
            "  ServiceNow record created: %s (sys_id=%s)",
            result.get("number", "N/A"),
            result.get("sys_id", "N/A"),
        )
        return result

    # ------------------------------------------------------------------
    # Attach proof file
    # ------------------------------------------------------------------
    @retry_with_backoff(max_retries=3, base_delay=1.0)
    def attach_file(
        self, sys_id: str, file_path: str, content_type: str = "application/json"
    ) -> dict:
        """
        Attach a file (proof JSON) to an existing sc_req_item record.

        This method is decorated with retry logic for transient network errors.

        Returns the attachment record dict.
        """
        filename = os.path.basename(file_path)
        url = (
            f"{self.instance}/api/now/attachment/file"
            f"?table_name={SNOW_TABLE}"
            f"&table_sys_id={sys_id}"
            f"&file_name={filename}"
        )
        headers = {
            "Content-Type": content_type,
            "Accept": "application/json",
        }
        with open(file_path, "rb") as f:
            resp = requests.post(
                url, auth=self.auth, headers=headers, data=f, timeout=self.REQUEST_TIMEOUT
            )
        resp.raise_for_status()
        result = resp.json().get("result", {})
        logger.info(
            "  Proof attached: %s (attachment sys_id=%s)", filename, result.get("sys_id", "N/A")
        )
        return result

    # ------------------------------------------------------------------
    # Convenience: create + attach in one call
    # ------------------------------------------------------------------
    def create_and_attach(
        self,
        quote: QuoteData,
        decision: str,
        confidence: float,
        model_hash: str,
        proof_file: str | None = None,
    ) -> dict:
        """Create the request record and optionally attach the proof file."""
        record = self.create_request(quote, decision, confidence, model_hash, proof_file)
        if proof_file and os.path.isfile(proof_file):
            self.attach_file(record["sys_id"], proof_file)
        return record
