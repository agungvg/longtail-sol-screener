# LongTail SOL Screener

A read-only AI-agent screener for brand-new Solana pools, built on CoinGecko
data. It watches CoinGecko's `new_pools` feed, scores each pool
transparently, re-checks the promising ones minutes later, and alerts
(Telegram) + publishes (dashboard) only the pools that still look
interesting. **No trading, no auto-buy, no wallet — screening only.**

Built for the **Long Tail hackathon (CoinGecko API × Superteam, AI Agents
track)**. Submit by 15 Dec 2026 23:59 UTC. Team: [@agungvg](https://x.com/agungvg).

Also entered in the **Analytics, Data & Media track** — see
[Analytics: what happened next](#analytics-what-happened-next) below. The
Analytics entry is the same dashboard plus a new outcomes-research feature
built for that track; it is not a re-skin of the AI Agents entry.

## How it works

1. **Poll** CoinGecko `GET /onchain/networks/solana/new_pools` every 5 min.
2. **Stage 1 — first sight** (pool < 5 min old): provisional 0–100 score
   from the 5-min window. Score ≥ 40 → watchlist (max 5 new pools per poll).
   Nothing alerts here.
3. **Stage 2 — re-check** (pool 5–30 min old): re-fetch the pool via
   `GET /onchain/networks/solana/pools/{address}`, re-score on the 15-min
   window. Alert only at score ≥ 60 with no hard veto (reserve < $300,
   reserve collapsed > 80% vs first sight, 15-min change < −50%, or < 3
   traders).
4. **Alert**: Telegram message with score, plain-language reasons, FDV /
   reserve / volume / buys-sells / traders, risk flags and a GeckoTerminal
   link. The dashboard snapshot (`web/alerts.json`) updates on every poll.

Scoring bands, vetoes, risk flags and the live-data calibration are in
[BUILD-BRIEF.md](BUILD-BRIEF.md). Every scoring decision is logged to
`data/decisions.jsonl` with its full breakdown, so any score can be
re-derived by hand.

## Quick start

```bash
cp .env.example .env   # fill in your own keys, never commit .env
python3 screener.py --once            # one poll cycle, Telegram dry-run
python3 screener.py --run --interval 300 --duration 1800   # 30-min run
```

Python 3.10+, stdlib only — no dependencies to install.

## Environment variables

| Variable | Required | What it is |
|---|---|---|
| `COINGECKO_API_KEY` | yes (unless `--helper`) | CoinGecko Pro API key (Analyst plan). Header `x-cg-pro-api-key`. |
| `TELEGRAM_BOT_TOKEN` | only to send live (legacy) | Telegram bot token from @BotFather. Not needed when `--telegram-helper` is used. |
| `TELEGRAM_CHAT_ID` | only to send live | Chat/channel ID that receives the alerts (462201993 for Lyso). |

Without the Telegram vars the screener runs in **dry-run** mode: it prints
the exact message it would send and sends nothing. Pass
`--send-telegram` to send live (refuses if the chat id is missing).

`--helper PATH` runs against a local CoinGecko connector helper instead of
the env key (used for local development where the key lives in a vault).
`--telegram-helper PATH` does the same for Telegram: sends go through the
vault-backed connector helper (`custom.telegram-longtail`), so the bot
token never enters env, files, or logs. The live cron uses both helpers.

## Live alerting

A cron runs every 5 minutes (see `TELEGRAM-CRON.md`):

```bash
cd ~/workspace/hackenproof/long-tail/screener
TELEGRAM_CHAT_ID=462201993 python3 screener.py --once --send-telegram \
  --helper ~/workspace/custom-connectors/custom.coingecko/bin/coingecko.py \
  --telegram-helper ~/workspace/custom-connectors/custom.telegram-longtail/bin/telegram_longtail.py
```

## Dashboard

`web/` is a plain static site — no framework, no build step, no secrets.
It renders `web/alerts.json`, the snapshot the screener writes on every
poll. It never calls CoinGecko from the browser.

```bash
cd web && python3 -m http.server 8000   # local preview: http://localhost:8000
# deploy to Vercel as a static site:
cd web && vercel --prod
```

Refresh = re-run the screener (it rewrites `web/alerts.json`) + redeploy.

Live: https://longtail-sol-screener.vercel.app/

### What's new

- **Grid / List toggle** — the alert feed switches between the card grid
  (score ring gauges, buy/sell split bars) and a compact List view (one
  row per alert, reasons behind a Detail expander). The choice is saved in
  the browser, so it sticks across reloads.
- **Per-pool price chart** — every alert has a live GeckoTerminal price
  chart (15-min candles, dark theme). In Grid view click **Chart** on a
  card; in List view open **Detail**. The chart iframe is only created when
  you open it, so the page stays light.
- **Mobile fixes** — in List view the token name is a link to the pool and
  the GeckoTerminal button is fully visible (it used to be clipped to a
  lone arrow).

### Analytics — what happened next

The dashboard is also a research tool: a **"What happened next"** outcomes
section shows what actually happened to the pools this run watched, between
first sight (Stage 1, 5-min window) and re-check (Stage 2, 15-min window,
median 6.4 minutes later). It answers the question the alert feed cannot:
*did the filter separate the pools that held up from the ones that died?*

From the 30-minute smoke-test run (2026-12-03 08:20–08:47 UTC, 6 polls,
120 pools seen, 154 decisions logged):

- **Funnel:** 120 seen → 75 skipped at first sight → 45 watched →
  34 re-checked → **17 alerted, 17 dropped**, 11 still watching.
- **Reserve change, first sight → re-check (n=34, median −0.2%):**
  4 pools collapsed over 80%, 1 down 50–80%, 15 down 0–50%, 6 unchanged,
  8 grew.
- **Alerted vs dropped at re-check (medians):** alerted pools held $2,808
  reserve / $704 volume / 16 traders / +76.6% price change; dropped pools
  held $1,492 / $390 / 12 / −24.8%. The filter separates — about 2× the
  reserve and volume, and opposite price direction.
- **Why the 17 dropped:** 6 hit a hard veto (reserve under $300, 15-min
  change under −50%, reserve collapsed over 80% — one pool can trip
  several), 11 scored below 60 with no veto.

Every number is computed from `data/decisions.jsonl` by
`compute_outcomes.py` (stdlib only), which writes `web/outcomes.json`;
the dashboard renders that file. Recompute it any time with:

```bash
python3 compute_outcomes.py   # rewrites web/outcomes.json from the log
```

Honest limits, stated on the dashboard itself: this is a **minutes-later**
outcome window, not a 7- or 30-day survival study — that needs a longer
run. There is no by-DEX breakdown because the decision log does not record
DEX per decision. Nothing is estimated or backfilled.

Outcomes section:

![Outcomes — what happened next](docs/screenshots/outcomes.png)

### Screenshots

Grid view:

![Grid view](docs/screenshots/grid.png)

List view:

![List view](docs/screenshots/list.png)

### Demo video

`demo-video.mp4` (2:01, 1280×720, English voiceover) — dashboard
walkthrough, Grid/List toggle, per-pool chart, Telegram alert format, and
README tour. Note: the chart frame is empty in the recording because the
machine that recorded it had no internet access at the time — the chart
itself is a live GeckoTerminal embed and loads when online. The video file
is kept out of the repo; upload it (e.g. YouTube unlisted) and paste the
link in the submission.

`demo-video-analytics.mp4` (Analytics track, kept out of git) — same
dashboard, analytics-focused: the "What happened next" outcomes section,
the funnel, the reserve-change buckets, and the alerted-vs-dropped
comparison, with the honest limits stated on camera.

## How CoinGecko API is used

CoinGecko data is the core of the product — every number on the dashboard
traces to it:

- `GET /onchain/networks/solana/new_pools` — the feed of brand-new Solana
  pools, polled every 5 minutes.
- `GET /onchain/networks/solana/pools/{address}` — pool detail for the
  Stage-2 re-check (reserve, volume, buys/sells, traders, price change).
- Every score, every alert reason, every outcomes figure is computed from
  those two endpoints. The dashboard itself never calls CoinGecko from the
  browser; it renders snapshots the screener wrote. Data is attributed
  wherever it is shown ("Data: CoinGecko Pro API (Analyst plan)").

## How Solana is used

The product screens **Solana onchain data**: brand-new Solana pools on
Raydium / PumpSwap / Pump.fun / Meteora, discovered through CoinGecko's
Solana onchain endpoints. No wallet connection, no transaction, no
trading — it is a read-only research and monitoring tool over Solana
pool data.

## What was built from 1 Dec 2026

The whole screener was built 1–3 Dec 2026 during the hackathon window:
polling + two-stage scoring + Telegram alerts + dashboard (Grid/List
views, score gauges, buy/sell split bars, per-pool GeckoTerminal charts).
The **Analytics-track feature** — the "What happened next" outcomes
section (`compute_outcomes.py` + `web/outcomes.json` + dashboard section)
— was built 3 Dec 2026 for the Analytics, Data & Media track.

## Files

| File | What it is |
|---|---|
| `BUILD-BRIEF.md` | Scoring model, thresholds, calibration, design decisions |
| `screener.py` | Poller + scorer + state (`data/store.json`, `data/decisions.jsonl`) |
| `compute_outcomes.py` | Outcomes snapshot: `data/decisions.jsonl` → `web/outcomes.json` |
| `telegram.py` | Telegram message format + Bot API sender (dry-run by default) |
| `web/index.html` | Dashboard (static) |
| `web/alerts.json` | Dashboard data snapshot, written by the screener |
| `web/outcomes.json` | Outcomes data snapshot, written by `compute_outcomes.py` |
| `docs/screenshots/grid.png` | Dashboard screenshot — Grid view |
| `docs/screenshots/list.png` | Dashboard screenshot — List view |
| `docs/screenshots/outcomes.png` | Dashboard screenshot — Outcomes section |
| `demo-video.mp4` | Demo video, under 3 min (kept out of git) |
| `demo-video-analytics.mp4` | Analytics demo video, under 3 min (kept out of git) |
| `REPORT.md` | Build report: calibration, smoke test, blockers |
| `.env.example` | Placeholder env vars only — no real keys |

## Honesty notes

- An alert is a flag to look at, not a recommendation to buy. Most new
  Solana pools are noise: in calibration, only 6 of 40 pools would have
  passed the first-sight bar, and Stage 2 alerts strictly fewer.
- CoinGecko Analyst access for this hackathon ends 31 Dec 2026.
- Never commit a real API key or bot token. A leaked CoinGecko key
  disqualifies the hackathon entry.
