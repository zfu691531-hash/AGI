## 变更边界

- 主模块：
- 用户可见行为是否变化：否 / 是（附产品确认）
- 公共 API / SSE / 数据是否变化：否 / 是（附兼容与迁移方案）
- 涉及共享热点：

## 模块协作

- 新增或修改的公开契约：
- 依赖方向是否符合 `interfaces/adapters -> application -> contracts/domain`：
- 是否直接读取其他模块的表、缓存或实现类：否 / 是（说明原因和清理计划）

## 验证

- [ ] 后端全量测试
- [ ] 前端全量测试
- [ ] TypeScript / Vite 生产构建
- [ ] API、仓库边界与安全卫生测试
- [ ] 涉及启动配置时已执行 `docker compose config --quiet`
- [ ] 已人工检查现有页面、交互和默认路由未回退

## 发布与回滚

- 数据迁移方式：
- Feature flag / shadow compare：
- 最短回滚路径：
- 临时数据和服务清理结果：
