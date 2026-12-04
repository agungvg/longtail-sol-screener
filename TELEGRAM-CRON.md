# LongTail SOL Screener — live Telegram alerting (cron)

Set up 2026-12-04 ~09:06 WIB. The bot existed before, but no process or
cron ever ran the poller — this file documents the loop that is actually live.

## How it works

- Cron `longtail-screener-poller` (owner: goal `long-tail-coingecko-hackathon-ai-agents-track`)
  fires every 5 minutes and runs one poll:
  ```bash
  cd ~/workspace/hackenproof/long-tail/screener
  TELEGRAM_CHAT_ID=462201993 python3 screener.py --once --send-telegram \
    --helper ~/workspace/custom-connectors/custom.coingecko/bin/coingecko.py \
    --telegram-helper ~/workspace/custom-connectors/custom.telegram-longtail/bin/telegram_longtail.py
  ```
  Output appends to `poller.log`. On success the run stays silent (no chat
  message); on failure it reports to the main chat with the exact error.
  Alerts that fire are noted in the daily log `~/memory/YYYY-MM-DD.md` only.

## Credentials — token never in env

- The Telegram bot token lives ONLY in the Secure Vault via the
  `custom.telegram-longtail` connector. `telegram.py:send_telegram_message()`
  takes `helper_path` and calls the helper's `call("sendMessage", ...)`; the
  token reaches requests as a surrogate and never enters env, files, args,
  or logs. The legacy `TELEGRAM_BOT_TOKEN` env path still exists as a
  fallback but is not used by the cron.
- The CoinGecko key likewise lives only in the vault via the
  `custom.coingecko` helper (`--helper`).
- The only env var the cron sets is `TELEGRAM_CHAT_ID=462201993` (Lyso's
  chat — an id, not a secret).

## Proof (2026-12-04)

- Bot identity: `@longtail_sol_screener_bot`, id 8896805824 (getMe OK).
- Test sends through the new helper path: message_id 4 (rewire test) and
  message_id 5 ("loop is ON" announcement), both delivered to chat 462201993.
- Manual poll via the exact cron command: poll 7, snapshot updated.
- Manual cron run 09:08:30 WIB: succeeded, poll 8.
- First scheduled run 09:14:15 WIB: succeeded (finished 09:15:45 WIB),
  poll 9 — new=20, watching=16, alerts=4, seen_total=172; four Telegram
  alerts delivered, message_id 6–9. `web/alerts.json` updated (polls 9,
  generated_at 2026-12-04T02:14:23Z).

## Scoring / thresholds

Unchanged by this setup. See BUILD-BRIEF.md (Stage 1 watch ≥40, Stage 2
alert ≥60 with hard vetoes).

## To stop it

`cron.update` with `enabled: false` on `longtail-screener-poller`, or
`cron.remove` the same id. Never restart the gateway while a worker runs
(unrelated, but standing rule).
