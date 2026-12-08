# voyo LlmPool — 多模型加权轮询池

在 OpenAI chat/completions、OpenAI Responses、Anthropic Messages 三类接口上做平滑加权轮询（smooth weighted round-robin），响应统一归一化为 `LlmResponse`；不提供流式。

```python
from voyo.model.llm_pool import LlmPool

pool = LlmPool()
pool.add_llm("openai_chat", "qwen-max", "https://dashscope.aliyuncs.com/compatible-mode/v1", api_key="key1", weight=2)
pool.add_llm("openai_response", "MiniMax-M3.1-Flash", "https://api.minimax.cn/v1", api_key="key2")
pool.add_llm("anthropic", "claude-sonnet-5", "https://api.anthropic.com", api_key="key3")

resp = pool.chat(
    messages=[
        {"role": "system", "content": "你是助手"},
        {"role": "user", "content": "你好"},
    ],
    system=None,              # system 角色消息自动摘出并并入 system 参数
    effort="none",            # none/low/high/max
    extra_body=None,
    temperature=0.0,
    max_tokens=40960,         # 默认 Constants.MAX_TOKENS
    retry_max=1,
    timeout=300.0,
)
print(resp["content"], resp["reasoning_content"], resp["usage"])

# 异步调用
resp = await pool.achat(...)
```

**说明：**
- `add_llm(model_type, model_name, base_url, api_key="", weight=1)`: `model_type` 可选 `openai_chat` / `openai_response` / `anthropic`；`weight` 必须 >= 1，越大被选中越频繁
- 返回 `LlmResponse`: `content`、`reasoning_content`、`usage`（`input_tokens` / `output_tokens` / `reasoning_tokens`），三种协议响应已归一化
- `messages` 统一用 OpenAI chat 风格；字符串 system 消息会被合并进 `system` 参数，同一份入参可直接分发给三种接口
- 池为空或 `model_type` 未知抛 `ValueError`；上游失败抛 `YoModelException`