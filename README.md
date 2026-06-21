# Personal AI Agent App

本项目已从“电商智能体 MVP”升级为个人用户版 AI App/Web。正式产品目标是五个一级页面：

1. AI 好友：第一入口，像知识好友一样聊天，沉淀用户专属记忆、画像和日记。
2. 工作 Agent：通用工作助手，按用户职业、工作规则和表达风格处理职场沟通、汇报和任务拆解。
3. 学习 Agent：面向任意领域的学习专家，支持资料上传、问答、笔记、思维导图、学习计划和知识库沉淀。
4. AI 电商：真实商城体验，AI 基于用户画像和长期记忆做推荐、下单辅助和售后处理。
5. 我的：用户个人中心，管理画像、成长轨迹、工作规矩、知识库、日记和全部记忆权限。

当前代码没有推倒重来：`memory_platform/` 和 `commerce_agent_cluster/` 是已经可运行的基础能力，`frontend_workbench/` 是研发观测台。正式用户端后续应新增到 `personal_assistant_app/`，不要继续把用户产品能力堆进 `frontend_workbench/`。

## 当前结论

| 模块 | 当前定位 | 状态 |
| --- | --- | --- |
| `memory_platform/` | 共享记忆底座 | 已实现记忆抽取、召回、反馈、反思、治理、生命周期、工作记忆和可选多存储投影；缺少个人中心所需的记忆列表、编辑、类别关闭、知识库上传和画像/日记投影 |
| `commerce_agent_cluster/` | AI 电商后端基础 | 已实现推荐、Trace、反馈、订单草案、履约、售后、商家运营、平台治理、训练样本导出；商品、RAG、商城前端仍是 mock 或轻量实现 |
| `frontend_workbench/` | 研发观测台 | 已实现 Trace Workbench 和治理/训练/售后等调试面板；不是正式用户端 |
| `personal_assistant_app/` | 正式用户端和个人 Agent 网关 | 未开始，下一阶段优先新增 |
| `docs/` | 当前有效文档 | 已按新产品方向重构为 00-06 |
| `docs/archive/` | 历史记录 | 保存旧电商 MVP 范围、记忆平台验收记录和架构审查 |
| `参考文档/` | 原始长文来源 | 仅作参考，不作为日常开发入口 |

详细进度表见 [docs/02_当前状态与项目进度表.md](docs/02_当前状态与项目进度表.md)。

## 文档入口

先读 [docs/00_文档导航.md](docs/00_文档导航.md)。

当前有效阅读顺序：

1. [docs/01_产品蓝图.md](docs/01_产品蓝图.md)
2. [docs/02_当前状态与项目进度表.md](docs/02_当前状态与项目进度表.md)
3. [docs/03_系统架构与模块边界.md](docs/03_系统架构与模块边界.md)
4. [docs/04_五大页面与Agent设计.md](docs/04_五大页面与Agent设计.md)
5. [docs/05_共享记忆画像与知识库架构.md](docs/05_共享记忆画像与知识库架构.md)
6. [docs/06_后续开发路线.md](docs/06_后续开发路线.md)

归档和参考：

- [docs/archive/README.md](docs/archive/README.md)：旧 MVP 文档、已完成验收记录、架构审查记录。
- [参考文档/README.md](参考文档/README.md)：原始长文方案索引，只在需要追溯背景时阅读。
- [memory_platform/README.md](memory_platform/README.md)：记忆服务运行方式和接口说明。
- [commerce_agent_cluster/README.md](commerce_agent_cluster/README.md)：电商后端运行方式、接口和存储边界。

## 快速启动

### 1. 启动记忆服务

```powershell
cd memory_platform
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn memory_platform.interface.api:app --host 127.0.0.1 --port 8000 --reload
```

### 2. 启动电商智能体服务

```powershell
cd commerce_agent_cluster
python -m pip install -e .[dev]
$env:MEMORY_PLATFORM_URL = "http://127.0.0.1:8000"
python -m uvicorn commerce_agent_cluster.interface.api:app --host 127.0.0.1 --port 8010 --reload
```

### 3. 启动研发观测台

```powershell
cd frontend_workbench
npm install
$env:VITE_API_BASE_URL = "http://127.0.0.1:8010"
npm run dev
```

打开 `http://127.0.0.1:5173`，提交默认请求：

```text
今晚100元以内生鲜，30分钟能送到
```

## 验证命令

本次文档重构没有改代码，因此不需要跑完整测试。需要验证代码时使用：

```powershell
cd memory_platform
python -m pytest

cd ..\commerce_agent_cluster
python -m pytest

cd ..\frontend_workbench
npm.cmd run build
```

最近一次已记录验收见 [docs/archive/2026-06-20_memory_platform验收记录.md](docs/archive/2026-06-20_memory_platform验收记录.md)。

## 开发原则

- 正式用户端进入 `personal_assistant_app/`，`frontend_workbench/` 只保留研发观测台定位。
- 每个一级页面都有专属 Agent，但所有 Agent 共享同一个记忆底座。
- 用户必须能查看、编辑、删除、禁用和关闭某类记忆。
- 知识库和记忆分开：上传资料是知识库，关于用户自己的偏好、经历、关系和反馈才是记忆。
- `memory_platform/` 只负责长期记忆、画像、日记、知识库和治理底座，不接管订单、支付、库存或售后状态机。
- `commerce_agent_cluster/` 只通过 API 调用记忆服务，不直接读写记忆数据库。
- RAG 放公共知识和上传资料，Memory 放长期个体经验和用户可控画像。
- 所有跨页面使用记忆的行为必须能解释来源、影响和关闭方式。
