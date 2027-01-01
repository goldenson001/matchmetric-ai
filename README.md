# MatchMetric AI

Independent, zero-key sports forecasting application. It runs on Python and GitHub Actions, publishes a static dashboard using GitHub Pages, and has no dependency on ChatGPT, BetIQ, a paid AI endpoint, a database service, or a continuously running computer.

## Website and operations
- Website: https://goldenson001.github.io/matchmetric-ai/
- Automation: https://github.com/goldenson001/matchmetric-ai/actions
- Source: this repository. It is public to use GitHub Free Pages; do not commit secrets or personal data.
- The autonomous workflow runs at 00:07, 00:37 and hourly at :17 Europe/Brussels local time (midnight run targets 00:30 publication); scheduled runner delays are possible. Manually run **Actions → Autonomous sports forecasting → Run workflow** to refresh, if needed.
- The first run fetches current fixtures and backfills a bounded number of single-day history requests for active leagues. Older successful dates are cached; current dates are refreshed on subsequent runs. Full-season open and league schedule sources supplement history where available. Completed-results training history is rolling; all published match forecasts, all standard parlays and all builder tickets are retained in date-sharded compressed archives. Legacy state is preserved as the migration seed; the day archive overrides its result updates. Daily dashboard snapshots and a browsable archive index are generated automatically.

## Data and coverage
25 primary league feeds plus independent provider fallbacks across association football, basketball, ice hockey, baseball and American football; active coverage depends on the provider, season, schedule, and sufficient history. See the Data & models screen for actual responses and errors. Public-domain openfootball schedule files and public NBA/NHL league schedule endpoints are independent fallback feeds. Historical data must be recent enough; stale sources cannot generate new forecasts. The German leagues use OpenLigaDB, whose sports database is licensed under ODbL 1.0. Other leagues use ESPN's publicly reachable, **unofficial** scoreboard/news interface. It can change, fail, or have incomplete coverage; the implementation never bypasses access restrictions. Use the site only with data you are entitled to use and review the provider's applicable terms before public/commercial expansion. No paid integrations are required. Model-generated numbers are not bookmaker odds. Only explicitly reported provider moneylines are displayed, with source and observation time.

Football estimates 1X2, double chance, both teams to score, totals, team goals, half-goal handicaps, result+BTTS and correct-score distribution. Other supported sports estimate winners, alternate projected totals, spreads and team totals. Projected lines are not sportsbook lines. Player props, half-time, corners, cards and injury-specific numerical effects need additional verified data and are not fabricated. A match with insufficient history is displayed as unavailable.

## OpenLigaDB attribution
Data from OpenLigaDB (https://www.openligadb.de), licensed under ODbL 1.0 (https://opendatacommons.org/licenses/odbl/1-0/). The OpenLigaDB-derived portion of state/history.json.gz (league prefix ol:) is distributed under ODbL 1.0; the forecast output is a produced work.

## Learning & accountability
- Recent result features (team offense/defense, opponent, venue, head-to-head), empirical-Bayes shrinkage and sport-specific distributions. Five model settings are compared using chronological validation, using only earlier completed fixtures and a conservative six-hour lag.
- The selected setting is tested on a separate chronological holdout. The process repeats on every run with current completed history. A second calibration stage learns a bounded distribution adjustment from previously locked, settled forecasts and selects it using earlier settled forecasts only; later holdout performance is reported separately. Learning can improve or degrade, and actual forecast performance is always shown separately.
- A forecast is frozen before kickoff. Final-score settlement verifies event identity and start, never silently rewrites losing forecasts, and leaves unmatched events unresolved and voids affected research tickets only on explicit cancellation/postponement. Accuracy, Brier score, calibration, per-market and per-sport results are computed from all retained locked forecasts. Standard and builder ticket outcomes are tracked separately by tier. These are not verified returns on wagers.
- New two-leg standard ticket tiers: conservative ≥70% combined estimate (minimum 75% each leg), balanced 55–<70% (minimum 65% each), higher risk 40–<55% (minimum 55% each). These are model product bands, not measured success rates. Builder thresholds: 40%, 25%, 12% combined; minimum legs 50%, 40%, 30%. Archived tickets retain their original per-leg thresholds. No forced selection if the required distinct events, history or holdout evidence are missing. Duplicate fixtures and shared participants within a ticket are prohibited; an exact market needs at least 20 held-out matches. A team-matched injury/suspension headline excludes a candidate pending verification. Combined probability is an independence approximation, not an observed win rate; a combined price is shown only when every leg has a recent quote from the same provider; the product is not an executable bookmaker offer.
- Duplicate cross-provider results are consolidated; conflicting scores are excluded from training, while raw source records remain archived. Match-result accuracy and Brier are separate from pooled market diagnostics. News headline evidence appears with source links. Unverified article sentiment does not arbitrarily change numeric probabilities.

## Optional language AI
The statistical learning engine is fully functional without an LLM. If explicitly desired, set repository variable `ENABLE_LLM=true` and secret `GEMINI_API_KEY` in GitHub Actions settings; optionally set `GEMINI_MODEL`. It summarizes retrieved data-quality context only and never modifies probabilities. Review the provider's quota and billing terms before enabling. No secrets are stored in this repository or exposed to the browser.

## Local use
Python 3.12+ and a modern browser; standard library only.
```bash
python -m unittest discover -s tests -v
python -m engine.run
python -m http.server 8000 --directory site
```
Open http://localhost:8000. Initial backfill may take several minutes; Internet access to upstream endpoints is necessary. A provider failure is surfaced, not silently replaced by synthetic matches. The test cases are synthetic fixtures for verifying correctness only, never production content.

## Runtime boundaries
This is an independently hosted informational sports analytics dashboard, not a bookmaker, broker, betting account or guaranteed profit system. Free hosting and runner policies can change. GitHub may disable public-repository schedules after prolonged inactivity, so check the Actions dashboard if updates stop. No financial transactions are performed.

## Same-match builders and all-time archive (v1.2)
- Football builders enumerate 25 predefined result/double-chance + BTTS/total-goal combinations using a single score matrix. Joint probability is evaluated directly, not the product of individual same-match probabilities. Older matches retain their original forecast; any added builder has a separate pre-kickoff timestamp, model version and locked probability. Basketball and other joint-market builders are intentionally unsupported until their score distributions are independently validated.
- Two-match research tickets may contain one combination per distinct fixture. Each candidate requires seven earlier team games per side, at least 20 held-out fixtures for that exact combination, a current confirmed fixture and no matched injury uncertainty flag. New builder tiers use combined two-fixture estimates (40%+, 25–<40%, 12–<25%), with minimum individual combination probabilities of 50%, 40%, and 30%, respectively. Candidate probabilities are estimates, not proven win rates.
- Fair decimal = 1 / probability; it is not an executable bookmaker quote. The two-fixture combined estimate assumes independence across fixtures only. No ticket is forced. No bookmaker selection, bet submission, wager tracking, or payment functionality.
- Archive dates contain the complete locked market groups, component forecasts, scores, settlement metadata, source evidence and all published tickets. Every published outcome is retained, whether won, lost, void or pending. No automatic 90-day deletion. The source-training archive still rolls at 365 days, and genuine pre-launch predictions cannot be reconstructed. Older unmatched results may remain pending. Compressed, per-day public archives are loaded lazily; modern browsers must support gzip decompression. GitHub Pages and repository quotas still apply; storage usage is reported.
- Optional extra bookmaker prices: [The Odds API free Starter plan](https://the-odds-api.com/) (500 credits/month at the time of this update). Configure **only a free-tier key** as GitHub Actions secret `THE_ODDS_API_KEY` and repository variable `ENABLE_FREE_ODDS=true`. No subscription is created by the application. This supplement uses one region and one moneyline market, at most three requests per run and a conservative 350-request local monthly ceiling; it stops if the API reports 25 or fewer credits remaining. The app does not fetch same-game quotes from this endpoint. Quota reporting is not a billing guarantee, particularly if a key is shared or a workflow is interrupted. API credentials are not exposed in logs or source. No key is required for basic forecasting.
- [football-data.org](https://www.football-data.org/pricing) has a free registration-required plan (delayed scores, 12 competitions and basic data); detailed odds, lineups, cards and corners are not on its free tier. No account or license is assumed. The active no-key providers remain the primary data feeds.

Deployment is noncommercial informational analysis; no paid services or betting transactions are enabled. See [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) and [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage).

### v1.3: independent evidence and historical expansion

- Forecast and ticket records are immutable. If the same provider changes kickoff with unchanged participants, the previous unsettled record is superseded, its tickets voided, and a fresh pre-event forecast may be created. Participant conflicts are rejected.
- Ticket eligibility requires a separate outcome-specific confidence bin with at least 20 held-out observations; the observed success and Wilson lower confidence bound must clear the documented tolerances. Adjusted calibration powers do not inherit unadjusted evidence. No ticket is forced. These screening rules do not guarantee ticket success or betting value.
- Historical football archive backfills to 2010 if the pinned OpenFootball source supplies it. Other score-only research imports: nflverse (CC BY 4.0, schedules by Lee Sharpe), FiveThirtyEight (CC BY 4.0; game information from Basketball-Reference), and Retrosheet. Imports and historical research are separate from live settlement. NBA archive is old, not a current form feed.
- The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711.
- Run `python backtest.py state/history.json.gz replay.json` for the offline rolling replay; `site/data/rolling-replay.json` captures the frozen 3,497-result replay, with input SHA-256 and per-market metrics. This is a counterfactual approximation, not historical betting ROI, and lacks original historical odds, news, or fixture snapshots.
- `python -m engine.multisport --limit 5` and `python -m engine.multisport_research` backfill and test additional sports under a calendar-date availability lag. Imports are bounded, source-attributed, and cache validated results. No paid resources are required.

### v1.4 combination explorer and daily ticket series
- Six explicitly labeled BTTS outcomes: home win, away win, home/draw, away/draw, either team wins, and over 2.5. Joint score-matrix probabilities, never products of overlapping same-match outcomes.
- Standard and builder cohorts publish up to three unique tickets per tier; the BTTS+win experimental cohort publishes up to three two-fixture tickets if each leg clears qualification and 30%, and the two-leg model estimate is at least 12%. Live BTTS+win tickets additionally require at least 30 held-out reconstructed ticket observations and no more than eight percentage points of aggregate overconfidence; individual match combination predictions remain visible even if the ticket policy fails. No shared participant within a series; separate series may overlap. No forced tickets. Archived first slots are retained.
- Model-specific, recent held-out OpenFootball confidence bins can supplement sparse live evidence only for exactly matching league/model. An adequate but failing rolling bin cannot be overridden. Never merge historical score records into live settlements. Additional evidence attached to frozen forecasts retains original probabilities and timestamped provenance.
- Daily portfolio reports the observed fraction of completed ticket-days with at least one winning ticket (not profit). A daily winning ticket can coexist with losses.
- Offline replay retains prior frozen metrics in `site/data/rolling-replay-v1-3.json`; newer results in `site/data/rolling-replay.json`. Historical data lacks quotes, lineup/news archives and settlement rule details. No bookmaker prices are fabricated.

### Frozen daily edition and live results
The first successful Brussels-day publication locks match membership, market probabilities and ticket membership for that edition. Later scheduled jobs update settlement and provider observations; they do not insert new daily predictions or tickets. At 00:12 the next daily run begins, targeting publication by 00:30. Failed rollover retains the last valid edition. Each match card shows available same-league last-five results and up to five head-to-head scores (missing records are explicitly labelled). Browser-side ESPN public scoreboard observations refresh about every 60 seconds during a visible tab, only around kickoff and up to 24 hours after, with exact event/team identity or strict unique alias matching. OpenLigaDB is polled for verified final scores. No odds credits or new paid services are required. Provider failure, delayed scores, alias mismatches and unsupported live coverage may leave a fixture awaiting a score. Browser-observed finals are provisional until the scheduled ledger settlement; no browser observations alter official performance.

For college basketball, the previous completed season is imported once from SportsDataverse for display-only head-to-head and recent scores. The current model and frozen forecast probabilities are unchanged. Supplemental history can fill genuine pre-forecast records missing from an older frozen context; never assume five matches exist.

### Expanded match markets (research)
The match explorer groups original score forecasts, 73 extra goal-distribution
outcomes (joint result/total, BTTS/total, double chance/BTTS, clean sheets,
win-to-nil, margin, parity), and separate statistical markets when evidence
exists. The extra score markets use the exact frozen builder distribution.
ESPN public soccer match summaries (unofficial, not a guaranteed feed) are
collected with a bounded per-run request cap and cached. The parser requires
exact match/team IDs, kickoff, final regulation status, verified final score,
and explicit numerical fields; absent fields remain missing. Recent team and
league data support HT/FT, half-time and second-half goals, corners, shots,
shots on target, yellow/red cards, fouls and offsides. The statistical model
requires >=20 prior same-league games and >=5 recent matches for each side,
with a six-hour embargo and capped recent H2H weighting when available.
Player estimates require a provider-reported starting eleven and >=5 observed
previous starts with explicit player-level data (goal, assist, shot on target).
They are conditional on starting and are not estimates of participation.
Every extra market carries a separate pre-start timestamp; previous
probabilities are immutable, and separate actuals require the correct match
statistics. Missing actuals remain pending. Research-only markets never enter
the existing automated ticket policy. The Data & models page displays actual
coverage, a chronological statistical research replay, and the published
score-market replay (512 Championship 2025/26 forecasts). No claim of
calibration, profit, or coverage of every player/league.


### Public readiness and notifications (2027-01-01)

See [public launch audit and setup](docs/public-readiness.md). The notifications
page shows newly published forecast editions, ticket publication and recorded
ticket status changes, verified final scores, and provisional score changes
seen by the open browser. Read state is stored only locally. No OS/background
push or live in-play betting model is supplied. Optional Telegram posting is
disabled unless configured with GitHub Actions secrets and an enable variable.
The independent deploy must succeed before a neutral digest is sent.

### Phase 2: independent model research and operational health

The Performance view separates historical challenger results, prospective
frozen challenger evaluation, strict same-time price comparisons, corner-mega
policy reconstruction and missing settlement/edition health. See
[phase 2 research and limitations](docs/development-phase-2.md).

### Phase 3 launch hardening

See [public-launch hardening](docs/development-phase-3.md) for verified
settlement, competition identity, scheduling, in-play research, Telegram
diagnostics and public-use limitations. The conventional Telegram token
secret may fall back to the existing DEMETRICSBOT secret; a channel destination
and opt-in are still required.
