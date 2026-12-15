# GLP-1 Medicare Explorer

## Features

### Cost comparison (Shloka Nathan)

Branch: `feature/cost-compare`. Files: `api/validation.py`, `api/routes/costs.py`,
`app/views/costs.py`, `tests/test_costs.py`.

For a chosen year and state (or the whole country), the Cost Comparison tab shows each GLP-1 drug's
**cost per claim** (spending / claims), **cost per beneficiary** (spending / beneficiaries) and
**share of GLP-1 spending** (the drug's spending / all GLP-1 spending, adding up to 100%).

`GET /costs?year=2024&state=Massachusetts` returns, largest share first:

```
[{"drug": "Ozempic", "cost_per_claim": 1216.35, "cost_per_bene": 6579.03, "share_pct": 37.57}, ...]
```

- `state` is optional (national totals without it). It takes a name or a two-letter code in any
  case: `Massachusetts`, `massachusetts` and `MA` all work.
- Invalid inputs (unknown state, a year not in the data, non-numeric or missing year) return
  **400** with a message; a valid query with no data returns **404**.
- `cost_per_bene` is `null` where CMS suppressed the beneficiary count (under 11 people).

Shared piece: `api/validation.py` has the checks for year, state, drug and metric that endpoints can use.
They read the allowed values from the database and return the value as it is stored, so `ozempic`
becomes `Ozempic`. `api/main.py` also returns 400 instead of 422 for missing or wrongly typed parameters.

Tests (`tests/test_costs.py`): shares sum to 100% (on test data and on every year and state of
`data/sample.csv`), invalid state returns 400, the cost formulas, state by name or code, suppressed
counts, bad or missing year returns 400, and no data returns 404.

Limitation: the data keeps pack sizes as separate drugs (Victoza 2-Pak and 3-Pak), so they appear
as separate rows.

### Trends over time + data pipeline by coco sagoo-jones

Branch: `feature/trends` (PR #1). 
Files: `data/load_data.py`, `api/db.py`, `api/routes/trends.py`,
`api/routes/options.py`, `app/views/trends.py`, `tests/test_trends.py`.

For a minamum of one or more GLP-1 drugs, the Trends tab shows viewers the national Medicare Part D totals for each year between 2014-2024 as a line chart, with a table of each year's **% change** from the year before. The metric can be **claims** (prescriptions filled), **spending** (total drug cost) or **beneficiaries** (people who filled the drug).

`GET /trends?drugs=Ozempic&drugs=Trulicity&metric=claims` returns one row per drug per year: such as [{"drug": "Ozempic", "year": 2019, "value": ..., "pct_change": ...}, ...]

* Only national rows are used, so state totals are not double-count. 
* the `pct_change` is calculated with pandas `groupby("drug")` and `pct_change()`, so each drug is compared only with its own previous year.
* `pct_change` is `null` for a drug's first year and where CMS suppressed the value.
* An unknown drug or metric returns **400** with a message; a valid query with no data returns **404**.
* Drug names are not case-sensitive (`ozempic` finds `Ozempic`).
* Requests, rejected inputs and row counts are logged in the API terminal.

Shared piece built: `data/load_data.py` builds `data/medicare.db` from the yearly CMS CSVs. It keeps only GLP-1 drugs (matched by ingredient, such as semaglutide or dulaglutide), adds the year from the file name, and stores suppressed values as missing instead of 0. `GET /options` returns the drugs, years, states and metrics that every tab uses for its dropdowns.

Data: `data/medicare.db` (5,382 rows, 2014–2024) is included in the repo, so the app runs without downloading anything. To rebuild it, download the yearly CSVs from CMS "Medicare Part D Prescribers – by Geography and Drug", save them in `data/raw/` with the year at the end of each file name (e.g. `2014.csv`), and run `python data/load_data.py`.

Tests (`tests/test_trends.py`): one row per year, unknown drug returns 400, bad metric returns 400, multiple drugs in any capitalization, suppressed values stay `null`, and `/options` lists the right dropdown values. Run with `python -m pytest tests/test_trends.py -v`.

### Parisa Mir: Growth Rankings and Response Caching

**Feature:** Growth Rankings ranks the 50 states and DC by percent change in a metric (claims, spending, beneficiaries, claims per beneficiary, or cost per claim) between two years for one GLP-1 drug. It is shown as a bar chart and sortable table in the Growth Rankings tab, served by `GET /rankings`. I also built the response cache used by every endpoint: responses are keyed on the endpoint name plus all request parameters and expire after a 10-minute TTL, since the data is read-only.

- Files: `api/routes/rankings.py`, `api/cache.py`, `app/views/rankings.py`
- Branch: `feature/growth-rankings` (PR #3)

**Test cases:** `tests/test_rankings.py` (ranking order, percent-change calculation, per-beneficiary metrics, skipping suppressed and non-state rows, invalid inputs returning 400, cache hits) and `tests/test_cache.py` (cache keys, TTL expiry, hit/miss counts, eviction).

Run with:
python -m pytest tests/test_rankings.py tests/test_cache.py

### State map (Ananya Ravishankar)

Branch: `feature/state-map` (PR #2). Files: `api/routes/states.py`, `app/views/states.py`,
`app/streamlit_app.py`, `app/api_client.py`, `tests/test_states.py`.

The State Map tab shades each state for a chosen drug, year and metric (**claims per beneficiary**,
**cost per beneficiary**, **cost per claim** or **total drug cost**), with the highest and lowest
states and a sortable table. Per-patient metrics are the default so large states don't dominate.

`GET /states?drug=Ozempic&year=2022&metric=claims_per_bene` returns one row per state:

```
[..., {"state": "North Dakota", "value": 5.29}, ...]
```

- Uses state-level rows only; sums each state's rows before dividing.
- Skips CMS-suppressed counts in ratio metrics.
- Unknown drug, year or metric returns **400**; no data returns **404**.

Shared pieces: `app/streamlit_app.py` (app shell, one tab per feature) and `app/api_client.py`
(`api_get()` helper every view uses, with readable error messages).

Tests (`tests/test_states.py`): one value per state with correct math, bad year/drug/metric
return 400, case-insensitive drug name, no data returns 404.

Run with:
python -m pytest tests/test_states.py -v

Limitation: data is by prescriber's state, not the patient's, and "per beneficiary" means per
patient on the drug, not per Medicare enrollee.