# Native Codex one-turn witness

The verified pilot covered **five SQL pairs and twelve memory pairs**, with one
installed skill and the exact trusted plugin hook in one fresh user turn, on the
official Codex CLI build **0.171.0-alpha.13.2**. This is local evaluability and
execution provenance, not evidence of a beneficial ontology effect. It does not
certify other Codex builds or larger runs. The original private evidence and
corpus are not distributed here; replay creates new evidence.

The [controller](../analysis/codex_pilot_controller.py) is the byte-identical
verified instrument, SHA-256
`3b753bfdcf0383e726eda6d5ef30000ada811bb36886f43f2d017d74317b5fbf`.
Its paths are CLI parameters. It supplies its own single user-turn prompt and
explicit skill input; do not paste the generic human prompt into this route.

## Prepare macOS and the exact plugin

Use macOS with `/usr/bin/sandbox-exec`, Git, Python 3.11+ (`tomllib`), the official
CLI binary at the build above, and an existing initialized native `~/.codex`
installation (`config.toml` and valid `installation_id`, the latter mode 0644).
This controller uses `Path.home() / ".codex"`; it does not select a different
home through `CODEX_HOME`. Check the executable with `--version` and pass its absolute path through `--cli`. On the verified Mac, the executable with the required version was `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex`.

Provide the pinned upstream and AMA reference checkouts, the upstream Python
virtualenv with benchmark dependencies, privately provisioned cohorts and SQLite
databases, and a dedicated migrated-capable loopback PostgreSQL service. Its
registered port and server-reported port must agree; independently attest the
container image digest. Ollama must serve locally on `127.0.0.1:11434` with the
registered model tags and full digests already available. Provision them before
replay from the pinned sources and recipes. [Local model checkpoints](local-model-checkpoints.md)

In a staged marketplace root, preserve this layout:

```text
market-root/
  .agents/plugins/marketplace.json
  plugins/autoontology-replication/...
```

Copy the repository's `plugins/autoontology-replication/` package unchanged and
copy its `marketplace.json` unchanged to the discovery path shown above. In the
same Codex build's supported local plugin interface (`/plugins`, launched from
that root), select marketplace `autoontology-local`, install
`autoontology-replication` version `0.1.1`, and enable
`autoontology-replication@autoontology-local`. This is reader setup; the controller
checks installation rather than installing the plugin.

Keep the legacy `.codex-plugin/plugin.json`; no root `plugin.json` may mask it.
It declares exactly `skills:"./skills/"` and `hooks:"./hooks/hooks.json"`. The
installed skill is `autoontology-reproduce`; the `UserPromptSubmit` hook is
`python3 "${PLUGIN_ROOT}/hooks/marker.py"`, timeout 5 seconds. Review those exact
files before replay. The controller compares all cached plugin file hashes to
the repository package, discovers hook `currentHash` values with `hooks/list`,
and supplies exact trust overrides as temporary process flags. Separately,
admitting this exact hook may create a persistent plugin-scoped native trust
baseline in `~/.codex/.hook-trust` if absent; that baseline can remain after the
process exits. Temporary flags do not imply temporary-only trust state. The
controller permits native installation-ID writes while requiring its fingerprint
and `config.toml` to remain unchanged, including byte-identical contents. It also
permits plugin cache writes during inventory. It does not persist global config
edits; the native trust baseline is a separate persistent setup side effect.
`--inventory-only` still creates a box and can prime that baseline; it is not a
side-effect-free help command.

## Register private inputs and preflight both model pins

Create an owner-held private directory (mode 0700), and a plan JSON (mode 0600)
outside the repository. All plan paths must be absolute on the reader's machine.
Use these fields; placeholders below describe private values, not a runnable
registration or replacement corpus:

| Fields | Required values |
| --- | --- |
| `version`, `upstream_revision`, `upstream_checkout`, `upstream_python` | `1`, `aobench.UPSTREAM_REV`, clean pinned checkout, its virtualenv Python |
| `postgres` | `container`, loopback `host`, integer `port`, `user`, digest-pinned `image`, `credential_file`, `registry_db:"postgres"`, unique `prefix` matching `aobench_[a-z0-9_]{1,28}_` |
| `embedding` | `{model,digest}` equal to `aobench.runtime.EMBED_MODEL` and `sha256:` plus `EMBED_DIGEST` |
| `generation` | `{model,digest,reasoning_effort:"none"}` for the qualified local Qwen3.8 27B SQL model, reported as family `qwen35` by Ollama |
| `memory_generation` | `{model,digest}` for qualified local GPT-OSS memory generation (effective effort low) |
| `orchestration` | `{model,digest}` for the local Codex orchestrator; freeze separately from native generation |
| `judge` | `{model,digest,reference_root,reference_revision}`; binary Gemma judge, clean reference checkout at `aobench.memory_judge.AMA_REV` |
| `cohorts.es`, `cohorts.tr` | Each `{root,sha256,ids,database}`; hash of original `cohort.json`, ordered private IDs (3 ES including English control, 2 TR), scoped database |
| `cohorts.ama` | `{root,sha256,ids,scope}`; 12 ordered private IDs and one `ama-` scope |
| `limits` | `native_workers:1`, `sql_timeout_seconds:30`, `max_rows:100000`, `require_receipts_match:true`, `incremental_metered_model_api_budget_usd:0` |

Profiles use exact existing Ollama tags and full SHA-256 digests, never aliases
retagged for replay. Record purpose, exploratory-only/confirmatory-exclusion
flags, gates, experiment phase and prospective qualification rationale separately
in the registration. Freeze inputs before execution. Source manifests, gold,
database hashes and scope/order must pass the existing prepare/verify gates.
Keep the PostgreSQL password only in the owner-held mode-0600 credential file as
a literal `POSTGRES_PASSWORD=` line; never source it or put its value in the plan.

Immediately before controller startup, resolve both the local GPT-OSS
orchestration pin and the registered judge through the existing deterministic
`verify_profile` interface. From the repository root, using the plan's Python,
run this preflight with private file paths. Require exit 0 before startup; a
failure blocks replay. Do not change the plan or local model inventory between
preflight and startup; if either changes, repeat preflight with fresh evidence
paths. This snippet validates only the selected fields and saves compact
attestations; it does not dump environment variables or unrelated inventory.

```sh
/path/to/upstream/.venv/bin/python -B - /private/pilot/plan.json /private/pilot/judge-witness.json /private/pilot/orchestrator-inventory.json <<'PY'
import hashlib, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path
from aobench.local_inference import LocalProfile, normalize_digest, verify_profile

raw = Path(sys.argv[1]).read_bytes()
plan = json.loads(raw)
judge_pin = plan["judge"]
orchestrator_pin = plan["orchestration"]
# audit_judge compares plan digest bytes verbatim: reject before any witness.
if (not isinstance(judge_pin["digest"], str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", judge_pin["digest"]) is None):
    raise ValueError("plan.judge.digest must be sha256: plus 64 lowercase hex characters")

for pin in (orchestrator_pin, judge_pin):
    if (not isinstance(pin["model"], str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*:[A-Za-z0-9][A-Za-z0-9._-]*",
                            pin["model"]) is None):
        raise ValueError("explicit existing Ollama model tag required")

orchestrator = verify_profile(LocalProfile(
    orchestrator_pin["model"], normalize_digest(orchestrator_pin["digest"]))).metadata()
resolved = verify_profile(LocalProfile(
    judge_pin["model"], judge_pin["digest"])).metadata()
for pin, metadata, family, effort in (
        (orchestrator_pin, orchestrator, "gpt-oss", "low"),
        (judge_pin, resolved, "gemma4_unified", None)):
    if not (metadata["model"] == pin["model"]
            and metadata["digest"] == normalize_digest(pin["digest"])
            and metadata["endpoint"] == "http://127.0.0.1:11434/v1"
            and metadata["family"] == family
            and metadata["reasoning_effort"] == effort):
        raise ValueError("resolved local profile does not match registration")

plan_sha256 = hashlib.sha256(raw).hexdigest()
witness = {"plan_sha256": plan_sha256, "resolved_judge": resolved}
inventory = {"plan_sha256": plan_sha256,
             "inventory_verified_at": datetime.now(timezone.utc).isoformat(),
             "resolved_orchestrator": orchestrator}
for destination, evidence in ((sys.argv[2], witness), (sys.argv[3], inventory)):
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(evidence, stream, separators=(",", ":"))
        stream.write("\n")
PY
```

This reads loopback Ollama inventory (`/api/tags`, and `/api/show` if needed),
without generating answers. Both evidence files are bound to the exact plan
bytes. `plan.judge.digest` must contain `sha256:` followed by exactly 64 lowercase
hex characters: a bare digest accepted by `normalize_digest` is insufficient,
because `audit_judge` compares the plan digest verbatim. Preflight rejects that
mismatch before creating a witness or starting staged inference.

Retain `orchestrator-inventory.json` privately with the replay evidence. It
attests what was installed at preflight, not the model bytes used for every
subsequent turn. The unchanged controller verifies the native provider `ollama`
and exact orchestration tag and records the registered orchestration digest;
it does not independently re-resolve that digest at inference time or consume
the orchestrator inventory file. The judge witness is consumed by the controller,
which later requires 12 calibration and 24 binary grading calls with distinct
receipt IDs and matching resolved Gemma metadata. Do not substitute free-form
judge responses or copy either attestation from another plan.

## Replay and retain private evidence

Run from the repository root, replacing every example path. Both `--output` and
the separate `--box` must be nonexistent, with existing private writable parents;
do not pre-create either directory or nest them inside each other. Use absolute
paths, including the CLI binary itself:

```sh
/path/to/upstream/.venv/bin/python -B analysis/codex_pilot_controller.py \
  --repo /path/to/benchmark \
  --plan /private/pilot/plan.json \
  --judge-witness /private/pilot/judge-witness.json \
  --output /private/pilot/new-output \
  --cli /path/to/codex \
  --market autoontology-local \
  --market-root /path/to/market-root \
  --plugin autoontology-replication \
  --box /private/pilot/new-controller-box
```

The controller starts the native app-server, checks installed/enabled plugin,
one explicit skill, exact trusted hook and disabled ambient MCP servers, then
registers the argument-free dynamic tool `run_registered_pilot` in a fresh
ephemeral thread. One user turn requests that tool once. The controller handles
the native `item/tool/call` request by running a fixed launcher: `prepare`,
`spanish`, `turkish`, `memory`, `verify`, stopping on failure. The process sandbox
allows only the registered local Ollama/PostgreSQL TCP destinations. This route
does not depend on Codex shell-tool availability, MCP or another agent framework.

Retain the private box (`tool-start.json`, `tool-result.json`, `turn-proof.json`,
launcher, sandbox policy and stderr logs) together with the output manifests,
command/attempt exit records, profiles, receipts and verification artifacts.
Successful completion prints `CODEX_NATIVE_PILOT_TURN_PASS`; require process exit
0, the bound completed tool/turn/hook records and verifier PASS with 5 SQL pairs
and 12 memory pairs. These files can contain private paths and session IDs; do
not publish them wholesale. A hook marker, inventory-only success or assistant
summary alone is insufficient. Diagnose failures without deleting locks,
clearing receipts or blindly replaying model calls; a new replay needs a fresh
box and output.
