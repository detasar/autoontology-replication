"""Read-only SQLite boundary shared by native connectors and scoring."""
import sqlite3
import time
from pathlib import Path


class RowLimit(Exception):
    pass


class Deadline(Exception):
    pass


_PRAGMAS = {"table_info", "table_xinfo", "foreign_key_list", "index_list", "index_info", "index_xinfo", "database_list"}
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE}


def authorize(action, arg1, arg2, database, source):
    if action in _ALLOWED:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() not in {"load_extension", "writefile", "readfile", "eval"}:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and (arg1 or "").lower() in _PRAGMAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


class ReadConnection(sqlite3.Connection):
    timeout_s = 30.0

    def execute(self, sql, parameters=(), /):
        self.deadline = time.monotonic() + self.timeout_s
        self.set_progress_handler(lambda: int(time.monotonic() >= self.deadline), 1000)
        return super().execute(sql, parameters)


def connect(path, timeout_s=30.0):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or timeout_s <= 0:
        raise ValueError("invalid SQLite source or deadline")
    wal = path.with_name(path.name + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("SQLite source has a nonempty WAL; supply a standalone immutable copy")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, factory=ReadConnection, check_same_thread=False, timeout=min(5.0, timeout_s))
    # Do not call overridden execute until configuration is complete.
    sqlite3.Connection.execute(conn, "PRAGMA query_only=ON")
    conn.enable_load_extension(False)
    conn.timeout_s = timeout_s
    conn.set_authorizer(authorize)
    return conn


def rows(conn, sql, parameters=(), max_rows=100000):
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("empty SQL")
    try:
        cur = conn.execute(sql, parameters)
        if cur.description is None:
            raise ValueError("SQL did not return rows")
        result = cur.fetchmany(max_rows + 1)
        if len(result) > max_rows:
            raise RowLimit()
        return cur.description, result
    except sqlite3.OperationalError as exc:
        if "interrupted" in str(exc):
            raise Deadline() from None
        raise


def execute(path, sql, *, timeout_s=30.0, max_rows=100000, ordered=False, evaluator_text=False):
    conn = connect(path, timeout_s)
    try:
        if evaluator_text:
            conn.text_factory = lambda value: value.decode("utf-8", "surrogateescape")
        result = [tuple(row) for row in rows(conn, sql, max_rows=max_rows)[1]]
        return result if ordered else set(result)
    finally:
        conn.close()


def install_connector_guard(timeout_s=30.0, max_rows=100000):
    from auto_ontology.connectors.sqlite import SQLiteDatabase
    import pandas as pd

    def connection(self):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = connect(self._db_path, timeout_s)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
            with self._conns_lock:
                self._all_conns.append(conn)
        return conn

    def execute_native(self, sql, parameters=None, *, timeout_s=None):
        conn = self._conn
        old = conn.timeout_s
        conn.timeout_s = min(old, timeout_s) if timeout_s is not None else old
        try:
            description, result = rows(conn, sql, parameters or (), max_rows)
            return pd.DataFrame([tuple(r) for r in result], columns=[c[0] for c in description])
        finally:
            conn.timeout_s = old

    SQLiteDatabase._conn = property(connection)
    SQLiteDatabase.execute = execute_native
