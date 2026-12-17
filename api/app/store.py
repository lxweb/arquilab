import json
import os
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from app.schemas import Design


def db_path() -> str:
    return os.environ.get("DATABASE_PATH", "/data/arquilab.db")


def connect() -> sqlite3.Connection:
    path = db_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS designs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                body TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def list_designs() -> list[Design]:
    with connect() as conn:
        rows = conn.execute("SELECT body FROM designs ORDER BY updated_at DESC").fetchall()
    return [Design.model_validate_json(row["body"]) for row in rows]


def get_design(design_id: str) -> Design | None:
    with connect() as conn:
        row = conn.execute("SELECT body FROM designs WHERE id = ?", (design_id,)).fetchone()
    if row is None:
        return None
    return Design.model_validate_json(row["body"])


def create_design(design: Design) -> Design:
    saved = design.model_copy(deep=True)
    saved.id = str(uuid4())
    saved.updated_at = _now()
    _write(saved)
    return saved


def update_design(design_id: str, design: Design) -> Design | None:
    if get_design(design_id) is None:
        return None
    saved = design.model_copy(deep=True)
    saved.id = design_id
    saved.updated_at = _now()
    _write(saved)
    return saved


def delete_design(design_id: str) -> bool:
    with connect() as conn:
        cur = conn.execute("DELETE FROM designs WHERE id = ?", (design_id,))
        return cur.rowcount > 0


def _write(design: Design) -> None:
    body = json.dumps(design.model_dump(mode="json"), ensure_ascii=False)
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO designs (id, name, body, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                body = excluded.body,
                updated_at = excluded.updated_at
            """,
            (design.id, design.name, body, design.updated_at),
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
