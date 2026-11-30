import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from engine.wallet import encode_erc8021_suffix

client = TestClient(app)


@pytest.mark.parametrize(
    "builder_code",
    ["a" * 33, "BC_AUREN", "bc-auren", "bc_auren,other", " bc_auren", "bc_auren ", " "],
)
def test_encoder_rejects_codes_invalid_for_base_builder_codes(builder_code):
    with pytest.raises(ValueError):
        encode_erc8021_suffix(builder_code)


def test_encoder_rejects_non_ascii_builder_codes():
    with pytest.raises(ValueError, match="ASCII"):
        encode_erc8021_suffix("bc_é")


def test_encoder_accepts_exactly_32_allowed_bytes():
    builder_code = "a" * 32
    suffix = encode_erc8021_suffix(builder_code)
    assert suffix == builder_code.encode().hex() + "2000" + "8021" * 8


def test_empty_builder_code_still_omits_suffix():
    assert encode_erc8021_suffix("") == ""


@pytest.mark.parametrize(
    "builder_code",
    ["a" * 33, "BC_AUREN", "bc_auren,other", " bc_auren", "bc_auren ", " "],
)
def test_attest_encode_returns_422_for_invalid_builder_codes(builder_code):
    response = client.post(
        "/attest/encode",
        json={
            "score": 50,
            "level": "Medium",
            "top_asset": "NVDA",
            "builder_code": builder_code,
        },
    )
    assert response.status_code == 422


def test_attest_encode_accepts_exactly_32_allowed_bytes():
    response = client.post(
        "/attest/encode",
        json={
            "score": 50,
            "level": "Medium",
            "top_asset": "NVDA",
            "builder_code": "a" * 32,
        },
    )
    assert response.status_code == 200
    assert response.json()["builder_code"] == "a" * 32


def test_rebalance_rejects_invalid_builder_code_before_price_work(monkeypatch):
    import backend.app.main as api_module

    def unexpected_price_work(*args, **kwargs):
        raise AssertionError("price loading must not run for an invalid builder code")

    monkeypatch.setattr(api_module, "load_prices", unexpected_price_work)
    response = client.post(
        "/rebalance",
        json={"weights": {"NVDA": 100}, "builder_code": "a" * 33},
    )
    assert response.status_code == 422
