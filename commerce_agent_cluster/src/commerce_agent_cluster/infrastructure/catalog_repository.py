from __future__ import annotations

from commerce_agent_cluster.domain.models import ProductCandidate, ToolCallLog


class CatalogRepository:
    def __init__(self) -> None:
        self._products = [
            {
                "sku_id": "sku_fresh_001",
                "title": "同城生鲜晚餐组合",
                "merchant_id": "m_local_001",
                "merchant_name": "东城鲜到家",
                "price": 88.0,
                "delivery_minutes": 25,
                "stock": 18,
                "tags": ["fresh_food", "local_delivery", "dinner"],
                "origin": "local",
            },
            {
                "sku_id": "sku_fresh_002",
                "title": "国产蔬果安心包",
                "merchant_id": "m_local_002",
                "merchant_name": "莞城菜篮子",
                "price": 59.0,
                "delivery_minutes": 20,
                "stock": 32,
                "tags": ["fresh_food", "local_delivery", "budget"],
                "origin": "domestic",
            },
            {
                "sku_id": "sku_fresh_003",
                "title": "进口牛肉火锅套装",
                "merchant_id": "m_import_001",
                "merchant_name": "全球肉铺",
                "price": 99.0,
                "delivery_minutes": 28,
                "stock": 9,
                "tags": ["fresh_food", "hotpot", "imported"],
                "origin": "imported",
            },
            {
                "sku_id": "sku_fresh_004",
                "title": "本地鸡蛋牛奶补给",
                "merchant_id": "m_local_003",
                "merchant_name": "邻里鲜选",
                "price": 76.0,
                "delivery_minutes": 35,
                "stock": 16,
                "tags": ["fresh_food", "local_delivery", "breakfast"],
                "origin": "local",
            },
            {
                "sku_id": "sku_fresh_005",
                "title": "精品海鲜拼盘",
                "merchant_id": "m_sea_001",
                "merchant_name": "南城海味",
                "price": 138.0,
                "delivery_minutes": 25,
                "stock": 5,
                "tags": ["fresh_food", "seafood"],
                "origin": "domestic",
            },
        ]

    def search(
        self,
        *,
        trace_id: str,
        task_id: str,
        agent_id: str,
        idempotency_key: str,
        category: str,
        budget_max: float,
        delivery_minutes_max: int,
        avoid_imported: bool,
    ) -> tuple[list[ProductCandidate], ToolCallLog]:
        raw_matches = [product for product in self._products if category in product["tags"]]
        candidates: list[ProductCandidate] = []
        for product in raw_matches:
            if avoid_imported and product["origin"] == "imported":
                continue
            score = 1.0
            reasons = []
            if product["price"] <= budget_max:
                score += 0.3
                reasons.append("价格在预算内")
            if product["delivery_minutes"] <= delivery_minutes_max:
                score += 0.35
                reasons.append("可在时效内送达")
            if product["origin"] in {"local", "domestic"}:
                score += 0.18
                reasons.append("符合本地/国产偏好")
            if product["stock"] > 0:
                score += 0.12
                reasons.append("当前有库存")
            candidates.append(ProductCandidate(**product, score=round(score, 2), reasons=reasons, evidence_refs=["mem_pref_budget", "chunk_fresh_delivery"]))

        candidates.sort(key=lambda item: item.score, reverse=True)
        tool_call = ToolCallLog(
            trace_id=trace_id,
            task_id=task_id,
            agent_id=agent_id,
            tool_name="mock_catalog.search_products",
            idempotency_key=idempotency_key,
            payload={
                "category": category,
                "budget_max": budget_max,
                "delivery_minutes_max": delivery_minutes_max,
                "avoid_imported": avoid_imported,
            },
            result={"matched": len(candidates), "source": "in_memory_mock_catalog"},
        )
        return candidates, tool_call
