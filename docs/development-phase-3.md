# Public-launch hardening — 2027-01-01

## Baseline and defects
The 15:07:54 UTC dashboard had 77 forecasts and 26 discovered fixtures
without forecasts. Of the 26, 24 had already started or completed without
an issued forecast, one was a discovery-only football fixture, and one
scheduled college game had insufficient model evidence. No retrospective
forecast can legitimately fill those 24 records. 184 unresolved stat market
outcomes belonged to exactly two completed matches (Millwall–Wolverhampton
and Abha–Al Fateh). Both had finished less than six hours earlier; the old
collector incorrectly applied the modeling embargo to final-stat collection.

## Changes
- Exact final summary identity/score and completed regulation status remain
  mandatory, but final statistics are now eligible immediately after a
  certified final. The 6-hour historical model embargo remains unchanged.
  Archive-driven retries prioritize incomplete settled stat fields, at most
  hourly for recent fixtures and daily thereafter for up to 30 days.
  Compatible verified partial boxscores are retained; changed score or
  identity never reuses prior details. Unknown values remain unknown.
- The A-League Women fixture was confirmed against the official league and
  club pages. Add the separate ESPN competition code aus.w.1 to the existing
  feed and live-score allowlist; coverage depends on the provider actually
  returning the correct fixtures. Men's and women's football display history
  must not be joined by shared club names. For women and unknown competitions
  use exact provider team IDs in supplemental history; date-only men's
  records are not imported for those fixtures.
- Earlier next-day collection from 16:00 Brussels for kickoffs before 08:00,
  with bounded history budgets in evening runs; no next-day edition shown
  prematurely. Rejected league requests are not repeated for historical
  dates within the same run.
- Two extra midnight recovery windows (00:23 and 00:49), with timezone-aware
  guard to skip redundant work if a usable edition already exists. Checkout
  current main rather than an old scheduled event commit; preserve archive.
  GitHub scheduled jobs can still be delayed/dropped. Not a 00:30 SLA.
- Append-only, capped actual in-play scoreboard observations (up to 48 per
  match) for future research; no historical interpolation or in-play
  probability model. The observed time is the polling time, not the
  actual goal time. Final score and observed statistics stay separate.
- Telegram token fallback to existing DEMETRICSBOT Actions secret if the
  conventional secret is absent. Separate read-only getMe/getChatMember
  diagnostics on push or dispatch, with no token/chat identifiers logged
  and no live message. Destination must be explicitly configured and
  ENABLE_TELEGRAM enabled before delivery. No paid broadcasts.
- Performance view clarifies extended-market top-outcome accuracy (including
  No outcomes), shows unresolved match counts and in-play research samples.

## Launch restrictions and source review
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
  documents scheduled-job delays and dropped runs; the recovery guard is
  best-effort only.
- https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
  prohibits using Pages as free hosting primarily for commercial transactions
  or commercial SaaS; this remains a noncommercial research preview.
- https://aleagues.com.au/match/a-league-women/newcastle-jets-vs-wellington-phoenix-01-01-2027/
  and https://wellingtonphoenix.com/news/ninja-a-league-matchweek-10-preview/
  verify the competition, not permission to redistribute its feed.
- https://football-data.co.uk/contact.php states a fair-use policy focused on
  private noncommercial tools. Do not bulk republish it for public launch
  without permission. https://github.com/hudl/open-data offers selected
  StatsBomb football research data under source/branding conditions, not
  verified live or unrestricted commercial data. Not incorporated here.
- https://fr.const-court.be/a/165/2025 records a Belgian judgment with a
  legislative deadline of 31 December 2026. Current 2027 application to
  independent sports forecasting and Telegram communications is not
  established by that judgment alone. Obtain qualified Belgian legal review
  before wider distribution or enabling public betting-related notifications.
- Unofficial ESPN endpoints have no verified redistribution licence.
  The existing public preview is not a certification of commercial rights.
  No API key, account details, live wagers, affiliate links or payments
  are introduced here.
- Prospective model/market accuracy, reliable ticket results, historical
  player/corner-depth, full independent in-play model, high-load testing,
  and live Telegram delivery remain unverified. No paid data was added.
