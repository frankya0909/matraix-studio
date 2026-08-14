# 下次继续：剩余工作

> 恢复会话：在 `C:\Users\邓拾\matraix-studio` 下运行 `claude --continue`，然后说「继续未完成的工作」。

## 当前状态（2026-08-14）

- ✅ 平台全部代码完成：后端（LangGraph 主图 + Deep Agents 试次图 + LLM 裁判 + FastAPI/SSE）、前端（React 中文控制台）、mock 全流程已验证
- ✅ 单服务本地联调已验证：后端托管 `frontend/dist`，http://127.0.0.1:8765
- ✅ **Docker 构建成功**：`docker build -t matraix-studio:latest .`（registry mirror 方案生效）
- ✅ **容器部署验证通过**：`docker compose up -d` → 容器 healthy → `/api/health` 返回 ok → 容器内创建 mock run（chat-shopping-assistant，4 persona）→ `status: done`，4/4 完成 0 错误，奖励统计与中文摘要正常 → trials / SSE events 端点正常 → `./data` 卷持久化正常（新 run 目录已落盘）
- ✅ **Persona 池扩到 1000 人**（2026-08-14）：`scripts/expand_pool.py` 幂等生成 800 个合成 persona（0201–1000，source=synthetic，模板重采样 + 核心维度补齐），manifest.json 已同步；采样上限 200 → 1000（`api/schemas.py` + `frontend/src/views/Tasks.tsx`）；1000 人 mock run 端到端验证通过（done/1000、0 错误、奖励与摘要正常，约 5 分钟 @4 并发）
- ⚠️ 上述改动需要**重建镜像**：`docker compose up -d --build`（前端 dist 与后端代码都变了；data 是卷挂载，池文件自动生效）

## 剩余步骤（均为可选）

1. ~~git 提交全部代码~~ ✅ 已完成并开源：https://github.com/frankya0909/matraix-studio（public，MIT License，含 1000 人 persona 池）
2. **真实模型跑一次**：配置 `OPENAI_API_KEY`（OpenAI 兼容接口，可配 `OPENAI_BASE_URL`）后重新 `docker compose up -d`，用 openai provider 创建 run；容器内无 key 时自动降级 mock（当前状态）。
3. **云部署**：仓库含 `railway.json` / `render.yaml` / `zeabur.json` 模板，可任选其一部署。
4. **可选开源增强**：GitHub Actions CI（smoke 测试）、README 徽章、CITATION.cff、Docker Hub 镜像（`matraix-studio`）、GitHub Pages 演示。

## 常用命令备忘

```bash
# Docker 部署（当前运行方式）
cd C:\Users\邓拾\matraix-studio
docker compose up -d
docker compose logs -f
docker compose down

# 本地后端（不用 Docker 时）
cd C:\Users\邓拾\matraix-studio\backend && .venv/Scripts/python.exe -m matraix_studio.api.app

# 前端开发模式
cd C:\Users\邓拾\matraix-studio\frontend && npm run dev

# 前端构建 + 后端单服务托管
cd frontend && npm run build   # 然后重启后端

# Persona 池扩容 / 恢复（幂等：补足到 1000 人）
backend/.venv/Scripts/python.exe scripts/expand_pool.py
```
