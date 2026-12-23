"""Nexus Mods slug resolver, curated overrides, and URL verification."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

import requests

# Popular games whose Nexus Mods URL slug differs from simple title stripping
CURATED_SLUGS: dict[str, str] = {
    "cyberpunk 2077": "cyberpunk2077",
    "the witcher 3": "witcher3",
    "the witcher 3 wild hunt": "witcher3",
    "witcher 3": "witcher3",
    "elden ring": "eldenring",
    "baldur s gate 3": "baldursgate3",
    "baldurs gate 3": "baldursgate3",
    "skyrim": "skyrimspecialedition",
    "the elder scrolls v skyrim": "skyrimspecialedition",
    "skyrim special edition": "skyrimspecialedition",
    "skyrim anniversary edition": "skyrimspecialedition",
    "the elder scrolls iv oblivion remastered": "oblivionremastered",
    "oblivion remastered": "oblivionremastered",
    "fallout 4": "fallout4",
    "fallout new vegas": "newvegas",
    "starfield": "starfield",
    "red dead redemption 2": "reddeadredemption2",
    "stalker 2": "stalker2heartofchornobyl",
    "s t a l k e r 2 heart of chornobyl": "stalker2heartofchornobyl",
    "stalker 2 heart of chornobyl": "stalker2heartofchornobyl",
    "hogwarts legacy": "hogwartslegacy",
    "black myth wukong": "blackmythwukong",
    "silent hill 2": "silenthill2",
    "alan wake 2": "alanwake2",
    "resident evil 4": "residentevil42023",
    "resident evil 2": "residentevil22019",
    "resident evil 3": "residentevil32020",
    "resident evil village": "residentevilvillage",
    "monster hunter wilds": "monsterhunterwilds",
    "monster hunter world": "monsterhunterworld",
    "monster hunter rise": "monsterhunterrise",
    "kingdom come deliverance ii": "kingdomcomedeliverance2",
    "kingdom come deliverance 2": "kingdomcomedeliverance2",
    "kingdom come deliverance": "kingdomcomedeliverance",
    "clair obscur expedition 33": "clairobscurexpedition33",
    "expedition 33": "clairobscurexpedition33",
    "god of war": "godofwar",
    "god of war ragnarok": "godofwarragnarok",
    "horizon zero dawn": "horizonzerodawn",
    "horizon forbidden west": "horizonforbiddenwest",
    "ghost of tsushima": "ghostoftsushima",
    "the last of us part i": "thelastofuspart1",
    "the last of us part ii": "thelastofuspart2",
    "final fantasy vii remake": "finalfantasy7remake",
    "final fantasy vii rebirth": "finalfantasy7rebirth",
    "subnautica": "subnautica",
    "stardew valley": "stardewvalley",
    "palworld": "palworld",
    "helldivers 2": "helldivers2",
    "armored core vi": "armoredcore6firesofrubicon",
    "lies of p": "liesofp",
    "sekiro": "sekiro",
    "dark souls 3": "darksouls3",
    "dark souls iii": "darksouls3",
    "mass effect legendary edition": "masseffectlegendaryedition",
    "dragon s dogma 2": "dragonsdogma2",
    "dragons dogma 2": "dragonsdogma2",
    "no man s sky": "nomanssky",
    "no mans sky": "nomanssky",
    "valheim": "valheim",
    "hollow knight": "hollowknight",
    "hollow knight silksong": "hollowknightsilksong",
    "doom eternal": "doometernal",
    "doom the dark ages": "doomthedarkages",
    "metal gear solid delta": "metalgearsoliddeltasnakeeater",
    "gta v": "gta5",
    "grand theft auto v": "gta5",
    "death stranding": "deathstranding",
    "control": "control",
    "metaphor refantazio": "metaphorrefantazio",
    "persona 5 royal": "persona5royal",
    "divinity original sin 2": "divinityoriginalsin2definitiveedition",
    "hades 2": "hades2",
    "hades ii": "hades2",
    "hades": "hades",
}


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def candidate_slugs(title: str) -> list[str]:
    norm = normalize_title(title)
    slugs: list[str] = []
    if norm in CURATED_SLUGS:
        slugs.append(CURATED_SLUGS[norm])
    # Exact alphanumeric slug
    plain = re.sub(r"[^a-z0-9]", "", title.lower())
    if plain and plain not in slugs:
        slugs.append(plain)
    # Without leading "the"
    no_the = re.sub(r"^the\s+", "", norm)
    compact_no_the = re.sub(r"\s+", "", no_the)
    if compact_no_the and compact_no_the not in slugs:
        slugs.append(compact_no_the)
    # Strip roman numerals -> digits
    roman_map = [(" iii", "3"), (" ii", "2"), (" iv", "4"), (" vi", "6"), (" v", "5")]
    for r, d in roman_map:
        if no_the.endswith(r):
            alt = re.sub(r"\s+", "", no_the[: -len(r)] + d)
            if alt not in slugs:
                slugs.append(alt)
    # First part before colon/dash
    if ":" in title or " - " in title:
        short = re.split(r"[:]| - ", title)[0]
        short_norm = normalize_title(short)
        if short_norm in CURATED_SLUGS and CURATED_SLUGS[short_norm] not in slugs:
            slugs.append(CURATED_SLUGS[short_norm])
        sc = re.sub(r"[^a-z0-9]", "", short.lower())
        if sc and len(sc) >= 4 and sc not in slugs:
            slugs.append(sc)
    return slugs


def resolve_nexus_url(title: str, verify_online: bool = False) -> dict[str, Any]:
    """Return best Nexus Mods page URL and slug for a game title."""
    slugs = candidate_slugs(title)
    best_slug = slugs[0] if slugs else ""
    fallback_search = f"https://www.nexusmods.com/games?keyword={urllib.parse.quote(title)}"

    if verify_online and slugs:
        # Try Nexus public GraphQL search first (fast, exact domain name)
        try:
            gql = {
                "query": """
                    query FindGame($name: String!) {
                        games(filter: { name: { value: $name, op: WILDCARD } }, count: 5) {
                            nodes { domainName name }
                        }
                    }
                """,
                "variables": {"name": title},
            }
            resp = requests.post(
                "https://api.nexusmods.com/v2/graphql",
                json=gql,
                headers={"User-Agent": "AntigravityLauncher/1.0", "Content-Type": "application/json"},
                timeout=6,
            )
            if resp.status_code == 200:
                nodes = resp.json().get("data", {}).get("games", {}).get("nodes", [])
                if nodes:
                    norm_t = normalize_title(title)
                    exact = next((n for n in nodes if normalize_title(n.get("name", "")) == norm_t), nodes[0])
                    dom = exact.get("domainName", "")
                    if dom:
                        return {
                            "slug": dom,
                            "url": f"https://www.nexusmods.com/games/{dom}/mods",
                            "verified": True,
                            "name": exact.get("name", title),
                        }
        except Exception:
            pass

        # Fallback: quick HEAD check on candidate slugs
        for slug in slugs[:3]:
            url = f"https://www.nexusmods.com/games/{slug}/mods"
            try:
                r = requests.head(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5, allow_redirects=True)
                if r.status_code in (200, 403):
                    # 403 can be Cloudflare on valid page; only accept 200 as strictly verified
                    if r.status_code == 200:
                        return {"slug": slug, "url": url, "verified": True, "name": title}
            except Exception:
                continue

    return {
        "slug": best_slug,
        "url": f"https://www.nexusmods.com/{best_slug}/mods/" if best_slug else fallback_search,
        "search_url": fallback_search,
        "verified": False,
        "name": title,
    }
