"""MatrAIx Studio — 基于 LangGraph + LangSmith + Deep Agents 的 persona 仿真平台。

在原 MatrAIx-Persona-8B（MIT License）的 persona schema 与数据集基础上重建：
  - persona/:     1290 维 persona schema、样本加载、身份叙事渲染、分层采样
  - agents/:      LLM 提供商解析 + persona 深度智能体（deepagents）
  - graphs/:      LangGraph 编排（仿真主图 + Survey/Chat 试次图）
  - verify/:      格式校验 + LLM 裁判（rubric 打分）
  - store/:       SQLite 持久化（runs/trials/events）
  - api/:         FastAPI REST + SSE
"""

__version__ = "1.0.0"
