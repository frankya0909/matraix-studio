"""身份叙事渲染：persona 维度字典 -> 直接身份风格的 markdown 段落。

沿用原 MatrAIx 注入契约：
  - Persona 是身份（who），任务指令是任务（what），两者分开注入；
  - 文本必须读作直接身份 —— 绝不出现"模拟""角色扮演""persona ID"等元语言。
"""

from __future__ import annotations

from collections import defaultdict

from matraix_studio.persona.schema import (
    SECTIONS,
    is_excluded,
    is_nullish,
    load_dimension_catalog,
    section_for,
)


def _label_for(dim_id: str, meta) -> str:
    if meta is not None and meta.label:
        return meta.label.strip()
    return dim_id.replace("_", " ")


def render_dimension_sections(dimensions: dict[str, str]) -> list[str]:
    """把维度字典渲染为分节 markdown 块（空维度自动跳过）。"""
    catalog = load_dimension_catalog()
    by_section: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for dim_id, value in dimensions.items():
        if is_nullish(value):
            continue
        meta = catalog.get(dim_id)
        if meta is not None:
            if is_excluded(dim_id, meta.category):
                continue
            # 值等于 schema 默认值时视为未指定，跳过（与原实现一致）
            if meta.default_value:
                defaults = meta.default_value if isinstance(meta.default_value, (list, tuple)) else [meta.default_value]
                if value.strip().lower() in {str(d).strip().lower() for d in defaults}:
                    continue
            label = meta.label
            section = section_for(meta.category, dim_id)
        else:
            label = dim_id.replace("_", " ")
            section = "Other attributes"
        by_section[section].append((label, str(value).strip()))

    blocks: list[str] = []
    for heading, _ in SECTIONS:
        items = by_section.get(heading)
        if items:
            blocks.append(_format_section(heading, items))
    others = by_section.get("Other attributes")
    if others:
        blocks.append(_format_section("Other attributes", others))
    return blocks


def _format_section(heading: str, items: list[tuple[str, str]]) -> str:
    lines = [f"### {heading}"]
    lines += [f"- {label}: {value}" for label, value in items]
    return "\n".join(lines)


def render_identity_narrative(persona, instruction: str | None = None) -> str:
    """完整身份叙事（system 通道）。可选附加任务指令（任务置于身份之后）。"""
    display_name = persona.display_name if persona.display_name else f"Persona {persona.persona_id}"
    sections = render_dimension_sections(persona.dimensions)
    body = "\n\n".join(sections) if sections else "- （公开资料有限）"

    text = f"You are {display_name}. You are a real person, not an AI assistant.\n\n{body}"
    if instruction:
        text += f"\n\n## Task instruction\n{instruction}"
    return text
