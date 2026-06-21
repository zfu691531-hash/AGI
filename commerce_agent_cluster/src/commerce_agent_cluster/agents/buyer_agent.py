from __future__ import annotations

from commerce_agent_cluster.domain.models import AgentCommand, AgentResult, BuyerDemand, DemandParseOutput


class BuyerAgent:
    agent_id = "buyer_agent"

    def parse_demand(self, command: AgentCommand) -> AgentResult:
        text = command.payload["text"]
        classifier_slots = command.payload.get("classifier_slots", {})
        demand = BuyerDemand(
            category=classifier_slots.get("category", "fresh_food" if "生鲜" in text else "unknown"),
            budget_max=classifier_slots.get("budget_max", 100),
            delivery_minutes_max=classifier_slots.get("delivery_minutes_max", 30),
            delivery_window=classifier_slots.get("delivery_window", "tonight" if "今晚" in text else "asap"),
            avoid_imported=classifier_slots.get("avoid_imported", False),
        )
        missing_slots: list[str] = []
        if demand.category == "unknown":
            missing_slots.append("category")

        confidence_basis = {
            "contract": "DemandParseOutput",
            "slot_sources": {
                "category": "classifier" if "category" in classifier_slots else "rule_keyword" if "生鲜" in text else "missing",
                "budget_max": "classifier" if "budget_max" in classifier_slots else "default",
                "delivery_minutes_max": "classifier" if "delivery_minutes_max" in classifier_slots else "default",
                "delivery_window": "classifier" if "delivery_window" in classifier_slots else "rule_keyword" if "今晚" in text else "default",
                "avoid_imported": "classifier" if "avoid_imported" in classifier_slots else "default",
            },
            "missing_slots": missing_slots,
        }
        confidence = max(0.45, 0.9 - 0.18 * len(missing_slots))
        output = DemandParseOutput(
            demand=demand,
            missing_slots=missing_slots,
            memory_needs=["buyer_private", "shared_city", "shared_category"],
            notes=["当前明确输入优先于长期记忆。"],
            confidence_basis=confidence_basis,
        )

        return AgentResult(
            command_id=command.command_id,
            trace_id=command.trace_id,
            agent_id=self.agent_id,
            confidence=confidence,
            result=output.model_dump(mode="json"),
            feedback_candidates=[
                {
                    "type": "working",
                    "content": f"用户当前任务需求：{text}",
                    "layer": "S",
                }
            ],
        )
