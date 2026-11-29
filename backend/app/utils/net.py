"""URL checks for caller-supplied outbound addresses.

The API lets a caller name the RPC node it wants its wallet read from.  That is a
convenience, but an unchecked value turns the server into a proxy: it will POST
to anything it can reach, including loopback, link-local metadata services and
private networks.  The checks here are deliberately small and dependency-free so
they can be unit-tested without a live socket.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

__all__ = ["BlockedAddressError", "require_https_public_url"]


class BlockedAddressError(ValueError):
    """The URL is syntactically fine but points somewhere a caller must not reach."""


def _is_public_ip(candidate: str) -> bool:
    ip = ipaddress.ip_address(candidate)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def require_https_public_url(url: str) -> str:
    """Return the URL stripped of surrounding space if it is HTTPS to a public host.

    Raises BlockedAddressError for every other case: other schemes, missing host,
    embedded credentials, literal private/loopback/link-local addresses, and host
    names that resolve to any of those.  Resolution failures are treated as
    blocked rather than allowed, so a name that does not resolve cannot be used
    to defer the decision to connect time.
    """

    text = (url or "").strip()
    if not text:
        raise BlockedAddressError("URL is empty")

    parts = urlsplit(text)
    if parts.scheme.lower() != "https":
        raise BlockedAddressError("only https URLs are accepted")
    if not parts.hostname:
        raise BlockedAddressError("URL has no host")
    if parts.username or parts.password:
        raise BlockedAddressError("URL must not embed credentials")

    host = parts.hostname
    try:
        port = parts.port or 443
    except ValueError as exc:  # malformed port such as https://host:notaport/
        raise BlockedAddressError("URL has an invalid port") from exc

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        if not _is_public_ip(str(literal)):
            raise BlockedAddressError(f"address {literal} is not a public address")
        return text

    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise BlockedAddressError(f"host {host!r} does not resolve") from exc

    resolved = sorted({info[4][0] for info in infos})
    if not resolved:
        raise BlockedAddressError(f"host {host!r} does not resolve")
    for address in resolved:
        try:
            public = _is_public_ip(address.split("%", 1)[0])
        except ValueError as exc:
            raise BlockedAddressError(f"host {host!r} resolved to an unreadable address") from exc
        if not public:
            raise BlockedAddressError(f"host {host!r} resolves to non-public address {address}")

    return text
