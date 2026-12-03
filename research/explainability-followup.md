# How Auto Ontology changed BIRD queries and BEAM evidence

The joint report brings this BIRD replay evidence together with the completed Terra evaluation of BEAM. The record below preserves the earlier retrieval analysis. [BIRD and BEAM comparative report](bird-beam-comparison.md) · [Full BEAM outcome and case audit](../results/beam/terra-full/README.md)

## Scope and execution

This retrospective follow-up examines the frozen English BIRD and BEAM runs. The original protocol records the roles, source editions and controls that produced those runs. Future ontology and knowledge graph extraction and compilation use local CLI or in-process inference. Research plots, charts, tables and diagrams use local rendering tools. The follow-up uses the graphs, catalogs and answers already recorded. [Registered protocol](protocol.md) · [Local execution rule](../AGENTS.md)

The original GPT-6.1 Sol configuration served as the main compiler and answerer. Dated GPT-5 reproduced the choice of judge in the pinned NVIDIA BEAM evaluator. Metered estimates attributed 51.56 USD to the 8,197 BEAM graph-build calls, 6.45 USD to the two answering arms and 0.61 USD to the returned judge calls. Together with BIRD, estimated recorded usage was 71.06 USD. Historical calls with unknown billable outcomes remain identified in the receipts. The concentration of spend in graph construction makes the cost per compiled history and the number of compiler requests useful early measurements. [BEAM receipts](../results/beam/initial-judging/metered-usage.json) · [BIRD receipts](../results/bird/receipt-summary.json)

## BIRD query failures and repairs

With the native agent and answer model matched, compilation moved execution accuracy from 437/500 to 446/500. There were 22 improvements and 13 regressions. The full paired database-cluster interval was 0.00 to +3.07 percentage points. [BIRD paired result](../results/bird/paired-native.json)

| Failure in the opposite arm | Compiled only correct | Raw only correct | Net compiled |
| --- | ---: | ---: | ---: |
| Executed with a different result set | 18 | 9 | +9 |
| Exceeded the evaluator deadline | 1 | 4 | −3 |
| Failed before producing SQL | 3 | 0 | +3 |
| Total | 22 | 13 | +9 |

The remaining 465 questions had matching correctness outcomes. Restricting the description to the 497 questions where both arms returned SQL gives 437 correct in the raw arm and 443 in the compiled arm. This restriction selects on an output of the two systems and serves as a completion diagnostic alongside the assigned estimate. [Failure mechanism audit](../results/bird/failure-mechanism-audit.json)

California Schools' net gain was two raw-arm generation failures recovered by the compiled arm. Result-set disagreements among questions with SQL there split three to three. Codebase Community's two result-set improvements were offset by two compiled-arm evaluator timeouts. Financial had one improvement and three regressions, all involving different result sets. Formula 1 added two correct executions. These contrasts illustrate how generation coverage, result accuracy and execution deadlines contribute separately. [Database-level counts](../results/bird/failure-mechanism-audit.json)

### Four read-only query edits

Four cases with isolated edits were selected from the earlier 16-case blinded inspection. One targeted change was applied to each failing stored query, followed by exact unordered-set evaluation on the same verified read-only SQLite database. The original successes from the other arm were also replayed.

| Case | Failing arm | Targeted change | Replay result |
| --- | --- | --- | --- |
| Card games, BIRD:96:en | Raw | Use the catalog Boolean in place of text-presence checks and preserve the frame-version rule | Exact match |
| Financial, BIRD:225:en | Compiled | Change the window ranking direction from descending to ascending | Exact match across 21 rows |
| Superhero, BIRD:348:en | Compiled | Restore the eligibility filter before calculating the average | Exact match |
| Codebase Community, BIRD:145:en | Compiled | Replace the correlated per-user count with grouped owner membership and retain the outer projection | Exact match in one 0.104-second replay |

The first three original result mismatches reproduced locally. The Codebase Community baseline timeout is recorded in the original evaluation ledger. SQLite's query plan for that query had one correlated operator, and the edited plan had zero. The single edited execution time describes this replay. These edits identify mechanisms at the SQL and execution layer. An attribution from a particular ontology edge to a model's SQL choice would require the tool evidence supplied to the answerer for that decision. [Targeted replay records](../results/bird/failure-mechanism-audit.json) · [Original blinded case audit](../results/bird/disagreement-audit.json)

### How the evaluator deadline affected BIRD

The original 30-second cutoff was hit by nine raw-catalog queries and eleven compiled-catalog queries across 13 assigned questions. A retrospective sensitivity check replayed all 20 saved predictions with a 60-second ceiling on the same verified read-only SQLite files. The paired comparison retained all 500 assignments. [Replay protocol and measurements](../results/bird/timeout-60s-audit.json)

| Execution accuracy | Raw catalog | Compiled catalog | Paired difference |
| --- | ---: | ---: | ---: |
| Original 30-second cutoff | 437/500 (87.4%) | 446/500 (89.2%) | +1.8 pp |
| 60-second replay of original timeouts | 438/500 (87.6%) | 447/500 (89.4%) | +1.8 pp |

Both saved queries for Financial question BIRD:211:en returned the reference result in the longer replay. Their elapsed times were 34.86 seconds in the raw arm and 32.93 seconds in the compiled arm. The other 18 predictions exceeded 60 seconds. All five original correct-versus-timeout pairs fell in the latter group. [Rerun outcomes](../results/bird/timeout-60s-audit.json)

On the four questions with a correct raw answer and a compiled-arm timeout, the compiled query plan used one or two correlated subqueries. The four successful raw plans used none. The earlier grouped-owner rewrite on BIRD:145:en isolates a concrete query-level repair. The full replay used two workers and a separate session, so condition on these recorded timings when interpreting execution behavior. [Replay and query plans](../results/bird/timeout-60s-audit.json)

## BEAM changes in the evidence presented to the answerer

The native selector visits graph hits first. Its graph route can select up to six distinct original turns. It then considers vector hits under the shared cap of 12 original turns and 16,000 context characters. It sends the chosen packets in chronological order. The matched analysis maps packets back to original source turns and checks the sealed answer, build and assessment artifacts. [Native selection code](../aobench/memory_native.py) · [Evidence audit](../results/beam/frozen-retrieval-explainability.json)

| Observation on the 388 shared generated answers | Questions |
| --- | ---: |
| Different ordered packet list | 384 |
| At least one source turn added in the graph arm | 383 |
| At least one source turn added and at least one raw-arm turn absent | 272 |
| Same original turn set | 5 |
| Same packet IDs and context character count with a different answer string | 4 |
| Graph arm reached at least 95% of the character budget | 152 |
| Vector arm reached at least 95% of the character budget | 99 |

The median question gained four original turns and lost two. Median source-turn overlap, measured as intersection divided by union, was 0.538. Median normalized span from the earliest to the latest selected turn was 65.5% of a history's retained range in the raw arm and 71.7% in the graph arm. The paired median context increase was 554.5 characters. The graph arm used a shorter context on 130 questions and an equally long context on seven. The packet data describe changes in what the model could read. In particular, identical recorded packet IDs and character counts coincided with different answer strings on four questions. [Evidence audit with ten abilities](../results/beam/frozen-retrieval-explainability.json)

Eleven questions produced no answer in either arm. A read-only replay on those questions returned no results through the native filtered vector route. Ranking the materialized conversation-specific vectors returned 12 candidates per question. The replay measures retrieval coverage independently of the answer model. [Retrieval diagnostic](../results/beam/initial-judging/retrieval.json)

Eight of the 400 assigned pairs had complete original rubrics in both arms when the judge stopped. The fixed-cohort difference remains bounded by −92.55 and +91.35 percentage points at that cutoff. The partial paired outcome leaves the direction of answer-quality change unresolved. An item-level causal explanation also requires tracking whether the added or removed evidence supports the exact claim in question. [Paired grading cutoff](../results/beam/initial-judging/paired-coverage-audit.json) · [Score bounds](../results/beam/initial-judging/score-bounds.json)

### The graph arm read more user-authored history

The input to the answer model contained more distinct user-authored turns in 344 of the 388 shared generated answers. Forty questions had equal user-turn counts and four had fewer in the graph arm. In the raw arm, 150 questions received no user-authored turn. That count was 18 in the graph arm. At the question level, user-authored turns represented 669 of 3,294 selected turn appearances in the raw arm and 1,699 of 4,158 in the graph arm. A turn can appear in several questions in its history. These source roles describe who wrote the displayed text. Relevance and factual support still depend on the question. [Source-role audit](../results/beam/evidence-role-shift.json)

### Two packet-to-answer traces

In a contradiction-resolution question about prior form submission testing, both arms received the same packet with a direct claim that testing had never taken place. Both reported an earlier successful test, and the graph arm also included the conflicting claim. The original atomic grades were 0 and 1 respectively. That particular evidence was already available to both answerers.

In a city-autocomplete event-ordering question, the graph arm retained the raw arm's single selected packet and added six. Two of the added packets supplied a 300-ms debounce detail that subsequently appeared in the graph answer. The original grade for the response-time rubric atom moved from 1 to 0.5. The rubric covers a step in the ordered sequence, so the presence of a concrete timing detail is a narrower observation than satisfying the rubric.

These examples were selected from observed legacy grade disagreements. They distinguish a fact surfaced from shared evidence and a fact surfaced from newly retrieved evidence. Their frozen contexts and outputs provide no rerun in which only one packet changes. [Packet trace records](../results/beam/frozen-retrieval-explainability.json)

## Scoring and cost options

The historical GPT-5 instrument has 1,937 decisions pending. A separate model-based evaluation would grade all 2,051 scorable arm-specific atoms again under one frozen judge and preserve the 51 atoms with missing answers in the 400-question assigned denominator. The earlier accepted GPT-5 grades provide a concordance check. Their availability comes from the interrupted prefix, so a broader blinded check spanning the full range of abilities and histories is needed to interpret the replacement's reliability.

Published prices on 27 November 2026 put GPT-5 Standard at 1.25 USD per million input tokens and 10 USD per million output tokens. The GPT-6.1 Sol and GPT-6.2 Sol short-context Standard rates are 2 USD and 10 USD respectively. GPT-6.2 Sol Batch lists 1 USD and 5 USD respectively. A new judge's accuracy on this rubric requires measurement on the frozen answers. OpenAI's complimentary token program depends on organization eligibility, enabled data sharing and a positive balance. The documented offer excludes evals and tool use. Project eligibility and treatment of the exact request shape require account evidence. [OpenAI API pricing](https://developers.openai.com/api/docs/pricing) · [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch) · [Complimentary token conditions](https://help.openai.com/en/articles/10306912-sharing-feedback-evaluation-and-fine-tuning-data-and-api-inputs-and-outputs-with-openai)

### Local judge concordance pilot

All 30 atoms scored by the original judge in both arms were regraded on the same frozen answers. The 60 blinded decisions cover 14 questions and eight abilities in the interrupted prefix. A local quantized Qwen3.5 9B, with thinking disabled and temperature set to zero, used the pinned rubric messages and returned 60 valid grades. The grader ran through the loopback Ollama instance and incurred no external API charges.

The local grades matched 45 of the 60 GPT-5 grades. The sign of the paired difference, with ties retained as a third category, matched for 24 of the 30 atoms. Qwen assigned zero or one for every case, including all eight legacy half-credit grades. The graph-minus-raw mean shift on these matched atoms was zero under the original judge and +0.067 on the zero-to-one scale under Qwen. These figures are concordance with an earlier model on a selected prefix. This configuration leaves a clear half-credit calibration gap and has not been adopted for the primary estimate. [Local judge pilot and provenance](../results/beam/local-judge-concordance-qwen35.json)


The later local calibration compares blinded model grades, an independently specified natural-answer panel and source-preservation checks. Restating four compound rubrics with explicit parts recovered their partial marks. Automatic decomposition then changed two source requirements in an 18-rubric audit. [Detailed local adjudication and limits](local-beam-judge.md) · [Completed Terra outcome](../results/beam/terra-full/README.md)
