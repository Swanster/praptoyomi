from __future__ import annotations
import ipaddress
import socket
from typing import AsyncIterator
from urllib.parse import urlparse

import httpx
from app.errors import APIError


MAX_IMAGE_BYTES = 50 * 1024 * 1024


def _resolve_host(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return list({i[4][0] for i in infos})


def _is_blocked_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private or addr.is_loopback or addr.is_link_local
        or addr.is_multicast or addr.is_unspecified or addr.is_reserved
    )


def _validate(url: str, allowed_hosts: list[str]) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise APIError("bad_proxy_target", "only https is allowed", 400)
    host = parsed.hostname or ""
    if not host:
        raise APIError("bad_proxy_target", "missing host", 400)
    if host not in set(allowed_hosts):
        raise APIError("bad_proxy_target", f"host {host} not allowed", 400)
    for ip in _resolve_host(host):
        if _is_blocked_ip(ip):
            raise APIError(
                "bad_proxy_target", f"host {host} resolves to blocked ip {ip}", 400
            )
    return host, parsed.path or "/"


async def stream_image(
    url: str,
    referer: str | None,
    allowed_hosts: list[str],
    http: httpx.AsyncClient,
) -> AsyncIterator[bytes]:
    _validate(url, allowed_hosts)
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
        "Accept": "image/avif,image/webp,image/*;q=0.8,*/*;q=0.5",
    }
    if referer:
        ref = urlparse(referer)
        if ref.hostname and ref.hostname in set(allowed_hosts):
            headers["Referer"] = referer
    req = http.build_request("GET", url, headers=headers)
    resp = await http.send(req, follow_redirects=False, stream=True)
    try:
        if resp.status_code in (301, 302, 303, 307, 308):
            raise APIError("bad_proxy_target", "redirects are not allowed", 400)
        if resp.status_code >= 400:
            raise APIError("upstream_error", f"upstream returned {resp.status_code}", 502)
        cl = resp.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_IMAGE_BYTES:
            raise APIError("bad_proxy_target", "content too large", 400)
        received = 0
        async for chunk in resp.aiter_bytes():
            received += len(chunk)
            if received > MAX_IMAGE_BYTES:
                raise APIError("bad_proxy_target", "content too large", 400)
            yield chunk
    finally:
        await resp.aclose()
