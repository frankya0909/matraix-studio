"""FastAPI 应用：REST + SSE + 前端静态托管（单服务部署）。"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from matraix_studio import __version__
from matraix_studio.api.routes_personas import router as personas_router
from matraix_studio.api.routes_runs import router as runs_router
from matraix_studio.api.routes_tasks import router as tasks_router
from matraix_studio.api.runner import RunBroker
from matraix_studio.config import get_settings
from matraix_studio.langsmith_setup import configure as configure_langsmith
from matraix_studio.persona import PersonaPool
from matraix_studio.store.db import Store

_FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def create_app() -> FastAPI:
    # 必须在导入/构建任何 LangChain 组件之前设置 LangSmith 环境变量
    configure_langsmith()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = get_settings()
        app.state.settings = settings
        app.state.store = Store()
        await app.state.store.connect()
        app.state.pool = PersonaPool()
        app.state.broker = RunBroker(app.state.store)
        # LangSmith 数据集种子（尽力而为，不阻塞启动）
        asyncio.create_task(_seed_langsmith())
        yield
        await app.state.store.close()

    app = FastAPI(title="MatrAIx Studio", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/config/options")
    async def config_options(request: Request):
        s = get_settings()
        return {
            "provider": s.effective_provider(),
            "configured_provider": s.llm_provider,
            "llm_ready": s.llm_ready,
            "model": s.llm_model,
            "base_url": s.openai_base_url,
            "langsmith_enabled": s.langsmith_enabled,
            "langsmith_project": s.langsmith_project,
            "persona_pools": request.app.state.pool.sources,
            "max_concurrent_trials": s.max_concurrent_trials,
        }

    app.include_router(personas_router)
    app.include_router(tasks_router)
    app.include_router(runs_router)

    # ---- 前端静态托管（单服务部署）----
    if _FRONTEND_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}")
        async def spa(full_path: str):
            candidate = _FRONTEND_DIST / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(_FRONTEND_DIST / "index.html")

    return app


async def _seed_langsmith() -> None:
    try:
        from matraix_studio.langsmith_setup import seed_persona_dataset

        await asyncio.to_thread(seed_persona_dataset)
    except Exception as e:  # noqa: BLE001
        print(f"[langsmith] 种子任务失败: {e}")


app = create_app()


def main() -> None:
    import uvicorn

    settings = get_settings()
    print(f"MatrAIx Studio v{__version__}  ->  http://{settings.host}:{settings.port}")
    print(f"  LLM: provider={settings.effective_provider()} model={settings.llm_model} langsmith={settings.langsmith_enabled}")
    uvicorn.run("matraix_studio.api.app:app", host=settings.host, port=settings.port, workers=1)


if __name__ == "__main__":
    main()
