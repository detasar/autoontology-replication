"""Read-only BIRD inference-edge coverage check over the frozen acquisition."""
import argparse
from pathlib import Path
import hashlib
import json
import sqlite3
import time
from collections import Counter

from psycopg import connect

RELATIONS = """
SELECT DISTINCT db.name, st.name, sc.name, dt.name, dc.name, f.use_in_join_paths
FROM column__semantic_fk AS f
JOIN catalog_column AS sc ON sc.id = f.column_id
JOIN catalog_table AS st ON st.id = sc.table_id
JOIN catalog_schema AS ss ON ss.id = st.schema_id
JOIN catalog_database AS db ON db.id = ss.database_id
JOIN column__has_attribute AS link ON link.attribute_id = f.attribute_id
JOIN catalog_column AS dc ON dc.id = link.column_id
JOIN catalog_table AS dt ON dt.id = dc.table_id
JOIN catalog_schema AS ds ON ds.id = dt.schema_id
WHERE ds.database_id = ss.database_id AND sc.id <> dc.id
  AND NOT EXISTS (
      SELECT 1 FROM column__foreign_key AS declared
      WHERE declared.source_column_id = sc.id AND declared.target_column_id = dc.id
  )
ORDER BY 1, 2, 3, 4, 5, 6
"""


def ident(value):
    return '"' + value.replace('"', '""') + '"'


def relation_key(row):
    return hashlib.sha256(json.dumps(["20261127", *row[:5]], ensure_ascii=False).encode()).hexdigest()


def check(path, edge):
    _, source_table, source_column, target_table, target_column, _ = edge
    st, sc, dt, dc = map(ident, (source_table, source_column, target_table, target_column))
    result = {"source_distinct_examined": None, "matching_values": None}
    deadline = time.monotonic() + 12
    sql = f"""
        WITH sampled AS (
            SELECT DISTINCT {sc} AS val FROM {st}
            WHERE {sc} IS NOT NULL ORDER BY {sc} LIMIT 1024
        )
        SELECT count(*),
               sum(CASE WHEN val IN (SELECT {dc} FROM {dt} WHERE {dc} IS NOT NULL) THEN 1 ELSE 0 END)
        FROM sampled
    """
    try:
        with sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True) as source:
            source.execute("PRAGMA query_only=ON")
            source.set_progress_handler(lambda: int(time.monotonic() > deadline), 1500)
            total, matched = source.execute(sql).fetchone()
    except sqlite3.Error as error:
        result["status"] = "timeout" if time.monotonic() > deadline else type(error).__name__
    else:
        result.update(source_distinct_examined=total, matching_values=matched or 0)
        result["status"] = ("no_source_values" if not total else "zero_sample_support" if not matched
                            else "full_sample_support" if matched == total else "partial_sample_support")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-port", type=int, default=64327)
    parser.add_argument("--db-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with connect(host="127.0.0.1", port=args.pg_port, user="postgres", dbname="aobench_bird_ontology") as pg:
        pg.execute("SET TRANSACTION READ ONLY")
        relations = pg.execute(RELATIONS).fetchall()
    selected = sorted(relations, key=relation_key)[:24]
    rows = []
    for edge in selected:
        db, st, sc, tt, tc, enabled = edge
        details = check(args.db_root / (db+".sqlite"), edge)
        rows.append({"database":db, "source_table":st, "source_column":sc,
                     "target_table":tt,"target_column":tc,"default_join_path":enabled, **details})
    report = {"audit": "finite distinct-value support in SQLite sources",
              "method": "first 1,024 distinct nonnull source values by SQLite ordering; target membership; 12s query deadline",
              "inferred_physical_pairs":len(relations), "sampled_pairs":len(rows),
              "counts":dict(Counter(x["status"] for x in rows)), "pairs":rows}
    with args.output.open("x") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps({k: report[k] for k in ("inferred_physical_pairs","sampled_pairs","counts")}))


if __name__ == "__main__":
    main()
