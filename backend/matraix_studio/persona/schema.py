"""维度目录：加载 persona/schema/dimensions.json（1290 维，43 个 category）。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from matraix_studio.config import get_settings

# 渲染身份叙事时视为"空值"的值（与原 MatrAIx persona_dimension_catalog 一致）
NULLISH = frozenset(
    {
        "",
        "none",
        "n/a",
        "na",
        "null",
        "undefined",
        "none notable",
        "not applicable",
        "prefer not to say",
        "no coding activity",
        "not a developer",
        "no interest",
        "unknown",
    }
)

# 外部数据源 dump 的维度前缀，渲染时跳过
EXCLUDE_PREFIXES = (
    "apple_primex_dimension_",
    "personahub_dimension_",
    "oasis_dimension_",
    "horizonbench_dimension_",
    "wildchat_",
    "pandora_",
    "personachat_",
    "synthetic_persona_chat_dimension_",
    "nemotron_",
    "wiki_",
)

EXCLUDE_CATEGORY_PREFIXES = ("External",)

# 分节：较早的分节在软截断时优先级更高（与原实现一致）
SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Identity", ("Demographic: Core", "Demographic: Cultural", "Demographic: Family", "Demographic: Life Events")),
    ("Career & education", ("Professional: Career", "Professional: Industry", "Learning: Academic", "Learning: Style")),
    ("Language & communication", ("Linguistic: Language", "Linguistic: Communication")),
    (
        "Personality & values",
        ("Personality: Big Five", "Personality: Character", "Personality: MBTI", "Personality: Relationships", "Values & Motivation", "Risk & Decision"),
    ),
    ("Current interaction state", ("State: Emotional", "Behavior: Time", "Behavior: Work")),
    ("Worldview", ("Worldview: Beliefs",)),
    (
        "Interests",
        ("Interests: Topics", "Interests: Hobbies", "Interests: Media", "Interests: Culture", "Interests: Sports", "Interests: Food"),
    ),
    (
        "Skills & expertise",
        ("Expertise: Domains", "Expertise: Skills", "Skills: Tools", "Skills: Programming"),
    ),
    (
        "Lifestyle & health",
        ("Health: Physical", "Health: Fitness", "Health: Lifestyle", "Behavior: Preferences", "Behavior: Habits"),
    ),
    ("Developer & AI", ("Developer:",)),
)

_STATE_IDS = frozenset(
    {
        "emotional_state", "intent", "query_complexity", "expertise_gap", "tone_expected",
        "trust_level", "safety_sensitivity", "time_pressure", "prior_context",
        "device_context", "modality_pref", "accessibility_needs",
    }
)


@dataclass(frozen=True)
class Dimension:
    id: str
    label: str
    category: str
    description: str
    values: tuple[str, ...]
    index: int
    phrase: str | None
    default_value: str | None


@dataclass(frozen=True)
class CategoryInfo:
    name: str
    count: int


@lru_cache(maxsize=1)
def load_dimension_catalog(path: str | None = None) -> dict[str, Dimension]:
    """加载维度目录，按 id 索引（进程内缓存）。"""
    p = Path(path) if path else get_settings().schema_path
    payload = json.loads(p.read_text(encoding="utf-8"))
    by_id: dict[str, Dimension] = {}
    for raw in payload["dimensions"]:
        dim = Dimension(
            id=raw["id"],
            label=raw.get("label") or raw["id"].replace("_", " "),
            category=raw.get("category") or "Other",
            description=raw.get("description") or "",
            values=tuple(raw.get("values") or []),
            index=int(raw.get("index") or 0),
            phrase=raw.get("phrase"),
            default_value=raw.get("defaultValue"),
        )
        by_id[dim.id] = dim
    return by_id


def category_infos() -> list[CategoryInfo]:
    """各 category 的维度数（供筛选 UI 分组展示）。"""
    counts: dict[str, int] = {}
    for dim in load_dimension_catalog().values():
        counts[dim.category] = counts.get(dim.category, 0) + 1
    return [CategoryInfo(name=k, count=v) for k, v in sorted(counts.items())]


def is_nullish(value: str | None) -> bool:
    return not value or value.strip().lower() in NULLISH


def is_excluded(dim_id: str, category: str) -> bool:
    if category.startswith(EXCLUDE_CATEGORY_PREFIXES):
        return True
    return dim_id.startswith(EXCLUDE_PREFIXES)


def section_for(category: str, dim_id: str) -> str:
    if dim_id in _STATE_IDS:
        return "Current interaction state"
    for heading, matchers in SECTIONS:
        for m in matchers:
            if category == m or (m.endswith(":") and category.startswith(m)):
                return heading
    return "Other attributes"


def dimension_options(dim_id: str) -> tuple[str, ...]:
    """某维度的可选值（供前端筛选器）。"""
    dim = load_dimension_catalog().get(dim_id)
    return dim.values if dim else ()


def persona_summary(dimensions: dict[str, str], max_items: int = 6) -> str:
    """用高优先级核心维度生成一句话人设摘要（列表/卡片展示用）。"""
    catalog = load_dimension_catalog()
    picked: list[str] = []
    preferred = ("age_bracket", "region", "gender_identity", "socioeconomic_band",
                 "role_function", "domain", "dominant_trait", "topic_technology")
    for dim_id in preferred:
        value = dimensions.get(dim_id)
        if value and not is_nullish(value) and not is_excluded(dim_id, catalog[dim_id].category):
            picked.append(value)
        if len(picked) >= max_items:
            break
    return " · ".join(picked) if picked else "（资料不完整）"
