export type ComponentStatus = 'connected-readonly' | 'not-connected' | 'planned';

export interface AgentCategory {
  id: string;
  name: string;
  description: string;
}

export interface AgentComponentInstance {
  id: string;
  name: string;
  origin: 'system' | 'user';
  summary: string;
  status: ComponentStatus;
  configPreview: ReadonlyArray<{ label: string; value: string }>;
}

export interface AgentComponentDefinition {
  type: string;
  name: string;
  collectionTitle?: string;
  categoryId: string;
  what: string;
  problem: string;
  example: string;
  impact: string;
  status: ComponentStatus;
  dependencies: ReadonlyArray<string>;
  phase?: 'part-2' | 'part-3' | 'part-4' | 'part-5';
  instances: ReadonlyArray<AgentComponentInstance>;
}

export const agentCategories: ReadonlyArray<AgentCategory> = [
  { id: 'thinking', name: '思考与表达', description: '决定 Agent 如何理解身份、组织要求并表达结果。' },
  { id: 'routing', name: '模型与路由', description: '决定请求由谁处理，以及怎样选择处理路线。' },
  { id: 'capability', name: '工具与能力', description: '为 Agent 提供可复用的方法、工具与外部连接。' },
  { id: 'knowledge', name: '知识与记忆', description: '保存对话上下文，并提供可查阅的事实材料。' },
  { id: 'automation', name: '自动化', description: '描述何时响应事件，以及多步工作怎样衔接。' },
  { id: 'safety', name: '安全与运行', description: '约束运行边界，并记录、评估和保存运行结果。' },
];

export const agentComponents: ReadonlyArray<AgentComponentDefinition> = [
  {
    type: 'prompt', name: 'Prompt', collectionTitle: '提示词库', categoryId: 'thinking', status: 'connected-readonly', phase: 'part-2', dependencies: ['model', 'guardrail'],
    what: 'Prompt 是交给模型的任务说明与表达要求，可以按使用范围选择不同条目。',
    problem: '它解决同一个模型不知道此刻要做什么、用什么口吻回答的问题。',
    example: '像给厨师的一张点菜单：同一间厨房会根据菜单做出不同菜品。',
    impact: '修改后会影响命中该范围的回答内容与风格，但不会关闭代码层安全门。',
    instances: [
      { id: 'default-chat', name: 'Sophie 默认对话', origin: 'system', summary: 'Sophie 日常对话的系统说明。', status: 'connected-readonly', configPreview: [{ label: '适用范围', value: '全部对话（只读说明，不是 Runtime 配置）' }] },
      { id: 'chinese-writing', name: '我的中文写作助手', origin: 'user', summary: '用于清晰、自然的中文写作示例。', status: 'planned', configPreview: [{ label: '适用范围', value: '中文写作场景（展示示例，尚未应用）' }] },
    ],
  },
  {
    type: 'persona', name: 'Persona', categoryId: 'thinking', status: 'planned', phase: 'part-3', dependencies: ['prompt'], instances: [],
    what: 'Persona 是 Agent 的角色设定，说明它以什么身份和用户协作。',
    problem: '它解决多轮对话中身份、语气和行为原则前后不一致的问题。',
    example: '像服务台员工的岗位说明，告诉对方自己负责什么、应该怎样沟通。',
    impact: '修改后会影响角色口吻和协作方式，但不授予新的工具或数据权限。',
  },
  {
    type: 'model', name: 'Model', categoryId: 'routing', status: 'connected-readonly', phase: 'part-2', dependencies: ['provider'], instances: [],
    what: 'Model 是实际理解输入并生成回答的模型能力。',
    problem: '它解决自然语言理解、推理和内容生成需要计算核心的问题。',
    example: '像完成工作的专业人员，不同人员擅长的领域、速度和成本不同。',
    impact: '更换模型可能改变回答质量、速度、成本和可支持的输入长度。',
  },
  {
    type: 'provider', name: 'Provider', categoryId: 'routing', status: 'connected-readonly', phase: 'part-2', dependencies: ['model'], instances: [],
    what: 'Provider 是提供模型服务的本地或云端运行来源。',
    problem: '它解决模型从哪里获得、怎样被调用以及由谁承载的问题。',
    example: '像电话运营商，为不同号码提供接入网络，但不决定通话内容。',
    impact: '更换来源可能影响可用模型、网络边界、延迟、费用和数据去向。',
  },
  {
    type: 'router', name: 'Router', categoryId: 'routing', status: 'connected-readonly', phase: 'part-2', dependencies: ['model', 'provider'], instances: [],
    what: 'Router 是分诊台，根据请求特点选择合适的模型或处理路线。',
    problem: '它解决所有请求都交给同一模型造成能力不匹配、过慢或过贵的问题。',
    example: '像医院分诊台，先判断需求，再把来访者引导到合适科室。',
    impact: '调整路由会改变请求去向、响应速度和成本，但不会绕过权限检查。',
  },
  {
    type: 'tool', name: 'Tool', collectionTitle: '工具中心', categoryId: 'capability', status: 'connected-readonly', phase: 'part-3', dependencies: ['guardrail', 'runtime'],
    what: 'Tool 是 Agent 可调用的一项明确动作，例如查询天气或读取获准内容。',
    problem: '它解决模型只能生成文字、不能亲自取得实时信息或完成动作的问题。',
    example: '像工具箱中的螺丝刀，每件工具用途明确，使用前还要确认权限。',
    impact: '新增工具会扩大可完成的任务范围，也会增加权限与失败处理要求。',
    instances: [
      { id: 'weather-tool', name: '实时天气', origin: 'system', summary: '查询当前位置或指定地点的实时天气和今日预报。', status: 'connected-readonly', configPreview: [{ label: '执行方式', value: '只读 · 自动执行 · 有 Trace' }] },
      { id: 'calculator-tool', name: '安全计算', origin: 'system', summary: '执行基础算术运算，使用受限 AST，不运行用户代码。', status: 'connected-readonly', configPreview: [{ label: '执行方式', value: '本地 · 只读 · 有 Trace' }] },
      { id: 'datetime-tool', name: '日期时间', origin: 'system', summary: '读取 Sophie 当前时区中的日期、时间和星期。', status: 'connected-readonly', configPreview: [{ label: '执行方式', value: '本地 · 只读 · 有 Trace' }] },
    ],
  },
  {
    type: 'skill', name: 'Skill', collectionTitle: '技能中心', categoryId: 'capability', status: 'connected-readonly', phase: 'part-3', dependencies: ['prompt', 'tool', 'model', 'guardrail'],
    what: 'Skill 是可版本化的操作手册，把输入、步骤、依赖和失败策略写清楚。',
    problem: '它解决复杂任务每次临时摸索、步骤遗漏且难以复用和测试的问题。',
    example: '像一份操作手册，新同事照着步骤也能稳定完成同一项工作。',
    impact: '绑定到 Agent 并发布后，聊天会按语义选择并执行相应 Skill，同时记录步骤与来源。',
    instances: [
      { id: 'calculator', name: '安全计算器', origin: 'system', summary: '计算基础算术表达式，不使用 eval，也不执行任何代码。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地 · 固定 AST 运算' }] },
      { id: 'datetime', name: '日期时间', origin: 'system', summary: '回答当前日期、时间、星期和时区。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地 · 低风险' }] },
      { id: 'news_research', name: '新闻检索', origin: 'system', summary: '检索公开新闻源并返回可核验的来源链接。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '联网 · 返回来源' }] },
      { id: 'daily-ai-news', name: '每日 AI 新闻', origin: 'system', summary: '检索并整理近期 AI 新闻，返回可核验的来源链接。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '联网 · 复用新闻检索实现' }] },
      { id: 'webpage_reader', name: '网页阅读', origin: 'system', summary: '读取用户给出的网页并提取正文与来源。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '联网 · 只读' }] },
      { id: 'document_qa', name: '文档问答', origin: 'system', summary: '基于已上传文档片段回答并给出引用。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地资料 · 有引用' }] },
      { id: 'research_brief', name: '研究简报', origin: 'system', summary: '把已获得的多来源材料整理成结构化简报。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地整理 · 可组合' }] },
      { id: 'notes', name: '笔记', origin: 'system', summary: '把用户明确要求保存的内容沉淀为本地笔记。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地保存 · 明确触发' }] },
      { id: 'task', name: '待办', origin: 'system', summary: '识别待办并生成需要用户确认的任务建议。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '建议模式 · 用户确认' }] },
      { id: 'text_stats', name: '文本统计', origin: 'system', summary: '统计字符、中文字符、英文单词、行数和段落数。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地 · 不上传文本' }] },
      { id: 'json_formatter', name: 'JSON 校验与格式化', origin: 'system', summary: '在本地校验 JSON 并输出结构化、易读的格式。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地 · 不执行代码' }] },
      { id: 'unit_converter', name: '单位换算', origin: 'system', summary: '换算常见长度、重量、温度和数据容量单位。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地 · 无需联网' }] },
      { id: 'meeting_actions', name: '会议行动项', origin: 'system', summary: '从会议记录提取负责人、截止时间和下一步行动。', status: 'connected-readonly', configPreview: [{ label: '运行', value: '本地提取 · 不执行外部操作' }] },
    ],
  },
  {
    type: 'mcp', name: 'MCP', collectionTitle: 'MCP 连接', categoryId: 'capability', status: 'connected-readonly', phase: 'part-4', dependencies: ['tool', 'connector', 'guardrail'],
    what: 'MCP 像通用插座，用统一方式描述外部服务提供的工具与数据。',
    problem: '它解决每种外部工具都要单独设计接线和描述格式的问题。',
    example: '像通用插座，设备遵循相同接口即可接入，但接通前仍需授权和测试。',
    impact: '发布连接后，Agent 只能调用发现且获准的工具；读取和写入分别执行权限策略。',
    instances: [
      { id: 'local-files-mcp', name: '本地文件', origin: 'system', summary: '通过真实 MCP stdio 连接访问授权目录，支持查找、查看、读取和受确认的安全写入。', status: 'connected-readonly', configPreview: [{ label: '工具', value: 'list_files · read_text · search_files · file_info · create_folder · write_text' }] },
      { id: 'git-readonly-mcp', name: 'Git 仓库只读', origin: 'system', summary: '查看授权仓库的状态、提交、分支和变更摘要，不暂存、不提交、不切分支。', status: 'connected-readonly', configPreview: [{ label: '工具', value: 'git_status · git_log · git_branches · git_diff_summary' }] },
    ],
  },
  {
    type: 'hook', name: 'Hook', categoryId: 'automation', status: 'not-connected', phase: 'part-4', dependencies: ['trigger', 'workflow'], instances: [],
    what: 'Hook 是在某个事件发生前后观察并响应的扩展点。',
    problem: '它解决需要在固定时机统一检查、记录或提醒却无法插入处理的问题。',
    example: '像门口感应灯，检测到有人经过时才亮起，而不是一直运行。',
    impact: '未来接入后会影响事件前后的附加处理；当前只读展示且不会触发。',
  },
  {
    type: 'trigger', name: 'Trigger', categoryId: 'automation', status: 'not-connected', phase: 'part-4', dependencies: ['workflow'], instances: [],
    what: 'Trigger 是启动自动化的明确条件，例如时间到达或收到指定事件。',
    problem: '它解决任务必须等待人工反复检查何时应该开始的问题。',
    example: '像闹钟，到达设定时间只发出开始信号，不替你完成后续事情。',
    impact: '未来改变条件会影响自动化何时启动；本阶段没有监听或执行能力。',
  },
  {
    type: 'workflow', name: 'Workflow', categoryId: 'automation', status: 'not-connected', phase: 'part-4', dependencies: ['trigger', 'skill', 'tool'], instances: [],
    what: 'Workflow 是把多个步骤按顺序、条件和失败路径组织起来的流程。',
    problem: '它解决多步骤任务交接混乱、失败后不知道从哪里继续的问题。',
    example: '像快递分拣路线，每一站都有下一步去向和异常处理规则。',
    impact: '未来修改会改变步骤顺序与执行路径；当前没有画布或流程执行。',
  },
  {
    type: 'memory', name: 'Memory', categoryId: 'knowledge', status: 'connected-readonly', phase: 'part-3', dependencies: ['storage', 'guardrail'], instances: [],
    what: 'Memory 是在获准范围内保留并取回对后续对话有用的信息。',
    problem: '它解决跨轮或跨次交流时反复询问同一背景的问题。',
    example: '像一本经过主人同意记录的便签簿，需要时翻看，不是什么都永久保存。',
    impact: '记忆范围会影响个性化和隐私边界；正式记忆由提案确认、授权、编辑与彻底遗忘链路管理。',
  },
  {
    type: 'knowledge', name: 'Knowledge', categoryId: 'knowledge', status: 'connected-readonly', phase: 'part-3', dependencies: ['storage', 'connector'], instances: [],
    what: 'Knowledge 是供 Agent 检索引用的文档、事实和结构化资料集合。',
    problem: '它解决模型不了解私有资料或需要依据指定来源回答的问题。',
    example: '像带目录的资料室，先找到相关材料，再依据材料回答。',
    impact: '只有已就绪且获准绑定的资料会进入 Agent 上下文；启停或解绑会从下一轮请求立即生效。',
  },
  {
    type: 'connector', name: 'Connector', categoryId: 'capability', status: 'planned', phase: 'part-4', dependencies: ['guardrail'], instances: [],
    what: 'Connector 是与外部账号、应用或服务建立授权关系的连接。',
    problem: '它解决 Agent 无法安全访问用户已在其他服务中拥有的信息和能力的问题。',
    example: '像一张访客证，只允许进入获准区域，并可随时撤销。',
    impact: '接入后会改变可访问的数据边界；账号授权不在本阶段实施。',
  },
  {
    type: 'guardrail', name: 'Guardrail', categoryId: 'safety', status: 'connected-readonly', phase: 'part-2', dependencies: ['runtime'], instances: [],
    what: 'Guardrail 是代码层不可被 Prompt 关闭的安全、权限和网络边界。',
    problem: '它解决模型指令可能误触敏感信息、危险动作或越权访问的问题。',
    example: '像道路护栏与门禁，即使导航要求直行，也不能穿过受保护边界。',
    impact: '调整会影响允许或拦截的行为，因此必须保持独立于用户 Prompt。',
  },
  {
    type: 'runtime', name: 'Runtime', categoryId: 'safety', status: 'connected-readonly', phase: 'part-2', dependencies: ['model', 'router', 'guardrail'], instances: [],
    what: 'Runtime 是实际接收请求、执行检查并协调模型响应的运行环境。',
    problem: '它解决各组件只有说明却没有真实地方按安全顺序协同的问题。',
    example: '像舞台后台，按流程调度灯光和演员，但观众看到的是最终演出。',
    impact: 'Runtime 变化可能影响所有请求；此目录只展示，绝不作为其配置来源。',
  },
  {
    type: 'trace', name: 'Trace', categoryId: 'safety', status: 'connected-readonly', phase: 'part-3', dependencies: ['runtime', 'storage'], instances: [],
    what: 'Trace 是一次运行经过哪些组件、版本和步骤的可追踪记录。',
    problem: '它解决结果异常时无法判断请求走过什么路径、使用什么版本的问题。',
    example: '像快递物流轨迹，显示包裹经过哪些站点以及何时到达。',
    impact: '运行详情会展示 Agent 与组件版本、上下文来源、运行态授权和能力确认，同时禁止保存密钥与无关敏感正文。',
  },
  {
    type: 'evaluation', name: 'Evaluation', categoryId: 'safety', status: 'planned', phase: 'part-3', dependencies: ['trace'], instances: [],
    what: 'Evaluation 是用明确样例和标准检查 Agent 输出质量的方法。',
    problem: '它解决只凭感觉判断修改变好还是变坏、难以稳定回归的问题。',
    example: '像考试的题目和评分表，让不同版本在同一标准下比较。',
    impact: '评估结果会帮助选择版本，但本阶段不自动发布或改变运行配置。',
  },
  {
    type: 'storage', name: 'Storage', categoryId: 'safety', status: 'connected-readonly', phase: 'part-2', dependencies: ['guardrail'], instances: [],
    what: 'Storage 是保存消息、配置记录或运行数据的持久化位置。',
    problem: '它解决应用重启后数据消失以及历史信息无法查询的问题。',
    example: '像带分类和权限的档案柜，不同资料放在指定抽屉中。',
    impact: '存储变化会影响数据保留、可用性和隐私；内部存储不会冒充 MCP。',
  },
  {
    type: 'config', name: 'Config', categoryId: 'safety', status: 'connected-readonly', phase: 'part-2', dependencies: ['runtime', 'guardrail'], instances: [],
    what: 'Config 是描述系统已批准设置的结构化配置概念。',
    problem: '它解决设置散落、含义不清以及不同环境难以核对的问题。',
    example: '像设备设置清单，说明当前选择，但清单照片本身不能操作设备。',
    impact: '真实配置会影响运行行为；本目录中的预览仅供解释，永不作为配置载荷。',
  },
];

export function getComponentType(type: string): AgentComponentDefinition | undefined {
  return agentComponents.find((component) => component.type === type);
}

export function getComponentInstance(type: string, id: string): AgentComponentInstance | undefined {
  return getComponentType(type)?.instances.find((instance) => instance.id === id);
}
