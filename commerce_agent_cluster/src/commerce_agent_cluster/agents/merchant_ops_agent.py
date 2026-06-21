from __future__ import annotations

import re

from commerce_agent_cluster.domain.models import MerchantCampaignPlan, MerchantItemDraft, new_id


class MerchantOpsAgent:
    agent_id = "merchant_ops_agent"

    def create_item_draft(
        self,
        *,
        trace_id: str,
        task_id: str,
        tenant_id: str,
        merchant_id: str,
        content: str,
    ) -> MerchantItemDraft:
        cleaned = content.strip()
        title = self._title(cleaned)
        tags = self._tags(cleaned)
        points = self._selling_points(cleaned, tags)
        return MerchantItemDraft(
            draft_id=new_id("merchant_draft"),
            trace_id=trace_id,
            task_id=task_id,
            tenant_id=tenant_id,
            merchant_id=merchant_id,
            title=title,
            selling_points=points,
            tags=tags,
        )

    def create_campaign_plan(
        self,
        *,
        trace_id: str,
        task_id: str,
        tenant_id: str,
        merchant_id: str,
        content: str,
        goal: str,
        idempotency_key: str,
    ) -> MerchantCampaignPlan:
        tags = self._tags(content)
        title = self._campaign_title(content, goal)
        audience = "30分钟即时配送用户" if "fast_delivery" in tags else "本地生活高意向用户"
        if "fresh_food" in tags:
            audience = "晚间生鲜和家庭餐食用户"
        offer = "预算内组合套餐 + 售后保障"
        if "after_sales" in tags:
            offer = "售后保障强化说明 + 首单安心补贴"
        channels = ["workbench_recommendation", "merchant_message"]
        if "local_delivery" in tags:
            channels.append("city_local_delivery_slot")
        return MerchantCampaignPlan(
            trace_id=trace_id,
            task_id=task_id,
            tenant_id=tenant_id,
            merchant_id=merchant_id,
            title=title,
            goal=goal,
            audience=audience,
            offer=offer,
            channels=channels,
            evidence_refs=["rag:commerce_rules:campaign_baseline", "merchant_memory:style_preference"],
            idempotency_key=idempotency_key,
        )

    def _title(self, content: str) -> str:
        if not content:
            return "商家服务草稿"
        first_sentence = re.split(r"[。！？!?]", content)[0]
        first_sentence = first_sentence.strip(" ，,")
        if len(first_sentence) <= 22:
            return first_sentence
        return first_sentence[:22] + "..."

    def _campaign_title(self, content: str, goal: str) -> str:
        if "生鲜" in content or "蔬果" in content:
            return f"晚间生鲜活动：{goal}"
        if "火锅" in content:
            return f"火锅套餐活动：{goal}"
        return f"商家活动：{goal}"

    def _tags(self, content: str) -> list[str]:
        candidates = []
        mapping = {
            "生鲜": "fresh_food",
            "同城": "local_delivery",
            "30分钟": "fast_delivery",
            "国产": "domestic",
            "退款": "after_sales",
            "火锅": "hotpot",
            "蔬果": "fruit_vegetable",
        }
        for marker, tag in mapping.items():
            if marker in content:
                candidates.append(tag)
        return candidates or ["merchant_service"]

    def _selling_points(self, content: str, tags: list[str]) -> list[str]:
        points = []
        if "local_delivery" in tags:
            points.append("同城服务范围明确，适合即时零售推荐。")
        if "fast_delivery" in tags:
            points.append("强调30分钟履约能力，需后续接入真实配送校验。")
        if "fresh_food" in tags:
            points.append("生鲜品类需展示库存、时效和售后保障。")
        if "domestic" in tags:
            points.append("可匹配用户对国产和本地商家的偏好。")
        if not points:
            points.append(content[:80] if content else "待补充商品卖点。")
        return points
