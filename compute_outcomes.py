#!/usr/bin/env python3
"""Compute the Outcomes ("What happened next") snapshot for the dashboard.

Reads the screener's own decision log (data/decisions.jsonl) and the alert
snapshot (web/alerts.json) and writes web/outcomes.json — a static,
re-derivable summary of what actually happened to the pools this run saw
between first sight (Stage 1, 5-min window) and re-check (Stage 2, 15-min
window, median 6.4 min later).

Nothing here is estimated, modelled or backfilled: every number is computed
from logged decisions. If a claim cannot be supported by the log, it is not
in the output (e.g. no by-DEX breakdown — the log does not record DEX per
decision; no 7/30-day survival — the run lasted 27 minutes).

Stdlib only. Run from the repo root:  python3 compute_outcomes.py
"""
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DECISIONS = ROOT / "data" / "decisions.jsonl"
ALERTS = ROOT / "web" / "alerts.json"
OUT = ROOT / "web" / "outcomes.json"


def median(xs):
    return round(statistics.median(xs), 1) if xs else None


def main():
    rows = [json.loads(line) for line in DECISIONS.read_text().splitlines() if line.strip()]
    alerts = json.loads(ALERTS.read_text())
    meta = alerts

    s1 = [r for r in rows if r["stage"] == 1]
    s2 = [r for r in rows if r["stage"] == 2]
    alerted = [r for r in s2 if r["decision"] == "alert"]
    dropped = [r for r in s2 if r["decision"] != "alert"]
    watched = [r for r in rows if r["decision"] == "watch"]

    # Per-pool first sight -> re-check reserve change.
    by_addr = {}
    for r in rows:
        by_addr.setdefault(r["address"], {})[r["stage"]] = r
    both = [v for v in by_addr.values() if 1 in v and 2 in v]
    changes = []
    for v in both:
        first = v[1]["stats"]["reserve_usd"]
        later = v[2]["stats"]["reserve_usd"]
        if first > 0:
            changes.append((later - first) / first * 100)
    buckets = {
        "collapsed_over_80": sum(1 for c in changes if c <= -80),
        "down_50_to_80": sum(1 for c in changes if -80 < c <= -50),
        "down_0_to_50": sum(1 for c in changes if -50 < c < 0),
        "unchanged": sum(1 for c in changes if c == 0),
        "up": sum(1 for c in changes if c > 0),
    }

    ages = []
    for r in s2:
        m = re.search(r"age ([\d.]+) min", r.get("reason", ""))
        if m:
            ages.append(float(m.group(1)))

    def group_summary(rs):
        return {
            "n": len(rs),
            "median_reserve_usd": median([r["stats"]["reserve_usd"] for r in rs]),
            "median_volume_usd": median([r["stats"]["volume_usd"] for r in rs]),
            "median_traders": median([r["stats"]["traders"] for r in rs]),
            "median_chg_pct": median([r["stats"]["chg_pct"] for r in rs]),
        }

    vetoed = [r for r in dropped if r.get("vetoes")]
    veto_kinds = {}
    for r in vetoed:
        for v in r["vetoes"]:
            if "reserve $" in v and "< $300" in v:
                veto_kinds["reserve_under_300"] = veto_kinds.get("reserve_under_300", 0) + 1
            elif "reserve fell" in v:
                veto_kinds["reserve_collapsed_over_80"] = veto_kinds.get("reserve_collapsed_over_80", 0) + 1
            elif "m15 change" in v:
                veto_kinds["m15_change_under_minus_50"] = veto_kinds.get("m15_change_under_minus_50", 0) + 1
            else:
                veto_kinds["other"] = veto_kinds.get("other", 0) + 1

    ts = sorted(r["ts"] for r in rows)
    out = {
        "run": {
            "started_at": ts[0],
            "ended_at": ts[-1],
            "polls": meta.get("polls"),
            "decisions_logged": len(rows),
        },
        "funnel": {
            "seen": len(s1),
            "skipped_first_sight": sum(1 for r in s1 if r["decision"] == "skip"),
            "watched": len(watched),
            "rechecked": len(s2),
            "alerted": len(alerted),
            "dropped": len(dropped),
            "still_watching": meta.get("counts", {}).get("watching"),
        },
        "recheck": {
            "n": len(s2),
            "median_age_min": median(ages),
            "age_range_min": [min(ages), max(ages)] if ages else None,
        },
        "reserve_change_first_sight_to_recheck_pct": {
            "n": len(changes),
            "median": median(changes),
            "mean": round(statistics.mean(changes), 1) if changes else None,
            "min": round(min(changes), 1) if changes else None,
            "max": round(max(changes), 1) if changes else None,
            "buckets": buckets,
        },
        "alerted_vs_dropped_at_recheck": {
            "alerted": group_summary(alerted),
            "dropped": group_summary(dropped),
        },
        "dropped_why": {
            "vetoed": len(vetoed),
            "low_score_no_veto": len(dropped) - len(vetoed),
            "veto_kinds": veto_kinds,
        },
        "method": (
            "All numbers are computed from the screener's own decision log "
            "(data/decisions.jsonl) for the 30-minute smoke-test run on "
            "2026-12-03 08:20-08:47 UTC (6 polls). 'First sight' is the Stage-1 "
            "score on the 5-minute window; 're-check' is the Stage-2 score on "
            "the 15-minute window, a median of 6.4 minutes later. This is a "
            "minutes-later outcome window, NOT a 7- or 30-day survival study — "
            "that needs a longer run. No by-DEX breakdown: the log does not "
            "record DEX per decision."
        ),
        "source": "Source: data/decisions.jsonl + web/alerts.json (recompute: python3 compute_outcomes.py)",
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
