"""Automatic online game genre & metadata fetcher (Steam Store API + GOG fallback) for auto-sorting folders."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AntigravityLauncher/2.4",
    "Accept": "application/json",
}

# Normalize noisy store genres into clean sidebar folder names
GENRE_NORMALIZE: dict[str, str] = {
    "action": "Action",
    "adventure": "Adventure",
    "rpg": "RPG",
    "role-playing": "RPG",
    "role playing": "RPG",
    "role-playing game": "RPG",
    "role playing game": "RPG",
    "action rpg": "RPG",
    "action-adventure": "Action",
    "strategy": "Strategy",
    "simulation": "Simulation",
    "racing": "Racing",
    "sports": "Sports",
    "indie": "Indie",
    "casual": "Casual",
    "puzzle": "Puzzle",
    "horror": "Horror",
    "survival": "Survival",
    "shooter": "Shooter",
    "fps": "Shooter",
    "first-person shooter": "Shooter",
    "third-person shooter": "Shooter",
    "sci-fi": "Sci-Fi",
    "platformer": "Platformer",
    "fighting": "Fighting",
    "stealth": "Stealth",
    "roguelike": "Roguelike",
    "open world": "Open World",
    "souls-like": "Soulslike",
    "free to play": "",
    "free-to-play": "",
    "early access": "",
    "utilities": "",
    "violent": "",
    "gore": "",
    "nudity": "",
    "sexual content": "",
}


def _clean_genres(raw_list: list[str], max_genres: int = 3) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for g in raw_list:
        raw = str(g or "").strip()
        if not raw:
            continue
        low = raw.lower()
        mapped = GENRE_NORMALIZE.get(low, raw.title() if len(raw) > 3 else raw.upper())
        if not mapped or mapped.lower() in seen:
            continue
        seen.add(mapped.lower())
        out.append(mapped)
        if len(out) >= max_genres:
            break
    return out


def _steam_appdetails(appid: str) -> dict[str, Any] | None:
    if not appid or not str(appid).isdigit():
        return None
    try:
        r = requests.get(
            f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english",
            headers=HEADERS,
            timeout=8,
        )
        if r.status_code != 200:
            return None
        payload = r.json().get(str(appid), {})
        if not payload.get("success"):
            return None
        data = payload.get("data", {})
        genres = _clean_genres([g.get("description", "") for g in data.get("genres", [])])
        # Promote notable category tags like Horror/Roguelike if present in short description
        desc = str(data.get("short_description", "") or "")
        year = ""
        rd = data.get("release_date", {}).get("date", "")
        m = re.search(r"\b(19|20)\d{2}\b", str(rd))
        if m:
            year = m.group(0)
        return {
            "ok": True,
            "source": "Steam",
            "steam_appid": str(appid),
            "genres": genres,
            "developer": ", ".join(data.get("developers", [])[:2]),
            "release_year": year,
            "short_description": re.sub(r"<[^>]+>", "", desc)[:260],
        }
    except Exception:
        return None


def _steam_search_appid(title: str) -> str:
    try:
        url = f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote(title)}&l=english&cc=US"
        r = requests.get(url, headers=HEADERS, timeout=7)
        if r.status_code != 200:
            return ""
        items = r.json().get("items", [])
        if items:
            return str(items[0].get("id", ""))
    except Exception:
        pass
    return ""


def _gog_lookup(title: str) -> dict[str, Any] | None:
    try:
        url = f"https://embed.gog.com/games/ajax/filtered?mediaType=game&search={urllib.parse.quote(title)}"
        r = requests.get(url, headers=HEADERS, timeout=7)
        if r.status_code != 200:
            return None
        prods = r.json().get("products", [])
        if not prods:
            return None
        p = prods[0]
        raw_genres: list[str] = []
        cat = p.get("category")
        if isinstance(cat, str) and cat:
            raw_genres.append(cat)
        for g in p.get("genres", []) or []:
            if isinstance(g, str):
                raw_genres.append(g)
            elif isinstance(g, dict) and g.get("name"):
                raw_genres.append(g["name"])
        genres = _clean_genres(raw_genres)
        if not genres:
            return None
        return {
            "ok": True,
            "source": "GOG",
            "steam_appid": "",
            "genres": genres,
            "developer": str(p.get("developer") or ""),
            "release_year": "",
            "short_description": "",
        }
    except Exception:
        return None


def fetch_game_genres(game: dict[str, Any]) -> dict[str, Any]:
    """Fetch normalized genres & lightweight metadata for a game from Steam Store or GOG."""
    appid = str(game.get("steam_appid", "") or "").strip()
    title = str(game.get("title", "") or "").strip()

    if appid.isdigit():
        res = _steam_appdetails(appid)
        if res and res.get("genres"):
            return res

    if title:
        found_id = _steam_search_appid(title)
        if found_id:
            res = _steam_appdetails(found_id)
            if res and res.get("genres"):
                return res
        gog = _gog_lookup(title)
        if gog and gog.get("genres"):
            return gog

    return {"ok": False, "genres": [], "source": "", "error": "Could not fetch genre metadata online."}
