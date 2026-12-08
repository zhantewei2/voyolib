"""Weighted round-robin pool over OpenAI chat / OpenAI responses / Anthropic models."""
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from voyo.constants import Constants
from voyo.model.anthropic import AnthropicClient
from voyo.model.openai import OpenAiClient
from voyo.model.openai_responses import OpenAiResponsesClient
from voyo.model.types import (
    AnthropicMsg,
    ExtraBodyInput,
    OpenAiMsg,
    OpenAiResponsesMsg,
    ThinkingEffort,
)
from voyo.model.utils import (
    LlmResponse,
    normalize_anthropic,
    normalize_openai_chat,
    normalize_openai_response,
    split_system,
)

ModelType = Literal["openai_chat", "openai_response", "anthropic"]

_Normalizer = Callable[[dict[str, Any]], LlmResponse]

_TYPES: dict[str, tuple[type, _Normalizer]] = {
    "openai_chat": (OpenAiClient, normalize_openai_chat),
    "openai_response": (OpenAiResponsesClient, normalize_openai_response),
    "anthropic": (AnthropicClient, normalize_anthropic),
}

_Msg = OpenAiMsg | AnthropicMsg | OpenAiResponsesMsg


@dataclass
class _Endpoint:
    client: OpenAiClient | OpenAiResponsesClient | AnthropicClient
    model_name: str
    weight: int
    normalize: _Normalizer


class LlmPool:
    """Smooth weighted round-robin over endpoints; chat/achat return a fixed LlmResponse.

    messages 用 OpenAI chat 风格；system 角色消息会被摘出并入 system 参数，
    因此同一份入参可直接分发给三种接口。不提供流式。
    """

    def __init__(self) -> None:
        self._eps: list[_Endpoint] = []
        self._cur: list[int] = []
        self._total = 0
        self._lock = threading.Lock()

    def add_llm(
        self,
        model_type: ModelType,
        model_name: str,
        base_url: str,
        api_key: str = "",
        weight: int = 1,
    ) -> None:
        if model_type not in _TYPES:
            raise ValueError(f"unknown model_type: {model_type}")
        if weight < 1:
            raise ValueError("weight must be >= 1")
        client_cls, normalize = _TYPES[model_type]
        self._eps.append(
            _Endpoint(client_cls(base_url=base_url, api_key=api_key), model_name, weight, normalize)
        )
        self._cur.append(0)
        self._total += weight

    def _pick(self) -> _Endpoint:
        if not self._eps:
            raise ValueError("llm pool is empty")
        with self._lock:
            for i, ep in enumerate(self._eps):
                self._cur[i] += ep.weight
            i = max(range(len(self._cur)), key=self._cur.__getitem__)
            self._cur[i] -= self._total
        return self._eps[i]

    def _prepare(
        self,
        messages: list[_Msg],
        system: str | None,
        effort: ThinkingEffort,
        extra_body: ExtraBodyInput | None,
        temperature: float,
        max_tokens: int,
        retry_max: int,
        timeout: float,
    ) -> tuple[_Endpoint, dict[str, Any]]:
        ep = self._pick()
        system, messages = split_system(messages, system)
        return ep, dict(
            model=ep.model_name,
            messages=messages,
            system=system,
            effort=effort,
            extra_body=extra_body,
            temperature=temperature,
            max_tokens=max_tokens,
            retry_max=retry_max,
            stream=False,
            timeout=timeout,
        )

    def chat(
        self,
        *,
        messages: list[_Msg],
        system: str | None = None,
        effort: ThinkingEffort = "none",
        extra_body: ExtraBodyInput | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        retry_max: int = 1,
        timeout: float = 300.0,
    ) -> LlmResponse:
        ep, kwargs = self._prepare(
            messages, system, effort, extra_body, temperature, max_tokens, retry_max, timeout
        )
        return ep.normalize(ep.client.chat(**kwargs))

    async def achat(
        self,
        *,
        messages: list[_Msg],
        system: str | None = None,
        effort: ThinkingEffort = "none",
        extra_body: ExtraBodyInput | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        retry_max: int = 1,
        timeout: float = 300.0,
    ) -> LlmResponse:
        ep, kwargs = self._prepare(
            messages, system, effort, extra_body, temperature, max_tokens, retry_max, timeout
        )
        return ep.normalize(await ep.client.achat(**kwargs))