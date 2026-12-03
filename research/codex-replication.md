# Local Codex Auto Ontology pilot

This kit runs an exploratory evaluability pilot: five paired SQL items (three
Spanish-cohort items including the registered English control and two Turkish
items) and twelve paired AMA questions. Wrong answers can pass evaluability;
missing predictions, invalid gold, failed transport, uncalibrated judges, or
incomplete artifacts cannot. No pilot effects enter confirmatory inference.

## Package and installation

The verified native pilot used Codex CLI `0.171.0-alpha.13.2` and the legacy
`plugins/autoontology-replication/.codex-plugin/plugin.json` with top-level
`name`, `version`, `description`, `skills:"./skills/"` and
`hooks:"./hooks/hooks.json"`. Version `0.1.1` refreshes the local cache.
A root `plugin.json` takes precedence and must be absent: the observed root
portable format registered the skill but returned empty `hooks/list`. The
coordinator verified this format against a toy package on the same build and
[official issue #47925](https://github.com/openai/codex/issues/47925).
The harmless `UserPromptSubmit` hook and `${PLUGIN_ROOT}` command remain unchanged.
No MCP server or additional agent framework is involved.

The marketplace payload is delivered at
`plugins/autoontology-replication/marketplace.json`. The coordinator copies it
unchanged to `.agents/plugins/marketplace.json` in either the repository or a
separate staged root containing the same `plugins/autoontology-replication`
package path. Its `source.path` resolves from that root. Install and enable the
plugin locally through the supported Codex interface.
The coordinator supplies exact pre-reviewed hook digests as temporary process
flags for the fresh session. Existing `~/.codex/config.toml` and
`~/.codex/installation_id` remain byte-identical. Separately, admitting the exact
hook may create a persistent plugin-scoped native trust baseline in
`~/.codex/.hook-trust`; it can remain after the process exits. Temporary process
flags do not imply that all trust state is temporary. The native controller may
prime an absent baseline even with `--inventory-only`; see the
[native setup guide](codex-native-witness.md) before installation or replay.
The verified native run binds the admitted hook, enabled plugin and loaded skill
to the same turn that executed the pilot.

## Verified native route and generic human prompt

The [native macOS witness route](codex-native-witness.md) provides the exact
portable controller and setup/replay instructions for the verified one-prompt
pilot: five SQL pairs and twelve memory pairs, one installed skill and the exact
trusted hook in one fresh turn on official Codex CLI `0.171.0-alpha.13.2`. It uses
a registered app-server dynamic tool and supplies its own user-turn prompt.
This proof does not certify other Codex builds or larger runs.

The following is the separate generic, human-interactive route. Its prompt is
an execution request, not the native controller's verified invocation; it needs
its own installed-plugin, skill, hook and turn evidence.

Replace the two placeholders with private absolute paths; use the prespecified
plan and a nonexistent output directory under an existing private parent:

> $autoontology-reproduce Run the registered local pilot using plan ABS_PLAN and
> new run directory ABS_NEW_RUN. Execute prepare, spanish, turkish, memory and
> verify in this turn, in order. Return each actual exit code and compact
> verification evidence, including exact paired counts, elapsed time and missing
> gates. Keep corpus content and private setup paths out of the response. Do not
> claim one-turn reproduction unless the coordinator's installed/enabled plugin,
> explicit skill and trusted hook evidence are all bound to this fresh turn.

The coordinator may set `AOBENCH_PILOT_HOOK_RECEIPT` before launching the isolated
session to an absent receipt file in a preexisting mode-0700 private directory.
An optional `AOBENCH_PILOT_TURN_ID` must be an ASCII alphanumeric/underscore/hyphen
identifier of at most 80 characters. The hook ignores stdin entirely; its default
stdout is valid hook JSON containing a structured harmless marker. With the env
variable it additionally creates one mode-0600 receipt exclusively, storing only
event, marker, invocation UUID and optional coordinator identity. It never reads
prompt/tool input, transcripts, corpus files or credentials. A receipt cannot be
replaced; an unwritable/existing destination fails the hook. The coordinator
binds that receipt to the actual session/turn IDs and plugin/skill notifications;
a coordinator-supplied identity alone is not proof. No result is produced by the
hook. Keep the receipt outside the new benchmark output so prepare stays fresh.

## Stages and private evidence

Execute `python -B -m aobench.local_pilot STAGE --plan ABS_PLAN --output ABS_RUN`
with the plan's `upstream_python` and repository as working directory. Stages are
`prepare`, `spanish`, `turkish`, `memory`, `verify`. The plan is external/private;
no machine paths or original benchmark text are embedded in this package.
Prepare verifies pinned source checkouts and cohort/input/gold/database hashes,
slices accepted IDs in original order, restricts database/history scope, records
profiles and source hashes, and creates a new mode-0700 output. It makes no model
calls. Source files are never rewritten.

Each language gets a unique raw database under the registered `aobench_*` prefix.
The pinned upstream `python -m alembic upgrade head` migrates it. Native ingest
runs with the registered local profile; a PostgreSQL `CREATE DATABASE ... TEMPLATE`
clones raw into a distinct ontology database. Native compile's `--raw-run` checks
the clone before intervention; answer uses the exact accepted build in each arm.
`python -m aobench` dispatches the existing `aobench.cli.main` (the `aobench.cli`
module itself has no module-entry guard). Both arms use the same profile, SQL
guard, cohort and scoring procedure. Scoring is the existing CLI, not a new
implementation. AMA uses a fifth dedicated migrated catalog, one native build,
two native answer runs and the same registered local judge for both arms.

The pilot plan may optionally freeze a separate `memory_generation` profile
using the same `{model,digest}` grammar. Only Ollama's verified `qwen35`
family admits the optional `reasoning_effort:"none"`. Prepare writes `profiles/memory_generation.json` and
hashes it with the other prepared inputs. Without it, memory keeps `generation`.
With it, all ES/TR native steps use `generation`; AMA build and both readers use
the same exact `memory_generation` model/digest; both graders and calibration
keep `judge`. Execution and command verification use the shared command specs,
and each manifest and receipt is checked against its registered role. The verified
pilot used Qwen3.8 27B with thinking disabled for SQL, GPT-OSS 20B at low effort
for memory, and Gemma 4 12B for binary scoring. Its checks cover whether the
workflow completed with the assigned models and eligible inputs. [Role settings
and qualifications](full-local-study.md#pinned-local-roles)

Only loopback PostgreSQL TCP and Ollama are needed. The password is a literal
`POSTGRES_PASSWORD=` line from an owner-held mode-0600 env file; it is never shell
sourced or logged. Catalog identities include the exact native server address text, port and
OID, checked through SQL. The connected client host/address and port must match
the registered loopback endpoint. A forwarded server can report a container
address such as `172.17.0.2/32`; even native loopback text may include CIDR.
Valid IP/CIDR text is preserved verbatim in physical catalog receipts. The server must report the plan port (including when
host networking/container port mapping is involved). The database image digest
is a **separate host attestation**, not inferred from SQL or proved by the
benchmark. The coordinator must bind the dedicated container, image and port
before execution. Neither hook nor benchmark requires Docker access.

`commands/NAME/command.json` records fixed argv, working directory and assigned
catalog, with create-only attempt/exit records. Execution and verification share
command builders. Verification requires sequential attempt records and a successful
final exit bound to its attempt, artifact hashes and persisted completion time.
Elapsed time ends at the last command completion, so later verification is stable. Streams are discarded because upstream
migration failures may contain connection URLs. Native stage manifests, events,
acceptance markers and safe model receipts stay in the private run. Command
failures propagate. Existing failed exit records block automatic replay; an
interrupted native stage can resume only against identical registration and the
native journal's own manifest/unknown-outcome checks. A database created before
its receipt was durably recorded is not automatically adopted. Locks are never
removed as recovery. Diagnose uncertain outcomes independently; do not retry
model calls by clearing evidence.

Calibration uses the same `grade_atom` and local strict yes/no parser as AMA.
Twelve predetermined synthetic controls (six reference positives, three direct
contradictions, three irrelevant answers) are shuffled with seed 20261128. The
judge receives question/reference/candidate only, never expected labels or arms.
Only aggregate class counts, strict parser status and scrubbed transport receipts
are saved. Require at least 11/12, at least 5/6 per class, and all three direct
contradictions rejected. No BEAM sources are used, and observed AMA actions remain
inert data under the existing memory instrument.

Verification is read-only and does not spawn generation or scoring. It recomputes
assignments and snapshots; checks original/prepared hashes and startup instrument,
terminal journals, native clone/coverage attestations, five distinct live catalog
identities, profile/receipt pairs without failures or reused transport call IDs
across stages and controls, all ten valid-gold terminal
SQL rows and 24 binary AMA grades, controls and successful command records. Score
files are bound to frozen answer bytes and durable command digests. It reports
paired counts and elapsed time without using effect sign. Its PASS is the local
evaluability gate. The coordinator separately proves the one-turn plugin/skill/
hook gate and database image attestation. AMA verification requires positive native graph/embedding coverage, the ordered
source packet mapping, and scoped reader retrieval traces in both arms. Raw graph
hits must be zero; ontology graph hits may be zero for an individual question.
Verification never saves a synthetic
PASS file or edits an existing run.

## Validation boundary

`tests/test_local_pilot.py` uses temporary cohorts and mock subprocess/catalog
stand-ins only. It tests source/gold hashes, scope/order, private fresh preparation,
manifest binding, terminal status, global receipt replay, command/attempt tampering,
Git isolation, observed forwarded PostgreSQL CIDR identity, missing native treatment
and retrieval evidence, stable elapsed time, command failure and hook behavior.
The connector runs the brief's full unittest regression command once after edits
and records its real exit code. This implementation worker does not run real
models, real benchmark stages, an app-server session, or the full acceptance suite.
The coordinator performs catalog/AI pilot and fresh one-turn verification.

The optional local profile field `"reasoning_effort":"none"` is restricted to
verified Ollama family `qwen35` (Ollama 0.40.19: `think=false`). It must be
registered separately and is copied into frozen pilot profiles during offline
prepare. Stage/runtime metadata and completed transport receipts must attest the
explicit setting and checked request wire. Existing two-field profiles retain
their defaults. This configuration is a speed-qualification candidate only;
it establishes no accuracy or benchmark runtime result and does not replace
partial pilot records.
