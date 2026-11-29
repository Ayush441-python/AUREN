"""Regression tests for ERC-8021 calldata decoding and POST /attest/decode validation."""
from fastapi.testclient import TestClient

from backend.app.main import app
from engine.wallet import (
    ERC8021_MARKER,
    decode_erc8021_calldata,
    encode_erc8021_suffix,
    encode_risk_attestation_calldata,
)

client = TestClient(app)


def test_erc8021_valid_round_trip():
    attest = encode_risk_attestation_calldata(
        score=28,
        level="Low",
        top_asset="NVDA",
        portfolio_name="Base Tokenized Stocks",
        builder_code="bc_c4zqoeov",
        timestamp=1795700000,
    )
    decoded = decode_erc8021_calldata(attest["calldata"])
    assert decoded["erc8021_verified"] is True
    assert decoded["builder_code"] == "bc_c4zqoeov"
    assert decoded["is_auren_audit"] is True


def test_decode_malformed_non_hex_length_does_not_raise():
    decoded = decode_erc8021_calldata("0xzzzz00" + ERC8021_MARKER)
    assert decoded["erc8021_verified"] is False
    assert decoded["builder_code"] is None


def test_decode_malformed_non_hex_code_does_not_raise():
    decoded = decode_erc8021_calldata("0xzz0100" + ERC8021_MARKER)
    assert decoded["erc8021_verified"] is False
    assert decoded["builder_code"] is None


def test_decode_odd_length_hex_rejected():
    decoded = decode_erc8021_calldata("0x1" + encode_erc8021_suffix("bc_auren"))
    assert decoded["erc8021_verified"] is False
    assert decoded["builder_code"] is None


def test_decode_non_ascii_builder_code_not_verified():
    decoded = decode_erc8021_calldata("0xff0100" + ERC8021_MARKER)
    assert decoded["erc8021_verified"] is False
    assert decoded["builder_code"] is None


def test_post_attest_decode_handles_malformed_and_non_ascii_without_500():
    for bad_calldata in (
        "0xzzzz00" + ERC8021_MARKER,
        "0xzz0100" + ERC8021_MARKER,
        "0xff0100" + ERC8021_MARKER,
    ):
        res = client.post("/attest/decode", json={"calldata": bad_calldata})
        assert res.status_code == 200
        body = res.json()
        assert body["erc8021_verified"] is False
        assert body["builder_code"] is None
