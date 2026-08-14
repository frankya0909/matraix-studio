# MatrAIx Studio

> **Simulate before reality** —— 基于 [LangGraph](https://github.com/langchain-ai/langgraph) · [LangSmith](https://smith.langchain.com) · [Deep Agents](https://github.com/langchain-ai/deepagents) 的 persona 仿真平台。

MatrAIx Studio 是 [MatrAIx-Persona-8B](https://github.com/MatrAIx-ai/MatrAIx-Persona-8B)（1290 维 persona 体系）的全新工程化重构：把「persona 身份注入」抽象为可复用的基础设施，用 LangGraph 编排大规模并行仿真，用 Deep Agents 驱动每个 persona 执行问卷 / 对话任务，用 LangSmith 做全链路追踪与实验评估，并提供中文 Web 控制台一键发起仿真。

## 能力总览

| 层次 | 技术选型 | 说明 |
|------|---------|------|
| 编排 | LangGraph 1.x | `prepare → sample → fan_out → run_trial(并行) → aggregate → finalize`，动态扇出 + SSE 事件流 |
| 智能体 | deepagents | 每个 persona 一个 Deep Agent（身份注入 system prompt + todo 规划 + 文件系统后端 + 工具调用） |
| 可观测 | LangSmith | 全链路 trace、experiment 关联、裁判反馈回写；未配置 key 时优雅降级 |
| 后端 | FastAPI + aiosqlite | REST API + SSE 实时进度；运行历史持久化 |
| 前端 | React 18 + Vite 5 + Tailwind 3 + recharts | 中文暗色控制台：仪表盘 / Persona 探索 / 任务库 / 运行详情（实时图进度 + 聚合报告图表） |
| 部署 | 单 Docker 镜像 | 后端托管前端静态资源，一个容器跑全部；附 Render / Railway / Zeabur 配置 |

## 架构

```
┌────────────────────────────── Web 控制台 (React, :8765) ──────────────────────────────┐
│  仪表盘 · Persona 探索 · 任务库 · 运行详情（SSE 实时进度 / 试次轨迹 / recharts 报告） │
└───────────────────────────────────────┬───────────────────────────────────────────────┘
                                        │ REST + SSE
┌───────────────────────────────────────▼───────────────────────────────────────────────┐
│ FastAPI (uvicorn, workers=1)                                                          │
│   RunBroker: 后台执行仿真图 → 事件入 SQLite + 内存队列 → SSE 分发（先回放后实时）       │
│   /api/runs /api/tasks /api/personas /api/config/options ...                          │
└───────────────────────────────────────┬───────────────────────────────────────────────┘
                                        │ ainvoke
┌───────────────────────────────────────▼───────────────────────────────────────────────┐
│ LangGraph 仿真主图                                                                    │
│   prepare ──► sample ──► fan_out ──Send──► run_trial（asyncio 信号量限流并行）         │
│                                             │ 每个 persona 一个试次图                 │
│                                             ▼                                        │
│                             Deep Agent（deepagents.create_deep_agent）               │
│                               ├─ 身份注入：1290 维 persona 渲染为第一人称叙事           │
│                               ├─ Survey：submit_survey_answers 工具 → 校验选项合法性    │
│                               ├─ Chat：send_chat_message 调被测产品机器人 → 对话转录    │
│                               └─ FilesystemBackend + InMemorySaver + todo 中间件       │
│   aggregate ──► finalize：分布统计 / 子群切分 / LLM 裁判加权分 / 报告落库              │
└───────────────────────────────────────┬───────────────────────────────────────────────┘
                                        │ 产物 + 裁判 + 报告
                        LangSmith（trace / experiment / feedback，可选）
```

- **persona = 身份（who），instruction = 任务（what）**：注入契约严格区分——persona 叙事以「You are ...」直接第一人称呈现，任务指令不含任何"扮演/模拟"元语言。
- **LLM 裁判**：rubric JSON 打分——Survey 维度 `adherence / completeness / quality`，Chat 维度 `adherence / goal_pursuit / naturalness`，正则提取 + 失败重试一次，加权合成 overall。
- **Mock 模式**：未配置 `OPENAI_API_KEY` 时自动降级为确定性 mock（md5 哈希驱动工具调用序列），开箱即可 smoke 验证全链路。

## 目录结构

```
matraix-studio/
├── backend/
│   ├── pyproject.toml / uv.lock        # uv 依赖管理
│   └── matraix_studio/
│       ├── persona/                    # schema(1290维) / 加载 / 身份叙事 / 分层采样 / 1M DuckDB 池
│       ├── agents/                     # LLM 构建 / Deep Agent / 工具 / 提示词 / MockModel
│       ├── graphs/                     # simulation.py 主图 + trial_survey.py / trial_chat.py 试次图
│       ├── verify/                     # 产物校验 + LLM 裁判
│       ├── store/db.py                 # aiosqlite（runs / trials / events）
│       ├── api/                        # FastAPI 应用 + 路由 + RunBroker(SSE)
│       ├── tasks_lib.py                # 任务定义（data/tasks/*.yaml）
│       └── langsmith_setup.py          # dataset 播种 / experiment 关联 / feedback 回写
├── frontend/                           # React + Vite + Tailwind（构建产物 dist/ 由后端托管）
├── scripts/                            # expand_pool.py：persona 池幂等扩充（200 → 1000，模板重采样）
├── data/
│   ├── persona/schema/dimensions.json  # 1290 维目录（43 类）
│   ├── persona/datasets/matraix-persona-dev-sample/  # 内置 1000 人开发样本（200 原始 + 800 合成）
│   └── tasks/                          # survey / chat 任务定义（YAML）
├── Dockerfile                          # 多阶段：node 构建前端 → python:3.12-slim + uv
├── docker-compose.yml                  # 一键本地部署（挂载 ./data 持久化）
├── render.yaml / railway.json / zeabur.json
```

## 快速开始

### Docker（推荐）

```bash
# 本地运行（需 Docker Desktop）
docker compose up --build
# 打开 http://localhost:8765
```

### 本地开发（uv）

```bash
cd backend
uv sync                          # 创建 .venv
.venv/Scripts/python.exe -m matraix_studio.api.app   # Windows（Linux/macOS: .venv/bin/python）

cd ../frontend
npm install && npm run dev       # 前端开发服务器 :5173（代理 /api → :8765）
# 或 npm run build 后由后端单服务托管
```

### 云端部署

| 平台 | 步骤 |
|------|------|
| **Render** | 推送到 GitHub → New Web Service → Docker → 识别 `render.yaml`；挂载 `matraix-data` 磁盘到 `/app/data` |
| **Railway** | 推送到 GitHub → New Project from repo → 自动读取 `railway.json`（Dockerfile 构建） |
| **Zeabur** | 推送到 GitHub → 部署服务 → 自动检测 Dockerfile；确认端口 8765 |

## 配置

| 环境变量 | 默认 | 说明 |
|----------|------|------|
| `OPENAI_API_KEY` | 空 | 任何 OpenAI 兼容接口的 key；**留空则自动进入 mock 模式** |
| `OPENAI_BASE_URL` | 空 | 兼容接口地址（如 `https://api.deepseek.com/v1`、本地 vLLM/Ollama） |
| `LLM_MODEL` | `gpt-4o-mini` | 仿真智能体模型 |
| `JUDGE_MODEL` | 同 LLM_MODEL | 裁判模型 |
| `LANGSMITH_API_KEY` | 空 | 配置后启用全链路追踪 + experiment 关联 |
| `LANGSMITH_PROJECT` | `matraix-studio` | 追踪项目名 |
| `MATRAIX_PORT` / `MATRAIX_HOST` | `8765` / `0.0.0.0` | 服务监听（8765 避让 Windows Hyper-V 保留端口段） |
| `MATRAIX_MAX_CONCURRENT_TRIALS` | `4` | 并行试次上限（信号量限流） |
| `MATRAIX_DATA_DIR` | `<repo>/data` | persona 池 / 任务 / 运行产物 / SQLite |
| `PERSONA_1M_DB` | 空 | 指向 Persona 1M DuckDB（`persona.duckdb`），启用百万级采样池 |

## 任务定义

`data/tasks/*.yaml`——声明式任务，含 `persona_strategy`（采样 + 筛选）与 `rubric`（裁判权重）。内置四个示例：

| 任务 | 环境 | 说明 |
|------|------|------|
| `survey-product-feedback` | Survey | 智能音箱产品反馈问卷（14 题） |
| `survey-language-learning` | Survey | 语言学习习惯问卷（12 题） |
| `chat-support-bot` | Chat | CloudNest 客服机器人评测（每 persona 5 轮对话） |
| `chat-shopping-assistant` | Chat | BuyWise 导购助手评测（每 persona 6 轮对话） |

## API 摘要

```
GET  /api/health                    GET  /api/config/options
GET  /api/tasks · /api/tasks/{id}   GET  /api/personas · /{id} · /{id}/narrative · /pools · /catalog
POST /api/runs                      GET  /api/runs · /{id} · /{id}/trials
GET  /api/runs/{id}/events          SSE：node / trial_start / trial_done / run_done / run_error / stream_end
```

## 许可

本仓库代码以 [MIT License](LICENSE) 发布（© 2026 MatrAIx Studio contributors）。

Persona 数据与 1290 维 schema 衍生自 [MatrAIx-Persona-8B](https://github.com/MatrAIx-ai/MatrAIx-Persona-8B)（© MatrAIx.ai，MIT License），出处保留在 `manifest.json` 的 `parent_pool` / `hf_repo` 字段中。
