from AGI.services.document_service import AGIDocumentService
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult, SkillSource


class DocumentQASkill(BaseSkill):
    name = "document_qa"
    display_name = "文档问答"
    description = "基于已上传文档片段回答问题，并提供文档引用。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("文档", "pdf", "docx")

    def __init__(self, document_service: AGIDocumentService = None):
        self.document_service = document_service or AGIDocumentService()

    def run(self, context: SkillContext) -> SkillResult:
        chunks = self.document_service.search_chunks(
            user_id=context.user_id,
            query=context.user_input,
            session_uuid=context.session_uuid,
            limit=5,
        )
        if not chunks:
            return SkillResult(
                skill_name=self.name,
                title="文档问答",
                content="没有找到相关文档片段。请先上传文档，或换一种更具体的问题。",
                success=False,
            )

        parts = ["文档相关片段（回答文档问题时必须优先基于这些片段，并说明来自哪个文件）："]
        sources = []
        for idx, chunk in enumerate(chunks, start=1):
            filename = chunk.get("filename") or chunk.get("document_uuid") or "文档"
            content = (chunk.get("content") or "")[:1000]
            parts.append(f"{idx}. 文件：{filename}，片段 {chunk.get('chunk_index', 0)}\n{content}")
            sources.append(
                SkillSource(
                    title=f"{filename} #chunk-{chunk.get('chunk_index', 0)}",
                    url=None,
                    source_type="document",
                    snippet=content[:500],
                    metadata={
                        "document_uuid": chunk.get("document_uuid"),
                        "chunk_index": chunk.get("chunk_index"),
                    },
                )
            )

        return SkillResult(
            skill_name=self.name,
            title="文档问答",
            content="\n\n".join(parts),
            sources=sources,
            data={"chunks": chunks},
        )
