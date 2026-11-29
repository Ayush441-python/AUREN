"""Regression tests for the caller-supplied RPC URL on POST /wallet (issue #426).

Two behaviours are pinned here:

1. A caller cannot use `rpc_url` to make the server post to a non-public address.
2. A failed wallet read does not copy the underlying exception text into the
   response body, so internal host names and connection errors stay private.
"""

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.utils.net import BlockedAddressError, require_https_public_url

VITALIK = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"


@pytest.fixture()
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def public_dns(monkeypatch):
    """Resolve every host name to one public address so no test needs DNS."""

    def fake(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)


@pytest.mark.parametrize(
    "url",
    [
        "http://mainnet.base.org",
        "ftp://mainnet.base.org",
        "https://127.0.0.1:8545",
        "https://localhost:8545",
        "https://[::1]:8545",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5:80",
        "https://192.168.1.10",
        "https://0.0.0.0",
        "https://user:pass@mainnet.base.org",
        "https://mainnet.base.org:badport",
        "",
    ],
)
def test_blocks_non_public_or_non_https_urls(url):
    with pytest.raises(BlockedAddressError):
        require_https_public_url(url)


def test_blocks_host_name_that_resolves_to_loopback(monkeypatch):
    def fake(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    with pytest.raises(BlockedAddressError):
        require_https_public_url("https://rpc.example.test")


def test_blocks_host_name_that_does_not_resolve(monkeypatch):
    def boom(*args, **kwargs):
        raise socket.gaierror("name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    with pytest.raises(BlockedAddressError):
        require_https_public_url("https://rpc.invalid")


def test_accepts_public_https_url(public_dns):
    assert require_https_public_url(" https://mainnet.base.org ") == "https://mainnet.base.org"


def test_wallet_route_refuses_loopback_before_any_request(client):
    """The reported reproduction: a local server must stay untouched."""
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 - stdlib name
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"jsonrpc":"2.0","id":1,"result":"0x0"}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        response = client.post(
            "/wallet",
            json={"address": VITALIK, "rpc_url": f"http://127.0.0.1:{port}/internal-admin"},
        )
    finally:
        server.shutdown()
        server.server_close()

    assert response.status_code == 422
    assert hits == []


def test_wallet_route_rejects_metadata_service(client):
    response = client.post(
        "/wallet",
        json={"address": VITALIK, "rpc_url": "https://169.254.169.254/latest/meta-data"},
    )
    assert response.status_code == 422
    assert "169.254" in response.text


def test_wallet_route_keeps_generic_error_text(client, monkeypatch):
    import backend.app.main as main_mod

    secret = "connect to 10.1.2.3:8545 failed: internal-host.local"

    def failing_wallet(*args, **kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(main_mod, "wallet_holdings", failing_wallet)

    response = client.post("/wallet", json={"address": VITALIK})

    assert response.status_code == 502
    assert secret not in response.text
    assert "internal-host" not in response.text
    assert "10.1.2.3" not in response.text
    assert response.json()["detail"] == (
        "Error querying on-chain wallet data at the requested RPC node."
    )
