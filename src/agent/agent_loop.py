"""单 Agent 工具调用循环：与阶段无关，阶段提示词与门禁由调用方负责。

对外接口：
- AgentLoop(client, executor, log, *, model, ...).run(messages, phase) -> (messages, tokens)（async）
- LoopError
- ChatClient / TokenUsage 来自 src.agent.deps
"""

from __future__ import annotations

from typing import Any

from src.agent.deps import ChatClient, TokenUsage
from src.agent.executor import ToolExecutor
from src.log import EventLogger


class LoopError(Exception):
    """循环无法继续（步数超限 / token 超预算 / 响应异常）。"""


class AgentLoop:
    def __init__(
        self,
        client: ChatClient,
        executor: ToolExecutor,
        log: EventLogger,
        *,
        model: str,
        temperature: float = 0.2,
        max_steps: int = 40,
        token_budget: int = 1_000_000,
    ) -> None:
        self.client = client
        self.executor = executor
        self.log = log
        self.model = model
        self.temperature = temperature
        self.max_steps = max_steps
        self.token_budget = token_budget
        self.usage = TokenUsage()

    async def run(self, messages: list[dict[str, Any]], *, phase: str) -> tuple[list[dict[str, Any]], int]:
        """执行一段带工具调用的对话，返回（消息列表，累计 token）。

        循环本身不认识「实现/测试/Review」等阶段语义：阶段提示词由调用方
        放进 messages，阶段门禁由调用方在返回后判断。这样同一套循环可以
        复用于所有阶段，也方便用假客户端做单测。
        终止条件只有两个：模型不再请求工具，或步数/token 预算耗尽。
        循环是协程：模型请求和工具执行都 await，单个阶段可以并发跑多个
        只读工具调用而不阻塞事件循环（编排层按顺序调用即可）。
        """
        definitions = self.executor.definitions()
        start_tokens = self.usage.total

        for step in range(1, self.max_steps + 1):
            # 预算按「累计消耗」判断，而不是单次请求，防止长任务悄悄烧钱。
            if self.usage.total >= self.token_budget:
                raise LoopError(
                    f"阶段 {phase} token 超预算：{self.usage.total} >= {self.token_budget}"
                )

            self.log.event("llm_request", phase=phase, step=step, data={"messages": len(messages)})
            response = await self.client.chat(
                messages,
                tools=definitions or None,
                temperature=self.temperature,
                model=self.model,
            )
            delta = self.usage.add(response.usage)
            tool_calls = response.tool_calls

            self.log.event(
                "llm_response",
                phase=phase,
                step=step,
                data={
                    "finish_reason": response.finish_reason,
                    "tool_calls": len(tool_calls),
                    "tokens": delta,
                    "total_tokens": self.usage.total,
                },
            )

            messages.append(response.assistant_message())
            # 没有 tool_calls 说明模型给出了最终答复，本阶段对话结束。
            if not tool_calls:
                return messages, self.usage.total - start_tokens

            for call in tool_calls:
                self.log.event("tool_call", phase=phase, step=step, data={"tool": call.name})
                # 参数解析、校验与错误文本统一交给 ToolExecutor，这里只回填结果；
                # 非法 JSON 也会作为错误文本返回，模型可下一轮自行修正。
                result = await self.executor.execute(call.name, call.arguments)
                self.log.event(
                    "tool_result",
                    phase=phase,
                    step=step,
                    data={"tool": call.name, "chars": len(result)},
                )
                messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": result}
                )

        raise LoopError(f"阶段 {phase} 达到最大步数 {self.max_steps}，仍未得到最终答复")


__all__ = ["AgentLoop", "LoopError"]