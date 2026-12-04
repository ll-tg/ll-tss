from __future__ import annotations

from abc import ABC, abstractmethod
import json
from threading import RLock
from typing import Any

try:
    import libsql
except ImportError as exc:  # pragma: no cover
    libsql = None
    _LIBSQL_IMPORT_ERROR = exc
else:
    _LIBSQL_IMPORT_ERROR = None


class Storage(ABC):
    @abstractmethod
    def get(self, key: str) -> dict[str, Any]: ...

    @abstractmethod
    def set(self, key: str, value: dict[str, Any]) -> None: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...


class MemoryStorage(Storage):
    def __init__(self):
        self.data: dict[str, dict[str, Any]] = {}
        self.lock = RLock()

    def get(self, key: str) -> dict[str, Any]:
        with self.lock:
            return dict(self.data.get(key, {}))

    def set(self, key: str, value: dict[str, Any]) -> None:
        with self.lock:
            self.data[key] = dict(value)

    def delete(self, key: str) -> None:
        with self.lock:
            self.data.pop(key, None)


class LibSQLStorage(Storage):
    """Persistent FSM/session storage backed by the official libSQL Python client.

    `database` may be a local libSQL database path or a remote libSQL URL. For a
    remote database pass its auth token. The schema remains SQLite-compatible,
    but no sqlite3 module is used by this framework.
    """

    def __init__(self, database: str = "tssbot.db", auth_token: str = "", sync_url: str | None = None):
        if libsql is None:
            raise RuntimeError("Install the official libsql package: pip install libsql") from _LIBSQL_IMPORT_ERROR
        self.database = database
        self.auth_token = auth_token
        self.db = libsql.connect(database=database, auth_token=auth_token, sync_url=sync_url) if sync_url else libsql.connect(database=database, auth_token=auth_token)
        self.db.execute("CREATE TABLE IF NOT EXISTS tss_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.db.commit()
        self.lock = RLock()

    def get(self, key: str) -> dict[str, Any]:
        with self.lock:
            row = self.db.execute("SELECT value FROM tss_state WHERE key = ?", (key,)).fetchone()
            if not row:
                return {}
            raw = row[0] if not isinstance(row, dict) else row["value"]
            return json.loads(raw)

    def set(self, key: str, value: dict[str, Any]) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO tss_state(key,value) VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))
            self.db.commit()

    def delete(self, key: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM tss_state WHERE key = ?", (key,))
            self.db.commit()

    def close(self) -> None:
        self.db.close()


# Backward-compatible name for callers migrating from v0.7; implementation is libSQL.
SQLiteStorage = LibSQLStorage


class FSMContext:
    def __init__(self, storage: Storage, key: str):
        self.storage, self.key = storage, key

    @property
    def state(self) -> str | None:
        return self.storage.get(self.key).get("state")

    def set_state(self, state: str | None) -> None:
        value = self.storage.get(self.key)
        value["state"] = state
        self.storage.set(self.key, value)

    def update(self, **values: Any) -> None:
        value = self.storage.get(self.key)
        value.update(values)
        self.storage.set(self.key, value)

    def get_data(self) -> dict[str, Any]:
        return self.storage.get(self.key)
