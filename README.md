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


### Parisa Mir: Growth Rankings and Response Caching

**Feature:** Growth Rankings ranks the 50 states and DC by percent change in a metric (claims, spending, beneficiaries, claims per beneficiary, or cost per claim) between two years for one GLP-1 drug. It is shown as a bar chart and sortable table in the Growth Rankings tab, served by `GET /rankings`. I also built the response cache used by every endpoint: responses are keyed on the endpoint name plus all request parameters and expire after a 10-minute TTL, since the data is read-only.

- Files: `api/routes/rankings.py`, `api/cache.py`, `app/views/rankings.py`
- Branch: `feature/growth-rankings` (PR #3)

**Test cases:** `tests/test_rankings.py` (ranking order, percent-change calculation, per-beneficiary metrics, skipping suppressed and non-state rows, invalid inputs returning 400, cache hits) and `tests/test_cache.py` (cache keys, TTL expiry, hit/miss counts, eviction).

Run with:
python -m pytest tests/test_rankings.py tests/test_cache.py
