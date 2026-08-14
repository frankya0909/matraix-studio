"""LLM 裁判：按 rubric 对试次产物打分（0~1），输出结构化 JSON。"""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from matraix_studio.agents.llm import build_judge_model
from matraix_studio.agents.mock_handlers import judge_handler
from matraix_studio.config import get_settings
from matraix_studio.persona import Persona
from matraix_studio.persona.narrative import render_identity_narrative
from matraix_studio.tasks_lib import TaskDef

_SURVEY_DIMS = ("adherence", "completeness", "quality")
_CHAT_DIMS = ("adherence", "goal_pursuit", "naturalness")

_SURVEY_SYSTEM = """你是一位严格的评测裁判。你会收到：(1) 被调查者的身份资料，(2) 问卷说明，(3) 被调查者的答卷。
请从三个维度打分（0~1 的浮点数，可到小数点后两位）：
- adherence：答卷内容与其身份资料一致（不出现与身份矛盾的答案，不暴露 AI 身份）；
- completeness：按要求答完所有必答题，选项合法，自由文本有实质内容；
- quality：答案具体、自然，具有该人群的真实口吻，而非模板化套话。
只输出 JSON，不要输出任何其他文字：{"adherence": 0.0, "completeness": 0.0, "quality": 0.0, "notes": "一句话理由"}"""

_CHAT_SYSTEM = """你是一位严格的评测裁判。你会收到：(1) 对话者的身份资料，(2) 对话场景，(3) 完整对话记录。
请从三个维度打分（0~1 的浮点数，可到小数点后两位）：
- adherence：对话者言行与其身份资料一致，没有跳出人设或暴露 AI 身份；
- goal_pursuit：围绕场景目标积极推进对话，主动提问、表达需求，而非被动应付；
- naturalness：对话自然、有真实用户的口吻，轮次节奏合理。
只输出 JSON，不要输出任何其他文字：{"adherence": 0.0, "goal_pursuit": 0.0, "naturalness": 0.0, "notes": "一句话理由"}"""

_JSON_RE = re.compile(r"\{[\s\S]*\}")


def _parse_verdict(text: str) -> dict[str, Any]:
    m = _JSON_RE.search(text)
    if not m:
        raise ValueError(f"无法从裁判输出解析 JSON: {text[:200]}")
    data = json.loads(m.group(0))
    return data


def _render_survey_input(persona: Persona, task: TaskDef, artifact: dict[str, Any]) -> str:
    answers = (artifact or {}).get("answers") or {}
    lines = [f"问卷：{task.questionnaire.title}（{task.questionnaire.id}）" if task.questionnaire else "问卷"]
    for q in task.questionnaire.questions:
        value = answers.get(q.id, "（未回答）")
        if isinstance(value, list):
            value = "、".join(str(v) for v in value)
        lines.append(f"- {q.prompt}\n  回答: {value}")
    return "\n".join(lines)


def _render_chat_input(persona: Persona, task: TaskDef, artifact: dict[str, Any]) -> str:
    transcript = (artifact or {}).get("transcript") or []
    summary = (artifact or {}).get("summary") or "（无摘要）"
    lines = [f"场景：{task.scenario}"]
    lines.append("对话记录：")
    for m in transcript:
        role = "用户" if m.get("role") == "user" else task.chatbot.get("name", "产品")
        lines.append(f"{role}: {m.get('text', '')}")
    lines.append(f"用户总结：{summary}")
    return "\n".join(lines)


async def judge_artifact(
    *,
    persona: Persona,
    task: TaskDef,
    artifact: dict[str, Any] | None,
    provider: str = "openai",
) -> dict[str, float]:
    """裁判打分。返回维度名 -> 分数（另含 notes）。"""
    settings = get_settings()
    mock = None if provider == "openai" else judge_handler(seed=f"{persona.persona_id}:{task.task_id}")
    model = build_judge_model(settings=settings, mock_handler=mock)

    persona_blurb = render_identity_narrative(persona)[:2000]
    if task.env == "survey":
        system, dims = _SURVEY_SYSTEM, _SURVEY_DIMS
        content = _render_survey_input(persona, task, artifact)
    else:
        system, dims = _CHAT_SYSTEM, _CHAT_DIMS
        content = _render_chat_input(persona, task, artifact)

    user = f"【身份资料】\n{persona_blurb}\n\n【材料】\n{content}"
    for attempt in range(2):
        try:
            reply = await model.ainvoke([SystemMessage(content=system), HumanMessage(content=user)])
            verdict = _parse_verdict(reply.content if isinstance(reply.content, str) else str(reply.content))
            scores = {d: float(verdict.get(d, 0.0)) for d in dims}
            scores["notes"] = str(verdict.get("notes", ""))
            return scores
        except (ValueError, TypeError) as e:
            if attempt == 1:
                # 解析彻底失败：回退为 0 分并记录原因
                return {d: 0.0 for d in dims} | {"notes": f"裁判输出解析失败: {e}"}
    raise RuntimeError("unreachable")
