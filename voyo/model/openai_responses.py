import json
import logging
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx

from voyo.constants import Constants
from voyo.model.base import ModelUsage
from voyo.model.rate_limit import RateLimiter
from voyo.model.types import ExtraBodyInput, OpenAiResponsesMsg
from voyo.utils.exception import YoModelException
from voyo.utils.exception_type import ExceptionType

logger = logging.getLogger(__name__)

_OK_STATUS = (200, 201, 202)


class OpenAiResponsesClient:
    """httpx 直连 OpenAI Responses API（/v1/responses）；传入 ModelUsage 实例时才统计 token 用量。
    max_workers 与 rpm 默认 0 表示不限制；>0 时由内部 RateLimiter 控制并发与请求节奏。
    thinking_enabled=True 时发送 reasoning={"effort": "high"}，可用 extra_body 覆盖（如 {"reasoning": {"effort": "low"}}）。
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        headers: dict[str, str] | None = None,
        *,
        max_workers: int = 0,
        rpm: int = 0,
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/responses"
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "content-type": "application/json",
            **(headers or {}),
        }
        self._sync_client = httpx.Client()
        self._async_client = httpx.AsyncClient()
        self._limiter = RateLimiter(rpm=rpm, max_workers=max_workers)

    def chat(
        self,
        *,
        model: str,
        messages: list[OpenAiResponsesMsg],
        system: str | None = None,
        thinking_enabled: bool = False,
        extra_body: ExtraBodyInput | None = None,
        headers: dict[str, str] | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        retry_max: int = 1,
        stream: bool = False,
        usage: ModelUsage | None = None,
        timeout: float = 300.0,
    ) -> dict[str, Any] | Iterator[str]:
        """同步调用；stream=True 返回 SSE 行迭代器，否则返回原始响应 dict。
        非流式：每次重试都重新进入 _limiter.acquire_sync（重新抢 sem + 重新节奏控制）。"""
        call_kwargs = dict(
            model=model, messages=messages, system=system, thinking_enabled=thinking_enabled,
            extra_body=extra_body, headers=headers, temperature=temperature, max_tokens=max_tokens,
            stream=stream, usage=usage, timeout=timeout,
        )
        if stream:
            # 流式不能重试（响应已开始流式输出）
            with self._limiter.acquire_sync():
                return self._chat(**call_kwargs)
        for _req_count in range(retry_max):
            try:
                with self._limiter.acquire_sync():
                    return self._chat(**call_kwargs)
            except YoModelException as err:
                logger.error(
                    "openai responses request failed: status=%s body=%s", err.status_code, err.msg,
                )
                self._limiter.is_rate_limited_text(err.status_code, err.msg)
                if _req_count == retry_max - 1:
                    raise err
                continue

    async def achat(
        self,
        *,
        model: str,
        messages: list[OpenAiResponsesMsg],
        system: str | None = None,
        thinking_enabled: bool = False,
        extra_body: ExtraBodyInput | None = None,
        headers: dict[str, str] | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        retry_max: int = 1,
        stream: bool = False,
        usage: ModelUsage | None = None,
        timeout: float = 300.0,
    ) -> dict[str, Any] | AsyncIterator[str]:
        """异步调用；stream=True 返回 SSE 行异步迭代器，否则返回原始响应 dict。
        非流式：每次重试都重新进入 _limiter.acquire（重新抢 asem + 重新节奏控制）。"""
        call_kwargs = dict(
            model=model, messages=messages, system=system, thinking_enabled=thinking_enabled,
            extra_body=extra_body, headers=headers, temperature=temperature, max_tokens=max_tokens,
            stream=stream, usage=usage, timeout=timeout,
        )
        if stream:
            async with self._limiter.acquire():
                return await self._achat(**call_kwargs)
        for _req_count in range(retry_max):
            try:
                async with self._limiter.acquire():
                    return await self._achat(**call_kwargs)
            except YoModelException as err:
                logger.error(
                    "openai responses request failed: status=%s body=%s", err.status_code, err.msg,
                )
                self._limiter.is_rate_limited_text(err.status_code, err.msg)
                if _req_count == retry_max - 1:
                    raise err
                continue

    def _chat(
        self,
        *,
        model: str,
        messages: list[OpenAiResponsesMsg],
        system: str | None = None,
        thinking_enabled: bool = False,
        extra_body: ExtraBodyInput | None = None,
        headers: dict[str, str] | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        stream: bool = False,
        usage: ModelUsage | None = None,
        timeout: float = 300.0,
    ) -> dict[str, Any] | Iterator[str]:
        """单次实际同步请求（不含并发/限速/重试）。"""
        body = self._make_body(
            model=model, messages=messages, system=system, thinking_enabled=thinking_enabled,
            temperature=temperature, max_tokens=max_tokens, extra_body=extra_body, stream=stream,
        )
        merged = {**self._headers, **headers} if headers else self._headers
        if stream:
            return self._stream_sync(body, merged, usage, timeout)
        try:
            resp = self._sync_client.post(self._url, json=body, headers=merged, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise YoModelException(ExceptionType.TIMEOUT, str(exc)) from exc
        if resp.status_code not in _OK_STATUS:
            raise YoModelException(resp.status_code, resp.text)
        raw = resp.json()
        self._collect_usage(usage, raw.get("usage"))
        return raw

    async def _achat(
        self,
        *,
        model: str,
        messages: list[OpenAiResponsesMsg],
        system: str | None = None,
        thinking_enabled: bool = False,
        extra_body: ExtraBodyInput | None = None,
        headers: dict[str, str] | None = None,
        temperature: float = 0.0,
        max_tokens: int = Constants.MAX_TOKENS,
        stream: bool = False,
        usage: ModelUsage | None = None,
        timeout: float = 300.0,
    ) -> dict[str, Any] | AsyncIterator[str]:
        """单次实际异步请求（不含并发/限速/重试）。"""
        body = self._make_body(
            model=model, messages=messages, system=system, thinking_enabled=thinking_enabled,
            temperature=temperature, max_tokens=max_tokens, extra_body=extra_body, stream=stream,
        )
        merged = {**self._headers, **headers} if headers else self._headers
        if stream:
            return self._stream_async(body, merged, usage, timeout)
        logger.info("openai responses request start: model=%s stream=False timeout=%s", model, timeout)
        _t0 = time.monotonic()
        try:
            resp = await self._async_client.post(self._url, json=body, headers=merged, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise YoModelException(ExceptionType.TIMEOUT, str(exc)) from exc
        if resp.status_code not in _OK_STATUS:
            raise YoModelException(resp.status_code, resp.text)
        raw = resp.json()
        self._collect_usage(usage, raw.get("usage"))
        elapsed_s = time.monotonic() - _t0
        u = raw.get("usage") or {}
        logger.info(
            "openai responses request done: model=%s elapsed_s=%.3f input_tokens=%s output_tokens=%s total_tokens=%s",
            model, elapsed_s, u.get("input_tokens"), u.get("output_tokens"), u.get("total_tokens"),
        )
        return raw

    @staticmethod
    def _make_body(
        *, model: str, messages: list[OpenAiResponsesMsg], system: str | None,
        thinking_enabled: bool, temperature: float, max_tokens: int,
        extra_body: ExtraBodyInput | None, stream: bool,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "input": messages,
            "max_output_tokens": max_tokens,
            "temperature": temperature,
            "stream": stream,
        }
        if system:
            body["instructions"] = system
        if thinking_enabled:
            body["reasoning"] = {"effort": "high"}
        if extra_body:
            body.update(extra_body)
        return body

    def _stream_sync(self, body: dict[str, Any], headers: dict[str, str], usage: ModelUsage | None, timeout: float) -> Iterator[str]:
        stream_usage: dict[str, Any] = {}
        try:
            with self._sync_client.stream("POST", self._url, json=body, headers=headers, timeout=timeout) as resp:
                if resp.status_code not in _OK_STATUS:
                    resp.read()
                    raise YoModelException(resp.status_code, resp.text)
                for line in resp.iter_lines():
                    if not line:
                        continue
                    event = self._parse_event(line)
                    if event:
                        u = self._event_usage(event)
                        if u:
                            stream_usage = u
                    yield f"{line}\n"
        except httpx.TimeoutException as exc:
            raise YoModelException(ExceptionType.TIMEOUT, str(exc)) from exc
        self._collect_usage(usage, stream_usage)

    async def _stream_async(self, body: dict[str, Any], headers: dict[str, str], usage: ModelUsage | None, timeout: float) -> AsyncIterator[str]:
        stream_usage: dict[str, Any] = {}
        try:
            async with self._async_client.stream("POST", self._url, json=body, headers=headers, timeout=timeout) as resp:
                if resp.status_code not in _OK_STATUS:
                    await resp.aread()
                    raise YoModelException(resp.status_code, resp.text)
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    event = self._parse_event(line)
                    if event:
                        u = self._event_usage(event)
                        if u:
                            stream_usage = u
                    yield f"{line}\n"
        except httpx.TimeoutException as exc:
            raise YoModelException(ExceptionType.TIMEOUT, str(exc)) from exc
        self._collect_usage(usage, stream_usage)

    @staticmethod
    def _collect_usage(usage: ModelUsage | None, raw_usage: dict[str, Any] | None) -> None:
        if usage is None:
            return
        u = raw_usage or {}
        # Responses API 字段与 ModelUsage 基本同名，仅 cached_tokens 需映射
        mapped = {
            "input_tokens": u.get("input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0),
            "cache_read_input_tokens": (u.get("input_tokens_details") or {}).get("cached_tokens", 0),
        }
        usage.add(mapped)
        logger.info("usage: input_tokens=%s output_tokens=%s", usage.input_tokens, usage.output_tokens)

    @staticmethod
    def _event_usage(event: dict[str, Any]) -> dict[str, Any] | None:
        """response.completed 事件的 data.response.usage 携带最终用量。"""
        if event.get("type") == "response.completed":
            return (event.get("response") or {}).get("usage")
        return None

    @staticmethod
    def _parse_event(line: str) -> dict[str, Any] | None:
        # event 类型同时冗余在 data JSON 的 type 字段里，只需解析 data 行
        if not line.startswith("data:"):
            return None
        data = line[5:].strip()
        if not data or data == "[DONE]":
            return None
        try:
            return json.loads(data)
        except ValueError:
            return None
