from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx
import trafilatura

from superwiki_core.infrastructure.parsers import ParsedFieldCandidate, ParsedProductCandidate

MAX_WEB_BYTES = 5 * 1024 * 1024  # 5 MiB


class UnsafeUrlError(ValueError):
    """Raised when an external URL fails SSRF validation."""


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_url(url: str) -> str:
    """Validate URL scheme and block private/loopback/link-local SSRF targets."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError(f"Unsupported URL scheme: '{parsed.scheme}'. Only http/https allowed.")
    if not parsed.hostname:
        raise UnsafeUrlError("URL must contain a valid hostname.")

    host = parsed.hostname
    try:
        # Direct IP literal check
        if _is_forbidden_ip(host):
            raise UnsafeUrlError(f"Blocked private or reserved IP target: {host}")
    except ValueError:
        # Hostname -> resolve all A/AAAA records and block any private IP
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeUrlError(f"Failed to resolve host '{host}': {exc}") from exc
        for info in infos:
            resolved_ip = info[4][0]
            if _is_forbidden_ip(resolved_ip):
                raise UnsafeUrlError(f"Host '{host}' resolved to forbidden IP: {resolved_ip}")

    return url.strip()


async def fetch_and_parse_webpage(url: str, timeout_seconds: float = 15.0) -> list[ParsedProductCandidate]:
    safe_url = validate_external_url(url)
    async with httpx.AsyncClient(follow_redirects=False, timeout=timeout_seconds) as client:
        current_url = safe_url
        response: httpx.Response | None = None
        for _ in range(4):
            resp = await client.get(current_url)
            if resp.is_redirect and "location" in resp.headers:
                next_url = str(resp.url.join(resp.headers["location"]))
                current_url = validate_external_url(next_url)
                continue
            response = resp
            break

        if response is None:
            raise UnsafeUrlError("Too many redirects while fetching external URL.")
        response.raise_for_status()
        if len(response.content) > MAX_WEB_BYTES:
            raise UnsafeUrlError(f"Webpage exceeds max allowed size ({MAX_WEB_BYTES} bytes).")

    extracted = trafilatura.extract(response.text) or ""
    if not extracted.strip():
        return []

    first_line = next((ln.strip() for ln in extracted.splitlines() if ln.strip()), current_url)
    return [
        ParsedProductCandidate(
            display_name=first_line[:120],
            fields=[
                ParsedFieldCandidate(
                    field_key="product_description",
                    value=extracted.strip(),
                    confidence=0.75,
                    source_locator={"type": "webpage", "url": current_url},
                )
            ],
            source_locator={"type": "webpage", "url": current_url},
            confidence=0.75,
        )
    ]
