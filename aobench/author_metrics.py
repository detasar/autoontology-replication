"""Offline secondary author metrics. Exports contain IDs and scores only."""
import argparse
import ast
from collections import Counter, defaultdict
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import importlib
import importlib.metadata
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import sqlite3
from unittest.mock import patch

from .artifacts import digest, read_lines, unique, write_new
from .datasets import cohort, load, source_id, REVISIONS, LABELS
from .scoring import bounded_query, prediction_snapshot
from .sqlite import connect, rows

MULTISPIDER_REV = "312228b68ae6b35a033b5ffc967e3022b6076d16"
TURSPIDER_REV = "49bb962d60bac1718e33113fb8ca4a7824e53bb2"
TABLES_SHA256 = "4f85a31a72fe94f0d7f2f657e39d783183198fd979aa922c1367512bd5745e5c"
TURKISH_SHA256 = "d8854846dad5e4e561722aed2fff0b18e888b677062cb8ce5e1a63b7b6712b56"
# Trusted release artifacts from DATA.md, independent of caller-supplied metadata.
SOURCE_SHA256 = {
    "es": "53e0c45e398be0f6120b32f7b7781b01acc2e062494b976780f340035d35e640",
    "en": "e0362e61db13bbd35297b8791f3db5a15535ef3fa2f24ffa17ad01261a9583e1",
    "tr": "ef2f35958e6fda764ae14cc9dd7032ff94b0945b82e6f38fb88880625ede8329",
}
DECODER = "utf8_surrogateescape_v1"


def checked_repo(root, revision):
    root = Path(root).resolve(strict=True)
    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", "-C", str(root), *args], stderr=subprocess.DEVNULL).decode().strip()
    if git("rev-parse", "HEAD") != revision or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("reference checkout mismatch")
    return root


def tracked_file(root, relative):
    path = root / relative
    if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError("unsafe reference file")
    subprocess.run(["git", "--no-optional-locks", "-C", str(root), "ls-files", "--error-unmatch", relative],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


def protected_schema(path):
    """Same catalog fields as upstream get_schema, through the immutable guard."""
    conn = connect(path)
    try:
        names = rows(conn, "SELECT name FROM sqlite_master WHERE type='table';")[1]
        result = {}
        for (name,) in names:
            quoted = '"' + name.replace('"', '""') + '"'
            result[name.lower()] = [c[1].lower() for c in rows(conn, f"PRAGMA table_info({quoted})")[1]]
        return result
    finally:
        conn.close()


def spanish_evaluator(reference, tables, databases):
    root = checked_repo(reference, MULTISPIDER_REV)
    for filename in ("third_party/spider/evaluation.py", "third_party/spider/process_sql.py"):
        tracked_file(root, filename)
    if digest(tables) != TABLES_SHA256:
        raise ValueError("official tables digest mismatch")
    # Standalone invocation owns these imports; never resolve a preloaded foreign copy.
    for name, module in tuple(sys.modules.items()):
        if name == "third_party" or name.startswith("third_party."):
            filename = getattr(module, "__file__", None)
            if filename and not Path(filename).resolve().is_relative_to(root):
                raise ValueError("foreign evaluator import")
    old_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root))
    try:
        official = importlib.import_module("third_party.spider.evaluation")
        import nltk
        nltk.data.find("tokenizers/punkt_tab/english/")
        kmaps = official.build_foreign_key_map_from_json(str(tables))
        if not set(databases) <= set(kmaps):
            raise ValueError("missing foreign key mapping")
        # Limit construction to assigned databases. No vendor SQL execution is used.
        paths = {db: Path(info["path"]).resolve(strict=True) for db, info in databases.items()}
        schemas = {str(Path("/") / db / (db + ".sqlite")): protected_schema(path)
                   for db, path in paths.items()}
        with patch.object(official, "get_schema", side_effect=lambda path: schemas[str(Path(path))]):
            evaluator = official.Evaluator("/", {db: kmaps[db] for db in databases}, "match")
        return official, evaluator
    finally:
        sys.path.remove(str(root))
        sys.dont_write_bytecode = old_bytecode


def turkish_normalizer(reference):
    # The released read-only context may be a source-file snapshot, not a clone.
    # Its exact public file hash binds this method to the recorded author commit.
    root = Path(reference).resolve(strict=True)
    path = root / "evaluate.py"
    if path.is_symlink():
        raise ValueError("unsafe Turkish reference file")
    if digest(path) != TURKISH_SHA256:
        raise ValueError("Turkish evaluator digest mismatch")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SpiderEvaluator")
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "turkish_char_analysis")
    # Execute only this pure method from the exact hash; no imports, class init or main.
    namespace = {"__builtins__": {}}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "<verified-turkish-method>", "exec"), namespace)
    return lambda sql: namespace["turkish_char_analysis"](None, sql)


def bound_inputs(cohort_dir, run, source, english=None):
    meta, inputs = cohort(cohort_dir)
    dataset = meta["dataset"]
    if dataset not in {"multispider", "turspider"} or meta["registered_revision"] != REVISIONS[dataset]:
        raise ValueError("unregistered author cohort")
    label = LABELS[dataset]
    lang = "es" if dataset == "multispider" else "tr"
    expected = {lang: 1034, "en": 156} if lang == "es" else {lang: 1034}
    counts = Counter()
    for item in inputs:
        parts = item["id"].split(":")
        if len(parts) != 3 or parts[0] != label or not parts[1].isascii() or not parts[1].isdigit() or parts[2] not in expected:
            raise ValueError("invalid cohort ID")
        counts[parts[2]] += 1
        if item["db_id"] not in meta["databases"]:
            raise ValueError("unknown assigned database")
    if dict(counts) != expected or len(meta["databases"]) != 20:
        raise ValueError("full registered cohort required")
    if meta["counts"] != dict(Counter(r["db_id"] for r in inputs)):
        raise ValueError("database assignment count mismatch")
    for db, info in meta["databases"].items():
        if not db or Path(db).name != db or db in {".", ".."}:
            raise ValueError("unsafe database ID")
        for prefix in ("source", "canonical"):
            hash_key, path_key = prefix + "_sha256", prefix + "_path"
            if path_key in info and hash_key not in info:
                raise ValueError("unbound database provenance")
            if hash_key in info and digest(info.get(path_key, info["path"])) != info[hash_key]:
                raise ValueError("database provenance digest mismatch")
    gold_path = Path(cohort_dir) / "gold.jsonl"
    if (digest(gold_path) != meta["gold_sha256"]
            or digest(source) != meta["source_sha256"]
            or meta["source_sha256"] != SOURCE_SHA256[lang]):
        raise ValueError("official source/gold digest mismatch")
    gold = unique(read_lines(gold_path))
    if list(gold) != meta["ids"]:
        raise ValueError("gold assignment mismatch")
    originals = load(source, dataset)
    by_id = {source_id(row, i): row for i, row in enumerate(originals)}
    if len(originals) != 1034 or len(by_id) != len(originals):
        raise ValueError("official source IDs/count mismatch")
    english_by_id = {}
    if dataset == "multispider":
        if (english is None or digest(english) != meta["english_sha256"]
                or meta["english_sha256"] != SOURCE_SHA256["en"]):
            raise ValueError("English source digest mismatch")
        english_rows = load(english, dataset)
        if len(english_rows) != len(originals):
            raise ValueError("English alignment mismatch")
        for i, (es, en) in enumerate(zip(originals, english_rows)):
            if (source_id(es, i), es["db_id"], es["query"]) != (source_id(en, i), en["db_id"], en["query"]):
                raise ValueError("English SQL alignment mismatch")
        english_by_id = {source_id(row, i): row for i, row in enumerate(english_rows)}
        groups = defaultdict(list)
        for sid, row in by_id.items():
            groups[row["db_id"]].append(sid)
        anchors = set()
        for ids in groups.values():
            selected = sorted(ids, key=lambda sid: (
                hashlib.sha256(f"20261127:MultiSpider:{sid}".encode("utf-8")).hexdigest(), sid))[:8]
            anchors.update(f"MultiSpider:{sid}:en" for sid in selected)
        if {item["id"] for item in inputs if item["id"].endswith(":en")} != anchors:
            raise ValueError("English anchor assignment mismatch")
    for item in inputs:
        key = item["id"]
        original = by_id.get(key.split(":")[1])
        ref = gold[key]
        if (original is None or not isinstance(ref["sql"], str) or not ref["sql"].strip()
                or (ref["db_id"], ref["sql"]) != (original["db_id"], original["query"]) or ref["db_id"] != item["db_id"]):
            raise ValueError("official SQL assignment mismatch")
        localized = english_by_id[key.split(":")[1]] if key.endswith(":en") else original
        if (not isinstance(item["question"], str) or item["question"] != localized["question"]
                or item["evidence"] != ""):
            raise ValueError("official question/evidence assignment mismatch")
        if "source_sql_sha256" in ref:
            if hashlib.sha256(ref["sql"].encode()).hexdigest() != ref["source_sql_sha256"]:
                raise ValueError("source SQL digest mismatch")
    manifest, predictions, snapshot = prediction_snapshot(run)
    if (manifest["operation"] != "answer" or manifest["cohort_sha256"] != digest(Path(cohort_dir) / "cohort.json")
            or manifest["ids"] != meta["ids"] or manifest["arm"] not in {"raw", "ontology"}
            or ("inputs_sha256" in manifest and manifest["inputs_sha256"] != meta["inputs_sha256"])):
        raise ValueError("run/cohort manifest mismatch")
    return meta, [r for r in inputs if r["id"].endswith(":" + lang)], gold, manifest, predictions, snapshot


def evaluate_items(items, gold, predictions, gold_check, compare):
    """Validate every gold first; missing generations stay assigned-zero on valid gold."""
    validity = {item["id"]: gold_check(item, gold[item["id"]]["sql"]) for item in items}
    records = []
    for item in items:
        key = item["id"]
        pred = predictions.get(key)
        status, correct = validity[key], None
        if status == "ok":
            correct = False
            if pred is None:
                status = "missing"
            elif pred["status"] == "started":
                status = "unknown_outcome"
            elif pred["status"] != "ok":
                status = "generation_failed"
            elif not isinstance(pred.get("sql"), str) or not pred["sql"].strip():
                status = "empty"
            else:
                status, correct = compare(item, gold[key]["sql"], pred["sql"])
        else:
            status = "evaluator_invalid_" + status
        records.append({"id": key, "status": status, "correct": correct})
    return records


def score_author(cohort_dir, run, output, *, source, reference, english=None, tables=None, seconds=30.0, max_rows=100000):
    # Refuse destinations within any input/source directory before snapshot or evaluation.
    destination = Path(output).resolve()
    roots = [Path(cohort_dir), Path(run), Path(reference), Path(source).parent]
    roots += [Path(p).parent for p in (english, tables) if p is not None]
    if any(destination.is_relative_to(p.resolve()) for p in roots):
        raise ValueError("output must be outside input/source directories")
    meta, items, gold, manifest, predictions, snapshot = bound_inputs(cohort_dir, run, source, english)
    for info in meta["databases"].values():
        for key in ("path", "source_path", "canonical_path"):
            if key in info and destination.is_relative_to(Path(info[key]).resolve().parent):
                raise ValueError("output must be outside database directories")
    if not math.isfinite(seconds) or seconds <= 0 or max_rows < 1:
        raise ValueError("invalid evaluation bounds")
    expected = {}
    # Vendor code may print parse diagnostics. Never export raw diagnostic values.
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        if meta["dataset"] == "multispider":
            if tables is None:
                raise ValueError("official Spanish tables required")
            official, evaluator = spanish_evaluator(reference, tables, meta["databases"])
            def gold_check(item, sql):
                try:
                    official.get_sql(evaluator.schemas[item["db_id"]], sql)
                    return "ok"
                except Exception:
                    return "gold_parse_error"
            def compare(item, sql, prediction):
                try:
                    result = evaluator.evaluate_one(item["db_id"], sql, prediction)
                    if result["predicted_parse_error"]:
                        return "prediction_parse_error", False
                    correct = bool(result["exact"])
                    return ("correct" if correct else "structural_mismatch"), correct
                except Exception:
                    return "prediction_unsupported", False
            metric = "MultiSpider_official_structural_exact_match"
            provenance = {"reference_revision": MULTISPIDER_REV, "tables_sha256": TABLES_SHA256,
                          "foreign_keys": "official_build_foreign_key_map_from_json",
                          "nltk_version": importlib.metadata.version("nltk"), "nltk_resource": "punkt_tab/english",
                          "disable_value": official.DISABLE_VALUE, "disable_distinct": official.DISABLE_DISTINCT}
        else:
            normalize = turkish_normalizer(reference)
            def query(item, sql):
                return bounded_query(meta["databases"][item["db_id"]]["path"], sql,
                                     seconds, max_rows, ordered=True)
            def gold_check(item, sql):
                status, result = query(item, sql.strip(',.;'))
                expected[item["id"]] = result
                return status
            def compare(item, sql, prediction):
                status, result = query(item, normalize(prediction.strip(',.;')))
                if status != "ok":
                    return status, False
                correct = result == expected[item["id"]]
                return ("correct" if correct else "ordered_result_mismatch"), correct
            metric = "TURSpider_author_ordered_execution_match"
            provenance = {"reference_revision": TURSPIDER_REV, "evaluate_sha256": TURKISH_SHA256}
        records = evaluate_items(items, gold, predictions, gold_check, compare)
    valid = sum(r["correct"] is not None for r in records)
    correct = sum(r["correct"] is True for r in records)
    observed_ids = {r["id"] for r in items if predictions.get(r["id"], {}).get("status") == "ok"
                    and isinstance(predictions[r["id"]].get("sql"), str) and predictions[r["id"]]["sql"].strip()}
    observed_valid = sum(r["id"] in observed_ids and r["correct"] is not None for r in records)
    summary = {"metric": metric, "arm": manifest["arm"], "status": "COMPLETE" if len(observed_ids) == len(items) else "PARTIAL",
               "assigned": len(items), "observed": len(observed_ids), "valid_gold": valid,
               "evaluator_invalid": len(items) - valid, "observed_valid_gold": observed_valid, "correct": correct,
               "accuracy_on_valid_assigned": correct / valid if valid else None,
               "accuracy_on_valid_observed": correct / observed_valid if observed_valid else None,
               "counts": dict(Counter(r["status"] for r in records)), "text_decoder": DECODER,
               "sqlite_version": sqlite3.sqlite_version, "cohort_assigned": len(meta["ids"]),
               "query_deadline_seconds": seconds, "row_bound": max_rows,
               "cohort_sha256": digest(Path(cohort_dir) / "cohort.json"), "gold_sha256": meta["gold_sha256"],
               "source_sha256": meta["source_sha256"], **snapshot, **provenance}
    write_new(output, {"summary": summary, "items": records})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cohort", "run", "output", "source", "reference"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--english")
    parser.add_argument("--tables")
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--max-rows", type=int, default=100000)
    args = parser.parse_args()
    try:
        summary = score_author(args.cohort, args.run, args.output, source=args.source, reference=args.reference,
                               english=args.english, tables=args.tables, seconds=args.seconds, max_rows=args.max_rows)
    except Exception:
        # Exception strings from SQL parsers can contain private SQL or row data.
        print(json.dumps({"status": "error", "error": "author_metric_validation_or_evaluation_failed"}))
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
