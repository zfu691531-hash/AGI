from __future__ import annotations

from commerce_agent_cluster.domain.models import AfterSalesResolution, OrderDraft, ProductCandidate, new_id


class AfterSalesAgent:
    agent_id = "after_sales_agent"

    def resolve(
        self,
        *,
        trace_id: str,
        task_id: str,
        order: OrderDraft,
        issue_type: str,
        content: str,
        evidence_refs: list[str],
    ) -> AfterSalesResolution:
        high_risk_markers = ("高额", "欺诈", "投诉监管", "威胁", "法律", "媒体")
        approval_required = any(marker in content for marker in high_risk_markers)
        risk_level = "p1" if approval_required else "normal"

        if order.fulfillment_status == "not_started" and issue_type == "refund":
            recommendation = "订单尚未履约，建议按未履约退款规则自动通过退款。"
            status = "auto_resolved"
        elif order.fulfillment_status in {"failed", "delayed"}:
            recommendation = "履约异常，建议提供退款或补偿，并记录商家履约体验。"
            status = "waiting_review" if approval_required else "auto_resolved"
        elif issue_type == "complaint":
            recommendation = "订单已履约但用户投诉，建议进入客服复核并结合商家历史履约记录处理。"
            status = "waiting_review"
        else:
            recommendation = "当前售后诉求证据不足，建议补充订单和履约信息后人工复核。"
            status = "waiting_review"

        return AfterSalesResolution(
            ticket_id=new_id("ticket"),
            trace_id=trace_id,
            task_id=task_id,
            order_id=order.order_id,
            issue_type=issue_type,
            status=status,
            recommendation=recommendation,
            approval_required=approval_required or status == "waiting_review",
            risk_level=risk_level,  # type: ignore[arg-type]
            evidence_refs=evidence_refs,
        )


def candidate_to_order_metadata(candidate: ProductCandidate) -> dict:
    return {
        "sku_id": candidate.sku_id,
        "title": candidate.title,
        "merchant_id": candidate.merchant_id,
        "merchant_name": candidate.merchant_name,
        "tags": candidate.tags,
        "origin": candidate.origin,
        "score": candidate.score,
        "evidence_refs": candidate.evidence_refs,
    }

