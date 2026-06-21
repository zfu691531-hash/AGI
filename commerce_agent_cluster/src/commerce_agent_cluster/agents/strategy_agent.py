from __future__ import annotations

from commerce_agent_cluster.domain.models import AgentCommand, AgentResult, CandidateFilterOutput, CandidateRejection


class StrategyAgent:
    agent_id = "strategy_agent"

    def filter_candidates(self, command: AgentCommand) -> AgentResult:
        demand = command.payload["demand"]
        candidates = command.payload.get("candidates", [])
        approved: list[dict] = []
        rejected: list[dict] = []

        budget_max = float(demand.get("budget_max", 100))
        delivery_minutes_max = int(demand.get("delivery_minutes_max", 30))

        for candidate in candidates:
            reasons: list[str] = []
            if candidate["stock"] <= 0:
                reasons.append("库存不足")
            if candidate["price"] > budget_max:
                reasons.append("超过预算")
            if candidate["delivery_minutes"] > delivery_minutes_max:
                reasons.append("配送时效不满足")
            if "restricted" in candidate.get("tags", []):
                reasons.append("基础合规规则过滤")

            if reasons:
                rejected.append(CandidateRejection(sku_id=candidate["sku_id"], reasons=reasons))
                continue

            candidate["reasons"] = candidate.get("reasons", []) + ["通过预算、库存、配送和基础合规过滤"]
            approved.append(candidate)

        risk_notes = []
        if candidates and not approved:
            risk_notes.append("all candidates were rejected by deterministic commerce constraints")
        confidence_basis = {
            "contract": "CandidateFilterOutput",
            "input_candidate_count": len(candidates),
            "approved_count": len(approved),
            "rejected_count": len(rejected),
            "constraints": {
                "stock": ">0",
                "budget_max": budget_max,
                "delivery_minutes_max": delivery_minutes_max,
                "restricted_tag": "excluded",
            },
        }
        confidence = 0.48 if not candidates else min(0.92, 0.62 + 0.06 * len(approved))
        output = CandidateFilterOutput(
            approved_candidates=approved,
            rejected=rejected,
            rejected_candidate_ids=[item.sku_id for item in rejected],
            approval_required=False,
            risk_notes=risk_notes,
            confidence_basis=confidence_basis,
        )
        return AgentResult(
            command_id=command.command_id,
            trace_id=command.trace_id,
            agent_id=self.agent_id,
            confidence=confidence,
            result=output.model_dump(mode="json"),
        )
