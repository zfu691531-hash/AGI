# RAG、上下文管理、大模型记忆边界

## 文档定位

- **解决什么问题**：防止把 RAG、上下文管理、聊天记录、大模型自带记忆都混成 `memory_agent`。
- **适合谁读**：Orchestrator 开发者、RAG 开发者、`memory_agent` 开发者、前端观测页开发者。
- **和其他文档的关系**：本文件是边界说明；`memory_agent` 细节看 `03`，数据/API 看 `08`，前端展示看 `11`，分类器、reranker 和微调路线看 `12`。

## 最终边界

```mermaid
flowchart LR
  INPUT["当前请求"] --> CTX["上下文管理\n临时装配"]
  CTX --> LLM["模型调用"]

  CTX -->|长期经验| MEM["memory_agent"]
  CTX -->|公共知识| RAG["电商 RAG"]
  CTX -->|最近消息| RECENT["最近对话"]
  CTX -->|工具结果| TOOL["Tool Results"]
  LLM -.可选体验增强.-> LMMEM["大模型自带记忆"]

  MEM --> PM["Private Memory"]
  MEM --> SM["Shared Memory"]
  MEM --> WM["Working Memory"]
  RAG --> KB["商品/规则/SOP/商家说明"]
```

| 能力 | 解决什么 | 生命周期 | 数据来源 | 是否长期主库 | 项目归属 |
| --- | --- | --- | --- | --- | --- |
| 上下文管理 | 本轮模型调用放什么 | 秒级到会话级 | 当前输入、最近对话、记忆/RAG/工具片段 | 否 | 电商 Orchestrator |
| RAG | 找公共知识依据 | 文档版本周期 | 商品、规则、SOP、商家服务说明 | 否 | 电商知识能力 |
| 大模型自带记忆 | 模型平台体验增强 | 不可控或半可控 | 模型厂商机制 | 否 | 不作为核心依赖 |
| 分类器 / reranker / 微调模型 | 分类、重排、结构化输出和领域表达增强 | 模型版本周期 | trace、标注样本、评测集 | 否 | 模型训练支撑层 |
| 普通聊天记录 | 原始消息留存 | 原始留存周期 | 对话消息 | 否，只是 R 层素材 | Raw Ledger 原料 |
| `memory_agent` | 长期个体/共享经验治理 | 长期 | 对话、订单、工具、反馈、事件 | 是 | 独立记忆服务 |

## 上下文管理不是 `memory_agent`

上下文管理负责当前这一次模型调用前，往 prompt/messages 里放什么。

```mermaid
flowchart TD
  CA["ContextAssembler"] --> SYS["系统指令"]
  CA --> CUR["当前用户输入"]
  CA --> REC["最近几轮对话"]
  CA --> MEM["memory_agent 召回"]
  CA --> RAG["RAG 召回"]
  CA --> TOOL["工具结果"]
  CA --> FORMAT["输出格式约束"]

  SYS --> PROMPT["Prompt / Messages"]
  CUR --> PROMPT
  REC --> PROMPT
  MEM --> PROMPT
  RAG --> PROMPT
  TOOL --> PROMPT
  FORMAT --> PROMPT
```

上下文管理可以包含：

- 当前输入。
- 最近几轮对话。
- `memory_agent` 召回结果。
- RAG 召回结果。
- 工具返回结果。
- 输出格式和安全规则。

但它不负责：

- 长期保存。
- 置信度治理。
- 记忆合并、遗忘、抽象。
- 共享记忆发布。

## RAG 不是 `memory_agent`

RAG 负责公共知识检索。

```mermaid
flowchart LR
  subgraph RAGBOX["RAG：公共知识"]
    DOC["商品/规则/政策/SOP 文档"]
    CHUNK["Chunk + Metadata"]
    IDX["向量 / BM25 / 图谱索引"]
    RET["检索与引用"]
  end

  subgraph MEMBOX["memory_agent：经历与状态"]
    EVT["对话/订单/工具结果/反馈"]
    NODE["Memory Unit / RWEGOSM"]
    RECALL["个体/共享记忆召回"]
  end

  DOC --> CHUNK --> IDX --> RET
  EVT --> NODE --> RECALL
```

RAG 放：

- 商品说明、SKU 参数。
- 平台售后政策。
- 商家服务说明。
- 本地生活门店服务范围。
- 风控合规规则。
- 运营 SOP。

`memory_agent` 放：

- 用户偏好、预算、禁忌。
- 商家画像、履约表现。
- 历史购买/售后体验。
- 长期复购规律。
- Agent 策略经验。
- 城市/品类/平台共享经验。

## 微调模型、分类器和 reranker 的边界

分类器、reranker、LoRA/SFT/DPO 都是支撑能力，不是新的长期主库。

```mermaid
flowchart LR
  CLS["分类器\nintent / risk / memory"] --> ORCH["Orchestrator"]
  RR["reranker\nmemory / RAG / candidates"] --> RET["Retrieval / Ranking"]
  FT["LoRA / SFT\n结构化输出 / 话术"] --> AGENT["Business Agent"]

  ORCH --> TRACE["Trace / PredictionLog"]
  RET --> TRACE
  AGENT --> TRACE

  MEM["memory_agent\n证据链/治理/长期记忆"] -.不被替代.-> TRACE
  CORE["业务事实系统\n订单/库存/支付/履约/售后"] -.不被替代.-> TRACE
```

它们可以做：

- 辅助 Orchestrator 识别意图、槽位、`task_type`、`risk_level` 和 Agent 路由。
- 辅助 `memory_agent` 判断 function、layer、scope、shared candidate。
- 辅助 RAG、memory recall、商品候选做重排。
- 辅助 Agent 学习结构化输出、tool call 格式、导购或售后表达。

它们不能做：

- 不能成为 `memory_agent`，不负责 evidence、版本、合并、遗忘、共享发布。
- 不能成为业务事实主库，不决定库存、价格、订单、支付、退款、履约状态。
- 不能绕过上下文管理直接把历史样本注入 prompt。
- 不能在无 `model_version`、无评测、无 trace 的情况下替换线上判断。

## 大模型自带记忆不是项目级 `memory_agent`

```mermaid
flowchart TD
  LLM["大模型自带记忆"] --> P1["不可完全审计"]
  LLM --> P2["不可稳定迁移"]
  LLM --> P3["难治理/纠错/删除"]
  LLM --> P4["主体隔离弱"]
  LLM --> P5["难接业务事件"]

  PROJ["项目级 memory_agent"] --> A1["可审计"]
  PROJ --> A2["可迁移"]
  PROJ --> A3["可治理"]
  PROJ --> A4["按租户/主体/范围隔离"]
  PROJ --> A5["可接订单/履约/售后事件"]
```

大模型自带记忆最多作为体验增强，不作为核心依赖。

## 聊天记录不是完整记忆

普通聊天记录只解决原始对话留存。它可以成为 R 层 Raw Ledger，但还没有完成记忆智能体的关键步骤。

```mermaid
flowchart LR
  CHAT["聊天记录"] --> RAW["R 层原始账本"]
  RAW --> FORM["Memory Formulation"]
  FORM --> UNIT["Memory Unit"]
  UNIT --> EVO["Memory Evolution"]
  EVO --> RECALL["Memory Retrieval"]
```

聊天记录缺少：

- 事实、偏好、经历、策略分类。
- 置信度。
- 证据链。
- 合并/更新/遗忘。
- private/shared/working 范围。
- 召回策略和 token 预算。

## 电商 RAG 设计

```mermaid
flowchart LR
  DOC["商品/规则/SOP/商家文档"] --> PARSE["解析清洗"]
  PARSE --> CHUNK["分块"]
  CHUNK --> META["元数据"]
  META --> VEC["向量索引"]
  META --> BM25["BM25/全文索引"]
  META --> GRAPH["知识图谱"]
  Q["Agent 查询"] --> RET["多路召回"]
  VEC --> RET
  BM25 --> RET
  GRAPH --> RET
  RET --> RERANK["融合重排"]
  RERANK --> CITE["来源引用"]
```

知识对象：

| 对象 | 作用 |
| --- | --- |
| `KnowledgeDocument` | 原始文档、版本、来源、权限 |
| `KnowledgeChunk` | 可召回片段 |
| `KnowledgeEntity` | 商品、品牌、商家、门店、品类、规则等实体 |
| `KnowledgeRelation` | 包含、适配、禁忌、替代、前置条件等关系 |

MVP 可以先做简单规则表、BM25 或向量 fallback；后续再引入图谱和重排。

## 协作示例

例子：“今晚帮我推荐能送到的生鲜套餐。”

```mermaid
flowchart TD
  Q["用户请求"] --> CTX["ContextAssembler"]
  CTX --> MEM1["召回 Private Memory\n预算 口味 过敏 历史体验"]
  CTX --> MEM2["召回 Shared Memory\n城市履约 品类规律"]
  CTX --> RAG["检索商品/规则/商家服务"]
  CTX --> CORE["查询库存/价格/配送"]
  MEM1 --> PACK["上下文包"]
  MEM2 --> PACK
  RAG --> PACK
  CORE --> PACK
  PACK --> AGENT["商品/库存智能体"]
```

输出来源分工：

- “不吃香菜”：来自 Private Memory。
- “周五晚火锅食材需求高”：来自 Shared Memory。
- “商家配送范围”：来自 RAG 或业务系统。
- “当前库存和价格”：来自业务系统。

## 前端观测要求

前端必须并列展示 Memory 与 RAG，避免混淆：

| 面板 | 必须展示 |
| --- | --- |
| Context 面板 | 当前输入、最近对话、memory items、RAG chunks、tool results、token budget |
| Memory Recall 面板 | private/shared/working、why_recalled、evidence_refs、confidence |
| RAG Recall 面板 | doc_id、chunk_id、version、source、score、有效期 |
| Model Prediction 面板 | model_version、prediction、confidence、fallback、decision impact |
| Tool 面板 | 业务事实来源、库存/价格/订单状态 |

## 开发检查清单

新增字段或模块前，先问：

1. 这是公共知识，还是个体/群体经历？
2. 它是否需要长期治理、证据链、置信度和删除/纠错？
3. 它是否只是本轮 prompt 需要的临时片段？
4. 它是否是确定性交易事实？
5. 它是否可以由业务主库/RAG 直接回答？
6. 它是否只是分类、排序或格式优化，应该进入模型支撑层而不是主数据系统？

判断结果：

- 公共知识：进 RAG。
- 临时片段：进上下文管理。
- 交易事实：进业务系统。
- 长期经历/状态/偏好/策略：进 `memory_agent`。
- 分类、重排、微调输出：进模型支撑层，并写 PredictionLog。

## 不应该做什么

- 不把向量库等同于 `memory_agent`。
- 不把 RAG chunk 当成用户偏好。
- 不把聊天历史直接注入长期画像。
- 不依赖模型自带记忆做租户级、主体级记忆。
- 不让上下文装配层承担记忆演化职责。
- 不让分类器、reranker 或微调模型承担业务事实主库和记忆治理职责。

## 下一步落点

1. 在 `commerce_agent_cluster` 中实现 `ContextAssembler`，记录每次装配明细。
2. 在 `memory_agent` recall 响应中提供 evidence/why/risk。
3. 在前端 Trace 详情中把 Context、Memory、RAG、Tool 分开展示。
