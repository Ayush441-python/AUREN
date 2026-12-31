from unittest.mock import Mock, patch

from engine.o1_exchange import fetch_o1_alpha_tokens


def test_offline_fallback_only_applies_to_base():
    with patch("engine.o1_exchange.requests.get", return_value=Mock(status_code=503)):
        base = fetch_o1_alpha_tokens(8453)
        ethereum = fetch_o1_alpha_tokens(1)

    assert base["source"] == "verified_base_8453_fallback"
    assert base["count"] > 0
    assert ethereum["source"] == "o1_api_unavailable"
    assert ethereum["tokens"] == []


def test_same_address_on_another_chain_does_not_inherit_base_metadata():
    address = "0x4200000000000000000000000000000000000006"
    response = Mock(status_code=200)
    response.json.return_value = [address]
    with patch("engine.o1_exchange.requests.get", return_value=response):
        ethereum = fetch_o1_alpha_tokens(1)

    assert ethereum["source"] == "live_o1_api"
    assert ethereum["count"] == 1
    token, = ethereum["tokens"]
    assert token["contract_address"] == address
    assert token["ticker"] is None
    assert token["auren_supported"] is False


def test_empty_live_list_on_another_chain_stays_empty():
    response = Mock(status_code=200)
    response.json.return_value = []
    with patch("engine.o1_exchange.requests.get", return_value=response):
        result = fetch_o1_alpha_tokens(1)
    assert result["source"] == "live_o1_api"
    assert result["count"] == 0
