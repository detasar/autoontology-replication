# When Auto Ontology helped on BIRD and BEAM

28 November 2026

**On BIRD, the same SQL agent was already correct on 437 of 500 questions with the raw catalog.** Semantic compilation fixed 22 of the original misses and introduced 13 regressions, for a net gain of nine correct queries. **On BEAM, the graph changed the evidence available to the reader on almost every successfully answered pair.** The largest mean gains were in temporal reasoning and knowledge updates. The case audit shows how retrieving a missing date helped, and how dropping an earlier report or attributing advice to the user could hurt. [BIRD results](../results/bird/README.md) · [BEAM results and case audit](../results/beam/terra-full/README.md)

## What was compared

| Benchmark and outcome | Assigned | Control → Auto Ontology | Paired difference | 95% cluster-bootstrap interval | Higher / lower / same |
| --- | ---: | ---: | ---: | ---: | ---: |
| BIRD Mini-Dev, SQLite execution accuracy | 500 | 87.4% → 89.2% | +1.80 pp | 0.00 to +3.07 pp | 22 / 13 / 465 |
| BEAM 100K, mean rubric score out of 100 | 400 | 57.47 → 63.44 | +5.97 points | +3.43 to +8.82 points | 100 / 58 / 242 |

BIRD gives credit for exact equality of the unordered result set on the pinned SQLite database. BEAM grades each original rubric item on a three-level scale and averages within each question before averaging across questions. Its estimate uses the completed, blinded GPT-6.1 Terra evaluation of the frozen GPT-6.1 Sol answers. The intervals resample 11 whole databases or 20 whole conversation histories, with 10,000 paired draws per comparison. Each task has its own control, treatment and score. The table describes their observed differences on those scales. [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev) · [BEAM benchmark paper](https://arxiv.org/abs/2510.27246) · [BIRD aggregate](../results/bird/paired-native.json) · [BEAM aggregate](../results/beam/terra-full/summary.json)

The controls also had different room for improvement. BIRD's raw agent missed 63 questions, and the net nine additional correct executions closed 14.3% of that gap. BEAM's control was 42.53 rubric points below the maximum, and the gain of 5.97 closed 14.0%. Each ratio describes the gain relative to its own benchmark's ceiling. The underlying decisions still differ. BIRD expects a whole correct result set, while BEAM can reward a source that supplies one of several required facts. [BIRD matched outcomes](../results/bird/paired-native.json) · [BEAM matched scores](../results/beam/terra-full/summary.json)

![The paired differences and cluster intervals for BIRD and BEAM are shown on their own score scales, alongside the later conditional AMA comparison.](../media/figures/study-paired-effects.png)

## Why the BIRD difference was modest

Both BIRD arms used the same NVIDIA ReAct agent and GPT-6.1 Sol model on the same databases. The raw catalog already exposed the physical schema and declared keys. The agent had the official question evidence and could inspect read-only SQL execution results in both arms. Compilation added semantic catalog information to this existing workflow. The strong raw baseline left 63 questions that could become newly correct. On 424 questions both arms were correct, and on 41 both were wrong. The 22 improvements added 4.40 percentage points and the 13 regressions took away 2.60. This combination of high baseline correctness and offsetting errors explains the small observed net change. The BIRD interval's lower endpoint is zero. [Matched design](protocol.md#sql-procedure) · [Paired BIRD result](../results/bird/paired-native.json) · [Signed score accounting](../results/comparison/bird-beam.json)

The one-call schema prompt scored 78.6%. Comparing the compiled agent with that prompt gives +10.6 percentage points for the broader workflow, which includes tool use and execution feedback as well as compilation. The raw-agent comparison isolates the incremental choice of catalog within the same agent workflow. Three raw episodes produced no SQL and all three questions passed in the compiled arm. On the 497 questions with SQL in both arms, the count moved from 437 to 443 correct, a descriptive difference of +1.21 percentage points. [Schema comparison](../results/bird/paired-schema.json) · [Shared-generation count](../results/bird/stratified-summary.json)

### How the gain was distributed

Seven databases gained, two tied and two lost. No database gained more than two questions. Financial lost two net, and the smallest database, Debit Card Specializing, lost one of 14. Averaging each database's accuracy change equally gives +1.07 percentage points. That gives the small debit-card database the same weight as the largest database. Averaging all assigned questions gives +1.80 points. [Per-database counts](../results/bird/failure-mechanism-audit.json) · [Weighting calculations](../results/validity/audit.json)

| Database | Assigned questions | Correct only with compiled | Correct only with raw | Net correct |
| --- | ---: | ---: | ---: | ---: |
| California Schools | 49 | 5 | 3 | +2 |
| Card Games | 69 | 3 | 1 | +2 |
| Codebase Community | 31 | 2 | 2 | 0 |
| Debit Card Specializing | 14 | 0 | 1 | -1 |
| European Football | 31 | 1 | 0 | +1 |
| Financial | 46 | 1 | 3 | -2 |
| Formula One | 55 | 2 | 0 | +2 |
| Student Club | 37 | 1 | 1 | 0 |
| Superhero | 50 | 3 | 1 | +2 |
| Thrombosis Prediction | 86 | 3 | 1 | +2 |
| Toxicology | 32 | 1 | 0 | +1 |

### Concrete SQL repairs

Four saved failures were edited and replayed against the same read-only SQLite databases. The edits identify which SQL decision or execution plan was sufficient to repair each selected query.

| Case | What happened | What the SQLite replay verified |
| --- | --- | --- |
| Card games, `BIRD:96:en` | The compiled arm was correct. The raw query treated the presence of text as a proxy for a flag. | Using the physical Boolean column and keeping the frame-version condition restored the exact result. This is a case where representing a database concept correctly mattered. |
| Financial, `BIRD:225:en` | The compiled query ranked rows in descending order where the answer required ascending order. | Reversing only the window rank direction restored the exact 21-row result. |
| Superhero, `BIRD:348:en` | The compiled query averaged weights over the wrong population. | Restoring the eligibility filter before averaging restored the expected result. |
| Codebase Community, `BIRD:145:en` | The compiled query timed out with a correlated count for each user. | Grouping the qualifying owner IDs and using those IDs as a membership filter removed the correlated plan operator and matched the reference in one 0.104-second replay. |

The two arms can find the right field and share the same error. On Card Games item 69, each used a text maximum on the frame-version column and returned `future` with 93 cards. Casting the maximum and the outer comparison to numeric values recovered `2015` and 25,500 cards. Either tested cast alone returned an empty set. This comparison holds the column choice fixed and identifies a value-interpretation failure. [Both saved responses and the four SQL replays](../results/bird/shared-failures.json)

Across all BIRD disagreements, different result sets accounted for 18 gains and nine losses. Timeouts accounted for one gain and four losses. Missing SQL accounted for three gains. The three net losses from timeouts offset the three gains from questions where the raw arm produced no SQL. A separate 60-second replay of all 20 original timeout predictions recovered the same Financial question in both arms. The net difference stayed at +1.80 percentage points. These results distinguish schema and value interpretation from query logic, output generation and runtime. The replay audit leaves the link from a particular ontology entry to the model's choice unresolved. [Targeted SQL replays](../results/bird/failure-mechanism-audit.json) · [Deadline replay](../results/bird/timeout-60s-audit.json)

![BEAM's temporal reasoning and knowledge updates contribute 3.94 of the overall 5.97-point gain. The effect is also shown for every history.](../media/figures/beam-score-distribution.png)

The right panel weights each BEAM ability's difference by its share of the 400 questions. For example, the +21.88-point temporal reasoning difference contributes +2.19 points to the overall mean because that ability contains 40 questions. [Figure data and weighting](../results/comparison/bird-beam.json)

## When BEAM gained or lost

In BEAM, both arms used the same reader and a limit of 12 original turns and 16,000 characters. The control filled that budget from vector hits. The graph arm considered up to six graph-selected turns first and used vector hits to fill remaining space. The selected packets went to the reader in chronological order. Among 388 pairs with two generated answers, the packet list changed in 384 and 272 both gained and lost source turns. The median change was four additions and two removals. The median within-question increase was 554.5 characters, while 130 contexts became shorter. The intervention changed which evidence was available, as well as how much. [Frozen packet and length audit](../results/beam/frozen-retrieval-explainability.json)

The saved contexts distinguish search from space. The date missing from the vector context would fit beside all twelve returned packets. In two losing graph-assisted contexts, adding back the decisive passage would exceed a context limit. In each case eight one-turn replacements preserve every other identified witness. The replay identifies feasible inputs and leaves the scores tied to the original replies. [Three capacity replays](../results/beam/source-capacity.json) · [Visual comparison](../media/figures/beam-source-capacity.png)

Gains also occur with less text. Among the 388 questions with both answers, the 130 pairs with shorter graph-assisted inputs gained 7.45 rubric points on average. They contribute 2.42 points to the full 400-question gain of 5.97. The 251 longer pairs gained 5.69 points on average. Retrieval determines these groups, so they describe the selected inputs. An experiment that changes only the context size would estimate a different effect. [Paired scores by observed length](../results/beam/context-length-strata.json)

The graph arm had more distinct user-authored turns in 344 shared generated pairs. That group gained +6.78 points, compared with +1.33 in the remaining 44. These groups are defined by the actual retrieval outcome. The association alone leaves the effect of author role, context length and the specific selected statements unresolved. The case traces show which facts were available and which claims the reader made. [Source-role counts](../results/beam/evidence-role-shift.json) · [Score-linked retrieval diagnostics](../results/beam/terra-full/diagnostics.json)

### It helped with missing dates and explicit updates

Temporal reasoning improved by **21.88 points** and knowledge update by **17.50 points** within their respective 40-question groups. Together they contributed **3.94 of the overall 5.97 points**. Four of the six selected large gains contained a fact relevant to the rubric in the graph context alone. Two gains used a decisive fact present in both contexts, with graph retrieval adding corroboration or a relationship that helped disambiguate the episode. [Ability results](../results/beam/terra-full/summary.json) · [Gain case audit](../results/beam/terra-full/case-audit.json)

| Case | Evidence and answer difference | Vector → graph score |
| --- | --- | ---: |
| Lunch and webinar | Both arms saw the webinar's original planned date. Only the graph arm saw the date of the earlier lunch. It could supply the requested interval to the original booking. The replacement date remained unknown. | 0 → 1 |
| Revised reading target | The vector answer used the original goal repeated in later assistant advice. The graph arm retrieved the user's explicit higher target. A shared turn describing an intermediate total left room for interpretation about the final goal. | 0 → 1 |
| Which event the question referred to | Both contexts named the recommender for the intended event. The graph context also linked that person to an earlier encounter. The answers referred to different events, and the graph answer matched the one the rubric targeted. | 0 → 1 |

### It hurt when retrieval removed evidence or the answer misread its scope

| Case | Evidence and answer difference | Vector → graph score |
| --- | --- | ---: |
| Repair reported and later denied | Both contexts included the later denial. The graph context omitted the earlier first-person account of the successful fix. The vector answer surfaced the conflict. The graph answer said the fix could not be confirmed from its evidence. | 0.875 → 0.25 |
| Choice between two methods | The graph answer treated added tutorial advice as the user's own reasons for choosing between the methods. The selected user statements concerned a different task. The vector answer withheld that attribution and met the abstention criterion. | 1 → 0 |
| Standing citation preference | The graph answer applied a later venue-specific convention to a paper the question did not identify. The rubric expected the standing convention reported in the vector answer. Both contexts included the preference and the exception. | 1 → 0 |
| Rescheduled appointment | Both answers stated the original and revised times. The vector answer led with the original time and received half credit. The graph answer led with the revision and received zero. The difference exposes sensitivity to how the criterion was graded. | 0.5 → 0 |

Instruction following and abstention had point estimates of **−3.12** and **−1.25** points within their respective abilities. Both intervals span zero. In the full case audit, two pairs with substantial packet changes kept the same score, and all four pairs with identical packet lists tied. The cases were selected for large changes or useful counterexamples. They locate mechanisms in individual records and leave their prevalence across the benchmark open. [Loss and tie case audit](../results/beam/terra-full/case-audit.json) · [Ability intervals](../results/beam/terra-full/summary.json)

## What the comparison supports

A BIRD query can find the right concept and still score zero if it filters the wrong population or misses the execution deadline. A BEAM answer can earn credit for a recovered fact even when other requirements remain unmet. Retrieval therefore changes the evidence available to the BEAM reader directly, while BIRD's exact execution score also depends on the subsequent SQL decisions.

All of BEAM's net gain came from the 388 pairs with answers in both arms. The paired difference there was +6.16 points. In the 400-question comparison, questions with higher scores contributed +10.22 points and questions with lower scores contributed −4.25 points. Excluding the 32 calibration-pilot questions gave +5.43 points. Treating every half grade as zero or as full credit gave +6.66 or +5.29 points, respectively. Those checks use the same frozen answers. The rubric judgments and one saved generation per arm remain sources of uncertainty. [BEAM score sensitivities](../results/beam/terra-full/README.md#paired-results) · [Signed score accounting](../results/comparison/bird-beam.json)

BIRD's edited-query replays test specific SQL repairs. BEAM's packet traces document the evidence behind particular answers. The paired estimates apply to the two studied configurations and their respective outcomes. Isolating the effect of an individual BEAM packet would require a matched generation replay changing that packet.

Both figures were rendered locally with Matplotlib from the linked aggregate. BIRD transitions and failure channels were recomputed from the checked-in per-question ledgers. BEAM directional contributions and ability weights were recomputed from the sealed question scores, checked against the published summary, and released in aggregate. The comparison reused the existing catalogs, answers and judgments and made zero metered model API calls. [Numeric inputs and SHA-256 source bindings](../results/comparison/bird-beam.json)
