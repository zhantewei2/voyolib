"""Normalize raw responses from OpenAI chat / OpenAI responses / Anthropic to one shape."""
from typing import Any, TypedDict


class LlmUsage(TypedDict):
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int


class LlmResponse(TypedDict):
    content: str
    reasoning_content: str
    usage: LlmUsage


def split_system(
    messages: list[dict[str, Any]], system: str | None
) -> tuple[str | None, list[dict[str, Any]]]:
    """Pull system-role messages out of messages and merge them into the system argument."""
    parts = [system] if system else []
    rest: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") == "system":
            if isinstance(msg.get("content"), str):
                parts.append(msg["content"])
        else:
            rest.append(msg)
    return "\n".join(parts) or None, rest


def _tokens(usage: dict[str, Any], key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) else 0


def normalize_openai_chat(raw: dict[str, Any]) -> LlmResponse:
    message = ((raw.get("choices") or [{}])[0].get("message")) or {}
    usage = raw.get("usage") or {}
    return {
        "content": message.get("content") or "",
        "reasoning_content": message.get("reasoning_content") or message.get("reasoning") or "",
        "usage": {
            "input_tokens": _tokens(usage, "prompt_tokens"),
            "output_tokens": _tokens(usage, "completion_tokens"),
            "reasoning_tokens": _tokens(usage.get("completion_tokens_details") or {}, "reasoning_tokens"),
        },
    }


def normalize_openai_response(raw: dict[str, Any]) -> LlmResponse:
    content: list[str] = []
    reasoning: list[str] = []
    for item in raw.get("output") or []:
        if item.get("type") == "message":
            content.extend(p.get("text") or p.get("refusal") or "" for p in item.get("content") or [])
        elif item.get("type") == "reasoning":
            reasoning.extend(
                p.get("text") or ""
                for p in [*(item.get("summary") or []), *(item.get("content") or [])]
            )
    usage = raw.get("usage") or {}
    return {
        "content": "".join(content),
        "reasoning_content": "".join(reasoning),
        "usage": {
            "input_tokens": _tokens(usage, "input_tokens"),
            "output_tokens": _tokens(usage, "output_tokens"),
            "reasoning_tokens": _tokens(usage.get("output_tokens_details") or {}, "reasoning_tokens"),
        },
    }


def normalize_anthropic(raw: dict[str, Any]) -> LlmResponse:
    content: list[str] = []
    reasoning: list[str] = []
    for block in raw.get("content") or []:
        if block.get("type") == "text":
            content.append(block.get("text") or "")
        elif block.get("type") == "thinking":
            reasoning.append(block.get("thinking") or "")
    usage = raw.get("usage") or {}
    return {
        "content": "".join(content),
        "reasoning_content": "".join(reasoning),
        "usage": {
            # Anthropic 的 input_tokens 不含缓存命中/写入，统一计入总输入
            "input_tokens": _tokens(usage, "input_tokens")
            + _tokens(usage, "cache_read_input_tokens")
            + _tokens(usage, "cache_creation_input_tokens"),
            "output_tokens": _tokens(usage, "output_tokens"),
            # 思维链 token 计入 output_tokens，无独立字段
            "reasoning_tokens": 0,
        },
    }