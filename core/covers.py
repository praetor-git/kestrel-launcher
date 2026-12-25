"""Multi-source cover art fetcher (Steam Store, Epic Games Store, GOG, optional SteamGridDB, Wikipedia fallback) + dominant color extraction."""

from __future__ import annotations

import colorsys
import io
import mimetypes
import re
import shutil
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

from .storage import COVERS_DIR

HEADERS = {
    "User-Agent": "KestrelLauncher/1.2 (+https://github.com/praetor-git/kestrel-launcher)",
    "Accept": "application/json,image/*,*/*;q=0.8",
}


def _norm_match_text(s: str) -> str:
    low = str(s or "").lower()
    low = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", low)
    return " ".join(low.split())


def _title_match_score(query: str, candidate: str) -> float:
    """Return 0..1 similarity score so bogus DLC matches (e.g. Beat Saber tracks) are rejected."""
    qn = _norm_match_text(query)
    cn = _norm_match_text(candidate)
    if not qn or not cn:
        return 0.0
    if qn == cn:
        return 1.0
    qtoks = set(qn.split())
    ctoks = set(cn.split())
    if not qtoks or not ctoks:
        return 0.0
    inter = len(qtoks & ctoks)
    # Require high query coverage and penalize huge unrelated extras (like "Beat Saber - ... - Artist - Song")
    cov = inter / len(qtoks)
    jacc = inter / len(qtoks | ctoks)
    penalty = 0.0
    if any(w in ctoks for w in ("soundtrack", "ost", "demo", "dlc", "pack", "upgrade", "wallpaper", "artbook", "mixtape")) and not any(w in qtoks for w in ("soundtrack", "ost", "demo", "dlc", "pack", "upgrade")):
        penalty = 0.28
    return max(0.0, round(cov * 0.6 + jacc * 0.4 - penalty, 3))


def _steam_appdetails_images(appid: str) -> dict[str, str]:
    """Fetch live hashed image URLs from Steam appdetails (fixes newer games whose legacy URLs 404)."""
    if not str(appid).isdigit():
        return {}
    try:
        r = requests.get(
            f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english&cc=US",
            headers=HEADERS,
            timeout=7,
        )
        if r.status_code != 200:
            return {}
        block = (r.json() or {}).get(str(appid)) or {}
        if not block.get("success"):
            return {}
        data = block.get("data") or {}
        return {
            "header_url": str(data.get("header_image") or ""),
            "hero_url": str(data.get("background_raw") or data.get("background") or ""),
        }
    except Exception:
        return {}


def _game_cover_dir(game_id: str) -> Path:
    d = COVERS_DIR / game_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def extract_accent_color(image_path: str | Path) -> str:
    """Extract a vibrant, UI-friendly dominant accent color from a cover/hero image."""
    try:
        with Image.open(image_path) as img:
            img = img.convert("RGB").resize((64, 64))
            pixels = list(img.getdata())
        best_hex = "#58a6ff"
        best_score = -1.0
        # Bucket hues roughly to pick the dominant vibrant color
        buckets: dict[int, list[tuple[int, int, int, float]]] = {}
        for r, g, b in pixels:
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            if v < 0.22 or v > 0.96 or s < 0.22:
                continue
            bidx = int(h * 18) % 18
            buckets.setdefault(bidx, []).append((r, g, b, s * v))
        if not buckets:
            # Fallback to average lifted color
            avg_r = sum(p[0] for p in pixels) // max(1, len(pixels))
            avg_g = sum(p[1] for p in pixels) // max(1, len(pixels))
            avg_b = sum(p[2] for p in pixels) // max(1, len(pixels))
            h, s, v = colorsys.rgb_to_hsv(avg_r / 255.0, avg_g / 255.0, avg_b / 255.0)
            r, g, b = colorsys.hsv_to_rgb(h, max(0.35, s), max(0.65, min(0.88, v)))
            return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
        for _bidx, vals in buckets.items():
            score = sum(x[3] for x in vals)
            if score > best_score:
                best_score = score
                ar = sum(x[0] for x in vals) / len(vals)
                ag = sum(x[1] for x in vals) / len(vals)
                ab = sum(x[2] for x in vals) / len(vals)
                h, s, v = colorsys.rgb_to_hsv(ar / 255.0, ag / 255.0, ab / 255.0)
                s = max(0.45, min(0.82, s))
                v = max(0.68, min(0.92, v))
                r, g, b = colorsys.hsv_to_rgb(h, s, v)
                best_hex = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
        return best_hex
    except Exception:
        return "#58a6ff"


def generate_fallback_poster(game_id: str, title: str) -> tuple[str, str]:
    """Generate a sleek typographic poster PNG when offline or no remote art is found."""
    gdir = _game_cover_dir(game_id)
    out_path = gdir / "cover_generated.png"
    w, h = 600, 900

    # Deterministic harmonious hue from title
    seed = sum(ord(c) * (i + 1) for i, c in enumerate(title)) % 360
    hue1 = seed / 360.0
    hue2 = ((seed + 42) % 360) / 360.0
    c1 = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(hue1, 0.58, 0.24))
    c2 = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(hue2, 0.65, 0.08))
    accent = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(hue1, 0.65, 0.85))

    img = Image.new("RGB", (w, h), c2)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Subtle geometric rings
    cx, cy = w // 2, h // 2 - 60
    for rad, alpha in [(230, 1), (170, 1), (110, 1)]:
        tint = tuple(min(255, int(c1[i] * 0.65 + accent[i] * 0.35)) for i in range(3))
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=tint, width=2)

    # Bottom accent bar
    draw.rectangle((48, h - 130, 130, h - 124), fill=accent)

    try:
        font_big = ImageFont.truetype("segoeuib.ttf", 120)
        font_title = ImageFont.truetype("segoeuib.ttf", 44)
    except Exception:
        font_big = ImageFont.load_default()
        font_title = ImageFont.load_default()

    words = [wd for wd in re.split(r"\s+", title.strip()) if wd]
    initials = "".join(wd[0].upper() for wd in words[:2]) or "G"
    bb = draw.textbbox((0, 0), initials, font=font_big)
    draw.text((cx - (bb[2] - bb[0]) // 2, cy - (bb[3] - bb[1]) // 2 - 12), initials, font=font_big, fill=(240, 244, 255))

    # Word-wrap title near bottom
    lines: list[str] = []
    cur = ""
    for wd in words:
        test = (cur + " " + wd).strip()
        if len(test) > 18 and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = test
    if cur:
        lines.append(cur)
    y_txt = h - 108 - (len(lines) - 1) * 48
    for ln in lines[-3:]:
        draw.text((48, y_txt), ln, font=font_title, fill=(245, 247, 252))
        y_txt += 50

    img.save(out_path, "PNG")
    hex_acc = f"#{accent[0]:02x}{accent[1]:02x}{accent[2]:02x}"
    return str(out_path), hex_acc


def _download_image(url: str, dest_stem: Path, timeout: float = 8.0) -> str:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, stream=True)
        if resp.status_code != 200:
            return ""
        ctype = resp.headers.get("Content-Type", "").lower()
        if "text/html" in ctype:
            return ""
        data = resp.content
        if len(data) < 2048:
            return ""
        # Validate with Pillow
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "JPEG").lower()
            ext = ".png" if fmt == "png" else (".webp" if fmt == "webp" else ".jpg")
            out = dest_stem.with_suffix(ext)
            out.write_bytes(data)
            return str(out)
    except Exception:
        return ""


def search_steam_candidates(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Search Steam Store public API (no API key needed)."""
    try:
        url = f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote(query)}&l=english&cc=US"
        resp = requests.get(url, headers=HEADERS, timeout=7)
        if resp.status_code != 200:
            return []
        data = resp.json()
        results: list[dict[str, Any]] = []
        for item in data.get("items", [])[:limit]:
            appid = str(item.get("id", ""))
            if not appid:
                continue
            results.append({
                "source": "Steam",
                "id": appid,
                "name": item.get("name", query),
                "cover_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900_2x.jpg",
                "cover_fallback": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
                "header_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
                "hero_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_hero.jpg",
                "logo_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/logo.png",
            })
        return results
    except Exception:
        return []


def search_gog_candidates(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Search GOG public catalog API (great fallback for DRM-free games!)."""
    try:
        url = f"https://embed.gog.com/games/ajax/filtered?mediaType=game&search={urllib.parse.quote(query)}"
        resp = requests.get(url, headers=HEADERS, timeout=7)
        if resp.status_code != 200:
            return []
        data = resp.json()
        results: list[dict[str, Any]] = []
        for prod in data.get("products", [])[:limit]:
            img = prod.get("image") or ""
            if img.startswith("//"):
                img = "https:" + img
            if not img:
                continue
            results.append({
                "source": "GOG",
                "id": str(prod.get("id", "")),
                "name": prod.get("title", query),
                "cover_url": f"{img}_glx_vertical_cover.webp",
                "cover_fallback": f"{img}_product_card_v2_mobile_slider_639.jpg",
                "header_url": f"{img}_ggvgm_2x.jpg",
                "hero_url": f"{img}_bg_crop_1920x655.jpg",
                "logo_url": "",
            })
        return results
    except Exception:
        return []


def search_steamgriddb_candidates(query: str, api_key: str, limit: int = 6) -> list[dict[str, Any]]:
    """Optional SteamGridDB search when user supplies an API key in Settings."""
    if not api_key:
        return []
    try:
        hdr = {**HEADERS, "Authorization": f"Bearer {api_key.strip()}"}
        sr = requests.get(
            f"https://www.steamgriddb.com/api/v2/search/autocomplete/{urllib.parse.quote(query)}",
            headers=hdr,
            timeout=7,
        )
        if sr.status_code != 200:
            return []
        games = sr.json().get("data", [])[:3]
        results: list[dict[str, Any]] = []
        for g in games:
            gid = g.get("id")
            if not gid:
                continue
            gr = requests.get(
                f"https://www.steamgriddb.com/api/v2/grids/game/{gid}?dimensions=600x900&styles=alternate,no_logo,material,white_logo",
                headers=hdr,
                timeout=7,
            )
            hr = requests.get(
                f"https://www.steamgriddb.com/api/v2/heroes/game/{gid}",
                headers=hdr,
                timeout=7,
            )
            grids = gr.json().get("data", []) if gr.status_code == 200 else []
            heroes = hr.json().get("data", []) if hr.status_code == 200 else []
            hero_url = heroes[0]["url"] if heroes else ""
            for gd in grids[: max(1, limit // len(games))]:
                results.append({
                    "source": "SteamGridDB",
                    "id": str(gid),
                    "name": g.get("name", query),
                    "cover_url": gd["url"],
                    "cover_fallback": gd.get("thumb", ""),
                    "header_url": hero_url or gd.get("thumb", ""),
                    "hero_url": hero_url,
                    "logo_url": "",
                })
        return results[:limit]
    except Exception:
        return []


def search_epic_candidates(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search Epic Games Store public catalog (returns 1200x1600 vertical covers for Alan Wake 2 & exclusives)."""
    try:
        resp = requests.post(
            "https://store.epicgames.com/graphql",
            headers={**HEADERS, "Content-Type": "application/json"},
            json={
                "query": (
                    'query($q: String!, $c: Int!) { Catalog { searchStore('
                    'allowCountries: "US", category: "games/edition/base", count: $c, keywords: $q'
                    ') { elements { id title keyImages { type url } } } } }'
                ),
                "variables": {"q": query, "c": limit},
            },
            timeout=8,
        )
        if resp.status_code != 200:
            return []
        elements = (
            ((resp.json() or {}).get("data") or {})
            .get("Catalog", {})
            .get("searchStore", {})
            .get("elements", [])
        )
        results: list[dict[str, Any]] = []
        for el in elements:
            imgs = {im.get("type"): im.get("url") for im in (el.get("keyImages") or []) if isinstance(im, dict) and im.get("url")}
            tall = imgs.get("DieselStoreFrontTall") or imgs.get("OfferImageTall") or imgs.get("Thumbnail") or ""
            wide = imgs.get("DieselStoreFrontWide") or imgs.get("OfferImageWide") or ""
            if not (tall or wide):
                continue
            results.append({
                "source": "Epic",
                "id": str(el.get("id") or ""),
                "name": str(el.get("title") or query),
                "cover_url": tall or wide,
                "cover_fallback": imgs.get("OfferImageTall") or wide,
                "header_url": wide or tall,
                "hero_url": wide,
                "logo_url": "",
            })
        return results
    except Exception:
        return []


def search_wikipedia_candidates(query: str) -> list[dict[str, Any]]:
    """Last-resort official box/key art via Wikipedia REST summary (proper Kestrel UA required)."""
    candidates_titles = [query.strip(), query.strip().replace(":", "")]
    seen: set[str] = set()
    for qt in candidates_titles:
        slug = qt.replace(" ", "_")
        if not slug or slug in seen:
            continue
        seen.add(slug)
        try:
            r = requests.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(slug)}",
                headers=HEADERS,
                timeout=7,
            )
            if r.status_code != 200:
                continue
            d = r.json() or {}
            orig = (d.get("originalimage") or {}).get("source") or ""
            thumb = (d.get("thumbnail") or {}).get("source") or ""
            if orig or thumb:
                return [{
                    "source": "Wikipedia",
                    "id": str(d.get("pageid") or ""),
                    "name": str(d.get("title") or query),
                    "cover_url": orig or thumb,
                    "cover_fallback": thumb,
                    "header_url": thumb or orig,
                    "hero_url": "",
                    "logo_url": "",
                }]
        except Exception:
            continue
    return []


def search_cover_candidates(query: str, steamgriddb_api_key: str = "") -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    if steamgriddb_api_key:
        candidates.extend(search_steamgriddb_candidates(query, steamgriddb_api_key, limit=6))
    candidates.extend(search_steam_candidates(query, limit=6))
    candidates.extend(search_epic_candidates(query, limit=4))
    candidates.extend(search_gog_candidates(query, limit=4))
    if not any(_title_match_score(query, c.get("name", "")) >= 0.72 for c in candidates):
        candidates.extend(search_wikipedia_candidates(query))
    return candidates


def apply_cover_candidate(game_id: str, candidate: dict[str, Any]) -> dict[str, Any]:
    """Download cover, hero, and optional logo from a candidate dict into data/covers/<game_id>/."""
    gdir = _game_cover_dir(game_id)
    # If Steam candidate's legacy URLs 404 (e.g. Halo: Campaign Evolved), fall back to appdetails hashed URLs
    cand = dict(candidate)
    cover_path = ""
    for url_key in ("cover_url", "cover_fallback", "header_url"):
        u = cand.get(url_key, "")
        if u:
            cover_path = _download_image(u, gdir / "cover")
            if cover_path:
                break
    if not cover_path and cand.get("source") == "Steam" and str(cand.get("id", "")).isdigit():
        ad_imgs = _steam_appdetails_images(str(cand["id"]))
        if ad_imgs.get("header_url"):
            cover_path = _download_image(ad_imgs["header_url"], gdir / "cover")
            if not cand.get("hero_url") and ad_imgs.get("hero_url"):
                cand["hero_url"] = ad_imgs["hero_url"]
    hero_path = ""
    for url_key in ("hero_url", "header_url"):
        u = cand.get(url_key, "")
        if u:
            hero_path = _download_image(u, gdir / "hero")
            if hero_path:
                break
    if not hero_path and cand.get("source") == "Steam" and str(cand.get("id", "")).isdigit():
        ad_imgs = _steam_appdetails_images(str(cand["id"]))
        for k in ("hero_url", "header_url"):
            if ad_imgs.get(k):
                hero_path = _download_image(ad_imgs[k], gdir / "hero")
                if hero_path:
                    break
    logo_path = ""
    if cand.get("logo_url"):
        logo_path = _download_image(cand["logo_url"], gdir / "logo")

    accent = extract_accent_color(cover_path or hero_path) if (cover_path or hero_path) else "#58a6ff"
    return {
        "ok": bool(cover_path or hero_path),
        "cover_path": cover_path,
        "hero_path": hero_path,
        "logo_path": logo_path,
        "accent_color": accent,
        "steam_appid": cand.get("id", "") if cand.get("source") == "Steam" else "",
    }


def _pick_best_match(query: str, cands: list[dict[str, Any]], min_score: float = 0.72) -> dict[str, Any] | None:
    best = None
    best_sc = 0.0
    for c in cands:
        sc = _title_match_score(query, c.get("name", ""))
        if sc > best_sc:
            best_sc = sc
            best = c
    return best if (best and best_sc >= min_score) else None


def fetch_cover_art(game: dict[str, Any], steamgriddb_api_key: str = "") -> dict[str, Any]:
    """Automatically fetch best matching cover + hero + logo (Steam, Epic, GOG, SteamGridDB, Wikipedia)."""
    game_id = game["id"]
    title = game.get("title", "Game")
    appid = str(game.get("steam_appid", "") or "").strip()

    # 1. Direct Steam AppID lookup if known (instant & exact!)
    if appid.isdigit():
        direct = {
            "source": "Steam",
            "id": appid,
            "name": title,
            "cover_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900_2x.jpg",
            "cover_fallback": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
            "header_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
            "hero_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/library_hero.jpg",
            "logo_url": f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{appid}/logo.png",
        }
        res = apply_cover_candidate(game_id, direct)
        if res["ok"]:
            return {**res, "source": "Steam (AppID)"}

    # 2. Optional SteamGridDB
    if steamgriddb_api_key:
        sgdb = search_steamgriddb_candidates(title, steamgriddb_api_key, limit=4)
        best = _pick_best_match(title, sgdb, min_score=0.65)
        if best:
            res = apply_cover_candidate(game_id, best)
            if res["ok"]:
                return {**res, "source": "SteamGridDB"}

    # 3. Steam Store search (reject unrelated DLC matches via title similarity!)
    steam = search_steam_candidates(title, limit=5)
    best_steam = _pick_best_match(title, steam, min_score=0.72)
    if best_steam:
        # Check if portrait library_600x900 actually exists; if not, check Wikipedia portrait key art / Epic first!
        res = apply_cover_candidate(game_id, best_steam)
        if res["ok"]:
            return {**res, "source": "Steam"}

    # 4. Epic Games Store (1200x1600 tall art — solves Alan Wake 2 & Epic exclusives!)
    epic = search_epic_candidates(title, limit=5)
    best_epic = _pick_best_match(title, epic, min_score=0.72)
    if best_epic:
        res = apply_cover_candidate(game_id, best_epic)
        if res["ok"]:
            return {**res, "source": "Epic Games Store"}

    # 5. GOG catalog search (great for DRM-free classics!)
    gog = search_gog_candidates(title, limit=4)
    best_gog = _pick_best_match(title, gog, min_score=0.72)
    if best_gog:
        res = apply_cover_candidate(game_id, best_gog)
        if res["ok"]:
            return {**res, "source": "GOG"}

    # 6. Wikipedia REST summary (official box/key art fallback)
    wiki = search_wikipedia_candidates(title)
    best_wiki = _pick_best_match(title, wiki, min_score=0.65)
    if best_wiki:
        res = apply_cover_candidate(game_id, best_wiki)
        if res["ok"]:
            return {**res, "source": "Wikipedia"}

    # 7. Clean offline generated poster
    gen_path, accent = generate_fallback_poster(game_id, title)
    return {
        "ok": True,
        "source": "Generated",
        "cover_path": gen_path,
        "hero_path": "",
        "logo_path": "",
        "accent_color": accent,
        "steam_appid": "",
    }


def set_local_cover(game_id: str, file_path: str, kind: str = "cover") -> dict[str, Any]:
    src = Path(file_path)
    if not src.is_file():
        return {"ok": False, "error": "Image file not found."}
    gdir = _game_cover_dir(game_id)
    ext = src.suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        ext = ".png"
    dest = gdir / f"{kind}_custom{ext}"
    shutil.copy2(src, dest)
    accent = extract_accent_color(dest) if kind == "cover" else ""
    return {"ok": True, "path": str(dest), "accent_color": accent}


def set_url_cover(game_id: str, url: str, kind: str = "cover") -> dict[str, Any]:
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "error": "Please provide a valid http:// or https:// image URL."}
    gdir = _game_cover_dir(game_id)
    out = _download_image(url, gdir / f"{kind}_url")
    if not out:
        return {"ok": False, "error": "Could not download a valid image from that URL."}
    accent = extract_accent_color(out) if kind == "cover" else ""
    return {"ok": True, "path": out, "accent_color": accent}


def guess_mime(path: str) -> str:
    mt, _ = mimetypes.guess_type(path)
    return mt or "image/jpeg"
