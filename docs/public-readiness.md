# Public-launch review — 2027-01-01

## Scope and measured baseline
Before this release, the 14:44:55 UTC snapshot reported 77 forecasts, 26
discovered fixtures without forecasts, 113 settled match forecasts, 51.3%
match-result accuracy (58/113), and 58.9% accuracy across 1,539 correlated
market groups. Market-group accuracy is not a ticket win rate. In the 80–90%
bucket, 83 market groups averaged 84.2% estimated probability and 72.3%
observed frequency. Basketball moneyline comparisons: 30 settled observations,
model 53.3% versus reported-price baseline 70.0%; Brier 0.3132 versus 0.1908.
Odds may be observed later than the forecast, so this is not a same-time
benchmark. Seven recorded tickets were still pending; profit is unverified.

The frozen rolling replay (site/data/rolling-replay.json) includes 7,091
deduplicated completed results, 4,093 historical forecasts, 64.06% result
accuracy versus 61.74% frequency baseline, Brier 0.21085 versus 0.22905. It is
a past results-only counterfactual, not a new backtest of the adaptive
price-based or corner-mega ticket strategy. Prior ticket replay n=280
(two-fixture policy); historical quote coverage is incomplete. The corner
market replay used paired corner observations, 131 tests per combination in
the pre-release snapshot, but there is no independent whole-ticket 5–8-leg
performance or verified corner-combo bookmaker price. Never infer profit.

## Changes
- Null/malformed scoreboard records, optional links and quotes are isolated;
  provider error bodies are not published. Two leagues still had HTTP 400
  responses; no access restrictions are bypassed or data invented.
- Refresh requests have a 20-second deadline; stale or failed snapshots remain
  visibly marked. Older snapshots cannot replace newer ones. Live score
  parsers skip malformed records. Known historical source hosts are explicitly
  allowed; untrusted links and HTML do not become executable.
- Daily source outage retains the previous date's membership and prevents
  mixing new-day forecasts into that edition.
- Release verifies exact public archive vs ledger, visible issued tickets,
  notification ID/time integrity, supplemental settlements against the actual
  score/stat cache, and corner ticket evidence/disjoint fixtures.
- Numeric forecasts are frozen. Model promotion and calibration retain their
  chronological protocol. Locked-forecast feedback is diagnostic only.
- An optional Telegram digest uses plain text, bounded volume, a timeout,
  disabled paid broadcasting, no redirects and no token/chat identifiers in
  the public feed or delivery ledger. Only confirmed successful API responses
  are recorded. A send accepted by Telegram immediately before a runner
  failure may be repeated on retry; exactly-once delivery is not guaranteed.

## Public launch gates — not yet cleared
1. ESPN's public interfaces are unofficial; endpoint accessibility does not
   establish a data-use licence. Confirm redistribution, automated access and
   commercial-use permissions for every upstream source, including manual
   history sources, before wider launch. Do not redistribute raw odds as a
   competing data product. OpenLigaDB attribution remains present.
2. GitHub Pages is a noncommercial project preview, not a guaranteed free
   commercial service. See https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits.
   For a commercial launch obtain suitable hosting and confirm provider
   rights; a custom domain does not remove these restrictions.
3. For Belgium, consult applicable current gambling advertising and data-
   protection rules rather than assuming a sports analytics site/channel is
   exempt. Belgian Constitutional Court judgment 165/2025 discusses the
   advertising restrictions: https://fr.const-court.be/a/165/2025.
   No bookmaker affiliate links, automatic betting or payments are implemented.
4. Forward-test future forecasts on independent dated data before promoting
   a model or advertising performance. Improve basketball winner calibration,
   coverage and price-time matching; measure empirical ticket hit rate and
   actual priced returns separately. No profit guarantee.
5. GitHub scheduled runs can delay or be dropped. Browser score polling is
   about once per minute while visible; recorded results and Telegram digest
   follow the scheduled pipeline, not continuous server-side streaming. See
   https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule.
   This audit does not certify high-traffic capacity, all device/browser
   combinations, legal compliance or a guaranteed uptime SLA.

## Telegram setup — owner action required
1. Open https://t.me/BotFather in Telegram and use /newbot. Never send a token
   in chat or commit it to source.
2. Add the bot to your own test channel as administrator with only posting
   permission. For a public channel, use its exact @username; for a private
   channel, obtain the numeric chat ID through Telegram's authorized setup.
3. At https://github.com/goldenson001/matchmetric-ai/settings/secrets/actions/new
   add repository secret TELEGRAM_BOT_TOKEN with the bot token. Add repository
   secret TELEGRAM_CHAT_ID with your channel @username or numeric ID.
4. At https://github.com/goldenson001/matchmetric-ai/settings/variables/actions
   add ENABLE_TELEGRAM = true ONLY when the destination and public-use
   permissions have been reviewed. The normal workflow will send after a
   successful deployment. Disable the variable to stop delivery.
5. Run the existing forecast workflow and check the notify job. It sends at
   most one digest per run, including fresh publication or settlement updates,
   not old or already-started ticket announcements. A no-new-updates status
   is expected if there is nothing fresh. No paid Telegram broadcast is used.
   See https://core.telegram.org/bots/api and https://core.telegram.org/bots/features.
   A real delivery requires your credentials and a channel where the bot can
   post; mock tests are not proof that the live channel is connected.
