"""Persona 池与采样：过滤 + 随机 / 分层采样（与原 persona_strategy.json 语义对齐）。"""

from __future__ import annotations

import random
from typing import Any

from matraix_studio.config import get_settings
from matraix_studio.persona.loader import Persona, load_personas
from matraix_studio.persona.onemillion import OneMPool


class PersonaPool:
    """内置 dev-sample（200 个 YAML）+ 可选 1M DuckDB。"""

    def __init__(self) -> None:
        self.personas: dict[str, Persona] = load_personas(get_settings().persona_pool_dir)
        self._1m = OneMPool()

    @property
    def sources(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        if self.personas:
            entries.append({
                "id": "matraix-persona-dev-sample",
                "name": "Dev Sample（内置）",
                "count": len(self.personas),
                "editable": True,
            })
        n1m = self._1m.count()
        if n1m:
            entries.append({
                "id": "matraix-persona-1m",
                "name": "Persona 1M（本地 DuckDB）",
                "count": n1m,
                "editable": False,
            })
        return entries

    def all(self) -> list[Persona]:
        return sorted(self.personas.values(), key=lambda p: p.persona_id)

    def get(self, persona_id: str) -> Persona | None:
        return self.personas.get(persona_id)

    def filtered(self, filters: dict[str, list[str]] | None) -> list[Persona]:
        """按维度过滤 dev-sample。filters: {dim_id: [允许的值, ...]}（AND 语义）。"""
        out = []
        for persona in self.personas.values():
            ok = True
            for dim_id, values in (filters or {}).items():
                v = persona.dimensions.get(dim_id)
                if v not in values:
                    ok = False
                    break
            if ok:
                out.append(persona)
        return out


def _sample_stratified(personas: list[Persona], n: int, fields: list[str], rng: random.Random) -> list[Persona]:
    """分层采样：按字段组合分桶，每桶尽量均分（equalTotal 语义）。"""
    buckets: dict[tuple, list[Persona]] = {}
    for p in personas:
        key = tuple(p.dimensions.get(f, "(未指定)") for f in fields)
        buckets.setdefault(key, []).append(p)

    selected: list[Persona] = []
    keys = list(buckets.keys())
    if not keys:
        return []
    # 逐轮各桶取一个，直到满额
    while len(selected) < n:
        progressed = False
        rng.shuffle(keys)
        for key in keys:
            bucket = buckets[key]
            if bucket:
                selected.append(bucket.pop(rng.randrange(len(bucket))))
                progressed = True
                if len(selected) >= n:
                    break
        if not progressed:
            break
    return selected


def sample_personas(
    pool: PersonaPool,
    n: int,
    seed: int | None = 42,
    mode: str = "random",
    fields: list[str] | None = None,
    filters: dict[str, list[str]] | None = None,
    use_1m: bool = False,
) -> list[dict[str, Any]]:
    """采样入口。返回 persona dict 列表（1M 来源直接返回 dict，dev-sample 转 dict）。

    mode: "random" | "stratified"（分层需提供 fields）
    """
    rng = random.Random(seed)
    if use_1m and pool._1m.available:
        sampled = pool._1m.sample(n, seed)
        # 1M 池无过滤路径（长表过滤留待扩展），采样后客户端过滤
        if filters:
            sampled = [
                p for p in sampled
                if all(p["dimensions"].get(d) in vs for d, vs in filters.items())
            ]
        return sampled[:n]

    personas = pool.filtered(filters)
    if not personas:
        return []
    if mode == "stratified" and fields:
        picked = _sample_stratified(personas, n, fields, rng)
    else:
        picked = rng.sample(personas, min(n, len(personas)))
    return [p.to_dict() for p in picked]
