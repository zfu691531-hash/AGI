# Sophie 协作开发守则

本仓库采用“模块化单体 + 契约/端口 + 兼容适配器”的渐进架构。所有人工开发者和
编码 Agent 都必须遵循本文件。详细边界见
`docs/architecture/PHASE2_MULTI_DEVELOPER_ARCHITECTURE.md`。

## 铁律

1. 架构整理不得顺带改变现有页面、交互、API、SSE、默认模型路由、数据语义或启动方式。
2. 一个变更只选择一个主模块；跨模块协作优先改公开契约，不直接调用对方实现或数据表。
3. `Sophie/contracts`、`Sophie/ports` 不得依赖 `AGI`、`Base`、Web 框架、数据库或 Provider SDK。
4. `Base` 不得反向依赖 `AGI` 或 `Sophie`。既有 `AGI -> Sophie` 兼容路径可收缩，不得无登记扩张。
5. 公共契约采用向后兼容演进；数据库采用 expand/migrate/contract，禁止在同一发布中破坏旧读写。
6. 密钥、Token、Cookie、私钥和真实个人信息不得写入源码、模板、测试、日志或提交历史。

## 多人并行边界

- 开工前在 PR 中声明主模块、涉及的公开契约、共享热点和回滚路径。
- `AGI/main.py`、`AGI/api/router.py`、`AGI/services/chat_service.py`、
  `AGI/frontend/react/src/App.tsx`、`src/api/client.ts`、`src/types/index.ts`
  是整合热点。修改这些文件必须保持最小，并说明为什么不能在所属模块内完成。
- 新能力放入所属 feature/context；公共入口只组合或转发，禁止继续堆业务规则。
- 跨模块需求先由契约所有者提交兼容性契约，再由各模块分别实现。不要让一个 PR 同时重写两侧。
- 每个工作树只对应一个分支；合并后删除工作树和已合并分支。未提交内容必须先保存恢复点。

## 交付门禁

最少执行：

```bash
PYTHONPATH=. .venv/bin/python -m pytest -p no:cacheprovider AGI/tests -q
cd AGI/frontend/react && pnpm test -- --run && pnpm build
```

涉及边界、API 或配置时还要执行：

```bash
PYTHONPATH=. .venv/bin/python -m pytest -p no:cacheprovider \
  AGI/tests/test_public_api_contract.py \
  AGI/tests/test_repository_boundaries.py \
  AGI/tests/test_runtime_repository_boundaries.py \
  AGI/tests/test_repository_hygiene.py -q
docker compose config --quiet
```

测试失败不能通过删测试、扩大通配白名单或静默改变公开输出解决。确需改变产品行为时，拆成独立
产品变更，由产品负责人明确确认。
