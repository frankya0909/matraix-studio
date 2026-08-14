"""SQLite 存储（aiosqlite）：仿真运行、试次、事件流。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from matraix_studio.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    task_id TEXT NOT NULL,
    env TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'created',
    created_at TEXT NOT NULL,
    finished_at TEXT,
    report_json TEXT,
    error TEXT,
    langsmith_url TEXT
);
CREATE TABLE IF NOT EXISTS trials (
    run_id TEXT NOT NULL,
    trial_id TEXT PRIMARY KEY,
    persona_id TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    env TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    rewards_json TEXT,
    result_json TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    error TEXT,
    langsmith_url TEXT
);
CREATE INDEX IF NOT EXISTS idx_trials_run ON trials(run_id);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, seq);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """进程内共享的存储实例（由 API 层持有）。"""

    def __init__(self, db_path=None) -> None:
        self.db_path = str(db_path or get_settings().db_path)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        await self._conn.executescript(_SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Store 未连接（先 await store.connect()）")
        return self._conn

    # ------------------------------------------------------------- runs ----

    async def create_run(self, run_id: str, name: str, task_id: str, env: str, config: dict[str, Any]) -> None:
        await self._db().execute(
            "INSERT INTO runs (run_id, name, task_id, env, config_json, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'created', ?)",
            (run_id, name, task_id, env, json.dumps(config, ensure_ascii=False), _now()),
        )
        await self._db().commit()

    async def update_run(self, run_id: str, *, status: str | None = None, report: dict[str, Any] | None = None,
                         error: str | None = None, langsmith_url: str | None = None) -> None:
        sets, params = [], []
        if status is not None:
            sets.append("status = ?"); params.append(status)
        if report is not None:
            sets.append("report_json = ?"); params.append(json.dumps(report, ensure_ascii=False))
        if error is not None:
            sets.append("error = ?"); params.append(error)
        if langsmith_url is not None:
            sets.append("langsmith_url = ?"); params.append(langsmith_url)
        if status in ("done", "error"):
            sets.append("finished_at = ?"); params.append(_now())
        if sets:
            params.append(run_id)
            await self._db().execute(f"UPDATE runs SET {', '.join(sets)} WHERE run_id = ?", params)
            await self._db().commit()

    async def get_run(self, run_id: str) -> dict[str, Any] | None:
        cur = await self._db().execute("SELECT * FROM runs WHERE run_id = ?", (run_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        return self._row_to_dict(row, ("run_id", "name", "task_id", "env", "config_json", "status",
                                       "created_at", "finished_at", "report_json", "error", "langsmith_url"))

    async def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        cur = await self._db().execute(
            "SELECT run_id, name, task_id, env, status, created_at, finished_at, langsmith_url, report_json "
            "FROM runs ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = await cur.fetchall()
        out = []
        for r in rows:
            item = {"run_id": r[0], "name": r[1], "task_id": r[2], "env": r[3], "status": r[4],
                    "created_at": r[5], "finished_at": r[6], "langsmith_url": r[7]}
            if r[8]:
                item["report"] = json.loads(r[8])
            out.append(item)
        return out

    # ----------------------------------------------------------- trials ----

    async def upsert_trial(self, run_id: str, trial: dict[str, Any]) -> None:
        await self._db().execute(
            "INSERT INTO trials (run_id, trial_id, persona_id, display_name, env, status, rewards_json, "
            "result_json, created_at, finished_at, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(trial_id) DO UPDATE SET status = excluded.status, rewards_json = excluded.rewards_json, "
            "result_json = excluded.result_json, finished_at = excluded.finished_at, error = excluded.error",
            (
                run_id, trial["trial_id"], trial.get("persona_id", ""), trial.get("display_name", ""),
                trial.get("env", ""), trial.get("status", "done"),
                json.dumps(trial.get("rewards") or {}, ensure_ascii=False),
                json.dumps(trial, ensure_ascii=False),
                _now(), _now(), trial.get("error"),
            ),
        )
        await self._db().commit()

    async def list_trials(self, run_id: str) -> list[dict[str, Any]]:
        cur = await self._db().execute(
            "SELECT result_json FROM trials WHERE run_id = ? ORDER BY created_at", (run_id,))
        rows = await cur.fetchall()
        return [json.loads(r[0]) for r in rows if r[0]]

    async def update_trial_langsmith(self, trial_id: str, url: str) -> None:
        await self._db().execute("UPDATE trials SET langsmith_url = ? WHERE trial_id = ?", (url, trial_id))
        await self._db().commit()

    # ----------------------------------------------------------- events ----

    async def append_event(self, run_id: str, type_: str, payload: dict[str, Any]) -> None:
        await self._db().execute(
            "INSERT INTO events (run_id, type, payload_json, ts) VALUES (?, ?, ?, ?)",
            (run_id, type_, json.dumps(payload, ensure_ascii=False), _now()),
        )
        await self._db().commit()

    async def list_events(self, run_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
        cur = await self._db().execute(
            "SELECT seq, type, payload_json, ts FROM events WHERE run_id = ? AND seq > ? ORDER BY seq",
            (run_id, after_seq))
        rows = await cur.fetchall()
        return [{"seq": r[0], "type": r[1], "payload": json.loads(r[2]), "ts": r[3]} for r in rows]

    @staticmethod
    def _row_to_dict(row: tuple, cols: tuple[str, ...]) -> dict[str, Any]:
        return {k: v for k, v in zip(cols, row)}
