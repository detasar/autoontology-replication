# Frozen memory evidence

## Trace the newer source checks

To reproduce the fixed-reader route census, bind both answer ledgers and the graph snapshot to the digests in the census. For each accepted answer, join the selected packet IDs to the graph within the same history. Count the presence of a node citation, a link citation alone, or neither. At zero widening, a passage without a node citation reaches this fixed reader through the vector fill. The count repeats a passage for each question in which the reader saw it. The published files supply the counts and selected coordinates. Exact reaggregation uses the protected original answer ledgers and frozen graphs. [Fixed-reader source census](../results/structure/beam-fixed-reader-source-routes.json) · [Three worked cases](../results/structure/beam-case-witness-citations.json)

The SQL reference audit can be reproduced from the pinned public input releases. It compares the shape of the authors' outputs and one explicit whitespace perturbation. [Reference replay description](../research/sql-metric-diagnostics.md)

For the Card Games renderer check, use a read-only copy of each study catalog at the pinned NVIDIA commit. Load the `cards` and `foreign_data` table IDs with `fetch_tables_by_ids`. Pass the tables in each order to `_join_lines`, with a fresh `ToolContext` and a database name of `card_games`. Use `_table_block` with an empty set of matches and `seen_before=False` to see the column references. To test the counterfactual, omit the `cards.multiverseId` to `foreign_data.id` row only from the in-memory read of `_SEMANTIC_TABLE_EDGES` and rerun `_join_lines`. The catalog and other lookups stay intact. [Expected routes, flags and keys](../results/structure/bird-card-join-presentation.json) · [Interpretation and native source links](../research/native-workflow-audit.md#a-default-join-can-connect-the-wrong-rows)

Reproduce the single-anchor census from the exact agentic BEAM snapshot. For radius zero, count the unique source IDs cited by each node. For each additional step, union the previous reachable sources with the incident link citations and the previous sources reachable from its neighboring nodes. Count links in either direction and keep all relation labels. For full link traversal, union the sources in each connected component. For the source-lookup row, also move between components if an already available passage is cited by a node in another component. Compute source shares within each history and summarize them across all starting nodes. The shipped plot reads the checked census. [Full counts and definitions](../results/structure/agentic-beam-single-anchor-reach.json) · [Plot renderer](render-beam-single-anchor.py)

For the Spanish default-role replay, load the published Spanish dev SQL and the paired, immutable school and tennis sources. Match direct column equalities after resolving both table aliases within the same SQL scope. For any equality that uses a nondefault role in the recorded catalog, replace that source column once with the default from its source-table and target-attribute group. Verify that parsing and rendering the unchanged SQL reproduces its result. Compare the edited query on the same database using the registered unordered result-set scorer. The output records the author row position and both queries' hashes. [Catalog flags, exact role substitutions and outputs](../results/structure/multispider-default-role-replay.json)

For the AMA response check, use the pinned native extractor and a local in-memory HTTP fixture. Have the fixture return empty node and edge lists as valid JSON, in the ordinary reply content, as tool arguments alone and in both places. The registered local adapter requests a JSON schema and allows one attempt with no fallback model. The fixture verifies the runtime boundary without needing the original reply's contents. Use the paired intake and timing records to connect the finish metadata to the failed history. [Fixture outcomes, versions and receipt hashes](../results/structure/ama-extraction-reply-format.json)

## Original freeze and score checks

Added 27 November 2026 as post-generation analysis. This does not alter the
registered instrument, cohort, models, judgments, or primary denominators.
No dependencies are added. Commands run locally, without inference or network.
Use a new output filename for each export; files are never replaced.

```sh
python -m analysis.memory_reports \
  --cohort /private/cohort \
  --phase-run /private/layout/phase \
  --privacy-proof research/preflight/memory-source-validation.json \
  --output /private/new-public-memory-report.json

python analysis/measure-model-receipts.py \
  /private/layout/phase/build \
  /private/layout/phase/a-raw /private/layout/phase/a-ontology \
  /private/layout/phase/j-raw /private/layout/phase/j-ontology \
  --output /private/new-receipt-summary.json
```

`memory_reports` expects `cohort.json` in the cohort directory and `build/`,
`a-raw/`, `a-ontology/`, `j-raw/`, `j-ontology/`, and `paired.json` directly
inside `--phase-run`. Each stage supplies `manifest.json` and `events.jsonl`;
build and answer stages also supply native `accepted.json` markers. Judge
stages supply their original `outcomes.json`. This command intentionally rejects
changed generation snapshots and stale original outcomes rather than guessing
which later named outcome export to use. Copy a complete frozen layout locally
before analysis; snapshot helpers briefly acquire each stage's writer lock.
Do not point the command at an executing run.

All assigned histories must have successful builds. All assigned atomic judgment
jobs must be terminal, with no active writer or unresolved judgment start. A frozen
answer start without a terminal event counts as attempted and unmet generation,
reported explicitly in `generation_unknown_unresolved`; it contributes no latency
or retrieval observation. Missing answers, terminal generation failures, and terminal judgment failures are allowed
and produce a truthful `PARTIAL` report. No transcript, query, or gold projection
is opened. Private journals are read locally, but exported fields use typed numeric
and official label allowlists: no answer, prompt, rubric, graph content, error message, provider ID,
SQL, or absolute path is copied. Invalid evidence gives only a fixed error code.
Per-history rows retain the validated neutral official scope IDs (`beam-####` or
`ama-####`). Per-ability rows retain exact official labels: BEAM accepts only the
ten constants in `aobench.memory_data.ABILITIES` (`abstention`,
`contradiction_resolution`, `event_ordering`, `information_extraction`,
`instruction_following`, `knowledge_update`, `multi_session_reasoning`,
`preference_following`, `summarization`, `temporal_reasoning`); AMA accepts only
release codes `A`, `B`, `C`, `D`, without invented names. Arbitrary strings are
rejected before export. Source content stays private; item records are not exported.

The report validates cohort/operation/arm lineage, identical query and atom
assignment, accepted build identity, scored prediction hashes, rubric receipt
arithmetic, and the entire existing paired report against `aobench.compare`.
Judge manifests must pin BEAM evaluator `871bb9244ae8efc57a950721e4496dbb4c3adbb5`
with null `reference_sha256`, or AMA authors `ddfd319e0be33424288c13806f1eafc63e625b59`
with a lowercase 64-hex SHA-256 of `utils/evaluation_metrics.py` recorded by the
runner. Both arms must have identical reference revision and digest, in addition
to identical judge models and atom assignments. Analysis validates the recorded
provenance without opening scoring source or changing the fixed outcome format.
Snapshot hashes are checked again before returning. Inputs must remain frozen;
this is not a concurrent live-monitoring tool.

Build totals and neutral history rows give physical packet turns, nodes, edges,
and counts for `conversation`, `conversation_semantic`, and `1hop_pathes`.
Successful retrieval reports context-character p50 and nearest-rank p95 and an
explicit denominator. Graph-selected and graph-only rates count questions with
at least one selected original turn of that type. Only ontology calls with zero
graph hits count as true graph-empty vector fallback. Raw-arm fallback is null.
Failures and missing calls never enter retrieval or latency distributions as zeros.
Both arms have the same reader and 16,000-character ceiling; their available
context lengths and contents can differ because graph retrieval is the treatment.
Query seconds cover the whole successful answer operation, including retrieval
and reading, rather than isolating search latency.

Scores are question weighted, with both assigned-zero and observed means and
counts overall, per history, and per official ability label. BEAM atomic credit counts
come from actual terminal `grade` fields (0, 0.5, 1), separately from missing and
failed atomic statuses. They are not substituted for question-weighted means.
AMA atomic credit must be binary (0 or 1); half credit is accepted only for BEAM.
AMA supplementary lexical F1 appears only when observed in scored outcomes;
it uses the frozen runner's supplementary tokenizer, not an assumed official F1.
Attempted counts are distinct assigned jobs, including terminal failures and
unresolved answer starts; retries
are reconciled by the journal helper. Atom `missing_generation` statuses are
skipped grading jobs, not successful paid judge calls.

The privacy proof is the study JSON keyed by `beam`/`ama`, containing
`manifest_sha256`, `assigned_questions`, `history_count`, and positive
`quarantined_fields_by_history` counts. Its manifest must equal the supplied
cohort digest. Both the proof file hash and bound manifest hash are exported.
For BEAM, exactly the proof's scope keys are excluded from **both** arms for the
predeclared secondary no-whole-quarantine comparison. The original cluster
bootstrap and leave-one-cluster-out algorithm is reused, including assigned-zero
missing scores. This is a different sampled-population estimand. The primary
estimate is untouched. Subset `PARTIAL`/`COMPLETE` status is recomputed from its
own coverage, clearing only the inherited summary status for this comparison.
Thus it can be complete when the primary is partial solely because excluded
histories have missing judgments. Before opening journals or testing whether the
exclusions are nonempty, the actual 20-history/400-question route requires exactly
`beam-0001`, `beam-0002`, `beam-0003`, and `beam-0019` and 20 distinct assigned
questions per history. Empty, missing or substituted exclusions fail. Tiny synthetic
cohorts retain their generic proof rules. When cohort `mask_counts` are present,
the proof must match them and the per-history quarantine counts must sum to the
original `quarantined_fields` count (absent means zero). AMA with no quarantined scopes
has no such secondary estimate.

The receipt command preserves historical `model_usage` and model counters and
adds a separate `judge_usage`. It reconciles each local call ID to its last
terminal receipt, avoiding double counting a start and terminal receipt. A start
without a terminal receipt remains unresolved. Public unresolved call identifiers
are neutral ordinal aliases (`call_000001`), never the recorded local or provider
IDs. Rows lacking a local call ID are counted individually because reconciliation
cannot be inferred. `metered_calls` requires at least one recorded nonnegative
provider token counter. Cost estimation additionally requires recorded input and
output tokens and a model in the existing dated rates table. Missing usage and
unpriced calls retain unknown costs, separately from zero-token metered calls.
Only observed token fields are emitted; absent cache detail is not invented as
zero usage. An estimate with unknown cache detail applies standard input pricing
without a cache discount and counts that limitation explicitly. Estimates exclude
unreported cache writes; final billing remains unknown. Receipt stdout remains
available when `--output` is omitted; file output is create-only.
`stage_available`, `receipts_available`, and `item_events_available` explicitly
record local evidence availability. Missing receipt files produce null judge usage,
model usage, receipt counts and receipt timing, never verified zero calls. Missing
item journals likewise produce null item counts and timing. An existing empty
receipt file proves zero recorded events; an observed stage with no judge calls
can therefore express zero judge requests. A grade alone cannot prove usage.

Focused synthetic regressions live in `tests/test_memory_reports.py`. The connector
runs the brief's full acceptance suite after implementation; no live benchmark
data or model calls are needed for these tests.

BEAM transport recovery companion (27 November 2026)

`analysis.beam_recovery` is separate post-generation recovery tooling. It changes
no frozen `aobench` code, rubric, model, parser, generation, cohort or denominator.
Implementation and its tests require no provider access. The commands below are
operator instructions, not authorization to execute paid work. The current
exhausted account must remain unused until a later explicit live authorization.

First prepare a deterministic **offline** plan from an explicit frozen phase and
cohort. It reads only the query/gold projections and existing answer/judge snapshots;
it does not read transcripts, build graphs or call a model. Both judge journals
must contain every assigned atom and be terminal. Unresolved original answer
starts remain unmet generation. Only terminal judge `transport_error` rows with
successful, nonempty frozen answers enter the recovery queue. Successful snapped
grades, missing-generation markers, other failures and absent/unresolved answers
are preserved. Atomic assignments come from the frozen rubric. Queue order follows
cohort/rubric order, alternating raw and ontology while both have candidates; it
never ranks grades. Plan files are private and contain neutral atom identities and
hashes, but no answer, prompt, reference or provider exception text. Stdout contains
only aggregate counts and hashes. All exports are create-only.

```sh
python -m analysis.beam_recovery plan \
  --cohort /private/cohort --phase-run /private/original-phase \
  --output /private/recovery-plan.json
```

For the historical 400-question / 1,937-candidate reproduction, use detached
frozen `aobench` revision **119a38820331f92bf2f212f788a53c9febec45b2**
(`119a388`), with this checkout's companion script. Do not run the module from
the current repository root: that can select current `aobench` instead of the
historical instrument, causing the intended instrument-hash rejection. Given an
existing clean detached checkout at `/private/frozen-119a388`, the exact offline
invocation is below (substitute the local private paths). It neither sends a
request nor builds a client. The historical reproduction is a separate coordinator
check; the companion's synthetic fixtures use their executing code hash.

```sh
frozen_source=/private/frozen-119a388
companion_checkout=/private/current-recovery-checkout
frozen_python=/private/upstream-conversation/.venv/bin/python
# Check exact frozen revision and imported package from outside both checkouts.
test "$(git -C "$frozen_source" rev-parse HEAD)" = 119a38820331f92bf2f212f788a53c9febec45b2
cd /private/tmp
PYTHONPATH="$frozen_source" "$frozen_python" -c \
  'import aobench, pathlib, sys; assert pathlib.Path(aobench.__file__).resolve().parent == pathlib.Path(sys.argv[1]).resolve()/"aobench"' \
  "$frozen_source"
PYTHONPATH="$frozen_source" "$frozen_python" "$companion_checkout/analysis/beam_recovery.py" plan \
  --cohort /private/cohort --phase-run /private/original-phase \
  --output /private/new-historical-recovery-plan.json
```

Record the printed `plan_sha256`. Execution always recomputes the complete plan,
validates its file digest and requires the exact supplied digest. Both answer and
judge snapshot hashes, cohort digest, arm/atom identity, fixed BEAM model, evaluator
revision and original receipt-file digests are bound. Answer and judge instrument
hashes must equal `aobench.memory.code_hash()` of the executing frozen source;
equal foreign hashes are rejected. Both arms must share the complete canonical
answer manifest (including recorded build snapshot, reader, scopes and configuration)
except arm, and the same judge configuration except arm and linked answer snapshot.
Before any plan, child or assembly write, resolved output paths must be disjoint
from the phase and cohort, and from plan/recovery inputs where applicable. Ancestors,
descendants and symlink aliases are rejected; independent siblings are permitted.
Inputs must stay frozen.
Snapshot validation briefly uses the standard exclusive snapshot lock; originals
are never opened as writable Journals or resumed. Never pass `--retry-failed` to
an original journal.

Every re-entry reconciles the entire durable child attempt history and private
receipt ledger while holding the child `Journal` writer lock, before constructing
a judge client or selecting payable work. Assembly uses the same reconciliation.
Orphan receipts, missing claims, lost complete event lines, duplicate identities,
and missing success/refusal pairs cause evidence refusal. A new or genuinely
unsent child can have no receipt file. A latest crash-held claim can have no
receipt, one correlated start, or a correlated start/terminal pair; it stays held.
Consistent unknown terminals (including successful transport followed by parse
failure) also stay held while explicit resume may process untouched candidates.
For a terminal transport error or deadline claiming a native request, the call
count must be exactly one and the atom-bound receipt ID must match a complete
`started`/`unknown_cost` pair. A missing terminal receipt or a conflicting `ok`
receipt refuses resume before client creation. A terminal parse error with a
native receipt requires the complete `started`/`ok` pair, since native transport
records success before parsing. Pre-send failures without receipts remain held.
This does not turn an uncertain attempt into a safe retry. Loss of an entire
attempt from both ledgers cannot be detected without an independent registry;
no additional registry is introduced. A terminal event lost after its durable
start and receipt pair is conservatively treated as a crash-held start.

Only after a **separate explicit authorization for live paid execution**, use the
`live` subcommand. A new independent child directory is mandatory; choose a private
path outside the original phase/cohort. `--resume` continues the ordered untouched
queue and explicitly known-unsent stops (`call_count=0`), retaining every accepted
grade. Sent/ambiguous starts, parse failures, deadlines and other failures remain
held and are never implicitly replayed. A concrete HTTP 429 with an allowlisted
quota/rate code stops both arms immediately. Only a structured child transport
refusal with `call_count=1` is eligible for `--resume --retry-refused`, after the
operator confirms restoration and separately authorizes live work. The prior
refusal remains in the journal; retry uses a durable `explicit_retry` start.
Older/unknown rows without that evidence remain held. There is no broad
`--retry-failed` switch. An interrupted writer may leave the normal
`.writer.lock`; preserve it and its evidence for manual adjudication rather than
removing it to force retries.

```sh
python -m analysis.beam_recovery live \
  --cohort /private/cohort --phase-run /private/original-phase \
  --plan /private/recovery-plan.json --plan-sha256 PRINTED_SHA256 \
  --output /private/new-recovery-child --max-calls 10 --interval 3 \
  --stop-file /private/STOP-BEAM --eval-root /private/pinned-eval
# For a later separately authorized clean continuation, repeat with --resume.
```

The request budget is required and bounded to 1..1000 per invocation. Spacing is
required and bounded to 1..3600 seconds. One synchronous request is in flight
across both arms; a conservative initial interval also spaces separate resume
invocations. Pacing checks the stop file before and after waiting and immediately
before sending. Create the stop file to stop before the next request. A synchronous
in-flight request cannot be cancelled by this file. The exact existing
`beam_reference`, `make_ask('beam', ..., workers=1)` (no SDK retries) and `grade_atom`
process the original blinded inputs. The judge factory/HTTP client is constructed
once per invocation before any atom claim, so initialization or missing credentials
cannot create a falsely sent atom start. A sequential receipt proxy follows the
active arm/atom. Stops known before claiming leave the atom untouched; a stop race
before ask records a known-unsent terminal outcome. No alternate model, rubric or grading thresholds exist.
Every parse, timeout, transport, quota/account, HTTP 429 or other local failure
stops before the next request. A durable child start precedes transport. Prior
successes and untouched queue entries remain local. Structured failure metadata
uses a fixed HTTP status/provider-code allowlist; exception messages, response
bodies and provider IDs are never printed or added to child item outcomes.
Recovery receipts remain private and include the associated arm and atom in
addition to existing native receipt metadata. Historical receipts did **not** link
call IDs to atoms; no linkage is inferred. Historical unknown-cost and started receipt
records have separate counts (not reconciled into unique calls), and missing
receipt evidence stays null. Unreported historical cost remains unknown, never zero.

After all planned candidates have accepted finite snapped grades, assemble
**offline** into another new independent directory:

```sh
python -m analysis.beam_recovery assemble \
  --cohort /private/cohort --phase-run /private/original-phase \
  --plan /private/recovery-plan.json --plan-sha256 PRINTED_SHA256 \
  --recovery /private/new-recovery-child --output /private/new-effective-tree
```

Assembly refuses incomplete/failed/ambiguous recovery before creating the output.
It requires a complete private child receipt ledger: every accepted grade must
match exactly one `kind=judge` started/ok pair on `gpt-5-2025-08-07`, with the same
strict arm/atom and local call ID, provider-success ID and token metadata from the
pinned emitter. Every successful response requires distinct nonempty provider ID
across local call IDs and all three native `input_tokens`, `output_tokens`, and
`total_tokens` keys, each null or a nonnegative integer (booleans are rejected).
An empty usage dictionary fails integrity; absent usage is not fabricated as zero.
The same check runs after each child outcome before another payable item.
Missing, truncated, orphaned, duplicate or wrong-model evidence
is refused. Superseded safe 429 refusals must match started/unknown-cost pairs;
provenance counts these separately as definite refusals with unknown-cost receipts,
without asserting zero cost. Local/provider IDs and token values are not exported.
Each effective `j-raw/` and `j-ontology/` retains the original manifest bytes and
original event bytes as a prefix, then appends an explicit retry start and successful
terminal grade for each recovered atom. Read-back uses `prediction_snapshot`.
`provenance.json` binds originals, plan, child journal, child receipt digest and
effective snapshots. Original receipts stay in their original directories; recovery
receipts stay with the child. No combined cost ledger is invented. This tree exports
only the effective judge journals and provenance, not copied build/answer data or
stale outcomes/paired reports. Preserve it privately; assembly interruption can
leave a partial directory, which must be retained and a new output path chosen.

`RECOVERY_COMPLETE` and `RECOVERY_ASSEMBLED` mean all **eligible recovery atoms**
were handled; they do not claim a fully rated cohort. `fully_rated` is explicit in
provenance. Missing generation and noneligible unresolved statuses remain visible.
Live aggregate counters distinguish total `planned` queue size, `accepted` grades,
`untouched`, `known_unsent`, and `held` with `held_statuses`. Held candidates remain
in the private child journal and the immutable plan, even when all other queue
entries have been posted successfully. They prevent assembly and completion;
accepted counts alone are not the total queue or cohort denominator.
Bounded exhaustion returns `PARTIAL`; failure/stop returns `STOPPED` (CLI exit 2).
Evidence refusal returns a fixed error (exit 1); completed exports return exit 0.

When **all effective atoms are terminal `ok`**, existing frozen outcome export can
be run without paid requests using the original manifest's exact worker setting
and original answer directory. The synthetic test exercises this native resume
path with a provider factory that raises if invoked. Missing-generation markers
are terminal `ok` with null grade and still produce truthful `PARTIAL` outcomes.
If any untouched terminal failure remains, the existing native resume refuses;
do not bypass that refusal with a retry flag or call the resulting data fully rated.

```sh
python -m aobench.memory judge --resume --workers ORIGINAL_WORKERS \
  --cohort /private/cohort --run /private/original-phase/a-raw \
  --output /private/new-effective-tree/j-raw --eval-root /private/pinned-eval
# Repeat for ontology, pointing --run at a-ontology and --output at j-ontology.
```

The manifest worker setting is deliberately unchanged for this offline export;
live recovery itself always uses one worker. Native resume validates pinned local
evaluator source even when there are no pending calls. It needs no key in that
case. Original outcomes, receipts and paired reports are never overwritten. Build
new paired analysis separately only after validating the effective outcomes.
`tests/test_beam_recovery.py` uses synthetic projections, fake ask transport and a
fake monotonic clock, including no-paid-call native outcome export. The connector
runs the acceptance suite once after edits and records actual exit codes; this
worker does not run real data or benchmark calls.
