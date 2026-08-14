"""API 请求/响应模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SamplingConfig(BaseModel):
    n: int = Field(ge=1, le=1000, default=8)
    seed: int = 42
    mode: Literal["random", "stratified"] = "random"
    fields: list[str] = Field(default_factory=list)
    filters: dict[str, list[str]] = Field(default_factory=dict)
    use_1m: bool = False


class RunCreateRequest(BaseModel):
    task_id: str
    name: str | None = None
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)
    provider: Literal["openai", "mock"] | None = None
    model_name: str | None = None
