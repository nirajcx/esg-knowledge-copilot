# Why did sixteen answerable cases remain unresolved?

At the 24/40 milestone the system often found a relevant record but missed the relationship that made it an answer. This case review groups the failures by what had to be proved. The case numbers refer to the original investigation. No private prompt or response is reproduced.

**Outcome.** Nine partial answers and six misses became complete. One miss became a partial answer. The 24 previously complete statuses stayed complete. These are application statuses on a development set. See the [paired evaluation](docs/evaluation.md#domain-and-policy-regression-run-23-december-2026) for scoring and the separate privacy-control mismatch.

## Which policy applies, and when?

| # | Failure and diagnosis | Resolution | Outcome |
|---:|---|---|---|
| 1 | A grid policy mentioned several methods and scope numbers. | Match the requested region and method. Require the same document version to link the scope to purchased electricity. | Partial → complete |
| 2 | An adoption date was treated as a required source token. | Resolve the facility, check policy coverage and return the effective rule with its exception. The answer does not claim a past error occurred. | Missing → complete |
| 3 | A user-supplied opening date was absent from the policy. | Verify the full-calendar-month rule, validate the date and compute the first eligible month in code. Test December rollover and invalid dates. | Missing → complete |
| 4 | A compliance question needed more than vendor guidelines. | Join the supplier definition, obligation and review requirement. There is no verified decision for every supplier. Do not assert universal compliance. | Missing → **partial** |

## What establishes a classification or boundary?

| # | Failure and diagnosis | Resolution | Outcome |
|---:|---|---|---|
| 5 | Combustion wording differed from an ownership example. | Match the equipment, ownership and combustion terms to an explicit scope definition. Reject conflicting scope evidence. | Missing → complete |
| 6 | Purchased energy and its delivery network appeared in different sentences. | Require a classification and an explicit delivery link. A terminology exception in a different sentence initially blocked this answer. A true classification exception still blocks it. | Partial → complete |
| 7 | External business travel used different terminology. | Normalize travel wording and require evidence of the ownership boundary. Read the scope number from the source. | Partial → complete |
| 10 | A lifecycle definition went to the factor calculator. | Route conceptual coverage questions to prose. Match an explicit boundary and a same-page description of the upstream processes. | Missing → complete |

## Which detail makes the answer precise?

| # | Failure and diagnosis | Resolution | Outcome |
|---:|---|---|---|
| 8 | A ratio question retrieved mentions without explaining the purpose. | Combine the normalization operation, the activity denominator and the reason from the same source page. Cite all three. | Partial → complete |
| 9 | Mentioning two gases together did not establish their identity. | Require separate formula labels in the same statement and compare them. Co-occurrence alone is insufficient. | Partial → complete |
| 11 | A reference-year question matched recalculation guidance. | Look for a subject-specific purpose statement that describes the comparison or measurement. | Partial → complete |
| 12 | The requested reporting quantity differed from a permitted limit. | Link the water context to the reporting clause and retain the explicit exclusion of the alternative quantity. | Missing → complete |
| 13 | A conversion rule and its relevant unit appeared in different parts of a section. | Match the metric row and the prohibition together. Preserve the billed-unit qualifier. | Partial → complete |

## How should identifiers and roles be interpreted?

| # | Failure and diagnosis | Resolution | Outcome |
|---:|---|---|---|
| 14 | The policy spelled out the term while the user used initials. | Derive initials from the expanded term and read the referenced assessment version from the statement. | Missing → complete |
| 15 | A code example could be mistaken for the new site's actual identifier. | Extract the collision rule and label the source example explicitly. Do not allocate an identifier. | Partial → complete |
| 16 | A list of roles did not by itself prove that one person could not hold both. | Require a matching role pair and an explicit separation constraint. | Partial → complete |

## Why leave case 4 partial?

A rule can establish what every supplier must do. A record of completed checks establishes what a particular supplier did. Without a decision covering each relevant supplier, the assistant can cite the rule and explain what is missing. Turning that into a universal compliance claim would hide the evidence gap.

For the earlier routing failures and subsequent training, access-control and export issues, see the [engineering log](docs/engineering-log.md). The [interview guide](docs/interview_preparation.md) covers how to demonstrate those choices.

## New verification & grounding failure patterns (24 December 2026 audit)

| Failure pattern | Root cause | Fix |
|---|---|---|
| Wrong currency, unit or year passed claim checks | `_MONEY` ignored which currency was asked; `_missing_detail()` only checked `how many <duration>` and `what/which year`, missing explicit `in/per <unit>` and `2024` vs `2026`. | Added `_explicit_currency_mismatch()`, `_explicit_unit_mismatch()`, and explicit 4-digit year presence checks in [answer_checks.py](backend/app/services/answer_checks.py). |
| Truncated estimate/unverified/causal qualifiers accepted | `_NEG_COND_RE` in [evidence.py](backend/app/services/evidence.py) omitted `estimated`, `unverified`, `provisional`, `pending`, `until`, `before`, `after`, `because`, `due to`. | Extended `_NEG_COND_RE` and added causal (`why`/`what caused`) and exclusion-polarity checks in `answer_checks.py`. |
| Possessive org names rejected as missing locations; `<Name> <SiteNoun>` subjects missed | `_LOCATION` matched `in Kestrel's ...` but only looked after `at|in|for` for one word, missing `did Jaipur Mill report`. | Negative lookahead for possessive `'s` plus `_NAMED_SITE` check across the whole question. |
| Empty CSV cell returned input error instead of missing | `activity_row()` checked `column in r.fields` without excluding blank whitespace strings. | Filtered `str(r.fields[column]).strip() != ""` so blank cells return `not_found`, never `0`. |
| Clause A numbers dropped Clause B's document | `eligible()` required the union of all question numbers/frameworks in every passage. | Added `split_clauses()`, per-clause `eligible()`, normalized quote deduplication, and distinct-file `_select_multi_clause()` in [retrieval.py](backend/app/services/retrieval.py). |
