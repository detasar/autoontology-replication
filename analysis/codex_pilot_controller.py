"""Private one-turn evidence controller for the installed Codex app-server."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import queue
import shlex
import stat
import subprocess
import threading
import time
import tomllib
import uuid


def quote(value):
    return json.dumps(str(value), ensure_ascii=False)


def table(fields):
    return "{" + ",".join(f"{quote(key)}={value}" for key, value in fields.items()) + "}"


def fingerprint(path):
    state = path.stat()
    return (hashlib.sha256(path.read_bytes()).hexdigest(), state.st_mode, state.st_ino,
            state.st_mtime_ns, state.st_size)


def hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def require(flag, message):
    if not flag:
        raise RuntimeError(message)


def orchestrator(plan):
    return plan.get("orchestration", plan["generation"])


def configuration(args, plan, box, home, installation, overrides):
    conf = tomllib.loads((home / "config.toml").read_text())
    disabled = {key: "{enabled=false}" for key in conf.get("plugins", {})}
    disabled[args.plugin_id] = "{enabled=true}"
    mcp = {key: "{enabled=false}" for key in conf.get("mcp_servers", {})}
    features = {"plugins": True, "hooks": True, "skip_host_skill_discovery": True}
    for name in ("remote_plugin", "recommended_plugins", "apps", "browser_use",
                 "browser_use_external", "computer_use", "multi_agent_v2",
                 "shell_snapshot", "memories", "skill_search", "daemon_auto_start",
                 "api_key_model_discovery", "code_mode", "goals", "shell_tool", "unified_exec",
                 "unified_exec_tty"):
        features[name] = False
    flags = {
        "model_provider": quote("ollama"),
        "model": quote(orchestrator(plan)["model"]),
        "model_reasoning_effort": quote("low"),
        "cli_auth_credentials_store": quote("ephemeral"),
        "web_search": quote("disabled"),
        "analytics.enabled": "false", "feedback.enabled": "false",
        "project_doc_max_bytes": "0", "check_for_update_on_startup": "false",
        "agents.enabled": "false", "notify": "[]", "history.persistence": quote("none"),
        "log_dir": quote(box / "log"), "sqlite_home": quote(box / "state"),
        "mcp_servers": table(mcp), "plugins": table(disabled),
        "projects": table({str(p): '{trust_level="trusted"}' for p in (args.repo, box)}),
        "marketplaces": table({args.market: '{source_type="local",source=' + quote(args.market_root) + "}"}),
        "hooks": table({"state": table(overrides)}),
    }
    flags.update({f"features.{key}": str(value).lower() for key, value in features.items()})
    cmd = ["/usr/bin/sandbox-exec", "-f", str(box / "scope.sb"), str(args.cli),
           "app-server", "--listen", "stdio://", "--strict-config"]
    for key, value in flags.items():
        cmd.extend(["-c", f"{key}={value}"])
    allow_env = {"HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
                 "PATH", "__CF_USER_TEXT_ENCODING"}
    env = {key: value for key, value in os.environ.items() if key in allow_env}
    env.update(TMPDIR=str(box / "tmp"), OLLAMA_HOST="http://127.0.0.1:11434",
               NO_PROXY="127.0.0.1,localhost", PYTHONDONTWRITEBYTECODE="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_OPTIONAL_LOCKS="0")
    return cmd, env


def hook_baseline(home, plugin_id):
    identity = hashlib.sha256()
    for part in (os.fsencode(home / "config.toml"), plugin_id.encode()):
        identity.update(len(part).to_bytes(8, "little"))
        identity.update(part)
    return home / ".hook-trust" / identity.hexdigest()


def profile(args, plan, box, home, installation, setup, prime_trust=False):
    cache = home / "plugins" / "cache" / args.market
    trees = [args.repo, args.market_root, box, args.output, Path(plan["upstream_checkout"]),
             Path(plan["upstream_python"]).resolve().parents[1],
             Path(plan["judge"]["reference_root"]), cache]
    for checkout in (args.repo, Path(plan["upstream_checkout"])):
        git_store = subprocess.check_output(
            ["git", "-C", str(checkout), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            text=True,
        ).strip()
        trees.append(Path(git_store).resolve(strict=True))
    files = [args.plan, installation, home / "config.toml",
             Path(plan["postgres"]["credential_file"]), home,
             home / "sessions", home / "archived_sessions"]
    baseline = hook_baseline(home, args.plugin_id)
    files.append(baseline)
    for cohort in plan["cohorts"].values():
        source = Path(cohort["root"])
        trees.append(source)
        if "database" in cohort:
            meta = json.loads((source / "cohort.json").read_text())
            files.extend(Path(db["path"]) for db in meta["databases"].values())
    policy = ["(version 1)", "(allow default)", "(deny network*)",
              f'(deny file-read* (subpath {quote(home.parent)}))',
              "(deny file-write*)",
              '(allow file-write-data (literal "/dev/null") (literal "/dev/tty") (literal "/dev/zero"))',
              f'(allow file-read-metadata (subpath {quote(home)}))',
              f'(allow file-read-metadata (literal {quote(home.parent)}))',
              f'(allow file-write-data (literal {quote(installation)}))',
              f'(allow network-outbound (remote tcp "localhost:11434") '
              f'(remote tcp "localhost:{plan["postgres"]["port"]}"))']
    for root in trees:
        policy.append(f"(allow file-read* (subpath {quote(root)}))")
    for file in files:
        policy.append(f"(allow file-read* (literal {quote(file)}))")
    for path in [box, args.output, *([cache] if setup else [])]:
        policy.append(f"(allow file-write* (subpath {quote(path)}))")
    if prime_trust:
        policy.append(f"(allow file-write* (subpath {quote(baseline.parent)}))")
    for path in (home / "rules", home / "agents"):
        policy.append(f"(allow file-read* (subpath {quote(path)}))")
    (box / "scope.sb").write_text("\n".join(policy) + "\n")


@contextmanager
def server(args, plan, box, home, installation, overrides, setup, prime_trust=False):
    profile(args, plan, box, home, installation, setup, prime_trust=prime_trust)
    call, env = configuration(args, plan, box, home, installation, overrides)
    log = (box / ("setup.stderr" if setup else "pilot.stderr")).open("w")
    process = subprocess.Popen(call, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                               text=True, cwd=box, env=env, start_new_session=True)
    pipe = queue.Queue()

    def read():
        for line in process.stdout:
            pipe.put(line)
        pipe.put(None)

    threading.Thread(target=read, daemon=True).start()

    def send(obj):
        process.stdin.write(json.dumps(obj) + "\n")
        process.stdin.flush()

    def receive(timeout=30):
        line = pipe.get(timeout=timeout)
        require(line is not None, f"Codex app-server exited ({process.poll()})")
        message = json.loads(line)
        require(not ("id" in message and "method" in message)
                or message["method"] == "item/tool/call", "Unexpected RPC request")
        return message

    request_no = 0
    other = []

    def request(method, params):
        nonlocal request_no
        request_no += 1
        send({"id": request_no, "method": method, "params": params})
        while True:
            message = receive()
            if message.get("id") == request_no:
                require("error" not in message, f"{method} returned error {message.get('error', {}).get('code')}")
                return message["result"]
            other.append(message)

    try:
        request("initialize", {"clientInfo": {"name": "autoontology-replication-proof", "version": "1.0"},
                               "capabilities": {"experimentalApi": True}})
        send({"method": "initialized", "params": {}})
        effective = request("config/read", {"cwd": str(box), "includeLayers": False})["config"]
        expected_model = orchestrator(plan)["model"]
        require(effective.get("model_provider") == "ollama" and effective.get("model") == expected_model,
                "Unexpected effective inference route")
        require(not any(v.get("enabled", True) for v in (effective.get("mcp_servers") or {}).values()),
                "Unexpected enabled MCP")
        enabled_plugins = [name for name, config in effective.get("plugins", {}).items()
                           if config.get("enabled", True)]
        require(enabled_plugins == [args.plugin_id], "Unexpected enabled plugins")
        yield request, receive, other, send
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=4)
        log.close()


def configured_plugin(request, args, loc, fresh):
    inventory = request("plugin/list", {"cwds": [str(loc), str(args.market_root)],
                                       "marketplaceKinds": ["local"], "forceRefetch": fresh})
    matches = [item for market in inventory["marketplaces"] for item in market["plugins"]
               if item["id"] == args.plugin_id]
    require(matches and all(m["installed"] and m["enabled"] for m in matches),
            "Pilot plugin is not installed and enabled")


def installed_skill(request, args, box, home):
    inv = request("skills/list", {"cwds": [str(box)], "forceReload": True})
    skills = [s for group in inv["data"] for s in group["skills"]
              if s.get("pluginId") == args.plugin_id and s.get("enabled", True)]
    require(len(skills) == 1, "Unexpected number of installed pilot skills")
    skill = skills[0]
    cached = Path(skill["path"]).resolve().parents[2]
    require(cached.is_relative_to(home / "plugins" / "cache" / args.market), "Skill cache escaped scope")
    require(hashes(cached) == hashes(args.repo / "plugins" / args.plugin), "Installed plugin differs")
    return skill


def discovered_hooks(request, args, box, *, thread=None, trusted=False):
    params = {"threadId": thread} if thread else {"cwds": [str(box)]}
    listing = request("hooks/list", params)["data"]
    hooks = [h for group in listing for h in group["hooks"] if h.get("pluginId") == args.plugin_id]
    unrelated = [h for group in listing for h in group["hooks"]
                 if h.get("pluginId") != args.plugin_id and h.get("enabled")
                 and h.get("trustStatus") == "trusted"]
    require(hooks and all(h.get("source") == "plugin" for h in hooks) and not unrelated,
            "Unexpected hook scope")
    if trusted:
        require(all(h["enabled"] and h["trustStatus"] == "trusted" for h in hooks),
                "Exact reviewed hook is not trusted")
    return hooks


def require_trust(hooks):
    overrides = {}
    for hook in hooks:
        current, delimiter, content = hook["currentHash"].partition("/")
        fields = {"enabled": "true", "trusted_hash": quote(current)}
        if delimiter:
            fields["trusted_content_hash"] = quote(content)
        overrides[hook["key"]] = table(fields)
    return overrides


def write_launcher(args, box, plan):
    launcher = box / "run-pilot"
    lines = ["#!/bin/sh", "set -eu", f"cd {shlex.quote(str(args.repo))}"]
    for stage in ("prepare", "spanish", "turkish", "memory", "verify"):
        lines.append(shlex.join([plan["upstream_python"], "-B", "-m", "aobench.local_pilot", stage,
                                  "--plan", str(args.plan), "--output", str(args.output)]))
    with launcher.open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    os.chmod(launcher, 0o500)


TOOL = "run_registered_pilot"


def audit_judge(output, plan_path, witness_path):
    witness = json.loads(witness_path.read_text())
    require(witness["plan_sha256"] == hashlib.sha256(plan_path.read_bytes()).hexdigest(),
            "Judge witness refers to another registered plan")
    profile = witness["resolved_judge"]
    plan_pin = json.loads(plan_path.read_text())["judge"]
    require(profile["model"] == plan_pin["model"] and profile["digest"] == plan_pin["digest"]
            and profile["endpoint"] == "http://127.0.0.1:11434/v1"
            and profile["family"] == "gemma4_unified" and profile["reasoning_effort"] is None,
            "Invalid pre-resolved judge witness")
    controls = json.loads((output / "controls.json").read_text())
    require(controls["profile"] == {k: profile[k] for k in ("model", "digest", "endpoint")},
            "Calibration profile mismatch")
    seen = set()
    for label in ("controls", "ama-raw-judge", "ama-ontology-judge"):
        root = output / label
        data = (root / "receipts.jsonl").read_bytes()
        if label == "controls":
            require(hashlib.sha256(data).hexdigest() == controls["receipts_sha256"],
                    "Calibration receipt digest mismatch")
        else:
            manifest = json.loads((root / "manifest.json").read_text())
            summary = json.loads((root / "outcomes.json").read_text())["summary"]
            require(manifest["local_profile"] == profile and summary["local_profile"] == profile,
                    "Judge manifest or outcome profile mismatch")
        paired = {}
        for line in data.splitlines():
            row = json.loads(line)
            require(row["kind"] == "judge" and all(key in row and row[key] == value
                    for key, value in profile.items()), "Judge receipt profile mismatch")
            paired.setdefault(row["call_id"], []).append(row["status"])
        require(len(paired) == 12 and all(pair == ["started", "ok"] for pair in paired.values()),
                "Incomplete judge receipt pairs")
        require(seen.isdisjoint(paired), "Reused calibration or grading call ID")
        seen.update(paired)
    return {"verified_calibration_calls": 12, "verified_grading_calls": 24,
            "distinct_verified_judge_calls": len(seen)}


def run_fixed_tool(args, box, home, plan, overrides, tool_call):
    info = tool_call["params"]
    require(info["tool"] == TOOL and info["arguments"] == {} and info.get("namespace") is None,
            "Unexpected dynamic tool invocation")
    launcher_path = box / "run-pilot"
    launcher_sha = hashlib.sha256(launcher_path.read_bytes()).hexdigest()
    record = {"thread": info["threadId"], "turn": info["turnId"], "call": info["callId"],
              "tool": TOOL, "launcher_sha256": launcher_sha}
    with (box / "tool-start.json").open("x") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    print("Registered experiment tool started", flush=True)
    _, env = configuration(args, plan, box, home, home / "installation_id", overrides)
    cmd = ["/usr/bin/sandbox-exec", "-f", str(box / "scope.sb"), "/bin/sh", "./run-pilot"]
    result = subprocess.run(cmd, cwd=box, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, check=False)
    require(hashlib.sha256(launcher_path.read_bytes()).hexdigest() == launcher_sha,
            "The registered launcher changed during execution")
    allowed = {"status", "stage", "error_type", "sql_rows", "sql_pairs", "graded_memory_predictions",
               "memory_pairs", "controls_correct", "generation_calls", "elapsed_seconds", "pilot_sha256"}
    summaries = []
    for line in result.stdout.splitlines():
        parsed = json.loads(line)
        require(isinstance(parsed, dict) and isinstance(parsed.get("status"), str),
                "Unexpected tool result")
        summaries.append({key: value for key, value in parsed.items() if key in allowed})
    success = result.returncode == 0 and summaries and summaries[-1]["status"] == "PASS"
    if success:
        try:
            record["judge_audit"] = audit_judge(args.output, args.plan, args.judge_witness)
        except (KeyError, ValueError, OSError, RuntimeError) as exc:
            success = False
            summaries.append({"status": "FAIL", "stage": "judge-provenance",
                              "error_type": type(exc).__name__})
    record.update(exit_code=result.returncode, passed=bool(success), summaries=summaries)
    with (box / "tool-result.json").open("x") as handle:
        handle.write(json.dumps(record, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"tool_exit_code": result.returncode, "verification": summaries[-1] if summaries else None}),
          flush=True)
    return record


def perform_turn(request, receive, backlog, respond, args, box, home, plan, overrides):
    configured_plugin(request, args, box, False)
    skill = installed_skill(request, args, box, home)
    hooks = discovered_hooks(request, args, box, trusted=True)
    require(require_trust(hooks) == overrides, "Hook content changed before the turn")
    thread = request("thread/start", {
        "cwd": str(box), "ephemeral": True, "modelProvider": "ollama",
        "model": orchestrator(plan)["model"], "approvalPolicy": "never", "sandbox": "read-only",
        "allowProviderModelFallback": False,
        "dynamicTools": [{"type": "function", "name": TOOL, "deferLoading": False,
                           "description": "Run the five fixed registered stages and await verification.",
                           "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}}],
        "baseInstructions": "Use the installed Auto Ontology replication skill. The private launcher "
                            "already implements its five registered steps with all paths fixed.",
        "developerInstructions": "Invoke run_registered_pilot once with an empty argument object. "
                                 "It will return only when all of the skill's stages have exited. "
                                 "Report its actual evaluation status and counts.",
    })
    thread_id = thread["thread"]["id"]
    require(thread.get("modelProvider") == "ollama" and thread.get("model") == orchestrator(plan)["model"],
            "Fresh turn did not select Ollama")
    ambient = request("mcpServerStatus/list", {"threadId": thread_id}).get("data", [])
    require(all(row.get("runtimeStatus") == "disabled" and not row.get("tools")
                and not row.get("resources") and not row.get("resourceTemplates") for row in ambient),
            "Fresh turn has active ambient MCP servers")
    live_hooks = discovered_hooks(request, args, box, thread=thread_id, trusted=True)
    def declarations(rows):
        return {(h["key"], h["eventName"], h["sourcePath"], h["currentHash"].partition("/")[0]) for h in rows}
    require(declarations(live_hooks) == declarations(hooks), "Fresh turn hook declaration differs")
    prompt = ("Run the preregistered local NVIDIA Auto Ontology pilot with this skill. "
              "Call run_registered_pilot once with {} and report its final verifier counts.")
    turn = request("turn/start", {"threadId": thread_id, "effort": "low",
                                 "sandboxPolicy": {"type": "externalSandbox", "networkAccess": "restricted"},
                                 "input": [{"type": "text", "text": prompt},
                                           {"type": "skill", "name": skill["name"], "path": skill["path"]}]})
    turn_id = turn["turn"]["id"]
    tool_result = None
    tool_completed = False
    hook_results = []
    deadline = time.monotonic() + 5400
    while time.monotonic() < deadline:
        try:
            message = backlog.pop(0) if backlog else receive(timeout=20)
        except queue.Empty:
            continue
        info = message.get("params", {})
        if info.get("threadId") != thread_id or info.get("turnId") not in (None, turn_id):
            continue
        method = message.get("method")
        if method == "item/tool/call":
            require(tool_result is None and info["turnId"] == turn_id, "Duplicate or unmatched pilot tool call")
            tool_result = run_fixed_tool(args, box, home, plan, overrides, message)
            respond({"id": message["id"], "result": {
                "success": tool_result["passed"],
                "contentItems": [{"type": "inputText", "text": json.dumps(tool_result["summaries"])}],
            }})
        if method in ("hook/started", "hook/completed"):
            hook = info["run"]
            if hook.get("source") == "plugin":
                hook_results.append({"method": method, "id": hook["id"], "event": hook["eventName"],
                                     "status": hook["status"], "turn_bound": info.get("turnId") == turn_id})
        if method == "item/completed":
            item = info.get("item", {})
            if item.get("type") == "dynamicToolCall" and tool_result is not None:
                tool_completed = (item["id"] == tool_result["call"] and item["tool"] == TOOL
                                  and item["status"] == "completed" and item["success"] is True)
        if method == "turn/completed":
            state = info["turn"]["status"]
            result = {"thread": thread_id, "turn": turn_id, "turn_status": state,
                      "plugin_id": args.plugin_id, "skill": skill["name"],
                      "orchestrator": orchestrator(plan),
                      "native_generation": {"sql": plan["generation"],
                                            "memory": plan.get("memory_generation", plan["generation"])},
                      "sandbox": "local TCP ports only",
                      "hooks": hook_results, "tool_call_completed": tool_completed, "tool": tool_result}
            (box / "turn-proof.json").write_text(json.dumps(result, indent=2) + "\n")
            require(state == "completed", "Codex turn failed")
            require(any(h["method"] == "hook/completed" and h["status"] == "completed"
                        for h in hook_results), "No successful installed hook event")
            require(tool_completed and tool_result["passed"], "Pilot verifier did not pass in the original turn")
            print("CODEX_NATIVE_PILOT_TURN_PASS", flush=True)
            return
    raise RuntimeError("Codex pilot turn deadline")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--judge-witness", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--market", required=True)
    parser.add_argument("--market-root", required=True, type=Path)
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--box", required=True, type=Path)
    parser.add_argument("--inventory-only", action="store_true")
    args = parser.parse_args()
    args.plugin_id = args.plugin + "@" + args.market
    require(not args.output.exists(), "Expected an empty output location")
    box = args.box.resolve()
    box.mkdir(mode=0o700)
    for name in ("tmp", "state", "log"):
        (box / name).mkdir(mode=0o700)
    plan = json.loads(args.plan.read_text())
    write_launcher(args, box, plan)
    home = Path.home() / ".codex"
    installation = home / "installation_id"
    uuid.UUID(installation.read_text().strip())
    require(stat.S_IMODE(installation.stat().st_mode) == 0o644, "Unexpected installation ID file mode")
    before = {p: fingerprint(p) for p in (installation, home / "config.toml")}
    try:
        with server(args, plan, box, home, installation, {}, True) as (request, _, _, _):
            configured_plugin(request, args, box, True)
            installed_skill(request, args, box, home)
            trust = require_trust(discovered_hooks(request, args, box))
        print("Local plugin, skill and hook inventory verified", flush=True)
        baseline = hook_baseline(home, args.plugin_id)
        if not baseline.is_file():
            seen_before = set(baseline.parent.glob("*"))
            with server(args, plan, box, home, installation, trust, False, prime_trust=True) as (request, _, _, _):
                checked = discovered_hooks(request, args, box, trusted=True)
                require(require_trust(checked) == trust, "Pilot hook content changed")
            require(baseline.is_file() and set(baseline.parent.glob("*")) - seen_before == {baseline},
                    "Unexpected native hook trust files")
        with server(args, plan, box, home, installation, trust, False) as (request, receive, backlog, respond):
            if args.inventory_only:
                configured_plugin(request, args, box, False)
                installed_skill(request, args, box, home)
                checked = discovered_hooks(request, args, box, trusted=True)
                require(require_trust(checked) == trust, "Pilot hook content changed")
                print("Exact hook is trusted for this invocation", flush=True)
            else:
                perform_turn(request, receive, backlog, respond, args, box, home, plan, trust)
    finally:
        require(all(fingerprint(path) == state for path, state in before.items()),
                "Existing Codex settings or installation ID changed")


if __name__ == "__main__":
    main()
