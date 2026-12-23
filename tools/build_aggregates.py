#!/usr/bin/env python3
"""TellScope data pipeline: GRID starter data -> aggregated scouting stats.

Reads the official Sky's The Limit 2026 GRID starter data (a sibling clone,
NEVER part of this repo) and writes app/data/aggregates.json containing ONLY
aggregates: binned density grids, per-zone counts/percentages, sample sizes
and Operator timing profiles. No raw events, no per-cast records, and no
extracts of the source data ever leave this script. (The starter repo's
license allows committing aggregate results; raw data and derived extracts
must never be committed or published.)

Usage:
    STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter \
        python3 tools/build_aggregates.py [--teams Sentinels,Cloud9] \
                                          [--events "VCT Americas"] \
                                          [--probe]

--probe streams one series feed + its ability supplement and prints the
event-type histogram and the supplement's field names, so the matchers below
can be confirmed against the real schema before a full run.

Schema (confirmed by --probe + inspection, 2026-12-05, series 2748743):
  * Feed file  val/events_{seriesId}_grid.jsonl.zst : one JSON envelope per
    line {id, correlationId, occurredAt, seriesId, sequenceNumber, events[]};
    event = {id, type, actor, action, target, seriesState, seriesStateDelta,
    includesFullState} with type == f"{actor.type}-{action}-{target.type}".
  * Ability casts are "player-used-ability" events; target.id is the ability
    slug (e.g. "trapwire"); actor.state carries {name, teamId, side} with
    side in {"attacker", "defender"}.
  * The supplement val-ability-supplements/{seriesId}.jsonl.zst joins on
    grid_event_id == events[].id and gives the cast position as
    interpolated.position {x, y, z} (frame_before/frame_after as fallbacks),
    plus the ability slug and player_id directly.
  * Weapon kills are "player-killed-player" events; the weapon used is the
    slug incremented in actor.stateDelta.*.weaponKills (e.g. {"operator": 1});
    the killer's position is actor.state.game.position {x, y}.
  * Team names / map / rosters come from seriesState games[] (partial states
    merged across the feed): games[].map.name is a lowercase slug ("split"),
    games[].teams[].players[] links player_id -> team name.
  * Rounds are "game-started-round" events; games are sequential segments
    delimited by "series-started-game", aligned to games[] by startedAt.

Coordinate conversion (world -> minimap fractions) uses the community
valorant-api.com per-map transform:
    mx = worldY * xMultiplier + xScalarToAdd
    my = worldX * yMultiplier + yScalarToAdd
Each cast/kill is also assigned to its nearest valorant-api callout region
so the UI can talk about named zones ("A Site", "Mid Catwalk", ...).

Operator profiler is a kill-based proxy: a player is credited with an
Operator round when they score >= 1 Operator kill in it (possession data is
not exposed per-round by the feed). "Aggression" = share of the player's
Operator kills inside the opening 20 seconds of a round, where second zero
is barrier drop (the "round-ended-freezetime" envelope), NOT the
"game-started-round" envelope, which fires at buy-phase start ~28.6 s
earlier (verified 2026-12-22: earliest kill in a 12-series probe was
30.1 s after game-started-round, 1.5 s after round-ended-freezetime).
"""
import argparse
import csv
import json
import os
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

try:
    import zstandard
except ImportError:  # Python 3.14+ has zstd in the stdlib
    zstandard = None

VALORANT_API_MAPS = "https://valorant-api.com/v1/maps"
GRID_N = 40  # density grid resolution written to the app (aggregates only)
TIMING_BUCKETS = ["0-20s", "20-40s", "40-70s", "70s+"]

# Ability slugs we chart (starter-repo supplement slugs), in the blueprint's
# priority order: placeable / sensor utility first, then recon and smokes.
TRACKED_ABILITIES = {
    "trapwire": "Cypher · Trapwire",
    "cyber-cage": "Cypher · Cyber Cage",
    "spycam": "Cypher · Spycam",
    "trademark": "Chamber · Trademark",
    "alarmbot": "Killjoy · Alarmbot",
    "turret": "Killjoy · Turret",
    "nanoswarm": "Killjoy · Nanoswarm",
    "arc-rose": "Vyse · Arc Rose",
    "razorvine": "Vyse · Razorvine",
    "shear": "Vyse · Shear",
    "sonic-sensor": "Deadlock · Sonic Sensor",
    "barrier-mesh": "Deadlock · Barrier Mesh",
    "gravnet": "Deadlock · GravNet",
    "recon-bolt": "Sova · Recon Bolt",
    "shock-bolt": "Sova · Shock Bolt",
    "owl-drone": "Sova · Owl Drone",
    "trailblazer": "Skye · Trailblazer",
    "guiding-light": "Skye · Guiding Light",
    "orbital-strike": "Brimstone · Orbital Strike",
    "sky-smoke": "Brimstone · Sky Smoke",
    "stim-beacon": "Brimstone · Stim Beacon",
    "incendiary": "Brimstone · Incendiary",
}


def open_zst(path):
    if zstandard is not None:
        return zstandard.open(path, "rt", encoding="utf-8")
    from compression import zstd  # Python 3.14+
    return zstd.open(path, "rt", encoding="utf-8")


def parse_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def load_map_transforms(cache_path):
    """Fetch (and cache next to this script) valorant-api map transforms."""
    if cache_path.exists():
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        with urllib.request.urlopen(VALORANT_API_MAPS, timeout=30) as r:
            raw = json.loads(r.read().decode("utf-8"))
        cache_path.write_text(json.dumps(raw), encoding="utf-8")
    maps = {}
    for m in raw["data"]:
        if not m.get("displayIcon"):
            continue
        callouts = []
        for c in m.get("callouts") or []:
            loc = c["location"]
            callouts.append({
                "zone": ((c.get("superRegionName") or "") + " " + c["regionName"]).strip(),
                "super": c.get("superRegionName") or "",
                "wx": loc["x"], "wy": loc["y"],
            })
        maps[m["displayName"]] = {
            "xMultiplier": m["xMultiplier"], "yMultiplier": m["yMultiplier"],
            "xScalarToAdd": m["xScalarToAdd"], "yScalarToAdd": m["yScalarToAdd"],
            "callouts": callouts,
        }
    return maps


def to_minimap(mt, wx, wy):
    return (wy * mt["xMultiplier"] + mt["xScalarToAdd"],
            wx * mt["yMultiplier"] + mt["yScalarToAdd"])


def nearest_zone(mt, wx, wy):
    best, best_d = None, float("inf")
    for c in mt["callouts"]:
        d = (c["wx"] - wx) ** 2 + (c["wy"] - wy) ** 2
        if d < best_d:
            best, best_d = c, d
    return best["zone"] if best else "Unknown"


def iter_events(feed_path):
    with open_zst(feed_path) as f:
        for line in f:
            env = json.loads(line)
            for ev in env.get("events", []):
                yield env, ev


def probe(data_dir, series_id):
    feed = data_dir / "val" / f"events_{series_id}_grid.jsonl.zst"
    types = Counter()
    for _env, ev in iter_events(feed):
        types[ev["type"]] += 1
    print("event types:", types.most_common(40))
    sup = data_dir / "val-ability-supplements" / f"{series_id}.jsonl.zst"
    if sup.exists():
        with open_zst(sup) as f:
            for i, line in enumerate(f):
                if i >= 3:
                    break
                print("supplement row keys:", sorted(json.loads(line).keys()))
    else:
        print("no supplement for", series_id)


def pcts_largest_remainder(counter):
    """{key: pct} with one-decimal percentages summing to exactly 100.0."""
    total = sum(counter.values())
    if total == 0:
        return {}
    raw = {k: 1000.0 * n / total for k, n in counter.items()}  # tenths of a %
    floored = {k: int(v) for k, v in raw.items()}
    remainder = 1000 - sum(floored.values())
    by_frac = sorted(counter, key=lambda k: raw[k] - floored[k], reverse=True)
    for k in by_frac[:remainder]:
        floored[k] += 1
    return {k: floored[k] / 10.0 for k in
            sorted(counter, key=lambda k: -counter[k])}


def timing_bucket(seconds):
    if seconds is None or seconds < 0:
        return None
    if seconds < 20:
        return "0-20s"
    if seconds < 40:
        return "20-40s"
    if seconds < 70:
        return "40-70s"
    return "70s+"


def process_series(row, data_dir, stats):
    """Stream one series; return raw per-series records for later resolution.

    Returns dict with:
      game_ctx: game_id -> {"map": slug, "startedAt": ts,
                            "player_team": {pid: team}, }
      casts: [(game_id, player_id, slug, x, y, side, occurred_ts)]
      kills: [(segment_idx, player_id, player_name, x|None, y|None, ts)]
      round_starts: {segment_idx: [ts, ...]}  (game-started-round envelopes)
      freeze_ends: {segment_idx: [ts, ...]}  (round-ended-freezetime
          envelopes: barrier drop, the true round-clock zero; the
          game-started-round envelope fires at buy-phase start, ~28.6 s
          earlier, so timing buckets must be based on freeze_ends)
      segments: number of series-started-game segments seen
    """
    feed_path = data_dir / row["file"]
    sup_path = data_dir / row["ability_supplement"] if row.get("ability_supplement") else None

    cast_pos = {}  # grid_event_id -> (game_id, player_id, slug, x, y)
    if sup_path and sup_path.exists():
        with open_zst(sup_path) as f:
            for line in f:
                s = json.loads(line)
                slug = s.get("ability")
                if slug not in TRACKED_ABILITIES:
                    continue
                pos = ((s.get("interpolated") or {}).get("position")
                       or (s.get("frame_after") or {}).get("position")
                       or (s.get("frame_before") or {}).get("position") or {})
                if "x" in pos and "y" in pos:
                    cast_pos[s["grid_event_id"]] = (
                        s.get("game_id"), s.get("player_id"), slug,
                        pos["x"], pos["y"])

    game_ctx = {}
    casts = []
    kills = []
    round_starts = defaultdict(list)
    freeze_ends = defaultdict(list)
    segment = -1

    for env, ev in iter_events(feed_path):
        etype = ev["type"]
        ts = parse_ts(env.get("occurredAt"))

        # Merge any state snapshot into the game contexts (partial states
        # included; a missing field never deletes known context).
        state = ev.get("seriesState") or {}
        for g in state.get("games") or []:
            gid = g.get("id")
            if not gid:
                continue
            ctx = game_ctx.setdefault(
                gid, {"map": None, "startedAt": None, "player_team": {}})
            if (g.get("map") or {}).get("name"):
                ctx["map"] = g["map"]["name"]
            if g.get("startedAt"):
                ctx["startedAt"] = parse_ts(g["startedAt"])
            for t in g.get("teams") or []:
                tname = t.get("name")
                for p in t.get("players") or []:
                    if p.get("id") and tname:
                        ctx["player_team"][p["id"]] = tname

        if etype == "series-started-game":
            segment += 1
            continue
        if etype == "game-started-round":
            round_starts[max(segment, 0)].append(ts)
            continue
        if etype == "round-ended-freezetime":
            freeze_ends[max(segment, 0)].append(ts)
            continue

        actor = ev.get("actor") or {}
        astate = actor.get("state") or {}

        if etype == "player-used-ability" and ev["id"] in cast_pos:
            gid, pid, slug, x, y = cast_pos[ev["id"]]
            side = {"attacker": "attack", "defender": "defense"}.get(
                astate.get("side"))
            casts.append((gid, pid, slug, x, y, side, ts))
            stats["casts_seen"] += 1
            continue

        if etype == "player-killed-player":
            delta = actor.get("stateDelta") or {}
            weapon_kills = {}
            for scope in ("game", "series", "round"):
                wk = (delta.get(scope) or {}).get("weaponKills")
                if wk:
                    weapon_kills = wk
                    break
            if "operator" not in weapon_kills:
                continue
            pos = (astate.get("game") or {}).get("position") or {}
            kills.append((max(segment, 0), actor.get("id"),
                          astate.get("name"),
                          pos.get("x"), pos.get("y"), ts))
            stats["op_kills_seen"] += 1

    return {"game_ctx": game_ctx, "casts": casts, "kills": kills,
            "round_starts": dict(round_starts),
            "freeze_ends": dict(freeze_ends),
            "segments": segment + 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teams", default="Sentinels,Cloud9",
                    help="comma-separated team-name substrings to keep")
    ap.add_argument("--events", default="",
                    help="substring filter on series.csv event name (optional)")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    data_dir = Path(os.environ.get(
        "STL_DATA_DIR",
        Path(__file__).resolve().parents[2] / "grid-data"))
    if not (data_dir / "val" / "series.csv").exists():
        sys.exit(f"GRID data not found at {data_dir} (set STL_DATA_DIR)")

    with open(data_dir / "val" / "series.csv", newline="", encoding="utf-8") as f:
        series_rows = list(csv.DictReader(f))
    if args.probe:
        probe(data_dir, series_rows[0]["series_id"])
        return

    maps = load_map_transforms(Path(__file__).with_name("valorant_maps_cache.json"))
    slug_to_display = {name.lower(): name for name in maps}
    wanted = [t.strip() for t in args.teams.split(",") if t.strip()]

    def team_wanted(name):
        return name and any(w in name for w in wanted)

    # --- aggregate containers -------------------------------------------------
    casts = defaultdict(lambda: {"bins": Counter(), "zones": Counter(),
                                 "matches": set(), "rounds": set()})
    op = defaultdict(lambda: {"matches": set(), "rounds": 0,
                              "setupBins": Counter(),
                              "players": defaultdict(lambda: {
                                  "kills": 0, "roundsWithOp": set(),
                                  "timing": Counter(), "zones": Counter()})})
    stats = Counter()
    maps_used = set()

    candidates = [r for r in series_rows
                  if any(w in r["teams"] for w in wanted)
                  and (not args.events or args.events in r["event"])]
    print(f"processing {len(candidates)} series for teams matching {wanted}")

    for row in candidates:
        rec = process_series(row, data_dir, stats)
        game_ctx = rec["game_ctx"]
        # Align stream segments to games by startedAt order.
        games_sorted = sorted(
            (gid for gid, c in game_ctx.items() if c["map"]),
            key=lambda gid: game_ctx[gid]["startedAt"] or 0)
        segment_game = {i: gid for i, gid in enumerate(games_sorted)}

        # Total rounds per (team, map) from this series' games.
        for seg_idx, gid in segment_game.items():
            ctx = game_ctx[gid]
            display = slug_to_display.get(ctx["map"])
            if not display:
                stats["unresolved_map"] += 1
                continue
            n_rounds = len(rec["round_starts"].get(seg_idx, []))
            teams_in_game = set(ctx["player_team"].values())
            for team in teams_in_game:
                if team_wanted(team):
                    o = op[(team, display)]
                    o["matches"].add(row["series_id"])
                    o["rounds"] += n_rounds

        # Casts: game_id is authoritative (from the supplement).
        for gid, pid, slug, x, y, side, ts in rec["casts"]:
            ctx = game_ctx.get(gid)
            if not ctx or not ctx["map"]:
                stats["casts_no_ctx"] += 1
                continue
            team = ctx["player_team"].get(pid)
            if not team_wanted(team):
                continue
            display = slug_to_display.get(ctx["map"])
            mt = maps.get(display or "")
            if not mt:
                stats["unresolved_map"] += 1
                continue
            mx, my = to_minimap(mt, x, y)
            if not (0.0 <= mx <= 1.0 and 0.0 <= my <= 1.0):
                stats["casts_out_of_bounds"] += 1
                continue
            if side is None:
                stats["casts_no_side"] += 1
                continue
            # Round index within the game, from this game's round starts.
            seg_idx = next((i for i, g in segment_game.items() if g == gid),
                           None)
            starts = rec["round_starts"].get(seg_idx, []) if seg_idx is not None else []
            round_idx = sum(1 for s in starts if s is not None and ts is not None
                            and s <= ts) - 1
            key = (team, display, side, TRACKED_ABILITIES[slug])
            agg = casts[key]
            cell = (min(GRID_N - 1, int(mx * GRID_N)),
                    min(GRID_N - 1, int(my * GRID_N)))
            agg["bins"][cell] += 1
            agg["zones"][nearest_zone(mt, x, y)] += 1
            agg["matches"].add(row["series_id"])
            agg["rounds"].add((gid, max(round_idx, 0)))
            maps_used.add(display)
            stats["casts_kept"] += 1

        # Operator kills: resolve the segment's game, then team/map.
        for seg_idx, pid, pname, x, y, ts in rec["kills"]:
            gid = segment_game.get(seg_idx)
            ctx = game_ctx.get(gid) if gid else None
            if not ctx or not ctx["map"]:
                stats["kills_no_ctx"] += 1
                continue
            team = ctx["player_team"].get(pid)
            if not team_wanted(team):
                continue
            display = slug_to_display.get(ctx["map"])
            mt = maps.get(display or "")
            if not mt:
                stats["unresolved_map"] += 1
                continue
            starts = rec["round_starts"].get(seg_idx, [])
            round_idx = sum(1 for s in starts if s is not None and ts is not None
                            and s <= ts) - 1
            round_start = starts[round_idx] if 0 <= round_idx < len(starts) else None
            # Round-clock zero is barrier drop (round-ended-freezetime),
            # not buy-phase start: take the latest freeze-end inside this
            # round. Fallback (no freeze-end seen for the round): buy
            # phase is ~28.6 s, counted so the run reports how often the
            # approximation was used.
            clock_zero = None
            if ts is not None and round_start is not None:
                in_round = [f for f in rec["freeze_ends"].get(seg_idx, [])
                            if f is not None and round_start <= f <= ts]
                if in_round:
                    clock_zero = max(in_round)
                else:
                    clock_zero = round_start + 28.6
                    stats["timing_freeze_fallback"] += 1
            bucket = timing_bucket(
                (ts - clock_zero) if (ts is not None and clock_zero is not None)
                else None)
            o = op[(team, display)]
            p = o["players"][pname or pid]
            p["kills"] += 1
            p["roundsWithOp"].add((gid, max(round_idx, 0)))
            if bucket:
                p["timing"][bucket] += 1
            if x is not None and y is not None:
                mx, my = to_minimap(mt, x, y)
                if 0.0 <= mx <= 1.0 and 0.0 <= my <= 1.0:
                    cell = (min(GRID_N - 1, int(mx * GRID_N)),
                            min(GRID_N - 1, int(my * GRID_N)))
                    o["setupBins"][cell] += 1
                    p["zones"][nearest_zone(mt, x, y)] += 1
            maps_used.add(display)
            stats["op_kills_kept"] += 1

    # --- shape the output (aggregates only) -----------------------------------
    out = {"real": True,
           "generatedBy": "tools/build_aggregates.py over official GRID starter data",
           "sourceNote": "Aggregated from GRID official esports data (Sky's The Limit 2026 starter). "
                         "Aggregate results only; no raw event data.",
           "maps": {}, "teams": {}}
    for name in sorted(maps_used):
        mt = maps[name]
        zones = {}
        sites = set()
        for c in mt["callouts"]:
            mx, my = to_minimap(mt, c["wx"], c["wy"])
            zones[c["zone"]] = {"x": round(mx, 3), "y": round(my, 3)}
            if len(c["super"]) == 1:
                sites.add(c["super"])
        out["maps"][name] = {"sites": sorted(sites), "zones": zones}

    for (team, map_name, side, label), agg in sorted(casts.items()):
        total = sum(agg["zones"].values())
        if total == 0:
            continue
        bins = [[round((gx + 0.5) / GRID_N, 3), round((gy + 0.5) / GRID_N, 3), n]
                for (gx, gy), n in sorted(agg["bins"].items())]
        pcts = pcts_largest_remainder(agg["zones"])
        hotspots = [{"zone": z, "count": agg["zones"][z], "pct": pcts[z]}
                    for z in sorted(agg["zones"], key=lambda z: -agg["zones"][z])]
        node = out["teams"].setdefault(team, {}).setdefault(map_name, {}) \
            .setdefault(side, {})
        node[label] = {"totalCasts": total, "matches": len(agg["matches"]),
                       "rounds": len(agg["rounds"]), "bins": bins,
                       "hotspots": hotspots}

    for (team, map_name), o in sorted(op.items()):
        if not o["players"]:
            continue
        players = []
        for pname, p in sorted(o["players"].items(),
                               key=lambda kv: -len(kv[1]["roundsWithOp"])):
            tpcts = pcts_largest_remainder(p["timing"])
            timing = {b: tpcts.get(b, 0.0) for b in TIMING_BUCKETS}
            top_zone = (p["zones"].most_common(1)[0][0]
                        if p["zones"] else "Unknown")
            players.append({
                "player": pname,
                "opRoundsPct": round(100.0 * len(p["roundsWithOp"]) /
                                     max(1, o["rounds"]), 1),
                "topZone": top_zone,
                "aggression": round((p["timing"].get("0-20s", 0) /
                                     max(1, p["kills"])), 2),
                "timing": timing,
            })
        setup_bins = [[round((gx + 0.5) / GRID_N, 3),
                       round((gy + 0.5) / GRID_N, 3), n]
                      for (gx, gy), n in sorted(o["setupBins"].items())]
        node = out["teams"].setdefault(team, {}).setdefault(map_name, {})
        node["operator"] = {"matches": len(o["matches"]),
                            "rounds": o["rounds"], "players": players,
                            "setupBins": setup_bins}

    out_path = Path(args.out) if args.out else \
        Path(__file__).resolve().parent.parent / "app" / "data" / "aggregates.json"
    out_path.write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote aggregates -> {out_path}")
    print("stats:", dict(stats))
    print("teams:", {t: sorted(m) for t, m in out["teams"].items()})


if __name__ == "__main__":
    main()
