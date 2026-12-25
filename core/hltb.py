"""HowLongToBeat / completion time estimates helper.

Note: howlongtobeat.com protects automated HTTP requests with a Fastly browser check
(/_fs-ch-*). We intentionally do NOT bypass anti-bot challenges; instead we provide
a direct browser search URL alongside cached/manual completion-time tracking.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from .storage import DATA_DIR

_HLTB_CACHE_FILE = DATA_DIR / "hltb_cache.json"


def _read_cache() -> dict[str, Any]:
    if not _HLTB_CACHE_FILE.is_file():
        return {}
    try:
        d = json.loads(_HLTB_CACHE_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _norm_key(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(title or "").lower()).split())


def hltb_search_url(title: str) -> str:
    return f"https://howlongtobeat.com/?q={quote(str(title or '').strip())}"


def fetch_hltb_estimate(title: str, force_refresh: bool = False) -> dict[str, Any]:
    """Return cached entry if available, or honest browser-lookup info (no anti-bot bypass)."""
    clean_title = str(title or "").strip()
    if not clean_title:
        return {"ok": False, "error": "Empty game title."}
    url = hltb_search_url(clean_title)
    key = _norm_key(clean_title)
    if not force_refresh:
        cached = _read_cache().get(key)
        if cached and cached.get("ok"):
            return {**cached, "search_url": url}
    return {
        "ok": False,
        "blocked_by_site": True,
        "search_url": url,
        "error": (
            "HowLongToBeat protects automated requests with a browser check. "
            "Use 'Search on HLTB' to check it in your browser, then save the hours manually."
        ),
    }
