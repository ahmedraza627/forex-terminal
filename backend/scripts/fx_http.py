"""Resilient HTTP helpers with browser headers, timeouts and retries."""

from __future__ import annotations

import time
from typing import Any

import requests

import fx_config as cfg


class FetchError(RuntimeError):
    """Raised when a remote source cannot be retrieved after retries."""


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": cfg.USER_AGENT,
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
        }
    )
    return session


def get(
    url: str,
    session: requests.Session | None = None,
    *,
    timeout: int | None = None,
    retries: int | None = None,
    headers: dict[str, str] | None = None,
) -> requests.Response:
    """GET a URL with retries; raises FetchError on total failure."""
    session = session or build_session()
    timeout = timeout or cfg.HTTP_TIMEOUT
    retries = retries or cfg.HTTP_RETRIES
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout, headers=headers)
            if response.status_code == 200:
                return response
            last_error = FetchError(f"HTTP {response.status_code} for {url}")
            if response.status_code in (401, 403, 404):
                # No point retrying an authorisation/route failure.
                break
        except requests.RequestException as exc:  # network/timeout
            last_error = exc
        if attempt < retries:
            time.sleep(min(2 ** (attempt - 1), 5))

    raise FetchError(str(last_error) if last_error else f"failed to fetch {url}")


def get_json(url: str, session: requests.Session | None = None, **kwargs: Any) -> Any:
    response = get(url, session, **kwargs)
    try:
        return response.json()
    except ValueError as exc:
        raise FetchError(f"invalid JSON from {url}: {exc}") from exc


def get_text(url: str, session: requests.Session | None = None, **kwargs: Any) -> str:
    response = get(url, session, **kwargs)
    response.encoding = response.encoding or "utf-8"
    return response.text


def get_bytes(url: str, session: requests.Session | None = None, **kwargs: Any) -> bytes:
    return get(url, session, **kwargs).content
