"""CLI orchestration: each invocation owns one arm and one catalog."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.metadata
import os
from pathlib import Path
import sqlite3
import sys
import time
from . import UPSTREAM_REV
from .artifacts import Journal, digest, encoded, read_json, read_lines, write_new
from .datasets import cohort, prepare
from .local_inference import selected_profile, require_same_profile
from .runtime import EMBED_DIGEST, Receipts, install, resolve_upstream


def instrument_hash():
    h = hashlib.sha256()
    for p in sorted(Path(__file__).parent.glob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def validate_coverage(report, ids, *, semantic=False):
    if set(report) != set(ids):
        raise ValueError("catalog coverage assignment mismatch")
    for row in report.values():
        if any(row[key] for key in ("missing_tables", "missing_columns", "missing_pk_columns", "missing_fk_columns", "missing_fk_pairs")):
            raise ValueError("catalog source coverage incomplete")
        if semantic and (row["semantic_tables"] <= 0 or row["vectors"]["semantic_layer"] <= 0):
            raise ValueError("database has no usable semantic intervention")
        if not semantic and (row["semantic_tables"] or row["vectors"]["semantic_layer"]):
            raise ValueError("raw coverage contains semantic material")


def raw_acceptance(root, manifest, physical):
    return {**({"local_profile": manifest["local_profile"]} if "local_profile" in manifest else {}),
            "version": 1, "initially_empty": True,
            "manifest_sha256": digest(Path(root) / "manifest.json"),
            "ids": manifest["ids"], "catalog": manifest["catalog"], "physical_catalog": physical}


def validate_ingest(journal, manifest, physical):
    from . import native
    path = journal.root / "raw.accepted.json"
    expected = raw_acceptance(journal.root, manifest, physical)
    if path.exists():
        if read_json(path) != expected:
            raise ValueError("raw acceptance lineage mismatch")
        native.validate_raw_catalog()
        return
    if journal.events:
        raise ValueError("ingest attempts lack validated raw acceptance")
    native.validate_raw_catalog(empty=True)
    write_new(path, expected)


def validate_clone(journal, raw_root, manifest, meta, physical):
    """Accept once before compilation; every resume verifies immutable lineage."""
    from . import native
    raw_root = Path(raw_root)
    snapshot = read_json(raw_root / "catalog.json")
    raw_receipt = read_json(raw_root / "raw.accepted.json")
    if (manifest["catalog"]["database"] == raw_receipt["physical_catalog"]["database"] or
            physical["database"] == raw_receipt["physical_catalog"]["database"]):
        raise ValueError("ontology must use a distinct physical database_name")
    expected = {**({"local_profile": manifest["local_profile"]} if "local_profile" in manifest else {}),
                "version": 2, "validated": True,
                "raw_manifest_sha256": digest(raw_root / "manifest.json"),
                "raw_snapshot_sha256": digest(raw_root / "catalog.json"),
                "raw_catalog_sha256": snapshot["sha256"],
                "raw_coverage_sha256": digest(raw_root / "coverage.json"),
                "target_catalog": manifest["catalog"],
                "physical_catalog": physical,
                "raw_acceptance_sha256": digest(raw_root / "raw.accepted.json"),
                "target_manifest_sha256": digest(journal.root / "manifest.json")}
    path = journal.root / "clone.accepted.json"
    if path.exists():
        if read_json(path) != expected:
            raise ValueError("clone acceptance lineage mismatch")
        if journal.events:
            return
    if journal.events:
        raise ValueError("compile attempts lack validated clone acceptance")
    native.validate_raw_catalog()
    if native.catalog_fingerprint() != snapshot["sha256"]:
        raise ValueError("catalog contents differ from raw clone")
    if native.coverage(meta) != read_json(raw_root / "coverage.json"):
        raise ValueError("catalog coverage differs from raw clone")
    if not path.exists():
        write_new(path, expected)


def completed_build(root, operation, cohort_hash, database_ids):
    root = Path(root)
    meta = read_json(root / "manifest.json")
    if meta["operation"] != operation or meta["cohort_sha256"] != cohort_hash or meta["instrument_sha256"] != instrument_hash():
        raise ValueError("catalog build manifest mismatch")
    if meta["ids"] != sorted(database_ids):
        raise ValueError("catalog build database assignment mismatch")
    from .scoring import prediction_ledger
    _, latest = prediction_ledger(root)
    if set(latest) != set(meta["ids"]) or any(r["status"] != "ok" for r in latest.values()):
        raise ValueError("catalog build incomplete")
    coverage = read_json(root / "coverage.json")
    validate_coverage(coverage, meta["ids"], semantic=operation == "compile")
    if operation == "ingest":
        marker = read_json(root / "raw.accepted.json")
        physical = marker["physical_catalog"]
        if (marker != raw_acceptance(root, meta, physical) or
                physical["database"] != meta["catalog"]["database"]):
            raise ValueError("raw build acceptance mismatch")
    if operation == "compile":
        marker = read_json(root / "clone.accepted.json")
        if (marker["version"] != 2 or marker["validated"] is not True or
                marker["target_catalog"] != meta["catalog"] or
                marker["physical_catalog"]["database"] != meta["catalog"]["database"] or
                marker["target_manifest_sha256"] != digest(root / "manifest.json") or
                marker["raw_manifest_sha256"] != meta["build_manifest_sha256"] or
                marker.get("local_profile") != meta.get("local_profile")):
            raise ValueError("compiled build clone acceptance mismatch")
    return meta


def run_native(args):
    profile = selected_profile(args)
    args.upstream = resolve_upstream(args.upstream)
    from .native import catalog_identity
    identity = catalog_identity()
    meta, items = cohort(args.cohort)
    cohort_hash = digest(Path(args.cohort) / "cohort.json")
    build = None
    if args.operation == "answer" and args.arm == "schema" and meta["dataset"] != "bird":
        raise ValueError("schema control is registered for BIRD only")
    if args.operation == "compile":
        build = completed_build(args.raw_run, "ingest", cohort_hash, meta["databases"])
        if build["catalog"]["database"] == identity["database"]:
            raise ValueError("ontology must be a separate clone of the raw catalog")
    elif args.operation == "answer" and args.arm != "schema":
        build = completed_build(args.catalog_run, "ingest" if args.arm == "raw" else "compile", cohort_hash, meta["databases"])
        if build["catalog"] != identity:
            raise ValueError("answer catalog does not match build")
    if build is not None:
        require_same_profile(build, profile)
    if args.embedding_digest != EMBED_DIGEST:
        raise ValueError("coordinator embedding digest attestation differs from registered model")
    manifest = {"version": 1, "operation": args.operation, "arm": getattr(args, "arm", None), "catalog": identity,
                "cohort_sha256": cohort_hash, "inputs_sha256": meta["inputs_sha256"], "instrument_sha256": instrument_hash(),
                "ids": meta["ids"] if args.operation == "answer" else sorted(meta["databases"]),
                "workers": args.workers, "sql_timeout": args.sql_timeout, "max_rows": args.max_rows,
                "upstream_revision": UPSTREAM_REV, "embedding_digest_attested": args.embedding_digest,
                "database_image_attested": args.database_image,
                "build_manifest_sha256": digest(Path(args.raw_run if args.operation == "compile" else args.catalog_run) / "manifest.json") if build else None,
                "python": sys.version, "sqlite_version": sqlite3.sqlite_version,
                "dependencies": {name: importlib.metadata.version(name) for name in ("langchain-openai", "langchain-core", "openai", "langchain-postgres", "sqlalchemy")},
                "upstream_lock_sha256": digest(Path(args.upstream) / "uv.lock")}
    if profile:
        manifest["local_profile"] = profile.metadata()
    jobs = items if args.operation == "answer" else [{"id": db} for db in sorted(meta["databases"])]
    with Journal(args.output, manifest, resume=args.resume, retry_failed=args.retry_failed) as journal:
        pending = [job for job in jobs if journal.pending(job["id"])]
        receipts = Receipts(Path(args.output) / "receipts.jsonl")
        config = install(args.upstream, receipts, workers=args.workers, sql_timeout=args.sql_timeout, max_rows=args.max_rows, **({"local_profile": profile} if profile else {}))
        from . import native
        physical = native.physical_catalog_identity()
        # A build coverage snapshot is compared before generation; a coordinator must
        # additionally attest its template/dump clone lineage before compilation.
        if args.operation == "compile":
            validate_clone(journal, args.raw_run, manifest, meta, physical)
        elif build:
            marker_name = "raw.accepted.json" if args.arm == "raw" else "clone.accepted.json"
            if read_json(Path(args.catalog_run) / marker_name)["physical_catalog"] != physical:
                raise ValueError("answer physical catalog differs from build")
            if args.arm == "raw":
                native.validate_raw_catalog()
            current = native.coverage(meta)
            expected_snapshot = read_json(Path(args.raw_run if args.operation == "compile" else args.catalog_run) / "catalog.json")
            if native.catalog_fingerprint() != expected_snapshot["sha256"]:
                raise ValueError("catalog contents differ from build/clone")
            expected_path = Path(args.raw_run if args.operation == "compile" else args.catalog_run) / "coverage.json"
            expected = read_json(expected_path)
            if current != expected:
                raise ValueError("catalog coverage changed since build/clone")
        if args.operation == "ingest":
            validate_ingest(journal, manifest, physical)
        lock = __import__("threading").Lock()
        def process(job):
            key = job["id"]
            started = time.monotonic()
            with lock:
                journal.append({"id": key, "status": "started", "explicit_retry": key in journal.latest})
            try:
                if args.operation == "ingest":
                    result = native.ingest(key, meta["databases"][key])
                elif args.operation == "compile":
                    result = native.compile_database(key)
                    report = native.coverage({"databases": {key: meta["databases"][key]}})
                    result["coverage"] = report
                    try:
                        validate_coverage(report, [key], semantic=True)
                    except ValueError:
                        result["status"] = "intervention_unusable"
                else:
                    result = native.answer(job, meta["databases"][job["db_id"]], args.arm)
                outcome = {"id": key, "status": "ok", "seconds": time.monotonic()-started, **result}
            except Exception as exc:
                # Do not serialize exception bodies: providers may include prompt data.
                outcome = {"id": key, "status": "infrastructure_error", "error_type": type(exc).__name__, "seconds": time.monotonic()-started}
            with lock:
                journal.append(outcome)
        sources = native.register_sources(meta)
        try:
            # Build DBs sequentially: native compiler already fans out internally.
            if args.operation == "answer":
                if args.arm != "schema":
                    native.install_budgets()
                with ThreadPoolExecutor(max_workers=args.workers) as pool:
                    list(pool.map(process, pending))
            else:
                for job in pending:
                    process(job)
            if args.operation != "answer" and all(e["status"] == "ok" for e in journal.latest.values()):
                if args.operation == "ingest":
                    native.validate_raw_catalog()
                report = native.coverage(meta)
                validate_coverage(report, sorted(meta["databases"]), semantic=args.operation == "compile")
                snapshot = {"sha256": native.catalog_fingerprint()}
                snapshot_path = Path(args.output) / "catalog.json"
                if snapshot_path.exists():
                    if read_json(snapshot_path) != snapshot:
                        raise ValueError("catalog changed after completed build")
                else:
                    write_new(snapshot_path, snapshot)
                path = Path(args.output) / "coverage.json"
                if path.exists():
                    if read_json(path) != report:
                        raise ValueError("coverage snapshot changed; use a new run directory")
                else:
                    write_new(path, report)
            if args.operation != "answer" and any(e["status"] != "ok" for e in journal.latest.values()):
                attempt = len(read_lines(Path(args.output) / "events.jsonl"))
                write_new(Path(args.output) / f"coverage.partial.{attempt}.json", native.coverage(meta))
            count = sum(e["status"] == "ok" for e in journal.latest.values())
            return {"status": "COMPLETE" if count == len(jobs) else "PARTIAL", "planned": len(jobs), "completed": count, "failed_or_missing": len(jobs)-count}
        finally:
            for conn in sources:
                conn.close()


def parser():
    p = argparse.ArgumentParser(prog="python -m aobench")
    sub = p.add_subparsers(dest="operation", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--dataset", choices=["bird", "multispider", "turspider"], required=True)
    prep.add_argument("--source", required=True)
    prep.add_argument("--english")
    prep.add_argument("--full-eval-split", action="store_true")
    prep.add_argument("--db-root", required=True)
    prep.add_argument("--output", required=True)
    score = sub.add_parser("score")
    score.add_argument("--cohort", required=True)
    score.add_argument("--run", required=True)
    score.add_argument("--output", required=True)
    score.add_argument("--seconds", type=float, default=30)
    score.add_argument("--max-rows", type=int, default=100000)
    for op in ("ingest", "compile", "answer", "coverage"):
        c = sub.add_parser(op)
        c.add_argument("--cohort", required=True)
        c.add_argument("--output", required=True)
        c.add_argument("--local-profile", help="digest-pinned Ollama profile JSON")
        c.add_argument("--upstream", help="pinned checkout path (defaults to AO_UPSTREAM)")
        c.add_argument("--workers", type=int, default=1)
        c.add_argument("--sql-timeout", type=float, default=30)
        c.add_argument("--max-rows", type=int, default=100000)
        c.add_argument("--embedding-digest", required=True)
        c.add_argument("--database-image", required=True)
        c.add_argument("--resume", action="store_true")
        c.add_argument("--retry-failed", action="store_true")
        if op == "compile":
            c.add_argument("--raw-run", required=True)
        if op == "answer":
            c.add_argument("--arm", choices=["raw", "ontology", "schema"], required=True)
            c.add_argument("--catalog-run")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.operation == "prepare":
            result = prepare(args.dataset, args.source, args.db_root, args.output, args.english, full_eval_split=args.full_eval_split)
        elif args.operation == "score":
            from .scoring import score
            result = score(args.cohort, args.run, args.output, seconds=args.seconds, max_rows=args.max_rows)
        elif args.operation == "coverage":
            profile = selected_profile(args)
            from .native import catalog_identity, coverage, register_sources
            catalog_identity()
            meta, _ = cohort(args.cohort)
            install(args.upstream, Receipts(str(args.output) + ".receipts.jsonl"), workers=args.workers, sql_timeout=args.sql_timeout, max_rows=args.max_rows, **({"local_profile": profile} if profile else {}))
            sources = register_sources(meta)
            try:
                report = coverage(meta)
                write_new(args.output, {"coverage": report, "local_profile": profile.metadata()} if profile else report)
                result = {"status": "coverage_written"}
            finally:
                for conn in sources:
                    conn.close()
        else:
            if args.operation == "answer" and args.arm != "schema" and not args.catalog_run:
                raise ValueError("native answer requires --catalog-run")
            if not 1 <= args.workers <= 16 or args.sql_timeout <= 0 or args.max_rows <= 0:
                raise ValueError("invalid worker/deadline/row bound")
            result = run_native(args)
        if args.operation == "prepare":
            result = {k:v for k,v in result.items() if k != "ids"}
        print(encoded(result).decode(), end="")
        return 0 if result.get("status") != "PARTIAL" else 2
    except Exception as exc:
        # Only class name; no dataset rows, SQL, paths, key or transport body.
        print(encoded({"status": "error", "error": type(exc).__name__}).decode(), end="", file=sys.stderr)
        return 1
