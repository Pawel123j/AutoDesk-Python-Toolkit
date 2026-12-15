from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import env_setting

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(env_setting("DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "toolkit.db"


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                action_type TEXT NOT NULL,
                file_name TEXT NOT NULL,
                details TEXT
            )
            """
        )
        connection.commit()


class HistoryStorageError(RuntimeError):
    """The history store exists in config but cannot be opened, read or written.

    Distinct from an empty history: callers must not show "no history" for it.
    """


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    try:
        init_db()
        connection = sqlite3.connect(DB_PATH)
    except (sqlite3.Error, OSError) as exc:
        raise HistoryStorageError("History storage is unavailable.") from exc
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    except sqlite3.Error as exc:
        raise HistoryStorageError("History storage is unavailable.") from exc
    finally:
        connection.close()


def add_history(action_type: str, file_name: str, details: dict[str, Any] | None = None) -> None:
    payload = json.dumps(details or {}, ensure_ascii=True)
    created_at = datetime.now(UTC).isoformat()
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO history (created_at, action_type, file_name, details)
            VALUES (?, ?, ?, ?)
            """,
            (created_at, action_type, file_name, payload),
        )
        connection.commit()


def fetch_history(limit: int = 100) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 250))
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, created_at, action_type, file_name, details
            FROM history
            ORDER BY datetime(created_at) DESC, id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()

    history: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["details"] = json.loads(item.get("details") or "{}")
        except json.JSONDecodeError:
            item["details"] = {}
        history.append(item)
    return history


def clear_history() -> None:
    with get_connection() as connection:
        connection.execute("DELETE FROM history")
        connection.commit()
