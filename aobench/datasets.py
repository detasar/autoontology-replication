"""Preparation is the sole data-reading boundary; answer artifacts whitelist fields."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from .artifacts import digest, encoded, read_json, read_lines, unique, write_new

REVISIONS = {"bird": "5b256b5a9c17478f06ed6912612e9a14d17065c8",
             "multispider": "8e159f59bf5ba1f4e89977cece36402f84925405",
             "turspider": "b01f5fc8608604aa2f96c1332110b7217bebe7ac"}
LABELS = {"bird": "BIRD", "multispider": "MultiSpider", "turspider": "TURSpider"}


def load(path, dataset):
    if dataset == "bird":
        return read_lines(path)
    if dataset == "turspider":
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f, delimiter="\t"))
    return read_json(path)


def source_id(row, index):
    return str(row.get("question_id", row.get("id", index)))


def resolve_db(root, db_id):
    root = Path(root).resolve(strict=True)
    if not isinstance(db_id, str) or not db_id or Path(db_id).name != db_id or db_id in {".", ".."}:
        raise ValueError("unsafe DB ID")
    choices = set()
    for ext in ("sqlite", "db", "sqlite3"):
        for candidate in (root / db_id / f"{db_id}.{ext}", root / f"{db_id}.{ext}"):
            if candidate.exists():
                real = candidate.resolve(strict=True)
                if not real.is_relative_to(root) or not real.is_file():
                    raise ValueError("SQLite path escaped root")
                choices.add(real)
    if not choices and (root / db_id).is_dir():
        # Localized TURSpider releases can use a different Unicode file stem.
        for candidate in (root / db_id).iterdir():
            if candidate.suffix in {".sqlite", ".sqlite3", ".db"}:
                real = candidate.resolve(strict=True)
                if not real.is_relative_to(root) or not real.is_file():
                    raise ValueError("SQLite path escaped root")
                choices.add(real)
    if len(choices) != 1:
        raise ValueError("missing or ambiguous SQLite source")
    return choices.pop()


def prepare(dataset, source, db_root, output, english=None, *, full_eval_split=False):
    raw = load(source, dataset)
    if not isinstance(raw, list) or not raw:
        raise ValueError("expected nonempty official rows")
    paired = None
    if dataset == "multispider":
        if english is None:
            raise ValueError("MultiSpider requires English counterpart")
        paired = load(english, dataset)
        if len(paired) != len(raw):
            raise ValueError("EN/ES count mismatch")
    items, gold, groups, seen = [], [], defaultdict(list), set()
    for index, row in enumerate(raw):
        sid = source_id(row, index)
        if sid in seen:
            raise ValueError("duplicate source ID")
        seen.add(sid)
        db = row["db_id"]
        query = row["SQL" if dataset == "bird" else "query"]
        if not isinstance(query, str) or not query.strip():
            raise ValueError("missing official SQL")
        if paired is not None:
            en = paired[index]
            if (source_id(en, index), en["db_id"], en["query"]) != (sid, db, query):
                raise ValueError("EN/ES ID, DB or exact SQL mismatch")
        groups[db].append((sid, index, row, query))
    for db in sorted(groups):
        group = groups[db]
        anchors = set()
        if dataset != "bird":
            ranked = sorted(group, key=lambda r: (hashlib.sha256(f"20261127:{LABELS[dataset]}:{r[0]}".encode()).hexdigest(), r[0]))[:8]
            anchors = {r[0] for r in ranked}
            if not full_eval_split:
                group = ranked
        for sid, index, row, query in group:
            langs = [("en" if dataset == "bird" else "tr" if dataset == "turspider" else "es", row)]
            if paired is not None and sid in anchors:
                langs.append(("en", paired[index]))
            for lang, localized in langs:
                key = f"{LABELS[dataset]}:{sid}:{lang}"
                question = localized["question"]
                evidence = localized.get("evidence", "") if dataset == "bird" else ""
                if not isinstance(question, str) or not isinstance(evidence, str):
                    raise ValueError("question/evidence must be text")
                items.append({"id": key, "db_id": db, "question": question, "evidence": evidence})
                gold.append({"id": key, "db_id": db, "sql": query})
    unique(items)
    databases = {}
    for db in sorted(groups):
        path = resolve_db(db_root, db)
        databases[db] = {"path": str(path), "sha256": digest(path), "stem": path.stem}
    out = Path(output)
    out.mkdir(parents=True, exist_ok=False)
    for name, content in (("inputs.jsonl", items), ("gold.jsonl", gold)):
        p = out / name
        p.write_bytes(b"".join(encoded(r) for r in content))
        p.chmod(0o444)
    manifest = {"version": 1, "dataset": dataset, "registered_revision": REVISIONS[dataset], "dataset_label": LABELS[dataset], "selection": "20261127:<dataset label>:<source ID>",
                "full_eval_split": full_eval_split,
                "language_counts": dict((lang, sum(r["id"].endswith(":" + lang) for r in items)) for lang in sorted({r["id"].rsplit(":", 1)[1] for r in items})),
                "source_sha256": digest(source), "english_sha256": digest(english) if english else None,
                "inputs_sha256": digest(out / "inputs.jsonl"), "gold_sha256": digest(out / "gold.jsonl"),
                "ids": [r["id"] for r in items], "counts": dict((db, sum(r["db_id"] == db for r in items)) for db in databases),
                "databases": databases}
    write_new(out / "cohort.json", manifest)
    (out / "cohort.json").chmod(0o444)
    return {"status": "prepared", "assigned": len(items), "databases": len(databases), "language_counts": manifest["language_counts"], "ids": manifest["ids"]}


def cohort(root):
    root = Path(root)
    meta = read_json(root / "cohort.json")
    if digest(root / "inputs.jsonl") != meta["inputs_sha256"]:
        raise ValueError("input digest mismatch")
    inputs = read_lines(root / "inputs.jsonl")
    unique(inputs)
    if [r["id"] for r in inputs] != meta["ids"] or any(set(r) != {"id", "db_id", "question", "evidence"} for r in inputs):
        raise ValueError("input whitelist/assignment mismatch")
    for db in meta["databases"].values():
        if digest(db["path"]) != db["sha256"]:
            raise ValueError("SQLite digest mismatch")
    return meta, inputs
