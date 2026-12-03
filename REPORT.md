# REPORT — LongTail SOL Screener v1

Date: 2026-12-03 (build ~15:15–16:00 WIB). Hackathon: Long Tail, CoinGecko API
x Superteam, AI Agents track. Submit by 15 Dec 2026 23:59 UTC
(= 16 Dec 06:59 WIB). Status: **v1 built and smoke-tested. NOT pushed to
GitHub, NOT submitted to Superteam, NO video yet — all need Lyso's tap.**

## What was built
Read-only new-Solana-pool screener agent. Polls CoinGecko `new_pools` every
5 min, scores each pool 0–100 transparently, re-checks promising pools at
5–30 min old, alerts (Telegram) + publishes (dashboard) only pools that
still pass at Stage 2. No trading, no auto-buy, no wallet.

Workdir: `~/workspace/hackenproof/long-tail/screener/`
Proposed repo: `agungvg/longtail-sol-screener` (local git ready, commit
`4118c20`, **not pushed**).

## Files
| File | What it is |
|---|---|
| `BUILD-BRIEF.md` | Scoring model, thresholds, calibration, design decisions |
| `screener.py` | Poller + scorer + state (stdlib only) |
| `telegram.py` | Telegram message format + Bot API sender (dry-run default) |
| `web/index.html` | Static dashboard (no framework, no build step) |
| `web/alerts.json` | Dashboard snapshot, written by the screener each poll |
| `README.md` | Setup, env vars, how scoring works, how to run/deploy |
| `.env.example` | Placeholder values only |
| `.gitignore` | `.env`, `data/`, `__pycache__`, `*.log` |
| `data/store.json` | Seen pools + alerts (local only, gitignored) |
| `data/decisions.jsonl` | Every scoring decision with full breakdown (auditable) |
| `smoke-test.log` | 30-min smoke-test output |

## Scoring (see BUILD-BRIEF.md for the full model)
- Stage 1 (first sight, < 5 min): provisional score, watchlist at >= 40.
- Stage 2 (re-check, 5–30 min, m15 window): alert at >= 60 + no veto.
- Components: liquidity 25, traction 20, buy pressure 20, volume 20,
  momentum 15. Vetoes: reserve < $300, reserve collapsed > 80%, m15
  change < −50%, < 3 traders. Risk flags on every alert.

## Calibration (real live data, 2026-12-03 ~15:15 WIB)
- Sample 1 (20 pools): 1 of 20 would alert first-sight (QOOMER / SOL, 85).
- Sample 2 (20 pools, ~1 min later): 5 of 20 would alert first-sight.
- Combined first-sight: **6 of 40 = 15%** — a minority, not zero, not all.
- Batch variance is real: a third batch topped out at 49/100 (0 >= 50).
  Watch bar set at 40 (alert bar stays 60) because Stage 1 is only a
  cheap gate for a second look.
- Live-data facts learned: `new_pools` returns pools ~1 min old, almost
  all pump-fun micro-caps (median FDV ~$1,867, reserve ~$1,354, m5 volume
  ~$52, ~5.5 traders, median m5 change −33%). Same token name appears on
  several distinct pool addresses — dedupe is by address.
- Extra endpoint verified with real calls: `GET
  /onchain/networks/solana/pools/{address}` — list-then-detail seconds
  apart matched exactly (name, FDV, reserve, address) for 2 pools.
  GeckoTerminal pool link format verified: pool page returns HTTP 200.

## Live smoke test (30 min, 6 polls x 5 min)
Ran 2026-12-03 08:20:54–08:47:49 UTC (~15:21–15:48 WIB), `--run --interval
300 --duration 1800`, CoinGecko via the connector helper (vault key, never
in env/files). Exit clean, `[done] polls=6 seen=120 alerts=17`. No 429s, no
errors, no rate-limit backoff triggered.

| Metric | Result |
|---|---|
| Polls | 6 (every 5 min) |
| Pools seen | 120 (20 per poll, all new) |
| Stage-1 decisions logged | 120 (≥60: 31 · 40–59: 14 · <40: 75) |
| Stage-2 re-checks | 34 (17 alert / 17 skip — exactly balanced) |
| **Alerts sent (dry-run)** | **17 of 120 = 14%** |
| Dropped after Stage 2 | 17 |
| Still watching at end | 11 (30-min window not yet closed — expected) |
| Vetoes fired | 6, all on collapsed pools |

- **No double-alerts**: 17 alerts, 17 distinct pool addresses.
- **Vetoes demonstrably work**: PQSOL (reserve $2, −100%), SATINU
  (reserve $300, −79%, fell 89% vs first sight), Q/ACC (reserve $0,
  −99%, fell 100%), att (reserve $215, −86%, fell 95%), BF (−58.6%),
  baton (reserve $2, −100%, fell 100%). All six were pools that died
  between first sight and re-check.
- **Standout alerts (real signal)**: 巴菲特 / SOL scored **100** —
  1,483 traders, 2,975 buys vs 1,299 sells, $175,292 volume, reserve
  $24,820 (PumpSwap); BUTTHOLE / SOL also **100** — 912 traders,
  $69,184 volume, reserve $16,494. EKitty 88 (reserve $25,971, +98.6%).
- **Borderline alerts (flags disclose it)**: PQP 61 and PQC 61 both
  carry SELL_HEAVY (buy share 48% / 46%) — they passed on traction +
  volume, and the message says so. BPCATE 76 carries FEW_TRADERS (7).
- **Telegram dry-run verified end-to-end**: all 17 alerts printed as
  exact sendable messages in `smoke-test.log` (score, reasons, FDV /
  reserve / volume / buys-sells / traders, risk flags, GeckoTerminal
  link). Zero live sends — dry-run by design.
- **Honest caveats**: (1) 14% alert rate in a busy 30-min window is
  chatty for a human Telegram channel (~34/hr if sustained) — a
  per-hour cap or a higher Stage-2 bar is a v2 tuning item, not changed
  mid-test. (2) The SAME_NAME_POOLS flag fires on nearly every alert
  because meme names repeat constantly on pump.fun — low-signal as
  implemented; keep or tighten in v2. (3) The test window was busy;
  quieter periods will alert far less (calibration batch 3: 0 of 20
  even reached 50 first-sight).

## Dashboard status
- `web/index.html` + `web/alerts.json` serve correctly (local HTTP check:
  index 200, alerts.json valid). Static site, no build step.
- Deploy: `cd web && vercel --prod` (not done yet — needs Lyso's tap;
  no Vercel project exists for it yet).
- Shows: recent alerts with score + reasons + risk flags, scoring rules,
  last poll time, counts, "read-only screener — no trading" label.
- Never calls CoinGecko from the browser, never embeds a key. Data is the
  snapshot the screener writes each poll.

## Telegram status — LIVE SEND BLOCKED (needs Lyso)
- Dry-run works: `telegram.py` prints the exact message; the screener
  prints it on every alert and sends nothing by default.
- **No live Telegram message has been sent.** A live send needs
  `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` from Lyso via the secure
  vault. No token was invented, no bot was created, nothing was asked for
  in chat. When Lyso supplies them: set the env vars and run with
  `--send-telegram`.
- Message format verified by dry-run output (example pool in
  `telegram.py --help` output / `python3 telegram.py`).

## Repo hygiene — verified
- `grep` for key/token patterns across the tree (excluding `.env.example`
  placeholders): **clean, no matches**.
- `.env.example` contains placeholder values only. No `.env` file exists.
- Local git repo initialised, 1 commit (`4118c20`), 8 files tracked.
  **Not pushed** — parent verifies first, then Lyso taps the push.
- CoinGecko key is never in the repo, env, args or logs. The local runs
  used the Muse connector helper (`--helper`, vault surrogate), not a
  pasted key.

## What is NOT done yet
- [ ] GitHub push (`agungvg/longtail-sol-screener`) — needs Lyso's tap.
- [ ] Dashboard deploy to Vercel — needs Lyso's tap.
- [ ] Live Telegram send — blocked on bot token + chat ID from Lyso.
- [ ] Demo video (max 3 min) — needs the deployed dashboard + a live alert
      (or an honest dry-run walkthrough if no alert fires during the demo).
- [ ] Superteam submit — needs repo + video + live link, Lyso's tap.
- [ ] Longer live run (the screener only proves itself over hours of
      real polls; the 30-min smoke test is the minimum).
