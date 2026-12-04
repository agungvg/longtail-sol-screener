#!/usr/bin/env python3
"""Telegram sender for the LongTail SOL Screener.

Default is dry-run: format_alert_message() builds the exact message and the
screener prints it. A live send happens only when the caller passes
send_telegram=True AND TELEGRAM_CHAT_ID is set in the environment, plus
one of:
  * helper_path — path to the vault-backed connector helper
    (custom.telegram-longtail/bin/telegram_longtail.py). The bot token lives
    only in the Secure Vault and reaches requests as a surrogate; it never
    enters env, files, args or logs. This is the live path.
  * TELEGRAM_BOT_TOKEN in env (legacy fallback; never used by the cron).

Bot API: POST https://api.telegram.org/bot<token>/sendMessage
"""
import importlib.util
import json
import os
import urllib.request

API = "https://api.telegram.org"


def format_alert_message(alert):
    reasons = "\n".join(f"- {r}" for r in alert.get("reasons", []))
    flags = ", ".join(alert.get("flags") or []) or "none"
    return (
        f"🚨 NEW SOLANA POOL — {alert['name']}\n"
        f"Score: {alert['score']}/100 · DEX: {alert.get('dex') or '?'}\n"
        f"\n"
        f"Why it flagged:\n{reasons}\n"
        f"\n"
        f"FDV ${alert.get('fdv_usd') or 0:,.0f} · Reserve ${alert.get('reserve_usd') or 0:,.0f}\n"
        f"Volume ${alert.get('volume_usd') or 0:,.0f} · "
        f"{alert.get('buys', 0)} buys / {alert.get('sells', 0)} sells · "
        f"{alert.get('traders', 0)} traders\n"
        f"Price {alert.get('chg_pct', 0):+.1f}% · Buy share {alert.get('buy_share', 0):.0%}\n"
        f"\n"
        f"⚠️ Risk flags: {flags}\n"
        f"🔗 {alert.get('pool_url')}\n"
        f"\n"
        f"Read-only screener — not financial advice, no trading."
    )


def send_telegram_message(text, helper_path=None):
    """Send a message. Returns (ok, error-or-None, message_id-or-None).
    Never logs the token.

    helper_path: path to the vault-backed connector helper. When given, the
    send goes through the helper's call("sendMessage", ...) and the bot
    token never enters this process's environment at all.
    """
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not chat_id:
        return False, "TELEGRAM_CHAT_ID not set in env", None
    if helper_path:
        try:
            spec = importlib.util.spec_from_file_location(
                "tg_longtail_helper", helper_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            payload = mod.call("sendMessage", {
                "chat_id": chat_id,
                "text": text,
                "disable_web_page_preview": True,
            })
        except Exception as e:  # noqa: BLE001 - report, don't crash the poller
            return False, str(e), None
        if payload.get("ok"):
            return True, None, (payload.get("result") or {}).get("message_id")
        return False, str(payload), None
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return False, "TELEGRAM_BOT_TOKEN not set in env (and no helper_path)", None
    body = json.dumps({"chat_id": chat_id, "text": text,
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(
        f"{API}/bot{token}/sendMessage",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.load(resp)
        if payload.get("ok"):
            return True, None, (payload.get("result") or {}).get("message_id")
        return False, str(payload), None
    except Exception as e:  # noqa: BLE001 - report, don't crash the poller
        return False, str(e), None


if __name__ == "__main__":
    import sys

    demo = {
        "name": "EXAMPLE / SOL", "score": 78, "dex": "pump-fun",
        "fdv_usd": 12000, "reserve_usd": 6500, "volume_usd": 2400,
        "buys": 45, "sells": 12, "traders": 23, "chg_pct": 12.5,
        "buy_share": 0.79, "flags": ["MICRO_FDV"],
        "reasons": ["Liquidity $6,500 — real money in the pool",
                    "23 unique traders, 45 buys vs 12 sells (79% buys)",
                    "Volume $2,400 in the window, price +12.5%"],
        "pool_url": "https://www.geckoterminal.com/solana/pools/EXAMPLE",
    }
    print(format_alert_message(demo))
    if "--send" in sys.argv:
        print(send_telegram_message(format_alert_message(demo)))
