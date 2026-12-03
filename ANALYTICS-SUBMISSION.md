# Analytics, Data & Media — Submission Pack (Long Tail Hackathon)

**Track:** Long Tail: Analytics, Data & Media with Coingecko Data
**Listing:** https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data/
**Deadline:** 15 Dec 2026 23:59 UTC (16 Dec 06:59 WIB) · Results: 22 Dec 2026
**Prizes:** 1st $3,000 / 2nd $2,000 / 3rd $1,250 USDC + 1-year CoinGecko API Lite plan; 4th/5th Analyst plan only.

> ⚠️ **ELIGIBILITY WARNING — read before submitting.** The Analytics track
> rules say: "One project, one track. A team may enter several tracks with
> different projects" and list "one project entered in several tracks" under
> "Not considered for prizes". This entry is the SAME repo/product as the
> already-submitted AI Agents entry (LongTail SOL Screener), reframed for
> Analytics with ONE genuine new feature (the "What happened next" outcomes
> section, built 3 Dec 2026). That new feature is real and described in the
> README, but a judge may still rule it the same project in two tracks.
> Lyso decides whether to submit this. Do not submit blind.

## Copy-paste fields

**Link to Your Submission (live app):**
https://longtail-sol-screener.vercel.app/

**Public GitHub repository:**
https://github.com/agungvg/longtail-sol-screener

**Project name:**
LongTail SOL Screener — Outcomes

**One-line pitch:**
A Solana new-pool research dashboard that shows what happened next: of 120 new pools, which held up minutes after launch and which died — every number traced to the logged CoinGecko data.

**Description (analytics-framed):**
LongTail SOL Screener is a read-only research dashboard for brand-new Solana pools, built on CoinGecko data. It polls CoinGecko's new_pools feed every 5 minutes, scores each pool transparently (liquidity, traction, buy pressure, volume, momentum), and re-checks the promising ones minutes later. The Analytics feature is the "What happened next" outcomes section: from the screener's own decision log it shows the full funnel (120 pools seen → 75 skipped → 45 watched → 34 re-checked → 17 alerted, 17 dropped), how each re-checked pool's reserve moved between first sight and re-check (4 of 34 had already lost over 80%), and a medians comparison proving the filter separates — alerted pools held ~2× the reserve and volume of dropped ones, with median price move +76.6% against −24.8%. Every figure is computed from logged decisions, with the method and limits stated on the page: a minutes-later window, not a 7/30-day survival study. No trading, no auto-buy, no wallet — a tool for reading the market, not trading it.

**What role does CoinGecko API play:**
CoinGecko data is core: the screener polls GET /onchain/networks/solana/new_pools for new Solana pools and GET /onchain/networks/solana/pools/{address} for re-checks. Every score, alert reason and outcomes figure is computed from those two endpoints, and the data is attributed wherever it is shown.

**How does your project use Solana:**
It analyses Solana onchain data: brand-new Solana pools on Raydium / PumpSwap / Pump.fun / Meteora, discovered through CoinGecko's Solana onchain endpoints. Read-only research over Solana pool data — no wallet, no transaction.

**Team members' X handles:**
@Agv992

**Demo video (≤3 min, YouTube / Loom / X link):**
TODO — Lyso posts demo-video-analytics.mp4 on X himself (like the AI Agents video) and pastes the tweet URL here. File: ~/workspace/hackenproof/long-tail/screener/demo-video-analytics.mp4 (kept out of git; do NOT upload it anywhere without his say-so).

**Tweet Link (optional):**
Same X post as the demo video, once posted.

**Feedback on building with CoinGecko API (optional):**
Building with the CoinGecko API was smooth — the docs were clear, the Analyst plan covered our polling comfortably, and the onchain new_pools + pool detail endpoints were reliable. A websocket or push feed for new pools would make real-time screeners even better.

**Anything Else? (optional):**
—

**Confirmation checkbox:** tick "I confirm that I have reviewed the scope of this track..." at submit time.

## What is new for this track (README, "What was built from 1 Dec")

The whole screener was built 1–3 Dec 2026 during the hackathon window. The
Analytics-track feature, built 3 Dec 2026: the "What happened next"
outcomes section — `compute_outcomes.py` (decision log → `web/outcomes.json`)
plus the dashboard section (funnel, reserve-change buckets, alerted-vs-dropped
medians table, method note). The AI Agents entry does not have this section.

## Checklist before submitting

- [ ] Live dashboard shows the "What happened next" section (verify on https://longtail-sol-screener.vercel.app/)
- [ ] demo-video-analytics.mp4 recorded (≤3 min) and posted on X by Lyso; URL pasted above
- [ ] README has the Analytics section + "How CoinGecko API is used" + "How Solana is used" + screenshots (grid / list / outcomes)
- [ ] No secrets in repo (grep: no API key, no bot token; .env.example placeholders only)
- [ ] Lyso has read the eligibility warning above and still wants to submit
