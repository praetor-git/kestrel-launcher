"""Keyless game catalog search for Tier List Maker (franchises/series + genre & release year).

Combines Steam Store Search (games only, great for full franchises like "resident evil")
and GOG Catalog v1 (exact genre + release year filtering like "racing 2022" with vertical covers).
"""

from __future__ import annotations

import html
import re
import urllib.parse
from typing import Any

import requests

_UA = "KestrelLauncher/1.2 (+https://github.com/praetor-git/kestrel-launcher)"
_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": _UA})

_RE_YEAR = re.compile(r"\b(19[89]\d|20[0-3]\d)\b")
_RE_APPID = re.compile(r"/apps/(\d+)/")
_RE_NORM = re.compile(r"[^a-z0-9]+")

_NOISE_WORDS = (
    "soundtrack", " ost", "demo", "playtest", "prologue", "artbook",
    "dlc", "season pass", "expansion pass", "upgrade pack", "bundle",
    "wallpaper", "beta", "server tool", "benchmark", "sdk",
)

# (keywords, gog_slug, steam_tag_id)
_GENRE_MAP: list[tuple[tuple[str, ...], str, str | None]] = [
    (("racing", "race", "rally", "kart", "driving", "motorsport"), "racing", "699"),
    (("action",), "action", "19"),
    (("adventure",), "adventure", "21"),
    (("rpg", "role playing", "role-playing", "jrpg", "arpg"), "rpg", "122"),
    (("shooter", "fps", "tps"), "shooter", "1774"),
    (("horror", "survival horror"), "action", "1667"),
    (("simulation", "simulator", "sim"), "simulation", "599"),
    (("sports", "sport", "football", "soccer", "basketball"), "sports", "701"),
    (("strategy", "rts", "tbs", "tactics", "4x"), "strategy", "9"),
    (("platformer", "platform"), "action", "1625"),
    (("fighting", "fighter"), "action", "1743"),
    (("souls", "soulslike"), "rpg", "29482"),
    (("roguelike", "roguelite"), "action", "1716"),
    (("metroidvania",), "action", "1628"),
    (("stealth",), "action", "1687"),
    (("survival",), "adventure", "1662"),
    (("puzzle",), "adventure", "1664"),
    (("indie",), "adventure", "492"),
]


def _norm_title(s: str) -> str:
    return " ".join(_RE_NORM.sub(" ", (s or "").lower()).split())


def _is_noise(title: str) -> bool:
    low = (title or "").lower()
    return any(w in low for w in _NOISE_WORDS)


def _parse_query(raw: str, genre_override: str, year_override: str) -> tuple[str, str, str, str | None]:
    text = (raw or "").strip()
    year = (year_override or "").strip()
    if not year:
        m = _RE_YEAR.search(text)
        if m:
            year = m.group(1)
            text = _RE_YEAR.sub(" ", text, count=1)

    clean_low = text.lower().strip()
    gog_genre = (genre_override or "").strip().lower()
    steam_tag: str | None = None

    if gog_genre:
        for kws, gslug, stag in _GENRE_MAP:
            if gslug == gog_genre or gog_genre in kws:
                gog_genre = gslug
                steam_tag = stag
                break

    is_pure_genre = False
    if steam_tag is None:
        for kws, gslug, stag in _GENRE_MAP:
            if clean_low in kws:
                if not gog_genre:
                    gog_genre = gslug
                steam_tag = stag
                is_pure_genre = True
                break

    search_term = "" if is_pure_genre else " ".join(text.split())
    return search_term, gog_genre, year, steam_tag


def _fetch_gog(gog_genre: str, term: str, year: str, limit: int = 36) -> list[dict[str, Any]]:
    params = [
        f"limit={min(limit, 40)}",
        "productType=in:game",
        "order=desc:bestselling",
    ]
    if gog_genre:
        params.append(f"genres=in:{urllib.parse.quote(gog_genre)}")
    if term:
        params.append(f"query={urllib.parse.quote(term)}")
    if year and len(year) == 4 and year.isdigit():
        params.append(f"releaseDate=between:{year}-01-01,{year}-12-31")
    url = f"https://catalog.gog.com/v1/catalog?{'&'.join(params)}"
    out: list[dict[str, Any]] = []
    try:
        r = _SESSION.get(url, timeout=10)
        if r.ok:
            for p in r.json().get("products") or []:
                title = str(p.get("title") or "").strip()
                if not title or _is_noise(title):
                    continue
                cov = str(p.get("coverVertical") or p.get("coverHorizontal") or "")
                if not cov:
                    continue
                fb = str(p.get("coverHorizontal") or "")
                rd = str(p.get("releaseDate") or "")
                ym = _RE_YEAR.search(rd)
                out.append({
                    "id": f"gog:{p.get('id', '')}",
                    "title": title,
                    "year": ym.group(1) if ym else "",
                    "source": "GOG",
                    "image_url": cov,
                    "fallback_url": fb,
                })
    except Exception:
        pass
    return out


def _fetch_steam_search(term: str, steam_tag: str | None, count: int = 32) -> list[dict[str, Any]]:
    url = f"https://store.steampowered.com/search/results/?category1=998&count={min(count, 40)}&os=win&json=1"
    if term:
        url += f"&term={urllib.parse.quote(term)}"
    if steam_tag:
        url += f"&tags={urllib.parse.quote(steam_tag)}"
    out: list[dict[str, Any]] = []
    try:
        r = _SESSION.get(url, timeout=10)
        if r.ok:
            for it in r.json().get("items") or []:
                title = html.unescape(str(it.get("name") or "").strip())
                if not title or _is_noise(title):
                    continue
                logo = str(it.get("logo") or "")
                m = _RE_APPID.search(logo)
                if not m:
                    continue
                appid = m.group(1)
                out.append({
                    "id": f"steam:{appid}",
                    "title": title,
                    "year": "",
                    "source": "Steam",
                    "image_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
                    "fallback_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
                })
    except Exception:
        pass
    return out


def search_ranking_catalog(query: str = "", genre: str = "", year: str = "") -> dict[str, Any]:
    term, gog_genre, parsed_year, steam_tag = _parse_query(query, genre, year)
    if not term and not gog_genre and not parsed_year:
        return {
            "ok": False,
            "error": "Enter a game series, genre, or year (e.g. 'resident evil' or 'racing 2022').",
            "items": [],
        }

    combined: list[dict[str, Any]] = []
    seen: set[str] = set()

    def push_unique(item: dict[str, Any]) -> None:
        k = _norm_title(item.get("title", ""))
        if not k or k in seen:
            return
        seen.add(k)
        combined.append(item)

    has_year = bool(parsed_year)
    has_genre = bool(gog_genre or steam_tag)

    if has_year and has_genre:
        gog_items = _fetch_gog(gog_genre, term, parsed_year, 36)
        for it in gog_items:
            push_unique(it)
        if not gog_items:
            st_term = f"{term} {parsed_year}".strip() if term else ""
            for it in _fetch_steam_search(st_term, steam_tag, 20):
                push_unique(it)
    elif term:
        for it in _fetch_steam_search(term, steam_tag, 32):
            push_unique(it)
        for it in _fetch_gog(gog_genre, term, parsed_year, 16):
            push_unique(it)
    else:
        for it in _fetch_gog(gog_genre, "", parsed_year, 24):
            push_unique(it)
        if not has_year:
            for it in _fetch_steam_search("", steam_tag, 24):
                push_unique(it)

    combined = combined[:40]
    return {
        "ok": True,
        "parsed": {"term": term, "genre": gog_genre, "year": parsed_year},
        "count": len(combined),
        "items": combined,
    }
