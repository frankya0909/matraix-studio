"""任务库端点。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from matraix_studio.tasks_lib import get_task, load_tasks

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("")
async def list_tasks():
    return {"items": [t.summary() for t in load_tasks().values()]}


@router.get("/{task_id}")
async def task_detail(task_id: str):
    task = get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"task {task_id} 不存在")
    data = task.model_dump(by_alias=True)
    data.pop("instruction", None)  # 指令只注入给 agent，不暴露给前端完整文本？——保留描述即可
    data["instruction"] = task.instruction
    return data
