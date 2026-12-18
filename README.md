# StreamMix

How large is the current radio audience, and how accurately can weekly media budgets explain new paid subscriptions? This portfolio project separates those questions because public stream counts have no subscriber IDs or spend history.

[Audience sample](reports/audience.csv) · [Weekly predictions and channel decomposition](reports/holdout.csv) · [Diagnostics](reports/metrics.json) · [Downloadable dashboard](reports/index.html)

## Findings

On 12 December 2026 at 20:40 UTC the [SomaFM channel feed](https://somafm.com/channels.json) returned 8,254 concurrent listeners across 51 channels. Groove Salad accounted for 1,644 (19.9%). Counts can include multiple connections per person. Never sum across time or infer paid conversions from these counts.

The separate fictional subscription service has 156 weekly observations. The model missed by **17.15 starts per week** on average versus 33.85 for a trend and annual seasonality baseline. RMSE was 19.54. Predictions averaged 5.87 below actuals, with the largest miss an overestimate of 31.70 on 27 October 2025. Investigate unusual campaigns and missing promotions before using a similar model for planning. The simulation contains no promotion log, so that miss cannot be attributed to a specific event.

## Run locally

Use Python 3.12 from this directory.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python audience.py
python model.py
python dashboard.py
```

Open reports/index.html locally. Run python audience.py --watch for polling every five minutes while the process runs. Rebuild the static dashboard after collection. The committed audience CSV is a historical sample. The collector stores new observations in stream.sqlite. HTTP Date checks catch some stale responses but cannot verify upstream measurement time. No continuous hosting is included.

## Replace the simulation

Run python model.py private/weekly.csv using this exact header.

```csv
week,search,social,audio,starts,opening,cancels
```

Supply at least 104 consecutive Monday dates (YYYY-MM-DD), three weekly spends in one currency, gross paid additions, opening paid accounts and losses from that opening cohort. Closing equals opening plus starts minus cancellations. Supply aggregate data only. Export results go to ignored private/. The dashboard always uses the demo.

## Model review

Geometric adstock carries a fraction of each channel's previous stock forward. Log saturation scales stock by its initial training mean. Ridge penalizes only the three media terms. The other terms are an intercept, trend and annual sine/cosine. Three expanding validation windows of 13 weeks select decay and penalty by MAE. The final 13 weeks use observed budgets. Residual equals predicted minus actual.

A single validation window initially chose zero carryover. After inspecting that result I expanded validation, which selected 0.3 against a simulated 0.35. The same final period was evaluated twice during development. Treat the result as exploratory. Reserve fresh weeks for independent confirmation. The generator and estimator share a response family, so performance is optimistic. Channel effects are fitted contributions relative to zero stock. Correlated campaigns, omitted variables and targeting can distort them. Validate incremental return with randomized tests before reallocating spend.

## Snowflake to Omni

1. Create a dedicated STREAMMIX schema in a development database. Configure the Python connector's streammix named connection in ~/.snowflake/connections.toml with that schema, a warehouse and a role allowed to create tables and perform DML. Keep credentials outside Git.
2. Install with python -m pip install snowflake-connector-python. Run python publish.py after collection for demo or python publish.py private/weekly.csv for export. Use one writer. Each run stages all local observations, merges station and time keys, then replaces only that scenario's 13 evaluation weeks in a transaction. Schedule separately as needed. For large histories switch to staged files and incremental partitions.
3. Grant Omni read access on both tables, refresh its schema and add the two view and topic pairs under omni/ to a development model. Validate against the actual connection and adjust schema mapping as needed. These templates have only been checked for YAML syntax.
4. Build an audience bar chart by station filtered to one observation. In the mix topic select exactly one scenario, plot paid starts and predicted by week, then show weekly churn, blended acquisition cost and MAE. Use the last closing balance for period-end subscribers. Keep topics separate to avoid multiplying counts.

## Failure handling

| Signal | Response |
|---|---|
| Timeout, 429 or selected server failures | Four attempts with 1/2/4 second backoff. Watch mode logs failed cycles. Check provider health if samples stop. |
| Bad counts, duplicate IDs or invalid timestamps | Reject the batch. Inspect feed changes before restarting. Compare station coverage against prior samples because missing stations can still pass validation. |
| Interrupted SQLite write | Transaction rolls back. Replaying the same minute retains the first snapshot. |
| Ledger gap, nonfinite value or rank deficiency | Stop fitting. Reconcile billing balances or collect independent spend variation. Review condition number for near-collinearity. |
| Warehouse failure | DML rolls back on error. Check role, schema and warehouse, then rerun. Initial DDL may persist. |

Tests exercise local storage, malformed feeds, bounded retries, ledger checks, model leakage and mocked rollback. Snowflake execution and Omni rendering require tenant access.

## Data source and retrieval

This project deliberately keeps two data sources separate, because they cannot
be joined.

- Live audience counts come from the public
  [SomaFM channel feed](https://somafm.com/channels.json), fetched by
  `audience.py` with a 12 second timeout. The snapshot stamp is the feed
  response HTTP Date, truncated to the minute in UTC, and counts are stored in
  `stream.sqlite`, one immutable snapshot per source minute.
  `reports/audience.csv` is a historical sample retrieved on
  12 December 2026 at 20:40 UTC (8,254 concurrent listeners across
  51 channels); it is not a current reading. Run `python audience.py` for a
  fresh retrieval, or `python audience.py --watch` to poll every five minutes
  while the process runs. There is no continuous hosting.
- The subscription series is synthetic. `demo` in `model.py` generates a
  fictional service with 156 weekly observations from a fixed seed (42), so the
  committed `reports/holdout.csv` and `reports/metrics.json` are simulation
  outputs, clearly not measured subscribers. To use real data, supply your own
  aggregate weekly CSV as described under "Replace the simulation"; exports go
  to the gitignored `private/` folder and the dashboard always uses the demo.

Public stream counts have no subscriber identifiers or spend history. Never
sum listeners across time, and never infer paid conversions from them.

## Error handling

The "Failure handling" table above is the summary. In code terms:

- Feed parsing rejects a missing or empty channel list, invalid or duplicate
  station identifiers, and listener counts that are not plain non-negative
  integers. A stale or future HTTP Date (outside -60 to +600 seconds) rejects
  the batch. A station disappearing from the feed can still pass validation,
  so compare coverage against prior samples.
- Fetch retries timeouts, 408, 429 and selected 5xx responses up to four
  attempts with 1, 2 and 4 second backoff; other HTTP errors raise at once.
  Watch mode logs a failed cycle and keeps polling; a single run re-raises.
- Snapshot storage is transactional and keeps the first snapshot for a source
  minute, warning if a replay disagrees, so an interrupted write rolls back
  instead of leaving a partial minute.
- Model input checks stop the fit on fewer than 104 weeks, missing or
  unordered Mondays, non-finite or negative amounts, non-integer subscriber
  counts, cancellations above the opening cohort, a ledger balance mismatch, a
  channel with no historical spend, or a rank-deficient design.
- Warehouse publishing stages audience rows, merges on station and time keys,
  replaces only the chosen scenario's 13 evaluation weeks inside a transaction,
  verifies the loaded row count, and rolls back on any failure. Initial table
  creation may persist. The dashboard stops with a clear message if no audience
  snapshot has been collected yet.

## Error analysis and limitations

- On the synthetic holdout the model missed by 17.15 starts per week on average
  (MAE), against 33.85 for a trend and annual seasonality baseline, with RMSE
  19.54 and mean bias -5.87, so predictions ran low on average. The largest
  miss was a +31.70 overestimate on 27 October 2025. The simulation has no
  promotion log, so that miss cannot be attributed to a specific event; in real
  data, investigate unusual campaigns and missing promotions first.
- The result is exploratory. A single validation window first chose zero
  carryover; after inspecting that result, validation was expanded to three
  expanding 13-week windows, which selected decay 0.3 against a simulated 0.35,
  and the same final 13 weeks were evaluated twice during development. Fresh
  weeks are needed for independent confirmation.
- The generator and the estimator share a response family (geometric adstock
  with log saturation), so holdout performance is optimistic relative to real
  media data. Channel effects are fitted contributions relative to zero stock;
  correlated campaigns, omitted variables and targeting can distort them, and
  the condition number (18.39 on the demo) should be reviewed for
  near-collinearity. Validate incremental return with randomised tests before
  reallocating spend.
- Audience counts can include multiple connections per person, the HTTP Date
  check catches some stale responses but cannot verify upstream measurement
  time, and a single snapshot says nothing about listening duration or churn.
- Snowflake execution and Omni rendering require tenant access and have only
  been checked as templates and mocked rollback, not against a live warehouse.

## Run and test

Follow "Run locally" above. In short:

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python audience.py
python model.py
python dashboard.py
```

`python audience.py` performs the live SomaFM retrieval; `python model.py`
regenerates the synthetic demo reports unless given a private CSV. The tests
cover malformed feeds, bounded retries, snapshot immutability, ledger checks,
model leakage (changing the last week does not change its own prediction) and
mocked warehouse rollback, using tiny in-memory fixtures only. Continuous
integration runs the tests, regenerates the demo model and checks the report
outputs; it does not call the live feed or a warehouse.

## Licence

MIT. See [LICENSE](LICENSE). SomaFM listener counts remain subject to the
SomaFM feed terms.
