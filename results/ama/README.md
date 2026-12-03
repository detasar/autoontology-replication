# AMA-Bench software memory

The original schedule enrolled 288 questions from 24 software histories. The native graph completed on 23 histories. Both answer conditions attempted the same 276 questions from those completed histories. Each called the fixed GPT-OSS reader on 230 questions. Forty-six shared failures ended before the reader. The vector-only run returned 227 nonempty answers and the graph-assisted run returned 229. Both returned an answer on 226 questions. [Verified coverage and inference counts](answer-coverage.json)

The one unavailable history finished ingesting 216 source packets in both attempts. The retry's first extraction request returned a reply marked as a tool call and the builder stored no graph. A fictional response carrying valid JSON only as tool-call arguments reproduced the extraction error. The same JSON parsed when it was in the response body. The historical records retain the finish status and timing, leaving the response format as a possible cause. [Two attempts and the offline parser replay](../structure/ama-extraction-reply-format.json)

## Conditional result with a separate blinded judge

The registered local judge completed four model judgments before two consecutive 900-second transport timeouts. A single independent Terra route assessed all 456 available nonempty answers with the condition hidden. Each answer received 0 or 1 against the author's reference. Missing answers contribute zero on the assigned cohort. The two routes' grades were kept separate. A fresh two-reviewer audit agreed with 37 of 40 available individual judgments and with 19 of 20 paired directions. Agreement was 19 of 20 for vector and 18 of 20 for graph. The independent reviewers confirmed all 31 negatives and six of nine positives. Of the 19 matching directions, 18 were ties. [Assessment design](../../research/ama-score-audit.md) · [Item ledger](terra-items.json)

| Population | Vector only | Graph plus vector | Paired change (95% history-bootstrap interval) |
| --- | ---: | ---: | ---: |
| All questions from the 23 completed graphs | 53/276 (19.20%) | 60/276 (21.74%) | +2.54 percentage points (−1.45 to +6.88) |
| Questions with both answers available | 53/226 (23.45%) | 60/226 (26.55%) | +3.10 percentage points (−1.80 to +8.14) |

Twenty-four answers improved, 17 declined and 235 tied on the assigned cohort. The ties include 46 questions with no answer in either condition. Reinstating the 12 questions from the unbuilt graph with arbitrary binary outcomes gives a separate deterministic range of −1.74 to +6.60 percentage points over the 288 originally assigned. The available-answer comparison describes a subset selected after retrieval. The registered lexical F1 changes from 0.1401 to 0.1413 on the same 230 returned predictions per arm, with blank answers scoring zero. [Exact intervals and sensitivity bounds](terra-conditional.json) · [Lexical overlap](lexical-overlap.json)

## What changed in the passages

On all 230 questions where both readers were called, the graph condition supplied at least one original turn outside the text-similarity search's candidates. The median difference in packet membership was five additions and three removals. The graph condition both added and removed passages on 179 questions. These changes establish what the answering model could see. Their relationship to correctness depends on the answer criterion. [Saved context comparison](answer-coverage.json)

In one gain the graph recovered the symbolic expression printed by a test after its import warnings. In one loss a different test suite displaced the excerpt that let the vector reader count 26 successes. Other cases show incomplete use of shared evidence and disagreement with an original step label or reference. The paired audit distinguishes those mechanisms from a change in which passages were available. [Twenty blinded source comparisons](case-review.md)

![A symbolic test gave a graph-assisted answer full credit when its printed expression became visible. In a different history graph retrieval showed a different test suite, and only the vector reader gave the requested count of 26.](../../media/figures/ama-test-evidence.png)

## What failed before the answering model

Graph lookup in the tested workflow follows vector retrieval. Both answer conditions stopped before the reader on 46 of the 276 questions. In a read-only replay, native search returned zero passages for each of these 46. A scope-filtered SQL proxy used the approximate index and also returned zero. Ranking only the complete set of candidate vectors from the target history returned the requested 12 passages for every question. All routes returned at least one passage for 22 positive controls, one from each history with a shared failure. The replay measured retrieval, with no new answers or grades. [Mechanism and plan limits](../../research/native-workflow-audit.md#why-46-questions-failed-before-the-graph-could-contribute) · [Per-question replay counts](retrieval-replay.json)

![Both answer conditions stopped before the model on 46 of 276 questions. Native search and the approximate-index SQL proxy returned zero passages on those questions. Exact ranking within each history returned 12. The figure also shows the distribution of passage counts on 22 previously successful controls.](../../media/figures/ama-retrieval-paths.png)

## One original step, two visible labels

The authors' formatter labels an action and its output with the same original step number. This study's projection retains that original number in source metadata. It assigns the action and output separate positions in the stored conversation and displays those positions to the reader. All 4,766 action and observation records in the accepted histories received a different displayed number. A lexical check finds 35 questions asking which or what step or turn, including 33 with one numbered reference. Of those 33, three vector contexts and seven graph contexts contain a packet mapped to the reference step. The presented text of those packets never explicitly labeled the step by its original number. Matching a stored step number leaves open whether the packet contained the correct event. [Original formatter](https://github.com/AMA-Bench/AMA-Bench/blob/ddfd319e0be33424288c13806f1eafc63e625b59/src/memory_interface.py#L89) · [Exact rules and coordinates](step-labels.json)

![Both readers saw the edit at original step 76, labeled source 153. The graph reader also saw the first output at original step 77, labeled source 156. Its reply correctly identified that output using the visible label.](../../media/figures/ama-step-mapping.png)

The vector and graph arms scored 3/33 and 2/33 on the explicit questions with a single numbered reference. The other 243 questions went from 50 to 58 correct. The 33-question result is uncertain, with a history-bootstrap interval from −20.59 to +14.29 percentage points. The comparison gives the score on the recorded presentation. It leaves open what would happen if the original step labels were shown to both readers. [Ordinal and other question scores](terra-conditional.json)

A read-only replay changed the outer reader heading for each selected packet. The stored passage and its original projected-source annotation stayed as recorded. Adding the phrase ‘original step’ and the number to the outer heading fit all ten contexts that contained a packet from the requested step, across seven questions. It also fit 409 of all 456 nonblank saved contexts. Forty-seven would exceed 16,000 characters, by at most 226. Putting the step in place of the outer source position fit all 456, while role and part still distinguished actions and outputs. The replay evaluated the available input budget. A score under the changed presentation requires a separate answer comparison. [Original-step display variants and character counts](step-header-budget.json)

This is a construct limitation shared by both conditions. The experiment measures the effect of selecting passages in the tested representation. The authors' original numbering would give the reader additional information on questions that ask about a particular step. [Native source-to-output audit](../../research/native-workflow-audit.md) · [Graph structure and independent source judgments](../structure/README.md)
