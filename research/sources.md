# Source review

The public search on 26–27 November 2026 covered the exact NVIDIA project name and repository, release and deployment descriptions, primary benchmark papers, the NVIDIA evaluation repository, graph-based agent memory and GitHub forks sorted by stars. Searches included NVIDIA Developer, NVIDIA's GitHub repositories, GitHub compare history, arXiv and publisher proceedings. The source list is bounded by public discoverability on those dates.

The December 1 follow-up compared the published release, the study revision and the current library and evaluator branches. It used read-only input and catalog checks to see how recent SQL changes apply to the study. [Version and configuration review](upstream-version-review.md)

The December 2 follow-up adds the new official BEAM evaluator and NVIDIA's repeated 400-question turn-presentation experiment. It traces their score convention and identifies which reader and graph details carry across the reported comparisons. [December BEAM evidence](upstream-version-review.md#nvidias-december-beam-benchmark-and-turn-reading-trial)

## NVIDIA technical materials and evaluation claims

| Source | Evidence retained |
| --- | --- |
| [Auto Ontology README and source](https://github.com/NVIDIA/auto-ontology/tree/e83ea37c74408bf1babdc6a2f75a0abd9f85f7a7) | Automatic schema/catalog ingestion, semantic compilation and retrieval, read-only SQL agent and model role settings. The pinned revision adds transcript ingestion and graph retrieval. |
| [Architecture](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/docs/architecture.md), [connection guide](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/docs/connections.md), [deployment guide](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/DEPLOYMENT.md) | Native SQL workflow, connector boundaries, column profiling, LLM-generated terms and relations, compile-only reranking, pgvector catalog and configuration. |
| [MCP](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/docs/mcp.md), [API](https://github.com/NVIDIA/auto-ontology/tree/v1.3.0/docs/openapi), [conversation API](https://github.com/NVIDIA/auto-ontology/blob/v1.3.0/docs/conversation-api.md) | Product query surfaces and five-turn analytics follow-up rewriting. The study uses native Python retrieval and compilation to control experimental arms. |
| [Setup](https://github.com/NVIDIA/auto-ontology/tree/v1.3.0/skills/nvidia-ontology-setup), [management](https://github.com/NVIDIA/auto-ontology/tree/v1.3.0/skills/nvidia-ontology-management), [query](https://github.com/NVIDIA/auto-ontology/tree/v1.3.0/skills/nvidia-ontology-query) | The vendor's skills specify readiness checks, write operations and answer validation. Their skill evaluations measure agent following, a different outcome from these tasks. |
| [NVIDIA Agent Knowledge Foundation](https://developer.nvidia.com/topics/ai/agent-knowledge-foundation), [Apache Ossie](https://ossie.apache.org/) | NVIDIA positions the generated ontology as a starting point that experts can test and certify. Ossie provides a semantic-model exchange format and NVIDIA converter. |
| [Release v1.3.0](https://github.com/NVIDIA/auto-ontology/releases/tag/v1.3.0), [BEAVER](https://beaverbench.github.io/), [BIRD-Interact](https://bird-interact.github.io/) | NVIDIA reported top leaderboard positions at release, up to 20% higher BEAVER accuracy in a release comparison with Claude Opus 5.5, fourfold lower token consumption and 82% cache hits. These are time- and configuration-specific vendor results on other tasks. |
| [Auto Ontology Eval](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5), [BIRD fixture](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5/datasets/bird), [BEAM fixture](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5/conversation/beam_benchmark) | Official comparison harness. The baseline is a single prompt with schema. Optional SQL examples and anchors are treatment-only. The BEAM code stores Cognee reference results and describes conditions for making a direct comparison. |

NVIDIA’s 200-question ReAct report identified a scoring shortcut in that historical configuration. A missing prediction was replaced with a query returning one, which could earn credit on three named questions. The later fix removed the substitution for the schema-only policy. Our assigned BIRD comparison counts missing SQL as incorrect. [ReAct report](https://github.com/NVIDIA/auto-ontology-eval/pull/74) · [Schema-only fix](https://github.com/NVIDIA/auto-ontology-eval/pull/86)

The search found NVIDIA technical and evaluation publications but no separately indexed NVIDIA-authored scholarly paper devoted to Auto Ontology. The [task-grounded knowledge-engineering benchmark preprint](https://arxiv.org/abs/2611.27734) is adjacent work that mentions the repository.

## Fork and related repository review

The initial GitHub snapshot recorded 1,360 forks of the library and 42 of its evaluation repository. The follow-up compared the default branches of the ten most-starred library forks and five most-starred evaluation forks to immutable upstream main snapshots. All 15 were behind upstream, with zero fork-only commits. The library leader had 82 stars and the leading evaluator fork had two. Lower-star forks included Sophia Labs' Nidra, which describes a different graph storage design and reports functional tests. The ranked audit found no independently scored benchmark result on the inspected default branches. [Ranked fork audit](fork-audit.md) · [Nidra](https://github.com/sophia-labs/nidra)

[Cognee's published BEAM study](https://github.com/topoteretes/cognee/blob/main/cognee/eval_framework/beam/REPORT.md) reports 0.794 on one 100K conversation and 20 questions across four answer/judge runs under the configuration reproduced by NVIDIA's eval documentation. It uses hybrid graph/chunk retrieval, a GPT-5 reader and judge, and a prompt selected by the known ability. Our paired-reader design and broader sampled cohort are different. [NVIDIA's BEAM protocol and reference files](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5/conversation/beam_benchmark)

## Research literature

| Work | Relevance |
| --- | --- |
| [Maedche and Staab, Learning Ontologies for the Semantic Web](https://ceur-ws.org/Vol-40/maedche+staab.pdf) | Historical ontology-learning pipeline. Separates extraction and refinement tasks and provides context for evaluating both artifact quality and downstream utility. |
| [Grüninger and Fox, ontology design and evaluation](https://eil.mie.utoronto.ca/wp-content/uploads/enterprise-modelling/papers/gruninger-ijcai95.pdf) | Competency questions specify what an ontology needs to represent and can express formal entailment or consistency requirements. This study's benchmarks operationalize task utility for an agent using compiled artifacts. |
| [Guarino and Welty, OntoClean](https://doi.org/10.1145/503124.503150) | Intrinsic evaluation of subsumption decisions. The study's join audits measure empirical support over a source snapshot and give a separate perspective from formal subsumption. |
| [W3C Direct Mapping of Relational Data to RDF](https://www.w3.org/TR/rdb-direct-mapping/) | A deterministic mapping reference point for schema-derived structure. Learned names, definitions and joins require additional evidence. |
| [BIRD, NeurIPS 2023](https://arxiv.org/abs/2305.03111) and [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev) | Realistic single-turn executable SQL over multiple database domains, with database evidence and revised 2026 annotations. |
| [Jin et al., annotation error audit](https://www.vldb.org/pvldb/vol19/p931-jin.pdf) | Evidence that reference errors can distort small text-to-SQL differences. Motivates freezing the revised split and inspecting disagreement categories. |
| [BIRD-Interact](https://arxiv.org/abs/2510.05318) | Dynamic requests needing interaction. Its measured capability and leaderboard scores are separate from classic BIRD. |
| [Edge et al., GraphRAG](https://arxiv.org/abs/2404.16130) and [Rasmussen et al., Zep](https://arxiv.org/abs/2501.13956) | Structured evidence retrieval and temporal updates in graph-based language systems. Their approaches motivate same-reader graph and vector comparisons. |
| [LongMemEval, ICLR 2025](https://openreview.net/forum?id=pZiyCaVuti) and [LoCoMo, ACL 2024](https://aclanthology.org/2024.acl-long.747/) | Established alternatives for long-horizon conversational memory. BEAM was selected here for native NVIDIA support and access to the same published rubrics used in its eval tooling. |
| [BEAM, ICLR 2026](https://openreview.net/forum?id=y59hf5lrMn) | Long histories across ten memory skills with atomic rubrics. The small tier supports a practical, clustered comparison. |
| [AMA-Bench, ICML 2026](https://proceedings.mlr.press/v306/zhao26bs.html) and [SWE-bench, ICLR 2024](https://openreview.net/forum?id=VTF8yNQM66) | AMA supplies direct memory QA over software work. SWE-bench measures issue resolution with executable tests and would answer a separate research question. |
| [Spider, EMNLP 2018](https://aclanthology.org/D18-1425/), [MultiSpider, AAAI 2023](https://ojs.aaai.org/index.php/AAAI/article/view/26499), [TURSpider, IEEE Access 2024](https://doi.org/10.1109/ACCESS.2024.3498841) | Peer-reviewed Spanish and Turkish text-to-SQL sources. MultiSpider EN/ES have matching database and reference SQL. TURSpider also translates database identifiers. |
| [Zhong et al., Test Suite Accuracy](https://aclanthology.org/2020.emnlp-main.29/) | Shows why execution on one database instance can accept semantically non-equivalent SQL. Our declared multilingual EX metric is limited to a single instance per database. |

## Published benchmark settings for interpretation

Each result below retains the authors' own model, training and measurement setting. Our paired effects come from the experiment ledgers and the study's fixed models.

| Suite | Published result | Measurement setting |
| --- | --- | --- |
| BIRD SQLite Mini-Dev 1024 | 88.0% | Fixed-prompt GPT-6.1 Sol execution accuracy. [Revised dataset results](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/5b256b5a9c17478f06ed6912612e9a14d17065c8/README.md#baseline-results) |
| BEAM 100K | 0.7281, 0.7335, 0.7221 | NVIDIA's graph-enabled agent, twice per full 400-question arm, comparing turn presentation and named reading. Paper-metric mean, which uses Kendall tau-b for event ordering. [NVIDIA's reported trial](https://github.com/NVIDIA/auto-ontology/pull/828) |
| BEAM | 0.794 | Cognee's one-history, 20-question GPT-5 case, repeated four times. [Cognee study](https://github.com/topoteretes/cognee/blob/main/cognee/eval_framework/beam/REPORT.md) |
| AMA-Bench | 57.22% | The authors' AMA-Agent across their broader real-world evaluation. The software release has 36 trajectories and 432 questions in Table 9. [ICML paper](https://proceedings.mlr.press/v306/zhao26bs.html) |
| MultiSpider Spanish | 67.4% and 69.3% | Spanish structural exact match for multilingual RAT-SQL with XLM-R, before and after the authors' SAVE augmentation. [AAAI paper, Table 2](https://arxiv.org/pdf/2212.13492) |
| TURSpider | 57.25% and 58.22% | Turkish Dev execution accuracy for inference-only GPT-4 and fine-tuned TurkcellSQL. [Authors' pinned results](https://github.com/alibugra/TURSpider/blob/49bb962d60bac1718e33113fb8ca4a7824e53bb2/README.md#results) |

AMA's open-ended labels are A for recall, B for causal inference, C for state updating, and D for state abstraction. Their counts in the 24 eligible software histories here are 141, 51, 48, and 48. [AMA dataset card](https://huggingface.co/datasets/AMA-bench/AMA-bench) · [AMA eligibility record](preflight/ama-eligibility.json)
