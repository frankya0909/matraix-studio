"""Mock 模式的确定性 handler：无 API key 也能端到端跑通仿真（smoke/演示用）。

每个 handler 由试次图用试次上下文构造，输出由 (persona_id, 问题/轮次) 哈希决定，
因此同一次运行可复现，且不同 persona 答案不同。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from matraix_studio.agents.mock_model import make_tool_call

_FREE_TEXT_POOL = [
    "整体符合我的日常习惯，细节上希望能更灵活一些。",
    "功能不错，但我更在意价格是否划算。",
    "用起来比想象中简单，值得继续关注。",
    "我会推荐给身边的朋友试试。",
    "目前没有特别强烈的感受，保持观望。",
]

_CHAT_LINES = [
    "你好，我想先了解一下你们的产品。",
    "这个功能具体是怎么用的？",
    "价格方面有什么方案吗？",
    "听起来不错，还有其他优惠吗？",
    "好的，我大概明白了，谢谢你的介绍。",
]


def _h(*parts: Any) -> int:
    """稳定哈希 -> 0..999。"""
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return int(hashlib.md5(raw).hexdigest(), 16) % 1000


def _pick(options: list[str], seed: Any) -> str:
    return options[_h(seed) % len(options)]


def survey_agent_handler(persona_id: str, questions: list[dict[str, Any]], dimensions: dict[str, str]):
    """问卷 agent：第一轮提交答案，工具成功后收尾。"""

    def build_answers() -> dict[str, Any]:
        answers: dict[str, Any] = {}
        for q in questions:
            qid = q["id"]
            qtype = q["type"]
            options = q.get("options", [])
            if qtype == "single_choice" and options:
                answers[qid] = _pick([o["id"] for o in options], (persona_id, qid, "single"))
            elif qtype == "likert" and options:
                answers[qid] = _pick([o["id"] for o in options], (persona_id, qid, "likert"))
            elif qtype == "multi_choice" and options:
                ids = [o["id"] for o in options]
                answers[qid] = [ids[_h(persona_id, qid) % len(ids)], ids[_h(persona_id, qid, 1) % len(ids)]]
            else:
                answers[qid] = _FREE_TEXT_POOL[_h(persona_id, qid) % len(_FREE_TEXT_POOL)]
        return answers

    def handler(messages: list[BaseMessage]) -> BaseMessage:
        submitted = any(
            getattr(m, "type", None) == "tool"
            or (getattr(m, "type", None) == "ai" and getattr(m, "tool_calls", None))
            for m in messages
        )
        if submitted:
            return AIMessage(content="问卷已完成。")
        return make_tool_call("submit_survey_answers", {"answers": build_answers()}, "call_mock_1")

    return handler


def chat_agent_handler(persona_id: str, max_turns: int):
    """对话 agent：逐轮发消息，最后一轮结束对话。"""

    def handler(messages: list[BaseMessage]) -> BaseMessage:
        sent = sum(
            1 for m in messages
            if getattr(m, "type", None) == "ai" and getattr(m, "tool_calls", None)
        )
        finished = any(
            getattr(m, "type", None) == "ai"
            and any(c.get("name") == "finish_chat" for c in (getattr(m, "tool_calls", None) or []))
            for m in messages
        )
        if finished:
            return AIMessage(content="谢谢，再见。")
        if sent >= max_turns:
            return make_tool_call(
                "finish_chat",
                {"summary": "聊得不错，产品基本符合预期，会再考虑。"},
                f"call_mock_{sent + 1}",
            )
        line = _CHAT_LINES[sent % len(_CHAT_LINES)]
        return make_tool_call("send_chat_message", {"text": line}, f"call_mock_{sent + 1}")

    return handler


def judge_handler(seed: Any = None):
    """裁判：输出 JSON 打分。分数由输入内容哈希决定（0.72~0.96，可复现）。"""

    def handler(messages: list[BaseMessage]) -> BaseMessage:
        blob = "|".join(
            (m.content if isinstance(m.content, str) else "") for m in messages if getattr(m, "type", None) != "system"
        )
        h = _h(blob, seed)
        scores = {
            "adherence": round(0.72 + (h % 240) / 1000, 2),
            "completeness": round(0.74 + ((h // 7) % 220) / 1000, 2),
            "quality": round(0.70 + ((h // 13) % 260) / 1000, 2),
            "goal_pursuit": round(0.72 + ((h // 17) % 240) / 1000, 2),
            "naturalness": round(0.73 + ((h // 23) % 230) / 1000, 2),
            "notes": "（mock 裁判）",
        }
        return AIMessage(content=json.dumps(scores, ensure_ascii=False))

    return handler


def default_handler(messages: list[BaseMessage]) -> BaseMessage:  # noqa: ARG001
    return AIMessage(content="（mock 模式）")
