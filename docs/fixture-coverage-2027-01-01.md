# Fixture discovery and historical display audit — 1 January 2027

Baseline dashboard generated 02:43 UTC: 44 predictions, 13 non-predicted fixtures, 3 higher-risk standard tickets. Millwall–Wolverhampton was unpredicted: three recent games per side and no displayed H2H.

Root causes:
- rolling model history is limited to 365 days and display had reused same-league data only; the historic OpenFootball research archive was not queried for display;
- the fixture catalog was assembled solely from forecastable upcoming events, then frozen; late-discovered, live and completed non-predicted events could disappear;
- league allowlist excluded English lower divisions and many other leagues; history collection allocated requests evenly even when an active football league was cold;
- ticket thresholds measured the *joint* probability, not the per-leg probability. Old tickets remain frozen.

Remediation:
- public-domain OpenFootball England JSON season archive is cached in bounded requests, alongside existing European archives. Date-only records are not given fake times or used to train/settle the existing forecast engine. Exact aliases / region scope, score conflicts excluded and cutoff date excluded. Independent individual H2H facts cross-checked from the linked Flashscore, Sky Sports and 11v11 records. No bulk scraping Flashscore; its Terms of Use restrict automated extraction.
- 25 added configured football competition endpoints; no guarantee every provider endpoint reports. All observed fixtures on the Brussels day remain in the catalog even if no prediction is possible. Original forecast membership/order retained; new, timestamped pre-kickoff forecasts append. Never backfill a forecast after kickoff.
- prioritize history for active cold football leagues, allowing a bounded catch-up when unpredicted fixtures remain; larger college scoreboard limit.
- joint-v2 standard tiers: 65%+ / 55–65% / 40–55%; minimum individual model probabilities unchanged (75/65/55). Mandatory outcome-specific validation and distinct fixture constraints unchanged. Existing tickets retained and new qualifying slots may be added before kickoff. Do not equate combined model estimates to actual win rates.

Sources:
- https://www.flashscore.com/match/football/millwall-6uz2cJBL/wolves-j3Azpf5d/h2h/overall/?mid=GWy1gqYj
- https://www.flashscore.com/terms-of-use/
- https://openfootball.github.io/england/
- https://github.com/openfootball/england
- https://www.skysports.com/football/wolverhampton-wanderers-vs-millwall/report/6893172147275716232
- https://www.11v11.com/teams/millwall/tab/opposingTeams/opposition/Wolverhampton%20Wanderers/

No new paid service. The fixture universe is still constrained by available data feeds. Some leagues may lack completed results, odds and calibration samples. A listed fixture without a credible model is not a forecast. 

## Threshold replay

Same 7,091 verified unique results / 4,093 pre-match reconstructed forecasts as the previous rolling replay. The aggressive test (65/50/35 joint lower cutoffs) produced higher-tier 23/72 (31.94%), versus 37/84 (44.05%) baseline; rejected.

The selected narrow change (65/55/40) produced conservative 48/57 (84.21%) vs 37/45 (82.22%), balanced 74/102 (72.55%) vs 81/106 (76.42%), higher 43/83 (51.81%) vs 37/84 (44.05%). Total 165/242 vs 155/235; days with at least one win 40/44 both. Balanced deterioration is a trade-off; no improved daily winning frequency, guarantee, independent policy-validation claim, or ROI. Full comparison: site/data/coverage-policy-replay.json.

All-league discovery also fetches ESPN's all-football scoreboard. Events without an exact competition identity are discoverable and eligible for live score display only, not for model training or ticket selection. Expanded leagues are not covered by this replay; independent calibration is still required.

77 Python tests, Node live-score regression assertions and JavaScript syntax check passed locally.
