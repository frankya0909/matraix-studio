"""Persona 深度智能体工厂 —— 用 deepagents 把 persona 实例化为具备
规划（todo）、子代理与文件系统后端的 deep agent。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel


def build_persona_deep_agent(
    *,
    model: BaseChatModel,
    system_prompt: str,
    tools: list[Any],
    output_dir: Path,
    agent_name: str,
    max_iterations: int = 40,
):
    """创建 persona deep agent（编译后的 LangGraph 图）。

    - FilesystemBackend：每个试次一个工作目录（ls/read/write 等内置文件工具）；
    - 默认中间件：todo 规划 + 子代理 + 文件系统 + 摘要；
    - MemorySaver checkpoint：试次内可恢复、可回放轨迹。
    """
    from deepagents import create_deep_agent
    from deepagents.backends.filesystem import FilesystemBackend
    from langgraph.checkpoint.memory import InMemorySaver

    output_dir.mkdir(parents=True, exist_ok=True)
    backend = FilesystemBackend(root_dir=str(output_dir), virtual_mode=False)
    return create_deep_agent(
        model=model,
        tools=list(tools),
        system_prompt=system_prompt,
        backend=backend,
        checkpointer=InMemorySaver(),
        name=agent_name,
        debug=False,
    )
