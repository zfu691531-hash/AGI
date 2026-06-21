from __future__ import annotations

from commerce_agent_cluster.domain.models import AgentCommand, AgentResult, CandidateGenerationOutput, ToolCallLog
from commerce_agent_cluster.infrastructure.catalog_repository import CatalogRepository


class ProductInventoryAgent:
    agent_id = "product_inventory_agent"

    def __init__(self, catalog_repository: CatalogRepository) -> None:
        self.catalog_repository = catalog_repository

    def generate_candidates(self, command: AgentCommand) -> tuple[AgentResult, list[ToolCallLog]]:
        demand = command.payload["demand"]
        memory_items = command.payload.get("memory", {}).get("items", [])
        avoid_imported = bool(demand.get("avoid_imported")) or self._avoid_imported_from_memory(memory_items)
        products, tool_call = self.catalog_repository.search(
            trace_id=command.trace_id,
            task_id=command.task_id,
            agent_id=self.agent_id,
            idempotency_key=command.idempotency_key,
            category=demand.get("category", "fresh_food"),
            budget_max=float(demand.get("budget_max", 100)),
            delivery_minutes_max=int(demand.get("delivery_minutes_max", 30)),
            avoid_imported=avoid_imported,
        )
        candidates = [product.model_dump(mode="json") for product in products]
        confidence_basis = {
            "contract": "CandidateGenerationOutput",
            "candidate_count": len(candidates),
            "catalog_filter": {
                "category": demand.get("category", "fresh_food"),
                "budget_max": float(demand.get("budget_max", 100)),
                "delivery_minutes_max": int(demand.get("delivery_minutes_max", 30)),
                "avoid_imported": avoid_imported,
            },
            "avoid_imported_source": "demand_or_memory" if avoid_imported else "not_applied",
        }
        output = CandidateGenerationOutput(
            candidates=candidates,
            avoid_imported_applied=avoid_imported,
            confidence_basis=confidence_basis,
        )
        confidence = 0.42 if not candidates else min(0.9, 0.74 + 0.04 * min(len(candidates), 4))
        return (
            AgentResult(
                command_id=command.command_id,
                trace_id=command.trace_id,
                agent_id=self.agent_id,
                confidence=confidence,
                result=output.model_dump(mode="json"),
                feedback_candidates=[
                    {
                        "type": "experience",
                        "content": "本次推荐优先使用同城配送和预算内生鲜候选。",
                        "layer": "E",
                    }
                ],
            ),
            [tool_call],
        )

    def _avoid_imported_from_memory(self, memory_items: list[dict]) -> bool:
        negative_markers = ("不喜欢", "不要", "不想", "避开", "拒绝", "少推荐", "别要", "不考虑")
        for item in memory_items:
            content = str(item.get("content", ""))
            if "进口" in content and any(marker in content for marker in negative_markers):
                return True
        return False
