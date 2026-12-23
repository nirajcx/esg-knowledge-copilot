# Calculations and grounded chat

## Run locally

`make backend` supports exact calculations, keyword retrieval and extractive responses without model files. For hybrid retrieval and Stage B inference on the development Mac, follow the [offline inference setup](local_inference.md) first. Fetch the public BGE assets once and verify them before starting the offline processes.

```sh
uv run --locked python -m ml.inference.embeddings
make rag
```

The command starts the API and worker with `ESG_ENABLE_EMBEDDINGS=true` and `ESG_ENABLE_INFERENCE=true`. Stop an existing API before starting another. If the weights are unavailable, the worker records a warning and the library can still serve keyword results. For documents ingested before embeddings were enabled, run the local owner maintenance command while the database is up.

```sh
uv run --offline --locked --group inference python -m scripts.backfill_vectors
```

Only for an internal environment in which **all** accounts may view the approved shared library, start with `ESG_ENABLE_SHARED=true make rag`. It requires the checksummed Stage A archive. This switch makes the 1,165 training passages readable by authenticated users. It is off by default. Validation data and the private evaluation pack stay outside retrieval. A missing or corrupt archive fails closed.

## Reproduce a synthetic calculation

Log in and upload the following two synthetic CSVs to the same permitted dataset using the [upload instructions](../README.md). Use a fresh dataset to avoid conflicting factor rows. Wait for both jobs to become ready.

`factors.csv`

```csv
factor_code,region,year,value,unit,method
GRID_ELEC,IN,2024,0.5,kgCO2e/kWh,location
DIESEL,GLOBAL,2024,2.5,kgCO2e/litre,
```

`monthly.csv`

```csv
facility_code,month,electricity_kwh,diesel_litres
MILL-A,2024-06,10000,200
MILL-A,2024-07,12500,250
```

Send the following JSON to POST `/api/calculations` with a bearer token.

```json
{
  "operation": "percentage_change",
  "factor_code": "GRID_ELEC",
  "region": "IN",
  "method": "location",
  "facility": "MILL-A",
  "months": ["2024-06", "2024-07"]
}
```

The expected emissions are 5 and 6.25 tCO2e. The percentage change is 25.00%. The response includes `helper_calls[0].steps` with the original activity values, normalized values, factors, years and unrounded products. Each S-number refers to a one-based entry in the top-level `sources`. Follow its authenticated `open_url` to see the cleaned source. User-entered activity is explicitly identified as `user`.

| Operation | Input rules |
|---|---|
| factor | Supply code, year, region and a grid method for electricity. Returns the source factor in its original denominator. |
| emissions | Supply one facility and month, or a year, quantity and unit. Send decimals as strings to avoid binary floating-point conversion. |
| total | Supply one facility and up to 24 distinct months. Every requested month must resolve. |
| percentage_change | Supply exactly two chronological months for one facility. A zero baseline requires clarification. |

Supported codes are GRID_ELEC, DIESEL, PETROL and LPG. Grid methods are location or market. Fuel method cells must be empty. Activity units normalize Wh, kWh or MWh to kWh and L, litre, liter or kL to litres. The factor schema requires kgCO2e/kWh or kgCO2e/litre. Year, region, code, denominator and method must all match. A GLOBAL fuel row requires an explicit GLOBAL request when no default applies. No nearest-year fallback or automatic supplier hierarchy is implemented.

Facility rows use `facility_code`, `name` and optionally `region`. Monthly records use `facility_code`, `month` in YYYY-MM and one or more of `electricity_kwh`, `diesel_litres`, `petrol_litres` and `lpg_litres`. An optional operator setting `ESG_FACILITY_REGIONS` maps tenant UUID strings to default regions as JSON. The response reports whether the region came from the facility, request or tenant default. Leave it empty unless verified. The calculator uses the calendar year of each month. It has no fiscal rollover, certificate precedence or policy approval engine. Uploaded factors are supplied evidence, not official measurements.

## Ask a question

POST `/api/chat` with `{"question":"Calculate 2.5 MWh in India for 2024 using location-based electricity."}` for the synthetic factor above. The expected result is 1.25 tCO2e. The English parser supports a limited set of question patterns. Prefer the structured endpoint for automation. Omitted inputs can trigger `needs_clarification`. No matching accessible row returns `not_found`.

For prose, upload a text document and ask about it with the default scope `tenant`. Other scopes are `shared` and `both` when explicitly enabled. Calculations use tenant tables only. A model reply must reproduce a complete authorized passage with a valid citation to be returned as `answered`. Otherwise the server can return `partial` with verbatim excerpts or abstain. Rule-based filters cover some sensitive and off-topic requests. They are incomplete. The server checks quote and locator identity against the library before output. Exact wording does not establish relevance or currency.

POST `/api/chat/stream` accepts the same body. Parse server-sent events named `token` (JSON strings) and `complete` (the final response with sources and helper results). Validation finishes before the first event. This trades first-token latency for withholding unsupported drafts. There is no stored conversation memory yet.
