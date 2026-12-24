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

## Reproduce the assignment calculation

Upload the supplied facility workbook and factor CSV to the same accessible group. Ask "What were Pune Plant's Scope 2 emissions in April 2025 (location-based, India)?" The facility record has a city and no region. The explicit country selects IN. The evaluation fixture sets IN as a tenant default. A fresh installation may ask for clarification when the country is omitted.

The supplied example uses 621,960 kWh multiplied by 0.71 kgCO2e/kWh, divided by 1,000. The result rounds from 441.5916 to 441.59 tCO2e. Inspect the facility, activity and factor citations. Never infer a country from a company name or copy another installation's tenant UUID.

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
| activity | Supply one facility, one month and the activity code. Omit the region, method, quantity and unit. The response cites the monthly row and returns its value in kWh or litres. Region fields are null and calculation steps are empty. |
| factor | Supply code, year, region and a grid method for electricity. Returns the source factor in its original denominator. |
| emissions | Supply one facility and month, or a year, quantity and unit. Send decimals as strings to avoid binary floating-point conversion. |
| total | Supply one facility and up to 24 distinct months. Every requested month must resolve. |
| percentage_change | Supply exactly two chronological months for one facility. A zero baseline requires clarification. |

Emissions and factor codes are GRID_ELEC, DIESEL, PETROL and LPG. Monthly activity also supports WATER (`water_kl`), WASTE (`waste_kg`) and NOTE (`note`). Safe nonempty notes accompany activity values to retain estimate flags. A city can resolve a monthly activity only if the accessible directory maps it uniquely. An explicit English table lookup may report the only matching grid method for a year, region and unit. Emissions calculations still require an explicit method. Grid methods are location or market. Fuel method cells must be empty. Activity units normalize Wh, kWh or MWh to kWh and L, litre, liter or kL to litres. The factor schema requires kgCO2e/kWh or kgCO2e/litre. Year, region, code, denominator and method must all match. A GLOBAL fuel row requires an explicit GLOBAL request when no default applies. No nearest-year fallback or automatic supplier hierarchy is implemented.

Facility rows use `facility_code`, `name` and optionally `region`. Monthly records use `facility_code`, `month` in YYYY-MM and one or more of `electricity_kwh`, `diesel_litres`, `petrol_litres` and `lpg_litres`. An optional operator setting `ESG_FACILITY_REGIONS` maps tenant UUID strings to default regions as JSON. The response reports whether the region came from the facility, request or tenant default. Leave it empty unless verified. The calculator uses the calendar year of each month. It has no fiscal rollover, certificate precedence or policy approval engine. Uploaded factors are supplied evidence, not official measurements.

## Ask a question

POST `/api/chat` with `{"question":"Calculate 2.5 MWh in India for 2024 using location-based electricity."}` for the synthetic factor above. The expected result is 1.25 tCO2e. The English parser supports a limited set of question patterns. Prefer the structured endpoint for automation. Omitted inputs can trigger `needs_clarification`. No matching accessible row returns `not_found`.

For example, ask "How much electricity did MILL-A use in June 2024?" to retrieve 10000 kWh from the example monthly record. No factor is needed. Missing cells, duplicate records and unrecognized conversions cannot produce a value. The structured equivalent is `{"operation":"activity","factor_code":"GRID_ELEC","facility":"MILL-A","months":["2024-06"]}`.

Questions about selection rules, evidence and definitions generally use prose retrieval. Explicit calculation commands take precedence. This English routing is heuristic. Ask separate questions for general policy guidance and arithmetic. One supported compound request pairs an explicitly marked estimated reading with the tenant rule for replacing estimates. This requires a unique matching row, an explicit metric in its note and one unambiguous replacement deadline. Each source is checked separately. A missing-document question can also join a metric's evidence row with an explicit estimate procedure in the same file version. This requires a matching document type and keeps the original permission or obligation and replacement deadline. Source filtering excludes unsafe passages, table rows and passages missing requested numbers before the final two excerpts are selected. A year in prose is insufficient to establish applicability, so year-specific prose stays extractive. If a draft fails the verbatim check, its choice of citation cannot discard the other retrieved excerpt.

For prose, upload a text document and ask about it with the default scope `tenant`. Other scopes are `shared` and `both` when explicitly enabled. Calculations use tenant tables only. For narrow fact questions the service checks eligible passages for explicit relationships before ranking the two model inputs. Examples include a subject with a deadline, a retention duration, an approval statement, a parenthetical expansion or a metric row under an evidence header. The system extracts values from the current sources without generating text with the model. A direct result uses `mode=extractive`, `status=answered` and a link to the full supporting passage. Distinct matching answers require clarification. These English patterns cannot prove that a rule is current or applicable to every facility. Unsupported questions continue through normal retrieval.

A model reply must reproduce a complete authorized passage with a valid citation to be returned as `answered`. Otherwise the server can return `partial` with verbatim excerpts or abstain. Rule-based filters cover some sensitive and off-topic requests. They are incomplete. The server checks quote and locator identity against the library before output. Exact wording does not establish relevance or currency.

POST `/api/chat/stream` accepts the same body. Parse server-sent events named `token` (JSON strings) and `complete` (the final response with sources and helper results). Validation finishes before the first event. This trades first-token latency for withholding unsupported drafts. The standalone route does not save history.

## Saved conversations

Use the same bearer token throughout. The original chat routes remain stateless. Use the conversation routes to persist a question and its verified response in one turn. For the two synthetic CSVs above, try this sequence.

1. POST `/api/conversations` with `{"title":"Monthly emissions"}` or `{}`. Keep the returned `id`.
2. POST `/api/conversations/{id}/messages` with `{"question":"Calculate location-based electricity emissions for MILL-A in India in June 2024"}`. Expect 5.00 tCO2e.
3. POST to the same URL with `{"question":"And for diesel?"}`. The regional diesel factor is missing. The service asks for an explicit choice before applying the global factor.
4. Send `{"question":"Use GLOBAL"}`. Expect 0.50 tCO2e using 200 litres. Send `{"question":"And for July?"}` to use 250 litres, which yields 0.63 tCO2e after rounding.
5. POST `/api/messages/{message_id}/feedback` with `{"rating":"down","reason":"Please explain the rounding."}`. Acceptable ratings are `up` and `down`. The optional reason is limited to 500 characters. A later rating replaces the previous one. Feedback never enters training automatically.

Add `?stream=true` when sending a message for verified server-sent events. The complete event includes the same IDs, position, latency, helper results and citations as the JSON response. A message ID identifies the assistant reply in a paired turn. The server commits the turn before sending events. If the connection drops, check history before retrying. A repeated POST creates another turn.

- GET `/api/conversations?limit=25&offset=0` lists the owner's threads by recent activity.
- GET `/api/conversations/{id}/messages?limit=25` returns the newest page in chronological order. Use the first returned position as `before` for an older page. The maximum page size is 50. History includes the original question, response, feedback and server latency in milliseconds. Refused questions are replaced by a placeholder.
- DELETE `/api/conversations/{id}` permanently removes the thread, turns and feedback. Audit events retain identifiers and actions without conversation text.

Follow-ups use only the immediately preceding accessible turn and the current authorized library. Supported English forms include changing an activity, facility, single month, year, region, grid method or a Scope 1/2/3 topic. For example, "What about MILL-B in July?" changes both the facility and month while retaining the prior year. "Same for MILL-B, same month?" keeps the period. A new facility must match an accessible code or name exactly, ignoring case. A manual amount is never transferred to a different activity. Switching scope or starting another thread clears context. For ambiguous requests, provide the full question. There is no open-ended reasoning over a long transcript. If permissions change, an inaccessible turn is omitted from history and cannot be reused or rated. Thread metadata and original sequence numbers can still show that turns existed.

## Model draft checks

Chat and the automated Studio runner use the same question-aware check after the existing claim verifier. Each claim must be a complete normalized source sentence with one unambiguous citation. Checks use only the cited sentences for explicit scopes, quoted phrases, activity terms, years, percentages and counts. Duration questions require a quantity next to the matching time unit. Multi-part prompts and multi-claim drafts also use lexical overlap. Chat falls back to permission-checked excerpts on failure. Studio records an unverified draft as not found. The offline generator benchmark retains its original raw verifier for reproducibility.

These English heuristics can reject valid synonyms or accept a sentence with the right topic and the wrong meaning. They cannot establish semantic relevance. Citation repair defaults to off. Set `ESG_ENABLE_CITATION_REPAIR=true` to try it in Chat and Studio. After strict verification fails, only two distinct question clauses with unique exact support from two records qualify. The service rechecks the repaired draft and source assignment. Chat marks `citation_repaired`. Studio records the setting and counts repairs separately. See the [replay results](evaluation.md#guard-replay).

### Role and measurement checks

For recognized English questions about who performed an action, a cited sentence must also contain the requested action. Drafting, reviewing and approving a document are distinct responsibilities. The check looks for an actor, filters negated actions and checks the object of the verb. An agentless passive such as “The budget was approved” cannot identify the approver.

For topic alignment only, related verb forms and measurement terms can connect a question to multiple records. For example, a technician may weigh a sample while a different team logs its weight. The source verifier still checks the original sentence, numbers, conditions and citation index. The check does not rewrite generated claims or add citations.

This is a bounded English rule set. Complex clauses, implicit subjects, unsupported verbs and synonyms can still cause errors. Any rejected candidate follows the existing fallback and source permission checks.

### Multi-clause retrieval and deterministic fallback synthesis

For explicit multi-question prompts (`?`, newlines or `;`), [retrieval.py](../backend/app/services/retrieval.py) applies number/framework filters per clause (so Clause A's numbers never drop Clause B's source), deduplicates normalized quotes and selects one best passage per clause while preferring distinct files. If generation is disabled or fails verification, Chat may run `synthesize_clauses()` from [answer_checks.py](../backend/app/services/answer_checks.py) to present unique verbatim clause sentences (`mode="extractive"`, labeled `fallback_extractive` when a draft was attempted), failing closed on contradictory ties and marking missing clauses `partial`. Studio evaluation keeps unverified candidate drafts marked `not_found` so deterministic synthesis never inflates candidate model scores.
