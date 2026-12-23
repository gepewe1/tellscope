# TellScope — VALORANT Tactical Scouting for Cloud9 Coaches

**Cloud9 × JetBrains: Sky's The Limit Hackathon 2026 — Category 1 (VAL/GC):
VALORANT Tactical Scouting, Utility Placement & Operator Profiler.**

TellScope turns official GRID match data into the two things a Cloud9 coach
needs the night before a match:

1. **Utility Placement Heatmaps** — where an opponent's utility (Cypher
   Trapwire, Killjoy Alarmbot/Turret, Vyse Razorvine, Sova Recon Bolt…)
   actually lands, per team, map, side and ability, rendered as a density
   heatmap over named callout zones with hard numbers and the sample size
   behind every claim. Example from the shipped data: Sentinels on Sunset
   defense put **37.1% of Cypher Trapwires at Mid Top (59 of 159 charted
   casts, 8 matches)**.
2. **Operator Profiler** — per player and map: how often their Operator
   produces a kill in a round, where those kills come from (top setup
   zone), and when in the round they happen (timing buckets).

On top of both: **auto-generated Anti-Strat Cards** that convert the top
tell into a concrete counter-play, and a **Cloud9 Self-Scout mode** that
runs the same lens on Cloud9 / Cloud9 GC's own matches so our tendencies
get fixed before an opponent finds them.

## What's in the shipped data

Aggregates computed from the official GRID starter data over **52 series**
(Sentinels, Cloud9, Cloud9 GC — VCT Americas 2025, Masters Toronto,
Game Changers NA 2026): **12,985 charted ability casts** across **310**
team/map/side/ability layers and **21 ability labels** (Brimstone, Cypher,
Deadlock, Killjoy, Skye, Sova, Vyse kits), 8–11 maps per team, plus
Operator profiles for 41 player/map combinations. Every view shows its
matches / rounds / casts — a tell with a thin sample is labelled as such.

## Run it

The app is a static site — no build step:

```bash
cd app
python3 -m http.server 8000
# open http://localhost:8000
```

## Rebuild the data (aggregates)

The shipped `app/data/aggregates.json` contains **aggregate results only**
(density bins, percentages, counts) computed from the official GRID starter
data — the raw data is never committed, per its license.

```bash
# 1. Clone the official data NEXT TO this repo (never inside it):
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter

# 2. Run the pipeline (Python 3.11+, `pip install zstandard` on <3.14):
STL_DATA_DIR=../stl-hackathon-2026-grid-starter python3 tools/build_aggregates.py --probe   # schema check on one series
STL_DATA_DIR=../stl-hackathon-2026-grid-starter python3 tools/build_aggregates.py           # full aggregate build
```

## Methodology

- **Source:** GRID series event feeds + the VALORANT ability supplement,
  which records each ability cast's precise position (2025–2026 VCT
  Americas, Masters and Game Changers coverage). Casts are
  `player-used-ability` events joined to the supplement's interpolated
  position; feeds are streamed, never bulk-decompressed.
- **Geometry:** world coordinates are converted to map space with the
  per-map transform published by valorant-api.com; every cast is assigned
  to its nearest named callout zone, so insights are phrased the way
  coaches talk ("Mid Top", "B Site", "A Main").
- **Operator proxy, stated plainly:** the feed exposes no per-round
  Operator possession/buy state, so Operator presence is a kill-based
  proxy — rounds with an Operator kill, the zone those kills came from,
  and their round-timing distribution. It undercounts quiet Operator
  rounds by design, and the app labels it as a proxy.
- **Honesty by design:** every view shows matches / rounds / casts behind
  it. TellScope never hides a thin sample behind a confident heatmap.
- **Privacy/license:** only aggregates are published. Raw GRID data and any
  per-event extracts stay on the analysis machine, as the data license
  requires. No Riot API key is used; map schematics are generated from
  callout positions, with no Riot artwork or team logos.

## Built with JetBrains

TellScope was built and verified inside **PyCharm** (All Products Pack +
AI Ultimate licences from the hackathon codes): the project was opened,
trusted and indexed in PyCharm on 22 Dec 2026, and the committed `.idea/`
folder is that project's own configuration — the supporting evidence the
submission guidance encourages. WebStorm is installed under the same
licence for the `app/` side.

- **PyCharm** — project home for the data pipeline (`tools/`) and app:
  schema probing, streaming aggregate build, inspection of the renderer
  and filter/state logic.
- `.idea/` is committed as supporting evidence.

See `AI_SHOWCASE.md` for the AI-workflow story (bonus prize).

## License

MIT — see `LICENSE`. (The GRID data itself is *not* covered by this license
and is not included in this repository.)
