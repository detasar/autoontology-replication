# Multilingual evaluator amendment, version 1

Registered 27 November 2026 before benchmark inference. This amendment adds offline
secondary author metrics and an evaluator-only TEXT decoder. It does not generate
predictions or replay any model tool or past trajectory. Adoption requires the
coordinator's independent review and actual offline reference checks.

## Primary decoding amendment: utf8_surrogateescape_v1

Offline reference preflight identified two proper SQLite TEXT results in `wta_1`
whose legacy bytes fail Python's default UTF-8 decoder. Multilingual evaluator
connections now decode TEXT with UTF-8 `surrogateescape`, symmetrically for gold
and predictions. Valid Unicode remains `str`; invalid byte sequences round-trip
through surrogate characters without replacement or collision. BLOB remains
`bytes`, and nulls and numbers retain their types. No decoded values are exported.

`bounded_query(path, sql, seconds=30.0, max_rows=100000, ordered=False,
evaluator_text=True)` preserves existing positional callers. Default results
remain unordered row sets, collapsing duplicate rows. `ordered=True` returns a
list retaining duplicates and SQLite's returned order. The primary multilingual
score remains single-database unordered-set execution match; this is not Spider
Test Suite Accuracy. Summaries identify the decoder version.

Historical BIRD scoring explicitly selects `evaluator_text=False`, preserving
its default decoder and prior database provenance. The native SQL model tool,
`connect`, and direct `execute` defaults are unchanged. The authorizer, immutable
read-only URI, deadlines, process wall ceiling, row bound, and extension ban
remain in force. Ordered execution without `ORDER BY` follows SQLite's returned
order exactly, as in the Turkish author implementation.

## Frozen inputs and binding

Use the existing `cohort.json`, `inputs.jsonl`, `gold.jsonl`, run `manifest.json`,
and `events.jsonl` formats. The secondary scorer requires the amended full cohort:
1,034 `MultiSpider:<numeric-source-ID>:es` plus 156 `:en` IDs, or 1,034
`TURSpider:<numeric-source-ID>:tr` IDs, over 20 databases. It selects every Spanish
or Turkish item, not just items with successful generations. It does not change
the original subset-preparation command or silently expand an existing cohort.
The coordinator must supply the full registered assignment.

All IDs, database counts, registered dataset revision, input/gold hashes, database
hashes, and run/cohort assignment must match before author evaluation. Supply the
original source file with the recorded `source_sha256`, also verified against
the trusted official SHA-256 in [DATA.md](../DATA.md). Each gold SQL/database
pair is checked against that source's stable ID. Spanish also requires the full
English source with `english_sha256`, independently bound to its official hash;
all 1,034 source pairs must align on ID, database and exact SQL. Every input must
contain its language's exact official question (English uses its own source)
and blank evidence, as in dataset preparation.

Recompute the English controls from all official Spanish rows: within each
database take up to eight lowest hexadecimal SHA-256 digests of the UTF-8 string
`20261127:MultiSpider:<source ID>`, with the source ID as the stable tie-breaker.
The frozen English IDs must equal that selection exactly, retaining 156 controls.
These checks follow the basic schema, assignment and database lineage checks.

Database entries always bind `path` to `sha256`. If supplied, `source_sha256`
and `canonical_sha256` bind `source_path` and `canonical_path`, respectively,
falling back to `path` when an additional path is absent. Extra provenance paths
require their digest. Gold entries may additionally bind `source_sql_sha256` to
the UTF-8 SQL bytes. Every supplied digest of these forms is verified.

The existing exclusive run snapshot lock freezes exact manifest and event bytes;
exports record both SHA-256 hashes. The lock is transient and is the only write
to a run input directory. Source files, databases, and author references receive
no writes. Git checks disable optional index locks and vendor imports disable
bytecode writes. Output must be outside input, source and database directories.
An output file is created exclusively and is never overwritten.

## Spanish author structural exact match

Use MultiSpider Git commit
`312228b68ae6b35a033b5ffc967e3022b6076d16`, an exact clean tracked checkout.
The official `tables_es.json` artifact must have SHA-256
`4f85a31a72fe94f0d7f2f657e39d783183198fd979aa922c1367512bd5745e5c`.
Dataset revision remains `8e159f59bf5ba1f4e89977cece36402f84925405`.

The implementation imports `third_party.spider.evaluation`, uses official
`build_foreign_key_map_from_json`, and constructs `Evaluator(..., "match")`.
It supplies native `Schema` objects via a protected replacement for `get_schema`
during construction only. This reads the same `sqlite_master` and
`PRAGMA table_info` fields using immutable read-only connections and quoted table
identifiers. Each assigned database must exist and match its digest. No default
vendor SQLite connection or execution scorer is called.

Gold must parse explicitly through official `get_sql` before any prediction is
evaluated; parser failures become `evaluator_invalid_gold_parse_error` rather
than reaching the vendor's fallback to an empty gold structure. Unsupported
predictions are observed incorrect. The official structural exact metric uses
foreign-key canonicalization with `DISABLE_VALUE=True` and
`DISABLE_DISTINCT=True`; it does not require literal-value or DISTINCT agreement.
It compares the official SQL structures rather than executing SQL.

Install the optional `author-metrics` extra in the scoring environment
(`nltk==3.9.2`). Provision NLTK `punkt_tab` offline and set `NLTK_DATA` to its
parent data directory. The coordinator-reported packaged acceptance route uses
NLTK 3.9.2 and ran all 42 synthetic tests with no skips, including the actual
official-parser test. It supplies the packaged dependency directory through
`PYTHONPATH`, tokenizer data through `NLTK_DATA`, and pinned references through
`AOBENCH_REFERENCE_ROOT`. The connector runs that same route after this correction;
its recorded exit codes are the final candidate's acceptance evidence. The scorer
does not fetch dependencies or tokenizer data and fails closed when they are missing.

```sh
NLTK_DATA=/private/scoring/nltk-data python -m aobench.author_metrics \
  --cohort /private/cohorts/multispider-full \
  --run /private/runs/spanish-raw \
  --source /private/sources/multispider/dev_es.json \
  --english /private/sources/multispider/dev_en.json \
  --reference /private/references/multispider \
  --tables /private/sources/multispider/tables_es.json \
  --output /private/metrics/spanish-raw-structural.json
```

## Turkish author ordered execution

Author commit `49bb962d60bac1718e33113fb8ca4a7824e53bb2`, with public
`evaluate.py` SHA-256
`d8854846dad5e4e561722aed2fff0b18e888b677062cb8ce5e1a63b7b6712b56`.
Dataset revision remains `b01f5fc8608604aa2f96c1332110b7217bebe7ac`.
A read-only source-file snapshot at `--reference/evaluate.py` is sufficient:
the exact file hash, rather than the presence of a Git clone, verifies the code.

After verifying the entire file hash, extract and call only the official pure
`SpiderEvaluator.turkish_char_analysis` method through its AST, unbound with
`None`. No vendor imports, spreadsheet initialization, main, or direct SQL runs.
Apply the authors' `.strip(',.;')` to gold and prediction, then apply the Turkish
replacement method to prediction only. Both SQL strings run through the same
bounded read-only evaluator connection with the versioned decoder. Equality is
Python list equality, retaining order and duplicates; no sorting or set conversion.
The secondary score is the authors' ordered execution metric, not their separate
string exact-match count. Empty/missing/failed generations score zero on valid
gold; invalid gold execution is reported separately. No generation is rerun.

```sh
python -m aobench.author_metrics \
  --cohort /private/cohorts/turspider-full \
  --run /private/runs/turkish-ontology \
  --source /private/sources/turspider/dev.tsv \
  --reference /private/references/turspider \
  --seconds 30 --max-rows 100000 \
  --output /private/metrics/turkish-ontology-ordered.json
```

## Denominators, exports and interpretation

Exports contain safe aggregate provenance and neutral item ID/status/correctness
records, with no prompts, SQL, result rows, private paths, or exception strings.
`assigned` is 1,034 for the selected language; `cohort_assigned` includes English
controls when present. `observed` counts nonempty SQL from successful generations,
including SQL that proves invalid; `observed_valid_gold` intersects those items
with usable gold. `accuracy_on_valid_assigned` uses every valid assigned item,
so missing and generation failures contribute zero. `accuracy_on_valid_observed`
uses observed items with valid gold. `evaluator_invalid` and its cause counts
remain separate; no accuracy is emitted when its denominator is zero.
`PARTIAL` identifies incomplete generation coverage. The summary includes exact
snapshot hashes, source/gold/cohort hashes, SQLite version, metric definition,
reference hashes, decoder, bounds, and Spanish parser dependency version.

Synthetic tests cover duplicate and two distinct invalid TEXT byte sequences,
BLOB/Unicode/null/numerics through `bounded_query`, unchanged native decoding,
unequal ordered but equal unordered results, catalog safety, fixed-hash Turkish
normalization, full cohort binding, missing assigned-zero results, and malformed
manifests rejected before evaluator construction. The optional official Spanish
synthetic test uses native parsing, exact match and foreign-key mapping, plus
invalid gold/prediction and artifact hash rejection. Synthetic fixtures substitute
only trusted artifact hash constants; source prompts, blank evidence, official
anchor membership and regenerated local-hash tampering are exercised through the
production binding checks. The full synthetic Spanish fixture has four rows in
one database and at least eight in each of the other 19, producing exactly 156
registered English anchors among 1,034 Spanish items.

Separately, the coordinator reports actual reference-only validation: 1,034/1,034
Spanish primary checks, including both reversible legacy TEXT cases, and the
structural parser; 156 exact English controls; and 1,034/1,034 Turkish ordered
checks. This worker does not access benchmark source data or rerun that validation.
Reference-only validation and synthetic tests establish no generated model
performance. Final independent review belongs to the coordinator.

These secondary metrics do not imply execution comparability with published
paper results from different models, cohorts, prompts or generated predictions.

## Source edition audit

The English and Spanish MultiSpider source rows all share their database and reference SQL. The 156 matched English questions hold those inputs fixed while the natural-language question changes. The authors also publish localized schema labels. Our agent imports the original physical SQLite identifiers, and the `tables_es.json` file supplies the foreign-key mapping used by the separate structural scorer. [MultiSpider data and schema editions](https://github.com/longxudou/multispider#dataset-and-model) · [Verified input channels and counts](../results/structure/multilingual-edition-audit.json)

TURSpider changes the physical identifiers, some cell values and the starting foreign-key declarations. Across the 20 corresponding databases, MultiSpider declares 63 distinct directed endpoints and TURSpider declares 49. Forty-eight are shared. Fifteen original endpoints disappear across six databases. One new declaration sends the original concert bridge key to its own column. SQLite reports a foreign-key mismatch for the self-reference. The intended cross-table equality still preserves all ten typed bridge tuples in both sources. We used the registered SQLite hashes, aligned table shapes and translations, and checked all 439 source column ordinals. An independent check reproduced the source differences. [TURSpider translation procedure](https://doi.org/10.1109/ACCESS.2024.3498841) · [All directed endpoints and concert replay](../results/structure/multilingual-key-endpoint-audit.json)

The five databases with fewer declarations lose 14 endpoints. Running those 14 equalities gave the same typed key pairs and multiplicities in both versions, including unmatched keys. Rankings matched 510,436 of 510,437 rows in both editions, with the same unmatched player key. The 350 references in these five databases use at least one affected equality at the same 114 positions. Four more use the original concert route. This counts direct, locally bound column equalities in the frozen references. The Turkish paired result covers a localized edition with different questions and physical inputs. [Read-only replays in two SQLite versions](../results/structure/localized-missing-key-census.json) · [Broader source inventories](../results/structure/multilingual-edition-audit.json)

| Source database | Fewer distinct declarations in Turkish | References with an affected equality, in either edition |
| --- | ---: | ---: |
| Course Teaching | 2 | 10/30 |
| Dog Kennels | 3 | 24/82 |
| School Network | 4 | 28/56 |
| World | 2 | 42/120 |
| Women's Tennis | 3 | 10/62 |
| **Total** | **14** | **114/350** |

The compiled Turkish catalog restores four of the original 15 missing endpoints. Each recovered path is enabled as a default. Before Turkish scoring, we grouped the 1,034 reference positions by whether they explicitly need a restored or still absent equality. The same 916 positions need neither, 26 use only restored links, 86 use only links still absent from the compiled layer, and six need both kinds. The rule resolves aliases within their SQL scope and stops at direct equalities of physical fields. It describes the expected queries and leaves alternate solution paths open. [Timed reference-only census](../results/structure/multilingual-key-endpoint-audit.json) · [Recovered endpoints](../results/structure/turspider-compiled-catalog-audit.json)

### Physical fields without a direct semantic label

The Spanish raw and compiled catalogs contain the same 439 physical fields in 80 tables. The compiled catalog has 375 direct column labels linked to the term for the same table. Of the 64 other fields, 54 belong to tables that have a term and ten belong to five tables without an individual term. Some of those tables appear through an SQL attribute. For example, the `Singer Concerts` attribute traverses `singer_in_concert` and preserves the physical singer–concert pairs. All 375 direct labels have a description. In 308 cases the label text differs from the physical field name, including differences in casing and spaces. The recorded type is the same for all 375 mappings. [Column coverage and build bindings](../results/structure/multispider-reference-field-coverage.json) · [Singer–concert bridge replay](../results/structure/multispider-compiled-catalog.json)

Preparing the 1,034 reference queries in SQLite requested at least one named field without a direct label in **528** cases. In **454**, the field belonged to a table with a term. In **74**, a field belonged to a table without its own term. The corresponding matched-English subset had **74** of 156 reference positions with such a field. Both catalogs retain the same physical fields. In a separate replay, the native name-search branch returned all ten fields from the five tables without their own term in both arms. Each lookup supplied the known physical table name. A stored semantic label establishes a lookup option. The saved SQL records contain the final SQL and tool counts, so the lookup that led to a field choice remains open. [Reference read census](../results/structure/multispider-reference-field-coverage.json) · [Native SQL record](../aobench/native.py)

The field census captures SQLite's requests for read authorization during query preparation. It prepares each reference separately under immutable, read-only access. A unique comment keeps repeated SQL from sharing a prepared statement in the reference probe. SQLite 3.53.1 and 3.51.0 produced identical per-reference field lists. Whole-table reads with an empty column name are counted separately. An independent check used a fresh immutable connection for each of the 1,190 Spanish and matched English references. It reproduced every field list without executing the result query. [Exact source and method receipts](../results/structure/multispider-reference-field-coverage.json) · [Read-only catalog query](../results/structure/multispider-direct-labels.sql)

### When SQLite needs the original Turkish letters

Preparing all 1,034 reference queries identified 949 that request at least one physical name containing a Turkish letter. Of these, 653 read a table and a column with such names, 173 read a named column under a table with an ASCII name, and 123 read a table with a Turkish letter while the requested column names were ASCII or the query requested a table read alone. The 949 references touch 47 distinct localized table addresses and 189 localized column addresses. Addresses are scoped to each database and table. [Turkish reference and name census](../results/structure/turspider-reference-identifiers.json)

Each probe held the rest of the address fixed. Changing only ASCII letters to uppercase resolved all 236 used localized addresses to the same physical objects. Replacing the 12 Turkish-specific glyphs with their ASCII counterparts left all 236 unresolved. Full Unicode uppercase left 47 table names and 182 column names unresolved. Seven columns retained their binding. Every one of the 949 reference queries touches an address that failed in the separate probe under either of the two transformations. SQLite 3.53.1 and 3.51.0 gave the same results. An independent native check reproduced all 1,034 reference preparations and 708 isolated probes. [Exact probe totals](../results/structure/turspider-reference-identifiers.json) · [SQLite identifier comparison](https://www.sqlite.org/c3ref/stricmp.html)

The preparation step checks the source SQL and resolves its physical names. The isolated probes can explain a failure when the submitted SQL changes an identifier. The observed performance comparison scores the whole submitted query. [Scoring and validation](#denominators-exports-and-interpretation)

### A quoted misspelling can run successfully

The registered SQLite connection treats an unmatched double-quoted expression as a string literal in some positions. On `konser_şarkıcı`, `SELECT "şarkı_ismi" FROM "şarkıcı" AS q` returned six distinct song names. Changing only the spelling to `"sarki_ismi"` returned the text `sarki_ismi` six times. Adding the `q.` qualifier to that spelling made SQLite report a missing column. Across 189 used localized column addresses, substituting the Turkish letters in an unqualified, double-quoted projection returned a string literal in every case. Full Unicode uppercase did so in 182 and preserved the original column in seven. Qualification or disabling the legacy double-quoted string setting turned those literal fallbacks into missing-column errors. SQLite 3.53.1 and an independent 3.51.0 C replay agreed on all 3,024 projections. [Projection matrix and exact queries](../results/structure/turspider-reference-identifiers.json) · [SQLite's legacy string handling](https://www.sqlite.org/quirks.html#double_quoted_string_literals_are_accepted)

The original reference SQL also depends on that setting. Of 1,034 unmodified references per edition, 213 Spanish and 215 Turkish queries prepare only when the legacy setting is enabled. The 213 Spanish positions are all among the 215 Turkish positions. In one reference, `WHERE isim = "Kyle"` expects a string. The strict connection rejects it, while changing that literal to single quotes gives the same one-row result, grade 12, as the original query under the registered setting. We preserve the original scoring setting. For a held-query diagnostic we prepare the exact saved SQL with that setting enabled and disabled. A difference flags dependence on the setting. The query and its reference determine whether it was meant to read a column or compare a literal. [Reference preparation and literal replay](../results/structure/turspider-reference-identifiers.json) · [Connection option](https://sqlite.org/c3ref/c_dbconfig_defensive.html)

## Replaying a structural-score difference with the SQL held fixed

After verifying both generations and both score ledgers, match the Spanish assignments by question ID. Bind each author and execution ledger to the same prediction snapshot. Classify each pair by which original predictions the author parser could read, then sum structural gains and losses within those four groups. Read the primary execution outcome independently. This yields the original assigned contrast and the overlap between successful execution and parser errors. [Accepted coverage matrix](../results/multispider/author-parser-coverage.json)

For the prefix-only check, start with pairs in which exactly one submitted query parsed under the author scorer. Keep those whose archived SQL strings become byte-identical after deleting one literal `main.` before a physical table name. Exclude cases with any additional edits or an ambiguous table binding. Open the exact registered SQLite file with an immutable, read-only connection. Compare both ordered results, including value types and duplicate rows, and then compare their original author statuses. In case 259, both forms return 10 employees. The original form with `main.` receives a parse error, and the other receives an exact structural match. [The 49 qualifying pairs and the exact witness](../results/multispider/author-parser-diagnostics.json)

For a separate sensitivity, retain the original outputs and test two narrow edits in replay copies. Strip a default schema prefix only from a named physical table with no CTE shadow of that name. Insert `AS` only before an implicit alias of a physical table. Reparse and check that each edited SQL tree equals the original apart from the removed qualifier. Run the fixed author evaluator on the three replay policies, one edit type at a time and both together. Keep the resulting counts alongside the original structural and primary scores. The bulk replay estimates scorer sensitivity. The exact prefix-only test also checks the physical rows. [Replayed syntax policies](../results/multispider/author-syntax-sensitivity.json)

## What repeated reference queries mean for the comparison

The published Spanish split has 1,034 assigned questions and 564 distinct reference SQL strings within their databases. There are 470 two-question groups with identical SQL. In 466 of them the natural-language wordings differ. TURSpider has 586 distinct reference strings, with 446 pairs and one triple sharing a string. The 156 matched English items have 152 distinct SQL strings. These repetitions can show whether a wording change affects the agent's result on the same target query. The registered comparison keeps every question and resamples whole databases. [Exact reference repetition by cohort](../results/structure/sql-reference-repetition.json)

A secondary analysis, specified while both multilingual score comparisons were still pending, gives every exact SQL group equal weight within its language and database. It averages the questions within a group before applying the same paired database bootstrap. Groups are defined by the exact published SQL bytes. The original source-validity exclusions and missing-answer rules still apply. The secondary analysis also reports how many repeated groups are correct for every wording, only some wordings or none. BIRD has 500 unique reference strings within its databases. Giving each SQL group equal weight reproduces its original 1.80-point result. [Reference-group counts](../results/structure/sql-reference-repetition.json)

## Multiple valid joins can share one default

The accepted Spanish catalog maps all 15 counterparts to semantic endpoints. Twelve are eligible for default join paths. The remaining three keep their column references. The default rule treats multiple roles in the same source table pointing to the same target attribute as a group. It selects one role for a generic join. The code can ask the compiler model for a choice and otherwise sorts by source field name. The saved catalog gives the actual selections independently of that decision path. [Native default-selection rule](https://github.com/NVIDIA/auto-ontology/blob/e83ea37c74408bf1babdc6a2f75a0abd9f85f7a7/auto_ontology/semantic/semantic_fk.py#L296-L425) · [Full endpoint comparison](../results/structure/turspider-compiled-catalog-audit.json)

The native join renderer selects the current student address in MultiSpider and the permanent address in TURSpider under either table order. Both roles match 15 rows, and 14 students have different keys for the two roles. The default flight role also switches, from arrival to departure. In MultiSpider, both exact route-key joins find zero airports because every flight row has a leading space in both codes. In TURSpider, either exact join matches all 1,200 rows. Trimming the Spanish route codes aligns all four typed flight key columns with TURSpider. Case 216 counts zero under the unchanged Spanish reference and one under the unchanged Turkish reference. [Exact emitted join lines and original SQLite replays](../results/structure/turspider-compiled-catalog-audit.json)

In the native `Friend` tool replay, the exposed default used `student_id` and a separate column description retained the `friend_id` reference. The latter is necessary in case 890 to return the friend's name from the second alias of `Highschooler`. Replacing that equality with the default returns the student himself. Both sets contain one row and share none. Across all ten reference queries with a directly resolved nondefault equality in the three audited groups, replacing that one equality changes six result sets. Two unchanged references return empty sets in both versions, and the other two return the same count of one. [Two-role picture](../media/figures/multispider-join-roles.png) · [All one-condition replays](../results/structure/multispider-default-role-replay.json)

The ten reference items contain five distinct original/edited SQL pairs. The authors' exact structural scorer accepts all five pairs, including the three where SQLite returns a different set of rows. Both roles normalize to the same target key in the published map. Leaving the map empty in a separate diagnostic still gives ten exact matches, even though the parsed join predicates differ. Under the pinned comparator, matching the table units and scored clauses suffices here. Join conditions can contribute some keywords, but the columns of an ordinary equality in `ON` are never checked directly. The registered comparison keeps both metrics. [Pinned exact match](https://github.com/longxudou/multispider/blob/312228b68ae6b35a033b5ffc967e3022b6076d16/third_party/spider/evaluation.py#L485-L512) · [Keyword checks](https://github.com/longxudou/multispider/blob/312228b68ae6b35a033b5ffc967e3022b6076d16/third_party/spider/evaluation.py#L292-L349) · [Both scores for each replay](../results/structure/multispider-role-scorer-replay.json)

### Interpretation with earlier Spider evaluation

Spider evaluation research shows why the two scores are useful together. Across 21 Spider submissions, Zhong, Yu, and Klein found both false positives and false negatives for an adapted exact-set comparator against their distilled test suites. Their execution comparison also found false positives when a query was evaluated against a single database. Our role substitutions are a targeted diagnostic on the published MultiSpider files. Disagreement in returned rows supplies a concrete counterexample to query equivalence. Agreement on that one file leaves equivalence open. The ten substitutions do not estimate the error rate of either scorer across the full benchmark. [Spider metric study, Tables 1–2 and Section 6.2](https://aclanthology.org/2020.emnlp-main.29.pdf#page=6)
