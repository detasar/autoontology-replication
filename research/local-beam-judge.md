# Prospective protocol for local BEAM adjudication

The pilot sequence below led to a completed full-cohort follow-up with GPT-6.1 Terra. Its 400-question result includes source verification, additional agreement checks and paired evidence analysis. [Full Terra adjudication](../results/beam/terra-full/README.md)

Registered on 27 November 2026 after answer generation and before scoring any BEAM answers with this candidate. Both arms use their frozen English BEAM 100K answers. The historical dated GPT-5 evidence and its credit cutoff remain recorded in their own manifests. This local instrument grades the benchmark rubrics on the already generated answers and uses the same 400 assigned questions. [Frozen run status](../results/beam/initial-judging/run-status.json)

## Judge and calibration

The candidate is Gemma 4 12B running under Ollama 0.40.18 on the local MLX backend. The exact local digest, seed, context limit and decoding settings are fixed in the plan. The experiment uses a one-slot loopback daemon with cloud functionality disabled. Rubric keys are neutral and the model reads one frozen answer at a time. It has no input about its arm, its previous grades, or its history ID.

For each rubric item, the judge lists the distinct required conditions and flags which ones the answer meets. The harness maps all true checks to full credit, a mix of true and false to half credit, and all false to zero. A technical parsing or transport failure has no grade. Source manifests, exact request fingerprints and the new append-only ledger provide traceability. Evidence snippets from actual benchmark responses stay private.

Development used fabricated cases. The selected checklist configuration achieved 12 of 12 correct decisions on a fresh sealed set, including all four preassigned half-credit cases. This validates the intended behavior on those controls. The empirical calibration also compares the candidate to the recorded GPT-5 reference on the interrupted benchmark prefix. [Plan](../results/beam/local-adjudication/plan.json) · [Sealed synthetic inputs](../results/beam/local-adjudication/synthetic-controls.json) · [Synthetic outcomes](../results/beam/local-adjudication/synthetic-control-results.json) · [Gemma model card](https://huggingface.co/google/gemma-4-12B-it)

| Check | Prespecified minimum |
| --- | --- |
| Synthetic controls in the selected configuration | At least 10 of 12 overall, all 4 half-credit controls, complete format, and zero full-versus-zero confusions |
| Previously scored in both arms | At least 45 of 60 exactly, at least 6 of 8 historical half-credit matches, at most 8 endpoint grades mislabeled as half, and absolute paired mean shift at most 0.10 |
| Legacy grades from question-disjoint part of the prefix | At least 29 of 41 exactly and at least 2 of 3 historical half-credit matches |
| Grouped condition checklist versus singleton | At least 22 of 24 grades agree and zero full-versus-zero reversals |

The 60 jointly graded observations cover 30 atomic rubric IDs. The 41 confirmation grades come from questions outside that set of questions. Neither stratum was used to develop the prompt. The 24-item mode check includes all eight jointly graded historical half-credit decisions and eight hash-selected decisions from each endpoint. The observed historical grades are a model reference drawn from the interrupted prefix. Concordance on it does not measure human grading accuracy or represent the full cohort's score distribution.

## Full-cohort estimate

The full run uses one admitted configuration consistently on both arms. It can assign 2,051 arm-specific rubric atoms to 777 frozen generated answers. Twenty-three missing answers contribute their assigned question zeros, accounting for the other 51 rubric atoms. The primary calculation takes the mean of the atom grades within a question and the paired difference over 400 assigned questions. All 20 histories contain two questions for each of the ten abilities, so the question mean equals the balanced history and ability average. Paired intervals resample whole histories. Shared-generation results, ability results and replacement weights of zero and one for half credit are secondary diagnostics.


## Gemma calibration result

The grouped run evaluated 176 rubric atoms across 58 frozen answers. On previously scored atoms it matched 98 of 114 reference decisions, including five of the 11 reference half-credit decisions. In the paired stratum it matched 52 of 60 and four of eight half-credit decisions. In the question-disjoint confirmation stratum it matched 36 of 41 and one of three half-credit decisions. The graph-minus-vector mean difference on the paired calibration atoms shifted from 0.000 with the recorded GPT-5 grades to −0.017 with the local judge. [Grouped calibration](../results/beam/local-adjudication/gemma-grouped-calibration.json)

The singleton check matched 19 of the 24 reference decisions and four of the eight reference half-credit decisions. Grouped and singleton scores agreed on 20 of 24. Two disagreements were full-versus-zero reversals. These modes let the model write separate condition lists, so mode disagreement can reflect changes in both decomposition and condition judgments. Both Gemma half-credit checks fell below the preset minima. The subsequent full-cohort comparison used one qualified Terra profile to grade both arms from the beginning. [Gemma singleton check](../results/beam/local-adjudication/gemma-singleton-sensitivity.json) · [Mode agreement](../results/beam/local-adjudication/gemma-mode-agreement.json) · [Completed BEAM assessment](../results/beam/terra-full/README.md)

### Where half-credit judgments diverged

The six changed half-credit grades spanned five answer records. An independent read-only audit found four short event-ordering criteria among these disagreements. Three answers described a related action while leaving a narrower property implicit. Two required combining statements across dates or passages to establish timing or attribution. In one instance, the answer supplied concrete release settings and deployment conditions for a broad criterion that Gemma graded as full. In another, it discussed delaying outbound requests where the criterion concerned response latency, and Gemma assigned zero. The sealed evidence records contain the marks and the inputs. These examples describe observable semantic differences between the answers and rubrics. [Half-credit disagreement audit](../results/beam/local-adjudication/gemma-half-credit-disagreements.json)

## Direct three-way local challenger

The next locked candidate is the open-weight GPT-OSS 20B on the same isolated Ollama instance. Its low-reasoning configuration grades every rubric on the ternary scale directly. This permits half credit for partially satisfying a single substantive criterion. The challenger first faces fresh synthetic controls and the 24 paired reference cases. The 60 and 41 calibration thresholds remain applicable. The historical panels are shared between candidates for head-to-head calibration. [Challenger qualification plan](../results/beam/local-adjudication/gptoss-qualification-plan.json) · [Fresh synthetic inputs](../results/beam/local-adjudication/gptoss-synthetic-controls.json) · [OpenAI model card](https://huggingface.co/openai/gpt-oss-20b)


The direct local GPT-OSS run matched 11 of 12 fresh synthetic controls, including three of four half-credit controls. On the 24 locked benchmark comparisons it matched 15, including one of eight historical half-credit decisions. Of the eight historical halves, it assigned three zeroes, one half and four full marks. Five rubric atoms had both arms in this deliberately selected screen. Their graph-minus-vector mean shifted from −0.10 under the recorded judge to +0.20 under GPT-OSS. The challenger fell below the preset calibration minima. [Synthetic results](../results/beam/local-adjudication/gptoss-synthetic-results.json) · [Singleton reference screen](../results/beam/local-adjudication/gptoss-singleton-screen.json)


## Calibration on previously ungraded BEAM questions

A separate anchored check used 18 BEAM questions from 15 histories and five abilities. The question and rubric selected for each case had no historical grade in either arm. Independent required parts were specified from the benchmark criteria before looking at either generated answer or any local score for those questions. The natural reference reads the saved responses with arm labels hidden. Thirty-three of the 36 responses had determinate reference marks. The other three are retained in the exclusion count. Pairs with both marks determinate contribute to the paired-direction comparison. [Anchored control protocol](../results/beam/local-adjudication/beam-anchored-control-protocol.json)

Within those source criteria, 30 constructed responses explicitly satisfied all, some or none of the required parts. Gemma graded all 30 as designed, including all ten partial responses. It matched 28 of 33 reference marks on the unedited answers, including eight of 12 partials. On the balanced natural panel it matched 20 of 24, including five of eight partials against a preset minimum of six. In the 15 determinate question pairs, the score difference had the same direction as the reference in ten pairs, counting a tie as its own direction. The targeted calibration confirms strong performance when parts are explicit. Its natural-response subset fell below the half-credit threshold. These criteria are purposively selected and cover five of the benchmark’s ten abilities. [Anchored control and natural comparison](../results/beam/local-adjudication/gemma-beam-anchored-calibration.json)

### Explicit parts recovered four discrepant half-credit marks

For each of the four natural half-credit disagreements, a post hoc rerun retained the frozen question, answer and local model settings. It restated the same rubric as an explicit list of its prewritten parts. The four selected decisions changed to half credit. The result identifies rubric phrasing and condition boundaries as factors in these observed grading differences. The selected reruns leave the original calibration results intact. [Targeted rubric intervention](../results/beam/local-adjudication/gemma-explicit-rubric-parts-diagnostic.json)


### Automatic splitting changed source requirements

The source-only splitter completed 27 rubrics from the 18 natural anchors and nine distinct legacy half-credit criteria. It received the question and criterion. No generated answer or grading history entered the split prompt. An independent inspection of all 18 anchor outputs found two material changes to the rubric, exceeding the preset allowance of zero. A meeting organized with the goal of finding agreement became a requirement to say that agreement was achieved. Another split changed whose assessment the answer needed to recall and asked the answerer to provide the advice itself. [Frozen splitting protocol](../results/beam/local-adjudication/rubric-splitter-protocol.json) · [Source-preservation audit](../results/beam/local-adjudication/rubric-splitter-audit.json)

Three other outputs had structural issues, including two sets of overlapping checks and one compound criterion retained as a single Boolean. Five of the nine distinct legacy half-credit rubrics likewise remained single checks. An indivisible Boolean yields zero or full credit under the checklist scale. The hand-written splits succeeded on four targeted disagreements, and the automatic splits failed source preservation. The registered GPT-5 cutoff retains 114 grades and 1,937 pending judgments. The full-cohort paired answer-quality estimate remains unresolved. [Recorded cutoff](../results/beam/initial-judging/run-status.json)

## Fresh blind pilot with source-verified conditions

The pilot used 30 previously ungraded rubric items from 14 histories and all ten BEAM abilities, with one item per question and both frozen answers per item. A source-only reviewer checked each proposed condition against the original text and checked that the combined conditions recovered the full requirement. Four proposals needed changes in tense, scope, or the attribution of evidence. Three more criteria stayed verbatim because splitting could change how a qualifier or referent applied. The final set contained 19 rubrics with separate conjunctive conditions and 11 verbatim criteria, for 59 checks across the 30 rubrics. [Locked protocol](../results/beam/local-adjudication/verified-condition-pilot-protocol.json) · [Pinned NVIDIA rubric wrapper](https://github.com/NVIDIA/auto-ontology-eval/blob/871bb9244ae8efc57a950721e4496dbb4c3adbb5/conversation/beam_benchmark/prompts/judge/cognee_judge.txt)

Gemma 4 12B read one saved answer with one criterion and its verified conditions. The inference payload omitted the study arm and prior grades. For a conjunctive item, all met conditions earned 1, some earned 0.5 and none earned 0. Verbatim criteria used the benchmark's ternary scale directly. Two arm-blind research assessors working through the OpenAI subscription made independent condition judgments and resolved differences against the input text before Gemma saw the natural answers. Five records remained indeterminate. The reference is model-assisted research annotation. The balanced sample targets scoring errors on these answers and supports no population estimate of grader accuracy. [Local scoring code](../analysis/beam_verified_condition_judge.py) · [Pilot outcomes and provenance](../results/beam/local-adjudication/verified-condition-pilot-results.json)

| Predefined check | Observed | Required |
| --- | ---: | ---: |
| Zero credit agreement | 6 of 8 | 6 of 8 |
| Half credit agreement | 2 of 8 | 6 of 8 |
| Full credit agreement | 8 of 8 | 6 of 8 |
| Exact condition vectors on half credit | 2 of 8 | 6 of 8 |
| Endpoint references mistakenly given half credit | 1 of 16 | At most 2 of 16 |
| Paired direction agreement, including ties | 21 of 26 | 22 of 26 |
| Paired direction agreement on non-tied references | 5 of 6 | 5 of 6 |

All 60 Gemma verdicts passed the format and artifact checks. Gemma matched 40 of the 55 determinate reference grades. Of the 15 half-credit references, it assigned 5 half, 4 zero and 6 full. It matched 5 of 10 half-credit references on split criteria and 0 of 5 on verbatim criteria. In an exploratory check, it matched 5 of 7 half-credit marks that both initial assessors independently agreed on, and 0 of 8 that were resolved during reconciliation. This difference makes the sensitivity to borderline reference decisions visible. [Confusion matrices and reference agreement check](../results/beam/local-adjudication/verified-condition-pilot-results.json)

The nine fabricated controls returned eight exact condition vectors. In the remaining case Gemma marked a proposed meeting as held and awarded half credit. An independent audit examined all 15 natural-answer disagreements. Gemma scored ten higher and five lower than the locked reference. The most frequent pattern involved scope or a missing relationship, in five records. For example, it credited an answer that categorized feedback from one group with categorizing feedback from all groups. It also credited proposed calendar blocks as implemented and treated advice given at different times as part of a single plan. In one answer it missed a correct end date when the start date was unknown. [Fabricated controls](../results/beam/local-adjudication/verified-condition-controls.json) · [Disagreement audit](../results/beam/local-adjudication/verified-condition-pilot-results.json)

The verbatim items exposed judgment calls about the source level of precision. Gemma accepted a lower bound containing the requested percentage as full. For two workshop answers, the locked reference gave partial credit for stating that the official content was unknown and labeling the proposed topics as suggestions. Gemma gave zero. The benchmark's natural answers and rubrics admit plausible alternative readings in these cases. [Disagreement audit](../results/beam/local-adjudication/verified-condition-pilot-results.json)

The pilot fell below its half-credit, condition-vector and paired-direction thresholds. The 400-question secondary adjudication remains pending. Gemma ran on the isolated loopback Ollama daemon, and the pilot added $0 in metered model API expense. The scoring code passed independent review using GPT-6.2 Astra through the OpenAI subscription. The pinned environment ran the 147-test suite with three skips and no failures. [Pilot outcomes](../results/beam/local-adjudication/verified-condition-pilot-results.json)

## Fresh blind comparison of Qwen and Terra

On 28 November 2026 the study selected 32 previously ungraded questions from 14 histories and all ten BEAM abilities. The two existing answers to each question were evaluated against one original rubric item. An independent source-only audit checked each proposed condition for semantic entailment and checked that the conditions together recovered the original full-credit requirement. Six proposals needed repairs. One more item stayed verbatim because the split committed to one of two plausible grammatical readings. The sealed set used 17 conjunctions and 15 verbatim criteria, with 54 grading checks. [Preregistered protocol](../results/beam/local-adjudication/qwen-terra-pilot-protocol.json)

The local model was Qwen3.8-27B using the installed UD-Q6_K GGUF on Apple Metal and the isolated Ollama daemon. The fixed request used the same scoring prompt as the Gemma pilot and one original rubric per request. The GPT-6.1 Terra comparison used a fresh Codex subscription session and the same 64 arm-blind assignments. Terra read the assignments within one session. Both candidates worked from masked answers and rubric conditions. Two separate model-assisted readings supplied the locked research reference. The two records for an interval with ambiguous direction were left indeterminate. The balanced set of 24 decisions was fixed before either candidate graded the natural answers. [Local scoring code](../analysis/beam_verified_condition_judge.py) · [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-27B)

The fabricated Qwen controls confirmed nine valid condition vectors. Seven matched the intended marks. In both missed controls, the model assigned zero to retained criteria where the answer supplied the correct year without the month, or a lower bound in place of the exact rate. The natural pilot thresholds were fixed before the fabricated run. [Fabricated inputs and intended decisions](../results/beam/local-adjudication/qwen-verified-condition-controls.json)

| Check | Required | Qwen3.8 local | GPT-6.1 Terra |
| --- | ---: | ---: | ---: |
| Zero credit agreement in the balanced set | 6 of 8 | 8 of 8 | 8 of 8 |
| Half credit agreement in the balanced set | 6 of 8 | 5 of 8 | 6 of 8 |
| Full credit agreement in the balanced set | 6 of 8 | 7 of 8 | 8 of 8 |
| Exact condition vectors on balanced half credit | 6 of 8 | 4 of 8 | 6 of 8 |
| Balanced endpoint references assigned half | At most 2 of 16 | 1 of 16 | 0 of 16 |
| Paired direction agreement, including ties | 26 of 31 | 26 of 31 | 29 of 31 |
| Paired direction agreement on non-tied references | 8 of 10 | 7 of 10 | 9 of 10 |

Both models returned 64 valid judgments. Across the 62 determinate records, Qwen matched 51 grades, including 8 of 12 half-credit references. Terra matched 59 grades and 10 of 12 half-credit references. On conjunctions, both matched the grade of seven of the eight determinate half-credit records. Terra matched the exact condition vector in all seven. Qwen matched it in six. On the four verbatim half-credit records, Qwen matched one and Terra matched three. [Confusion matrices and provenance](../results/beam/local-adjudication/qwen-terra-pilot-results.json)

Qwen assigned zero on all four reference halves it missed. Source inspection also identified three false full-credit judgments. Two credited a plan to ask about setting boundaries as a plan to set them. The third credited listed vendor recommendations as the user's reported use or customization. One Qwen judgment got the overall half credit right and also credited an extra condition whose evidence came from a different probability method. Terra had three grade disagreements. Two changed half credit to zero, and one shared the error about the status of a plan. [Recorded evidence patterns](../results/beam/local-adjudication/qwen-terra-pilot-results.json)

Terra met all the pilot thresholds. Qwen fell short on half credit, exact half-credit vectors and direction on non-tied pairs. This pilot measures agreement with model-assisted research references in a purposively selected sample. The local run and subscription comparison incurred $0 in additional metered model API charges. The scoring code passed a separate GPT-6.2 Astra subscription review. The 153-test repository suite finished with three skips and zero failures. [Aggregate evidence](../results/beam/local-adjudication/qwen-terra-pilot-results.json) · [Subsequent full-cohort adjudication](../results/beam/terra-full/README.md)
