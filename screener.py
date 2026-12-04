#!/usr/bin/env python3
"""LongTail SOL Screener — read-only new-pool screener for Solana.

Polls CoinGecko Pro API (Analyst plan) `new_pools` for Solana, scores each
pool transparently (see BUILD-BRIEF.md), re-checks promising pools at
5-30 min old, and alerts on Telegram + writes a dashboard snapshot when a
pool still passes. No trading, no wallet, no signing — screening only.

Usage:
  python3 screener.py --once [--dry-run-telegram] [--helper PATH]
  python3 screener.py --run --interval 300 --duration 1800 [--helper PATH]
  python3 screener.py --once --send-telegram   # needs TELEGRAM_CHAT_ID +
  #   --telegram-helper <path> (vault token; no TELEGRAM_BOT_TOKEN in env)

Auth (pick one):
  * COINGECKO_API_KEY env var (normal use; key never logged or committed).
  * --helper PATH to the local CoinGecko connector helper (Muse vault path;
    used for local runs where the key lives in the Secure Vault, never in env).

Python stdlib only. State lives in data/store.json + data/decisions.jsonl.
Dashboard snapshot is written to web/alerts.json on every poll.
"""
import argparse
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
WEB_DIR = os.path.join(ROOT, "web")
BASE = "https://pro-api.coingecko.com/api/v3"

# --- scoring constants (BUILD-BRIEF.md) -------------------------------------
WATCH_THRESHOLD = 40      # Stage 1 provisional score to enter the watchlist
ALERT_THRESHOLD = 60      # Stage 2 score needed to alert
WATCH_MAX_PER_POLL = 5    # new watchlist entries per poll (bounds API calls)
RECHECK_MAX_PER_POLL = 8  # detail calls per poll, oldest first
WATCH_MIN_AGE_MIN = 5     # re-check only pools at least this old
WATCH_MAX_AGE_MIN = 30    # drop pools older than this without an alert
VETO_RESERVE_USD = 300
VETO_CHG_PCT = -50
VETO_COLLAPSE_PCT = 80    # reserve fall vs first sight
VETO_MIN_TRADERS = 3


# --- CoinGecko client ---------------------------------------------------------
class CoinGeckoClient:
    def __init__(self, api_key=None, helper_path=None):
        self.api_key = api_key
        self.helper = None
        if helper_path:
            spec = importlib.util.spec_from_file_location("cg_helper", helper_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.helper = mod

    def get(self, path):
        if self.helper is not None:
            return self.helper.call(path)
        if not self.api_key:
            raise RuntimeError(
                "no CoinGecko key: set COINGECKO_API_KEY or pass --helper"
            )
        url = BASE + path
        req = urllib.request.Request(
            url,
            headers={
                "x-cg-pro-api-key": self.api_key,
                "User-Agent": "longtail-sol-screener/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RateLimited(f"CoinGecko 429 on {path}") from e
            raise


class RateLimited(Exception):
    pass


# --- helpers ------------------------------------------------------------------
def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_time(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def age_min(created_at, now):
    dt = parse_time(created_at)
    if dt is None:
        return None
    return (now - dt).total_seconds() / 60.0


def window_stats(attrs, window):
    tx = (attrs.get("transactions") or {}).get(window) or {}
    vol = (attrs.get("volume_usd") or {}).get(window)
    chg = (attrs.get("price_change_percentage") or {}).get(window)
    buys = tx.get("buys") or 0
    sells = tx.get("sells") or 0
    traders = (tx.get("buyers") or 0) + (tx.get("sellers") or 0)
    return {
        "buys": buys,
        "sells": sells,
        "traders": traders,
        "volume_usd": fnum(vol) or 0.0,
        "chg_pct": fnum(chg) if fnum(chg) is not None else 0.0,
    }


def score_pool(attrs, window):
    """Transparent 0-100 score. Returns (score, breakdown, stats)."""
    reserve = fnum(attrs.get("reserve_in_usd")) or 0.0
    st = window_stats(attrs, window)
    liq = 25 if reserve >= 5000 else 18 if reserve >= 2000 else 12 if reserve >= 1000 else 6 if reserve >= 500 else 0
    tr = 20 if st["traders"] >= 20 else 14 if st["traders"] >= 10 else 8 if st["traders"] >= 5 else 4 if st["traders"] >= 3 else 0
    total = st["buys"] + st["sells"]
    share = (st["buys"] / total) if total else 0.0
    bp = 0
    if total >= 10:
        bp = 20 if share >= 0.65 else 12 if share >= 0.55 else 6 if share >= 0.45 else 0
    vol = st["volume_usd"]
    vo = 20 if vol >= 1000 else 14 if vol >= 300 else 8 if vol >= 100 else 4 if vol >= 50 else 0
    chg = st["chg_pct"]
    mo = 15 if chg >= 10 else 8 if chg >= 0 else 3 if chg > -20 else 0
    breakdown = {
        "liquidity": liq,
        "traction": tr,
        "buy_pressure": bp,
        "volume": vo,
        "momentum": mo,
    }
    return sum(breakdown.values()), breakdown, {**st, "reserve_usd": reserve, "buy_share": round(share, 3)}


def risk_flags(attrs, stats, first_reserve=None, seen_names=None):
    flags = []
    reserve = stats["reserve_usd"]
    fdv = fnum(attrs.get("fdv_usd")) or 0.0
    if reserve < 1000:
        flags.append("LOW_LIQUIDITY")
    if stats["traders"] < 10:
        flags.append("FEW_TRADERS")
    if stats["chg_pct"] >= 50:
        flags.append("SHARP_PUMP")
    if stats["buy_share"] < 0.5:
        flags.append("SELL_HEAVY")
    if 0 < fdv < 5000:
        flags.append("MICRO_FDV")
    if first_reserve and first_reserve > 0 and reserve < first_reserve * 0.2:
        flags.append("RESERVE_COLLAPSED")
    if seen_names and (attrs.get("name") in seen_names):
        flags.append("SAME_NAME_POOLS")
    return flags


def vetoes(attrs, stats, first_reserve=None):
    reasons = []
    if stats["reserve_usd"] < VETO_RESERVE_USD:
        reasons.append(f"reserve ${stats['reserve_usd']:,.0f} < ${VETO_RESERVE_USD}")
    if stats["chg_pct"] < VETO_CHG_PCT:
        reasons.append(f"m15 change {stats['chg_pct']:.1f}% < {VETO_CHG_PCT}%")
    if stats["traders"] < VETO_MIN_TRADERS:
        reasons.append(f"only {stats['traders']} traders < {VETO_MIN_TRADERS}")
    if first_reserve and first_reserve > 0:
        drop = 100 * (1 - stats["reserve_usd"] / first_reserve)
        if drop > VETO_COLLAPSE_PCT:
            reasons.append(f"reserve fell {drop:.0f}% vs first sight")
    return reasons


def reason_lines(attrs, score, breakdown, stats, flags):
    lines = []
    if breakdown["liquidity"] >= 18:
        lines.append(f"Liquidity ${stats['reserve_usd']:,.0f} — real money in the pool")
    elif breakdown["liquidity"] >= 12:
        lines.append(f"Liquidity ${stats['reserve_usd']:,.0f} — modest but present")
    else:
        lines.append(f"Liquidity ${stats['reserve_usd']:,.0f} — thin")
    lines.append(
        f"{stats['traders']} unique traders, {stats['buys']} buys vs {stats['sells']} sells "
        f"({stats['buy_share']:.0%} buys)"
    )
    lines.append(f"Volume ${stats['volume_usd']:,.0f} in the window, price {stats['chg_pct']:+.1f}%")
    if flags:
        lines.append("Risk flags: " + ", ".join(flags))
    return lines


# --- state --------------------------------------------------------------------
def load_store():
    path = os.path.join(DATA_DIR, "store.json")
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return {"pools": {}, "alerts": [], "polls": 0, "last_poll": None, "sol_usd": None}


def save_store(store):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "store.json"), "w") as fh:
        json.dump(store, fh, indent=2)


def log_decision(entry):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "decisions.jsonl"), "a") as fh:
        fh.write(json.dumps(entry) + "\n")


def write_dashboard_snapshot(store):
    os.makedirs(WEB_DIR, exist_ok=True)
    snap = {
        "generated_at": store.get("last_poll"),
        "sol_usd": store.get("sol_usd"),
        "polls": store.get("polls"),
        "counts": {
            "seen": len(store["pools"]),
            "watching": sum(1 for p in store["pools"].values() if p["status"] == "watching"),
            "alerted": len(store["alerts"]),
            "dropped": sum(1 for p in store["pools"].values() if p["status"] == "dropped"),
            "expired": sum(1 for p in store["pools"].values() if p["status"] == "expired"),
        },
        "alerts": list(reversed(store["alerts"]))[:50],
    }
    with open(os.path.join(WEB_DIR, "alerts.json"), "w") as fh:
        json.dump(snap, fh, indent=2)


# --- one poll -----------------------------------------------------------------
def poll_once(client, store, send_telegram, telegram_helper=None):
    from telegram import format_alert_message, send_telegram_message

    now = datetime.now(timezone.utc)
    store["polls"] = store.get("polls", 0) + 1
    store["last_poll"] = now.isoformat()
    if store.get("sol_usd") is None:
        try:
            price = client.get("/simple/price?ids=solana&vs_currencies=usd")
            store["sol_usd"] = price.get("solana", {}).get("usd")
        except Exception as e:  # price is context only; never block the poll
            print(f"[warn] SOL price fetch failed: {e}")

    try:
        pools = client.get("/onchain/networks/solana/new_pools")["data"]
    except RateLimited as e:
        print(f"[rate-limited] {e} — backing off, state unchanged")
        return {"new": 0, "alerts": 0, "rate_limited": True}

    seen_names = {p["name"] for p in store["pools"].values()}
    new_count = 0
    candidates = []

    for p in pools:
        attrs = p.get("attributes") or {}
        addr = attrs.get("address")
        if not addr or addr in store["pools"]:
            continue
        new_count += 1
        age = age_min(attrs.get("pool_created_at"), now)
        window = "m15" if (age is not None and age >= WATCH_MIN_AGE_MIN) else "m5"
        score, breakdown, stats = score_pool(attrs, window)
        entry = {
            "address": addr,
            "name": attrs.get("name"),
            "dex": (p.get("relationships") or {}).get("dex", {}).get("data", {}).get("id"),
            "base_token": (p.get("relationships") or {}).get("base_token", {}).get("data", {}).get("id"),
            "created_at": attrs.get("pool_created_at"),
            "first_seen": now.isoformat(),
            "first_reserve": stats["reserve_usd"],
            "first_fdv": fnum(attrs.get("fdv_usd")),
            "provisional_score": score,
            "provisional_breakdown": breakdown,
            "status": "seen",
            "stage": 1,
        }
        store["pools"][addr] = entry
        seen_names.add(attrs.get("name"))
        if age is not None and age >= WATCH_MIN_AGE_MIN:
            # First sight already old enough: score it as Stage 2 directly.
            flags = risk_flags(attrs, stats, seen_names=seen_names)
            v = vetoes(attrs, stats)
            decision = "alert" if (score >= ALERT_THRESHOLD and not v) else "skip"
            log_decision({"ts": now.isoformat(), "address": addr, "name": entry["name"],
                          "stage": 2, "window": window, "score": score,
                          "breakdown": breakdown, "stats": stats,
                          "vetoes": v, "flags": flags, "decision": decision,
                          "reason": "first sight already >= 5 min old"})
            if decision == "alert":
                make_alert(store, entry, attrs, score, breakdown, stats, flags,
                           now, send_telegram, telegram_helper)
            else:
                entry["status"] = "dropped"
        else:
            log_decision({"ts": now.isoformat(), "address": addr, "name": entry["name"],
                          "stage": 1, "window": window, "score": score,
                          "breakdown": breakdown, "stats": stats,
                          "vetoes": [], "flags": [],
                          "decision": "watch" if score >= WATCH_THRESHOLD else "skip",
                          "reason": "provisional score"})
            if score >= WATCH_THRESHOLD:
                entry["status"] = "watching"
                candidates.append(entry)

    # Stage 2 re-checks: watching pools aged 5-30 min, oldest first, bounded.
    alerts_this_poll = 0
    watching = [
        p for p in store["pools"].values()
        if p["status"] == "watching"
        and (age_min(p["created_at"], now) or 0) >= WATCH_MIN_AGE_MIN
        and (age_min(p["created_at"], now) or 0) <= WATCH_MAX_AGE_MIN
    ]
    watching.sort(key=lambda p: p["created_at"] or "")
    for entry in watching[:RECHECK_MAX_PER_POLL]:
        addr = entry["address"]
        try:
            detail = client.get(f"/onchain/networks/solana/pools/{addr}")
        except RateLimited as e:
            print(f"[rate-limited] detail {addr[:8]}: {e} — stopping re-checks")
            break
        except Exception as e:
            print(f"[warn] detail fetch failed for {addr[:8]}: {e}")
            continue
        attrs = detail.get("data", {}).get("attributes") or {}
        age = age_min(attrs.get("pool_created_at"), now)
        score, breakdown, stats = score_pool(attrs, "m15")
        flags = risk_flags(attrs, stats, first_reserve=entry.get("first_reserve"),
                           seen_names=seen_names)
        v = vetoes(attrs, stats, first_reserve=entry.get("first_reserve"))
        decision = "alert" if (score >= ALERT_THRESHOLD and not v) else "skip"
        entry["stage"] = 2
        entry["stage2_score"] = score
        entry["stage2_breakdown"] = breakdown
        entry["last_stats"] = stats
        log_decision({"ts": now.isoformat(), "address": addr, "name": entry["name"],
                      "stage": 2, "window": "m15", "score": score,
                      "breakdown": breakdown, "stats": stats,
                      "vetoes": v, "flags": flags, "decision": decision,
                      "reason": f"re-check at age {age:.1f} min"})
        if decision == "alert":
            make_alert(store, entry, attrs, score, breakdown, stats, flags,
                       now, send_telegram, telegram_helper)
            alerts_this_poll += 1
        else:
            entry["status"] = "dropped"

    # Expire watching pools older than 30 min that never alerted.
    for entry in store["pools"].values():
        if entry["status"] == "watching":
            age = age_min(entry["created_at"], now)
            if age is not None and age > WATCH_MAX_AGE_MIN:
                entry["status"] = "expired"
                log_decision({"ts": now.isoformat(), "address": entry["address"],
                              "name": entry["name"], "stage": 2, "window": "m15",
                              "score": entry.get("stage2_score"),
                              "breakdown": entry.get("stage2_breakdown"),
                              "stats": entry.get("last_stats"),
                              "vetoes": [], "flags": [],
                              "decision": "expire",
                              "reason": f"age {age:.1f} min > {WATCH_MAX_AGE_MIN} min, never alerted"})

    save_store(store)
    write_dashboard_snapshot(store)
    print(f"[poll {store['polls']}] new={new_count} watching={len(watching)} "
          f"alerts={alerts_this_poll} seen_total={len(store['pools'])}")
    return {"new": new_count, "alerts": alerts_this_poll, "rate_limited": False}


def make_alert(store, entry, attrs, score, breakdown, stats, flags, now,
               send_telegram, telegram_helper=None):
    from telegram import format_alert_message, send_telegram_message

    entry["status"] = "alerted"
    alert = {
        "address": entry["address"],
        "name": entry["name"],
        "dex": entry.get("dex"),
        "created_at": entry.get("created_at"),
        "alerted_at": now.isoformat(),
        "score": score,
        "breakdown": breakdown,
        "fdv_usd": fnum(attrs.get("fdv_usd")),
        "reserve_usd": stats["reserve_usd"],
        "volume_usd": stats["volume_usd"],
        "buys": stats["buys"],
        "sells": stats["sells"],
        "traders": stats["traders"],
        "chg_pct": stats["chg_pct"],
        "buy_share": stats["buy_share"],
        "flags": flags,
        "reasons": reason_lines(attrs, score, breakdown, stats, flags),
        "pool_url": f"https://www.geckoterminal.com/solana/pools/{entry['address']}",
    }
    store["alerts"].append(alert)
    msg = format_alert_message(alert)
    if send_telegram:
        ok, err, mid = send_telegram_message(msg, helper_path=telegram_helper)
        print(f"[telegram] send {'OK message_id=' + str(mid) if ok else 'FAILED: ' + str(err)}")
    else:
        print("[telegram dry-run] would send:\n" + msg)
    return alert


def main(argv=None):
    ap = argparse.ArgumentParser(description="LongTail SOL Screener (read-only)")
    ap.add_argument("--once", action="store_true", help="run a single poll cycle")
    ap.add_argument("--run", action="store_true", help="poll in a loop")
    ap.add_argument("--interval", type=int, default=300, help="seconds between polls")
    ap.add_argument("--duration", type=int, default=1800, help="total run seconds")
    ap.add_argument("--helper", help="path to CoinGecko connector helper (vault key)")
    ap.add_argument("--telegram-helper",
                    help="path to Telegram connector helper (vault token; "
                         "no TELEGRAM_BOT_TOKEN in env needed)")
    ap.add_argument("--send-telegram", action="store_true",
                    help="actually send Telegram alerts (needs TELEGRAM_CHAT_ID "
                         "in env + --telegram-helper or TELEGRAM_BOT_TOKEN)")
    args = ap.parse_args(argv)

    if not args.once and not args.run:
        ap.error("pass --once or --run")

    client = CoinGeckoClient(
        api_key=os.environ.get("COINGECKO_API_KEY"), helper_path=args.helper
    )
    store = load_store()

    if args.once:
        poll_once(client, store, send_telegram=args.send_telegram,
                  telegram_helper=args.telegram_helper)
        return 0

    deadline = time.time() + args.duration
    while True:
        try:
            poll_once(client, store, send_telegram=args.send_telegram,
                      telegram_helper=args.telegram_helper)
        except Exception as e:
            print(f"[error] poll failed: {e}")
        if time.time() + args.interval > deadline:
            break
        time.sleep(args.interval)
    print(f"[done] polls={store['polls']} seen={len(store['pools'])} "
          f"alerts={len(store['alerts'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
