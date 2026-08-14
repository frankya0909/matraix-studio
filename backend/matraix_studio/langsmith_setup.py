"""LangSmith 集成：追踪开关、数据集种子、experiment 关联、feedback 上报。

启用条件：LANGSMITH_API_KEY 存在。未配置时平台功能完整降级（仅本地追踪/存储）。
"""

from __future__ import annotations

import os
from typing import Any

from matraix_studio.config import get_settings

_DATASET_NAME = "matraix-persona-dev-sample"


def configure() -> None:
    """在导入任何 LangChain 组件之前调用：设置追踪环境变量。"""
    s = get_settings()
    if not s.langsmith_enabled:
        return
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault("LANGSMITH_PROJECT", s.langsmith_project)
    os.environ.setdefault("LANGSMITH_API_KEY", s.langsmith_api_key)
    if s.langsmith_endpoint:
        os.environ.setdefault("LANGSMITH_ENDPOINT", s.langsmith_endpoint)


def client():
    """获取 LangSmith 客户端（未配置时返回 None）。"""
    if not get_settings().langsmith_enabled:
        return None
    from langsmith import Client

    return Client()


def seed_persona_dataset(force: bool = False) -> dict[str, Any] | None:
    """把内置 dev-sample persona 池同步为 LangSmith dataset（幂等）。

    返回 {"dataset_id", "dataset_name", "example_count"}，未配置时返回 None。
    """
    s = get_settings()
    if not s.langsmith_enabled or not s.langsmith_seed_dataset:
        return None
    try:
        from langsmith import Client
        from matraix_studio.persona import PersonaPool

        c = Client()
        existing = c.list_datasets(dataset_name=_DATASET_NAME)
        dataset = next(iter(existing), None)
        if dataset is None:
            dataset = c.create_dataset(_DATASET_NAME, description="MatrAIx dev-sample persona 池（200 人）")

        pool = PersonaPool()
        if force or dataset.example_count == 0:
            examples = [
                (p.persona_id, {"persona": p.to_dict(), "question": "以你的身份回答问卷"},
                 {"identity": p.display_name})
                for p in list(pool.all())[:200]
            ]
            c.create_examples(
                dataset_id=dataset.id,
                examples=examples,
                inputs_keys=("persona", "question"),
                outputs_keys=("identity",),
            )
        return {"dataset_id": str(dataset.id), "dataset_name": _DATASET_NAME,
                "example_count": int(dataset.example_count)}
    except Exception as e:  # 网络/密钥问题不阻塞平台
        print(f"[langsmith] 种子数据集失败: {e}")
        return None


def link_run_to_experiment(run_id: str, experiment_name: str) -> str | None:
    """把仿真主图的 trace 关联到 LangSmith experiment，返回 experiment URL。"""
    c = client()
    if c is None:
        return None
    try:
        from langsmith.utils import LangSmithNotFoundError  # noqa: F401

        runs = list(c.list_runs(
            project_name=get_settings().langsmith_project,
            filter=f'eq(metadata_key, "matraix_run_id") and eq(metadata_value, "{run_id}") and eq(run_type, "chain")',
        ))
        root_ids = [r.id for r in runs if r.parent_run_id is None]
        if not root_ids:
            return None
        experiment = c.create_experiment(
            name=experiment_name,
            description=f"MatrAIx Studio 仿真运行 {run_id}",
            metadata={"matraix_run_id": run_id},
        )
        try:
            c.share_runs(run_ids=root_ids, experiment_name=experiment_name)
        except Exception:
            # 回退：通过 session 关联
            for rid in root_ids:
                try:
                    c.update_run(rid, session_id=experiment.id)
                except Exception:
                    pass
        return f"https://smith.langchain.com/o/{c._get_tenant_handle()}/experiments/{experiment.id}" \
            if c._get_tenant_handle() else None
    except Exception as e:
        print(f"[langsmith] experiment 关联失败: {e}")
        return None


def find_trial_url(run_id: str, trial_id: str) -> str | None:
    """按 metadata 查找试次 trace URL。"""
    c = client()
    if c is None:
        return None
    try:
        runs = list(c.list_runs(
            project_name=get_settings().langsmith_project,
            filter=f'eq(metadata_key, "matraix_trial_id") and eq(metadata_value, "{trial_id}")',
            limit=1,
        ))
        if runs:
            return str(runs[0].url)
    except Exception:
        pass
    return None


def push_feedback(run_id: str, trial_id: str, rewards: dict[str, Any]) -> None:
    """把试次 rewards 上报为 LangSmith feedback（幂等尽力而为）。"""
    c = client()
    if c is None:
        return
    try:
        runs = list(c.list_runs(
            project_name=get_settings().langsmith_project,
            filter=f'eq(metadata_key, "matraix_trial_id") and eq(metadata_value, "{trial_id}")',
            limit=1,
        ))
        if not runs:
            return
        run = runs[0]
        for key, value in rewards.items():
            if isinstance(value, (int, float)) and key != "notes":
                c.create_feedback(run_id=run.id, key=key, score=float(value))
    except Exception as e:
        print(f"[langsmith] feedback 上报失败 ({trial_id}): {e}")
