"""Tests for the ServiceNow client module."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from python.encoder import QuoteData


class TestServiceNowClient:
    """Tests for ServiceNowClient class."""

    def test_client_requires_credentials(self) -> None:
        """ServiceNowClient should raise if credentials missing."""
        from python.servicenow_client import ServiceNowClient

        with pytest.raises(ValueError, match="credentials are not configured"):
            ServiceNowClient(instance=None, user=None, password=None)

    def test_client_accepts_explicit_credentials(self) -> None:
        """ServiceNowClient should accept explicit credentials."""
        from python.servicenow_client import ServiceNowClient

        client = ServiceNowClient(
            instance="https://test.service-now.com",
            user="test_user",
            password="test_password",
        )
        assert client.instance == "https://test.service-now.com"
        assert client.auth == ("test_user", "test_password")

    def test_client_strips_trailing_slash(self) -> None:
        """ServiceNowClient should strip trailing slash from instance URL."""
        from python.servicenow_client import ServiceNowClient

        client = ServiceNowClient(
            instance="https://test.service-now.com/",
            user="user",
            password="pass",
        )
        assert client.instance == "https://test.service-now.com"

    @patch("python.servicenow_client.requests")
    def test_verify_connection_success(self, mock_requests: Mock) -> None:
        """verify_connection should return success on valid response."""
        from python.servicenow_client import ServiceNowClient

        mock_response = Mock()
        mock_response.json.return_value = {
            "result": [{"user_name": "admin"}]
        }
        mock_response.raise_for_status = Mock()
        mock_requests.get.return_value = mock_response

        client = ServiceNowClient(
            instance="https://test.service-now.com",
            user="user",
            password="pass",
        )
        result = client.verify_connection()

        assert result["success"] is True
        assert result["user"] == "admin"

    @patch("python.servicenow_client.requests")
    def test_verify_connection_auth_failure(self, mock_requests: Mock) -> None:
        """verify_connection should handle 401 error."""
        from python.servicenow_client import ServiceNowClient
        import requests as real_requests

        mock_response = Mock()
        mock_response.status_code = 401
        http_error = real_requests.exceptions.HTTPError()
        http_error.response = mock_response
        mock_requests.get.side_effect = http_error
        mock_requests.exceptions = real_requests.exceptions

        client = ServiceNowClient(
            instance="https://test.service-now.com",
            user="user",
            password="wrong_pass",
        )
        result = client.verify_connection()

        assert result["success"] is False
        assert "401" in result["error"]

    @patch("python.servicenow_client.requests")
    def test_create_request_success(self, mock_requests: Mock) -> None:
        """create_request should create a ServiceNow record."""
        from python.servicenow_client import ServiceNowClient

        mock_response = Mock()
        mock_response.json.return_value = {
            "result": {
                "sys_id": "abc123",
                "number": "RITM0010001",
            }
        }
        mock_response.raise_for_status = Mock()
        mock_requests.post.return_value = mock_response

        client = ServiceNowClient(
            instance="https://test.service-now.com",
            user="user",
            password="pass",
        )

        quote = QuoteData(
            vendor_name="Test Vendor",
            amount=5000.00,
            category="it_software",
            vendor_tier="gold",
            contract_status="preferred",
            urgency="low",
            budget_remaining_pct=70.0,
            prior_violations=0,
            sole_source="competitive",
            historical_spend_ytd=10000.00,
            description="Test purchase",
        )

        result = client.create_request(
            quote=quote,
            decision="AUTO_APPROVE",
            confidence=0.95,
            model_hash="sha256:abc123",
        )

        assert result["sys_id"] == "abc123"
        assert result["number"] == "RITM0010001"
        mock_requests.post.assert_called_once()

    @patch("python.servicenow_client.requests")
    def test_attach_file_success(self, mock_requests: Mock) -> None:
        """attach_file should upload file to ServiceNow."""
        from python.servicenow_client import ServiceNowClient
        import tempfile
        import os

        mock_response = Mock()
        mock_response.json.return_value = {
            "result": {
                "sys_id": "attach123",
            }
        }
        mock_response.raise_for_status = Mock()
        mock_requests.post.return_value = mock_response

        client = ServiceNowClient(
            instance="https://test.service-now.com",
            user="user",
            password="pass",
        )

        # Create a temporary file to attach
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"test": "data"}')
            temp_path = f.name

        try:
            result = client.attach_file(
                sys_id="rec123",
                file_path=temp_path,
            )
            assert result["sys_id"] == "attach123"
        finally:
            os.unlink(temp_path)


class TestRequestPayload:
    """Tests for request payload construction."""

    def test_decision_to_approval_mapping(self) -> None:
        """Decision should map to correct approval state."""
        from python.config import DECISION_TO_APPROVAL

        assert DECISION_TO_APPROVAL["AUTO_APPROVE"] == "approved"
        assert DECISION_TO_APPROVAL["NEEDS_MANAGER"] == "requested"
        assert DECISION_TO_APPROVAL["NEEDS_VP"] == "requested"
        assert DECISION_TO_APPROVAL["BLOCK"] == "rejected"

    def test_decision_descriptions_exist(self) -> None:
        """All decisions should have descriptions."""
        from python.config import DECISION_DESCRIPTION

        expected = ["AUTO_APPROVE", "NEEDS_MANAGER", "NEEDS_VP", "BLOCK"]
        for decision in expected:
            assert decision in DECISION_DESCRIPTION
            assert len(DECISION_DESCRIPTION[decision]) > 0
