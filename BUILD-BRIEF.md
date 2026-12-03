# BUILD-BRIEF — LongTail SOL Screener (v1)

## What this is
A read-only AI-agent screener for brand-new Solana pools, built on CoinGecko
data. It watches CoinGecko's `new_pools` feed, scores each pool
transparently, and alerts (Telegram) + publishes (dashboard) only the pools
that still look interesting minutes after launch. **No trading, no auto-buy,
no wallet, no funds at risk.** The agent's job is triage, not execution.

- Hackathon: Long Tail — CoinGecko API x Superteam, AI Agents track.
- Submit by: 15 Dec 2026 23:59 UTC (= 16 Dec 06:59 WIB). Results 22 Dec.
- Team: @agungvg. Repo (proposed): `agungvg/longtail-sol-screener`.
- CoinGecko data is CORE: every score, alert and dashboard row comes from
  CoinGecko Pro API (Analyst plan) onchain endpoints. Solana only.

## Data sources (all verified with real calls, 2026-12-03)
| Endpoint | Used for | Verified |
|---|---|---|
| `GET /ping` | Health check | `{"gecko_says": "(V3) To the Moon!"}` |
| `GET /simple/price?ids=solana` | SOL price (dashboard context) | SOL $66.83 live |
| `GET /onchain/networks/solana/new_pools` | Discovery: newest ~20 Solana pools | Live, 20 pools/call |
| `GET /onchain/networks/solana/pools/{address}` | Stage-2 re-check of watched pools | Verified: list-then-detail seconds apart matched exactly (name, FDV, reserve, address) for 2 pools |

Pool fields used: `address`, `name`, `pool_created_at`, `fdv_usd`,
`reserve_in_usd`, `base_token_price_usd`, `price_change_percentage`
(m5/m15/m30/h1/h6/h24), `transactions` (buys/sells/buyers/sellers per
window), `volume_usd` (per window), `dex` (e.g. pump-fun, pumpswap,
meteora-damm-v2), `base_token` id.

### What the live data actually looks like (calibration, 2026-12-03 ~15:15 WIB)
- `new_pools` returns pools **~1 minute old**, almost all pump-fun
  micro-caps. Median of 20: FDV ~$1,867, reserve ~$1,354, m5 volume ~$52,
  ~5.5 unique traders. Median m5 price change **-33%** — the launch spike
  collapses within the first minute for most pools.
- Same token name can appear on several distinct pool addresses (e.g. "QI /
  SOL" x3, all different addresses). Dedupe is by **pool address**, never by
  name.
- Scores move fast at 1-minute age (same pool scored 47 then 65 one minute
  apart). Consequence: **a 1-minute-old snapshot is not signal**. Hence the
  two-stage design below.

## Scoring model (transparent, 0–100, auditable)
Every decision is logged to `data/decisions.jsonl` with the full breakdown,
so any score can be re-derived by hand from the stored snapshot.

### Stage 1 — first sight (age < 5 min): RECORD only, never alert
Compute a provisional score from the m5 window, same bands as Stage 2.
Pools with provisional score **>= 40** go on the watchlist (max 5 per poll,
highest first — this bounds detail calls). Everything else is recorded as
`seen, skipped` with its score. The watch bar is deliberately lower than the
alert bar: Stage 1 only decides which pools deserve a second look; the
alert decision is Stage 2.

### Stage 2 — re-check (age 5–30 min): ALERT only here
Re-fetch the pool via the detail endpoint and re-score on the **m15**
window (a second, later observation of the same pool). Alert iff:
- Stage-2 score **>= 60**, AND
- no hard veto.

### Score bands (same for both stages; window = m5 in Stage 1, m15 in Stage 2)
| Component | Max | Bands |
|---|---|---|
| Liquidity (reserve_usd) | 25 | >=$5,000: 25; >=$2,000: 18; >=$1,000: 12; >=$500: 6; else 0 |
| Traction (unique traders) | 20 | >=20: 20; >=10: 14; >=5: 8; >=3: 4; else 0 |
| Buy pressure (buys/(buys+sells), min 10 trades) | 20 | >=0.65: 20; >=0.55: 12; >=0.45: 6; else 0 |
| Volume (window) | 20 | >=$1,000: 20; >=$300: 14; >=$100: 8; >=$50: 4; else 0 |
| Momentum (price change %) | 15 | >=+10%: 15; >=0%: 8; >-20%: 3; else 0 |

### Hard vetoes (Stage 2 — any one blocks the alert)
- Reserve < $300 at re-check (liquidity gone).
- Reserve collapsed > 80% vs first sight (rug / liquidity pull).
- m15 price change < -50% (already dumped).
- m15 unique traders < 3 (no real crowd).

### Risk flags (shown on every alert, never hidden)
- `LOW_LIQUIDITY`: reserve < $1,000.
- `FEW_TRADERS`: unique traders < 10.
- `SHARP_PUMP`: price change >= +50% in the window (could be a spike).
- `SELL_HEAVY`: buy share < 0.5 despite passing score.
- `MICRO_FDV`: FDV < $5,000.
- `SAME_NAME_POOLS`: another pool with the same token name was seen
  (copycat / multi-pool token).

### Calibration (real data, model above, first-sight m5 numbers)
- Sample 1 (2026-12-03 ~15:15 WIB, 20 pools): **1 of 20 would alert**
  (QOOMER / SOL, 85 — FDV $17,159, reserve $30,973, 82 traders, m5 vol
  $8,720). Rest scored 10–57 or vetoed.
- Sample 2 (~1 min later, 20 pools): **5 of 20 would alert**
  (PQC 63, PQB 85, SXSN 65, Daniel 79, QCOOKED 64).
- Combined: **6 of 40 = 15%** — a minority, not zero, not everything.
  Stage 2 (re-check at 5–30 min + vetoes) will alert strictly fewer than
  the first-sight rate, because most early leaders collapse or get vetoed.
- Batch variance is real: a third batch (smoke-test poll 1) topped out at
  49/100 with 0 pools >= 50 — most minutes produce only dust. That is why
  the watch bar was set at 40 (not 50) after that poll: Stage 1 is only a
  cheap gate for a second look, the alert bar stays at 60.

## Poller behaviour
- Poll every 5 min: 1 `new_pools` call + up to 5 detail calls (watchlist
  only). ~6 calls / 5 min ≈ 72 / hour. On 429: back off, log, do not loop.
- Dedupe by pool address. Persist to `data/store.json` (seen pools +
  alerts) and `data/decisions.jsonl` (every scoring decision).
- Pool lifecycle: `seen` -> `watching` (Stage 1 >= 50) -> `alerted`
  (Stage 2 >= 60, no veto) | `dropped` (vetoed / score < 60 at re-check)
  | `expired` (age > 30 min, never alerted).
- A pool alerts at most once.

## Telegram
- `telegram.py`: Bot API `sendMessage`, `TELEGRAM_BOT_TOKEN` +
  `TELEGRAM_CHAT_ID` from env only. Never hardcoded, never logged.
- Default mode is **dry-run**: prints the exact message, sends nothing.
  Live send is blocked until Lyso supplies a bot token + chat ID via the
  secure vault.
- Message: pool name, score, reason bullets, FDV / reserve / volume /
  buys-sells / traders, DEX, age, risk flags, GeckoTerminal pool link,
  "read-only screener, not financial advice".

## Dashboard (`web/`)
- **Stack choice: plain static HTML + JS, no framework, no build step.**
  Justification: the dashboard shows a snapshot (`alerts.json`) the
  screener generates; it needs no server, no secrets, and no runtime
  CoinGecko calls from the browser. It deploys to Vercel as a static site
  (`vercel --prod` from `web/`) with zero config, and the same files open
  locally by double-click. A Next.js app would add a build, a framework
  and a failure surface for a page that renders one JSON file.
- Shows: recent alerts (score + reason + risk flags), scoring rules,
  last poll time, pool count seen/watched/alerted, and a clear
  "read-only screener — no trading" label. Data: `web/alerts.json`,
  a snapshot copied from the screener's store (documented in README;
  refresh = re-run screener + copy + redeploy).
- Never calls CoinGecko from the browser, never embeds a key.

## Repo hygiene
- `.env.example`: placeholder values only (`COINGECKO_API_KEY`,
  `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).
- `.gitignore`: `.env`, `data/` (store + decisions log), `__pycache__`.
- No key/token in the tree — verified with grep before handoff.
- Python stdlib only (`urllib`) — no new dependencies.

## What v1 is NOT
- No trading, no swap, no wallet, no signing.
- No live Telegram send (blocked on token + chat ID from Lyso).
- No auto-refreshing dashboard (snapshot-based in v1).
- No video, no GitHub push, no Superteam submit — all need Lyso's tap.
