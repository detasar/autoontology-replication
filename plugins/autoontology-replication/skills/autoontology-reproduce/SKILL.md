---
name: autoontology-reproduce
description: Explicitly run a source-pinned, paired local Auto Ontology pilot from a supplied private plan and fresh output directory.
---

Use this skill only when explicitly requested for this pilot. Work from the
benchmark repository containing `aobench/local_pilot.py`. The plugin supplies
instructions and a harmless hook; the existing benchmark instrument supplies
all generation, SQL scoring and memory grading. No API fallback is available.

Read the supplied plan privately. Obtain its `upstream_python` as the Python
executable; do not substitute a system Python for benchmark stages. Use argv
execution without a shell, and never interpolate plan values into shell code.
Require absolute plan/output paths. Output must not exist yet, and its parent
must exist and be writable. Do not create the output directory yourself.

Call these stages sequentially with that same Python executable, plan, and output:

1. `python -B -m aobench.local_pilot prepare --plan ABS_PLAN --output ABS_NEW_RUN`
2. `python -B -m aobench.local_pilot spanish --plan ABS_PLAN --output ABS_NEW_RUN`
3. `python -B -m aobench.local_pilot turkish --plan ABS_PLAN --output ABS_NEW_RUN`
4. `python -B -m aobench.local_pilot memory --plan ABS_PLAN --output ABS_NEW_RUN`
5. `python -B -m aobench.local_pilot verify --plan ABS_PLAN --output ABS_NEW_RUN`

Each command may take minutes. Await it, retain its exit code and safe compact
JSON, and use the tool's polling interface while it runs. Do not start another
stage until it exits successfully. Stop on failure; report stage and error class
without opening corpus artifacts in the conversation. Do not change the plan,
profiles, credentials, source checkout, native journals or verification code to
make a gate pass. No drop/truncate, Docker socket, paid model or observed AMA
action execution. Never launch app-server or edit user configuration.

For an independently authorized interrupted-stage resume, repeat only that stage
against the same registered output. The adapter admits exact manifest matches;
unknown calls and recorded failures require diagnosis rather than blind retries.
Do not add `--retry-failed`, remove locks, or regenerate scores automatically.

Return the verification JSON and command exit codes. Describe PASS as local
catalog/transport evaluability, never as evidence of a beneficial ontology effect.
Do not print SQL, questions, answers, credentials, database URLs or private setup
paths. The separate coordinator must bind a fresh single turn, installed/enabled
plugin, explicit skill invocation and trusted hook success. The hook marker alone
is plumbing evidence and cannot establish benchmark completion. Report missing
hook/turn attestation separately even if local artifact verification passes.
