# TURSpider with a raw and a compiled catalog

The same local SQL agent answered 1,034 Turkish questions against each catalog. It matched the SQLite reference on **719 questions with the raw catalog and 707 with the compiled catalog**. The compiled arm recovered 44 earlier misses and lost 56 earlier successes. The 12 net losses came from one flight database. Across the other 19 databases, both arms matched 660 references. [Paired result](summary.json) · [Outcomes by database](database-outcomes.json)

| Measure | Raw catalog | Compiled catalog | Compiled minus raw | 95% database interval |
| --- | ---: | ---: | ---: | ---: |
| Unordered SQLite result sets, all assigned | 719 / 1,034 | 707 / 1,034 | −1.16 p.p. | −4.07 to +1.80 |
| TURSpider author's ordered result match, all assigned | 676 / 1,034 | 663 / 1,034 | −1.26 p.p. | −4.27 to +1.66 |
| Unordered sets, both submitted | 716 / 1,014 | 702 / 1,014 | −1.38 p.p. | −3.79 to +1.23 |
| Author's ordered match, both submitted | 673 / 1,014 | 659 / 1,014 | −1.38 p.p. | −3.99 to +1.23 |

Every assignment reached a terminal status and all 1,034 references were valid. The raw arm submitted 1,019 SQL queries and the compiled arm 1,023. The other 15 and 11 attempts reached the tool budget. The registered assigned score includes those outcomes as zero. Six questions had no submission from either arm. The intervals resample all 20 databases and hold the saved outputs fixed. [Generation and model receipts](local-workload.json) · [Raw execution ledger](execution-raw.json) · [Compiled execution ledger](execution-compiled.json) · [Author scoring rules](../../research/multilingual-metrics.md)

## Why the flight database moves the overall score

On the 80 questions for `uçuş_2`, the unordered score moved from 59 to 47. Three improved and 15 regressed. The ordered score moved from 53 to 40. Outside this database, gains and losses balance on both metrics. In the 954 other questions, 41 improved and 41 regressed under unordered matching. These counts locate the overall difference in the observed corpus. [Database transitions](database-outcomes.json)

An independent arm-blind review covered all 18 score disagreements in the flight database. For each of the 15 mismatching submissions, a single change recovered the reference on the same SQLite file. The table assigns one reproduced difference per question. A separate execution verified the saved rows and all 40 diagnostic variants. These edits explain the score on this database. They leave the agent's original tool sequence unresolved. [All 18 disagreements with typed row counts and checks](flight-discordance.json)

| What reproduced the score difference | Gains | Losses |
| --- | ---: | ---: |
| City predicate | 2 | 8 |
| Returned columns | 1 | 2 |
| Choice among tied airlines | 0 | 2 |
| No final SQL submission | 0 | 3 |

![The flight database accounts for all 12 net losses. All 18 flight disagreements are grouped by their verified differences. The Anthony and Aberdeen comparisons show how a trailing space changes the scored result.](../../media/figures/turspider-paired-outcomes.png)

Changing the city predicate accounts for two gains and eight losses. Nine of those ten cases involve equality to a value with a trailing space. The tenth uses a substring match and finds three flights where the exact unpadded reference returns a count of zero. One reference asks about arrivals and uses the departure key. With the padded city, both keys count 21 flights, so this score cannot identify which direction the query used. The return shape is independent of the selected rows. In question 242 both arms select the same 12 carriers. The compiled arm also returns their flight counts. Removing that extra column restores the match. The question asks for at least ten, while the reference uses a strict threshold. All 12 carriers have exactly 100 flights. No carrier sits at the boundary, and the same ties allow several correct answers to a minimum-count question. In questions 231 and 232 the extra difference is which tied carrier the query returns. [All row and source checks](flight-discordance.json)

Three of the flight losses came before a compiled SQL submission. The raw arm matched both scores on each of them. The compiled arm spent five, six and eight counted attempts on repeated requests, respectively. Four additional flight questions stopped in both arms. Every one of those eight episodes counted eleven native attempts, dispatched three tools and executed zero SQL queries. Eight counted attempts per episode were refusals of duplicate non-answer requests in the pinned NVIDIA loop. The surviving logs give these counts and leave the exact requests and their order open. A fictional replay with the same loop and cap reproduces the counts. [Seven recorded cases and the replay binding](flight-budget-audit.json)

The four shared stops ask for the leading city by arrivals or departures. Both columns and both key relations are present. The compiler's default join finder displays the departure equality. In the registered data, each route has equally many reverse flights. The arrival and departure joins therefore give the same leading city, Albany, under either reference. Redirecting eleven arrivals in a temporary SQLite copy changes the arrival answer to Anchorage and leaves the departure answer Albany. The archived runs stop before using either equality. The source edit exposes a separate reason a correct result can conceal the wrong relationship. [Native join output and exact source replay](../structure/turspider-flight-role-observability.json)

## What the catalog helps the agent see

The original city values in the flight database include a trailing ASCII space. Question 186 asks about Anthony. The raw query's unpadded predicate found no airport. The compiled query used the stored spelling and found the one expected row. Question 210 asks about arrivals to Aberdeen. The compiled query used the arrival key and the padded city value. It found 21 flights where the benchmark's unpadded predicate expected zero. Changing just the literal reproduces both score changes, and a second Aberdeen reference shows the same pattern for a flight list. A native lookup replay shows `'Aberdeen '` in the compiled field's five cached examples. Anthony is absent from that display. The episodes retain their final SQL and tool counts, leaving the route to these literal choices unresolved. [The held literal replays](selected-case-replays.json) · [The frozen catalog's exact tool surface](case-catalog-surfaces.json)

In question 495, the raw agent summed injuries by attacking ship and averaged the resulting totals. It returned 2.333. The compiled agent averaged the injury values, returning the reference's 1.077. Its catalog adds a definition that places the number of injured people at the incident level, and the raw tool output lists the field's name and type. Editing the raw aggregation to use that level reproduces the reference result. In question 921, the compiled agent used the dog-to-treatment join that the compiled tool also proposes in replay. The relationship is valid. Several treatments can belong to one dog, so the join changes the average age to 5.467. The raw query checks for treatment with an existence condition and returns the reference's 5.111. Deduplicating the treatment-side dog IDs recovers the reference average from the compiled query. The two examples show why useful field semantics and valid relationships still need the query to preserve the unit being counted. [Independently replayed queries and typed rows](selected-case-replays.json) · [Exact native field and join previews](case-catalog-surfaces.json)

The two cases above hold the source fixed and follow exactly what enters each average. For injuries, the same total of 14 is divided by six ship totals or 13 incident rows. For the dogs, a join adds six repeated observations. At age one it adds one row, at age four two and at age nine three. The six repetitions average six years, higher than the 5.111-year mean across the nine distinct dogs. They raise the joined mean to 5.467. [Read-only probes and exact row counts](case-grain.json)

![TURSpider injury and dog queries change the average when they change the unit of observation. Each panel shows the exact numerator and denominator of the two answers.](../../media/figures/turspider-observation-grain.png)

## Field coverage, keys and the two scoring rules

In 466 questions, every named field in the reference has a direct label shared by the Spanish and Turkish catalogs. The compiled arm moves from 332 to 341 unordered matches in that group. On the 422 questions with at least one unlabeled field, it moves from 279 to 260. These are exploratory groups based on the fields needed by the reference. The questions, databases and field demands differ across groups. [Frozen label strata](field-label-strata.json)

Compilation restores four of the 15 absent source relationships as default join paths. Among the 26 questions whose references use only restored relationships, both metrics are close, with 14 to 13 unordered matches and 11 to 13 ordered matches. Among 86 references that use a still-absent relationship only, both arms get 62 unordered matches. The physical fields remain accessible, so the presence of a default affects one way to find the join. [Source key strata](source-key-strata.json) · [Native compiled pathways](../structure/turspider-compiled-catalog-audit.json)

All submitted queries prepared with SQLite's legacy double-quoted string handling either on or off. The references for 215 questions require the legacy setting. They include ordinary string comparisons. On the original database and scoring settings, this group moved from 166 to 157 unordered matches. Preparing a statement establishes whether SQLite can resolve it. It leaves whether a literal or field matches the question to the query and source. [Exact preparation audit](quote-preparation-diagnostic.json) · [Identifier and quoting examples](../structure/turspider-reference-identifiers.json)

Question-level weighting gives repeated wordings separate votes. Giving equal weight to the 586 unique reference SQL strings within their databases changes the unordered estimate from −1.16 to −0.43 percentage points, with an interval of −3.41 to +3.03. In the original scoring, 43 raw and 44 compiled answers match unordered rows and fail the author's ordered metric. Their two effects agree in direction at the corpus level. [Reference weighting](repeated-reference-sensitivity.json) · [Raw author results](author-raw.json) · [Compiled author results](author-compiled.json)

## Fewer requests, longer calls

Compilation took 3 hours 8 minutes and 326 successful local model calls. The compiled answer arm used 2,710 successful generation calls and 1,531 SQLite executions, compared with 3,443 and 2,158 for the raw arm. Its median successful generation call took 16.75 seconds, up from 10.43. Across the 1,014 questions with both submissions, the median paired episode took 4.31 seconds longer with the compiled catalog. The two answer stages differ by 71.43 minutes. Recorded model calls account for 66.37 minutes of that difference, leaving 5.06 in the rest of the stage. These are sequential runs on one Mac using the same pinned checkpoint. The receipt data measure call duration and stage wall time. Per-call token counts are incomplete. [Exact workload and profile](local-workload.json) · [Model checkpoints](../../research/local-model-checkpoints.md)

![Successful generation calls fell from 3,443 to 2,710. Their durations account for 66.37 of the 71.43 extra minutes in the compiled answer stage.](../../media/figures/turspider-local-workload.png)
