# Research questions

The original questions were recorded 26 November 2026, before benchmark scoring. The agent-controlled comparison was registered 30 November 2026, before extension inference.

## RQ1 · Does an automatically compiled ontology improve text-to-SQL execution accuracy?

On the updated BIRD Mini-Dev SQLite split, compare NVIDIA Auto Ontology to a schema baseline using the same OpenAI answering model and benchmark evidence. Estimate the total difference against NVIDIA's published schema-only baseline design. A stronger control with the same SQL feedback and a raw catalog tests whether the gain survives comparable opportunities to inspect the schema and repair a query. Count both the questions that improve and the questions that regress. Report compile coverage and errors by database. [BIRD](https://bird-bench.github.io/) · [NVIDIA's evaluation design](https://github.com/NVIDIA/auto-ontology-eval/blob/871bb9244ae8efc57a950721e4496dbb4c3adbb5/README.md)

## RQ2 · Does transcript-derived ontology retrieval improve long-term conversational recall?

Use BEAM's published 100K data tier and question rubrics. Compare chronological turn retrieval with and without graph-derived evidence under a matched answer model and context budget. Examine uptake of revised information, temporal ordering and unsupported answers. Generalization depends on how many independent conversations the experiment covers. NVIDIA's product API documents a five-turn follow-up rewrite, and NVIDIA's separate evaluation code exercises its newer transcript graph. Record the exact graph-enabled source revision. [BEAM](https://arxiv.org/abs/2510.27246) · [NVIDIA conversation API](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/docs/conversation-api.md) · [NVIDIA's BEAM evaluator](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5/conversation/beam_benchmark)

## RQ3 · Does the same memory mechanism improve recall from software-engineering histories?

Use open-ended questions over recorded, eligible software-engineering trajectories from AMA-Bench. Measure evidence-backed answers about earlier engineering decisions, observations and state changes. Questions within a trajectory share a memory. Historical messages and tool observations are data, and the experiment performs no recorded action or patch execution. The resulting estimate concerns recall and reasoning over engineering history. [AMA-Bench](https://proceedings.mlr.press/v306/zhao26bs.html) · [Reference implementation](https://github.com/AMA-Bench/AMA-Bench)

## RQ4 · Does the text-to-SQL effect persist in Spanish and Turkish?

Run the SQL comparison on MultiSpider Spanish and TURSpider Turkish. Estimate separate effects for the two releases. Where a Spanish or Turkish item has a verified English counterpart with the same intended query and database, estimate the change in the ontology effect on those paired items. Both releases descend from Spider, so shared databases and questions induce dependence. [MultiSpider](https://ojs.aaai.org/index.php/AAAI/article/view/26499) · [TURSpider](https://doi.org/10.1109/ACCESS.2024.3498841) · [Spider](https://aclanthology.org/D18-1425/)

## RQ5 · What does the ontology cost, and where does it introduce errors?

Separate initial build time, API usage and semantic coverage from per-question accuracy, latency, tool calls and usage. Test generated relationship claims against the database where the schema or row evidence defines a checkable criterion. For memory, trace answered claims to source turns. Inspect paired successes and regressions with the same coding rubric across arms. Report relevant trade-offs at explicit query volumes.

## RQ6 · Does a traversable graph help an agent decide when it has enough evidence?

Compare agent-directed traversal of the frozen NVIDIA graph with iterative passage-vector retrieval on the same 200 BEAM questions. Give both arms the same Terra profile through Codex, identical initial candidates and access to original source passages through the local tools. Let each agent choose when to stop. Evaluate the answer, verified evidence at the stop and search effort. The 40 questions for the blinded source audit were selected before answer generation under the registered history and ability rule. [Frozen design](agentic-beam-protocol.md) · [Decision profile](agentic-beam-decision-amendment.json) · [Stopping and scoring rules](agentic-beam-stop-audit.md)

## Scope of comparisons

The English SQL, conversation and engineering tasks measure three different uses of the library. They each have a separate accuracy measure and sampling unit. The Spanish and Turkish experiments extend the SQL task and add a cross-language comparison where verified alignment makes it possible. NVIDIA's first-place claims at release refer to BEAVER and BIRD-Interact, which use different task and scoring settings. Cognee's BEAM report also reports a different evaluation configuration. Published scores will be used as contextual evidence, with split, model and evaluator attached to each number. [NVIDIA v1.3.0](https://github.com/NVIDIA/auto-ontology/releases/tag/v1.3.0) · [BIRD-Interact](https://arxiv.org/abs/2510.05318) · [Cognee BEAM report](https://github.com/topoteretes/cognee/blob/main/cognee/eval_framework/beam/REPORT.md)
