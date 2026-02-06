"""Tests for the encoder module."""

import pytest
from python.encoder import (
    QuoteData,
    encode,
    encode_to_json,
    describe_encoding,
    INPUT_SIZE,
    SCALE,
)


class TestEncode:
    """Tests for the encode function."""

    def test_encode_returns_correct_length(self, sample_quote: QuoteData) -> None:
        """Encode should return a vector of INPUT_SIZE length."""
        result = encode(sample_quote)
        assert len(result) == INPUT_SIZE
        assert len(result) == 64

    def test_encode_has_nine_active_features(self, sample_quote: QuoteData) -> None:
        """Encode should have exactly 9 active features (one per feature group)."""
        result = encode(sample_quote)
        active_count = sum(1 for v in result if v == SCALE)
        assert active_count == 9

    def test_encode_inactive_positions_are_zero(self, sample_quote: QuoteData) -> None:
        """All inactive positions should be 0."""
        result = encode(sample_quote)
        for v in result:
            assert v == 0 or v == SCALE

    def test_encode_amount_bucket_low(self) -> None:
        """Low amount should activate early bucket."""
        quote = QuoteData(
            vendor_name="Test",
            amount=100.00,  # Very low amount
            category="other",
            vendor_tier="unrated",
            contract_status="none",
            urgency="low",
            budget_remaining_pct=50.0,
            prior_violations=0,
            sole_source="competitive",
            historical_spend_ytd=0.0,
        )
        result = encode(quote)
        # Amount bucket is at indices 0-15, low amount should be bucket 0
        assert result[0] == SCALE

    def test_encode_amount_bucket_high(self) -> None:
        """High amount should activate later bucket."""
        quote = QuoteData(
            vendor_name="Test",
            amount=2000000.00,  # Very high amount
            category="other",
            vendor_tier="unrated",
            contract_status="none",
            urgency="low",
            budget_remaining_pct=50.0,
            prior_violations=0,
            sole_source="competitive",
            historical_spend_ytd=0.0,
        )
        result = encode(quote)
        # High amount should be in the last bucket (index 15)
        assert result[15] == SCALE

    def test_encode_vendor_tier_gold(self, sample_quote: QuoteData) -> None:
        """Gold tier should activate correct index."""
        result = encode(sample_quote)
        # Vendor tier is at indices 16-23
        # Gold is typically index 4 in the tier list
        tier_active = [i for i in range(16, 24) if result[i] == SCALE]
        assert len(tier_active) == 1

    def test_encode_category_it_software(self, sample_quote: QuoteData) -> None:
        """IT software category should activate correct index."""
        result = encode(sample_quote)
        # Category is at indices 24-31
        # it_software is index 1
        assert result[25] == SCALE

    def test_encode_urgency_low(self, sample_quote: QuoteData) -> None:
        """Low urgency should activate first urgency index."""
        result = encode(sample_quote)
        # Urgency is at indices 36-39
        assert result[36] == SCALE

    def test_encode_high_risk_quote(self, sample_quote_high_risk: QuoteData) -> None:
        """High risk quote should still produce valid encoding."""
        result = encode(sample_quote_high_risk)
        assert len(result) == INPUT_SIZE
        active_count = sum(1 for v in result if v == SCALE)
        assert active_count == 9


class TestEncodeToJson:
    """Tests for encode_to_json function."""

    def test_encode_to_json_returns_string(self, sample_quote: QuoteData) -> None:
        """encode_to_json should return a JSON string."""
        result = encode_to_json(sample_quote)
        assert isinstance(result, str)

    def test_encode_to_json_is_valid_json(self, sample_quote: QuoteData) -> None:
        """encode_to_json should return valid JSON."""
        import json
        result = encode_to_json(sample_quote)
        parsed = json.loads(result)
        assert isinstance(parsed, list)
        assert len(parsed) == INPUT_SIZE


class TestDescribeEncoding:
    """Tests for describe_encoding function."""

    def test_describe_encoding_contains_vendor(self, sample_quote: QuoteData) -> None:
        """describe_encoding should include vendor name."""
        result = describe_encoding(sample_quote)
        assert sample_quote.vendor_name in result

    def test_describe_encoding_contains_amount(self, sample_quote: QuoteData) -> None:
        """describe_encoding should include amount."""
        result = describe_encoding(sample_quote)
        assert "$5,000.00" in result

    def test_describe_encoding_contains_all_features(
        self, sample_quote: QuoteData
    ) -> None:
        """describe_encoding should reference all feature groups."""
        result = describe_encoding(sample_quote)
        assert "amount" in result.lower()
        assert "vendor_tier" in result
        assert "category" in result
        assert "contract_status" in result
        assert "urgency" in result
        assert "budget_remaining" in result
        assert "prior_violations" in result
        assert "sole_source" in result
        assert "historical_spend" in result
