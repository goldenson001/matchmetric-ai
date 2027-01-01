# Telegram private delivery and live research

The Telegram bot credential stays in GitHub Actions secret DEMETRICSBOT or TELEGRAM_BOT_TOKEN.
The bot handle is not a destination. Start a private chat with the bot, then put your numeric
private chat ID in the TELEGRAM_CHAT_ID repository Actions secret. The manually dispatched
"Telegram private delivery test" workflow verifies the configured chat and sends a neutral
connection message only if the destination resolves. Nothing is printed containing a chat ID
or token. The existing optional ENABLE_TELEGRAM variable controls the pre-match/result digest;
the delivery test does not enable that digest.

For live sports research, the existing scheduled observation stream now records one separate
football half-time shadow forecast per fixture only from an explicit ESPN halftime status,
a valid frozen pre-match forecast and an actual observed score. It predicts full-time result and
at least one second-half goal using independent Poisson remaining-goal rates at one half of
the frozen pre-match expected-goal rates. This fixed assumption has not been validated; no
retrospective forecasts are generated from saved observations. Final-score settlement evaluates
the same recorded forecasts and compares the full-time Brier score to their frozen pre-match
result distributions. Inconsistent results are excluded and counted. No price is invented.

There is no live betting notification or live ticket publication in this release. In-play pricing,
matched event identity, quote freshness, market availability, independently validated predictions,
and validated joint ticket probabilities remain launch prerequisites. Existing hourly GitHub
schedules and a limited free odds quota cannot ensure low-latency, continuously available
live odds. A high estimated probability does not guarantee a high return. No additional API
requests or paid services are introduced by this shadow model.
