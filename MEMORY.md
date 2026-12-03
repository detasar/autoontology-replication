# BEAM and AMA memory instruments

This module implements the amended memory cohorts in `research/amendments.md`.
It does not acquire data, replay recorded actions, or run experiments implicitly.
Use the existing native Python environment and lock. PyArrow reads BEAM Parquet;
AMA reads the pinned original `test/open_end_qa_set.jsonl` directly;
PostgreSQL and the local EmbeddingGemma service are required only for live builds.
The offline tests require neither credentials nor services.

## Preparation and assignment

Keep source data and all run directories outside the public checkout. Supply the
immutable dataset revision **and** the independently verified file SHA-256.
Preparation refuses changed hashes, duplicate IDs, missing questions, malformed
rubrics and unexpected schemas. BEAM probing strings are bounded to 1 MB and
parsed with `ast.literal_eval`, never Python execution. The verified pinned BEAM
message schema adds `id` (integer), `index` and `question_type` (nullable strings)
to `role`, `content`, `time_anchor`. These three optional metadata keys are type
checked and discarded; unknown keys still fail. Chronology comes only from list
order. Only role, content and anchor supply source evidence, with list positions
retained as provenance; IDs and labels never enter prompts.

```sh
"$AO_PYTHON" -m aobench.memory prepare --dataset beam \
  --source "$AO_PRIVATE/beam-100k.parquet" --output "$AO_PRIVATE/beam-cohort" \
  --revision 3205395e897e7318c7b094ef4e6047b9b82dbb03 \
  --source-sha256 "$BEAM_FILE_SHA256"
"$AO_PYTHON" -m aobench.memory prepare --dataset ama \
  --source "$AO_PRIVATE/test/open_end_qa_set.jsonl" --output "$AO_PRIVATE/ama-cohort" \
  --revision a5777378066f53229a94557a7b192435cd027909 \
  --source-sha256 "$AMA_FILE_SHA256" --eligibility "$AO_PRIVATE/eligibility.json"
```

BEAM assigns all 20 complete histories and 400 questions, two per ability per
history. Public IDs are numeric-sorted `beam-NNNN:qNN`, with no ability in the ID
or answer artifact. AMA assigns all 12 QA for each of these 24 numeric-sorted
episodes: 141,145,146,148,151,152,157,158,159,160,161,162,163,164,165,167,168,169,
170,171,172,173,175,176 (288 QA). No duration subsampling occurs. Preparation projects SOFTWARE from the original
JSONL first, verifies 36 swebench episodes and 432 QA, then applies eligibility.
The provenance hash is of the complete original file, including other domains.
The reader bounds total input to 512 MiB, records to 32 MiB, and row count to
10,000; malformed, oversized or wrong-schema sources fail visibly.

The coordinator supplies the private eligibility manifest. Its interface is:

```json
{
  "revision": "a5777378066f53229a94557a7b192435cd027909",
  "source_sha256": "<verified file SHA-256>",
  "eligible_ids": [141,145,146,148,151,152,157,158,159,160,161,162,163,164,165,167,168,169,170,171,172,173,175,176],
  "excluded": [{"episode_id": 142, "category": "sensitive"}]
}
```

`excluded` must account for **all** 12 other source IDs exactly once; the example
contains one illustrative entry. Allowed categories are `sensitive`,
`security_sensitive`, `personal`, `insufficient_text`, `out_of_scope`. Free-text
screening reasons remain private and are not passed to models. The exact supplied
manifest is hashed. Preparation retains task and chronological action/observation
text as inert evidence. Neither success nor QA metadata enters graph construction.
Actions, patches and commands are never executed. Roles and source positions
remain labeled. System records, if present in BEAM, are inert evidence too.

The scanner masks detected token formats, credential assignments, IP addresses,
home identifiers and email addresses and records counts only. Unresolved private
keys/bearer credentials and malformed or ambiguous sensitive assignments raise a
dedicated internal ambiguity signal. Only BEAM preparation message `content`
catches that signal and replaces the entire field with
`[QUARANTINED_SENSITIVE_FIELD]`; its position, role, session and anchor remain.
All 20 histories and 400 questions remain assigned. QA, references, rubrics,
anchors, AMA preparation, schema errors and outbound scanning still fail closed.
`mask_counts.quarantined_fields` counts replaced source content fields;
`quarantined_original_chars` sums Python `len` of those original Unicode strings
before BEAM marker removal, once per field. Pattern counts include only successful
nonquarantined fields; partial masking counts from a quarantined field are discarded.
No quarantined text or fragments are recorded. JSON whitespace, including line
breaks around a sensitive key's delimiter, is recognized. Authorization boundaries
are checked on original text before bearer masking; folded continuations and
quoted schemes followed by opaque junk raise the dedicated ambiguity signal.
A mask token never permits a continuation. Complete authorization values,
including Basic and other scheme forms, and underscore/hyphen namespaced sensitive
assignment keys are recognized. Quoted values include all escapes; ambiguous bare
multiword or multiline boundaries fail closed. Complete bearer credentials and complete,
matching delimited private-key blocks are removed in full, with
counts recorded by pattern. Raw detected strings never enter diagnostics. Re-scan all outbound questions, references,
retrieved contexts and generated answers. Automated pattern detection supplements
the coordinator's mandatory source screening; it is not a replacement for it.

The immutable preparation directory contains three disjoint private projections:
`transcripts.jsonl`, `queries.jsonl`, `gold.jsonl`. Each has a manifest digest and
strict top-level whitelist. Builds read only transcripts; answer reads only
queries plus the accepted build mapping; judge reads gold only after freezing the
answer journal under its exclusive writer lock. Preparation is create-only; an
interrupted preparation is not evidence and needs a new directory.

## Build and answer

Configure the existing runtime's environment separately. Use a fresh disposable
loopback PostgreSQL catalog named `aobench_*`; do not point at SQL experiment
catalogs. Native engine and actual server identity must agree, including the
listener port. Each history receives a neutral hashed logical scope and distinct
conversation ID; scopes from different cohort manifests cannot collide.

```sh
"$AO_PYTHON" -m aobench.memory build --cohort "$AO_PRIVATE/beam-cohort" \
  --output "$AO_PRIVATE/beam-build" --upstream "$AO_UPSTREAM" \
  --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
"$AO_PYTHON" -m aobench.memory answer --arm raw \
  --cohort "$AO_PRIVATE/beam-cohort" --build-run "$AO_PRIVATE/beam-build" \
  --output "$AO_PRIVATE/beam-raw" --upstream "$AO_UPSTREAM" \
  --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
"$AO_PYTHON" -m aobench.memory answer --arm ontology \
  --cohort "$AO_PRIVATE/beam-cohort" --build-run "$AO_PRIVATE/beam-build" \
  --output "$AO_PRIVATE/beam-ontology" --upstream "$AO_UPSTREAM" \
  --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
```

Build, answer and judge accept `--workers 1..8` (default 1). Independent scopes,
question calls and atomic verdicts run in a bounded thread pool. Native client
inflight limits and the judge transport gate use the same worker bound; no paid
retry is implicit. Shared vector collections and cached search stores are
initialized serially before concurrent work. Journal claims atomically fsync the
started event, and outcomes serialize under one thread lock; each item runs at
most once per invocation even with explicit retry enabled. Snapshots and exports
wait until all workers finish, while the process writer lock remains held.
A native resume with no new work reconciles final statuses: failures or unknown
attempts remain `PARTIAL`; use `--retry-failed` explicitly to attempt them again.

Repeat with the AMA cohort in its own disposable catalog. The operator provisions
and retires catalogs; this tool does not create/drop physical databases.

Build uses native `Conversation`/`Turn`, `run_conversation_ingest`, and
`populate_conversation_graph(verify=False, subject_agent=False, window_chars=12000)`.
It sets `CONVERSATION_EXTRACT_KNOWN_CAP=64` before importing upstream consumers and
records it in the manifest. This caps repeated known-node metadata, not history.
Every nonempty original message/record is retained and segmented into ordered
pieces of at most 1,400 UTF-8 bytes. Native embedding templates, source labels and
prefix/special-token headroom must fit a conservative 2,048-byte bound before
embedding; no prefix truncation is used. The mapping preserves original source
message/action position, chronological source turn, session, role and piece.
UTF-8 reassembly is exact after explicit privacy masking/BEAM marker removal.

Build validates native stored physical text/positions, complete turn vectors,
node vectors, graph node/edge counts and scope identity. Missing graphs or vectors
fail the history. All history snapshots must match again before answering.
Control uses native `search_turns(top_k=12,widen=0)`; ontology adds native
`search_semantic(hybrid=False,node_turns=6,widen=0)`. The reader prefers up to six
graph-selected original positions and vector fill, at most 12 original positions
and 16,000 context characters including source labels. Whole packets that exceed
the remaining budget are skipped; nothing is silently cut. Selected packets are
serialized chronologically. Query receipts include raw vector hits, graph hits,
actual graph-only original positions, selected packet indices and budget use.
No semantic note, answer category or rubric goes to the fixed stateless reader.
Both arms use registered GPT-6.1 Sol low through the existing runtime factory.
There are no agent tools, external commands or action replay in answering.
The runtime's fixed read-only Git provenance checks are infrastructure operations,
not commands from data.

## Separate blinded judging

`AO_EVAL_ROOT` (or `--eval-root`) must be a clean NVIDIA evaluator checkout at
`871bb9244ae8efc57a950721e4496dbb4c3adbb5`. The native runtime independently validates
its own pinned source revision `e83ea37c74408bf1babdc6a2f75a0abd9f85f7a7`.

```sh
"$AO_PYTHON" -m aobench.memory judge --cohort "$AO_PRIVATE/beam-cohort" \
  --run "$AO_PRIVATE/beam-raw" --output "$AO_PRIVATE/beam-raw-judge" \
  --eval-root "$AO_EVAL_ROOT"
"$AO_PYTHON" -m aobench.memory judge --cohort "$AO_PRIVATE/ama-cohort" \
  --run "$AO_PRIVATE/ama-raw" --output "$AO_PRIVATE/ama-raw-judge" \
  --ama-reference "$AMA_REFERENCE_ROOT"
```

Repeat for the ontology answer directory. Provider prompts never receive the arm,
output directory, retrieval statistics or build details. BEAM imports the pinned
reference `score_question` with an adapter, preserving its exact atomic prompt,
snap thresholds (0.25/0.75) and per-question averaging. GPT-5 (`gpt-5-2025-08-07`)
returns a strict `grade` output function; this function only returns JSON and has
no execution handler. Synthetic tests exercise the output parser. Parsing,
transport and deadline failures remain missing grades, separately counted; they
do not become successful grade zero. Unlike the reference's exception-to-zero
policy, technical failures do not masquerade as judged wrong answers.

AMA requires the authors' clean reference checkout at
`ddfd319e0be33424288c13806f1eafc63e625b59` and hashes
`utils/evaluation_metrics.py`. It emulates factual correctness, completeness and
relevance with dated `gpt-5.4-2026-03-05`, effort none. It is an OpenAI alternative
to the authors' judge, with an intentionally stricter exact yes/no parser, not a
claim of identical author scoring. Supplementary lexical F1 uses lowercase
Unicode word tokens; tokenizer differences from reference F1 are explicit.
Judges use `store=False`, a 120-second provider deadline and no transport retries.
The only BEAM tool is the forced output schema; AMA uses no tools. Model receipts
record returned model/response IDs, tokens, elapsed time and unknown-cost calls.

Each atomic verdict has a durable journal entry, so completed BEAM nuggets are
not regenerated after interruption. `--resume` requires matching manifests;
unknown/failed attempts additionally require explicit `--retry-failed`, which may
incur another cost. Never automatically remove stale writer locks. Verify the
previous process has stopped before operator lock recovery. Truncated event files
fail closed. Public-safe `outcomes.json` contains IDs, categories, rubric counts,
score or null, failure counts, lexical F1 and timing, with no raw text. Changed
exports use a digest-suffixed filename so earlier snapshots remain immutable.
The summary reconciles planned/attempted/generated/judged/missed counts and reports
assigned means with missing grades separately recorded and counted as zero in
that expressly labeled assigned estimand. A missing required item is `PARTIAL`.

## Paired analysis and evidence

```sh
"$AO_PYTHON" -m aobench.compare \
  --control "$AO_PRIVATE/beam-raw-judge/outcomes.json" \
  --treatment "$AO_PRIVATE/beam-ontology-judge/outcomes.json" \
  --assignment "$AO_PRIVATE/beam-cohort/cohort.json" \
  --output "$AO_PRIVATE/beam-paired.json"
```

The same utility consumes existing SQL score JSON and AMA outcomes. SQL cohort
assignment reads input IDs/database clusters without opening gold. Alternatively
supply a JSON array of `{ "id": "...", "cluster": "..." }`. Foreign/duplicate IDs,
cohort/metric mismatches, invalid scores and changed cluster membership fail.
Absent outcomes remain in the assigned denominator as failures; evaluator-invalid
SQL gold is separately excluded only when both arms agree. Prediction-side
`evaluator_error` is technical and unobserved, retaining its status and assigned
zero; it marks scoring partial without reducing the generated count. Generated
invalid SQL remains observed incorrect. Report observed n and
mean, assigned accuracy, paired delta, binary transitions, 10,000 paired cluster
bootstrap replicates (seed 20261127), and leave-one-cluster-out delta range. BEAM
keeps its continuous atomic score and category means. Each dataset/independent
contrast needs a separate comparison. Multilingual output additionally separates
Spanish and English effects and pairs the Spanish-minus-English intervention by
underlying source ID, using verified preparation alignment and database clusters.
Intervals for small numbers of clusters are descriptive. Floats are coarsened to
eight decimals deterministically; no plotting or additional analysis dependency.

Suggested release-safe evidence bundle: preparation revision/digests and assignment
IDs/counts; per-scope physical-turn/node/edge/vector counts and wall times; call
receipts; safe outcome snapshots; paired comparison JSON. Keep transcripts, gold,
answers, mapping journals and database identities private. No live experiment,
synthetic provider call or measured benchmark result is implied by installation.
The connector runs `python -m unittest discover -s tests` and `git diff --check`
once after implementation; runtime service compatibility remains a later synthetic
operator check before any scored run.

## Explicit local memory route

Memory `build`, `answer`, and AMA `judge` accept the same `--local-profile FILE`
as the SQL instrument (see [OPERATIONS.md](OPERATIONS.md)). BEAM local judging is
not registered. A local AMA verdict requires completed plain assistant content,
`finish_reason=stop`, no refusal or tool calls, and exact yes/no before grading.
Truncated or invalid replies produce a parse failure rather than a grade.

Build `accepted.json` binds the exact build manifest digest, physical catalog,
and effective registered local model. A fresh answer run validates these against
the selected profile and its runtime before constructing its reader, and checks
physical graph/vector coverage against the frozen build. Local judge profiles
remain separately registered from the answer model. Existing rubric, score stores
and read-only coverage proofs retain their native behavior. Keep receipts,
manifests, accepted markers and journals together for traceability; local
inventory verification is a timestamped pre-dispatch check, not an atomic tag lock.
