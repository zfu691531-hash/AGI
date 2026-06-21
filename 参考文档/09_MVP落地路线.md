# MVP 落地路线

## 文档定位

- **解决什么问题**：把双目标架构拆成可执行的 MVP 阶段，明确先做什么、暂不做什么、如何验收。
- **适合谁读**：项目执行者、后端/前端开发者、测试、后续 AI / Codex vibecoding 执行者。
- **和其他文档的关系**：本文件是开发路线；架构边界看 `01`，接口看 `08`，前端细节看 `11`，模型训练与微调路线看 `12`。

## MVP 目标

MVP 只验证三件事：

1. **电商集群智能体能跑通真实业务闭环**：用户提出消费需求，系统解析、召回记忆、匹配商品、过滤风险、输出推荐、记录反馈。
2. **`memory_agent` 能作为独立记忆服务参与闭环**：召回能影响推荐，反馈能形成新记忆，后续任务能再次召回。
3. **V0 前端观测台能看清真实链路**：trace/task/agent/memory/RAG/tool/decision/feedback 都能 drill down。

不做：

- 不做完整 22 个 Agent。
- 不做真实支付。
- 不从零训练大模型，不把模型训练写成第三个项目目标。
- 不做复杂低代码工作流平台。
- 不把 RAG、调度、容灾、前端大屏拆成独立新项目。
- 不做空壳首页或纯展示 Dashboard。

## MVP 总流程

```mermaid
flowchart TD
  U["用户输入消费需求"] --> FE["V0 前端观测台\n请求输入"]
  FE --> API["commerce_agent_cluster API"]
  API --> BA["买家智能体解析需求"]
  BA --> MEM1["memory_agent recall\n买家单体记忆"]
  BA --> MEM2["memory_agent recall\n共享品类/城市经验"]
  BA --> RAG["电商 RAG/规则 fallback"]
  BA --> PI["商品/库存智能体\n假商品库匹配"]
  PI --> RS["运营/策略智能体\n基础合规过滤"]
  RS --> OUT["输出推荐方案"]
  OUT --> FB["用户接受/拒绝/修改"]
  FB --> MEM3["memory_agent feedback/extract"]
  API --> TRACE["Trace / Task / Step / Decision Log"]
  TRACE --> FE
```

## 阶段 0：文档收敛

目标：

- 只保留正式项目文档。
- 明确项目只有两个目标。
- 前端定位为观测面、操作面、产品化体验面。

产物：

- `参考文档/00_项目总览.md` 到 `99_来源采纳说明.md`。

验收：

- 读者只看新文档即可理解项目目标、架构、边界、MVP、前端路线和后续演进。

## 阶段 1：补强 `memory_agent` MVP

目标：

让当前 `memory_platform` 从“可运行记忆平台”增强为可被电商 Agent 调用的 `memory_agent`。

任务：

| 优先级 | 任务 | 说明 |
| --- | --- | --- |
| P0 | 标准化 Memory Unit | 在 DTO / domain 中明确 form、function、layer、scope |
| P0 | subject/scope 兼容 | 先在 metadata 支持 buyer、merchant、agent、shared |
| P0 | ecommerce 插件增强 | 抽取预算、品类、品牌、配送偏好、售后体验、商家画像 |
| P0 | recall 响应增强 | 返回 `evidence_refs`、`why_recalled`、`risk_notes` |
| P1 | Evolution Engine 雏形 | 合并、更新、遗忘、抽象先做规则版 |
| P1 | Shared Memory Candidate | 从多次反馈中生成共享候选，先不自动发布 |
| P1 | HOT Working Memory | InMemory/Redis fallback 支持当前任务短期状态 |

验收：

- 输入一条电商事件能抽取偏好/事实/经历。
- 召回能区分 private、shared、working。
- 用户连续拒绝进口品牌后，后续推荐降低进口品牌权重。
- 召回结果有证据来源和原因说明。

## 阶段 1A：模型训练 MVP 支撑

目标：

先沉淀模型训练闭环需要的数据、标注规范、规则 baseline 和预测日志，不急于训练大模型。

任务：

| 优先级 | 任务 | 说明 |
| --- | --- | --- |
| P0 | 规则 baseline | 意图识别、风险判级、记忆 function/layer/scope 先用规则 |
| P0 | TrainingSample 规范 | 从 Trace、Task、Step、AgentResult、Memory、RAG、Tool、Decision、Feedback 导出样本 |
| P0 | Label 规范 | 定义 intent、slot、risk、memory_function、RWEGOSM layer、feedback polarity 的 label 空间 |
| P0 | PredictionLog | 即使使用规则，也记录 prediction、confidence、fallback、decision_impact |
| P1 | 小分类器数据集 | 先覆盖意图识别、风险判级、记忆分类三类任务 |
| P1 | EvaluationRun | 建立 accuracy、F1、风险召回、schema 通过率、延迟等离线评测 |
| P1 | Bad case 回流 | V0/V1 前端可标记错误样本，进入待标注池 |

短期不做：

- 不从零训练 LLM。
- 不做无法评测的“万能 Agent 模型”。
- 不用模型替代订单、库存、支付、履约、售后事实系统。

验收：

- 每个请求能看到规则或模型的预测日志。
- 至少能导出 intent / risk / memory classification 三类训练样本。
- V0 前端能展示 `model_version`、prediction、confidence、fallback 状态。
- 规则 baseline 和后续小分类器可以用同一套 EvaluationRun 对比。

## 阶段 2：新建 `commerce_agent_cluster`

目标：

建立电商集群智能体主应用，先打通最小推荐闭环。

建议目录：

```text
commerce_agent_cluster/
  pyproject.toml
  README.md
  src/commerce_agent_cluster/
    interface/
      api.py
    application/
      orchestrator.py
      context.py
      commands.py
      dto.py
    domain/
      tasks.py
      messages.py
      agents.py
      commerce_models.py
    agents/
      buyer_agent.py
      product_inventory_agent.py
      strategy_agent.py
    infrastructure/
      memory_client.py
      catalog_repository.py
      rag_retriever.py
      trace_repository.py
      tool_adapters/
  tests/
```

MVP Agent：

- 买家智能体。
- 商品/库存智能体。
- 运营/策略智能体。

验收：

- `POST /v1/recommendations` 能返回推荐方案。
- 一个请求具备完整 `trace_id`。
- 调用 `memory_agent` recall。
- 读取假商品库或 SQLite 商品库。
- 用户反馈写回 `memory_agent`。

## 阶段 3：V0 最小前端观测台

目标：

让开发者和产品能看清一次真实请求的完整链路。V0 是 MVP 的组成部分，不是后期装饰。

页面最小集：

| 页面/面板 | 必须展示 |
| --- | --- |
| Trace 列表 | `trace_id`、`task_id`、状态、风险等级、耗时、失败 Step |
| 请求输入 | 可提交推荐需求，得到 `trace_id` |
| Trace 详情 | Task、Step 时间线、Memory、RAG、Tool、Decision、Feedback |
| Memory 面板 | private/shared/working、why、evidence、confidence、写回状态 |
| RAG 面板 | doc/chunk/version/source/score |
| Tool 面板 | 工具名、payload 摘要、状态、错误码、重试 |
| Decision 面板 | 候选、证据、冲突、裁决、降级原因 |
| Feedback 面板 | 接受/拒绝/修改、写回状态、新 Memory Unit |
| Model 面板 | `model_version`、prediction、confidence、fallback、bad case 标记 |

验收：

- 能提交“今晚 100 元以内生鲜，30 分钟能送到”。
- 能看到买家、商品/库存、运营/策略等步骤。
- 能看到 memory recall 和 RAG recall 的差异。
- 能提交反馈并看到 `memory_agent` 写回状态。
- 任一失败能定位到 Step、错误码、是否重试或进入 DLQ。

## 阶段 4：推荐闭环

第一条闭环：

```text
用户输入
-> parse demand
-> recall buyer private memory
-> recall shared category/city memory
-> retrieve product candidates
-> risk/compliance filter
-> response
-> feedback/extract
-> trace workbench 可观测
```

示例场景：

1. 用户说：“今晚 100 元以内生鲜，30 分钟能送到。”
2. 系统召回：用户优先同城配送、不喜欢进口品牌。
3. 系统匹配：本地商家生鲜套餐。
4. 系统输出：推荐 2 到 3 个方案及理由。
5. 用户拒绝某方案，说“不想要进口牛肉”。
6. 系统写入偏好记忆。
7. 再次推荐时降低进口牛肉权重。

验收指标：

| 指标 | MVP 目标 |
| --- | --- |
| 需求解析 | 能识别品类、预算、履约时效 |
| 召回影响 | 召回结果能改变排序或推荐理由 |
| 响应可解释 | 推荐包含简短理由和来源 |
| 反馈闭环 | 接受/拒绝写回记忆 |
| 降级 | `memory_agent` 不可用时仍能给基础推荐 |
| 观测 | 前端能看到完整 trace |

## 阶段 5：订单/履约轻量模拟

目标：

不接真实支付，先模拟订单草案和履约事件，让 `memory_agent` 能沉淀一次购买经历。

任务：

- 商品候选支持 `create_order_draft`。
- 订单草案写入 SQLite 或内存。
- 模拟履约完成/失败事件。
- 履约结果写入 `memory_agent`。

验收：

- 用户确认方案后生成订单草案。
- 模拟履约成功后形成 E 层经历。
- 模拟履约失败后形成售后/履约负向经验。
- V0 前端能看到订单草案、工具调用和写回状态。

## 阶段 6：售后轻量闭环

目标：

实现最小售后问答和规则判断。

任务：

- 售后智能体识别退款/投诉/补偿。
- 查询订单草案/模拟订单。
- 查询售后规则 RAG 或规则表。
- 召回买家售后历史和商家履约记忆。
- 输出自动处理或人工审核建议。

验收：

- 未履约订单可以建议退款。
- 履约异常可给出补偿建议。
- 高争议售后进入人工审核。
- 售后结果写入 `memory_agent`。

## 阶段 7：商家运营最小能力

目标：

让商家侧也进入记忆体系。

任务：

- 商家智能体支持一句话生成商品/服务草稿。
- 写入商家商品和服务能力。
- 记录活动建议和效果。
- 形成商家 private memory。

验收：

- 商家能输入商品信息，系统生成标题、卖点和标签。
- 商家接受/修改生成结果后写入商家偏好。
- 后续生成使用该商家的风格偏好。

## 六周开发建议

| 周期 | 目标 | 可展示结果 |
| --- | --- | --- |
| 第 1 周 | `memory_agent` subject/scope + ecommerce 抽取增强 | 电商事件可写入 private memory |
| 第 2 周 | `commerce_agent_cluster` 骨架 + 假商品库 | API 能返回基础推荐 |
| 第 3 周 | 接入 memory recall + feedback + PredictionLog | 记忆影响推荐，规则预测可观测 |
| 第 4 周 | V0 前端观测台 + trace API + Model 面板 | 能看完整链路和模型/规则预测 |
| 第 5 周 | 任务状态、超时降级、订单/履约模拟 | 可追踪、可降级 |
| 第 6 周 | 售后轻量闭环、训练样本导出、测试、演示脚本 | 可演示完整闭环和样本沉淀 |

## 测试清单

| 类型 | 必测点 |
| --- | --- |
| 单元测试 | 需求解析、召回策略、记忆分类、任务状态机 |
| 集成测试 | 推荐 -> feedback -> recall 再推荐 |
| 前端联调 | Trace 详情、Memory/RAG/Tool/Decision/Feedback 面板 |
| 模型支撑测试 | PredictionLog、TrainingSample 导出、规则 baseline 评测 |
| 容灾测试 | `memory_agent` 超时、商品库为空、Agent 超时 |
| 安全测试 | 过敏禁忌、违禁品、退款高风险 |
| 回归测试 | 用户偏好更新不会污染共享记忆 |

## 开发检查清单

- `memory_agent` 是否能区分 private、shared、working，并返回 why/evidence。
- `commerce_agent_cluster` 是否有 Task、Step、AgentResult、Decision、Feedback 的完整 trace。
- 推荐闭环是否能在 `memory_agent` 不可用时降级。
- V0 前端是否能展示 Task、Agent、Memory、RAG、Tool、Decision、Feedback。
- V0/V1 前端是否能展示模型版本、预测结果、置信度、错误样本和评测指标。
- Mock 和测试数据是否覆盖接受、拒绝、修改、失败、降级、写回补偿。
- 是否仍然没有引入第三个一等目标或空壳商业 UI。

## MVP 完成标准

MVP 完成后，应该能展示：

1. 用户第一次表达需求，系统给出基础推荐。
2. 用户反馈偏好，系统写入 `memory_agent`。
3. 第二次类似需求，系统召回偏好并改变推荐。
4. 一次模拟履约形成经历记忆。
5. 一次售后请求召回历史体验和规则，输出处理建议。
6. 所有链路能在前端通过 `trace_id` 查到 Task、Agent、Tool、Memory、RAG、Decision、Feedback。

## 不应该做什么

- 不先做完整商城、支付、商家后台。
- 不先做复杂工作流平台。
- 不把前端做成营销首页或纯展示大屏。
- 不跳过 trace 和反馈闭环。
- 不为了演示伪造不可追踪的静态数据。

## 下一步落点

1. 先补 `memory_platform` 的记忆字段和 recall 解释。
2. 新建 `commerce_agent_cluster`，打通 `POST /v1/recommendations`。
3. 同步做 V0 前端观测台，不等后端“全部完成”才做前端。
