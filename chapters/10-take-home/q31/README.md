# Orders and customers pipeline

Pulls every order from the orders API (cursor pagination, 100 per
page) and reads the customers CSV export. Both sources are kept
exactly as received in `raw/`. The raw copies are then cleaned,
loaded into SQLite (`warehouse.db`) and three answers are printed:
paid revenue by country, the top 3 customers by paid revenue and
order counts by status.

## Run

From `companion/`:

    python chapters/10-take-home/q31/pipeline.py --workdir out

## Assumptions

- A repeated customer keeps its FIRST row. The export appends later
  corrections that have not been validated, so they do not win.
- Paid revenue from an unknown customer, or a customer with no
  country, is reported under `"unknown"` instead of being dropped.
- A repeated order `id` keeps the last record. Amounts stay exact
  decimals and are stored as text.

## What I would do next

- Incremental loads with `updated_since` and upserts by `id`.
- Retries with backoff for 429 and 5xx responses.
- A data-quality report: duplicates, unknown customers, bad rows.
