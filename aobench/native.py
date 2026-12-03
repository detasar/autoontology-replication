"""Thin in-process calls to the pinned catalog, compiler and ReAct agent."""
import contextvars
import hashlib
import importlib
import os
from pathlib import Path
import threading
import time
from .artifacts import digest, encoded, read_json
from .sqlite import connect, rows


def catalog_identity():
    host = os.environ.get("POSTGRES_HOST", "")
    name = os.environ.get("POSTGRES_DATABASE", "")
    if host not in {"127.0.0.1", "localhost", "::1"} or not name.startswith("aobench_"):
        raise ValueError("requires explicit loopback POSTGRES_HOST and dedicated aobench_* catalog")
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_PORT"):
        if not os.environ.get(key):
            raise ValueError("missing external POSTGRES configuration")
    port = int(os.environ["POSTGRES_PORT"])
    if not 1 <= port <= 65535:
        raise ValueError("invalid PostgreSQL port")
    return {"host": "loopback", "port": port, "database": name}


def physical_catalog_identity():
    """Verify the cached DAL engine and actual session, using ordinary read privileges."""
    from sqlalchemy import text
    from auto_ontology.dal.session import get_engine
    expected = catalog_identity()
    engine = get_engine()
    url = engine.url
    if (url.host not in {"localhost", "127.0.0.1", "::1"} or
            int(url.port or 5432) != expected["port"] or url.database != expected["database"]):
        raise ValueError("native engine configuration differs from requested catalog")
    with engine.connect() as pg:
        row = pg.execute(text("SELECT current_database(), oid, inet_server_addr()::text, "
                              "inet_server_port() FROM pg_database WHERE datname=current_database()")).one()
    if row[0] != expected["database"] or row[3] != expected["port"]:
        raise ValueError("native session differs from requested catalog")
    return {"database": row[0], "oid": row[1], "server_address": row[2], "server_port": row[3]}


CATALOG_TABLES = (
    "catalog_database", "catalog_schema", "catalog_table", "catalog_column", "column__foreign_key",
    "table__join", "term", "table__term", "term_family", "term__term_family", "column_attribute",
    "column_attribute__term", "column__has_attribute", "column__semantic_fk", "sql_attribute",
    "sql_attribute__term", "sql_attribute__sql", "sql_query", "sql_query__table", "sql_query__column",
    "custom_analysis", "custom_analysis__sql")
VECTOR_TABLES = ("data_objects_layer", "semantic_layer")


def validate_raw_catalog(*, empty=False):
    """Reject semantic material globally, including orphan edges and unassigned scopes."""
    from sqlalchemy import select, func, text
    from auto_ontology.dal import schema as s
    from auto_ontology.dal.session import get_engine
    names = CATALOG_TABLES if empty else CATALOG_TABLES[5:]
    with get_engine().connect().execution_options(isolation_level="REPEATABLE READ") as pg:
        pg.exec_driver_sql("SET TRANSACTION READ ONLY")
        for name in names:
            if pg.execute(select(func.count()).select_from(getattr(s, name))).scalar():
                raise ValueError("ingest requires an empty dedicated catalog" if empty else "raw catalog contains semantic material")
        for name in VECTOR_TABLES if empty else ("semantic_layer",):
            if pg.execute(text("SELECT to_regclass(:name)"), {"name": "vdb." + name}).scalar():
                if pg.execute(text("SELECT count(*) FROM vdb." + name)).scalar():
                    raise ValueError("raw catalog contains existing vectors" if empty else "raw catalog contains semantic vectors")


def connector(db_id, source):
    from auto_ontology.connectors.sqlite import SQLiteDatabase
    conn = SQLiteDatabase(source["path"])
    # Localized release stems need not equal official db_id. Catalog key is the official ID.
    conn._database_name = db_id
    return conn


def register_sources(meta):
    # The native compiler resolves profiling connectors through its registry.
    from auto_ontology.connectors import registry
    connections = [connector(k, v) for k, v in meta["databases"].items()]
    registry.get_connectors = lambda: connections
    import auto_ontology.connectors as package
    package.get_connectors = lambda: connections
    return connections


def missing_declared(expected, actual):
    """Keep source spelling in reports, match identifiers as SQLite does."""
    lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    canonical = lambda row: tuple(value.translate(lower) for value in row)
    present = {canonical(row) for row in actual}
    return {row for row in expected if canonical(row) not in present}


def declared_schema(ro):
    """Resolve declared FK endpoints using SQLite's ASCII identifier folding."""
    fold = lambda value: value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))
    names = [r[0] for r in ro.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")]
    tables = {fold(name): name for name in names}
    info = {}
    for name in names:
        quoted = '"' + name.replace('"', '""') + '"'
        info[name] = list(ro.execute(f"PRAGMA table_xinfo({quoted})"))
    columns = {(name, col[1]) for name in names for col in info[name] if col[6] != 1}
    pks = {(name, col[1]) for name in names for col in info[name] if col[5]}
    def column(table, value):
        return next(c[1] for c in info[table] if fold(c[1]) == fold(value))
    fks = set()
    for name in names:
        quoted = '"' + name.replace('"', '""') + '"'
        for _, seq, target, source_col, target_col, *_ in ro.execute(f"PRAGMA foreign_key_list({quoted})"):
            target = tables[fold(target)]
            if target_col is None:
                target_col = sorted((c for c in info[target] if c[5]), key=lambda c: c[5])[seq][1]
            fks.add((name, column(name, source_col), target, column(target, target_col)))
    return names, columns, pks, fks


def coverage(meta):
    """Source/catalog/vector and declared PK/FK coverage; no source values or SQL."""
    from sqlalchemy import select, text
    from auto_ontology.dal import schema as s
    from auto_ontology.dal.session import get_engine
    t, c, sc, db = s.catalog_table, s.catalog_column, s.catalog_schema, s.catalog_database
    report = {}
    with get_engine().connect() as pg:
        for db_id, source in meta["databases"].items():
            ro = connect(source["path"])
            try:
                names, source_columns, source_pks, source_fks = declared_schema(ro)
            finally:
                ro.close()
            table_rows = pg.execute(select(t.c.id, t.c.name, t.c.pk).select_from(t.join(sc).join(db)).where(db.c.name == db_id)).all()
            column_rows = pg.execute(select(c.c.id, t.c.name, c.c.name).select_from(c.join(t).join(sc).join(db)).where(db.c.name == db_id)).all()
            table_ids = [r[0] for r in table_rows]
            column_ids = [r[0] for r in column_rows]
            column_names = {(r[1], r[2]) for r in column_rows}
            pk_names = {(r[1], pk) for r in table_rows for pk in (r[2] or [])}
            by_id = {r[0]: (r[1], r[2]) for r in column_rows}
            fk = s.column__foreign_key
            fk_rows = pg.execute(select(fk.c.source_column_id, fk.c.target_column_id).where(fk.c.source_column_id.in_(column_ids))).all()
            # Only exact declared endpoints count; inferred semantic FKs are separate.
            fk_names = {(*by_id[src], *by_id[dst]) for src, dst in fk_rows if src in by_id and dst in by_id}
            missing_fks = missing_declared(source_fks, fk_names)
            term_tables = set(pg.execute(select(s.table__term.c.table_id).where(s.table__term.c.table_id.in_(table_ids))).scalars())
            vectors = {}
            for collection in ("data_objects_layer", "semantic_layer"):
                exists = pg.execute(text("SELECT to_regclass(:name)"), {"name": "vdb." + collection}).scalar()
                if exists:
                    # Names are fixed constants above, never input-derived SQL.
                    vectors[collection] = pg.execute(text('SELECT count(*) FROM vdb.' + collection + " WHERE database_name=:db"), {"db": db_id}).scalar()
                else:
                    vectors[collection] = 0
            report[db_id] = {"source_tables": len(names), "catalog_tables": len(table_rows),
                             "source_columns": len(source_columns), "catalog_columns": len(column_rows),
                             "source_pk_columns": len(source_pks), "missing_pk_columns": sorted(missing_declared(source_pks, pk_names)),
                             "source_fk_columns": len({r[:2] for r in source_fks}),
                             "source_fk_pairs": len(source_fks), "missing_fk_pairs": sorted(missing_fks),
                             "missing_fk_columns": sorted({r[:2] for r in missing_fks}),
                             "missing_tables": sorted(r[0] for r in missing_declared({(name,) for name in names}, {(r[1],) for r in table_rows})),
                             "missing_columns": sorted(missing_declared(source_columns, column_names)),
                             "semantic_tables": len(term_tables), "uncompiled_tables": sorted(r[1] for r in table_rows if r[0] not in term_tables),
                             "vectors": vectors}
    return report


def ingest(db_id, source):
    from auto_ontology.catalog import ingest_catalog
    from auto_ontology.utils.embedding_rows import CatalogEmbeddingRowsOp
    from auto_ontology.utils.embedding import batch_embed_chunks, get_embed_params
    from auto_ontology.vdb import get_data_vdb
    from auto_ontology.vdb.records import write_embedded_rows
    conn = connector(db_id, source)
    try:
        frames = ingest_catalog(conn)
        data = CatalogEmbeddingRowsOp(database_name=db_id)(frames)
        store = get_data_vdb(database_name=db_id, reset=False)
        expected = len(data)
        written = 0
        for chunk in batch_embed_chunks(data, get_embed_params(), label=db_id):
            # Explicit upsert handles resumed writes with deterministic upstream catalog IDs.
            from auto_ontology.vdb.records import to_vdb_records
            records = to_vdb_records(chunk)
            if not records or sum(len(part) for part in records) != len(chunk):
                raise RuntimeError("catalog embeddings incomplete")
            written += store.run(records, upsert=True)
        if written != expected or expected == 0:
            raise RuntimeError("catalog vector write coverage mismatch")
        return {"tables": len(frames[0]), "columns": len(frames[1]), "vectors_expected": expected, "vectors_written": written}
    finally:
        conn.close()


def compile_database(db_id):
    from auto_ontology.semantic.compile import run_semantic_compilation
    from auto_ontology.semantic.domain import DomainSummary
    return {"table_visits": run_semantic_compilation(db_id, domain_summary=DomainSummary())}


_episode = contextvars.ContextVar("aobench_episode", default=None)
_budget_installed = False
_budget_lock = threading.Lock()


def install_budgets():
    """Native upstream excludes submissions from SQL caps and allows a final extra tool.

    Count every dispatched tool and agent SQL (including submit) against study caps.
    Retrieval itself is unchanged; sibling count probes are disabled in runtime.
    """
    with _budget_lock:
        global _budget_installed
        if _budget_installed:
            return
        from auto_ontology.retrieval.text_to_sql.react import loop
        sql_tool = importlib.import_module("auto_ontology.retrieval.text_to_sql.react.run_sql")
        from auto_ontology.retrieval.text_to_sql.agents import sql_execution
        from auto_ontology.retrieval.text_to_sql import chat_sql
        original_draft = loop._submit_draft
        def submit_draft(ctx, draft, calls, trajectory):
            state = _episode.get()
            if state["tool_calls"] >= 10:
                return None
            if draft:
                state["tool_calls"] += 1
            return original_draft(ctx, draft, calls, trajectory)
        loop._submit_draft = submit_draft
        original_dispatch = loop._dispatch
        def dispatch(ctx, *args, **kwargs):
            state = _episode.get()
            if state["tool_calls"] >= 10:
                return "Tool-call budget exhausted.", None
            state["tool_calls"] += 1
            return original_dispatch(ctx, *args, **kwargs)
        original_execute = chat_sql.execute_chat_sql
        def execute(connector, sql, **kwargs):
            state = _episode.get()
            if state is not None:
                if state["sql_runs"] >= 4:
                    raise RuntimeError("SQL budget exhausted")
                state["sql_runs"] += 1
            return original_execute(connector, sql, **kwargs)
        loop._dispatch = dispatch
        chat_sql.execute_chat_sql = execute
        sql_tool.execute_chat_sql = execute
        sql_execution.execute_chat_sql = execute
        _budget_installed = True


def schema_dump(source):
    conn = connect(source["path"])
    try:
        return "\n".join(r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL ORDER BY name"))
    finally:
        conn.close()


def answer(item, source, arm):
    from auto_ontology.utils.llm_invoke import get_llm_client
    from .runtime import prose
    started = time.monotonic()
    if arm == "schema":
        from langchain_core.messages import SystemMessage, HumanMessage
        reply = get_llm_client().invoke([
            SystemMessage(content="Write one read-only SQLite SELECT query. Return only SQL, no markdown. Use the schema and official evidence provided."),
            HumanMessage(content=f"Schema:\n{schema_dump(source)}\nQuestion:\n{item['question']}\nEvidence:\n{item['evidence']}")])
        sql = prose(reply).strip()
        # Accept only a single fenced SQL block; arbitrary explanations are invalid predictions.
        if sql.startswith("```sql\n") and sql.endswith("```"):
            sql = sql[7:-3].strip()
        return {"sql": sql, "status": "ok" if sql else "empty", "seconds": time.monotonic()-started, "tool_calls": 0, "sql_runs": 0}
    install_budgets()
    from auto_ontology.retrieval.text_to_sql.react.context import ToolContext
    from auto_ontology.retrieval.text_to_sql.react.loop import run_episode
    conn = connector(item["db_id"], source)
    state = {"tool_calls": 0, "sql_runs": 0}
    token = _episode.set(state)
    try:
        ctx = ToolContext(connectors=[conn], database_name=item["db_id"], question=item["question"], can_run_queries=lambda: state["sql_runs"] < 4)
        result = run_episode(get_llm_client(), ctx, item["question"], evidence=item["evidence"], dialect="sqlite")
        return {"sql": result.submission.sql if result.submission else "", "status": "ok" if result.submission else result.reason,
                "seconds": time.monotonic()-started, **state, "native_tool_attempts": result.tool_calls}
    finally:
        _episode.reset(token)
        conn.close()


def catalog_fingerprint():
    """Commit catalog and retrieval values in one stable, read-only snapshot.

    JSONB gives typed, unambiguous rows; canonical JSON sorts nested object keys.
    Only the digest leaves this function. Vector rows include IDs, scope, metadata,
    content and the physical embedding values, even when counts are unchanged.
    """
    from sqlalchemy import text
    from auto_ontology.dal.session import get_engine
    h = hashlib.sha256()
    with get_engine().connect().execution_options(isolation_level="REPEATABLE READ") as pg:
        pg.exec_driver_sql("SET TRANSACTION READ ONLY")
        for name in CATALOG_TABLES:
            data = pg.execute(text(
                "SELECT to_jsonb(t) - ARRAY['connection','owner_id','created','pulled','last_seen'] "
                "FROM public." + name + " AS t")).scalars()
            h.update(encoded({"table": "public." + name}))
            for row in sorted(encoded(row) for row in data):
                h.update(row)
        for name in VECTOR_TABLES:
            h.update(encoded({"table": "vdb." + name}))
            if pg.execute(text("SELECT to_regclass(:name)"), {"name": "vdb." + name}).scalar():
                data = pg.execute(text("SELECT to_jsonb(t) || jsonb_build_object('embedding', embedding::text) "
                                       "FROM vdb." + name + " AS t")).scalars()
                for row in sorted(encoded(row) for row in data):
                    h.update(row)
    return h.hexdigest()
