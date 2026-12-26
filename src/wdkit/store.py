"""Encrypted local store. The database file is unreadable without the key (SQLCipher, AES-256)."""
import json
import os
import re
import secrets
import threading
from pathlib import Path

import sqlcipher3.dbapi2 as sqlcipher

_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")


def load_key(data_dir: Path) -> str:
    """WDKIT_DB_KEY wins. Otherwise a random key is created once, readable only by this user."""
    if key := os.environ.get("WDKIT_DB_KEY"):
        return key
    path = data_dir / "store.key"
    if not path.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return path.read_text().strip()


class Store:
    def __init__(self, path: str | Path, key: str):
        self._lock = threading.RLock()
        self._db = sqlcipher.connect(str(path), check_same_thread=False, isolation_level=None)
        # PRAGMA takes no bound parameters, so quote by doubling.
        self._db.execute("PRAGMA key = '{}'".format(key.replace("'", "''")))
        self._db.row_factory = sqlcipher.Row
        self._db.execute("SELECT count(*) FROM sqlite_master")  # raises if the key is wrong

    def query(self, sql: str, params=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params=()) -> int:
        with self._lock:
            return self._db.execute(sql, params).rowcount

    def transaction(self):
        return _Transaction(self)

    def replace_table(self, name: str, rows: list[dict]) -> None:
        """Load a dataset snapshot. Nested values are stored as JSON text."""
        if not rows:
            raise ValueError(f"refusing to replace {name} with an empty snapshot")
        columns = list(rows[0])
        for ident in [name, *columns]:
            if not _NAME.match(ident):
                raise ValueError(f"unsafe identifier: {ident!r}")
        encode = lambda v: json.dumps(v) if isinstance(v, (dict, list)) else v  # noqa: E731
        with self.transaction():
            self._db.execute(f"DROP TABLE IF EXISTS {name}")
            self._db.execute(f"CREATE TABLE {name} ({', '.join(columns)})")
            self._db.executemany(
                f"INSERT INTO {name} VALUES ({', '.join('?' * len(columns))})",
                [tuple(encode(r[c]) for c in columns) for r in rows],
            )


class _Transaction:
    def __init__(self, store: Store):
        self.s = store

    def __enter__(self):
        self.s._lock.acquire()
        # Inside another transaction, join it: the outer one commits or rolls back everything.
        self.joined = self.s._db.in_transaction
        if not self.joined:
            self.s._db.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc_type, *_):
        try:
            if not self.joined:
                self.s._db.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.s._lock.release()
