# Agent-led search on BEAM

Both agents start with the same four unopened passages on 200 BEAM questions from 20 histories. One searches original-passage vectors. The other searches the graph's nodes and can follow their relationships to source passages. Each agent decides how to continue and when to answer or abstain. The companion fixed-reader experiment measures the effect of selecting passages for a reader with a fixed input budget. [Registered protocol](../../../research/agentic-beam-protocol.md) · [Fixed-reader BEAM results](../terra-full/README.md)

## Primary assigned results

| Outcome | Vector search | Graph-assisted search | Paired graph-minus-vector result |
| --- | ---: | ---: | ---: |
| Mean rubric score, 0–100 · all 200 assigned pairs | 53.11 | 57.94 | +4.82 points (95% history interval [+1.09, +8.69]) |
| Mean tool attempts per assigned episode | 28.31 | 18.86 | −9.45 attempts (95% history interval [−16.32, −0.39]) |

The graph scored higher on 54 questions and lower on 36, with 110 ties. The intervals resample complete BEAM histories. The score interval clears the registered −2-point quality margin and the interval for tool attempts stays below zero.

![Paired rubric scores and tool attempts for all 200 assigned agent-led BEAM questions.](../../../media/figures/agentic-beam-quality-effort.png)

Graph uses fewer tool attempts on average. Its longest search lasts 410 model decisions, compared with 227 for passage vectors. [Assigned scores and transitions](summary.json) · [Full effort distributions and paired intervals](effort.json)

## Answers, abstentions, and paired subsets

The graph agent explicitly abstained on 15 assignments and the passage agent on 35. Three graph episodes and five passage episodes ended without a reply after an operational error. The assigned comparison grades actual replies, including abstentions, and carries no-submission errors at zero.

In 22 pairs, the graph agent answered and the passage agent abstained. The graph scored higher in 16 of those pairs and lower in three, with three ties. Across all 23 pairs with exactly one answer and one abstention, the net contribution to the assigned mean was +2.65 rubric points. Among the 195 pairs with two voluntary stops, the difference was +4.69 points [+0.80, +8.74]. Among the 159 pairs with two submitted answers it was +2.42 points [−1.09, +5.74]. These subsets describe answers after the agents chose how to stop. [Paired end-status groups](answers-and-abstentions.json) · [Conditional score comparisons](completion-sensitivity.json)

## Where original passages entered the confirmed inputs

Across the vector arm, 605 original-passage exposures were first listed in shared seeds and 1,125 in passage search or expansion, for 1,730 total. In the graph arm, 580 were first listed in shared seeds, 732 in node search or a known-passage-to-node lookup, and 81 in link-related listings, for 1,393 total. Each bar uses the same count scale.

![Confirmed original-passage exposures by first recorded route and the graph arm's link-call sequence.](../../../media/figures/agentic-beam-source-routes.png)

Across the graph arm, 103 link requests succeeded. Of those, 100 returned at least one relationship, across 41 searches. Seventeen searches opened an original passage first listed by a link call. There were 81 such exposures. The link's own citations listed one, the endpoints' citations listed 58, and both routes listed 22 in the same response. Four searches made a further link call from a node first seen as a link endpoint. Every lookup left the optional relation-name filter unset. [Route counts](operations.json)

The exposure counts track original text in confirmed model inputs, counting each passage once per search. A verified link-first passage establishes which tool first listed the text. Judging whether the text supports the answer requires a separate source review.

### Where the score gain accumulated

The 159 pairs in which graph search returned no relationship contributed +5.15 points to the overall mean difference. The 17 pairs in which text first listed by a link reached the model contributed +0.60 points. The other 24 returned a relationship and contributed −0.93. Each contribution divides the group's sum of paired score differences by all 200 questions. The groups reflect actions chosen during the search. An experiment that removed an individual link would answer a different question about that link's contribution. [Paired scores grouped by the recorded graph actions](operations-score-strata.json)

![Decomposition of the +4.82 rubric-point difference into the three observed link-use groups.](../../../media/figures/agentic-beam-link-gains.png)

## Independent grading check

A second blind assessment graded the same replies on 40 prespecified questions. The paired difference was +4.54 rubric points under Terra (95% interval [−5.23, +14.125]) and +5.58 under Astra ([−4.44, +15.50]). The graders favored the same approach on all 16 questions with unequal scores under both judges. Four disagreements involved a tie from one grader. The primary estimate remains the paired difference across all 200 questions. [Full 40-pair sensitivity record](judge-sensitivity.json)

## What the agents could see when they stopped

Two independent model reviewers saw the question, its material requirements and the original source pages that had reached the model. The answer, rubric grade and search arm were concealed. They assessed each distinct set of pages visible together before the two reviews were linked to the recorded stop. [Review protocol](../../../research/agentic-beam-stop-audit.md)

| Original evidence visible at the stop | Passage vectors | Graph search |
| --- | ---: | ---: |
| Both reviewers found enough evidence | 21 | 24 |
| Both found insufficient evidence | 19 | 14 |
| Reviewers disagreed | 0 | 2 |
| Assigned searches in the panel | 40 | 40 |

Both stops were classifiable for 38 questions. Twenty pairs had sufficient evidence at both stops and 13 had insufficient evidence at both. Four had sufficient evidence only at the graph stop and one only at the passage stop. Among the 31 questions independently judged answerable from their complete histories, enough evidence was visible at 18 graph stops and 17 passage stops. The panel was prespecified for source inspection, with two questions from each of the 20 histories. [Source consensus and coverage](source-stop-audit.json)

![For all 40 pairs, the figure marks the first jointly sufficient source text and what was visible when each agent stopped.](../../../media/figures/agentic-beam-stop-traces.png)

### A node search recovered both dates

A synthetic conversation contains two retrospective reports about an AI pilot. One records a colleague's skepticism at a March 10 meeting, and the other records positive feedback from managers on April 28. Graph-node searches first listed these passages. Their original text entered the graph agent's model input at decisions 4 and 6. At decision 6, the agent used the dates to compute 49 days and earned 100 points. Passage search opened 39 distinct sources and abstained at decision 143 with zero. Neither dated report reached its recorded input. The route to the two decisive passages was two node queries followed by ordinary source reads.

### Two stages in a plan and two dates for a call

The same cover-letter plan put final review and polishing on April 3–5 and final edits and submission on April 6–10. It also mentioned April 10 as a refinement deadline. The rubric counts 16 days from April 5 to the original Zoom appointment on April 21. Passage search saw the original appointment, used April 10 as the refinement deadline and earned 25 points for the one endpoint. The graph arm found a later discussion of a call on April 22. It also used April 10, giving 12 days and receiving zero. These inputs expose a retrieval difference and a separate choice about the milestone in the shared plan.

![Two reviewed BEAM cases trace the original sources, the decisions to stop, and the rubric scores.](../../../media/figures/agentic-beam-search-cases.png)

The book-list question illustrates a separate possibility. Both inputs contained enough original evidence to recommend standalone books and series. Both graders scored the passage-search reply 25 points higher, despite differing on component marks. The answers handled the balance of recommendations differently. On a question about shoe sizes, both arms had a sufficient visible set earlier and an insufficient set at stopping. The earlier sets left out an original mention of 10.5, which appeared alongside 11 and 11.5 in both final inputs. Both answers listed three sizes and scored 50 points against a two-size rubric. The independent full-history review left that reference unresolved. The change in context and the disagreement with the reference both matter when interpreting the score. [Verified case paraphrases and score details](source-stop-cases.json)
