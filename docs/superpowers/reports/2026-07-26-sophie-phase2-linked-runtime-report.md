# Sophie 二阶段联动运行时交付报告

日期：2026-07-26  
对应计划：`docs/superpowers/plans/2026-07-24-sophie-phase2-linked-runtime.md`

## 结论

二阶段联动运行时已落到代码与真实页面：记忆、知识库、Agent、组件版本、
Prompt、Skill、Tool/MCP、确认网关、对话框和运行追踪已经通过同一条运行链路协作。
Sophie 仍是唯一主编排者；子 Agent、知识与记忆只在本轮授权范围内生效，组件版本在
请求开始时固定，写操作必须确认。

## 已完成的关键联动

- Agent：发布版本、模型策略、组件固定版本和显式/建议委派均进入实际运行时；
  Sophie 的 Agent 建议不会静默切换，必须由用户确认。
- 组件库：Prompt、Skill、Tool、MCP 均使用发布版本；系统 Prompt 为锁定只读阶段，
  用户 Prompt 可配置并由统一 composer 按受保护顺序组装。
- 记忆：旧写入口统一转为 cognitive proposal；三模型评审团使用已发布的 extractor、
  verifier、critic Prompt 版本，提案可在对话中编辑、确认或拒绝。
- 知识库：绑定是运行态授权，不复制进 Agent 版本；每轮重新解析绑定、启用状态和
  ready 文档。只有知识型请求才检索，记忆型请求不会被已绑定知识库劫持。
- 能力编排：Skill 采用有界顺序执行；Tool/MCP 统一经过 Capability Gateway；
  写操作生成确认卡，确认时重新校验固定的版本和配置。
- Trace V2：持久化 Agent/组件版本、Prompt 版本、Context、知识库授权、
  记忆评审、能力确认、能力步骤、路由、模型和耗时；运行详情页可直接查看。
- UI：组件库中的 Memory、Knowledge、Trace 已按真实能力标为“已接入（只读）”，
  不再显示为“规划中”。

## 真实运行验收

1. 在 Agent 配方页通过 UI 绑定一份 ready 的 BGE-M3 PDF 知识库。
2. 在真实对话中选择该 Agent，请求知识库回答；页面展示 PDF 页码引用，运行记录保留
   bound/eligible knowledge base 与 binding ID。随后通过 UI 解除绑定，恢复验收前状态。
3. 绑定期间发送纯记忆请求；修复后本轮 `knowledge_needed=false`、引用为 0，
   但仍保留隐私安全的授权摘要，证明“授权可审计”和“非知识轮不检索”同时成立。
4. 三模型记忆评审团实际运行：Qwen extractor、DeepSeek verifier、
   本地 Qwen critic 均为 ACCEPT，`heterogeneous_model_count=3`、无降级；
   对话框出现可编辑记忆提案。验收中编辑后选择忽略，确认没有生成长期记忆。
5. 选择 MCP 文件 Agent，请求创建目录；页面出现“允许这一次/拒绝”确认卡。
   选择拒绝后目录未创建，运行详情显示能力确认“已拒绝”和步骤
   `MCP · create_folder (denied)`。
6. 1440×900、1186×780、390×844 三种视口检查主要页面，无页面级横向溢出；
   浏览器控制台没有 warning/error。
7. 所有验收会话、短期记忆、已拒绝提案和临时绑定均已精确清理，没有遗留测试记忆。

## 自动化证据

- Python：655 passed，另有 16 个 subtests passed。
- React/Vitest：34 个文件、191 个测试全部通过。
- TypeScript：`tsc --noEmit` 通过。
- 生产构建：Vite build 通过。
- Python 编译检查：`compileall` 通过。

## 运行配置兼容

DeepSeek 服务端已拒绝旧型号 `deepseek-chat`，项目连接测试确认
`deepseek-v4-flash` 可用。代码默认值和本机启动环境已更新为
`deepseek-v4-flash`，使记忆 verifier 从降级 ABSTAIN 恢复为真实第三票。

## 后续边界

本阶段验收证明授权、检索、引用和追踪链路成立，不等同于模型答案质量评测。
知识问答的事实准确率、引用忠实度和召回排序应继续进入数据集/运行评估体系，
用固定题集和指标做持续回归，而不是由运行时联动验收替代。
