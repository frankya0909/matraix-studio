"""运行调度：后台执行仿真图，事件经 SQLite + 内存队列分发给 SSE 订阅者。"""

from __future__ import annotations

import asyncio
import traceback
import uuid
from typing import Any, AsyncIterator

from matraix_studio.config import get_settings
from matraix_studio.graphs.simulation import build_initial_state, build_simulation_graph
from matraix_studio.langsmith_setup import (
    find_trial_url,
    link_run_to_experiment,
    push_feedback,
)
from matraix_studio.store.db import Store
from matraix_studio.tasks_lib import get_task


class RunBroker:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.queues: dict[str, asyncio.Queue[dict[str, Any]]] = {}
        self.tasks: dict[str, asyncio.Task] = {}

    # ------------------------------------------------------------ 启动 ----

    def start_run(self, run_id: str, name: str, task_id: str, config: dict[str, Any]) -> None:
        task = asyncio.create_task(self._run(run_id, name, task_id, config))
        self.tasks[run_id] = task
        task.add_done_callback(lambda _t: self.tasks.pop(run_id, None))

    async def _run(self, run_id: str, name: str, task_id: str, config: dict[str, Any]) -> None:
        task_def = get_task(task_id)
        env = task_def.env if task_def else ""
        queue = self.queues.setdefault(run_id, asyncio.Queue())
        await self.store.create_run(run_id, name, task_id, env, config)

        async def emit(type_: str, payload: dict[str, Any]) -> None:
            await self.store.append_event(run_id, type_, payload)
            await queue.put({"type": type_, "payload": payload})

        graph = build_simulation_graph()
        state = build_initial_state(run_id, name, task_id, config)
        final: dict[str, Any] = state
        try:
            async for mode, chunk in graph.astream(
                state,
                stream_mode=["custom", "values"],
                config={"recursion_limit": 150},
            ):
                if mode == "custom":
                    event_type = chunk.get("type", "unknown")
                    await emit(event_type, chunk)
                    if event_type == "trial_done":
                        trial = chunk["trial"]
                        await self.store.upsert_trial(run_id, trial)
                        # LangSmith 同步调用放到线程池，避免阻塞事件循环
                        if trial["rewards"]:
                            await asyncio.to_thread(push_feedback, run_id, trial["trial_id"], trial["rewards"])
                        url = await asyncio.to_thread(find_trial_url, run_id, trial["trial_id"])
                        if url:
                            await self.store.update_trial_langsmith(trial["trial_id"], url)
                elif mode == "values":
                    final = chunk
                    if chunk.get("status") == "running" and chunk.get("personas"):
                        await self.store.update_run(run_id, status="running")
            if final.get("status") == "error":
                error = final.get("error") or "未知错误"
                await self.store.update_run(run_id, status="error", error=error)
                await emit("run_error", {"error": error})
            else:
                report = final.get("report") or {}
                await self.store.update_run(run_id, status="done", report=report)
                experiment_url = await asyncio.to_thread(
                    link_run_to_experiment, run_id, f"{name}-{run_id[:8]}"
                )
                if experiment_url:
                    await self.store.update_run(run_id, langsmith_url=experiment_url)
                await emit("run_done", {"report": report, "langsmith_url": experiment_url})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            error = f"{type(e).__name__}: {e}"
            await self.store.update_run(run_id, status="error", error=error)
            await emit("run_error", {"error": error})

    # ------------------------------------------------------------- SSE ----

    async def subscribe(self, run_id: str) -> AsyncIterator[dict[str, Any]]:
        """先回放历史事件，再实时转发。"""
        seen = 0
        last_seq = 0
        for ev in await self.store.list_events(run_id):
            last_seq = max(last_seq, ev["seq"])
            seen += 1
            yield ev
        queue = self.queues.setdefault(run_id, asyncio.Queue())
        while True:
            # 先查漏（直播期间新落库的历史事件）
            for ev in await self.store.list_events(run_id, after_seq=last_seq):
                last_seq = ev["seq"]
                yield ev
            run = await self.store.get_run(run_id)
            if run and run["status"] in ("done", "error"):
                break
            try:
                ev = await asyncio.wait_for(queue.get(), timeout=5.0)
                yield {"seq": 0, "type": ev["type"], "payload": ev["payload"], "ts": ""}
            except asyncio.TimeoutError:
                continue
