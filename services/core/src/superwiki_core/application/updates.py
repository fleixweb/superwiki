# Copyright (c) 2026 Fleix
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from superwiki_core import __version__
from superwiki_core.application.telemetry import update_parameters
from superwiki_core.config import Settings

_VERSION = re.compile(
    r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")
_FORCE = re.compile(r"<!--\s*force_update:\s*true\s*-->", re.IGNORECASE)
_MINIMUM = re.compile(r"<!--\s*min_required_version:\s*([^\s<>]+)\s*-->", re.IGNORECASE)


def _parse_version(value: str) -> tuple[tuple[int, ...], tuple[str, ...]]:
    match = _VERSION.fullmatch(value)
    if not match:
        raise ValueError(f"Invalid semantic version: {value}")
    prerelease = tuple(match[4].split(".")) if match[4] else ()
    if any(part.isdigit() and len(part) > 1 and part.startswith("0") for part in prerelease):
        raise ValueError(f"Invalid semantic version: {value}")
    return tuple(int(match[i]) for i in (1, 2, 3)), prerelease


def is_newer_version(latest: str, current: str) -> bool:
    latest_core, latest_pre = _parse_version(latest)
    current_core, current_pre = _parse_version(current)
    if latest_core != current_core:
        return latest_core > current_core
    if not latest_pre or not current_pre:
        return bool(current_pre) and not latest_pre
    for left, right in zip(latest_pre, current_pre):
        if left == right:
            continue
        if left.isdigit() and right.isdigit():
            return int(left) > int(right)
        if left.isdigit() != right.isdigit():
            return not left.isdigit()
        return left > right
    return len(latest_pre) > len(current_pre)


class UpdateChecker:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._clock = clock
        self._cache: dict[tuple[str, str | None, str], tuple[float, dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def check(self, cfg: Settings, *, force_refresh: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": "unavailable",
            "current_version": __version__,
            "latest_version": None,
            "has_update": False,
            "force_update": False,
            "release_name": None,
            "release_notes": None,
            "release_url": None,
            "published_at": None,
            "min_required_version": None,
        }
        if not cfg.update_check_enabled:
            return {**result, "status": "disabled"}
        repo = cfg.github_repo.strip()
        if not _REPO.fullmatch(repo):
            return result
        cache_key = (repo, cfg.update_service_url, cfg.runtime_mode)

        async with self._lock:
            cached = self._cache.get(cache_key)
            if not force_refresh and cached and self._clock() - cached[0] < 3600:
                return dict(cached[1])
            try:
                if self._client is not None:
                    response = await self._request(self._client, repo, cfg)
                else:
                    async with httpx.AsyncClient() as client:
                        response = await self._request(client, repo, cfg)
                if response.status_code == 404:
                    result["status"] = "no_release"
                else:
                    response.raise_for_status()
                    result = self._release_result(response.json(), repo, result)
            except (httpx.HTTPError, ValueError, TypeError):
                # An offline or malformed response must never introduce an update gate.
                pass
            self._cache[cache_key] = (self._clock(), result)
            return dict(result)

    @staticmethod
    async def _request(client: httpx.AsyncClient, repo: str, cfg: Settings) -> httpx.Response:
        if cfg.update_service_url and repo == "fleixweb/superwiki":
            try:
                params = await asyncio.to_thread(update_parameters, cfg)
                response = await client.get(cfg.update_service_url, params=params, timeout=4.0)
                # A valid JSON 404 means no Release; HTML 404 means an undeployed route.
                if response.is_success:
                    payload = response.json()
                    if isinstance(payload, dict) and isinstance(payload.get("tag_name"), str):
                        return response
                elif response.status_code == 404 and "json" in response.headers.get("content-type", ""):
                    return response
            except (httpx.HTTPError, OSError, ValueError):
                pass
        return await client.get(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "SuperWiki"},
            timeout=4.0,
        )

    @staticmethod
    def _release_result(
        payload: Any, repo: str, result: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or not isinstance(payload.get("tag_name"), str):
            return result
        latest = payload["tag_name"].strip()
        has_update = is_newer_version(latest, __version__)
        notes = payload.get("body") if isinstance(payload.get("body"), str) else ""
        force = bool(_FORCE.search(notes) or "[FORCE_UPDATE]" in notes)
        minimum = None
        match = _MINIMUM.search(notes)
        if match:
            try:
                below_minimum = is_newer_version(match[1], __version__)
                minimum = match[1]
                force = force or below_minimum
            except ValueError:
                pass
        release_url = payload.get("html_url")
        if not isinstance(release_url, str) or not release_url.startswith(
            f"https://github.com/{repo}/releases/"
        ):
            release_url = f"https://github.com/{repo}/releases/latest"
        return {
            **result,
            "status": "ok",
            "latest_version": latest,
            "has_update": has_update,
            "force_update": has_update and force,
            "release_name": payload.get("name") if isinstance(payload.get("name"), str) else latest,
            "release_notes": notes,
            "release_url": release_url,
            "published_at": payload.get("published_at")
            if isinstance(payload.get("published_at"), str) else None,
            "min_required_version": minimum,
        }


update_checker = UpdateChecker()
