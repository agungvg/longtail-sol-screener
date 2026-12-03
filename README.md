# LongTail SOL Screener

A read-only AI-agent screener for brand-new Solana pools, built on CoinGecko
data. It watches CoinGecko's `new_pools` feed, scores each pool
transparently, re-checks the promising ones minutes later, and alerts
(Telegram) + publishes (dashboard) only the pools that still look
interesting. **No trading, no auto-buy, no wallet — screening only.**

Built for the **Long Tail hackathon (CoinGecko API × Superteam, AI Agents
track)**. Submit by 15 Dec 2026 23:59 UTC. Team: [@agungvg](https://x.com/agungvg).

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
| `TELEGRAM_BOT_TOKEN` | only to send live | Telegram bot token from @BotFather. |
| `TELEGRAM_CHAT_ID` | only to send live | Chat/channel ID that receives the alerts. |

Without the Telegram vars the screener runs in **dry-run** mode: it prints
the exact message it would send and sends nothing. Pass
`--send-telegram` to send live (refuses if the vars are missing).

`--helper PATH` runs against a local CoinGecko connector helper instead of
the env key (used for local development where the key lives in a vault).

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

## Files

| File | What it is |
|---|---|
| `BUILD-BRIEF.md` | Scoring model, thresholds, calibration, design decisions |
| `screener.py` | Poller + scorer + state (`data/store.json`, `data/decisions.jsonl`) |
| `telegram.py` | Telegram message format + Bot API sender (dry-run by default) |
| `web/index.html` | Dashboard (static) |
| `web/alerts.json` | Dashboard data snapshot, written by the screener |
| `docs/screenshots/grid.png` | Dashboard screenshot — Grid view |
| `docs/screenshots/list.png` | Dashboard screenshot — List view |
| `demo-video.mp4` | Demo video, under 3 min (kept out of git) |
| `REPORT.md` | Build report: calibration, smoke test, blockers |
| `.env.example` | Placeholder env vars only — no real keys |

## Honesty notes

- An alert is a flag to look at, not a recommendation to buy. Most new
  Solana pools are noise: in calibration, only 6 of 40 pools would have
  passed the first-sight bar, and Stage 2 alerts strictly fewer.
- CoinGecko Analyst access for this hackathon ends 31 Dec 2026.
- Never commit a real API key or bot token. A leaked CoinGecko key
  disqualifies the hackathon entry.
