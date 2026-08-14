"""Persona 加载：YAML 样本 -> Persona 数据类。

支持原 MatrAIx v2 schema（dimensions 扁平字典）与简化的 v1/v0 回退。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Persona:
    persona_id: str
    display_name: str
    dimensions: dict[str, str] = field(default_factory=dict)
    source: str = ""
    version: str = ""
    path: str = ""

    def to_dict(self) -> dict:
        return {
            "persona_id": self.persona_id,
            "display_name": self.display_name,
            "source": self.source,
            "version": self.version,
            "dimensions": self.dimensions,
        }


def _norm_id(persona_id: str | int | None, path: Path) -> str:
    if persona_id is not None:
        return str(persona_id).strip()
    stem = path.stem  # persona_0042 -> 0042
    return stem.split("_", 1)[1] if "_" in stem else stem


def load_persona(path: str | Path) -> Persona:
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"无效的 persona YAML：{p}")

    persona_id = _norm_id(raw.get("persona_id"), p)
    display_name = str(raw.get("display_name") or f"Persona {persona_id}")
    source = str(raw.get("source") or "")
    version = str(raw.get("version") or "")

    dimensions: dict[str, str] = {}
    if isinstance(raw.get("dimensions"), dict):
        # v2：扁平维度字典（当前主流）
        for k, v in raw["dimensions"].items():
            if v is not None:
                dimensions[str(k)] = str(v)
    else:
        # v1：域块回退
        for block in ("demographics", "psychology", "communication", "preferences", "behavior"):
            if isinstance(raw.get(block), dict):
                for k, v in raw[block].items():
                    if v is not None:
                        dimensions[str(k)] = str(v)

    return Persona(
        persona_id=persona_id,
        display_name=display_name,
        dimensions=dimensions,
        source=source,
        version=version,
        path=str(p),
    )


def load_personas(dataset_dir: str | Path) -> dict[str, Persona]:
    """加载目录下全部 persona_*.yaml，返回 {persona_id: Persona}。"""
    d = Path(dataset_dir)
    personas: dict[str, Persona] = {}
    if not d.is_dir():
        return personas
    for f in sorted(d.glob("persona_*.yaml")):
        persona = load_persona(f)
        personas[persona.persona_id] = persona
    return personas
