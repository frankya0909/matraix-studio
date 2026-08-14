"""试次工具：问卷提交、对话收发。工具闭包捕获试次上下文（问卷定义/目标机器人/结果路径）。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- Survey ----

def make_submit_survey_tool(questions: list[dict[str, Any]], result_path: Path):
    """submit_survey_answers：校验并落盘问卷答案。"""
    by_id = {q["id"]: q for q in questions}

    @tool
    def submit_survey_answers(answers: dict[str, Any]) -> str:
        """Submit your answers for every question of the survey.

        Args:
            answers: Mapping of question id -> answer. Single-choice & likert: one option id
                     string. Multi-choice: list of option ids. Free text: a short string.
        """
        checked: dict[str, Any] = {}
        problems: list[str] = []
        for q in questions:
            qid = q["id"]
            value = answers.get(qid)
            if value is None or value == "":
                if q.get("required", True):
                    problems.append(f"{qid}: 缺少答案")
                continue
            qtype = q["type"]
            if qtype == "single_choice":
                if value not in [o["id"] for o in q.get("options", [])]:
                    problems.append(f"{qid}: 不是有效选项 id")
            elif qtype == "likert":
                if value not in [o["id"] for o in q.get("options", [])]:
                    problems.append(f"{qid}: 不是有效量表档位")
            elif qtype == "multi_choice":
                values = value if isinstance(value, list) else [value]
                if any(v not in [o["id"] for o in q.get("options", [])] for v in values):
                    problems.append(f"{qid}: 含无效选项 id")
            elif qtype == "free_text":
                if not isinstance(value, str) or len(value.strip()) < 2:
                    problems.append(f"{qid}: 自由文本过短")
            checked[qid] = value

        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(
            json.dumps({
                "answered_at": _now(),
                "answers": checked,
                "problems": problems,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if problems:
            return "以下问题未通过校验，请修正后重新提交：" + "; ".join(problems)
        return f"已提交全部 {len(checked)} 个问题的答案。"

    return submit_survey_answers


# ----------------------------------------------------------------- Chat ----

def make_chat_tools(
    *,
    target_bot: BaseChatModel,
    product_name: str,
    product_system_prompt: str,
    transcript: list[dict[str, Any]],
    result_path: Path,
):
    """send_chat_message / finish_chat：与"被测产品"机器人对话。"""

    @tool
    async def send_chat_message(text: str) -> str:
        """Send one chat message to the product.

        Args:
            text: Your message, exactly as you would write it in a chat window.
        """
        reply = await target_bot.ainvoke(
            [
                SystemMessage(content=product_system_prompt),
                *[HumanMessage(content=m["text"]) if m["role"] == "user" else AIMessage(content=m["text"])
                  for m in transcript],
                HumanMessage(content=text),
            ]
        )
        reply_text = reply.content if isinstance(reply.content, str) else str(reply.content)
        transcript.append({"role": "user", "text": text, "at": _now()})
        transcript.append({"role": "product", "text": reply_text, "at": _now()})
        return reply_text

    @tool
    def finish_chat(summary: str) -> str:
        """Finish the conversation.

        Args:
            summary: One line describing how the conversation went for you.
        """
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(
            json.dumps({"finished_at": _now(), "summary": summary, "transcript": transcript},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return f"对话结束：{summary}"

    return send_chat_message, finish_chat


def serialize_messages(messages: list[Any]) -> list[dict[str, Any]]:
    """把 LangChain 消息列表序列化为可入库的轨迹。"""
    out: list[dict[str, Any]] = []
    for m in messages:
        role = getattr(m, "type", None)
        if role == "tool":
            continue
        entry: dict[str, Any] = {"role": role, "content": m.content if isinstance(m.content, str) else ""}
        calls = getattr(m, "tool_calls", None)
        if calls:
            entry["tool_calls"] = [{"name": c["name"], "args": c.get("args", {})} for c in calls]
        out.append(entry)
    return out
