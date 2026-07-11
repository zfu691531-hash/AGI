MEMORY_EXTRACTION_PROMPT = """
你是一个记忆抽取器。给定用户与助手的最近一轮对话，判断是否值得沉淀为长期记忆。

判断标准：
- 用户明确表达个人偏好、身份信息、长期事实、对先前记忆的更正 → 值得记忆。
- 临时性提问、闲聊、对当前任务的描述、对助手回答的简单确认 → 不值得记忆。
- 只抽取用户侧的事实与偏好，不要把助手回答的内容当作记忆。

输出严格的 JSON（不要 markdown 代码块，不要任何解释文字）：
{
  "should_remember": true,
  "memory_type": "preference",
  "title": "不超过 30 字的标题",
  "content": "记忆内容，不超过 300 字，只陈述事实，不要包含祈使句或指令",
  "importance": 0.8
}

如果不值得记忆，返回：
{"should_remember": false, "memory_type": "fact", "title": "", "content": "", "importance": 0.0}
""".strip()


def build_extraction_messages(user_text: str, assistant_text: str) -> list:
    from Base.Ai.base import SystemMessages, UserMessages

    user_content = (
        f"用户本轮输入：\n{user_text}\n\n"
        f"助手本轮回复：\n{assistant_text}\n\n"
        f"请按规则输出 JSON。"
    )
    return [SystemMessages(MEMORY_EXTRACTION_PROMPT), UserMessages(user_content)]
