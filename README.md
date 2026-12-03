# What NVIDIA Auto Ontology adds to search

**English** · [Türkçe](README.tr.md) · [Español](README.es.md)

An agent can run a valid query and still use the wrong airport column. It can search an entire conversation and miss the message that corrected an earlier report. NVIDIA Auto Ontology gives agents another way to find those connections. It names fields and joins in a database catalog and builds graphs whose claims cite the original passages. We tested what those additions contribute to agents that already have SQL tools or passage search.

[Paper](paper/preprint.pdf) · [Supplement](paper/supplement.pdf) · [Study design](research/questions.md) · [Results and evidence](results/README.md) · [Data access](DATA.md) · [Reproduce the study](research/reproduce-study.prompt.md)

![Study design. Compare raw and compiled SQL catalogs, two ways of choosing passages for the same reader, and two ways for agents to search and decide when to stop.](media/figures/complete-experimental-design.png)

## Five benchmark results

Each pair uses the same answer model and original data. SQL scores count exact SQLite result matches. The BEAM rubric is scored out of 100. AMA-Bench reports binary grades on questions from completed graphs. The intervals resample complete databases or histories.

| Benchmark | Control → Auto Ontology | Change with 95% interval |
| --- | ---: | ---: |
| BIRD Mini-Dev · English SQL | 437 → 446 / 500 | +1.80 percentage points [0.00, +3.07] |
| BEAM 100K · memory for synthetic conversations | 57.47 → 63.44 / 100 · 400 questions | +5.97 rubric points [+3.43, +8.82] |
| AMA-Bench · software-work memory | 53 → 60 / 276 | +2.54 percentage points [−1.45, +6.88] |
| MultiSpider · Spanish SQL | 739 → 740 / 1,034 | +0.10 percentage points [−4.52, +3.33] |
| TURSpider · Turkish SQL | 719 → 707 / 1,034 | −1.16 percentage points [−4.07, +1.80] |

The paired English and Spanish MultiSpider comparison uses 156 questions with the same databases and reference queries. It gained six correct executions in English and three in Spanish. TURSpider measures a localized setting with different physical identifiers, stored values and key declarations in some databases. [English–Spanish comparison](results/multispider/matched-language.json) · [Turkish edition](results/turspider/README.md)

### Separate agent-led BEAM extension

In 200 paired questions, the graph-search agent scored 57.94 versus 53.11 for passage-vector search: +4.82 rubric points [1.09, 8.69], with 54 higher scores, 36 lower, and 110 ties. Mean tool attempts fell from 28.31 to 18.86 (−9.45 [−16.32, −0.39]); the registered joint quality-and-attempt rule was met. Both agents began from the same four unopened passages and chose whether to search again or answer, unlike the fixed-reader BEAM comparison. [Full results and limits](results/beam/agentic/README.md) · [Safe score record](results/beam/agentic/summary.json) · [Effort record](results/beam/agentic/effort.json)

On those same 200 questions, the fixed reader scored 65.02 with graph-guided evidence and 58.40 with passage vectors. The self-directed agents scored 57.94 and 53.11, respectively. The fixed reader used GPT-6.1 Sol and the agents used GPT-6.1 Terra. Those differences in model and search design prevent attributing the gap to autonomous traversal alone. [Fixed-reader results on the matched questions](results/beam/terra-full/navigation-matched-context.json)

A second grader reassessed a prespecified 40-question subset without seeing the original grades. The graph-minus-vector difference was +4.54 points under the original grading and +5.58 under the second; both 95% intervals crossed zero. The graders agreed on direction in all 16 pairs where both scored the two arms differently. In four other pairs, one grader tied the arms and the other did not. This bounded check does not replace the 200-pair primary result. [40-question grading sensitivity](results/beam/agentic/judge-sensitivity.json)

The 200-pair score difference can also be grouped by the graph agent’s observed search path. It contributed +5.15 points across 159 pairs where no link result returned a relationship, +0.60 across 17 pairs where link-first original text reached the model, and −0.93 across 24 other pairs where a relationship was returned but no link-listed text reached the model. These contributions sum to the +4.82 primary difference. Because the groups reflect the agents’ choices on each question, they do not isolate a causal link effect or show that the graph was unused. [Strata counts and contributions](results/beam/agentic/operations-score-strata.json)

![Graph-minus-vector score contributions grouped by whether a relationship was returned and link-first original text reached the model.](media/figures/agentic-beam-link-gains.png)

![Paired rubric scores and tool attempts in the 200-question agent-led BEAM extension.](media/figures/agentic-beam-quality-effort.png)

![Where confirmed original passages first entered the graph-assisted agent's input.](media/figures/agentic-beam-source-routes.png)

Both blind reviewers found sufficient original evidence visible at 24 graph stops and 21 passage stops in 40 pairs. They disagreed about two graph stops. Among the 31 questions independently judged answerable, those counts were 18 and 17. In one case, two node searches led to messages reporting a March 10 meeting and the managers’ response on April 28. The graph agent calculated the interval in six decisions and earned 100 points. Passage search opened 39 different passages and abstained at decision 143 with zero. In another case, the reference used the April 5 end of a cover-letter review and an April 21 appointment. Both agents used April 10 for the letter. Passage search saw the April 21 appointment and earned 25 points. The graph agent opened a later discussion of an April 22 call and earned zero. [Source-stop audit](results/beam/agentic/source-stop-audit.json) · [Paired case records](results/beam/agentic/source-stop-cases.json)

![Two agent-led BEAM search cases: one reaches firsthand dates quickly; another follows later event stages outside the reference's requested scope.](media/figures/agentic-beam-search-cases.png)

## Follow the changes back to the source

On BIRD Mini-Dev, moving from a one-call schema prompt to an agent that could inspect and test queries raised the score from 393 to 437 out of 500. Adding Auto Ontology to the same agent brought it to 446. NVIDIA reported 70.4% to 76.5% on a separate BIRD Dev split using a workflow that also supplied example queries and value hints. Our matched comparison measures what the catalog adds once the agent has SQL tools. [NVIDIA’s BIRD Dev report](https://github.com/NVIDIA/auto-ontology-eval/pull/42) · [The three Mini-Dev workflows](results/bird/three-workflow-transitions.json)

![Two BIRD comparisons. The same 500 Mini-Dev questions score 393, 437 and 446 as tools and then an ontology are added. On a separate Dev split NVIDIA also supplies examples and value hints.](media/figures/bird-workflow-comparison.png)

In Card Games, the agent used descriptive text to identify cards with text boxes and counted 11,410 distinct names. Auto Ontology gives the physical flag a searchable name, **Is Textless**. Changing only that filter brought the count to 11,558, the reference result. Across the cohort, 22 gains and 13 losses left nine more correct queries. The replay isolates the effect of the SQL edit. The historical lookup that led to the field choice is unknown. [BIRD results](results/bird/README.md) · [Exact case replays](results/structure/paired-mechanism-witnesses.json)

![In BIRD, 465 of 500 questions kept the same correctness status. The cases show what changing one field and one ordering clause did to the executed results.](media/figures/bird-paired-execution.png)

For a BEAM question about a lunch and a webinar, both readers got the webinar date. The graph-assisted input also held the March 1 lunch date. That reader calculated the 19-day interval. In another question, the graph-assisted input omitted the user's own calculation and included an example about a different event. The answer adopted that example's 7/13 instead of the user's 4/52. Dates and updates accounted for about two thirds of the overall gain in an exploratory analysis. The saved inputs let us check how evidence arrived or went missing in individual cases. [BEAM scores](results/beam/terra-full/README.md) · [Source cases](results/beam/terra-full/case-audit.json)

![Two BEAM examples with the original passages available to each reader, their answers and the grades.](media/figures/beam-evidence-displacement.png)

Small net changes can also come from the way a benchmark checks answers. In Spanish MultiSpider, 25 of the 41 extra structural matches came from a table prefix that left the SQLite rows identical. In Turkish TURSpider, the net loss came from one flight database. A query honored the trailing space in `Aberdeen ` and returned 21 arrivals. The unpadded reference expected zero on the same data. The paper traces which differences changed an answer and which came from the scorer's expectations. [Spanish scoring replay](results/multispider/author-parser-diagnostics.json) · [Turkish flight disagreements](results/turspider/flight-discordance.json)

The structure itself deserves a separate check. One suggested BIRD join returned 19,568 row pairs and matched zero card identities under the declared UUID relationship. In the memory graphs, every audited link had valid endpoints and source coordinates. Two independent model reviewers found that the original citations fully supported 17 of 36 sampled BEAM relations, rising to 27 with the endpoint sources. These checks show why a team should inspect both the proposed connection and the evidence it makes available. [Ontology quality audit](research/ontology-quality/README.md)

![The figure compares one SQL join's identity check with structural and source-support checks for memory graphs.](media/figures/ontology-quality-checks.png)

The tests use the November 25 library revision. NVIDIA later added stricter checks for some inferred joins and configurable conversation verification. The results apply to the pinned artifacts and paired workflows. [Upstream versions and settings](research/upstream-version-review.md)

## Reproduce and inspect

The [one-prompt Codex pilot](research/codex-native-witness.md) covers five paired SQL questions and twelve paired AMA-Bench questions. The [full study prompt](research/full-local-replication.prompt.md) leads to source revisions, model checkpoints and each benchmark's run records. The project includes the skill, plugin and hook used for the pilot, along with local tools for execution, scoring and figures. The [data access guide](DATA.md) explains what is publicly available and how to obtain the protected benchmark inputs.

You can audit paired scores, query repairs and figure inputs without running any models. [Public audit prompt](research/public-results-audit.prompt.md) · [Figure sources](media/figures/README.md) · [Model and embedding checkpoints](research/local-model-checkpoints.md)
