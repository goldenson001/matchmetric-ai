# Whole-ticket policy and midnight schedule — 2026-12-31

## Schedule
GitHub Actions uses Europe/Brussels local time (DST aware): 00:12 for a target publication by 00:30, plus 06:17, 12:17 and 18:17. Runner delays and provider issues can delay publication. Heavy historical research is skipped in the midnight scheduled run; the last verified research remains available. The evening run also locks fixtures starting before 01:00 on the next local day when data are available. These are stored on their own date, not included in today's ticket series.

## Whole-ticket rules
Two distinct fixtures, with no overlapping participants within a ticket series. Standard tiers use a joint product of probabilities: conservative >=70% (each leg >=75%), balanced 55% to <70% (each >=65%), higher risk 40% to <55% (each >=55%). Builder thresholds >=40%, 25% to <40%, 12% to <25%, with per-leg minima 50%, 40%, 30%. The BTTS+win experimental policy uses >=12% joint and >=30% per leg. Evidence is exact-market, exact-outcome and probability-band specific, with >=20 historical observations; a sufficiently populated failed rolling bin is never replaced with favorable historical evidence. Rank disjoint pairs by the product of the lesser of each model probability and its observed historical frequency, then Wilson lower bounds; not a calibrated joint estimator. Up to three tickets per tier. No required daily quota. Previous tickets retain their frozen terms.
 
## Evidence and backtest
Source: [Min Maxxxer European Soccer Database](https://huggingface.co/datasets/minmaxxxer/european-soccer-database-2016-2026), ODbL 1.0; source revision and SHA-256 are in the [aggregate report](../site/data/euro-odds-research.json). Only derived aggregate figures are republished.
2023/24 warmup, 2024/25 development for model choice and evidence, 2025/26 retrospective held-forward test, 00:12 local snapshot, six-hour score embargo, 3,088 forecastable matches over 202 match days across 11 leagues. Same historical opportunities and evidence for each policy. Both fixed models have separately calculated evidence for eight standard markets and all 27 same-match combinations. The production evidence selector chooses the larger sample of overlapping historical bins without looking at outcomes and never adds overlapping sample counts.
 
| Tier | Old policy wins / tickets | New policy wins / tickets |
|---|---:|---:|
| Standard conservative | 164/210 (78.10%) | 216/300 (72.00%) |
| Standard balanced | 151/280 (53.93%) | 284/410 (69.27%) |
| Standard higher risk | 146/345 (42.32%) | 123/238 (51.68%) |
| Builder conservative | 90/141 (63.83%) | 139/243 (57.20%) |
| Builder balanced | 135/417 (32.37%) | 140/415 (33.73%) |
| Builder higher risk | 62/304 (20.39%) | 58/273 (21.25%) |
| BTTS+win experimental | 0/8 | 1/26 (3.85%) |

Standard series: 156/184 eligible match days with >=1 win (legacy), 176/184 (new), with 835 vs 948 tickets. This does not imply a profitable portfolio; tickets have different odds, more entries increase exposure, and the retrospective analysis lacks historical news, lineups, real ticket prices and bookmaker settlement terms. No ROI or future guarantee. The lower conservative hit rate is an explicit coverage/accuracy tradeoff. Historical evidence does not establish a multisport parlay win rate. 

BTTS+win automatic publication is now gated on at least 30 held-out reconstructed tickets and aggregate overconfidence no greater than eight percentage points. The held-forward test failed that gate. The individual combination forecasts remain available, and no existing ticket is deleted. This gate is a prudent safeguard informed by the failed experiment, not an independently validated optimization. Further prospective testing is required.

No additional paid integrations. Swiss and Polish historical records are in the benchmark but ESPN rejected tested live scoreboard IDs; no unsupported live sources are claimed.
