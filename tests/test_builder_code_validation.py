"""POST /attest/encode and POST /rebalance must answer 422 for an unencodable builder_code.

ERC-8021 Schema 0 stores the Builder Code as ASCII bytes behind a one-byte length
prefix, so a code that is not ASCII, or is longer than 255 bytes, cannot be
encoded. Both request models used an unconstrained string, so the encoder raised
inside the handler and the API answered 500 — on /rebalance only after the whole
risk computation (price downloads) had already run twice.
"""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from engine.wallet import BUILDER_CODE_MAX_BYTES, encode_erc8021_suffix, validate_builder_code

VALID_ATTEST = {"score": 50, "level": "Medium", "top_asset": "NVDA"}


@pytest.fixture(scope="module")
def client():
    return TestClient(app, raise_server_exceptions=False)


def test_non_ascii_code_is_rejected_with_the_encoder_reason():
    with pytest.raises(ValueError) as excinfo:
        validate_builder_code("bc_é")
    assert "ASCII" in str(excinfo.value)


def test_code_over_the_byte_limit_reports_the_actual_length():
    with pytest.raises(ValueError) as excinfo:
        validate_builder_code("bc_" + "a" * 253)
    assert "256 bytes" in str(excinfo.value)
    assert "255" in str(excinfo.value)


def test_code_exactly_at_the_limit_is_encodable():
    code = "bc_" + "a" * (BUILDER_CODE_MAX_BYTES - 3)
    assert len(code.encode("ascii")) == BUILDER_CODE_MAX_BYTES
    suffix = encode_erc8021_suffix(code)
    # code hex (2 bytes per byte) then the one-byte length, then schema id 00, then the marker
    assert suffix[2 * BUILDER_CODE_MAX_BYTES : 2 * BUILDER_CODE_MAX_BYTES + 4] == "ff00"


def test_encoder_raises_value_error_not_unicode_error_for_non_ascii():
    """The reported traceback was UnicodeEncodeError, which is not a ValueError callers catch."""
    with pytest.raises(ValueError):
        encode_erc8021_suffix("bc_é")


@pytest.mark.parametrize("code", ["bc_é", "bc_" + "a" * 253])
def test_attest_encode_answers_422_for_unencodable_code(client, code):
    response = client.post("/attest/encode", json={**VALID_ATTEST, "builder_code": code})
    assert response.status_code == 422, response.text
    assert "builder_code" in response.text


def test_attest_encode_still_accepts_a_255_byte_code(client):
    code = "bc_" + "a" * 252
    assert len(code.encode("ascii")) == BUILDER_CODE_MAX_BYTES
    response = client.post("/attest/encode", json={**VALID_ATTEST, "builder_code": code})
    assert response.status_code == 200, response.text
    assert response.json()["builder_code"] == code


def test_attest_encode_default_code_still_works(client):
    response = client.post("/attest/encode", json=VALID_ATTEST)
    assert response.status_code == 200, response.text
    assert response.json()["builder_code"] == "bc_auren"


def test_rebalance_rejects_the_code_before_any_price_work(client, monkeypatch):
    """The point of validating in the model: no market-data work happens first."""
    import backend.app.main as main_mod

    calls = []

    def counting_load_prices(tickers, period="2y"):
        calls.append((tuple(tickers), period))
        raise AssertionError("price download must not run for an invalid builder_code")

    monkeypatch.setattr(main_mod, "load_prices", counting_load_prices)

    response = client.post(
        "/rebalance",
        json={"weights": {"NVDA": 100}, "portfolio_value": 100000, "builder_code": "bc_é"},
    )

    assert response.status_code == 422, response.text
    assert calls == []


@pytest.mark.parametrize("code", ["bc_é", "bc_" + "a" * 253])
def test_rebalance_rejects_oversized_codes_before_price_work(client, code, monkeypatch):
    import backend.app.main as main_mod

    def boom(*args, **kwargs):
        raise AssertionError("price download must not run for an invalid builder_code")

    monkeypatch.setattr(main_mod, "load_prices", boom)

    response = client.post(
        "/rebalance",
        json={"weights": {"NVDA": 100}, "portfolio_value": 100000, "builder_code": code},
    )
    assert response.status_code == 422, response.text
