#!/usr/bin/env python3
"""Generate the PLACEHOLDER aggregates dataset for the TellScope v1 scaffold.

The density values in this file are SYNTHETIC. They exist only so the web app
can be developed and verified end-to-end before the real GRID pipeline
(tools/build_aggregates.py) is run. The map zone coordinates, however, are
real: they are VALORANT callout positions from the public valorant-api.com
maps endpoint, converted to minimap space with that API's own per-map
transform (mx = worldY * xMultiplier + xScalarToAdd,
my = worldX * yMultiplier + yScalarToAdd).

The generated aggregates.json is stamped  "real": false  and the app shows a
visible "sample data" banner until a real pipeline output replaces it.
"""
import json
import random
from pathlib import Path

random.seed(20261205)

# Ascent callout zones in minimap space (computed from valorant-api.com data).
ASCENT_ZONES = {
    "A Wine": (0.486, 0.058),
    "A Site": (0.350, 0.143),
    "A Rafters": (0.239, 0.144),
    "A Main": (0.484, 0.201),
    "A Lobby": (0.603, 0.259),
    "A Tree": (0.398, 0.295),
    "A Garden": (0.285, 0.309),
    "Mid Top": (0.665, 0.381),
    "Mid Catwalk": (0.525, 0.411),
    "Defender Spawn": (0.132, 0.434),
    "Mid Courtyard": (0.493, 0.488),
    "Mid Market": (0.299, 0.497),
    "B Lobby": (0.717, 0.678),
    "B Main": (0.405, 0.712),
    "B Site": (0.286, 0.737),
    "B Boathouse": (0.271, 0.887),
}


def cluster(zone_weights, total, jitter=0.035):
    """Return (bins, zone_counts): gaussian clusters around zone centres."""
    bins = []
    zone_counts = {}
    for zone, weight in zone_weights.items():
        n = int(total * weight)
        zone_counts[zone] = n
        cx, cy = ASCENT_ZONES[zone]
        for _ in range(n):
            x = min(0.99, max(0.01, random.gauss(cx, jitter)))
            y = min(0.99, max(0.01, random.gauss(cy, jitter)))
            bins.append([round(x, 3), round(y, 3), 1])
    return bins, zone_counts


def layer(zone_weights, total, matches, rounds):
    bins, zone_counts = cluster(zone_weights, total)
    hotspots = [
        {"zone": z, "count": c, "pct": round(100.0 * c / max(1, sum(zone_counts.values())), 1)}
        for z, c in sorted(zone_counts.items(), key=lambda kv: -kv[1])
    ]
    return {
        "totalCasts": sum(zone_counts.values()),
        "matches": matches,
        "rounds": rounds,
        "bins": bins,
        "hotspots": hotspots,
    }


def build():
    data = {
        "real": False,
        "generatedBy": "tools/make_sample_data.py (SYNTHETIC placeholder densities; real zone geometry)",
        "sourceNote": "Placeholder dataset. Real aggregates come from tools/build_aggregates.py over the official GRID starter data.",
        "maps": {
            "Ascent": {
                "sites": ["A", "B"],
                "zones": {name: {"x": x, "y": y} for name, (x, y) in ASCENT_ZONES.items()},
            }
        },
        "teams": {
            "Sentinels": {
                "Ascent": {
                    "defense": {
                        "Cypher · Trapwire": layer(
                            {"A Site": 0.34, "A Main": 0.22, "B Site": 0.18, "Mid Market": 0.12, "A Tree": 0.14},
                            412, 14, 168),
                        "Killjoy · Alarmbot": layer(
                            {"B Site": 0.38, "B Main": 0.24, "A Site": 0.16, "Mid Catwalk": 0.10, "B Boathouse": 0.12},
                            356, 14, 168),
                        "Sova · Recon Bolt": layer(
                            {"A Main": 0.30, "Mid Top": 0.26, "B Main": 0.20, "A Lobby": 0.12, "Mid Courtyard": 0.12},
                            388, 14, 168),
                    },
                    "attack": {
                        "Cypher · Trapwire": layer(
                            {"B Site": 0.30, "A Site": 0.26, "Mid Market": 0.20, "B Main": 0.12, "A Main": 0.12},
                            298, 14, 171),
                        "Killjoy · Alarmbot": layer(
                            {"A Site": 0.33, "B Site": 0.27, "Mid Courtyard": 0.16, "A Tree": 0.12, "B Boathouse": 0.12},
                            264, 14, 171),
                        "Sova · Recon Bolt": layer(
                            {"A Main": 0.28, "B Main": 0.24, "Mid Top": 0.22, "B Lobby": 0.14, "A Lobby": 0.12},
                            341, 14, 171),
                    },
                    "operator": {
                        "matches": 14, "rounds": 339,
                        "players": [
                            {"player": "zekken", "opRoundsPct": 21.4, "topZone": "A Main",
                             "aggression": 0.72, "timing": {"0-20s": 58, "20-40s": 27, "40-70s": 11, "70s+": 4}},
                            {"player": "TenZ", "opRoundsPct": 12.1, "topZone": "Mid Top",
                             "aggression": 0.55, "timing": {"0-20s": 44, "20-40s": 33, "40-70s": 16, "70s+": 7}},
                        ],
                        "setupBins": cluster({"A Main": 0.36, "Mid Top": 0.28, "B Main": 0.18, "A Wine": 0.18}, 190)[0],
                    },
                }
            },
            "Cloud9": {
                "Ascent": {
                    "defense": {
                        "Cypher · Trapwire": layer(
                            {"B Site": 0.31, "A Site": 0.24, "B Main": 0.19, "Mid Catwalk": 0.13, "A Main": 0.13},
                            377, 12, 149),
                        "Killjoy · Alarmbot": layer(
                            {"A Site": 0.35, "A Main": 0.23, "B Site": 0.17, "Mid Market": 0.13, "A Garden": 0.12},
                            322, 12, 149),
                        "Sova · Recon Bolt": layer(
                            {"Mid Top": 0.29, "A Main": 0.25, "B Main": 0.21, "Mid Courtyard": 0.13, "B Lobby": 0.12},
                            350, 12, 149),
                    },
                    "attack": {
                        "Cypher · Trapwire": layer(
                            {"A Site": 0.29, "B Site": 0.25, "Mid Market": 0.22, "A Tree": 0.12, "B Boathouse": 0.12},
                            271, 12, 152),
                        "Killjoy · Alarmbot": layer(
                            {"B Site": 0.30, "A Site": 0.28, "Mid Courtyard": 0.18, "B Main": 0.12, "A Main": 0.12},
                            249, 12, 152),
                        "Sova · Recon Bolt": layer(
                            {"A Main": 0.27, "Mid Top": 0.24, "B Main": 0.23, "A Lobby": 0.14, "Mid Catwalk": 0.12},
                            316, 12, 152),
                    },
                    "operator": {
                        "matches": 12, "rounds": 301,
                        "players": [
                            {"player": "OXY", "opRoundsPct": 24.8, "topZone": "Mid Top",
                             "aggression": 0.64, "timing": {"0-20s": 51, "20-40s": 30, "40-70s": 13, "70s+": 6}},
                            {"player": "v1c", "opRoundsPct": 9.3, "topZone": "B Main",
                             "aggression": 0.41, "timing": {"0-20s": 38, "20-40s": 35, "40-70s": 19, "70s+": 8}},
                        ],
                        "setupBins": cluster({"Mid Top": 0.33, "A Main": 0.27, "B Main": 0.22, "B Lobby": 0.18}, 164)[0],
                    },
                }
            },
        },
    }
    out = Path(__file__).resolve().parent.parent / "app" / "data" / "aggregates.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
