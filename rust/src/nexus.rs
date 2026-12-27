//! Nexus Mods slug resolver and online verification.

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::time::Duration;

static NON_ALNUM: Lazy<Regex> = Lazy::new(|| Regex::new(r"[^a-z0-9]+").unwrap());

static KNOWN_SLUGS: Lazy<HashMap<&'static str, &'static str>> = Lazy::new(|| {
    HashMap::from([
        ("cyberpunk 2077", "cyberpunk2077"),
        ("elden ring", "eldenring"),
        ("baldur's gate 3", "baldursgate3"),
        ("baldurs gate 3", "baldursgate3"),
        ("red dead redemption 2", "reddeadredemption2"),
        ("the witcher 3", "witcher3"),
        ("the witcher 3 wild hunt", "witcher3"),
        ("witcher 3", "witcher3"),
        ("skyrim", "skyrimspecialedition"),
        ("skyrim special edition", "skyrimspecialedition"),
        ("fallout 4", "fallout4"),
        ("starfield", "starfield"),
        ("stalker 2", "stalker2heartofchornobyl"),
        ("s.t.a.l.k.e.r. 2", "stalker2heartofchornobyl"),
        ("black myth wukong", "blackmythwukong"),
        ("silent hill 2", "silenthill2"),
        ("alan wake 2", "alanwake2"),
        ("resident evil 4", "residentevil42023"),
        ("hogwarts legacy", "hogwartslegacy"),
        ("horizon forbidden west", "horizonforbiddenwest"),
        ("horizon zero dawn", "horizonzerodawn"),
        ("ghost of tsushima", "ghostoftsushima"),
        ("god of war", "godofwar"),
        ("god of war ragnarok", "godofwarragnarok"),
        ("spider-man remastered", "marvelsspidermanremastered"),
        ("marvel's spider-man remastered", "marvelsspidermanremastered"),
        ("marvel's spider-man 2", "marvelsspiderman2"),
        ("death stranding", "deathstranding"),
        ("sekiro", "sekiro"),
        ("dark souls 3", "darksouls3"),
        ("armored core vi", "armoredcore6firesofrubicon"),
        ("kingdom come deliverance 2", "kingdomcomedeliverance2"),
        ("monster hunter wilds", "monsterhunterwilds"),
        ("clair obscur expedition 33", "clairobscurexpedition33"),
        ("dragon's dogma 2", "dragonsdogma2"),
        ("lies of p", "liesofp"),
        ("control", "control"),
        ("metro exodus", "metroexodus"),
        ("final fantasy vii rebirth", "finalfantasy7rebirth"),
        ("final fantasy vii remake", "finalfantasy7remake"),
        ("doom eternal", "doometernal"),
        ("no man's sky", "nomanssky"),
        ("subnautica", "subnautica"),
        ("palworld", "palworld"),
    ])
});

pub fn slugify_title(title: &str) -> String {
    let low = title.trim().to_lowercase();
    if let Some(&known) = KNOWN_SLUGS.get(low.as_str()) {
        return known.to_string();
    }
    NON_ALNUM.replace_all(&low, "").to_string()
}

pub fn resolve_nexus_url(title: &str, verify_online: bool) -> Value {
    let slug = slugify_title(title);
    let url = format!("https://www.nexusmods.com/{}/mods/", slug);
    let mut verified = KNOWN_SLUGS.contains_key(title.trim().to_lowercase().as_str());

    if verify_online && !slug.is_empty() {
        let client = Client::builder()
            .user_agent("KestrelLauncher/1.0")
            .timeout(Duration::from_secs(6))
            .build();
        if let Ok(c) = client {
            if let Ok(resp) = c.head(&url).send() {
                if resp.status().is_success() || resp.status().as_u16() == 403 {
                    verified = true;
                }
            }
            if !verified {
                // Fallback: Nexus GraphQL public search
                let q = json!({
                    "query": "query Games($filter: GamesSearchFilter) { games(filter: $filter, count: 1) { nodes { domainName name } } }",
                    "variables": { "filter": { "name": [{ "value": title, "op": "WILDCARD" }] } }
                });
                if let Ok(r) = c
                    .post("https://api.nexusmods.com/v2/graphql")
                    .json(&q)
                    .send()
                {
                    if let Ok(js) = r.json::<Value>() {
                        if let Some(domain) = js.pointer("/data/games/nodes/0/domainName").and_then(|v| v.as_str()) {
                            let gurl = format!("https://www.nexusmods.com/{}/mods/", domain);
                            return json!({
                                "slug": domain,
                                "url": gurl,
                                "verified": true
                            });
                        }
                    }
                }
            }
        }
    }

    json!({
        "slug": slug,
        "url": url,
        "verified": verified
    })
}
