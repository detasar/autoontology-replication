"""Isolated gold access and strict unordered-set execution match."""
from collections import Counter
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import sqlite3
import time
from .artifacts import digest, read_json, read_lines, unique, write_new
from .datasets import cohort
from .sqlite import Deadline, RowLimit, execute


def _query_child(pipe, path, sql, seconds, max_rows, ordered, evaluator_text):
    try:
        result = execute(path, sql, timeout_s=seconds, max_rows=max_rows,
                         ordered=ordered, evaluator_text=evaluator_text)
        pipe.send(("ok", result))
    except Deadline:
        pipe.send(("timeout", None))
    except RowLimit:
        pipe.send(("row_limit", None))
    except Exception:
        pipe.send(("invalid_sql", None))
    finally:
        pipe.close()


def bounded_query(path, sql, seconds=30.0, max_rows=100000, ordered=False, evaluator_text=True):
    if not isinstance(sql, str) or not sql.strip():
        return "empty", None
    if seconds <= 0 or max_rows < 1 or len(sql) > 1000000:
        return "invalid_sql", None
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_query_child, args=(child, path, sql, seconds, max_rows, ordered, evaluator_text))
    proc.start()
    child.close()
    try:
        # Wall ceiling also covers SQLite parse time. Startup gets a bounded allowance.
        if parent.poll(seconds + 2):
            try:
                return parent.recv()
            except EOFError:
                return "evaluator_error", None
        return "timeout", None
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(timeout=2)
        if proc.is_alive():
            proc.kill()
            proc.join()
        parent.close()


def prediction_snapshot(run):
    """Read exact bytes while holding the journal's exclusive writer lock."""
    root = Path(run)
    lock = root / ".writer.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        manifest_bytes = (root / "manifest.json").read_bytes()
        path = root / "events.jsonl"
        event_bytes = path.read_bytes() if path.exists() else b""
    finally:
        os.close(fd)
        lock.unlink()
    if event_bytes and not event_bytes.endswith(b"\n"):
        raise ValueError("incomplete prediction snapshot")
    manifest = json.loads(manifest_bytes)
    events = [json.loads(line) for line in event_bytes.splitlines()]
    latest = {}
    for event in events:
        key = event["id"]
        previous = latest.get(key)
        if key not in manifest["ids"]:
            raise ValueError("unknown prediction ID")
        if event["status"] == "started":
            if previous and (previous["status"] == "ok" or not event.get("explicit_retry")):
                raise ValueError("duplicate prediction attempt")
        elif not previous or previous["status"] != "started":
            raise ValueError("duplicate/orphan prediction")
        latest[key] = event
    return manifest, latest, {"run_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                              "predictions_sha256": hashlib.sha256(event_bytes).hexdigest(),
                              "predictions_bytes": len(event_bytes)}


def prediction_ledger(run):
    manifest, latest, _ = prediction_snapshot(run)
    return manifest, latest


def score(cohort_dir, run, output, *, seconds=30.0, max_rows=100000):
    meta, inputs = cohort(cohort_dir)
    gold_path = Path(cohort_dir) / "gold.jsonl"
    if digest(gold_path) != meta["gold_sha256"]:
        raise ValueError("gold digest mismatch")
    gold = unique(read_lines(gold_path))
    if list(gold) != meta["ids"] or any(gold[r["id"]]["db_id"] != r["db_id"] for r in inputs):
        raise ValueError("gold assignment mismatch")
    manifest, predictions, snapshot = prediction_snapshot(run)
    if manifest["operation"] != "answer" or manifest["cohort_sha256"] != digest(Path(cohort_dir) / "cohort.json") or manifest["ids"] != meta["ids"]:
        raise ValueError("run/cohort manifest mismatch")
    records = []
    for item in inputs:
        started = time.monotonic()
        key = item["id"]
        path = meta["databases"][item["db_id"]]["path"]
        gold_status, expected = bounded_query(path, gold[key]["sql"], seconds, max_rows, False, meta["dataset"] != "bird")
        pred = predictions.get(key)
        status, correct = "missing", False
        if gold_status != "ok":
            status = "evaluator_invalid_" + gold_status
            correct = None
        elif pred is None:
            status = "missing"
        elif pred["status"] == "started":
            status = "unknown_outcome"
        elif pred["status"] != "ok":
            status = "generation_" + pred["status"]
        else:
            status, actual = bounded_query(path, pred.get("sql", ""), seconds, max_rows, False, meta["dataset"] != "bird")
            if status == "ok":
                correct = actual == expected
                status = "correct" if correct else "result_mismatch"
        records.append({"id": key, "db_id": item["db_id"], "arm": manifest["arm"], "status": status, "correct": correct, "seconds": time.monotonic()-started})
    valid = sum(r["correct"] is not None for r in records)
    correct = sum(r["correct"] is True for r in records)
    generated = sum(p["status"] == "ok" and bool(p.get("sql")) for p in predictions.values())
    summary = {"status": "COMPLETE" if generated == len(inputs) and not any(r["status"] == "evaluator_error" for r in records) else "PARTIAL", "arm": manifest["arm"],
               "metric": "BIRD_unordered_set_execution_accuracy" if meta["dataset"] == "bird" else "single_DB_unordered_set_execution_match",
               "planned": len(inputs), "ids": meta['ids'], "attempted": len(predictions), "generated": generated, "missed": len(inputs)-generated,
               "valid_gold": valid, "evaluator_invalid": len(inputs)-valid, "correct": correct,
               "accuracy_on_valid_assigned": correct/valid if valid else None, "counts": dict(Counter(r["status"] for r in records)),
               "sqlite_version": sqlite3.sqlite_version, "query_deadline_seconds": seconds, "row_bound": max_rows,
               "text_decoder": "sqlite_default" if meta["dataset"] == "bird" else "utf8_surrogateescape_v1",
               "cohort_sha256": digest(Path(cohort_dir) / "cohort.json"), **snapshot}
    write_new(output, {"summary": summary, "items": records})
    return summary
