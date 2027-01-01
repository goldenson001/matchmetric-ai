# Development phase 2 — 2027-01-01

## New independent research
A fixed Elo basketball winner model (24-point update, 65-point home advantage,
zero neutral-site advantage, at least seven completed games for each team)
was evaluated against the fixed balanced score model on the same fixtures.
The immutable imported SportsDataverse scores were used with a six-hour
assumed score-availability lag. No historical odds or news were used.
The last 30% of each snapshot (at most 650 fixtures) was evaluated.

| League | Paired games | Balanced accuracy | Elo accuracy | Balanced Brier | Elo Brier |
|---|---:|---:|---:|---:|---:|
| Men's NCAA | 513 | 73.68% | 75.05% | 0.19144 | 0.18377 |
| Women's NCAA | 555 | 68.83% | 71.53% | 0.19911 | 0.19125 |

The approximate day-block gain intervals both overlap zero (16 and 17 test
days). This is a fixed-model retrospective benchmark, not proof of improvement
over the actual tuned production model. No model promotion is authorized.
The new model is frozen separately when a **new** basketball forecast is made;
existing records are never filled in retrospectively. Prospective results
compare the two models on identical settled events. Independent evaluation,
calibration of the full joint distribution, and further evidence are required
before changing production markets or ticket eligibility.

The corner-combo policy replay used actual archived paired corner counts from
510 fixtures covering 77 Brussels dates. 169 fixtures could be forecast with
sufficient prior evidence. Reconstructed 3 eight-fixture tickets, 0 won; mean
model estimate approximately 9.8%. No recorded historical bookmaker price,
original fixture list, or news snapshots. This is exploratory evidence, not
ROI or a finding of certain failure; three tickets are far too few. No new
ticket thresholds were selected from these results.

## Reliability and monitoring
- The Performance section now shows edition lateness relative to 00:30 Brussels,
  overdue final scores, unresolved expanded-stat settlements, prospective
  challenger samples and the separate historical reports.
- Market-specific published performance includes supplemental statistics.
  Unknown outcomes remain unknown; they do not count as losses.
- A strict quote benchmark accepts complete actual prices only if observed and
  retrieved by the immutable forecast timestamp, within two hours. Previously
  collected later pre-kickoff comparisons remain explicitly separate.
- Ticket category records include issued, won/lost/void/pending, and mean
  estimated probability of known outcomes. This is not a return calculation.
- Both replay jobs rerun on the existing bounded daily research slot; they
  require no new keys or paid provider. The corner replay uses the preceding
  cached dataset; its SHA-256 identifies the exact input.
- Release checks verify challenger timestamps, normalized probabilities and
  preservation of archived challenger records; tests cover cutoff invariance,
  missing evidence, prospective counts, and quote timestamp eligibility.

## Remaining launch gates
Coverage gaps, unofficial feed rights, model uncertainty, no independently
verified profitability, full in-play model, high-load testing, and Telegram
end-to-end testing remain open. No new service, billable API, bookmaker
connection or wagering action was introduced. See public-readiness.md.
