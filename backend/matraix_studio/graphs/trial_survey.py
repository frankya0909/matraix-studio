"""Survey 试次图：persona 深度智能体完成问卷 → 硬校验 → LLM 裁判。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from matraix_studio.agents.llm import build_chat_model
from matraix_studio.agents.mock_handlers import survey_agent_handler
from matraix_studio.agents.persona_agent import build_persona_deep_agent
from matraix_studio.agents.prompts import survey_agent_instruction, survey_system_prompt
from matraix_studio.agents.tools import make_submit_survey_tool, serialize_messages
from matraix_studio.graphs.state import TrialResult, TrialState
from matraix_studio.persona import Persona
from matraix_studio.tasks_lib import TaskDef
from matraix_studio.verify import check_survey_artifact, judge_artifact

TRIAL_TIMEOUT_SEC = 600


def _build_state(spec: dict[str, Any]) -> TrialState:
    return {
        "spec": spec,
        "persona": None,
        "agent": None,
        "messages": [],
        "artifact": None,
        "checks": None,
        "rewards": {},
        "error": None,
    }


async def instantiate(state: TrialState) -> dict[str, Any]:
    """实例化 persona 深度智能体（身份注入 + 问卷工具）。"""
    writer = get_stream_writer()
    spec = state["spec"]
    task = TaskDef.model_validate(spec["task"])
    persona = Persona(**{k: v for k, v in spec["persona"].items() if k in Persona.__dataclass_fields__})
    output_dir = Path(spec["output_dir"])

    writer({
        "type": "trial_start",
        "trial_id": spec["trial_id"],
        "persona_id": persona.persona_id,
        "display_name": persona.display_name,
        "env": task.env,
    })

    if task.questionnaire is None:
        raise ValueError("survey 任务缺少 questionnaire")

    mock = None if spec["provider"] == "openai" else survey_agent_handler(
        persona.persona_id, [q.model_dump() for q in task.questionnaire.questions], persona.dimensions
    )
    model = build_chat_model(model=spec["model_name"], mock_handler=mock)
    submit_tool = make_submit_survey_tool(
        [q.model_dump() for q in task.questionnaire.questions],
        output_dir / "survey_result.json",
    )
    agent = build_persona_deep_agent(
        model=model,
        system_prompt=survey_system_prompt(persona),
        tools=[submit_tool],
        output_dir=output_dir,
        agent_name=f"persona-{persona.persona_id}",
    )
    return {
        "persona": persona,
        "agent": agent,
    }


async def run_agent(state: TrialState) -> dict[str, Any]:
    """运行 deep agent 完成问卷。"""
    spec = state["spec"]
    task = TaskDef.model_validate(spec["task"])
    agent = state["agent"]
    output_dir = Path(spec["output_dir"])
    instruction = survey_agent_instruction(task.questionnaire.title, len(task.questionnaire.questions))
    try:
        final = await asyncio.wait_for(
            agent.ainvoke(
                {"messages": [HumanMessage(content=instruction)]},
                config={
                    "recursion_limit": 60,
                    "run_name": f"trial-{spec['trial_id']}",
                    "metadata": {
                        "matraix_run_id": spec["run_id"],
                        "matraix_trial_id": spec["trial_id"],
                        "persona_id": state["persona"].persona_id,
                        "task_id": task.task_id,
                        "env": task.env,
                    },
                },
            ),
            timeout=TRIAL_TIMEOUT_SEC,
        )
        trajectory = serialize_messages(final.get("messages", []))
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}", "messages": []}

    result_path = output_dir / "survey_result.json"
    artifact: dict[str, Any] | None = None
    if result_path.is_file():
        artifact = json.loads(result_path.read_text(encoding="utf-8"))
    if artifact is None:
        return {"error": "agent 未调用 submit_survey_answers，无问卷产物", "messages": trajectory}
    return {"artifact": artifact, "messages": trajectory}


async def verify(state: TrialState) -> dict[str, Any]:
    """硬校验 + LLM 裁判 → rewards。"""
    spec = state["spec"]
    task = TaskDef.model_validate(spec["task"])
    checks = check_survey_artifact(task, state.get("artifact"))
    judge_scores: dict[str, float] = {}
    try:
        judge_scores = await judge_artifact(
            persona=state["persona"], task=task, artifact=state.get("artifact"), provider=spec["provider"]
        )
    except Exception as e:  # noqa: BLE001
        judge_scores = {"adherence": 0.0, "completeness": 0.0, "quality": 0.0, "notes": f"裁判失败: {e}"}

    weights = task.rubric.weights or {"adherence": 0.4, "completeness": 0.3, "quality": 0.3}
    overall = sum(judge_scores.get(d, 0.0) * w for d, w in weights.items())
    rewards = {
        **judge_scores,
        "presence": checks["score"],
        "overall": round(overall, 3),
    }
    return {"checks": checks, "rewards": rewards}


def _finish(state: TrialState) -> TrialResult:
    spec = state["spec"]
    persona = state["persona"]
    status = "error" if state.get("error") else "done"
    return {
        "trial_id": spec["trial_id"],
        "persona_id": persona.persona_id if persona else spec["persona"]["persona_id"],
        "persona": spec["persona"],
        "display_name": persona.display_name if persona else spec["persona"].get("display_name", ""),
        "status": status,
        "env": "survey",
        "artifact": state.get("artifact"),
        "trajectory": state.get("messages") or [],
        "checks": state.get("checks"),
        "rewards": state.get("rewards") or {},
        "error": state.get("error"),
    }


def build_survey_trial_graph():
    builder = StateGraph(TrialState)
    builder.add_node("instantiate", instantiate)
    builder.add_node("run_agent", run_agent)
    builder.add_node("verify", verify)
    builder.add_edge(START, "instantiate")
    builder.add_edge("instantiate", "run_agent")
    builder.add_edge("run_agent", "verify")
    builder.add_edge("verify", END)
    return builder.compile()
