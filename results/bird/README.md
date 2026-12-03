# BIRD SQLite Mini-Dev 1024

All 500 questions and 11 official Harbor SQLite databases were evaluated. Each reference returned a nonempty result. Both native arms used the same NVIDIA ReAct agent, GPT-6.1 Sol at low reasoning, source file, BIRD evidence, and tool and execution budgets. The ontology arm used a second copy of the raw catalog, compiled by NVIDIA's native library. The third arm received the schema and evidence in one prompt. [Registered design](../../research/protocol.md) · [Exact edition and configuration](../../research/amendments.md)

| Arm | Assigned | Generated | Correct | Assigned EX |
| --- | ---: | ---: | ---: | ---: |
| Raw catalog, native agent | 500 | 497 | 437 | 87.4% |
| Compiled catalog, native agent | 500 | 500 | 446 | 89.2% |
| One-call schema prompt | 500 | 500 | 393 | 78.6% |

**Main matched comparison.** Compilation changed execution accuracy by **+1.8 percentage points**. The 95% paired database-cluster bootstrap interval was **0.00 to +3.07 points** over 10,000 replicates. Leaving out one database at a time gave effects between +1.55 and +2.42 points. Of the 500 questions, 22 improved, 13 regressed, 424 were right in both arms and 41 were wrong in both. Accuracy improved on seven of the 11 databases, declined on two and was unchanged on two. [Paired native outcomes](paired-native.json) · [Database and official difficulty breakdown](stratified-summary.json)

The raw arm reached the tool budget twice and had one model request error. These three attempts stayed in the 500-question denominator and were all correct in the compiled arm. The raw result carries the instrument's partial generation-coverage status. A descriptive restriction to the 497 questions with a generated query in both native arms gives 437 and 443 correct, respectively. The main estimate uses the full assignment. [Raw outcome ledger](outcomes-raw.json) · [Compiled outcome ledger](outcomes-ontology.json)

**Whole workflow comparison.** Compiled agent execution accuracy exceeded the schema prompt by **10.6 percentage points**, with a 95% database-cluster interval of **+3.74 to +19.88 points**. On 74 questions only the compiled agent was correct, and on 21 only the schema prompt was correct. This contrast includes agent tools, access to execution feedback, and compiled retrieval. [Paired schema contrast](paired-schema.json) · [Schema outcome ledger](outcomes-schema.json)

Matching each question across all three workflows shows what changed beyond the two means. The compiled agent is the only one with a correct result on nine questions. Two of those nine are raw generation failures and seven are returned results that miss the SQLite reference. The other 13 compiled gains recover questions the schema prompt answered correctly. For example, the one-call and compiled versions both got the card-text count right. The raw SQL used the presence of a description where the compiled SQL used the field that identifies textless cards. In the ranking case the raw agent alone was correct. The compiled SQL used the wrong order for rank, and reversing just that order restored the expected rows. [All three score statuses](three-workflow-transitions.json) · [Held card and ranking queries](../structure/paired-mechanism-witnesses.json)

| One-call schema result | Raw miss to compiled success | Raw success to compiled miss |
| --- | ---: | ---: |
| Correct | 13 | 7 |
| Incorrect | 9 | 6 |

The BIRD catalog contained 76 physical tables. Compilation recorded semantic coverage for 73 tables and produced 763 semantic-layer vectors. All 11 databases passed the build gate. The clone and compilation took 711 seconds. Prices applied to recorded usage give estimates of $1.14 for compilation, $3.78 for raw answers, $5.75 for compiled answers and $1.77 for schema answers. The raw arm started 2,280 model requests and recorded 2,279 successes. The unreturned request's billable outcome remains unknown. The compiled agent recorded 1,809 successful calls and used 4.78 million input tokens, versus 3.43 million raw. Its successful-answer p50 was 9.49 seconds vs 10.98 seconds raw, and its p95 was 29.65 vs 27.88 seconds. Both native arms used five concurrent workers. [Runtime and input digests](run.json) · [Timing and usage](receipt-summary.json) · [Coverage](catalog-coverage.json) · [Pricing basis](https://developers.openai.com/api/docs/pricing)

Including compilation, the compiled workflow recorded 2,213 successful model calls, 66 fewer than the raw workflow on the 500 assignments. At the observed mean of 0.94 fewer successful calls per question, the 404 build calls would be offset after about 430 questions with the same mix. Recorded token usage gives a higher estimated charge for the compiled answers themselves, even before the build. [Call counts and historical token-price estimates](receipt-summary.json)

### What the compiled catalog can show

The native compiler filled cached samples on 720 of 800 physical fields and a format hint on 42. A replay of the same column lookup in both arms shows the raw integer field `isTextless`, with a description and a cached example `0` added to its compiled view. Only 115 of the 56,822 source card records have the positive flag. On `frameVersion`, the full compiled tool output gave `YYYY` as a format and showed `future` among its values. Replaying the profiling query on the same file returned three years in the 1,000-row sample. The compiler's separate distinct-value lookup added `1997` and `future` to the stored examples. Giving `future` to the same format-detection helper yielded no common format. This replay reproduces the stored year hint and value list under two SQLite versions. Both saved queries in case 69 still took a text maximum and selected the nonyear label. The available cues and the submitted comparison can be checked independently. [Exact catalog and tool replays](../structure/sql-catalog-profile.json) · [Case 69 SQL edits](shared-failures.json)

![Replaying the first 1,000 cards yields three distinct years and a YYYY format. The separate distinct lookup also finds 1997 and future. Both original queries choose future and count 93 cards. Casting both comparisons recovers 25,500 cards from 2015.](../../media/figures/bird-frame-version-profile.png)

### Which reference fields have labels

| Fields named by the reference | Questions | Raw correct | Compiled correct | Gains | Losses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Every named field has a direct label | 45 | 41 | 42 | 2 | 1 |
| A field lacks a label, and all tables with named reads have terms | 406 | 355 | 360 | 17 | 12 |
| A named field belongs to a table without its own term | 49 | 41 | 44 | 3 | 0 |

All 500 references read at least one named field. In 444 of the 455 references with an unlabeled field, every unlabeled field was a source or target of a declared SQLite foreign key. These fields remained in the physical catalog. The group with labels for every field includes the card textless-flag example, and its bootstrap interval ranges from −12.00 to +6.82 percentage points. The 49 references on tables without their own terms use the three associative tables. Their three gains can each be recovered by edits that preserve the original joins. These exploratory groups measure what the reference SQL reads. The available logs leave the agent's lookup path open. [Exact census and uncertainty](../structure/sql-reference-field-gaps.json) · [Bridge case replays](../structure/bird-bridge-row-replay.json)

A blinded audit reviewed eight disagreements in each direction. Four involved execution timeouts, three involved schema linking, and six involved literal choice, value representation, or filtering. The catalog audit checked all nine inferred physical source-to-target pairs absent from the declared relation table in that direction. Eight had full overlap among sampled distinct source values and one had partial overlap (1,023 of 1,024). These figures describe the sampled cases and the pinned database snapshot. [Disagreement audit](disagreement-audit.json) · [Inferred relationship audit](inferred-join-audit.json) · [Predefined rules](../../research/audit-rules.md)

A follow-up examined every distinct value for those nine pairs on the same verified seeds. Four pairs had complete overlap. One inferred Card Games join enabled in the default paths yielded 19,568 joined rows and zero same-card UUID matches. [Full relationship census](inferred-join-census.json) · [Scientific validity audit](../../research/scientific-validity.md)

The 60-second sensitivity check replayed all 20 original timeout predictions. Both arms recovered the same Financial question, yielding a +1.8 percentage point paired difference at both evaluated deadlines. [Deadline replay and execution plans](timeout-60s-audit.json)

## Three gains that leave the existing joins intact

The compiler named joins through three bridge tables without assigning each bridge its own term. All 24,463 records in those tables survived one-for-one when we ran the stored SQL. Among the 49 benchmark references that name a bridge, nine express all of the corresponding roles as direct equalities in one scope. Across the 49 questions the raw arm scored 41 and the compiled arm scored 44, with three gains and no losses. In the following read-only replays, one selection or reporting change recovers the reference with the raw join conditions intact.

| Question | Saved raw result | Edit applied to the saved SQL | Result after the edit |
| --- | --- | --- | --- |
| 365 · average powers by gender | 7.90 for men and 6.70 for women | Remove two added name exclusions from the eligible population | 7.87 and 6.87, matching the reference |
| 374 · most powers at the lightest reported weight | 49 powers | Pick the smallest positive weight, 14 kg. There are 172 records at zero kg. | 18 powers, matching the reference |
| 483 · carbon–carbon bonds by observed type | 843 single, 478 double and 0 triple | Keep the counts and omit the zero-count category | The two observed bond types with their original counts, matching the reference |

A separately executed SQLite 3.51.0 replay reproduced the benchmark’s unordered sets and the typed row multisets after each edit. The historical records identify the final queries. The particular catalog output that informed a decision remains open. [Stored bridge expressions, query coverage and exact case evidence](../structure/bird-bridge-row-replay.json)

## Finding the column left the comparison to SQL

Of the 41 questions both agents missed, three had different submitted text that produced the same SQLite rendering with SQLGlot 30.17.0. In 38 the renderings differed. The census compares submitted text and parser renderings. Equivalent meaning requires separate evidence. Among the 424 questions both arms answered correctly, 353 had different renderings. [All 500 paired renderings by score transition](shared-failures.json)

The first of the three shared misses by question ID asked for the latest frame version among zero-mana cards and the count of **all** cards at that version. Both models located `cards.frameVersion`, a `TEXT` column labeled **Frame Version** in the compiled catalog. Both took the text maximum, `future`, and counted 93 cards. The author’s query took the numeric maximum and counted 25,500 cards at `2015`. The two locations that use the version value can be changed independently. [Catalog field mapping](../structure/bird-catalog-inventory.json)

| Value ordered in the maximum | Value compared on the left of the outer filter | Result |
| --- | --- | --- |
| Stored text | Stored text | `future`, 93 cards in both saved replies |
| Cast to `REAL` | Stored text | Empty |
| Stored text | Cast to `REAL` | Empty |
| Cast to `REAL` | Cast to `REAL` | `2015`, 25,500 cards, the reference result |

With only the inner cast, the aggregate supplies the real number `2015.0`. In the outer text comparison, it becomes the string `2015.0`, and the database stores `2015`. With only the outer cast, the aggregate still supplies the name `future`. The numeric comparison cannot interpret that name as a number. The two casts together change both decisions. The replay holds the chosen field, population, grouping and stored database fixed. An independent GPT-6.2 Astra check reproduced all four results. [Replay, source digests and SQLite versions](shared-failures.json) · [SQLite comparison conversions](https://www.sqlite.org/datatype3.html#type_conversions_prior_to_comparison) · [SQLite aggregate maximum](https://www.sqlite.org/lang_aggfunc.html#max_agg)
