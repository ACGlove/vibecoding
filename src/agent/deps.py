"""不同大模型的对话接口与流式输出解析。

功能简介：
- ChatClient 封装 OpenAI 兼容的 chat.completions；不同模型/厂商通过 .env 的
  OPENAI_BASE_URL + OPENAI_MODEL 切换，SDK 对象不泄漏给 AgentLoop；
- 统一 chat() 对外：普通响应与流式响应都归一化为 ChatResponse；
- 流式 chunk 聚合 content、按 index 拼接 tool_calls.arguments、finish_reason
  与 usage，调用方无需关心 delta 结构；
- ChatResponse.assistant_message() 生成可直接回填 messages 的 OpenAI 消息；
- TokenUsage 累计 prompt/completion，供预算控制使用。

对外接口：
- ChatClient(settings, client=None)
- ChatClient.chat(messages, *, tools=None, tool_choice="auto",
  temperature=None, model=None, stream=False) -> ChatResponse（async）
- ChatResponse / ToolCall / TokenUsage
- ChatError
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from src.config import Settings


class ChatError(Exception):
    """模型返回结构异常（没有 choices 等）。"""


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """同时兼容 SDK 对象、pydantic 对象与测试里的 dict。"""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _arguments_text(arguments: Any) -> str:
    """tool_calls.arguments 在 OpenAI 协议里是 JSON 字符串。"""
    if arguments is None or arguments == "":
        return "{}"
    if isinstance(arguments, str):
        return arguments
    return json.dumps(arguments, ensure_ascii=False)


@dataclass
class TokenUsage:
    prompt: int = 0
    completion: int = 0

    @property
    def total(self) -> int:
        return self.prompt + self.completion

    @classmethod
    def from_raw(cls, usage: Any) -> "TokenUsage":
        """把 OpenAI usage 对象/dict 转成本地计数。"""
        if usage is None:
            return cls()
        if isinstance(usage, cls):
            return cls(usage.prompt, usage.completion)
        return cls(
            prompt=int(_get(usage, "prompt_tokens", 0) or 0),
            completion=int(_get(usage, "completion_tokens", 0) or 0),
        )

    def add(self, usage: Any) -> int:
        """累加一次响应的 usage，返回本次增量。

        兼容两种输入：本地 TokenUsage，以及 OpenAI SDK 的 usage 对象/dict。
        """
        if usage is None:
            return 0
        if isinstance(usage, TokenUsage):
            prompt, completion = usage.prompt, usage.completion
        else:
            prompt = int(_get(usage, "prompt_tokens", 0) or 0)
            completion = int(_get(usage, "completion_tokens", 0) or 0)
        self.prompt += prompt
        self.completion += completion
        return prompt + completion


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str = "{}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.arguments},
        }


@dataclass
class ChatResponse:
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)

    def assistant_message(self) -> dict[str, Any]:
        result: dict[str, Any] = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            result["tool_calls"] = [call.as_dict() for call in self.tool_calls]
        return result


class _ToolCallBuilder:
    """流式 tool_call 是分片到达的：id/name 通常只在首片，arguments 逐片追加。"""

    def __init__(self, index: int) -> None:
        self.index = index
        self.id = ""
        self.name = ""
        self._arguments: list[str] = []

    def feed(self, raw: Any) -> None:
        call_id = _get(raw, "id")
        if call_id:
            self.id = str(call_id)
        function = _get(raw, "function")
        name = _get(function, "name")
        if name:
            self.name = str(name)
        arguments = _get(function, "arguments")
        if arguments is not None:
            if isinstance(arguments, str):
                self._arguments.append(arguments)
            else:
                self._arguments.append(json.dumps(arguments, ensure_ascii=False))

    def build(self) -> ToolCall:
        return ToolCall(
            id=self.id or f"call_{self.index}",
            name=self.name,
            arguments="".join(self._arguments) or "{}",
        )


class ChatClient:
    """OpenAI 兼容对话客户端；测试可注入 client 替换真实 AsyncOpenAI。"""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.model = settings.openai_model
        self.temperature = settings.temperature
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                timeout=180.0,
                max_retries=3,
            )
        self._client = client

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] = "auto",
        temperature: float | None = None,
        model: str | None = None,
        stream: bool = False,
    ) -> ChatResponse:
        """统一对话入口：普通响应与流式响应最终都返回 ChatResponse。

        stream=True 时内部消费完整条流再返回，调用方拿到的是聚合结果；
        这样工具调用与 usage 的解析只有一份实现，AgentLoop 不需要分支。
        """
        request: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        # 只有注册了工具才传 tools/tool_choice；部分兼容端点对空数组不友好。
        if tools:
            request["tools"] = tools
            request["tool_choice"] = tool_choice
        if stream:
            request["stream"] = True
            # 让兼容端点把 usage 放在最后一个 chunk；不支持时 usage 为 0。
            request["stream_options"] = {"include_usage": True}

        response = await self._client.chat.completions.create(**request)
        if stream:
            return await self._collect_stream(response)
        return self._parse_response(response)

    @staticmethod
    def _parse_response(response: Any) -> ChatResponse:
        choices = _get(response, "choices") or []
        if not choices:
            raise ChatError("模型响应缺少 choices")
        choice = choices[0]
        message = _get(choice, "message") or {}
        raw_calls = _get(message, "tool_calls") or []
        return ChatResponse(
            content=_get(message, "content"),
            tool_calls=[
                ToolCall(
                    id=str(_get(raw, "id") or f"call_{index}"),
                    name=str(_get(_get(raw, "function"), "name", "") or ""),
                    arguments=_arguments_text(_get(_get(raw, "function"), "arguments")),
                )
                for index, raw in enumerate(raw_calls)
            ],
            finish_reason=_get(choice, "finish_reason"),
            usage=TokenUsage.from_raw(_get(response, "usage")),
        )

    @staticmethod
    async def _collect_stream(chunks: Any) -> ChatResponse:
        content_parts: list[str] = []
        builders: dict[int, _ToolCallBuilder] = {}
        finish_reason: str | None = None
        usage = TokenUsage()

        async for chunk in chunks:
            usage.add(TokenUsage.from_raw(_get(chunk, "usage")))
            # 最后一个 usage-only chunk 的 choices 可能为空。
            for choice in _get(chunk, "choices") or []:
                delta = _get(choice, "delta") or {}
                text = _get(delta, "content")
                if text:
                    content_parts.append(str(text))
                for raw_call in _get(delta, "tool_calls") or []:
                    index = int(_get(raw_call, "index", 0) or 0)
                    builder = builders.get(index)
                    if builder is None:
                        builder = _ToolCallBuilder(index)
                        builders[index] = builder
                    builder.feed(raw_call)
                reason = _get(choice, "finish_reason")
                if reason:
                    finish_reason = reason

        return ChatResponse(
            content="".join(content_parts) or None,
            tool_calls=[builders[index].build() for index in sorted(builders)],
            finish_reason=finish_reason,
            usage=usage,
        )


__all__ = [
    "ChatClient",
    "ChatError",
    "ChatResponse",
    "TokenUsage",
    "ToolCall",
]