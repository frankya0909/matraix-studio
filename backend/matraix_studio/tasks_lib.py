"""任务库：加载 data/tasks/*.yaml 的任务定义（survey / chat 两种环境）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from matraix_studio.config import get_settings


class Option(BaseModel):
    id: str
    label: str


class Question(BaseModel):
    model_config = {"populate_by_name": True}

    id: str
    prompt: str
    type: Literal["single_choice", "likert", "multi_choice", "free_text"]
    measure: str = Field(default="", alias="construct")  # 测量的构念（避免与 BaseModel 属性冲突）
    required: bool = True
    options: list[Option] = Field(default_factory=list)


class Questionnaire(BaseModel):
    id: str
    title: str
    description: str = ""
    questions: list[Question]


class Sampling(BaseModel):
    mode: Literal["random", "stratified"] = "random"
    fields: list[str] = Field(default_factory=list)
    sample_size: int = 8
    seed: int = 42


class PersonaStrategy(BaseModel):
    filters: dict[str, list[str]] = Field(default_factory=dict)
    sampling: Sampling = Field(default_factory=Sampling)


class Rubric(BaseModel):
    """评分维度权重（不同环境取不同键，权重和为 1）。"""

    weights: dict[str, float] = Field(default_factory=dict)


class TaskDef(BaseModel):
    task_id: str
    name: str
    env: Literal["survey", "chat"]
    description: str = ""
    instruction: str = ""
    # survey
    questionnaire: Questionnaire | None = None
    # chat
    scenario: str = ""
    chatbot: dict[str, Any] = Field(default_factory=dict)
    max_turns: int = 5
    # 共享
    persona_strategy: PersonaStrategy = Field(default_factory=PersonaStrategy)
    rubric: Rubric = Field(default_factory=Rubric)

    def summary(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "env": self.env,
            "description": self.description,
            "defaults": {
                "sample_size": self.persona_strategy.sampling.sample_size,
                "mode": self.persona_strategy.sampling.mode,
                "fields": self.persona_strategy.sampling.fields,
                "filters": self.persona_strategy.filters,
            },
        }


def _load_task(path: Path) -> TaskDef:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return TaskDef.model_validate(raw)


@lru_cache(maxsize=1)
def load_tasks() -> dict[str, TaskDef]:
    d = get_settings().tasks_dir
    tasks: dict[str, TaskDef] = {}
    if d.is_dir():
        for f in sorted(d.glob("*.yaml")):
            try:
                task = _load_task(f)
                tasks[task.task_id] = task
            except Exception as e:  # 单个任务损坏不拖垮整个库
                print(f"[tasks] 跳过 {f.name}: {e}")
    return tasks


def get_task(task_id: str) -> TaskDef | None:
    return load_tasks().get(task_id)
