# Run the agent-controlled BEAM comparison

This companion experiment gives two agents the same four initial passage candidates and lets each decide how to continue and when to stop. One can search or expand by similarity. The other can find graph anchors and follow native directed relationships to the source. The protocol fixes the 200 questions, model, evidence budget per tool response, blind grading and stop audit before any answer. The figure shows which tools differ. [Protocol](agentic-beam-protocol.md) · [Registered design](../media/figures/agentic-search-design.png)

## Qualified inputs

Use the [Python 3.12 environment](../DATA.md#software-environment) and the [pinned local EmbeddingGemma checkpoint](local-model-checkpoints.md). Set `AO_CODEX_CLI` to the bundled Codex executable and verify its version and executable digest against the recorded qualification. The decision client uses the existing ChatGPT login and requests GPT-6.1 Terra at low effort. Every decision is a fresh ephemeral turn. The model sees the question, current search state and action contract. The local controller alone runs the graph or vector tools. The provider does not expose a checkpoint digest for the decision model. [Route amendment and exact qualification](agentic-beam-decision-amendment.json) · [Client and receipt checks](../results/structure/agentic-beam-codex-qualification.json)

For an exact replay, use the protected, read-only export of the accepted 20-history graph and screened passages. The export has a manifest, a sealed question file and two files per history. The model-facing file contains original source packets, native node labels and descriptions, scoped vectors and active directed links. The separate map binds those entries to native IDs and source coordinates. Keep the reference answers and scoring criteria outside the retrieval input and journal. [Public export attestation](../results/structure/agentic-beam-route-witness.json) · [Source access](../DATA.md)

The export is derived from the verified catalog as follows.

1. Regenerate the original packet boundaries from the prescored screened projection with `aobench.memory_data.packets`. Match every packet against the stored turn content, role, session and timestamp. Match each stored passage and semantic node with exactly one embedding from its own conversation scope.
2. Preserve native node labels, descriptions and citations. Export active links in their stored direction, using the relation role such as `editing_planned_during` or `precedes`. Preserve edge citations independently of the endpoint citations. Exclude cached unrelated verdicts.
3. Convert the PostgreSQL half-vector representation to the exact binary16 values. Assign stable local IDs in packet order and sort nodes and links by their recorded IDs and relation. Seal the files against all registered scopes and question IDs. Record the data digests before qualification or scoring.

The historical build and both fixed-reader answer manifests agree on the registered EmbeddingGemma digest and 768-dimensional vectors. Those manifests record the coordinator’s model attestation. The navigation runtime checks the installed checkpoint directly and uses the same query prefix as the historical adapter. Each question starts with one query embedding and the same four retrieved candidates for both arms. The saved vectors were carried forward without re-embedding the source passages or graph nodes. [Checkpoint and local verification](local-model-checkpoints.md)

New queries in both arms use the local embedder. In the passage arm, the runtime ranks original passages by cosine similarity, and expansion reuses a stored passage vector. In the graph arm, `node_search` ranks the native node vectors, while `nodes_for_passage` looks up nodes that cite a known source and `links` follows a stored relationship. A node result already gives access to its cited passages. Those passages can reach the model before it follows a link. [Shared ranking and arm operations](../aobench/agentic_memory.py)

## Qualification before the registered run

Use a new private destination with resolved absolute paths. The fictional qualification contains no original BEAM text or reference answers. It exercises the same decision profile, local embedding transport and journal used in the full comparison.

```sh
"$AO_PYTHON" -B -m aobench.agentic_beam_codex qualify \
  --cli "$AO_CODEX_CLI" --output "$AGENTIC_BEAM_QUALIFICATION"
```

Verify the decision and embedding receipts with the command below before accepting the synthetic result. Then check the verified trace for evidence seeking outside the four common starting candidates, a source-supported answer on the path question and explicit insufficient-evidence responses on the unsupported question. A valid transport run and a successful scientific qualification are separate checks. Amend any needed model or prompt setting before the first real question, then seal the final setting for both arms.

## Run against the frozen graph

```sh
"$AO_PYTHON" -B -m aobench.agentic_beam_codex run \
  --selection research/agentic-beam-cohort.json \
  --selection-sha 335c7d401648c357c80e5aefd118c2e1ed19cbefa82ea88578fd8be9b2224600 \
  --snapshot "$AGENTIC_BEAM_PRIVATE_SNAPSHOT" \
  --snapshot-sha 9577238a7b50ae86e83b6bf77066d103a9688f3717e83211e5586531f6c9a82c \
  --cli "$AO_CODEX_CLI" \
  --output "$AGENTIC_BEAM_RUN"
```

Read coverage without printing benchmark text.

```sh
"$AO_PYTHON" -B -m aobench.agentic_beam inspect --output "$AGENTIC_BEAM_RUN"
```

The journal records original evidence delivered to the controller, the chosen tool calls, natural stop decisions and operational failures. Preserve it for blind assessment before exporting aggregate scores, effort and approved evidence paraphrases. Keep incomplete and unattempted cases distinguishable. The outcome includes a fixed-denominator quality comparison, natural completion and answer coverage, effort, and a separate source-based audit of the stops. [Scoring and stopping rules](agentic-beam-protocol.md)

Verify the completed journal before using any answer or score. For qualification, supply its output directory instead of the benchmark directory. Choose a fresh private ledger path outside the source journal directory.

```sh
"$AO_PYTHON" -B -m aobench.agentic_beam_evidence verify \
  --output "$AGENTIC_BEAM_RUN" --private-ledger "$AGENTIC_BEAM_PRIVATE_LEDGER"
```

The independent check binds the journal and receipt files by content and verifies all 400 scheduled outcomes before grading. It retains raw operational status and separately classifies a parse failure when the saved output proves it. The verifier can conservatively reject some genuine context overflow stops. On the fixed cohort the longest stored response is bounded at 6,847 characters before the model's action and event fields, with a 12,000-character limit on the combined event. Preserve any unreconcilable run as a single attempt and withhold the full paired score. No partial score determines acceptance. The ledger stays private. [Offline instrument verification](../results/structure/agentic-beam-instrument-witness.json) · [Bounded route review](../results/structure/agentic-beam-codex-qualification.json)

The completed run has 342 answers, 50 explicit insufficient-evidence replies and eight operational endings. The original controller retained each failed turn without an answer. Six records included reconnection notifications that the initial offline verifier could not replay. An independently reviewed verifier update reconciled the sealed journal without changing the collector, the journal, the model profile or the assigned scores. The failed episodes each retain a zero in the assigned contrast. [Execution receipt and verifier digests](../results/beam/agentic/execution-receipt.json)

## Grade the verified replies

Prepare the protected original projection, verified criterion map and fabricated controls from the fixed-reader BEAM assessment. The packet builder checks their recorded hashes against the study, retains the original grade scale and puts each real job for a given question in a different batch. Record the SHA-256 of the verified ledger outside the preparation directory.

```sh
umask 077
"$AO_PYTHON" -B analysis/agentic-beam-grades.py prepare \
  --verified-ledger "$AGENTIC_BEAM_PRIVATE_LEDGER" \
  --ledger-sha "$AGENTIC_BEAM_LEDGER_SHA" \
  --cohort "$AGENTIC_BEAM_ORIGINAL_PROJECTION" \
  --source-map "$AGENTIC_BEAM_VERIFIED_CONDITIONS" \
  --controls "$AGENTIC_BEAM_FABRICATED_CONTROLS" \
  --selection research/agentic-beam-cohort.json \
  --output "$AGENTIC_BEAM_BLINDED_GRADING"
```

Record the emitted manifest hash. Give each batch to a fresh GPT-6.1 Terra session at high effort on the existing subscription with the original grading instructions. Retain the dispatch and return record separately. The preparation and aggregation tools perform no inference. A blank or operationally failed terminal answer remains distinct from an explicit insufficiency reply. Keep interrupted or unattempted assignments outside the complete grading path and preserve their coverage. [Blind grading instructions](../results/beam/terra-full/judge-instructions.txt) · [Adjudication protocol](agentic-beam-stop-audit.md)

```sh
agentic_grade_attempt="$(mktemp -d "$AGENTIC_BEAM_PRIVATE_WORK/grade-result.XXXXXX")"
"$AO_PYTHON" -B analysis/agentic-beam-grades.py report \
  --prepared "$AGENTIC_BEAM_BLINDED_GRADING" \
  --manifest-sha "$AGENTIC_BEAM_GRADING_MANIFEST_SHA" \
  --returns "$AGENTIC_BEAM_PRIVATE_RETURNS" \
  --output "$agentic_grade_attempt/aggregate.json" \
  --private-case-ledger "$agentic_grade_attempt/case-ledger.json"
```

Publish the aggregate only after an exit code of zero, verification of both outputs and an independent check binding the grading dispatches and returns to the prepared manifest. Review the aggregate for public-only content and keep the case ledger private. A failed optional case-ledger write can leave the aggregate file in its private attempt directory. Disqualify that attempt in full and use a fresh private directory for any retry. The independent GPT-6.2 Astra review accepted this procedure against the exact tool bytes. [Offline tool review and test evidence](../results/structure/agentic-beam-instrument-witness.json)

## Fictional controls

The proposed local GPT-OSS 20B route did not complete the known-answer fictional control. We recorded the new decision profile before any real episode. Terra first completed the same control with constant fixture vectors in 32 turns. With the installed decision client and real local embeddings, the second qualification verified 33 decisions and four terminal episodes. Both arms opened the required passages and cited the decisive source. The graph arm followed two links and the vector arm went beyond its first ranking page. Both abstained on the unsupported question. [Original Terra feasibility test](../results/structure/agentic-beam-terra-qualification.json) · [Accepted end-to-end qualification](../results/structure/agentic-beam-codex-qualification.json)

## Check which links support reach

Use the same frozen export to repeat the offline calculation from every stored node. The audit opens the pinned source files read-only, masks one exact relationship label at a time and counts reachable citation IDs with and without shared-source lookup. It needs no model. The checked-in report keeps the original graph's per-history denominator for every mask. Its independent set walk checks 1,260 combinations of anchor, mask and allowed operation. [Stored report](../results/structure/agentic-beam-relation-paths.json) · [Reducer](../analysis/beam_relation_reach.py)

```sh
"$AO_PYTHON" -B -m analysis.beam_relation_reach \
  --snapshot "$AGENTIC_BEAM_SNAPSHOT" \
  --output "$AGENTIC_BEAM_PRIVATE_WORK/relation-reach.json"
cmp "$AGENTIC_BEAM_PRIVATE_WORK/relation-reach.json" \
  results/structure/agentic-beam-relation-paths.json
```

## Prepare the blind stop audit

The source audit draws 80 trace packets from the 40 preselected question pairs. Use a fresh parent owned by the operator with access restricted to that owner. The tool verifies the sealed journal and ledger again, then extracts exact original pages from recorded inputs with successful inference receipts. Each packet has an opaque ID and omits the reply and retrieval mode. [Stop audit and reference evidence rules](agentic-beam-stop-audit.md)

```sh
agentic_stop_root="$(mktemp -d "$AGENTIC_BEAM_PRIVATE_WORK/stop-audit.XXXXXX")"
"$AO_PYTHON" -B -m analysis.agentic_beam_stop_packets \
  --run "$AGENTIC_BEAM_RUN" \
  --cohort "$AGENTIC_BEAM_ORIGINAL_PROJECTION" \
  --source-map "$AGENTIC_BEAM_VERIFIED_CONDITIONS" \
  --verified-ledger "$AGENTIC_BEAM_PRIVATE_LEDGER" \
  --ledger-sha "$AGENTIC_BEAM_LEDGER_SHA" \
  --output "$agentic_stop_root/packets"
```

Record the manifest SHA-256 from a successful invocation. Give reviewers individual opaque packets with the source-only prompt and keep the unblinding manifest private. That manifest identifies the original passages, the actual decision positions and ending statuses. If input or output verification fails, retain the attempt privately and use a fresh parent for a retry. [Source-only reviewer prompt](agentic-beam-stop-review.prompt.md) · [Consolidation and paired interpretation](agentic-beam-stop-interpretation.prompt.md) · [Independent implementation verification](../results/structure/agentic-beam-instrument-witness.json)

## Measure search effort

The offline effort report verifies the journal against the original assignment and the accepted private ledger. It counts decision requests, tool attempts and original pages that appeared in a confirmed model input. The report keeps the assigned cohort and the pairs where both agents stopped voluntarily visible. It retains full count distributions, paired intervals and the availability of token and timing fields. These timings cover recorded decision wrapper attempts. [Effort and stopping outcomes](agentic-beam-protocol.md#outcome-stopping-and-effort)

```sh
"$AO_PYTHON" -B -m analysis.agentic_beam_effort \
  --run "$AGENTIC_BEAM_RUN" \
  --verified-ledger "$AGENTIC_BEAM_PRIVATE_LEDGER" \
  --ledger-sha "$AGENTIC_BEAM_LEDGER_SHA" \
  --output "$AGENTIC_BEAM_EFFORT_REPORT"
```

Read the observed search distributions alongside the blinded answer grades and source audit. A short trajectory can represent an efficient search or a premature stop. The registered score margin and tool comparison together govern the efficiency claim. [Offline instrument verification](../results/structure/agentic-beam-instrument-witness.json)
