from threading import RLock

from AGI.registry.schemas import RegistrySnapshot


def build_builtin_capability_drafts():
    """Sophie-owned capabilities with real Runtime implementations.

    These definitions are deliberately fixed to registered implementations.  The
    Registry can version and bind them, but cannot turn them into arbitrary code.
    """
    from AGI.registry.schemas import RegistryComponentDraft

    skill_specs = (
        ("calculator", "安全计算器", "计算基础算术表达式，不使用 eval，也不执行任何代码。", False),
        ("datetime", "日期时间", "回答当前日期、时间、星期和时区。", False),
        ("news_research", "新闻检索", "检索公开新闻源并返回可核验的来源链接。", True),
        ("webpage_reader", "网页阅读", "读取用户提供的网页，提取标题、正文摘要与来源。", True),
        ("document_qa", "文档问答", "基于已上传文档片段回答问题并给出文档引用。", False),
        ("research_brief", "研究简报", "把新闻、网页和文档材料整理成结构化简报。", False),
        ("notes", "笔记", "把用户明确要求保存的内容沉淀为本地笔记。", False),
        ("task", "待办", "识别明确待办并生成需要用户确认的任务建议。", False),
        ("text_stats", "文本统计", "统计字符、中文字符、英文单词、行数和段落数。", False),
        ("json_formatter", "JSON 校验与格式化", "在本地校验 JSON 并输出易读格式。", False),
        ("unit_converter", "单位换算", "在本地换算常见长度、重量、温度和数据容量单位。", False),
        ("meeting_actions", "会议行动项", "从会议记录中提取负责人、截止时间和下一步行动。", False),
    )
    skills = tuple(RegistryComponentDraft(
        component_id=implementation_ref,
        component_type="skill",
        origin="system",
        name=name,
        config={
            "implementation_ref": implementation_ref,
            "description": description,
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
            "requires_online": requires_online,
            "risk_level": "low",
            "steps": [],
            "failure_policy": "continue",
        },
    ) for implementation_ref, name, description, requires_online in skill_specs)
    desktop_skills = (
        RegistryComponentDraft(
            component_id="desktop-browser-search",
            component_type="skill",
            origin="system",
            name="浏览器搜索",
            config={
                "kind": "desktop_automation",
                "implementation_ref": "desktop_browser_search",
                "description": "用默认浏览器搜索明确给出的查询词。",
                "triggers": [
                    "用浏览器搜索{query}",
                    "浏览器搜索{query}",
                    "搜索网页{query}",
                    "打开浏览器搜索{query}",
                    "帮我打开浏览器搜索{query}",
                    "用浏览器帮我搜索{query}",
                ],
                "procedure": ["打开浏览器并搜索 {query}"],
                "confirmation_policy": "sensitive_only",
                "backend_preference": ["url_scheme", "browser_cdp", "cua"],
                "enabled": True,
                "steps": [],
            },
        ),
        RegistryComponentDraft(
            component_id="desktop-wechat-chat",
            component_type="skill",
            origin="system",
            name="微信联系人聊天",
            config={
                "kind": "desktop_automation",
                "implementation_ref": "desktop_wechat_chat",
                "description": "在微信中查找明确联系人；消息内容明确时发送普通消息。",
                "triggers": [
                    "打开微信跟{contact}聊天",
                    "给{contact}发微信说{message}",
                    "打开微信给{contact}发送一句{message}",
                    "打开微信给{contact}发送{message}",
                    "微信给{contact}发{message}",
                ],
                "procedure": [
                    "打开微信并聚焦主窗口",
                    "使用左上角搜索框查找 {contact}",
                    "选择与名称精确匹配的联系人；有歧义时停止并询问",
                    "如果提供了消息内容，则在会话输入框输入 {message}；敏感或高影响内容发送前确认",
                ],
                "confirmation_policy": "sensitive_only",
                "backend_preference": ["wechat_cli", "url_scheme", "accessibility", "vision"],
                "enabled": True,
                "steps": [],
            },
        ),
        RegistryComponentDraft(
            component_id="desktop-netease-play",
            component_type="skill",
            origin="system",
            name="网易云音乐播放",
            config={
                "kind": "desktop_automation",
                "implementation_ref": "desktop_netease_play",
                "description": "在网易云音乐搜索歌曲或歌手并播放匹配结果。",
                "triggers": ["网易云播放{song}", "播放网易云的{song}", "网易云播放{artist}的{song}"],
                "procedure": [
                    "打开网易云音乐并关闭遮挡搜索区域的普通推广浮层",
                    "在顶部搜索框搜索 {song}",
                    "优先选择歌曲结果；如果提供歌手则匹配 {artist}",
                    "仅在结果匹配明确时开始播放，否则展示候选并询问",
                ],
                "confirmation_policy": "auto",
                "backend_preference": ["url_scheme", "accessibility", "vision"],
                "enabled": True,
                "steps": [],
            },
        ),
        RegistryComponentDraft(
            component_id="desktop-photos",
            component_type="skill",
            origin="system",
            name="照片浏览",
            config={
                "kind": "desktop_automation",
                "implementation_ref": "desktop_photos",
                "description": "打开照片应用，或在本地照片库中搜索明确内容。",
                "triggers": ["打开照片", "在照片里搜索{query}"],
                "procedure": ["打开照片应用", "如有查询词，在搜索框输入 {query}"],
                "confirmation_policy": "sensitive_only",
                "backend_preference": ["url_scheme", "accessibility"],
                "enabled": True,
                "steps": [],
            },
        ),
        RegistryComponentDraft(
            component_id="desktop-finder",
            component_type="skill",
            origin="system",
            name="访达浏览",
            config={
                "kind": "desktop_automation",
                "implementation_ref": "desktop_finder",
                "description": "打开访达或定位到明确给出的文件夹。",
                "triggers": ["打开访达", "用访达打开{location}"],
                "procedure": ["打开访达", "如果给出位置，定位到 {location}"],
                "confirmation_policy": "auto",
                "backend_preference": ["filesystem_mcp", "cli", "accessibility"],
                "enabled": True,
                "steps": [],
            },
        ),
    )
    return (*skills, *desktop_skills,
        RegistryComponentDraft(
            component_id="daily-ai-news", component_type="skill", origin="system", name="每日 AI 新闻",
            config={"implementation_ref": "news_research", "description": "检索并整理近期 AI 新闻，返回可核验的来源链接。",
                    "input_schema": {"type": "object"}, "output_schema": {"type": "object"},
                    "requires_online": True, "risk_level": "low", "steps": [], "failure_policy": "continue"},
        ),
        RegistryComponentDraft(
            component_id="weather-tool", component_type="tool", origin="system", name="实时天气",
            config={"implementation_ref": "weather", "description": "查询当前位置或指定地点的实时天气与今日预报。",
                    "read_only": True, "confirmation_policy": "auto", "timeout_ms": 15000,
                    "test_cases": [{"location": "上海"}]},
        ),
        RegistryComponentDraft(
            component_id="calculator-tool", component_type="tool", origin="system", name="安全计算",
            config={"implementation_ref": "calculator", "description": "执行受限的基础算术运算，不解析代码。",
                    "read_only": True, "confirmation_policy": "auto", "timeout_ms": 3000,
                    "test_cases": [{"expression": "(12 + 8) * 3"}]},
        ),
        RegistryComponentDraft(
            component_id="datetime-tool", component_type="tool", origin="system", name="日期时间",
            config={"implementation_ref": "datetime", "description": "读取 Sophie 配置时区中的当前日期和时间。",
                    "read_only": True, "confirmation_policy": "auto", "timeout_ms": 3000,
                    "test_cases": [{}]},
        ),
        RegistryComponentDraft(
            component_id="local-files-mcp", component_type="mcp", origin="system", name="本地文件",
            config={"server_definition_id": "sophie-local-files", "description": "在明确授权目录内列出、读取文件或创建文件夹。",
                    "root_path": "~/Documents/Sophie MCP", "desired_state": "ready",
                    "enabled_tools": ["list_files", "read_text", "search_files", "file_info", "create_folder", "write_text"],
                    "confirmation_policy": "confirm_writes", "timeout_ms": 10000,
                    "test_cases": [{"tool": "list_files", "arguments": {"relative_path": "."}}]},
        ),
        RegistryComponentDraft(
            component_id="git-readonly-mcp", component_type="mcp", origin="system", name="Git 仓库只读",
            config={"server_definition_id": "sophie-git-readonly", "description": "查看明确授权 Git 仓库的状态、提交、分支与变更摘要，不修改仓库。",
                    "root_path": ".", "desired_state": "ready",
                    "enabled_tools": ["git_status", "git_log", "git_branches", "git_diff_summary"],
                    "confirmation_policy": "auto", "timeout_ms": 10000,
                    "test_cases": [{"tool": "git_status", "arguments": {}}]},
        ),
    )


def build_code_default_snapshot() -> RegistrySnapshot:
    from AGI.registry.schemas import RegistryComponentDraft
    from AGI.prompts.memory_extraction_prompt import MEMORY_EXTRACTION_PROMPT, JURY_ROLE_PROMPTS
    # These are code-owned stage contracts.  Registry publication makes their
    # versions observable/testable, not user-overridable.  The respective
    # runtimes retain a code fallback for older database snapshots.
    components = (
        RegistryComponentDraft(component_id="default-chat", component_type="prompt", origin="system", name="Sophie 默认对话", config={"content": "你是 Sophie，本地优先的个人助手。", "segment": "system_stage", "scope": {"route": "chat"}, "locked": True}),
        RegistryComponentDraft(component_id="knowledge-citation-policy", component_type="prompt", origin="system", name="知识引用规范", config={"content": "如果上下文提供知识库引用 K1、K2 等标识，只能依据给出的内容回答；每个使用的结论紧随对应 [K编号]，不得编造或引用未提供的编号。", "segment": "system_stage", "scope": {"route": "chat"}, "locked": True, "stage": "knowledge_citation"}),
        RegistryComponentDraft(component_id="memory-extractor-policy", component_type="prompt", origin="system", name="记忆候选抽取规范", config={"content": MEMORY_EXTRACTION_PROMPT, "segment": "system_stage", "scope": {"task": "memory_extractor"}, "locked": True, "stage": "memory_extractor"}),
        RegistryComponentDraft(component_id="memory-verifier-policy", component_type="prompt", origin="system", name="记忆忠实性验证规范", config={"content": JURY_ROLE_PROMPTS["verifier"], "segment": "system_stage", "scope": {"task": "memory_verifier"}, "locked": True, "stage": "memory_verifier"}),
        RegistryComponentDraft(component_id="memory-critic-policy", component_type="prompt", origin="system", name="记忆反方审查规范", config={"content": JURY_ROLE_PROMPTS["critic"], "segment": "system_stage", "scope": {"task": "memory_critic"}, "locked": True, "stage": "memory_critic"}),
        RegistryComponentDraft(component_id="model", component_type="model", origin="system", name="本地 Qwen", config={"asset_ref": "qwen3:8b"}),
        RegistryComponentDraft(component_id="provider", component_type="provider", origin="system", name="本地 Ollama", config={"asset_ref": "ollama"}),
        RegistryComponentDraft(component_id="router", component_type="router", origin="system", name="默认路由", config={"asset_ref": "sophie-router"}),
        *build_builtin_capability_drafts(),
        RegistryComponentDraft(component_id="trace", component_type="trace", origin="system", name="Trace 状态", config={"asset_ref": "message-metadata"}),
        RegistryComponentDraft(component_id="storage", component_type="storage", origin="system", name="Storage 状态", config={"asset_ref": "mysql"}),
    )
    return RegistrySnapshot(snapshot_id="code-default", components=components, component_versions={item.component_id: "code-default" for item in components})




class RegistryRuntime:
    """Thread-safe current snapshot holder; callers pin before request execution."""

    def __init__(self, current: RegistrySnapshot | None, fallback: RegistrySnapshot | None = None):
        self._current = current
        self._fallback = fallback
        self._lock = RLock()

    def load(self, snapshot: RegistrySnapshot) -> None:
        with self._lock:
            self._current = snapshot

    def current_or_default(self) -> RegistrySnapshot:
        with self._lock:
            if self._current is not None:
                return self._current
            if self._fallback is not None:
                return self._fallback
        raise RuntimeError("no registry snapshot or fallback is available")

    def pin_request(self) -> RegistrySnapshot:
        return self.current_or_default().model_copy(deep=True)


registry_runtime = RegistryRuntime(None, fallback=build_code_default_snapshot())


def load_current_nonfatal(runtime: RegistryRuntime, store) -> bool:
    try:
        runtime.load(store.current_snapshot())
        return True
    except Exception:
        return False
