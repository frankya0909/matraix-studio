"""存在性/格式校验：不依赖 LLM 的硬检查。"""

from __future__ import annotations

from typing import Any

from matraix_studio.tasks_lib import TaskDef


def check_survey_artifact(task: TaskDef, artifact: dict[str, Any] | None) -> dict[str, Any]:
    """问卷答案硬检查。artifact: {answers: {qid: value}}。"""
    questions = task.questionnaire.questions if task.questionnaire else []
    checks: list[dict[str, Any]] = []
    answers = (artifact or {}).get("answers") or {}
    for q in questions:
        value = answers.get(q.id)
        ok = value is not None and value != ""
        if q.type == "single_choice":
            valid = isinstance(value, str) and value in [o.id for o in q.options]
        elif q.type == "likert":
            valid = isinstance(value, str) and value in [o.id for o in q.options]
        elif q.type == "multi_choice":
            values = value if isinstance(value, list) else [value]
            valid = all(v in [o.id for o in q.options] for v in values) and len(values) > 0
        elif q.type == "free_text":
            valid = isinstance(value, str) and len(value.strip()) >= 2
        else:
            valid = ok
        checks.append({
            "question_id": q.id,
            "passed": bool(ok and valid),
            "detail": "回答有效" if (ok and valid) else ("未回答" if not ok else "格式无效"),
        })
    passed = sum(1 for c in checks if c["passed"])
    score = round(passed / len(checks), 3) if checks else 1.0
    return {
        "kind": "presence",
        "score": score,
        "total": len(checks),
        "passed": passed,
        "checks": checks,
    }


def check_chat_artifact(artifact: dict[str, Any] | None, max_turns: int) -> dict[str, Any]:
    """对话硬检查：有用户消息、有产品回复、有结束摘要。"""
    artifact = artifact or {}
    transcript = artifact.get("transcript") or []
    user_msgs = [m for m in transcript if m.get("role") == "user"]
    product_msgs = [m for m in transcript if m.get("role") == "product"]
    has_summary = bool((artifact.get("summary") or "").strip())
    checks = [
        {"key": "user_messages", "passed": len(user_msgs) > 0, "detail": f"{len(user_msgs)} 条用户消息"},
        {"key": "product_replies", "passed": len(product_msgs) > 0, "detail": f"{len(product_msgs)} 条产品回复"},
        {"key": "turn_limit", "passed": len(user_msgs) <= max_turns + 1, "detail": f"上限 {max_turns} 轮"},
        {"key": "summary", "passed": has_summary, "detail": "有结束摘要"},
    ]
    passed = sum(1 for c in checks if c["passed"])
    return {
        "kind": "presence",
        "score": round(passed / len(checks), 3),
        "total": len(checks),
        "passed": passed,
        "checks": checks,
    }
