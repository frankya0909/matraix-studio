"""图状态定义。"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class TrialSpec(TypedDict):
    """传给试次图的静态配置（随 Send 分发）。"""

    run_id: str
    trial_id: str
    task: dict[str, Any]  # TaskDef.model_dump()
    persona: dict[str, Any]
    provider: str
    model_name: str
    seed: int
    output_dir: str


class TrialResult(TypedDict):
    """试次最终结果（回收到主图 results 列表）。"""

    trial_id: str
    persona_id: str
    persona: dict[str, Any]
    display_name: str
    status: str  # done | error
    env: str
    artifact: dict[str, Any] | None
    trajectory: list[dict[str, Any]]
    checks: dict[str, Any] | None
    rewards: dict[str, float]
    error: str | None


class SimulationState(TypedDict):
    run_id: str
    name: str
    task_id: str
    env: str
    config: dict[str, Any]
    personas: list[dict[str, Any]]
    results: Annotated[list[dict[str, Any]], operator.add]
    report: dict[str, Any] | None
    status: str
    error: str | None


class TrialState(TypedDict):
    """单试次图的状态。"""

    spec: dict[str, Any]
    persona: Any  # Persona 对象（图内传递，不序列化）
    agent: Any  # 编译后的 deep agent 图（图内传递，不序列化）
    messages: list[dict[str, Any]]
    artifact: dict[str, Any] | None
    checks: dict[str, Any] | None
    rewards: dict[str, float]
    error: str | None
