"""仿真主图（LangGraph 编排）：

    prepare → sample → fan_out ──Send──▶ run_trial（并行）──▶ aggregate → finalize

每个 trial 由对应环境的试次图执行（persona 深度智能体），结果回收后聚合为报告。
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send

from matraix_studio.config import get_settings
from matraix_studio.graphs.state import SimulationState, TrialSpec
from matraix_studio.graphs.trial_chat import _build_state as chat_build_state
from matraix_studio.graphs.trial_chat import _finish as chat_finish
from matraix_studio.graphs.trial_chat import build_chat_trial_graph
from matraix_studio.graphs.trial_survey import _build_state as survey_build_state
from matraix_studio.graphs.trial_survey import _finish as survey_finish
from matraix_studio.graphs.trial_survey import build_survey_trial_graph
from matraix_studio.persona import PersonaPool, sample_personas
from matraix_studio.tasks_lib import TaskDef, get_task

# run_id -> 并发信号量（限制同一仿真内并行试次数）
_semaphores: dict[str, asyncio.Semaphore] = {}
_pools: dict[int, PersonaPool] = {}


def _pool() -> PersonaPool:
    key = id(get_settings())  # 每个进程一份
    if key not in _pools:
        _pools[key] = PersonaPool()
    return _pools[key]


async def prepare(state: SimulationState) -> dict[str, Any]:
    """校验配置并解析任务。"""
    writer = get_stream_writer()
    task = get_task(state["task_id"])
    if task is None:
        return {"status": "error", "error": f"任务不存在: {state['task_id']}"}
    _semaphores[state["run_id"]] = asyncio.Semaphore(get_settings().max_concurrent_trials)
    writer({"type": "node", "node": "prepare", "detail": {"task": task.task_id, "env": task.env}})
    return {"env": task.env, "status": "running"}


async def sample(state: SimulationState) -> dict[str, Any]:
    """按策略采样 persona。"""
    writer = get_stream_writer()
    task = get_task(state["task_id"])
    cfg = state["config"]
    sampling = cfg.get("sampling") or {}
    n = int(sampling.get("n") or task.persona_strategy.sampling.sample_size)
    mode = sampling.get("mode") or task.persona_strategy.sampling.mode
    fields = sampling.get("fields") or task.persona_strategy.sampling.fields
    filters = sampling.get("filters") or task.persona_strategy.filters
    seed = int(sampling.get("seed", task.persona_strategy.sampling.seed))

    personas = sample_personas(
        _pool(), n=n, seed=seed, mode=mode, fields=fields, filters=filters,
        use_1m=bool(sampling.get("use_1m")),
    )
    writer({"type": "node", "node": "sample", "detail": {"n": len(personas), "mode": mode}})
    return {"personas": personas, "status": "running"}


def fan_out(state: SimulationState) -> Command:
    """按 persona 动态扇出到 run_trial（LangGraph 1.x 用 Command(goto=[Send...])）。"""
    task = get_task(state["task_id"])
    cfg = state["config"]
    sends = []
    for persona in state["personas"]:
        spec: TrialSpec = {
            "run_id": state["run_id"],
            "trial_id": f"{state['run_id']}:{persona['persona_id']}",
            "task": task.model_dump(),
            "persona": persona,
            "provider": cfg.get("provider") or get_settings().effective_provider(),
            "model_name": cfg.get("model_name") or get_settings().llm_model,
            "seed": int(cfg.get("sampling", {}).get("seed", 42)),
            "output_dir": str(get_settings().data_dir / "runs" / state["run_id"] / persona["persona_id"]),
        }
        sends.append(Send("run_trial", spec))
    return Command(goto=sends)


async def run_trial(state: dict[str, Any]) -> dict[str, Any]:
    """执行单个试次（Survey/Chat 试次图），受信号量限流。"""
    writer = get_stream_writer()
    spec: TrialSpec = state
    task = TaskDef.model_validate(spec["task"])
    sem = _semaphores.get(spec["run_id"])
    try:
        if sem is not None:
            async with sem:
                result = await _invoke_trial(spec, task)
        else:
            result = await _invoke_trial(spec, task)
        writer({"type": "trial_done", "trial": result})
        return {"results": [result]}
    except Exception as e:  # noqa: BLE001
        result = {
            "trial_id": spec["trial_id"],
            "persona_id": spec["persona"]["persona_id"],
            "persona": spec["persona"],
            "display_name": spec["persona"].get("display_name", ""),
            "status": "error",
            "env": task.env,
            "artifact": None,
            "trajectory": [],
            "checks": None,
            "rewards": {},
            "error": f"{type(e).__name__}: {e}",
        }
        writer({"type": "trial_done", "trial": result})
        return {"results": [result]}


async def _invoke_trial(spec: TrialSpec, task: TaskDef) -> dict[str, Any]:
    if task.env == "survey":
        graph = build_survey_trial_graph()
        init = survey_build_state(spec)
        final = await graph.ainvoke(init)
        return survey_finish(final)
    graph = build_chat_trial_graph()
    init = chat_build_state(spec)
    final = await graph.ainvoke(init)
    return chat_finish(final)


def _survey_distributions(task: TaskDef, results: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in results if r["status"] == "done"]
    per_question: dict[str, Any] = {}
    for q in task.questionnaire.questions:
        if q.type in ("single_choice", "likert", "multi_choice"):
            counts: Counter = Counter()
            n_answered = 0
            for r in done:
                value = (r.get("artifact") or {}).get("answers", {}).get(q.id)
                if value is None:
                    continue
                n_answered += 1
                if isinstance(value, list):
                    counts.update(value)
                else:
                    counts[value] += 1
            per_question[q.id] = {
                "type": "choice",
                "prompt": q.prompt,
                "options": [o.id for o in q.options],
                "labels": {o.id: o.label for o in q.options},
                "counts": {o.id: counts.get(o.id, 0) for o in q.options},
                "other_counts": {k: v for k, v in counts.items() if k not in [o.id for o in q.options]},
                "n_answered": n_answered,
                "n": len(done),
            }
        else:
            per_question[q.id] = {
                "type": "free_text",
                "prompt": q.prompt,
                "answers": [
                    (r.get("artifact") or {}).get("answers", {}).get(q.id)
                    for r in done
                    if (r.get("artifact") or {}).get("answers", {}).get(q.id)
                ],
            }
    return per_question


def _subgroup_cuts(results: list[dict[str, Any]], fields: list[str]) -> list[dict[str, Any]]:
    done = [r for r in results if r["status"] == "done"]
    cuts = []
    for field in fields:
        groups: dict[str, list[float]] = {}
        for r in done:
            dims = (r.get("persona") or {}).get("dimensions") or {}
            value = dims.get(field, "（未指定）")
            groups.setdefault(value, []).append(r["rewards"].get("overall", 0.0))
        cuts.append({
            "field": field,
            "groups": [
                {"value": k, "n": len(v), "mean_overall": round(sum(v) / len(v), 3) if v else 0.0}
                for k, v in sorted(groups.items())
            ],
        })
    return cuts


def _reward_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in results if r["status"] == "done"]
    dims = set()
    for r in done:
        dims.update(k for k in r["rewards"] if k != "notes")
    stats: dict[str, Any] = {}
    for dim in sorted(dims):
        values = [r["rewards"].get(dim, 0.0) for r in done]
        if values:
            stats[dim] = {
                "mean": round(sum(values) / len(values), 3),
                "min": round(min(values), 3),
                "max": round(max(values), 3),
            }
    return stats


def aggregate(state: SimulationState) -> dict[str, Any]:
    """聚合试次结果 → 报告。"""
    writer = get_stream_writer()
    task = get_task(state["task_id"])
    results = state.get("results") or []
    cfg = state["config"]

    report: dict[str, Any] = {
        "run_id": state["run_id"],
        "name": state.get("name") or task.task_id,
        "task_id": state["task_id"],
        "env": state.get("env"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "provider": cfg.get("provider") or get_settings().effective_provider(),
        "model": cfg.get("model_name") or get_settings().llm_model,
        "n_personas": len(state["personas"]),
        "n_done": sum(1 for r in results if r["status"] == "done"),
        "n_error": sum(1 for r in results if r["status"] == "error"),
        "rewards": _reward_stats(results),
    }
    if task.env == "survey":
        report["distributions"] = _survey_distributions(task, results)
    else:
        report["chat"] = {
            "summaries": [
                {"persona_id": r["persona_id"], "display_name": r["display_name"],
                 "summary": (r.get("artifact") or {}).get("summary", "")}
                for r in results if r["status"] == "done"
            ],
        }
    fields = (cfg.get("sampling") or {}).get("fields") or task.persona_strategy.sampling.fields
    if fields:
        report["subgroups"] = _subgroup_cuts(results, fields)
    writer({"type": "node", "node": "aggregate", "detail": {"n_done": report["n_done"]}})
    return {"report": report, "status": "aggregating"}


async def finalize(state: SimulationState) -> dict[str, Any]:
    """收尾：清理信号量。"""
    _semaphores.pop(state["run_id"], None)
    return {"status": "done"}


def build_simulation_graph():
    builder = StateGraph(SimulationState)
    builder.add_node("prepare", prepare)
    builder.add_node("sample", sample)
    builder.add_node("fan_out", fan_out)
    builder.add_node("run_trial", run_trial)
    builder.add_node("aggregate", aggregate)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "prepare")
    builder.add_conditional_edges(
        "prepare",
        lambda s: "error" if s.get("status") == "error" else "ok",
        {"ok": "sample", "error": END},
    )
    builder.add_edge("sample", "fan_out")
    # fan_out 返回 list[Send] → 动态扇出到 run_trial（LangGraph 标准模式）
    builder.add_edge("run_trial", "aggregate")
    builder.add_edge("aggregate", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile()


def build_initial_state(run_id: str, name: str, task_id: str, config: dict[str, Any]) -> SimulationState:
    return {
        "run_id": run_id,
        "name": name,
        "task_id": task_id,
        "env": "",
        "config": config,
        "personas": [],
        "results": [],
        "report": None,
        "status": "created",
        "error": None,
    }
