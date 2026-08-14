"""确定性 Mock 模型 —— 无 API key 时跑通全流程（smoke 模式）。

基于 handler 回调：每次 _generate 把全部消息交给 handler，handler 决定下一步
（发工具调用或结束）。trials 各自构造 handler，因此并发安全。
"""

from __future__ import annotations

from typing import Any, Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

MockHandler = Callable[[list[BaseMessage]], BaseMessage]


class MockModel(BaseChatModel):
    """按 handler 脚本化输出的模型，用于 smoke 测试与演示。"""

    handler: MockHandler

    @property
    def _llm_type(self) -> str:
        return "matraix-mock"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self.handler(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(self, tools, **kwargs: Any) -> "MockModel":  # noqa: ARG002
        return self  # mock 模型忽略工具绑定，handler 直接发 tool_calls


def make_tool_call(name: str, args: dict[str, Any], call_id: str) -> AIMessage:
    """构造一个带 tool_calls 的 AIMessage。"""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )
