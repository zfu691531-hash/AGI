from __future__ import annotations

from commerce_agent_cluster.domain.models import RagChunk, RagSearchLog


class RagRetriever:
    def search(self, *, trace_id: str, query: str, demand: dict) -> RagSearchLog:
        chunks = [
            RagChunk(
                chunk_id="chunk_fresh_delivery",
                doc_id="doc_fresh_rules",
                title="生鲜即时配送规则",
                section="履约时效",
                content="生鲜商品优先展示同城仓或门店库存。承诺30分钟送达时，需库存可售且门店距离在即时配送范围内。",
                source="mock://commerce_rules/fresh_delivery",
                version="2026-mvp",
                score=0.91,
                tags=["生鲜", "履约", "同城配送"],
            ),
            RagChunk(
                chunk_id="chunk_after_sales_fresh",
                doc_id="doc_after_sales_rules",
                title="生鲜售后提示",
                section="履约异常",
                content="生鲜履约延迟、缺货或品质异常时，应保留履约证据并优先给出退款、补发或客服介入建议。",
                source="mock://commerce_rules/fresh_after_sales",
                version="2026-mvp",
                score=0.78,
                tags=["售后", "生鲜", "履约异常"],
            ),
        ]
        if demand.get("budget_max", 0) <= 100:
            chunks.append(
                RagChunk(
                    chunk_id="chunk_budget_strategy",
                    doc_id="doc_recommendation_strategy",
                    title="预算敏感推荐策略",
                    section="候选排序",
                    content="预算敏感用户优先展示价格低于预算上限且库存稳定的国产或本地商品，避免高价替代品作为首推。",
                    source="mock://commerce_rules/budget_strategy",
                    version="2026-mvp",
                    score=0.84,
                    tags=["策略", "预算", "排序"],
                )
            )
        return RagSearchLog(trace_id=trace_id, query=query, chunks=chunks, fallback_used=False, mock=True)
