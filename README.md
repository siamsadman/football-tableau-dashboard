# Football — Match & Player Lab (Tableau Public)

A 2-page Tableau Public dashboard on the men's international tournaments of summer 2024 (UEFA Euro 2024 and Copa América 2024, 83 matches), built from StatsBomb open event data. One page takes a single match apart: a shot map on the pitch, momentum in 5-minute bins, the xG race and the best chances. The other profiles a single player against their positional peers. Built from raw JSON: a Python step to flatten it, data modelling with Tableau relationships, FIXED and INCLUDE LOD expressions, table calculations, highlight and parameter actions, and my own chalk "tactics-board" design.

**Scope:** Euro 2024 + Copa América 2024 · **83 matches** · 2,067 shots · 6 flattened tables · 2 pages at 1280 × 900 · totals checked against the source data

**[View it live on Tableau Public ▸](https://public.tableau.com/app/profile/siam.sadman/viz/Football-2024/MATCH)** · **[.twbx Download ▸](Football-2024.twbx)**

> **About this project:** I'm a BI Developer and Reporting Analyst who works mainly in Power BI and SQL Server. This is my second Tableau project, after a [Formula 1 dashboard](https://github.com/siamsadman/f1-tableau-dashboard), built to practise Tableau's own way of doing things (LOD expressions, table calculations and dashboard actions) on event data with x/y coordinates, which I hadn't used before. I'd describe my Tableau level as working knowledge, not expert. Design, layout and the build in Tableau are mine; I used Claude Code (an AI assistant) for the Python data preparation, calculation ideas and review.
>
> Microsoft certified: DP-700 (Fabric Data Engineer Associate), DP-600 (Fabric Analytics Engineer Associate), PL-300 (Power BI Data Analyst Associate).
>
> [Connect on LinkedIn](https://www.linkedin.com/in/siam-sadman)

![Match page](images/match.png)

> **Note on reproducibility.** The `.twbx` is a packaged workbook: the data is inside it as an extract, so it opens in Tableau Public or Tableau Desktop without the CSVs. To rebuild the data, run `scripts/flatten_statsbomb.py`; it downloads the StatsBomb JSON and writes the six CSVs in `data/`.

---

## Why This Dataset

Football event data is a good test for Tableau because the questions people ask about it sit at different grains at once. "How did the xG build up during the match" is a running, ordered question (a table calculation). "How does this player compare with other forwards" needs each player's position group and minutes worked out once per player, whichever match is in the view (FIXED LODs). "What was his average xG per match" needs a match-level sum inside a player-level average (an INCLUDE LOD). And every shot has pitch coordinates, so the charts have to sit on a drawn pitch rather than on plain axes.

StatsBomb's open data is free for non-commercial use and includes xG for every shot. I picked the two summer 2024 tournaments: recent, men's, and small enough to keep the workbook under 1 MB (the F1 workbook was 16 MB).

---

## Tech Stack

- **Tableau Public (Desktop)**: data modelling, calculations, dashboard design, publishing
- **StatsBomb open data**: matches, lineups and events (JSON), Euro 2024 and Copa América 2024
- **Python (standard library only)**: flattens the JSON into six CSVs, and draws the pitch, header and pizza background images

---

## Data Model

One Tableau data source, **StatsBomb Summer 2024**, built from relationships, with a data-source filter that removes penalty shootout shots.

```mermaid
flowchart LR
    SB["StatsBomb open data<br/>JSON: matches, lineups, events"] --> PY["flatten_statsbomb.py"]
    PY --> CSV["6 CSVs"]

    subgraph ds["Tableau data source: StatsBomb Summer 2024"]
        direction TB
        M["<b>matches</b><br/>one row per match"]
        S["shots"]
        G["goals"]
        TM["team_momentum<br/>team × 5-min bin"]
        PMS["player_match_stats<br/>player × match"]
        L["lineups"]
        PZ["pizza_scaffold<br/>12 slices × 24 points"]
        M --> S
        M --> G
        M --> TM
        M --> PMS
        PMS --- L
        PMS -. "calc 1 = 1" .- PZ
    end

    CSV --> ds
    ds --> P1["MATCH page"]
    ds --> P2["PLAYER page"]
    P2 -. "parameter action: p.Player" .-> P2
```

- `matches` is the base table (one row per match), related to `shots`, `goals`, `team_momentum` and `player_match_stats` on `match_id`.
- `player_match_stats` relates to `lineups` one-to-one on `match_id` + `player_id`.
- `pizza_scaffold` is a helper table of polygon points for the pizza chart, related to `player_match_stats` with a `1 = 1` relationship calculation, so every player can draw all 12 slices.

| Table | Grain | Used for |
|---|---|---|
| `matches.csv` | match | scoreline strip, match picker |
| `shots.csv` | shot | shot map, xG race, best chances, hex map, finishing scatter |
| `goals.csv` | goal (incl. own goals) | scoreline, goal markers |
| `team_momentum.csv` | team × 5-minute bin | momentum bars, head-to-head |
| `player_match_stats.csv` | player × match | percentiles, pizza, form, match log, player strip |
| `lineups.csv` | player × match | names, positions, minutes |

---

## Data Quality: What I Found and How I Handled It

| Issue Found | Resolution |
|---|---|
| StatsBomb data is nested JSON (about 3,500 events per match), which Tableau can't use directly | `flatten_statsbomb.py` writes six flat CSVs at the grains the charts need; raw JSON is cached so reruns are fast |
| Penalty shootouts are recorded as shots: 63 shootout shots in 7 shootouts would add to xG and shot counts | Flagged `is_shootout` in the script; data-source filter `is_shootout = False`. Check: total xG = 194.6 |
| Own goals aren't shots by the scoring team, so a shots-only scoreline was wrong | `goals.csv` includes the 11 own goals, credited to the team that benefits. Check: 187 goals match every scoreline |
| Every event is recorded with the team in possession attacking left to right, so both teams' shots land on the same end | `Plot X` / `Chart Y` flip the away team, so home attacks right and away attacks left on one pitch |
| Stoppage time (45+3, 90+6) would create extra, short 5-minute bins | Stoppage time folds into the last bin of each half (`40-45+`, `85-90+`) |
| Full legal names are long and some are shared (e.g. Brazilian players' full names vs their known names) | `display_name` = StatsBomb nickname if present, else full name, checked unique |
| Minutes played aren't a field | Derived from lineup and substitution times on the event clock, so they're decimals (Kane 610.9) |
| Players are listed in different positions in different matches | `Primary Group` = the position group with the most minutes, via three FIXED LODs |
| A player with no shots or no passes returns a null percentage, which broke the pizza polygon | `IF SUM(...) = 0 THEN 0` inside `Pizza Value` |
| No aerial duel or possession fields in the open data | Pizza uses ball recoveries instead of aerials; possession isn't shown |
| The same field name exists in several tables (`xg`, `is_home`, `shots`) | Each calculation names its table; noted in the calcs list |

---

## Key Design Decisions

**Percentiles against peers, not everyone.** A forward's pass completion means little next to centre-backs'. `Is Peer` = same `Primary Group` as the selected player **and** at least `p.Min Minutes` (default 270, three full matches). The 12 `Pct ...` measures are `RANK_PERCENTILE` of per-90 values across that peer group, computed over `Display Name`, and a `Keep Row` table-calculation filter (`LOOKUP(ATTR([Display Name]), 0) = [p.Player]`) shows only the selected player without changing the ranks.

**INCLUDE for per-match averages.** `Avg xG per Match` = `AVG({INCLUDE [match_id] : SUM([xg])})` and `Best Match xG` = `MAX(...)` of the same: the view is at player level, the inner sum is at player-and-match level.

**FIXED for tournament-level context.** `Team xG per Match` = `{FIXED [team] : SUM([xg])} / {FIXED [team] : COUNTD([match_id])}` gives each team's tournament average next to the single-match numbers, whichever match is selected.

**Table calculations where order matters.** `xG Race` = `RUNNING_SUM(SUM([xg]))` along the shot order; `#` (best chances) = `RANK_UNIQUE(SUM([xg]), 'desc')` with a table-calc filter for the top 8; `Cum NP Goals` and `Cum NP xG` are running sums along match date for the Form chart.

**Cumulative form instead of a 5-match rolling average.** No player has more than 7 matches in the data, so a 5-match window would be mostly empty. Cumulative non-penalty goals vs xG tells the same story.

**A parameter, not a filter, picks the player.** `p.Player` drives every PLAYER sheet, so clicking a dot on the Finishing scatter (parameter action **Pick player**) changes the whole page and the peer group with it. The match picker applies only to MATCH sheets; PLAYER sheets need every match.

**Native pizza chart, no extension.** Each slice is a polygon from the helper table: radius = `0.2 + 0.8 × percentile`, x = `R × SIN(angle)`, y = `R × COS(angle)`, drawn over a background image with the ring labels.

**Hexagon density on a half pitch.** `Hex X` / `Hex Y` use `HEXBINX` / `HEXBINY` on coordinates scaled by 3, plotted as custom hexagon shapes over `pitch_half.png`. Penalties are excluded.

**"Big chance" = xG of 0.30 or more.** My threshold, stated on the dashboard.

**Two colours, one meaning.** Amber is always the home side (or the selected player), cyan always the away side, on both pages. Every colour, size and shape has a key on the dashboard.

---

## Dashboard Pages

### 1. MATCH (Match Lab)
One match at a time: scoreline strip, shot map on the pitch (circle size = xG, filled = goal), momentum bars per 5 minutes (switch between shots, xG, box entries and final-third entries), xG race line with goal markers, head-to-head bars (share of shots, on target, xG, box entries, passes), and the 8 best chances ranked by xG. Stat strip: xG, shots, on target and big chances for each side, against each team's tournament average. Hovering a chance highlights the shot on the map.

![Match page](images/match.png)

### 2. PLAYER (Player Lab)
One player against their positional peers: percentile pizza (12 per-90 and rate metrics, grouped as attacking, possession and defending), shot hexagon map on a half pitch (brighter = more shots), finishing scatter (non-penalty goals vs xG for all peers, size = shots, with a y = x line), cumulative goals vs xG across the tournament, and a match log. Player strip: apps, minutes, goals, xG, average and best match xG, goals minus xG. Click any dot on the scatter to switch player.

![Player page](images/player.png)

---

## Notable Findings

- **Spain finished 3.4 goals above their xG** (14 goals from their own shots from 10.6 xG in 7 matches) and won the Euro. Uruguay (+3.1) and Panama (+2.8) also outscored their chances.
- **Portugal and France were the opposite.** Portugal scored 3 from 9.2 xG and France 2 from 8.2, the two biggest shortfalls in the data.
- **Cristiano Ronaldo had 2.19 non-penalty xG and no goals**; Kai Havertz had 2.21 and no non-penalty goals (his 2 goals were penalties).
- **Lautaro Martínez scored 5 from 2.89 xG** in 225 minutes, the Copa's top scorer.
- **Big chances (xG ≥ 0.30) went in 44% of the time**: 127 chances, 56 goals.

---

## Validation

Totals were checked against the CSVs before publishing, and two matches were checked chart by chart.

| Check | Expected (from the CSVs) | Dashboard |
|---|---|---|
| Matches (Euro / Copa) | 51 / 32 | ✅ match |
| Goals incl. own goals | 187 (11 own goals) | ✅ every scoreline matches |
| Total xG, shootouts excluded | 194.6 | ✅ match |
| Shootout shots removed | 63 in 7 shootouts | ✅ |
| Germany 5-1 Scotland, Colombia 3-0 Costa Rica | shots, xG, momentum, best chances per side | ✅ match |
| Harry Kane, player strip | 7 apps, 611 min, 3 goals, 3.05 xG | ✅ match |
| Kane's peer group (forwards, 270+ min) | 50 players | ✅ match |
| Percentiles | `RANK_PERCENTILE` vs a Python check | ✅ within 1–2 points (Tableau ranks from 0 to 1 inclusive) |

---

## Known limitations

**Small samples.** No player has more than 7 matches (713 minutes at most), and only 12 players reach 600 minutes. Percentiles over a tournament are noisy; the 270-minute threshold is a parameter for that reason.

**Positions come from the data.** A player's group is wherever StatsBomb listed them for most minutes, so a few look odd (Niclas Füllkrug comes out as a midfielder).

**xG is StatsBomb's model.** I haven't adjusted or recalculated it.

**Two tournaments only.** Adding more means editing `SELECTION` in the script and widening the data; the LODs are keyed on team, player and match id, so they don't need changes.

**No phone layout.** The pages are fixed at 1280 × 900.

---

## Notes on Tableau Public

**Background images need the exact pitch range.** The pitch PNGs are drawn to StatsBomb's 120 × 80 units, and the axes are fixed to those ranges, so shots land in the right place. The half pitch is drawn vertical, so x and y swap.

**A background image works on table-calculation axes too**, which is what makes the native pizza chart possible.

**Changing a table-calc filter's Compute Using clears the ticked value**, so the filter has to be set again afterwards.

**Trend lines split by every dimension on Colour.** Highlighting the selected player broke the y = x line into a one-point line until the colour factor was unticked in Edit Trend Lines.

---

## Repository Structure

```
/football-tableau-dashboard
├── README.md
├── Football-2024.twbx              — packaged workbook (data included as an extract)
├── data/
│   ├── matches.csv
│   ├── shots.csv
│   ├── goals.csv
│   ├── team_momentum.csv
│   ├── player_match_stats.csv
│   ├── lineups.csv
│   ├── pizza_scaffold.csv          — helper table for the pizza polygons
│   └── header/                     — header images used on the dashboard
├── scripts/
│   ├── flatten_statsbomb.py        — JSON → CSV (standard library only)
│   ├── draw_pitch.py               — full and half pitch background images
│   ├── make_headers.py             — header images
│   └── make_pizza_assets.py        — pizza scaffold CSV and background
├── images/
│   ├── match.png
│   └── player.png
└── LICENSE
```

The raw StatsBomb JSON (about 240 MB for the 83 matches) isn't stored here. The script downloads it from the StatsBomb open-data repository.

---

## Data Sources and Credits

- **[StatsBomb open data](https://github.com/statsbomb/open-data)**: data provided by StatsBomb, used under their open data licence for non-commercial use. The StatsBomb logo is shown on the dashboard as their licence asks. The CSVs in `data/` are derived from it and carry the same terms.

Unofficial fan project, not affiliated with StatsBomb, UEFA, CONMEBOL or any team. No player photos or club crests are used. The MIT licence covers the workbook design, the scripts and this README, not the data.

---

## About

Built by Siam Sadman as part of a portfolio project, working with an AI assistant (Claude Code). This README was drafted with AI and reviewed by me.

[www.linkedin.com/in/siam-sadman](http://www.linkedin.com/in/siam-sadman)
