# Registered local extension

This extension evaluates three additional benchmark cohorts after the completed BIRD and BEAM comparisons. It uses the published benchmarks' questions and the same treatment definition within each paired comparison. The local pilot qualified the workflow on five SQL pairs and twelve software-memory pairs. Its scores do not enter the full-cohort estimates. [Verified pilot and setup](codex-replication.md)

| Benchmark | Primary assignment | Shared comparison | Primary score |
|---|---|---|---|
| AMA-Bench software memory | 24 eligible histories · 288 questions | A fixed reader with vector retrieval or graph-assisted retrieval, built from the same original history | Binary agreement with the benchmark reference response |
| MultiSpider Spanish Dev | 1,034 Spanish questions · 156 paired English diagnostics | The same NVIDIA SQL agent using a raw or a compiled copy of the same catalog | Assigned execution accuracy on usable references |
| TURSpider Dev | 1,034 Turkish questions | The same NVIDIA SQL agent using a raw or a compiled copy of the same catalog | Assigned execution accuracy on usable references |

AMA's broader software release contains 36 histories and 432 questions. The screening record freezes the 24 eligible histories. Native memory extraction groups the 7,658 input packets into 569 windows over those histories. The same local GPT-OSS model constructs the graph and answers both conditions. A separate fixed Gemma model grades both arms on the preserved reference responses without arm labels. The four reference categories are recall, causal inference, state updating and state abstraction. Secondary results include Unicode-token lexical F1 and category estimates. [AMA-Bench paper](https://proceedings.mlr.press/v306/zhao26bs.html) · [Eligibility](preflight/ama-eligibility.json) · [Independent scoring check](ama-score-audit.md)

Both SQL benchmarks have 20 source databases. The raw agent sees the physical catalog. The comparison agent also receives native NVIDIA semantic compilation on a clone. A fixed local Qwen-family checkpoint runs compilation and generation in both benchmarks, with its registered no-thinking mode. Each question allows ten tool dispatches and four counted SQL executions. Offline evaluation uses a 30-second SQLite query deadline and a 100,000-row bound. The 156 English anchors in MultiSpider share the same database and reference SQL as their corresponding Spanish questions. TURSpider also localizes physical table and column names. In the concert examples, `singer` and `SINGER` both resolved. The Turkish spelling `şarkıcı` resolved, while `ŞARKICI` and `sarkici` returned a table error in the same read-only name check. Matched English and Spanish anchors support a within-source language diagnostic. Cross-dataset contrasts also reflect differences in schemas and translations. [MultiSpider paper](https://ojs.aaai.org/index.php/AAAI/article/view/26499) · [TURSpider paper](https://doi.org/10.1109/ACCESS.2024.3498841) · [Input figure](../media/figures/sql-language-context.png) · [Verified SQLite probes](../results/structure/sql-language-inputs.json)

The primary SQL score compares unordered SQLite result sets. Keep the author metrics alongside it. MultiSpider scores structural SQL match using the authors' evaluator, and TURSpider uses the authors' ordered, normalized execution check. The Spanish run includes the full enrolled split and preserves the two source references flagged in the execution preflight. Report assigned, accepted-generation and evaluable denominators, including the reason for each excluded reference. The paired estimates resample histories for AMA and databases for SQL, with 10,000 draws. [Interpretation and case selection](full-cohort-explanation-protocol.md)

## Pinned local roles

| Role | Local alias | SHA-256 |
|---|---|---|
| Embedding | `embeddinggemma:latest` | `85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1` |
| SQL compilation and generation | `aobench-qwen38:local-pilot` | `e659f6ae5a1027f672bdf549b00260aad68c44863192a4a10aea1542e2c52a1b` |
| Graph construction and memory answers | `aobench-gpt-oss:local-pilot` | `107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68` |
| Memory scoring | `aobench-gemma4:local-pilot` | `16e2290d9f56e7b93a279340bb2b1ed94888d5a1217b2fd2c5448041ab26bc44` |

The local route verifies each model's installed digest against its registration and confines inference to the loopback server. The full run uses one worker per arm and executes AMA, MultiSpider and TURSpider in that order. The independent instrument review used a separate GPT-6.2 Astra session through the existing Codex subscription. [Source acquisition](../DATA.md) · [Local runtime details](../OPERATIONS.md)

The profiles were selected on output feasibility before full-cohort scoring. In two early pilot attempts, GPT-OSS reached the native SQL tools but ended the same raw-catalog episode without submitting a query. Qwen3.8 27B with thinking disabled submitted correct queries on four fictional SQL controls and completed native compilation. At the pilot's 120-second deadline, the same Qwen setting timed out on both fictional memory extractions. GPT-OSS 20B produced two graphs and all four nonempty memory answers on the fictional controls. Gemma 4 12B returned a valid binary verdict for each of those answers. The subsequent single-prompt pilot verified the selected roles on the registered public-data items. These small checks establish whether each model could complete its assigned task under the tested setup. The paired estimates use the same model in both arms of each benchmark. [Verified pilot](pilot-verified-public-summary.json) · [Binary scoring check](ama-score-audit.md)

## Operational restart

An initial launcher stopped before inference because it supplied the recorded embedding fingerprint in the wrong flag format. The corrected launch used the same model and inputs, then hit repeated 120-second local chat response failures during AMA graph construction. No answering or grading began. After independent testing of the transport, a fresh attempt increased the chat response-read timeout to 900 seconds and used newly created catalogs. The original registrations and failed-attempt ledgers remain separate. The verified one-prompt pilot used the earlier transport deadline. The new attempt uses the same cohort files, model profiles, prompts, worker counts and scoring definitions.

## AMA build yield and the conditional comparison

The full attempt built and verified 23 of the 24 registered software histories. The remaining history, `ama-0172`, produced a terminal exception during construction. The same history failed on one explicit retry with the original settings. Both attempts indexed all 216 source packets. In the retry, the model returned successfully on the first of 18 extraction windows. The builder stopped before writing a graph. A read-only comparison verified identical fingerprints for all 23 accepted graphs before and after the retry. [Structure census and failure record](../results/structure/ama-accepted-graphs.json)

The retry's only model reply arrived in 27.1 seconds with a tool-call finish status. The same status appears once among 3,471 successful model replies in the original build. That receipt follows the same seven intake batches and falls within the failed history's interval reconstructed from serial timings. The local adapter asked for a JSON-schema response. In a fixture using its single-attempt setting, the native extractor accepted the same valid JSON in the normal response content and failed when the JSON appeared only in tool arguments. A reply containing both forms parsed successfully under the same tool-call finish status. The saved metadata leaves the exact historical payload and parse error unresolved. [Original and retry receipt bindings, and offline response replay](../results/structure/ama-extraction-reply-format.json)

The pre-answer amendment fixes the paired comparison at every question from the 23 accepted histories, for 276 of 288 enrolled questions. Both arms share the original source and validated build, model, context budget and grader. The original manifest keeps the 12 unavailable assignments. The paired estimate uses 276 as its denominator and resamples histories. If all 276 binary pairs are graded and the net number of additional correct answers is `D`, the 288-question result is bounded by `(D - 12)/288` and `(D + 12)/288`. Further unavailable grades widen the bounds using each arm's missing score count. Removing the independently specified pilot-overlap history leaves 264 questions in 22 histories. [Frozen amendment and exact assignment](ama-successful-build-continuation.json)

### Replay with the original graph artifacts

Keep a copy of the baseline instrument for graph construction and both SQL benchmarks. Apply the reviewed continuation patch in a separate checkout before running the two AMA answer commands. The baseline instrument hash is `7a36f467825649ec63f0d7b29e6e5ca22dfbf81df40d18c302b0521f85df2cbb`. The patched copy has hash `b7f8b25800a19aff1bccf23d5e21b1e675b01fb27ba5b3aa40f83d8ff1b6572d`. We verified both hashes and ran the continuation tests in a clean copy after applying the patch. [Reviewed continuation patch](ama-conditional-answer.patch)

```sh
patch -p1 < research/ama-conditional-answer.patch
python -m unittest discover -s tests -p test_memory_continuation.py
```

Run the existing AMA answer commands against the original cohort and frozen build, adding `--continuation-manifest FILE` to both arms. The dispatch validates the parent artifacts and applies the same accepted-history rule to both arms. Freeze both answer journals before opening the gold projection for scoring. The original judge retains all 288 assignments and issues no model call for the 12 absent answers. The operational export counts unavailable grades as zero. Compute observed ties from jointly graded pairs and report the conditional score and bounds alongside the coverage.

### Outcome of the conditional continuation

After a database outage affected the first partial answer attempt, both arms were restarted from their first question under the same frozen model profile and graph fingerprints. The verified pair contains 276 terminal questions per arm. The registered local judge ended incomplete after repeated timeouts. A separate, fully blinded subscription-backed Terra pass completed before the SQL phase was started. It evaluates the frozen answers under the same binary criterion and leaves the registered judge status visible. [Coverage](../results/ama/answer-coverage.json) · [Scoring decisions](ama-score-audit.md) · [Complete secondary result](../results/ama/terra-conditional.json)

The supplied manifest binds the exact study artifacts by hash. For a fresh build that leaves histories unavailable, use the same rule and make a new manifest from that run's terminal ledger and verified graph fingerprints before producing any answers. A full build can use the original complete-build command. [Manifest fields and recorded bindings](ama-successful-build-continuation.json)

## Rebuilding the same source history

One software history occurs in both the verified pilot and the full assignment. An independent read-only audit found exact equality of the 205 indexed source packets, including their labels and order. The two runs requested the same local model profile and used identical extraction windows, known-node cap and worker count. The model manifest specifies a seed and temperature zero. The two completed builds used different catalog scopes and different client read deadlines. The pilot contained 15 nodes and 24 active relationships. The full run contained seven nodes and 14 active relationships. Their normalized node names had no exact matches. Exact name comparison leaves semantic overlap open. This observation establishes that the stored artifacts differ and does not isolate the influence of scope, runtime and model execution.

Both answer arms use the same accepted full-run artifacts. The original pilot predictions stay outside the primary scores. The prespecified exclusion removes the 12 questions from the shared source history in both arms. Applied to the 23 accepted histories, it leaves 264 questions from 22 histories. [Read-only two-build comparison](../results/structure/ama-pilot-full-graph-comparison.json) · [Linking graph structure to outcomes](ama-structural-outcome-sensitivity.md)

### Database continuity during the answer sequence

A PostgreSQL shutdown interrupted the first conditional answer sequence before the graph-assisted arm. The study kept that sequence as an operational record. After restoring the same catalog, a read-only check reproduced every accepted graph fingerprint. The replacement starts both answer arms from fresh output directories with the same questions, models and settings. Its answer gate verifies the catalog and its database process again before releasing either arm for grading.
