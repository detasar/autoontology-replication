# Failure and provenance audit

Recorded on 27 November 2026 after the BIRD answer processes started and before viewing any arm’s execution scores. The protocol’s assigned outcomes and estimators remain fixed.

## Catalog relationships

Select a reproducible BIRD slice of 24 inferred physical column pairs by ascending SHA-256 of the salt `20261127` and the five endpoint identifiers. A pair must be absent from the declared foreign-key table in its inferred direction. Each source column contributes up to its first 1,024 distinct non-null values in SQLite ordering. Test their membership in the target column on the same frozen source file, with a 12-second query deadline. Record proportion observed, default-join-path metadata and missing or timed-out checks. Membership is evidence about observed value overlap. Declared semantics, key uniqueness and referential intent require separate evidence. The case table contains identifiers and counts only.

## Failure review

For each native paired SQL contrast, inspect a deterministic slice of primary outcomes with at most eight transitions in each direction. Rank the eligible IDs by SHA-256 of `20261127:<dataset>:<item_id>`. Inspect predictions in a deterministic A/B order without their arm names. Where evidence supports a primary code, record the earliest evidenced failure from this ordered set.

| Code | Evidence required |
| --- | --- |
| Infrastructure | Runtime journal records an absent prediction, exhausted budget, or transport failure before there was executable SQL. Record that diagnostic separately. |
| Invalid SQL | The read-only evaluator records rejected syntax, statement class, safety boundary, or an execution timeout. |
| Schema linking | The observed query uses an incompatible table or column, or the evaluator identifies an unresolved table/column. Inference from result mismatch alone is insufficient. |
| Join choice | Joined endpoints, cardinality or table connectivity differ in a way that accounts for the result difference. Inspect the pinned schema and reference result when possible. |
| Literal/filter | A relevant constant, comparison, value normalization or filter is missing or changed. |
| Aggregation/granularity | Distinctness, grouping, cardinality, ordering tied to a limit, or aggregate choice accounts for the result difference. |
| Other/unclear | Several explanations remain viable, or the evidence fails to establish an earlier code. |

For memory, rank up to eight question IDs per direction with the same procedure, using the sign of its paired score change. Read the selected source-turn IDs and sanitized excerpts side by side with the answer and reference or rubric. Codes are unsupported claim, wrong time or chronology, missed update, incomplete evidence, conflicting or ambiguous history, and infrastructure/judging failure. Keep the cited source IDs, masked evidence and reasons in the review record. Public evidence contains aggregate code counts and eligible neutral IDs without transcript excerpts or raw answers. Inspect the observed path and mark any retrieval-fallback case. The adjudication is a descriptive case audit with a single coding pass. It supports failure examples and prevalence within the sampled disagreements only.
