# BEAM 100K

**The full 400-question GPT-6.1 Terra adjudication is complete.** Mean quality rose from 57.47 to 63.44 with graph plus vector retrieval, a paired gain of 5.97 rubric points out of 100. The 95% history-bootstrap interval was +3.43 to +8.82 points. [Terra results, sensitivity and evidence audit](terra-full/README.md)

## Initial graph construction, generation and GPT-5 cutoff

On 27 November 2026 the study ran all 400 assigned questions in each arm across all 20 histories in the smallest published BEAM tier. The fixed GPT-6.1 Sol reader received the same 16,000-character ceiling in both arms. The control used original turns selected by native vector retrieval. The other arm could also select original turns reached through NVIDIA's native conversation graph. Both arms used the same privacy-screened transcripts. [Frozen source and privacy record](../../research/memory-run-addendum.md) · [BEAM benchmark](https://openreview.net/forum?id=y59hf5lrMn)

| Evidence | Native vector | Native graph and vector |
| --- | ---: | ---: |
| Assigned and attempted questions | 400 | 400 |
| Generated answers | 389 | 388 |
| Fully judged questions in cutoff attempt | 17 | 9 |
| Scored rubric atoms | 57 | 57 |
| Technical rubric failures | 969 | 968 |
| Rubric atoms skipped for a missing answer | 25 | 26 |
| Median successful answer time | 3.60 s | 3.85 s |
| p95 successful answer time | 12.97 s | 12.70 s |
| Median evidence packet size | 14,411 characters | 14,800 characters |

## Graph construction and retrieval

The accepted catalog covered all 20 histories and 12,368 source packets. NVIDIA's native compiler produced 11,601 nodes and 15,638 edges in 5,795 seconds. The receipts recorded 8,197 GPT-6.1 Sol calls and an estimated $51.56 in metered build usage. The build wall time includes transcript indexing and graph construction. [Run status](initial-judging/run-status.json) · [Metered usage](initial-judging/metered-usage.json)

Among the 388 questions with successful answers in both arms, 384 received different lists of evidence packets. The graph-and-vector arm selected at least one source turn outside its vector shortlist for 383 of its 388 successful answers. It recorded zero graph-empty vector fallbacks on successful answers. This measures how often the graph changed what the reader saw. [Retrieval diagnostics](initial-judging/retrieval.json)

Retrieval and packing can leave different gaps. On the lunch question, the vector search returned 12 candidate packets and all 12 fitted. The missing lunch date also fits beside them, at ten original turns and 13,259 rendered characters. Restoring the user’s probability calculation or the earlier repair report to the respective graph-assisted input would exceed a reader limit. For each loss we found eight ways to make room by removing one other turn while keeping every other documented witness. These are exact input replays, with the original replies and scores left as observed. [Capacity replay](source-capacity.json) · [Figure](../../media/figures/beam-source-capacity.png)

Graph-assisted inputs are shorter on 130 of the 388 pairs with two saved replies. The mean difference on those pairs is +7.45 rubric points and contributes +2.42 to the full-cohort mean difference of +5.97. Those with longer graph-assisted inputs show +5.69 points across 251 questions. The remaining seven pairs have equal lengths. The groups depend on which passages retrieval selected. [Length-stratified descriptive scores](context-length-strata.json)

Eleven questions failed before generation in both arms. A read-only follow-up reproduced zero native vector hits on those 11 questions with usable query embeddings. A corresponding HNSW query also returned zero after the conversation filter. When the diagnostic materialized each conversation's vector candidates before exact ranking, it returned 12 scoped candidates for each of the 11. This diagnostic used only the local embedder and database. The registered run retains the original failures. [Retrieval diagnostics](initial-judging/retrieval.json)

The first raw process exited during a brief exclusive snapshot read and wrote no answer journal. The recovered raw process used the same frozen catalog and answer procedure. The two final answer journals each contain all 400 assigned question attempts. [Run status](initial-judging/run-status.json)

## Judging coverage

Both arms used the exact pinned NVIDIA atomic rubric wrapper with dated GPT-5 and an arm-blind prompt. Each submitted 57 usable rubric verdicts before the burst of transport failures. A synthetic follow-up confirmed HTTP 429 with `insufficient_quota` and `credit_balance_exhausted`. A separate authentication check returned HTTP 200. The 1,937 original failed calls have unknown billing status in the receipts. Observed initial BEAM usage across build, answering and judging totals an estimated $58.62. [Run status](initial-judging/run-status.json) · [Metered usage](initial-judging/metered-usage.json)

At the GPT-5 cutoff, known atomic grades and assigned zeros for missing generation constrained the score difference to a wide range that included zero. The initial answer and adjudication snapshots are sealed by the published hashes. [Coverage bounds](initial-judging/score-bounds.json) · [Run status](initial-judging/run-status.json)

Of the 400 assigned questions, eight had complete rubrics in both arms. Nine had complete rubrics only in the native vector arm and one only in the graph-and-vector arm. The other 382 lacked complete rubrics in both arms. The audit recomputes the fixed-cohort bounds from the sealed atomic events and records full-rubric coverage by ability. [Paired cutoff audit](initial-judging/paired-coverage-audit.json)

The follow-up traced changes in retrieved evidence and compared local judges on blinded grading pilots. The graph arm supplied more user-authored turns in 344 of the 388 shared generated answers. Gemma assigned the intended grade to all 30 constructed controls and missed four of the 12 natural half-credit reference marks. [Retrieval mechanisms](../../research/explainability-followup.md) · [Local calibration reports](../../research/local-beam-judge.md)

A fresh blind pilot with source-verified rubric conditions covered 60 saved answers. Gemma matched two of eight half-credit references in the balanced panel, against a preset minimum of six. Its paired direction agreement was 21 of 26 against a minimum of 22. Additional metered model API expense was $0. [Verified-condition pilot and error examples](../../research/local-beam-judge.md#fresh-blind-pilot-with-source-verified-conditions)

On a fresh panel of 64 saved answers, local Qwen3.8 matched five of eight balanced half-credit references and subscription-based GPT-6.1 Terra matched six. Terra passed all the locked pilot thresholds, including paired direction. Qwen fell short on half-credit accuracy and direction on non-tied pairs. The pilot added $0 in metered model API expense. [Renewed blind comparison](../../research/local-beam-judge.md#fresh-blind-comparison-of-qwen-and-terra)

## Historical recovery plan for the GPT-5 instrument

An offline recovery plan identifies 969 raw-arm and 968 graph-arm rubric atoms linked to the two frozen answer snapshots. The companion preserves the 114 accepted atom grades and binds each new request and receipt to one pending atom. It runs the pinned judge and rubric with one request in flight across both arms. The exact frozen native instrument is commit `119a38820331f92bf2f212f788a53c9febec45b2`.

The plan was verified against the actual full cohort without model calls. The recovery companion passed 123 offline tests and an independent GPT-6.2 Astra review. The connector reported insufficient existing credits for its Sonnet route. The historical GPT-5 result remains at the initial cutoff. [Recovery operations and integrity checks](../../analysis/README.md) · [Completed Terra follow-up](terra-full/README.md)
