"""Adzuna jobs API client: retries, timeouts, pagination, on-disk cache, and normalisation to `Posting`."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from scout.config import Settings
from scout.schemas import Posting, SearchResult

log = logging.getLogger(__name__)

BASE_URL = "https://api.adzuna.com/v1/api/jobs"
PAGE_SIZE = 50  # Adzuna's maximum results_per_page
CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache" / "adzuna"


class AdzunaError(RuntimeError):
    """A non-retryable API failure (bad credentials, bad request) or retries exhausted."""


class _Retryable(Exception):
    """429 / 5xx: worth retrying with backoff."""


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, (_Retryable, httpx.TimeoutException, httpx.TransportError))


class JobSearch(Protocol):
    def search_postings(
        self, *, country: str, what: str, where: str, max_days_old: int, max_results: int
    ) -> SearchResult: ...

    def count_postings(
        self, *, country: str, title: str, where: str, max_days_old: int, phrase: str | None = None
    ) -> tuple[int, list[str]]: ...


_TAGS = re.compile(r"<[^>]+>")


def clean_url(url: str | None) -> str | None:
    """Drop tracking parameters from a posting link. Adzuna puts our app id in `utm_source`, and links end up in
    briefs, checkpoints and the web UI, so the id must never travel with them."""
    if not url:
        return None
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(query)))


def parse_posting(raw: dict[str, Any], query: str) -> Posting | None:
    """Normalise one raw Adzuna result; returns None for records too broken to use."""
    try:
        if not raw.get("id") or not raw.get("title"):
            return None
        created = raw.get("created")
        return Posting(
            id=str(raw["id"]),
            title=html.unescape(_TAGS.sub("", str(raw["title"]))).strip(),
            company=(raw.get("company") or {}).get("display_name"),
            location=(raw.get("location") or {}).get("display_name"),
            area=list((raw.get("location") or {}).get("area") or []),
            created=datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
            salary_min=float(raw["salary_min"]) if raw.get("salary_min") is not None else None,
            salary_max=float(raw["salary_max"]) if raw.get("salary_max") is not None else None,
            salary_is_predicted=str(raw.get("salary_is_predicted", "0")) == "1",
            contract_time=raw.get("contract_time"),
            contract_type=raw.get("contract_type"),
            category=(raw.get("category") or {}).get("label"),
            description=html.unescape(_TAGS.sub(" ", str(raw.get("description") or ""))).strip(),
            url=clean_url(raw.get("redirect_url")),
            query=query,
        )
    except (ValueError, TypeError, AttributeError) as exc:
        log.warning("skipping malformed posting %s: %s", raw.get("id"), exc)
        return None


class AdzunaClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None, cache_dir: Path = CACHE_DIR):
        self.app_id = settings.adzuna_app_id.get_secret_value()
        self.app_key = settings.adzuna_app_key.get_secret_value()
        self.cache_dir = cache_dir
        self.cache_ttl_s = settings.adzuna_cache_ttl_hours * 3600
        self.http = http or httpx.Client(timeout=20)

    # ------------------------------------------------------------------ cache
    def _cache_path(self, country: str, page: int, params: dict[str, Any]) -> Path:
        key = json.dumps({"country": country, "page": page, **params}, sort_keys=True)  # no credentials in key
        return self.cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.json"

    def _cache_get(self, path: Path) -> dict[str, Any] | None:
        if self.cache_ttl_s <= 0 or not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self.cache_ttl_s:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _cache_put(self, path: Path, data: dict[str, Any]) -> None:
        if self.cache_ttl_s <= 0:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        except OSError as exc:  # a cache failure must never fail a run
            log.warning("cache write failed: %s", exc)

    # ------------------------------------------------------------------ HTTP
    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential_jitter(initial=1, max=20),
        reraise=True,
    )
    def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        resp = self.http.get(url, params={"app_id": self.app_id, "app_key": self.app_key, **params})
        if resp.status_code == 429 or resp.status_code >= 500:
            raise _Retryable(f"HTTP {resp.status_code}")
        if resp.status_code in (401, 403):
            raise AdzunaError("Adzuna rejected the credentials (check ADZUNA_APP_ID / ADZUNA_APP_KEY).")
        if resp.status_code >= 400:
            raise AdzunaError(f"Adzuna returned HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()
        except ValueError as exc:  # a 200 with an HTML error page instead of JSON
            raise AdzunaError(f"Adzuna returned a non-JSON response: {resp.text[:100]!r}") from exc

    def search_page(self, country: str, page: int, params: dict[str, Any]) -> dict[str, Any]:
        path = self._cache_path(country, page, params)
        if (cached := self._cache_get(path)) is not None:
            return cached
        try:
            data = self._get(f"{BASE_URL}/{country}/search/{page}", params)
        except (_Retryable, httpx.HTTPError) as exc:
            raise AdzunaError(f"Adzuna unavailable after retries ({type(exc).__name__}: {exc})") from exc
        self._cache_put(path, data)
        return data

    # ------------------------------------------------------------------ public
    def search_postings(
        self, *, country: str, what: str, where: str, max_days_old: int, max_results: int
    ) -> SearchResult:
        """Fetch up to `max_results` postings, page by page. Keeps partial results if a later page fails."""
        params: dict[str, Any] = {
            "what": what,
            "results_per_page": PAGE_SIZE,
            "max_days_old": max_days_old,
            "content-type": "application/json",
        }
        if where.strip():
            params["where"] = where.strip()

        result = SearchResult()
        page = 1
        while len(result.postings) < max_results:
            try:
                data = self.search_page(country, page, params)
            except AdzunaError as exc:
                result.error = str(exc)
                break
            result.pages = page
            result.total_available = data.get("count", result.total_available)
            raw = data.get("results") or []
            result.postings += [p for r in raw if (p := parse_posting(r, what)) is not None]
            if len(raw) < PAGE_SIZE:  # last page
                break
            page += 1
        result.postings = result.postings[:max_results]
        return result

    def count_postings(
        self, *, country: str, title: str, where: str, max_days_old: int, phrase: str | None = None
    ) -> tuple[int, list[str]]:
        """How many postings have `title`'s words in their title (and `phrase` in their FULL ad text, which
        Adzuna indexes even though it returns only 500-character snippets). Returns the API's count plus up
        to 20 matching posting ids as evidence. Raises AdzunaError."""
        params: dict[str, Any] = {"title_only": title, "results_per_page": 20, "max_days_old": max_days_old}
        if where.strip():
            params["where"] = where.strip()
        if phrase:
            # Exact phrase, not `what_and`: AND matches each word anywhere, so 'stakeholder management' counted
            # 41 of 63 ads (any 'management') against 9 as a phrase. Even single words differ (SQL: 32 as a
            # phrase, 50 with what_and; undocumented), so phrase counts are the strict lower bound we report.
            params["what_phrase"] = phrase
        data = self.search_page(country, 1, params)
        return int(data.get("count") or 0), [str(r["id"]) for r in data.get("results") or [] if r.get("id")]
