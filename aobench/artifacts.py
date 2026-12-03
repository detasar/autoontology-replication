"""Canonical artifacts and crash-visible, exclusive run journals."""
import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def write_new(path, value):
    path = Path(path)
    # Publish complete, fsynced bytes atomically without replacing an existing file.
    fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encoded(value))
            f.flush()
            os.fsync(f.fileno())
        os.link(temporary, path)
    finally:
        os.unlink(temporary)
    # Acceptance markers and manifests must survive a crash before work starts.
    fd = os.open(Path(path).parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_lines(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def unique(rows):
    out = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or key in out:
            raise ValueError("invalid or duplicate item ID")
        out[key] = row
    return out


class Journal:
    """One writer; persist started before a paid call. Unknown outcomes never retry implicitly."""
    def __init__(self, root, manifest, *, resume=False, retry_failed=False):
        self._mutex = threading.RLock()
        self._claimed = set()
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = self.root / ".writer.lock"
        self.fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            p = self.root / "manifest.json"
            if p.exists():
                if not resume or read_json(p) != manifest:
                    raise ValueError("resume manifest mismatch or --resume required")
            else:
                if any(self.root.iterdir()) and list(self.root.iterdir()) != [self.lock]:
                    raise ValueError("run directory is not empty")
                write_new(p, manifest)
            self.path = self.root / "events.jsonl"
            self.events = read_lines(self.path) if self.path.exists() else []
            self.latest = {}
            for event in self.events:
                key = event["id"]
                prev = self.latest.get(key)
                if event["status"] == "started":
                    if prev and (prev["status"] == "ok" or not event.get("explicit_retry")):
                        raise ValueError("invalid journal transition")
                elif not prev or prev["status"] != "started":
                    raise ValueError("orphan/duplicate journal outcome")
                self.latest[key] = event
            self.retry_failed = retry_failed
        except BaseException:
            self.close()
            raise

    def pending(self, key):
        with self._mutex:
            prev = self.latest.get(key)
            if prev is None:
                return True
            if prev["status"] == "ok":
                return False
            if not self.retry_failed:
                raise ValueError("failed/unknown outcome requires --retry-failed (may incur cost)")
            return True

    def claim(self, key):
        """Atomically fsync started before work; at most one claim per session.

        Even explicit retries apply only to attempts from earlier sessions.
        """
        with self._mutex:
            if key in self._claimed or not self.pending(key):
                return False
            self.append({"id": key, "status": "started", "explicit_retry": key in self.latest})
            self._claimed.add(key)
            return True

    def snapshot(self):
        with self._mutex:
            return {key: dict(row) for key, row in self.latest.items()}

    def append(self, row):
        with self._mutex:
            with self.path.open("ab") as f:
                f.write(encoded(row))
                f.flush()
                os.fsync(f.fileno())
            self.events.append(row)
            self.latest[row["id"]] = row

    def close(self):
        if getattr(self, "fd", None) is not None:
            os.close(self.fd)
            self.fd = None
            self.lock.unlink()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
