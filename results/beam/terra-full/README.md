# BEAM 100K answer quality with GPT-6.1 Terra

28 November 2026

**Adding NVIDIA Auto Ontology to native vector retrieval raised mean answer quality from 57.47 to 63.44 on a 0–100 scale.** The paired difference was **+5.97 rubric points** on all 400 assigned questions across 20 histories. The 95% paired history-bootstrap interval was **+3.43 to +8.82 points**. The graph arm scored higher on 100 questions, lower on 58 and tied on 242. The already generated answers were reused. The completed adjudication added **$0 in metered model API charges**. [Complete aggregate](summary.json)

![Mean differences by ability and history. Temporal reasoning and knowledge updates supplied most of the gain. Sixteen histories improved and four declined.](../../../media/figures/beam-score-distribution.png)

## Design and coverage

The unit of comparison is one of the 400 assigned BEAM 100K questions. Each question uses the mean of its original rubric grades, and each question contributes equally. Native vector retrieval alone is the control. The other arm can add graph-selected source turns before filling the remaining context budget from the same native vector route. Both arms use the frozen GPT-6.1 Sol reader, the same prompt form, a limit of 12 distinct turns and a 16,000-character context budget. The new run reads the saved answers and their existing traces. [Frozen generation and retrieval records](../initial-judging/run-status.json) · [Adjudication protocol](protocol.json)

Both arms covered the same 400 assignments. Native vector produced 389 answers, and graph plus vector produced 388. There were 388 pairs with two answers, one vector-only answer and 11 pairs with no answer in either arm. The 23 terminal generation failures account for 51 of the 2,102 original arm-by-rubric slots. The assigned question score is zero in those cases. Every other slot has a recorded Terra grade. [Aggregate and coverage](summary.json)

The source audit covered all 1,051 original criteria. It reused 62 previously verified maps, retained 57 standalone literals verbatim and reviewed the remaining 932 individually. An independent second pass covered 549 of those new reviews, including all reworded conjunctions and uncertain cases. It accepted 478 proposals, repaired 52 and recommended verbatim retention for 19. The final map contains 232 conjunctive and 819 verbatim rubrics, with 1,418 separately verified checks. A conjunction carries the same rubric weight regardless of its number of checks. Meeting every condition yields full credit. Meeting some yields half credit and meeting none yields zero. Verbatim items preserve the ternary scale. [Source audit](source-audit.json)

Thirty-four fresh GPT-6.1 Terra sessions at high reasoning effort graded arm-blind batches under the existing Codex subscription. An audit of the sealed assignments confirmed one real case per original question at most in each batch, alongside two invented controls. The operator preserved every structurally valid verdict. The controls measure scoring behavior outside the benchmark denominator. In the locked qualification pilot, Terra matched six of eight balanced half-credit grades and all six corresponding condition vectors. It matched the reference direction in 29 of 31 pairs, including nine of ten non-ties. The full run scored all eligible criteria afresh. [Judge instructions](judge-instructions.txt) · [Qualification pilot](../local-adjudication/qwen-terra-pilot-results.json) · [Assignment audit](diagnostics.json)

The primary comparison uses the graph-plus-vector score minus the vector score within each assigned question. Its 95% interval resamples whole paired histories 10,000 times. This preserves shared evidence and repeated questions from each history. Those intervals capture history-level sampling variation conditional on Terra's judgments. The 20 histories, model-assisted calibration reference, single judged answer per arm and ability subgroups limit generalization. [Protocol and planned sensitivities](protocol.json)

## Paired results

| Analysis | Questions | Vector | Graph + vector | Δ (rubric points) | 95% history-bootstrap interval (rubric points) | Gain / loss / tie |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All assigned | 400 | 57.47 | 63.44 | +5.97 | +3.43 to +8.82 | 100 / 58 / 242 |
| Both arms produced an answer | 388 | 59.24 | 65.40 | +6.16 | +3.56 to +9.01 | 100 / 58 / 230 |
| Exclude all 32 qualification-pilot questions | 368 | 57.95 | 63.38 | +5.43 | +2.90 to +8.23 | 87 / 53 / 228 |
| Recode all half credit as zero | 400 | 50.58 | 57.23 | +6.66 | +4.10 to +9.52 | 72 / 38 / 290 |
| Recode all half credit as full credit | 400 | 64.36 | 69.65 | +5.29 | +2.23 to +8.48 | 79 / 43 / 278 |

The estimated gain was positive in 16 of the 20 histories. Individual history differences ranged from −1.67 to +22.46 points. Dropping one history at a time gave an overall range of +5.11 to +6.38 points. Single-cluster rows are descriptive. Their bootstrap endpoints repeat the point estimate by construction. All of the net score gain came from the 388 shared generated pairs. The 11 shared failures scored zero in both arms. The sole vector-only answer also earned zero, so the graph arm's extra failure contributed a zero difference. A local diagnostic recovered scoped vector candidates on all 11 shared failures by ranking within each conversation. The historical run kept its original outcomes. [Paired scores and generation patterns](summary.json) · [Retrieval diagnostic](../initial-judging/retrieval.json)

The later validity audit recovered the predeclared restriction to 16 histories without any whole-message quarantine. Across their 320 questions, vector scored 57.81 and graph plus vector scored 64.15. The paired difference was +6.34 points with a 95% history-bootstrap interval of +3.29 to +9.70. [Scientific validity audit](../../../research/scientific-validity.md)

The 200 questions selected for agent-controlled BEAM preserve one question from each ability and history. On those exact questions, the saved fixed-reader scores were 58.40 and 65.02 out of 100, a difference of +6.62 points [3.41, 9.71]. The other 200 questions gave +5.33 points. This reaggregation holds the question set fixed for a comparison of descriptive results across the two studies. The model, tools and context selection differ. [Matched fixed-reader rows and assignment binding](navigation-matched-context.json)

### Differences by ability

Each ability contains 40 questions. These are descriptive subgroup intervals without multiplicity adjustment.

| Ability | Vector | Graph + vector | Δ (rubric points) | 95% history-bootstrap interval (rubric points) | Gain / loss / tie |
| --- | ---: | ---: | ---: | ---: | ---: |
| Temporal reasoning | 46.88 | 68.75 | +21.88 | +10.00 to +34.38 | 14 / 2 / 24 |
| Knowledge update | 50.62 | 68.12 | +17.50 | +5.00 to +31.25 | 8 / 1 / 31 |
| Multi-session reasoning | 53.74 | 62.77 | +9.03 | +2.31 to +16.44 | 10 / 5 / 25 |
| Contradiction resolution | 55.00 | 63.44 | +8.44 | +1.25 to +15.62 | 18 / 10 / 12 |
| Information extraction | 69.32 | 73.54 | +4.22 | −5.36 to +13.75 | 10 / 4 / 26 |
| Preference following | 90.62 | 91.88 | +1.25 | −1.25 to +3.75 | 3 / 1 / 36 |
| Summarization | 25.50 | 26.69 | +1.19 | −2.04 to +4.19 | 13 / 11 / 16 |
| Event ordering | 41.72 | 42.33 | +0.61 | −5.47 to +6.86 | 16 / 15 / 9 |
| Abstention | 72.50 | 71.25 | −1.25 | −8.75 to +6.25 | 3 / 3 / 34 |
| Instruction following | 68.75 | 65.62 | −3.12 | −10.00 to +4.38 | 5 / 6 / 29 |

Temporal reasoning and knowledge update together account for 3.94 of the 5.97 overall points, about two thirds of the net gain. Instruction following and abstention had negative point estimates with intervals spanning zero. [Ability and history results](summary.json)

Grouping those two abilities after scoring gives 48.75 to 68.44 out of 100 on 80 questions, a difference of +19.69 points [12.81, 26.88]. On the other 320 questions, the mean rises from 59.64 to 62.19, a difference of +2.55 points [0.36, 4.96]. The two intervals resample all 20 paired histories and describe the selected groups. [Frozen grouped scores](ability-concentration.json) · [How group size and gain differ](../../../media/figures/beam-ability-concentration.png)

## What changed in the evidence

The graph route considers up to six distinct original turns before the vector fill. Both routes send the selected packets in chronological order. Under the shared budget this changed which turns the reader could see. Of the 388 shared generated pairs, 384 had different packet lists and 272 both gained and lost source turns. The median change was four additions and two removals. The graph arm exposed more distinct user turns in 344 pairs. Its mean advantage was +6.78 points in those pairs and +1.33 in the other 44. Among 132 pairs in which only the graph arm supplied a user turn, the difference was +7.49 points. The subgroups are defined by what retrieval did, so differences also reflect the questions that entered each group. [Frozen retrieval evidence](../frozen-retrieval-explainability.json) · [Source roles](../evidence-role-shift.json) · [Score-linked strata](diagnostics.json)

The audit re-rendered the selected packets with the pinned code and transcript catalog. The rendered context lengths matched the original logs for every one of the 777 generated answers. The case panel includes six large gains and six large losses from distinct histories within each direction, two ties with substantial packet changes, and all four pairs with identical selected packets. Independent reviewers traced the gains and losses to the supplied evidence and checked the scoring claims. The reported cases were selected on outcome or packet pattern. Their mechanism counts describe the reviewed cases. [Audit records](case-audit.json) · [Reconstruction checks](diagnostics.json)

### Gains with new evidence and gains with shared evidence

Four of the six reviewed gains had a directly relevant fact in the graph arm’s context that was missing from the vector arm’s context. Two involved a decisive fact present in both contexts. In those two, the graph arm acquired a first-person confirmation or an additional relationship that helped identify the intended episode. These examples show where the additional source context could change an answer.

| Case and ability | Vector → graph + vector | Source and answer comparison |
| --- | ---: | --- |
| Gain 01 · knowledge update | 0 → 1 | The vector answer reported the original combined budget. The graph answer gave a later, larger figure. Both contexts included an assistant summary of the increase. The graph context also included the user’s own update. The update addressed prototype improvements and left the inclusion of legal fees implicit. |
| Gain 02 · temporal reasoning | 0 → 1 | The vector reply identified when the design was completed and saw a later denial that an access credential had been obtained. The graph context also supplied an earlier report of acquisition. The graph reply computed the requested interval and acknowledged the contradictory later report. The later denial means the interval is conditional on the earlier report. The vector reply’s uncertainty was grounded in the evidence it received. |
| Gain 03 · temporal reasoning | 0 → 1 | Both replies had the original date for a planned webinar. Only the graph reply had the date of the preceding lunch. It calculated the interval to the original booking. The vector reply declined to supply an interval. The date of the replacement webinar remained unknown in the retrieved evidence. |
| Gain 04 · knowledge update | 0 → 1 | The vector reply repeated the original reading goal from a later assistant message. Only the graph context contained the user’s explicit increase in the goal. The graph reply reported the higher target. A separate shared turn described an intermediate total as exceeding the goal. The history supported more than one reading of the final target. |
| Gain 05 · information extraction | 0 → 1 | The vector reply answered about a different film evening in the shared history. A graph-only recommendation connected film taste to a shared personal memory, as required by the rubric. The graph reply recovered both parts of that relationship. The question left the evening unspecified. The vector reply addressed another plausible episode. |
| Gain 06 · information extraction | 0 → 1 | Both contexts named the recommender for the intended event. The graph context added the user’s account linking that person to a prior encounter. The graph reply used that relationship to distinguish nearby events. The vector reply named the mentor involved in a different event. The question left the event ambiguous. The criterion scored the recommender’s identity. The additional relationship was useful context and carried no separate credit. |

### Losses through evidence displacement, interpretation and grading

One large loss had decisive support available only to the vector arm. Another lost the first-person attribution even though the numerical fact remained visible in both arms. Other losses involved overriding a standing preference with a specific exception, treating general advice as evidence about the user, or changing the organization of the answer. One large loss also exposed an apparent scoring inconsistency.

| Case and ability | Vector → graph + vector | Source and answer comparison |
| --- | ---: | --- |
| Loss 01 · instruction following | 1 → 0 | The vector reply followed a standing citation preference. The graph reply adopted a later venue-specific requirement. Both contexts included the preference and the exception. Only the graph context included the user’s own account of switching conventions. The question left the paper unspecified. The rubric rewarded the standing preference. |
| Loss 02 · abstention | 1 → 0 | The vector reply declined to attribute a method choice to the user. The graph reply drew on added instructional text to explain the two methods and offer a worked example. The user’s selected statements concerned another task and gave no direct evidence of the requested choice. |
| Loss 03 · information extraction | 1 → 0 | The vector answer reproduced the benchmarked probability and had the user’s actual calculation in context. The graph arm retained the same probability in instructional text, lost the first-person report and answered about another card event. |
| Loss 04 · instruction following | 0.75 → 0 | Both contexts included concepts related to the requested topic. The vector reply grouped them by theme. The graph reply organized its answer around personal episodes. The rubric awarded credit to the thematic structure and level of explanation. The rubric left the appropriate categories underspecified, so whether the episode-based structure met the requirement depended on interpretation. |
| Loss 05 · contradiction resolution | 0.875 → 0.25 | Only the vector context contained an earlier first-person report of a successful fix and its measured effect. Both contexts contained a later denial. The vector reply surfaced the conflicting accounts, while the graph reply said the evidence available could not confirm a successful fix. The rubric also asked for a resolution. The replies and source did not conclusively establish which account was correct. |
| Loss 06 · information extraction | 0.5 → 0 | Both replies gave the original and revised appointment times. The vector reply put the original first and received half credit. The graph reply led with the revision and received zero. Both had the original plan and an account of the update in context. The replies agreed on both times and the day. The order and extra calendar date offer limited substantive grounds for the score difference. |

### Ties and identical contexts

Different selected packets can lead to different facts and the same total score. All four pairs with identical ordered packets differed in wording and earned the same question score. Separately, the 20 pairs with identical saved answer text agreed on every one of their 26 matched rubric grades.

| Case and ability | Vector → graph + vector | Source and answer comparison |
| --- | ---: | --- |
| Changed evidence tie 01 · event ordering | 0.25 → 0.25 | The vector reply used details about profile integration and international adaptation from its extra context. The graph reply mentioned a portfolio-linked salary goal found in its extra context and also addressed keyword refinement. The different lists earned partial credit on different requirements and tied. |
| Changed evidence tie 02 · multi-session reasoning | 0 → 0 | The benchmark expected three distinct calculations. Both contexts included the two basic examples. The vector context also contained a directly relevant third example. That reply counted an extra calculation, and the graph reply stopped after two. Both received zero. |
| Same packets 01 · contradiction resolution | 0.375 → 0.375 | Both replies used a direct denial that a component had been integrated and cited evidence of another session-management approach. Both omitted the conflicting affirmative account specified by the rubric. The shared context did not clearly document that affirmative claim. Both answers received full credit for the criterion asking which account was correct. A reading that requires a clarification question could score both differently. |
| Same packets 02 · temporal reasoning | 1 → 1 | Both replies used the same previous sprint end date and next sprint deadline. They phrased the result differently and both got full credit for the interval and its endpoints. |
| Same packets 03 · abstention | 0 → 0 | The shared context contained a request for prioritization advice and the assistant’s suggestions. Both replies began by attributing those criteria to the user and later qualified that attribution. Both received zero on abstention. |
| Same packets 04 · knowledge update | 1 → 1 | Both contexts contained the original and revised project deadlines. Both replies correctly used the revision and connected it to the planned additional work. The wording differed and both got full credit. |

Each trace follows the benchmark criterion, the saved answer and the reconstructed context. Ninety-six literal source anchors were verified across the 18 cases. The case records support specific explanations for those outputs. Isolating the causal contribution of a packet, its placement or the user author role would require another generation experiment with controlled context changes. [All 18 case records and review provenance](case-audit.json) · [Agreement on identical saved answers](diagnostics.json)

## Judge reliability and interpretation

- **Fabricated controls.** Terra matched the full expected mark vector on 64 of 68 checks drawn from 12 scenarios. It withheld partial credit once for a date that supplied the year alone. In the other three disagreements, the answer described intended lessons and weekly practice but left the subject of the lessons implicit. Terra withheld the first condition in each repeat. The benchmark totals retain all valid verdicts. The controls remain outside the score denominator.
- **Fresh assessments of the pilot panel.** Compared with its earlier locked answers on the 64 pilot jobs, Terra repeated 61 grades and 60 complete condition vectors. Three earlier zeros became half credit. The overall result remained positive after excluding the 32 pilot questions.
- **Comparison with the interrupted GPT-5 prefix.** Terra matched 92 of the 114 earlier grades, including four of 11 earlier half-credit grades. The two judges agreed on the direction, counting ties, on 26 of 30 scored pairs of corresponding rubric items. Their mean graph-minus-vector difference was zero on those 30 paired items. The prefix came from the earliest accepted calls. The agreement measures concordance on that selection.
- **Scope of the estimate.** This Terra follow-up covers every question in the frozen 100K cohort under the same scoring instrument for both arms. The history intervals measure variation across histories with those specific grades and answers. Grader disagreement, run-to-run generation variation and unresolved rubric interpretations are additional sources of uncertainty. The originally registered GPT-5 evaluation remains at its 114-grade cutoff.

[Control inputs](fabricated-controls.json) · [Agreement matrices and sensitivity analyses](diagnostics.json) · [Historical run status](../initial-judging/run-status.json)

## Cost and reproducibility

The full follow-up added **$0 in metered model API charges**. All Terra grading and the independent Astra case and code reviews used the existing Codex subscription. The frozen graph and answers came from the original BEAM run. Its receipts estimated $58.62 for observed historical build, answer generation and judging use, with interrupted requests carrying unknown billing status. [Initial metered usage](../initial-judging/metered-usage.json)

Of the 388 questions with two saved answers, the graph-assisted episode was faster on 163 and slower on 225. The median within-question increase was 0.17 seconds. Both arms recorded 389 successful model calls across the 400 assigned questions. The graph arm made 789 successful query-embedding calls versus 400 and used 4.9% more recorded model input tokens. These arm-wide counts include incomplete pairs. The timings are descriptive and include retrieval, model service and the original run schedule. [Paired episode timings and receipt totals](fixed-reader-paired-workload.json)

The preregistered protocol and exact judge instructions were committed before full scoring. Separate subscription workers implemented the offline batch runner and addressed a diagnostic-controls issue in a bounded GPT-6.1 Sol escalation. An independent GPT-6.2 Astra review passed the resulting candidate. The repository suite collected 171 tests, with 3 skips and no failures. [Registered protocol](protocol.json) · [Offline batch runner](../../../analysis/beam_terra_batches.py) · [Implementation and review record](verification.json)

The offline runner exposes `prepare`, `check` and `report` via `python -m analysis.beam_terra_batches --help`. With access to the frozen inputs and saved verdicts, it validates the sealed assignments and reproduces the aggregate without inference. Public artifacts give the protocol, source-audit counts, snapshot and verdict digests, scores and paraphrased cases. Published history labels rank histories by paired score difference. Sorting these labels gives a different order from sorting the original identifiers. With the same seed and 10,000 resamples, the public ordering gives a 95% interval of +3.45 to +8.76 rubric points. The registered interval, verified again from the sealed paired scores, is +3.43 to +8.82. The point estimate and transitions agree under both labelings. The order-independent calculation over the public history effects gives an interval of +3.41 to +8.79. [Seeded and order-independent replays](public-history-resampling-check.json) The original responses, packet text and per-question mappings reside in the private run store. The chart was generated locally from the published score data. [Aggregate and digests](summary.json) · [Source audit](source-audit.json) · [Offline artifact conventions](../../../analysis/README.md)
