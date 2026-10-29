from typing import Any

from voyo.model.types import ExtraBodyInput, ThinkingEffort


class ModelUsage:
    """单次/多次调用的 token 用量，由调用方 new 实例传入，调用后读取。"""

    def __init__(self) -> None:
        self.input_tokens = 0
        self.output_tokens = 0
        self.input_cache_tokens = 0
        self.cache_creation_tokens = 0

    def add(self, usage: dict[str, Any] | None) -> None:
        if not usage:
            return
        self.input_tokens += usage.get("input_tokens", 0)
        self.output_tokens += usage.get("output_tokens", 0)
        self.input_cache_tokens += usage.get("cache_read_input_tokens", 0)
        self.cache_creation_tokens += usage.get("cache_creation_input_tokens", 0)

    def __repr__(self) -> str:
        return (
            f"ModelUsage(input={self.input_tokens}, output={self.output_tokens}, "
            f"cache_read={self.input_cache_tokens}, cache_creation={self.cache_creation_tokens})"
        )


def apply_thinking(effort: ThinkingEffort, body: dict[str, Any]) -> None:
    """按 effort 往 body 写入各家思考开关/强度的兼容写法，extra_body 后置 update 可覆盖。
    anthropic: thinking.type + output_config.effort；openai: reasoning / reasoning_effort；
    qwen(vllm): chat_template_kwargs.enable_thinking。"""
    if effort not in ("none", "low", "high", "max"):
        raise ValueError(f"effort 仅支持 none/low/high/max: {effort}")
    on = effort != "none"
    body["thinking"] = {"type": "enabled" if on else "disabled"}
    body["enabled_thinking"] = on
    chat_kwargs = dict(body.get("chat_template_kwargs") or {})
    chat_kwargs["enable_thinking"] = on
    body["chat_template_kwargs"] = chat_kwargs
    if on:
        body["output_config"] = {**(body.get("output_config") or {}), "effort": effort}
        body["reasoning"] = {"effort": effort}
        body["reasoning_effort"] = effort


def build_body(
    *,
    model: str,
    messages: list[dict[str, Any]],
    system: str | None,
    effort: ThinkingEffort = "none",
    temperature: float,
    max_tokens: int,
    extra_body: ExtraBodyInput | None,
    stream: bool,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": stream,
    }
    if system:
        body["system"] = system

    apply_thinking(effort, body)

    if extra_body:
        body.update(extra_body)

    return body
