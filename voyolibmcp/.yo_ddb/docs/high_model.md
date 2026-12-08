# voyo HighModelClient — 多模型加权路由

按 weight 加权随机选择内部 client 发起调用，实现多模型 / 多密钥的流量分摊；支持 OpenAI chat/completions、OpenAI Responses、Anthropic Messages 三类接口。

```python
from voyo.model.high_model import HighModelClient
from voyo.model.base import ModelUsage

client = HighModelClient([
    {
        "model_type": "openai",
        "model_name": "qwen-max",
        "model_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model_token": "key1",
        "model_weight": 2,      # 权重越大被选中概率越高
        "max_workers": 0,       # 0 = 不限制并发
        "rpm": 0,               # 0 = 不限速
    },
    {
        "model_type": "openai_response",
        "model_name": "MiniMax-M3.1-Flash",
        "model_url": "https://api.minimax.cn/v1",
        "model_token": "key2",
        "model_weight": 1,
    },
    {
        "model_type": "anthropic",
        "model_name": "claude-sonnet-5",
        "model_url": "https://api.anthropic.com",
        "model_token": "key3",
        "model_weight": 1,
    },
])

raw = client.chat(
    messages=[{"role": "user", "content": "你好"}],
    system=None,
    effort="none",              # none/low/high/max
    temperature=0.0,
    max_tokens=40960,           # 默认 Constants.MAX_TOKENS
    retry_max=1,
    stream=False,
    usage=ModelUsage(),         # 可选，传入才统计
    timeout=300.0,
)

# 异步调用
raw = await client.achat(...)
```

**说明：**
- config 字段：`model_type`（`openai` / `openai_response` / `anthropic`）、`model_name`、`model_url`、`model_token`、`model_weight`（默认 1）、`max_workers` / `rpm`（默认 0 不限制）
- 每次调用按 weight 加权随机选择一个模型；调用量大时分布趋近权重比例
- 返回原始响应 dict（三种接口各自格式）；`stream=True` 返回 SSE 行迭代器
- `model_type` 不支持时抛 `ValueError`；上游错误抛 `YoModelException`