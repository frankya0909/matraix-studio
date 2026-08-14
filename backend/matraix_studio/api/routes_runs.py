"""仿真运行端点（创建 / 查询 / SSE 事件流）。"""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from matraix_studio.api.schemas import RunCreateRequest
from matraix_studio.config import get_settings
from matraix_studio.tasks_lib import get_task

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.post("")
async def create_run(request: Request, body: RunCreateRequest):
    task = get_task(body.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"task {body.task_id} 不存在")

    run_id = uuid.uuid4().hex[:12]
    name = body.name or f"{task.name} · {run_id}"
    config = {
        "provider": body.provider or get_settings().effective_provider(),
        "model_name": body.model_name or get_settings().llm_model,
        "sampling": body.sampling.model_dump(),
    }
    request.app.state.broker.start_run(run_id, name, body.task_id, config)
    return {"run_id": run_id, "name": name, "task_id": body.task_id, "status": "created"}


@router.get("")
async def list_runs(request: Request):
    return {"items": await request.app.state.store.list_runs(get_settings().max_run_history)}


@router.get("/{run_id}")
async def get_run(request: Request, run_id: str):
    run = await request.app.state.store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"run {run_id} 不存在")
    if run.get("report_json"):
        run["report"] = json.loads(run["report_json"])
    if run.get("config_json"):
        run["config"] = json.loads(run["config_json"])
    return run


@router.get("/{run_id}/trials")
async def run_trials(request: Request, run_id: str):
    trials = await request.app.state.store.list_trials(run_id)
    return {"items": trials}


@router.get("/{run_id}/events")
async def run_events(request: Request, run_id: str):
    """SSE：先回放历史事件，再实时转发（LangGraph 图进度）。"""
    if await request.app.state.store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail=f"run {run_id} 不存在")

    async def gen():
        async for ev in request.app.state.broker.subscribe(run_id):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        yield "data: {\"type\": \"stream_end\"}\n\n"

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
