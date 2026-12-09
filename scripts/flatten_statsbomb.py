"""
Flatten StatsBomb open data (JSON) into CSV tables for Tableau.

Outputs (in data/csv/):
  matches.csv             one row per match (scoreline strip, filters)
  lineups.csv             one row per player per match, with minutes played
  shots.csv               one row per shot with x/y, xG and the assisting pass
                          (shot map, hex density, xG race, best chances, finishing scatter)
  goals.csv               one row per goal incl. own goals (scoreline strip, race-line markers)
  player_match_stats.csv  one row per player per match: minutes + counts (pizza, rolling, match log)
  team_momentum.csv       one row per team per 5-minute bin, zeros included (momentum bars),
                          with is_home and goals (own goals count for the team that benefits)
  display_name (shots, goals, lineups, player_match_stats) = StatsBomb nickname if present, else full name
  events.csv              optional (--full-events): slim on-ball events with x/y and flags

Standard library only (Python 3.9+). Raw JSON is cached in data/raw/, so reruns are fast.
Data: StatsBomb open data, https://github.com/statsbomb/open-data
Credit "StatsBomb" and show the StatsBomb logo on anything you publish (their licence, section 1.4).

Usage:  python flatten_statsbomb.py            (run from the project folder)
        python flatten_statsbomb.py --out D:/somewhere
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"

# ---- Choose competitions here: (competition_id, season_id, tournament label for the Tableau filter)
SELECTION = [
    (55, 282, "Euro 2024"),           # UEFA Euro 2024       51 matches
    (223, 282, "Copa America 2024"),  # Copa America 2024    32 matches
]

# Event types kept in events.csv (drops Ball Receipt*, Starting XI, Half Start/End, etc.)
KEEP_TYPES = {
    "Pass", "Carry", "Shot", "Dribble", "Ball Recovery", "Interception", "Duel",
    "Pressure", "Clearance", "Block", "Foul Won", "Foul Committed", "Miscontrol",
    "Dispossessed", "Goal Keeper",
}
TOUCH_TYPES = {"Pass", "Carry", "Shot", "Dribble", "Miscontrol", "Ball Recovery", "Dispossessed"}
WON = {"Won", "Success", "Success In Play", "Success Out"}
PERIOD_START = {1: 0, 2: 45, 3: 90, 4: 105}
PERIOD_END = {1: 45, 2: 90, 3: 105, 4: 120}   # stoppage time folds into the last bucket ("40-45+")
MOMENTUM_COLS = ["xg", "shots", "goals", "box_entries", "final_third_entries", "passes_completed"]
STAT_COLS = ["shots", "np_shots", "shots_on_target", "goals", "np_goals", "xg", "np_xg", "xa",
             "passes", "passes_completed", "progressive_passes", "key_passes", "assists", "crosses",
             "passes_into_box", "progressive_carries", "carries_into_box", "dribbles", "dribbles_completed",
             "touches_in_box", "pressures", "tackles", "tackles_won", "interceptions", "ball_recoveries",
             "clearances", "blocks"]
PITCH_X, PITCH_Y = 120.0, 80.0   # StatsBomb pitch units; goal centre at (120, 40)


def fetch(url, path, retries=4):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                raw = r.read()
            with open(path, "wb") as f:
                f.write(raw)
            return json.loads(raw)
        except Exception as exc:  # network hiccup: back off and retry
            if attempt == retries - 1:
                raise RuntimeError(f"Failed to download {url}: {exc}")
            time.sleep(2 * (attempt + 1))


def g(d, *keys, default=None):
    """Safe nested get: g(ev, 'pass', 'end_location')."""
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def loc(v, i):
    return round(v[i], 2) if isinstance(v, list) and len(v) > i else None


def clock_to_min(s):
    m, sec = s.split(":")
    return int(m) + int(sec) / 60.0


def dist_to_goal(x, y):
    return ((PITCH_X - x) ** 2 + (PITCH_Y / 2 - y) ** 2) ** 0.5


def in_box(x, y):
    return x is not None and y is not None and x >= 102 and 18 <= y <= 62


def write_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"  {os.path.basename(path):12s} {len(rows):>8,} rows")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".", help="project folder (default: current folder)")
    ap.add_argument("--full-events", action="store_true",
                    help="also write events.csv (~600k rows). Not needed for the dashboard.")
    args = ap.parse_args()
    raw_dir = os.path.join(args.out, "data", "raw")
    csv_dir = os.path.join(args.out, "data", "csv")
    os.makedirs(csv_dir, exist_ok=True)

    # ---------- matches ----------
    comps = fetch(f"{BASE}/competitions.json", os.path.join(raw_dir, "competitions.json"))
    gender_of = {(c["competition_id"], c["season_id"]): c["competition_gender"] for c in comps}
    matches, label_of = [], {}
    for cid, sid, label in SELECTION:
        ms = fetch(f"{BASE}/matches/{cid}/{sid}.json", os.path.join(raw_dir, "matches", f"{cid}_{sid}.json"))
        for m in ms:
            label_of[m["match_id"]] = label
            m["_gender"] = gender_of.get((cid, sid), "")
            matches.append(m)
    print(f"{len(matches)} matches selected; downloading events and lineups (cached after first run)...")

    def get_match(m):
        mid = m["match_id"]
        ev = fetch(f"{BASE}/events/{mid}.json", os.path.join(raw_dir, "events", f"{mid}.json"))
        lu = fetch(f"{BASE}/lineups/{mid}.json", os.path.join(raw_dir, "lineups", f"{mid}.json"))
        return mid, ev, lu

    with ThreadPoolExecutor(max_workers=8) as pool:
        data = list(pool.map(get_match, matches))

    match_rows, lineup_rows, shot_rows, event_rows, goal_rows, stat_rows = [], [], [], [], [], []
    pstats = {}    # (match_id, player_id) -> counts
    disp = {}      # player_id -> display name (nickname if StatsBomb has one, else full name)
    momentum = {}  # (match_id, team, period, bucket_start) -> counts
    by_id = {m["match_id"]: m for m in matches}

    for mid, events, lineups in data:
        m = by_id[mid]
        home, away = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
        hs, as_ = m["home_score"], m["away_score"]

        # match length (regular + extra time, excluding shootout) for minutes played
        end_min = max((e["minute"] + e["second"] / 60.0 for e in events if e["period"] <= 4), default=90.0)
        sent_off = {}  # player_id -> minute
        for e in events:
            card = g(e, "foul_committed", "card", "name") or g(e, "bad_behaviour", "card", "name")
            if card in ("Red Card", "Second Yellow") and g(e, "player", "id"):
                sent_off[e["player"]["id"]] = e["minute"] + e["second"] / 60.0

        match_rows.append({
            "match_id": mid, "tournament": label_of[mid],
            "competition": m["competition"]["competition_name"], "season": m["season"]["season_name"],
            "gender": m["_gender"],
            "match_date": m["match_date"], "kick_off": m.get("kick_off"),
            "stage": g(m, "competition_stage", "name"), "match_week": m.get("match_week"),
            "home_team_id": m["home_team"]["home_team_id"], "home_team": home,
            "away_team_id": m["away_team"]["away_team_id"], "away_team": away,
            "home_score": hs, "away_score": as_,
            "result": "Home win" if hs > as_ else "Away win" if as_ > hs else "Draw",
            "went_to_shootout": any(e["period"] == 5 for e in events),
            "stadium": g(m, "stadium", "name"), "referee": g(m, "referee", "name"),
            "match_label": f"{home} {hs}-{as_} {away}",
        })

        # ---------- lineups with minutes played ----------
        for team in lineups:
            for p in team["lineup"]:
                spans, started, first_pos, cap = [], False, None, end_min
                for pos in p.get("positions", []):
                    if pos.get("from_period") == 5:
                        continue  # shootout only
                    start = clock_to_min(pos["from"])
                    stop = clock_to_min(pos["to"]) if pos.get("to") else end_min
                    spans.append((start, min(stop, end_min)))
                    if pos.get("start_reason") == "Starting XI":
                        started = True
                    first_pos = first_pos or pos["position"]
                    reason = pos.get("end_reason") or ""
                    if pos.get("to") and (reason.startswith("Substitution - Off") or "Sent Off" in reason or "Red" in reason):
                        cap = min(cap, stop)
                if p["player_id"] in sent_off:
                    cap = min(cap, sent_off[p["player_id"]])
                # union of overlapping spans (StatsBomb sometimes lists overlapping positions)
                mins, cur_s, cur_e = 0.0, None, None
                for a, b in sorted((a, min(b, cap)) for a, b in spans):
                    if b <= a:
                        continue
                    if cur_e is None or a > cur_e:
                        if cur_e is not None:
                            mins += cur_e - cur_s
                        cur_s, cur_e = a, b
                    else:
                        cur_e = max(cur_e, b)
                if cur_e is not None:
                    mins += cur_e - cur_s
                disp[p["player_id"]] = p.get("player_nickname") or p["player_name"]
                lineup_rows.append({
                    "match_id": mid, "team_id": team["team_id"], "team": team["team_name"],
                    "player_id": p["player_id"], "player_name": p["player_name"],
                    "player_nickname": p.get("player_nickname"), "display_name": disp[p["player_id"]],
                    "jersey_number": p.get("jersey_number"),
                    "country": g(p, "country", "name"), "position": first_pos,
                    "started": started, "minutes_played": round(mins, 1),
                    "appeared": mins > 0,
                })

        # ---------- shots, goals, player-match stats, momentum ----------
        ev_by_id = {e["id"]: e for e in events}
        periods = sorted({e["period"] for e in events if e["period"] <= 4})
        for per in periods:  # pre-create every 5-minute bucket for both teams so empty bins show as 0
            for b0 in range(PERIOD_START[per], PERIOD_END[per], 5):
                for tm in (home, away):
                    momentum[(mid, tm, per, b0)] = dict.fromkeys(MOMENTUM_COLS, 0.0)

        for e in events:
            t = e["type"]["name"]
            per = e["period"]
            team = e["team"]["name"]
            pid = g(e, "player", "id")
            x, y = loc(e.get("location"), 0), loc(e.get("location"), 1)
            mm = round(e["minute"] + e["second"] / 60.0, 2)
            base = {
                "match_id": mid, "event_index": e["index"],
                "period": per, "minute": e["minute"], "second": e["second"], "match_minute": mm,
                "team_id": e["team"]["id"], "team": team, "is_home": team == home,
                "player_id": pid, "player_name": g(e, "player", "name"),
                "display_name": disp.get(pid, g(e, "player", "name")),
                "position": g(e, "position", "name"), "play_pattern": g(e, "play_pattern", "name"),
                "x": x, "y": y, "under_pressure": bool(e.get("under_pressure")),
            }
            st = pstats.setdefault((mid, pid), {}) if pid and per <= 4 else None
            bump = (lambda k, v=1: st.__setitem__(k, st.get(k, 0) + v)) if st is not None else (lambda k, v=1: None)
            mom = None
            if per <= 4:
                b0 = min(max(e["minute"] // 5 * 5, PERIOD_START[per]), PERIOD_END[per] - 5)
                mom = momentum.get((mid, team, per, b0))

            if t == "Own Goal For" and per <= 4:
                goal_rows.append({"match_id": mid, "period": per, "minute": e["minute"], "match_minute": mm,
                                  "team": team, "is_home": team == home, "scorer": "Own goal",
                                  "display_name": "Own goal", "goal_type": "Own goal", "xg": None})
                if mom is not None:
                    mom["goals"] += 1
            if t == "Shot":
                s = e["shot"]
                xg = round(s.get("statsbomb_xg", 0.0), 4)
                outcome = g(s, "outcome", "name")
                is_goal, is_pen = outcome == "Goal", g(s, "type", "name") == "Penalty"
                kp = ev_by_id.get(s.get("key_pass_id"))
                ex, ey, ez = (loc(s.get("end_location"), i) for i in range(3))
                shot_rows.append({**base,
                    "xg": xg, "outcome": outcome, "is_goal": is_goal,
                    "on_target": outcome in ("Goal", "Saved", "Saved To Post"),
                    "shot_type": g(s, "type", "name"), "is_penalty": is_pen, "is_shootout": per == 5,
                    "body_part": g(s, "body_part", "name"), "technique": g(s, "technique", "name"),
                    "first_time": bool(s.get("first_time")),
                    "end_x": ex, "end_y": ey, "end_z": ez,
                    "distance_to_goal": round(dist_to_goal(x, y), 2) if x is not None else None,
                    "assist_player_id": g(kp, "player", "id"), "assist_player": g(kp, "player", "name"),
                    "assist_display": disp.get(g(kp, "player", "id"), g(kp, "player", "name")) if kp else None,
                    "assist_type": ("Cross" if g(kp, "pass", "cross") else "Cut-back" if g(kp, "pass", "cut_back")
                                    else "Through ball" if g(kp, "pass", "technique", "name") == "Through Ball"
                                    else "Pass" if kp else None),
                })
                if per <= 4:
                    if is_goal:
                        goal_rows.append({"match_id": mid, "period": per, "minute": e["minute"], "match_minute": mm,
                                          "team": team, "is_home": team == home, "scorer": g(e, "player", "name"),
                                          "display_name": disp.get(pid, g(e, "player", "name")),
                                          "goal_type": "Penalty" if is_pen else g(s, "type", "name"), "xg": xg})
                    bump("shots"); bump("xg", xg)
                    bump("goals", is_goal); bump("shots_on_target", outcome in ("Goal", "Saved", "Saved To Post"))
                    if not is_pen:
                        bump("np_shots"); bump("np_xg", xg); bump("np_goals", is_goal)
                    if kp and g(kp, "player", "id"):
                        ks = pstats.setdefault((mid, kp["player"]["id"]), {})
                        ks["xa"] = ks.get("xa", 0) + xg
                    if mom is not None:
                        mom["xg"] += xg; mom["shots"] += 1; mom["goals"] += is_goal

            if t not in KEEP_TYPES or per == 5:
                continue

            row = {**base, "event_type": t, "end_x": None, "end_y": None, "outcome": None,
                   "is_key_pass": False, "is_assist": False, "is_progressive": False,
                   "into_box": False, "into_final_third": False, "is_cross": False}
            if t == "Pass":
                p = e["pass"]
                row.update(end_x=loc(p.get("end_location"), 0), end_y=loc(p.get("end_location"), 1),
                           outcome=g(p, "outcome", "name") or "Complete",
                           is_key_pass=bool(p.get("shot_assist") or p.get("goal_assist")),
                           is_assist=bool(p.get("goal_assist")), is_cross=bool(p.get("cross")))
            elif t == "Carry":
                row.update(end_x=loc(g(e, "carry", "end_location"), 0), end_y=loc(g(e, "carry", "end_location"), 1))
            elif t == "Shot":
                row["outcome"] = g(e, "shot", "outcome", "name")
            else:
                key = t.lower().replace(" ", "_")
                row["outcome"] = g(e, key, "outcome", "name") or g(e, key, "type", "name")

            completed = row["outcome"] in (None, "Complete")
            if t in ("Pass", "Carry") and x is not None and row["end_x"] is not None and completed:
                d0, d1 = dist_to_goal(x, y), dist_to_goal(row["end_x"], row["end_y"])
                row["is_progressive"] = d1 <= 0.75 * d0 and row["end_x"] >= 48
                row["into_box"] = in_box(row["end_x"], row["end_y"]) and not in_box(x, y)
                row["into_final_third"] = row["end_x"] >= 80 and x < 80
            if args.full_events:
                event_rows.append(row)

            # per-player counts
            if t == "Pass":
                bump("passes"); bump("passes_completed", completed)
                bump("progressive_passes", row["is_progressive"] and t == "Pass")
                bump("key_passes", row["is_key_pass"]); bump("assists", row["is_assist"])
                bump("crosses", row["is_cross"]); bump("passes_into_box", row["into_box"])
            elif t == "Carry":
                bump("progressive_carries", row["is_progressive"]); bump("carries_into_box", row["into_box"])
            elif t == "Dribble":
                bump("dribbles"); bump("dribbles_completed", row["outcome"] == "Complete")
            elif t == "Pressure":
                bump("pressures")
            elif t == "Duel" and g(e, "duel", "type", "name") == "Tackle":
                bump("tackles"); bump("tackles_won", row["outcome"] in WON)
            elif t == "Interception":
                bump("interceptions", row["outcome"] in WON)
            elif t == "Ball Recovery":
                bump("ball_recoveries", not g(e, "ball_recovery", "recovery_failure"))
            elif t in ("Clearance", "Block"):
                bump(t.lower() + "s")
            if t in TOUCH_TYPES and in_box(x, y) and x is not None:
                bump("touches_in_box")

            if mom is not None and completed and t in ("Pass", "Carry"):
                mom["box_entries"] += row["into_box"]
                mom["final_third_entries"] += row["into_final_third"]
                mom["passes_completed"] += (t == "Pass")

        # one stats row per player who appeared (zeros where they had no events)
        for lr in lineup_rows:
            if lr["match_id"] != mid or not lr["appeared"]:
                continue
            st = pstats.get((mid, lr["player_id"]), {})
            is_home = lr["team"] == home
            stat_rows.append({"match_id": mid, "tournament": label_of[mid],
                              "match_date": m["match_date"], "stage": g(m, "competition_stage", "name"),
                              "team": lr["team"], "is_home": is_home, "opponent": away if is_home else home,
                              "player_id": lr["player_id"], "player_name": lr["player_name"],
                              "display_name": disp[lr["player_id"]],
                              "position": lr["position"], "started": lr["started"],
                              "minutes_played": lr["minutes_played"],
                              **{c: round(st.get(c, 0), 4) for c in STAT_COLS}})

    match_rows.sort(key=lambda r: (r["match_date"], r["match_id"]))
    mom_rows = [{"match_id": k[0], "team": k[1], "is_home": k[1] == by_id[k[0]]["home_team"]["home_team_name"],
                 "period": k[2], "bucket_start": k[3],
                 "bucket_label": f"{k[3]}-{k[3] + 5}" + ("+" if k[3] + 5 == PERIOD_END[k[2]] else ""),
                 **{c: round(v, 4) for c, v in d.items()}} for k, d in momentum.items()]
    print("Writing CSVs to", csv_dir)
    for name, rows in (("matches", match_rows), ("lineups", lineup_rows), ("shots", shot_rows),
                       ("goals", goal_rows), ("player_match_stats", stat_rows), ("team_momentum", mom_rows)):
        write_csv(os.path.join(csv_dir, f"{name}.csv"), rows, list(rows[0].keys()))
    if args.full_events:
        write_csv(os.path.join(csv_dir, "events.csv"), event_rows, list(event_rows[0].keys()))
    print("Done.")


if __name__ == "__main__":
    sys.exit(main())
