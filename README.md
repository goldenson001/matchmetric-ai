# MatchMetric AI

Independent, zero-key sports forecasting application. It runs on Python and GitHub Actions, publishes a static dashboard using GitHub Pages, and has no dependency on ChatGPT, BetIQ, a paid AI endpoint, a database service, or a continuously running computer.

## Website and operations
- Website: https://goldenson001.github.io/matchmetric-ai/
- Automation: https://github.com/goldenson001/matchmetric-ai/actions
- Source: this repository. It is public to use GitHub Free Pages; do not commit secrets or personal data.
- The autonomous workflow runs at 05:17, 11:17, 17:17 and 23:17 UTC; scheduled runner delays are possible. Manually run **Actions → Autonomous sports forecasting → Run workflow** to refresh, if needed.
- The first run fetches current fixtures and backfills a bounded number of single-day history requests for active leagues. Older successful dates are cached; current dates are refreshed on subsequent runs. Full-season open and league schedule sources supplement history where available. Rolling state and locked public forecast ledger are compressed and retained in this repository; daily dashboard snapshots are generated automatically.

## Data and coverage
25 primary league feeds plus independent provider fallbacks across association football, basketball, ice hockey, baseball and American football; active coverage depends on the provider, season, schedule, and sufficient history. See the Data & models screen for actual responses and errors. Public-domain openfootball schedule files and public NBA/NHL league schedule endpoints are independent fallback feeds. Historical data must be recent enough; stale sources cannot generate new forecasts. The German leagues use OpenLigaDB, whose sports database is licensed under ODbL 1.0. Other leagues use ESPN's publicly reachable, **unofficial** scoreboard/news interface. It can change, fail, or have incomplete coverage; the implementation never bypasses access restrictions. Use the site only with data you are entitled to use and review the provider's applicable terms before public/commercial expansion. No paid integrations are required. Model-generated numbers are not bookmaker odds. Only explicitly reported provider moneylines are displayed, with source and observation time.

Football estimates 1X2, double chance, both teams to score, totals, team goals, half-goal handicaps, result+BTTS and correct-score distribution. Other supported sports estimate winners, alternate projected totals, spreads and team totals. Projected lines are not sportsbook lines. Player props, half-time, corners, cards and injury-specific numerical effects need additional verified data and are not fabricated. A match with insufficient history is displayed as unavailable.

## OpenLigaDB attribution
Data from OpenLigaDB (https://www.openligadb.de), licensed under ODbL 1.0 (https://opendatacommons.org/licenses/odbl/1-0/). The OpenLigaDB-derived portion of state/history.json.gz (league prefix ol:) is distributed under ODbL 1.0; the forecast output is a produced work.

## Learning & accountability
- Recent result features (team offense/defense, opponent, venue, head-to-head), empirical-Bayes shrinkage and sport-specific distributions. Five model settings are compared using chronological validation, using only earlier completed fixtures and a conservative six-hour lag.
- The selected setting is tested on a separate chronological holdout. The process repeats on every run with current completed history. A second calibration stage learns a bounded distribution adjustment from previously locked, settled forecasts and selects it using earlier settled forecasts only; later holdout performance is reported separately. Learning can improve or degrade, and actual forecast performance is always shown separately.
- A forecast is frozen before kickoff. Final-score settlement verifies event identity and start, never silently rewrites losing forecasts, and leaves unmatched events unresolved and voids affected research tickets only on explicit cancellation/postponement. Accuracy, Brier score, calibration and per-sport results are computed from the rolling published ledger. These are not verified returns on wagers.
- Three candidate parlay tiers: conservative ≥85% per leg, balanced 80–84.9%, higher risk 70–79.9%. No forced selection if the required distinct events, history or holdout evidence are missing. Duplicate fixtures and shared participants within a ticket are prohibited; an exact market needs at least 20 held-out matches. A team-matched injury/suspension headline excludes a candidate pending verification. Combined probability is an independence approximation, not an observed win rate; a combined price is shown only when every leg has a recent quote from the same provider; the product is not an executable bookmaker offer.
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
