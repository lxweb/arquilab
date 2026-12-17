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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS study_marks (
                slug TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS resume (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                kind TEXT NOT NULL,
                ref TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                design_id TEXT PRIMARY KEY,
                bottleneck TEXT,
                error_rate REAL NOT NULL,
                p95_ms REAL NOT NULL,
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
        conn.execute("DELETE FROM runs WHERE design_id = ?", (design_id,))
        conn.execute(
            "DELETE FROM resume WHERE id = 1 AND kind = 'project' AND ref = ?",
            (design_id,),
        )
        return cur.rowcount > 0


def list_marks() -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT slug, status FROM study_marks").fetchall()
    return {row["slug"]: row["status"] for row in rows}


def mark_study(slug: str, status: str) -> str:
    with connect() as conn:
        row = conn.execute("SELECT status FROM study_marks WHERE slug = ?", (slug,)).fetchone()
        if row is not None and row["status"] == "resolved" and status != "resolved":
            return "resolved"
        conn.execute(
            """
            INSERT INTO study_marks (slug, status, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (slug, status, _now()),
        )
    return status


def get_resume() -> dict[str, str] | None:
    with connect() as conn:
        row = conn.execute("SELECT kind, ref FROM resume WHERE id = 1").fetchone()
    if row is None:
        return None
    return {"kind": row["kind"], "ref": row["ref"]}


def set_resume(kind: str, ref: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO resume (id, kind, ref, updated_at)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                kind = excluded.kind,
                ref = excluded.ref,
                updated_at = excluded.updated_at
            """,
            (kind, ref, _now()),
        )


def clear_resume() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM resume WHERE id = 1")


def save_run(design_id: str, bottleneck: str | None, error_rate: float, p95_ms: float) -> dict:
    cleaned = bottleneck.strip() if bottleneck else ""
    name = cleaned or None
    now = _now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO runs (design_id, bottleneck, error_rate, p95_ms, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(design_id) DO UPDATE SET
                bottleneck = excluded.bottleneck,
                error_rate = excluded.error_rate,
                p95_ms = excluded.p95_ms,
                updated_at = excluded.updated_at
            """,
            (design_id, name, error_rate, p95_ms, now),
        )
    return {"bottleneck": name, "error_rate": error_rate, "p95_ms": p95_ms, "updated_at": now}


def list_runs() -> dict[str, dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT design_id, bottleneck, error_rate, p95_ms, updated_at FROM runs"
        ).fetchall()
    return {
        row["design_id"]: {
            "bottleneck": row["bottleneck"],
            "error_rate": row["error_rate"],
            "p95_ms": row["p95_ms"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    }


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
