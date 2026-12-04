"""
HTTP helpers: one session with the project User-Agent, the city's missing
intermediate certificate, and retries with backoff.

Every module that talks to the city goes through ``request()`` here.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import certifi
import requests

from . import config
from .logging_setup import get_logger

log = get_logger(__name__)
_session: requests.Session | None = None


def ca_bundle() -> str:
    """A CA bundle = the usual trust store + the city's missing intermediate.

    The base store is ``REQUESTS_CA_BUNDLE`` / ``SSL_CERT_FILE`` when set (so a
    corporate or sandbox proxy keeps working), else certifi's.
    """
    base = Path(
        os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE") or certifi.where()
    )
    out = config.REPO_ROOT / ".cache" / "ca-bundle.pem"
    out.parent.mkdir(parents=True, exist_ok=True)
    text = base.read_text() + "\n" + config.CITY_INTERMEDIATE_CERT.read_text()
    if not out.exists() or out.read_text() != text:
        out.write_text(text)
    return str(out)


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = config.HTTP_USER_AGENT
    return _session


def request(method: str, url: str, **kwargs) -> requests.Response:
    """GET/POST with retries on network errors, 429 and 5xx (backoff 2, 4, 8 … s).
    Other 4xx responses raise at once."""
    kwargs.setdefault("timeout", config.HTTP_TIMEOUT)
    # Per request, not on the session: requests lets REQUESTS_CA_BUNDLE override
    # a session-level ``verify``, which would drop the city's intermediate.
    kwargs.setdefault("verify", ca_bundle())
    for attempt in range(1, config.HTTP_RETRY_ATTEMPTS + 1):
        try:
            r = session().request(method, url, **kwargs)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status is not None and 400 <= status < 500 and status != 429:
                raise
            if attempt == config.HTTP_RETRY_ATTEMPTS:
                raise
            wait = 2**attempt
            log.warning("http retry", url=url, attempt=attempt, wait=wait, error=str(exc))
            time.sleep(wait)
    raise AssertionError("unreachable")
