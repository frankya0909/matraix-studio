"""可选适配器：从本地 Persona 1M DuckDB（999,847 人）采样。

启用方式：环境变量 PERSONA_1M_DB 指向 persona.duckdb（如 E:\\MatrAIx_Persona_1M\\persona.duckdb）。
未配置时该池为空；duckdb 不可用时不报错。
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from matraix_studio.config import get_settings


class OneMPool:
    """persona_wide / persona_long 两表之上的轻量采样器。"""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = Path(db_path or get_settings().persona_1m_db or "")
        self._con = None

    @property
    def available(self) -> bool:
        return self.db_path.is_file()

    def _conn(self):
        if self._con is None:
            import duckdb  # 延迟导入，未安装时不报错

            self._con = duckdb.connect(str(self.db_path), read_only=True)
        return self._con

    def count(self) -> int:
        if not self.available:
            return 0
        try:
            return int(self._conn().execute("SELECT COUNT(*) FROM persona_wide").fetchone()[0])
        except Exception:
            return 0

    def sample(self, n: int, seed: int | None = None) -> list[dict[str, Any]]:
        """随机采样 n 个 persona，返回 [{global_row_id, dimensions: {field_id: value}}]。"""
        if not self.available or n <= 0:
            return []
        if seed is not None:
            self._conn().execute("SELECT setseed(?)", [float(seed) / 2**31])
        # reservoir 采样比 USING SAMPLE 更稳（避免 duckdb 版本差异）
        rows = self._conn().execute(
            "SELECT global_row_id, source, display_name FROM persona_wide "
            "ORDER BY random() LIMIT ?", [n]
        ).fetchall()
        out: list[dict[str, Any]] = []
        for gid, source, display_name in rows:
            dims = self._dimensions_for(gid)
            if not dims:
                continue
            out.append({
                "persona_id": f"1m-{gid}",
                "global_row_id": int(gid),
                "display_name": display_name or f"Persona {gid}",
                "source": source or "synthetic",
                "dimensions": dims,
            })
        return out

    def _dimensions_for(self, global_row_id: int) -> dict[str, str]:
        rows = self._conn().execute(
            "SELECT field_id, value FROM persona_long WHERE global_row_id=? AND value IS NOT NULL",
            [global_row_id],
        ).fetchall()
        return {str(f): str(v) for f, v in rows}

    def close(self) -> None:
        if self._con is not None:
            try:
                self._con.close()
            except Exception:
                pass
            self._con = None


def sample_1m(n: int, seed: int | None = None) -> list[dict[str, Any]]:
    pool = OneMPool()
    try:
        return pool.sample(n, seed)
    finally:
        pool.close()


# 供调试
if __name__ == "__main__":
    rng = random.Random(42)
    people = sample_1m(3)
    for p in people:
        print(p["persona_id"], p["display_name"], len(p["dimensions"]), "dims")
