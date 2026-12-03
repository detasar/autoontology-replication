# Reproduction and SQL operations

Start with the [public results audit](research/public-results-audit.prompt.md)
to check the released values without inference. The
[verified Codex pilot](research/codex-native-witness.md) runs fresh paired
items with local models. The
[full local protocol](research/full-local-study.md) fixes the profiles and stages
for the larger local replications. The historical BIRD provider commands below
record the route used in that evaluation. For a new local compiler run, follow
the [pinned Ollama route](#explicit-pinned-ollama-route).

## Prepare SQL inputs

Use the existing pinned virtualenv; no install, Gym or model call is required to
prepare or score. Run from this repository (or put it on `PYTHONPATH`):

```sh
export AO_UPSTREAM=/path/to/pinned/auto-ontology
export AO_DATA=/path/to/private/official-data
export AO_ARTIFACTS=/path/to/private/run-artifacts
export AO_PYTHON="$AO_UPSTREAM/.venv/bin/python"
"$AO_PYTHON" -m aobench --help
```

The importable package is `aobench`. `pyproject.toml` also declares an optional
`aobench` entry point; the documented module invocation needs no installation.
The runtime verifies upstream HEAD and rejects tracked source modifications.
Native commands resolve an explicit `--upstream` first, then `AO_UPSTREAM`;
there is no machine-specific default. Help, preparation and scoring work without
either setting. Every native command must start a new Python process. The bridge
does not itself load `.env`; this does not certify that upstream imports never
load environment files. Use a clean pinned checkout and explicitly supplied
configuration.

Preparation reads only official data, as inert JSON/JSONL/TSV. No command from a
trace is interpreted or executed. A coordinator supplies the pinned public assets;
this instrument neither downloads nor uploads them. Use an output directory
outside git, on private storage. The prepare directory must not exist yet.

```sh
"$AO_PYTHON" -m aobench prepare --dataset bird \
  --source "$AO_DATA/bird/mini_dev_sqlite.jsonl" \
  --db-root "$AO_DATA/bird/databases" --output "$AO_ARTIFACTS/bird-cohort"
"$AO_PYTHON" -m aobench prepare --dataset multispider \
  --source "$AO_DATA/multispider/es-dev.json" --english "$AO_DATA/multispider/en-dev.json" \
  --db-root "$AO_DATA/spider/database" --output "$AO_ARTIFACTS/spanish-cohort"
"$AO_PYTHON" -m aobench prepare --dataset turspider \
  --source "$AO_DATA/turspider/dev.csv" --db-root "$AO_DATA/turspider/database" \
  --output "$AO_ARTIFACTS/turkish-cohort"
```

Paths above are illustrative. For BIRD Mini-Dev 1024, use the canonical
[SQLite JSONL artifact at revision `5b256b5`](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/5b256b5a9c17478f06ed6912612e9a14d17065c8/data/mini_dev_sqlite.jsonl),
SHA-256 `926af2a0d1b47e5d0d15a7aa8a34d4721007f4550a881555b6a89496b54a2606`.
This edition has revised annotations; do not substitute older Mini-Dev JSON or
MySQL/PostgreSQL SQL. Its official Harbor SQLite images supply standalone
`/opt/dii/seed.sqlite` files. Extract each seed as an immutable private input copy
under `databases/<db_id>/<db_id>.sqlite`, recording the image digest, layer digest
and extracted SQLite SHA-256 from the acquisition manifest. For example, that
manifest identifies `california_schools` as
`3036197201/bird-mini-dev-sqlite@sha256:89d24441aa7c58f5668fbb7259886b9f5de4226504ae9dd90eeebe84ddc59c1c`,
with seed SHA-256 `c0903eec662e63068fd1d14403d3d6c1d473287fc10c4356333ea58f878db983`.
Use the pinned [dataset release](https://huggingface.co/datasets/birdsql/bird_mini_dev/tree/5b256b5a9c17478f06ed6912612e9a14d17065c8)
and the coordinator's acquisition evidence for all eleven images; the instrument
neither fetches them nor proves their provenance by hashing alone.
BIRD is JSONL with `question_id, db_id, question, evidence, SQL, difficulty`;
MultiSpider uses official JSON arrays with `db_id, question, query` and source
ID when present, otherwise the official zero-based index; TURSpider is a **tab**
delimited UTF-8 file with `db_id, question, hardness, query`. Localized Unicode
DB IDs and SQLite stems are supported. A uniquely named SQLite file inside the
matching DB directory can have a different localized stem. Ambiguous files,
escaping symlinks, duplicate source IDs, and misaligned pairs fail preparation.

Selection labels are frozen as `BIRD`, `MultiSpider`, `TURSpider`. Multilingual
selection takes eight per DB by the registered hash, pairing EN/ES before any
selection. Spanish and English share the same source ID with language suffixes.
All supplied BIRD rows are retained. Before generation, confirm that item IDs,
counts and databases equal the registered assignment. The published BIRD
comparison uses all 500 questions across 11 databases. The multilingual
publication uses the [full Dev split](#full-multilingual-dev-preparation).
Record any new subset before inference. `cohort.json` records
source file digests, database digests, IDs and counts. Compare these with the
coordinator's pinned acquisition manifest; recording a digest alone does not
establish official provenance. No actual benchmark rows were inspected during
implementation.

`inputs.jsonl` contains only `id, db_id, question, evidence`. Gold SQL is in
`gold.jsonl`; generation/build code never reads it. Both are made read-only.
The input loader verifies the whitelist and hashes. File permissions are an
accidental-write guard; isolation also requires separate generation and scoring
processes and withholding gold access from generation operators. The scorer is
the only operation that opens the gold artifact after preparation.

## Disposable PostgreSQL catalogs

The coordinator provisions a fresh loopback PostgreSQL with pgvector using its
existing tools. Record the actual image digest. There is no Docker control here.
Supply `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`,
`POSTGRES_DATABASE` externally. Native operations require loopback and a database
name starting `aobench_`; passwords never enter artifacts. Use a dedicated role
with access only to study catalogs. A fresh raw catalog must contain no sources,
semantic rows/edges or retrieval vectors. Routine identity checks use ordinary
`pg_database` reads and `current_database()`; no control-file privilege is required.

Run the **pinned upstream Alembic**, from its source directory, against the fresh
catalog. It loads upstream's `.env` if one exists, so the coordinator must ensure
that environment file cannot supply unrelated configuration. Externally supplied
`POSTGRES_*` take precedence. This is an operator action, not a CLI subprocess:

```sh
(cd "$AO_UPSTREAM" && "$AO_PYTHON" -m alembic upgrade head)
```

The native instrument calls `ingest_catalog`, `CatalogEmbeddingRowsOp`,
`batch_embed_chunks`, and the upstream vector writer. It explicitly checks every
embedding row and the vector writer's return count; a partial/default ingest
failure is not success. Writes upsert native catalog IDs and never reset source
or catalog databases. Coverage includes missing tables, columns, PK columns,
declared FK source/target column pairs, vector counts, and tables without semantic
terms. FK endpoints resolve SQLite identifier case and implicit primary-key
targets, including composite keys. Multiple targets on one source column are
checked separately. Vendor-inferred semantic relationships do not count as
declared FK coverage; inferred relation quality still needs an independent audit.

Before each native command set:

```sh
export AO_EMBED_DIGEST=85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1
# AO_DATABASE_IMAGE must identify the real image/digest, verified by the coordinator.
```

`--embedding-digest` and `--database-image` are coordinator attestations, explicitly
labeled as such in manifests. The worker does not query a service to verify them.
Do not invent values. The runtime pins the local endpoint to
`http://127.0.0.1:11434/v1`, `embeddinggemma:latest`, dummy local-only auth and
768 dimensions before any collection is created. It adds EmbeddingGemma's
`task: search result | query: ` and `title: none | text: ` at `_text_prefix` once.
The coordinator must ensure the server is not already adding these templates.
The bridge reranker computes cosine using this same query/passage embedder,
retaining document order for the native rerank sorter. Its calls and failures
are recorded separately.

```sh
# POSTGRES_DATABASE=aobench_bird_raw
"$AO_PYTHON" -m aobench ingest --upstream "$AO_UPSTREAM" --cohort "$AO_ARTIFACTS/bird-cohort" \
  --output "$AO_ARTIFACTS/bird-raw-build" --workers 2 \
  --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
```

After successful ingestion, stop all sessions to the dedicated raw catalog,
then clone **only that catalog**. PostgreSQL's `createdb --template=aobench_bird_raw
 aobench_bird_ontology` is sufficient with no sessions connected. Alternatively,
use `pg_dump --format=custom --dbname=aobench_bird_raw --file=<private dump>` and
`pg_restore --dbname=aobench_bird_ontology <private dump>` into an empty dedicated
catalog. Run neither against an unrelated database. The instrument does not
perform these operations. Record clone lineage in the coordinator's run record.
The compiler checks raw build completeness and a content fingerprint of the
catalog tables and retrieval vectors before starting; this rejects changed vector
values even if counts match. IDs, collection/scope, metadata and vector values
are hashed in one repeatable-read, read-only transaction; only the digest is saved.
Raw and treatment must have distinct `database_name` values regardless of
loopback hostname or port spelling. Native session identity is checked against
configuration and bound to acceptance receipts, including on resume.
Both vector collections and public catalog/semantic tables must be copied.

```sh
# POSTGRES_DATABASE=aobench_bird_ontology
"$AO_PYTHON" -m aobench compile --upstream "$AO_UPSTREAM" --cohort "$AO_ARTIFACTS/bird-cohort" \
  --raw-run "$AO_ARTIFACTS/bird-raw-build" --output "$AO_ARTIFACTS/bird-ontology-build" \
  --workers 2 --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
```

Compilation calls the native `run_semantic_compilation` with an empty domain
summary. It does not load optional local annotations or benchmark questions.
The registry contains only watched, read-only SQLite sources and uses official
DB IDs as catalog names, including localized stems. Source declared PK/FK
coverage must be complete before generation. Inspect `coverage.json` and
`catalog.json` from each build; uncompiled tables remain visible in the coverage
report. A compiler's return count is a table-visit count, not proof of semantic
coverage or quality. Each assigned DB must have positive semantic table coverage
and positive scoped semantic vector counts. Otherwise its compile outcome is
`intervention_unusable` and the build is `PARTIAL`, with a partial coverage
artifact. Ontology answering validates these requirements again before inference.
Partial table coverage remains visible; zero coverage cannot become a scored
treatment through physical catalog fallback. Audit generated relations independently
as registered.

## Historical BIRD model amendment — 27 November 2026

The primary structured compilation/reasoning and answering model is now
`gpt-6.1-sol` with low reasoning via OpenAI Responses, shared by raw, ontology
and schema arms. The passed routine route remains `gpt-5.4-nano-2026-03-17`
with no reasoning. This amendment supersedes the registered protocol's Luna
model entries for this SQL candidate before any benchmark prediction. The
protocol file is retained unchanged; the coordinator must commit this amendment
with source evidence after independent review, before inference.

The pinned [BIRD Mini-Dev README](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/5b256b5a9c17478f06ed6912612e9a14d17065c8/README.md)
reports SQLite accuracy of 88.00% for GPT-6.1 Sol, 90.00% for Claude Opus 5.5,
and 54.00% for GPT-6 Luna on the same fixed-prompt edition. This motivates Sol
as the comparable-quality OpenAI mapping; it does not establish model parity,
latency equivalence or performance of this instrument. The coordinator's
synthetic tool probe confirmed Sol low via Responses. Offline wire tests cover
schema parsing and tool IDs, not end-to-end native compiler compatibility or
live catalog retrieval. This worker performed no live inference.

## Historical BIRD generation and offline SQL scoring

Credentials come only from `OPENAI_API_KEY` or the caller-owned
`OPENAI_API_KEY_FILE`. The bridge reads the file only when constructing a model
client and never writes it. Real model credentials are not placed in upstream
or local embedding env triplets. Responses API clients use bare registered model
names, `store=False`, no temperature override and zero provider retries.
Reasoning is low for Sol, none for the routine nano slot. Native structured
parsing and complete tool message objects are retained on the tested paths.
Only prose boundaries extract `.text`, preferring its string value. The patched
synchronous invocation helpers use one attempt and disable the reasoning fallback;
provider clients have zero retries. These settings do not prove that every
upstream asynchronous path or independently wrapped retry is disabled. Audit any
additional exercised paths before inference; asynchronous retry suppression and
complete native compatibility have not been demonstrated.

Run each arm in its own invocation, with the corresponding external
`POSTGRES_DATABASE` and build directory. Inputs, evidence and the primary Sol model are identical.

```sh
# POSTGRES_DATABASE=aobench_bird_raw
"$AO_PYTHON" -m aobench answer --upstream "$AO_UPSTREAM" --arm raw --cohort "$AO_ARTIFACTS/bird-cohort" \
  --catalog-run "$AO_ARTIFACTS/bird-raw-build" --output "$AO_ARTIFACTS/bird-raw-answers" \
  --workers 2 --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
# In a new process, POSTGRES_DATABASE=aobench_bird_ontology:
"$AO_PYTHON" -m aobench answer --upstream "$AO_UPSTREAM" --arm ontology --cohort "$AO_ARTIFACTS/bird-cohort" \
  --catalog-run "$AO_ARTIFACTS/bird-ontology-build" --output "$AO_ARTIFACTS/bird-ontology-answers" \
  --workers 2 --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"
# BIRD one-shot schema dump; separate output, same Sol and official evidence:
"$AO_PYTHON" -m aobench answer --upstream "$AO_UPSTREAM" --arm schema --cohort "$AO_ARTIFACTS/bird-cohort" \
  --output "$AO_ARTIFACTS/bird-schema-answers" --workers 2 \
  --embedding-digest "$AO_EMBED_DIGEST" --database-image "$AO_DATABASE_IMAGE"

"$AO_PYTHON" -m aobench score --cohort "$AO_ARTIFACTS/bird-cohort" \
  --run "$AO_ARTIFACTS/bird-raw-answers" --output "$AO_ARTIFACTS/bird-raw-score.json"
```

Repeat raw/ontology per multilingual cohort with separate catalogs. No memory
adapter or memory scoring is included. All native answers use `ToolContext` and
`run_episode` in SQL mode. The upstream physical catalog/name fallback remains
active; its no-semantic-hit branch has an offline synthetic behavioral test.
A coordinator must also demonstrate full retrieval on a live synthetic catalog
before a scored comparison. No live fallback demonstration occurred in this worker.

Budgets cap dispatched tools at ten and agent SQL executions at four, **including
submissions**, per fresh episode. Native upstream otherwise permits an extra final
tool and excludes submissions from its SQL counter, so the bridge enforces the
registered ceilings at dispatch and execution boundaries. Native attempt counts
are retained separately. Sibling-count SQL probes are disabled in both arms to
avoid unbudgeted source scans. Document this adapter setting in any report.
Native and score/reference SQLite connections, including every compiler thread,
share `mode=ro&immutable=1`, `query_only` and an authorizer allowing reads and
only introspection pragmas. Inputs must be standalone immutable copies with no
concurrent writers. A nonempty input `-wal` is rejected before opening; never
discard pending WAL data to make a source pass. The coordinator's integrity
preflight observed sidecars when a WAL-mode seed was opened with bare `mode=ro`;
immutable reads avoid creating `-wal`/`-shm` sidecars on the supported copies.
The authorizer ensures
attach/detach, extension loading and all writes are refused. Native source
queries have a 30-second default deadline and 100,000-row bound.

Scoring spawns isolated query processes, adds a wall deadline, and compares exact
unordered Python sets of SQLite rows: row order and duplicates are discarded,
column order and SQLite values are retained. Gold is executed first. Invalid,
row-limited or timed-out gold has a separate evaluator-invalid status. Missing,
empty, invalid, row-limited and timed-out predictions are wrong on valid gold.
Multilingual output is labeled `single_DB_unordered_set_execution_match`; it is
not Spider Test Suite Accuracy. Missing items never disappear from denominators.
The scorer takes an exclusive journal lock while reading manifest and prediction
bytes, rejects unterminated JSONL, and hashes the exact bytes it parses. Scores
include `predictions_sha256` and `predictions_bytes` as well as the manifest hash;
later journal appends cannot change the committed snapshot. A stable partial
snapshot can be scored with explicit missing predictions. An active writer blocks
snapshot acquisition. Mismatched manifests, duplicate IDs and malformed journals fail. Each score
command covers one arm; the coordinator reconciles all required arms and marks
the combined experiment PARTIAL when any required assignment is missing.

## Resumption and artifacts

`--resume` requires an identical manifest: source/input hashes, code hash, model
settings, dependency versions, image attestations, concurrency, catalog and bounds
must match. Successful items are skipped. In-progress or failed items require
both `--resume --retry-failed`; this explicitly permits another potentially paid
attempt. Raw ingest preflight atomically publishes a durable, create-only
`raw.accepted.json` after verifying physical emptiness and before any ingest
mutation. It binds the exact manifest, assignment and verified physical catalog.
A fresh `--resume`, or one after failed preflight, must still pass emptiness.
A true resume verifies this receipt and native absence of semantic rows, edges
and vectors. Completed raw coverage must also contain zero semantic material;
raw answering checks native semantic absence before generation.
Compile preflight writes a durable, create-only `clone.accepted.json`
before any compiler attempt. It binds the validated raw catalog snapshot and
coverage digests, raw acceptance receipt, raw build manifest, verified physical
target catalog identity and compile manifest.
Every compile resume verifies that lineage. `--resume` on a fresh output or after
a failed preflight must still validate the raw clone; existing compiler attempts
without a marker fail closed. The journal never silently retries unknown-cost calls; the upstream
asynchronous-path limitation above still applies. A run directory has one
exclusive writer lock. After a crashed process, establish that its PID is no
longer running before manually removing its `.writer.lock`; stale locks are never
automatically deleted. Journals are fsynced after start and outcome; truncated
JSONL fails closed. Completed build snapshots are immutable; interrupted builds
that produced a snapshot cannot be resumed to a different snapshot. Start a new
run and a fresh clone if those artifacts conflict.

`coverage` can inspect the current dedicated catalog without generation:

```sh
"$AO_PYTHON" -m aobench coverage --upstream "$AO_UPSTREAM" --cohort "$AO_ARTIFACTS/bird-cohort" \
  --output "$AO_ARTIFACTS/coverage.json" --embedding-digest "$AO_EMBED_DIGEST" \
  --database-image "$AO_DATABASE_IMAGE"
```

Private artifacts: cohort inputs, gold, database paths, predicted SQL, events,
dumps and catalogs. Do not release them automatically. Release-safe artifacts:
per-item score IDs/statuses, aggregate score counts, and minimal call receipts
(provider response/model IDs, numeric token usage and elapsed time, with missing
usage/billing left unknown). Receipts contain no prompt, response, key or auth
header. Upstream logging and LangSmith tracing are disabled. Embedding receipts
record text counts/type/time, without content or unavailable token estimates.
Run manifests include source/lock/dependency versions and attested runtime inputs;
keep manifests private because they include local catalog identity.
Model calls are bounded process-wide; compilation also bounds native fanout.
SQL episodes run with at most `--workers` threads (1–16). Latency in events is
measured, without a warm-up phase; run warm-ups in a separate synthetic cohort and
directory. Statistical analysis, p50/p95 reporting, pricing, relation audits and
cross-arm reconciliation remain coordinator tasks, not claims of this instrument.

For offline acceptance, set `AO_UPSTREAM` to the absolute path of the pinned NVIDIA checkout, and `AO_PYTHON` to its Python executable with the locked dependencies installed. Export `AO_UPSTREAM` so the fresh-process native tests can resolve it. Run from the study repository root.

```sh
"$AO_PYTHON" -m unittest discover -s tests
git diff --check
```

Offline contract tests install the bridge and import native classes at the pinned
revision. Catalog and session tests use mocked engines; wire tests use mock
transports. These checks make no model or database service calls and do not
establish live catalog compatibility.

## Full multilingual Dev preparation

The explicit `--full-eval-split` switch retains all official localized Dev rows.
The default still prepares the previous up-to-eight-per-database derived cohort.
BIRD selection and input/gold whitelists are unchanged. English/Spanish source ID,
database and exact SQL equality is checked on **every** row before either selection.

```sh
"$AO_PYTHON" -m aobench prepare --dataset multispider \
  --source "$AO_PRIVATE/multispider-es-dev.json" \
  --english "$AO_PRIVATE/multispider-en-dev.json" --db-root "$AO_PRIVATE/spider-db" \
  --output "$AO_PRIVATE/multispider-full" --full-eval-split
"$AO_PYTHON" -m aobench prepare --dataset turspider \
  --source "$AO_PRIVATE/turspider-dev.tsv" --db-root "$AO_PRIVATE/turspider-db" \
  --output "$AO_PRIVATE/turspider-full" --full-eval-split
```

The pinned sources assign 1,034 Spanish questions plus 156 English anchors and
1,034 Turkish questions. English anchors use the existing first-eight-per-database
SHA-256 ranking, `20261127:MultiSpider:<source ID>`. Preparation prints actual safe
language counts and the exact assigned IDs, also recorded in `cohort.json`.
Synthetic or other source files report their actual counts rather than asserting
these published counts. Existing source/database SHA checks and gold isolation
still apply. See [MEMORY.md](MEMORY.md) for the separate memory instruments and
paired-analysis utility; the earlier SQL-only description above concerns the
original SQL runner.

Memory preparation rejects every matched Authorization assignment before any
masking, including namespaced keys, quoted JSON, folded headers, masked values
and keys embedded in another assignment's value. Only BEAM transcript content
converts this signal into a whole-field neutral quarantine marker; counters retain
the number of fields and their original Unicode character extents. QA, references,
rubrics, anchors, AMA fields and raw outbound scans still reject it. Never recover
or retain a header tail. Other bounded credential fields and complete standalone
bearer/PEM values keep their existing masking behavior. Verify fresh full BEAM
20/400 and AMA 24/288 cohorts and the synthetic native build on the reviewed
candidate; offline regressions alone do not establish those live results.

## Offline multilingual author metrics

Run `python -m aobench.author_metrics` against frozen full cohorts and prediction
journals. The [versioned evaluator amendment](research/multilingual-metrics.md)
specifies exact commands, pinned author references, offline NLTK requirements,
source validation and assigned/observed denominators. This command makes no model
calls. Its output must be outside all input/source directories.

## Explicit pinned Ollama route

Native `coverage`, `ingest`, `compile` and `answer` accept `--local-profile FILE`.
The file must contain exactly `{"model":"aobench-gpt-oss:local-pilot","digest":"107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68"}`
with the intended installed alias and full lowercase SHA-256 (a `sha256:` prefix
is also accepted). Omitting the flag retains the historical OpenAI interfaces;
those historical commands are not authorization to use metered inference.

A separately frozen profile for Ollama's `qwen35` family may specify
`"reasoning_effort":"none"`, for example model `aobench-qwen38:local-pilot`
with digest `e659f6ae5a1027f672bdf549b00260aad68c44863192a4a10aea1542e2c52a1b`.
Only verified family `qwen35` accepts this option. Ollama 0.40.19 maps it to
`think=false`; the chat wire is checked before sending, and metadata/receipts
record `reasoning_effort`, `ollama_think` and completed-request
`request_reasoning_effort` proof. Other explicit values/fields are rejected.
The guard rejects nested `reasoning` (including empty objects), competing
thinking settings and alternate key casing before dispatch. Verification
requires literal JSON `false` for `ollama_think` in explicit mode and rejects
explicit-only evidence on default generation, judge and embedding profiles.
Omitting the option preserves Qwen's server default; gpt-oss still uses `low`.
Pilot prepare copies the explicit option offline into the frozen profile JSON;
verification checks the plan, prepared profile, stage/runtime metadata and receipts.
Register this as a new pilot profile/output; preserve earlier partial records.
This is a speed-qualification candidate, with no benchmark accuracy or runtime
conclusion established by the configuration change.

The pilot JSON alone may optionally register `memory_generation` with the same
profile grammar. Prepare freezes it as `profiles/memory_generation.json` and
includes it in the prepared hashes. Omission keeps the `generation` profile for
every native generation step. When present, ES/TR continue using `generation`,
while AMA build and both readers use the exact `memory_generation` pin. Both
grader lanes and calibration use `judge`. Command execution and verification
share the same specifications; stage manifests, acceptance/runtime proofs and
receipts must match their assigned role. Register the split prospectively in a
fresh output after paired fictional qualification: Qwen3.8 27B with thinking
disabled for SQL, GPT-OSS at low effort for memory, and Gemma 4 12B for grading. This adds no benchmark results
and changes neither data assignments nor the output-based go/no-go criteria.

The explicit local route uses only `http://127.0.0.1:11434`, refuses redirects,
ignores proxy/netrc settings, strips ambient provider variables in its own
process, and forwards only allowlisted transport headers. Run it in a fresh
process. It never edits user configuration or falls back to a cloud service.
An invalid inventory, duplicate alias, remote/cloud inventory entry, changed
alias/digest/family, or differing response model fails closed. Chat and embeddings
verify inventory immediately before HTTP dispatch. This is not atomic with
Ollama resolving an alias: do not deliberately retag models during a run.

When `/api/tags` has an empty or absent `details.family` (including Ollama
0.40.19 safetensors inventories), verification first authenticates the exact
alias and digest, then resolves `details.family` with `POST /api/show` carrying
only `{"model":"<exact alias>"}`. Both metadata requests use the same fixed
loopback client with redirects disabled and proxy/netrc ignored. Nonlocal
metadata in either response is refused, including nested remote/cloud fields.
The resolved family is pinned for subsequent dispatch checks; an absent, invalid
or changed family, metadata HTTP failure or redirect raises exactly
`ValueError('local inventory verification failed')` without response details.
There is no inference request or alternate endpoint during resolution.

Verified `details.family`, rather than the alias spelling, selects GPT-OSS
`reasoning_effort=low`; Gemma uses temperature-zero native completion settings
without that field. Effective family/settings are recorded in manifests and
receipts. Embeddings retain the registered `embeddinggemma:latest` digest and
768 dimensions, with their own pinned local transport and verification receipts.
Request receipts include verification timestamps and successful request/finish
status; a successful HTTP request alone does not establish a completed benchmark.
The live upstream compiler, ReAct tool loop and deterministic SQL scoring remain
the native mechanisms. No model run is performed by installing this route.

Environment scrubbing and tracing-variable updates share a process-local lock,
including scrubs from the pre-dispatch wire guard. Sync and async chat calls keep
the same shared permit. Queued async calls poll with a nonblocking acquire;
cancellation cannot leave a background worker holding the permit. A cancelled
queued call emits no request receipt and dispatches no request. Successful
acquisition enters the release guard before the next await.

Correction-round metadata check (2026-11-28): this worker attempted read-only
loopback inventory access with redirects/proxies disabled. The sandbox refused
the connection with `httpx.ConnectError: [Errno 1] Operation not permitted`.
No live inventory or `/api/show` response was obtained; the reported 0.40.19
safetensors shapes are covered by offline transport regressions, not claimed as
live verification here. No model or benchmark was run.
