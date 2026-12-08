"""导入 mysql / oracle / sqlite / unique_id / logger / methods / ai工具 文档索引。"""

from __future__ import annotations

import sys

from po_docs_db import PoDocsDB

from voyolibmcp.po_docs import DEFAULT_DB_PATH, DEFAULT_DOCS_DIR

# seed 在单线程主进程中运行，直接使用独立连接，不走 server 的单线程 worker
po_docs_db = PoDocsDB(db_path=str(DEFAULT_DB_PATH), docs_dir=str(DEFAULT_DOCS_DIR))

SEEDS: list[dict[str, str]] = [
    {
        "type": "python",
        "lang": "mysql",
        "question": "mysql 连接池 写sql 事务 @Transaction",
        "doc_name": "mysql",
    },
    {
        "type": "python",
        "lang": "oracle",
        "question": "oracle 连接池 写sql 事务 @transaction",
        "doc_name": "oracle",
    },
    {
        "type": "python",
        "lang": "sqlite",
        "question": "sqlite 数据库文件 写sql 事务 @Transaction",
        "doc_name": "sqlite",
    },
    {
        "type": "python",
        "lang": "pg",
        "question": "postgresql postgres pg 连接池 写sql 事务 @transaction",
        "doc_name": "pg",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "unique_id 唯一 ID 分布式 ID",
        "doc_name": "unique_id",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "logger 日志 init_logger 全局日志",
        "doc_name": "logger",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "FastAPI fastApi接口响应 返回格式 json gzip",
        "doc_name": "methods",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "openai OpenAiClient LLM 大模型 对话 chat 流式 重试 dashscope qwen",
        "doc_name": "openai",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "openai responses OpenAiResponsesClient Responses API LLM 大模型 对话 流式 重试 reasoning minimax instructions",
        "doc_name": "openai_responses",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "high_model HighModelClient 模型池 模型路由 负载均衡 加权随机 多模型 多密钥 openai anthropic",
        "doc_name": "high_model",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "embedding EmbeddingClient 向量 嵌入 embed text-embedding",
        "doc_name": "embedding",
    },
    {
        "type": "tool",
        "lang": "common",
        "question": "chunk chunk_split_paragraph 文本分块 切分 token 段落",
        "doc_name": "chunk",
    },
]


def main() -> None:
    DEFAULT_DOCS_DIR.mkdir(parents=True, exist_ok=True)

    if "--clear" in sys.argv:
        documents = po_docs_db.list().documents
        for doc in documents:
            po_docs_db.delete(id=doc.id)
        print(f"已清理 {len(documents)} 条旧文档")

    for entry in SEEDS:
        doc_path = DEFAULT_DOCS_DIR / f"{entry['doc_name']}.md"
        content = doc_path.read_text(encoding="utf-8")
        result = po_docs_db.write(
            type=entry["type"],
            lang=entry["lang"],
            question=entry["question"],
            doc_name=entry["doc_name"],
            content=content,
        )
        print(f"写入: {entry['doc_name']} (id={result.id})")

    total = len(po_docs_db.list().documents)
    print(f"数据库共 {total} 条文档")
    po_docs_db.close()


if __name__ == "__main__":
    main()
