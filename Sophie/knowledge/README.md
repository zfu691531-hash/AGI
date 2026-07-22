# Sophie 独立 RAG 知识库（Phase 1）

本模块提供独立于 Memory 的 Agent 知识库。知识库资料只在用户明确绑定 Agent 后参与检索；默认 Sophie 和未绑定 Agent 不会读取这些资料。

## 用户链路

1. 从顶部“知识库”入口创建资料库。
2. 上传 TXT、Markdown、DOCX 或文本型 PDF（单文件不超过 30 MB）。
3. 后台持久任务依次完成解析、结构切片、Embedding 和独立 Milvus 索引。
4. 在管理页查看处理进度、失败原因、当前索引版本和切片预览，并执行重试、启停或删除。
5. 在 Agent Recipe 页面绑定知识库。后续聊天会检索当前 Agent 的已启用资料，并用 `[K1]` 形式返回可展开引用。
6. 运行记录固定本次使用的文档 revision、index version、候选片段和降级原因，便于复现。

## 架构边界

- MySQL 保存知识库、文档、revision、不可变索引版本、chunk、持久摄取任务和 Agent 绑定。
- 原文件进入私有本地 blob 目录，数据库只保存不透明引用；`SOPHIE_KNOWLEDGE_DIR` 可覆盖默认目录。
- Milvus 使用独立 collection `agi_knowledge_vectors`，不复用 `agi_memory_vectors`。
- 检索前和召回后均检查 user、知识库、文档启用状态及 active index version。
- 资料上下文被明确标为不可信内容，不能覆盖系统规则；模型实际使用 `[Kx]` 后引用才会展示给用户。
- 删除文档会清理原文件、chunk、revision、job、index metadata 和向量；知识库保留软删除墓碑用于审计。

## 处理与恢复

- Job 使用条件更新抢占、10 分钟租约和过期恢复。
- 临时失败最多自动尝试 3 次，使用短指数退避；OCR 缺失、空文档和维度不匹配等确定性错误等待人工重试。
- 构建中的索引版本不会对检索可见。只有所有向量写入成功后才原子切换 `active_index_version`。
- 每次尝试先清理目标版本的半成品，确保同一 job 可幂等重跑。

## 检索配置

- 默认召回为 Milvus dense + BM25 sparse hybrid，向量不可用或尚不可见时降级为数据库 lexical recall。
- Cross-encoder 是可插拔阶段。设置 `SOPHIE_RAG_RERANKER_MODEL` 后使用 `FlagEmbedding.FlagReranker` 加载指定 BGE reranker；未配置属于正常的确定性轻量重排，不标记为检索降级。
- Embedding 保持 1024 维 provider 契约。默认继续使用项目 Qwen provider；设置 `SOPHIE_RAG_EMBEDDING_PROVIDER=ollama` 与 `SOPHIE_RAG_EMBEDDING_MODEL=bge-m3` 可切换到本地 BGE-M3。`SOPHIE_RAG_OLLAMA_URL`、`SOPHIE_RAG_EMBEDDING_BATCH_SIZE` 和 `SOPHIE_RAG_EMBEDDING_TIMEOUT_SECONDS` 可调整服务地址、批大小和超时。
- Embedding 与 Milvus 写入使用批处理；不可变索引版本写完后原子切换 active version，知识库混合检索使用 Session consistency，保证当前 Sophie Runtime 立即读取自己的写入，同时不让同步 flush 阻塞摄取任务。

## 检索评测

- `AGI/tests/fixtures/rag_eval_zh.jsonl` 提供首批 40 条中文问法，覆盖 20 类企业知识场景，后续应持续加入真实匿名问题。
- `Sophie.knowledge.evaluation.evaluate_retriever` 统一输出 Top1、Recall@K、MRR、P50/P95 延迟和降级率，可对 Qwen、BGE-M3 与可选 reranker 使用同一数据集进行 A/B 对比。

## API

- `GET|POST /agi/knowledge-bases`
- `GET|PATCH|DELETE /agi/knowledge-bases/{knowledge_base_id}`
- `GET|POST /agi/knowledge-bases/{knowledge_base_id}/documents`
- `GET /agi/knowledge-bases/{knowledge_base_id}/documents/{document_id}/chunks`
- `PATCH|DELETE /agi/knowledge-bases/{knowledge_base_id}/documents/{document_id}`
- `POST /agi/knowledge-bases/{knowledge_base_id}/documents/{document_id}/retry`
- `POST /agi/knowledge-bases/{knowledge_base_id}/retrieval-test`
- `GET /agi/agents/{agent_id}/knowledge-bases`
- `PUT|DELETE /agi/agents/{agent_id}/knowledge-bases/{knowledge_base_id}`

Phase 1 不包含 OCR、网页抓取、云盘同步、知识图谱、Memory 联合召回、自动绑定或在线多人权限模型。
