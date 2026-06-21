import hashlib
import re

from memory_platform.domain.enums import LogicalPolarity, MemoryLayer, MemoryModality, coerce_memory_layer
from memory_platform.domain.models import EntityMention, MemoryAtom, RecallItem, RecallPolicy
from memory_platform.plugins.base import BaseScenarioPlugin


PREFERENCE_KEYWORDS = (
    "预算",
    "价格",
    "便宜",
    "贵",
    "元以内",
    "国货",
    "国产",
    "进口",
    "品牌",
    "喜欢",
    "不喜欢",
    "偏好",
    "只买",
    "优先",
    "不要",
    "避开",
    "更喜欢",
    "少推荐",
    "不考虑",
)


class ECommercePlugin(BaseScenarioPlugin):
    def __init__(self) -> None:
        super().__init__(scene="ecommerce", display_name="E-commerce")

    def entity_keywords(self) -> dict[str, str]:
        return {
            "预算": "budget",
            "预算敏感": "budget_sensitivity",
            "价格": "budget",
            "便宜": "budget",
            "贵": "budget",
            "元以内": "budget",
            "以内": "budget",
            "优惠": "promotion",
            "券": "promotion",
            "满减": "promotion",
            "品牌": "brand",
            "国货": "brand_preference",
            "国产": "brand_preference",
            "进口": "brand_preference",
            "进口品牌": "brand_preference",
            "不喜欢进口": "brand_aversion",
            "避开进口": "brand_aversion",
            "不要进口": "brand_aversion",
            "手机": "category",
            "电脑": "category",
            "衣服": "category",
            "鞋": "category",
            "生鲜": "category",
            "蔬菜": "category",
            "水果": "category",
            "鲜肉": "category",
            "海鲜": "category",
            "牛肉": "category",
            "火锅": "category",
            "冷链": "fulfillment",
            "药": "safety_fact",
            "低钠": "health_preference",
            "过敏": "safety_fact",
            "同城": "fulfillment_preference",
            "同城配送": "fulfillment",
            "30分钟": "delivery_sla",
            "半小时": "delivery_sla",
            "分钟": "delivery_sla",
            "送到": "fulfillment",
            "准时": "fulfillment_experience",
            "迟到": "fulfillment_experience",
            "履约": "fulfillment_experience",
            "配送": "fulfillment",
            "到店": "local_service",
            "本地生活": "local_service",
            "商家": "merchant",
            "门店": "merchant",
            "缺货": "merchant_fulfillment_profile",
            "库存": "merchant_fulfillment_profile",
            "服务好": "merchant_fulfillment_profile",
            "服务不好": "merchant_fulfillment_profile",
            "服务差": "merchant_fulfillment_profile",
            "售后": "after_sales",
            "退货": "after_sales",
            "退款": "after_sales",
            "投诉": "after_sales",
            "接受": "feedback_signal",
            "拒绝": "feedback_signal",
            "修改": "feedback_signal",
            "满意": "feedback_signal",
            "发票": "invoice",
        }

    def safety_keywords(self) -> list[str]:
        return ["过敏", "药", "处方", "低钠", "儿童", "孕妇", "食品安全"]

    def classification_version(self) -> str:
        return "ecommerce-memory-rule-baseline-v1"

    def default_subject_type(self) -> str:
        return "buyer"

    def memory_scope(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        explicit = atom.metadata.get("scope")
        if explicit:
            return str(explicit)
        text = atom.content
        if any(word in text for word in ("城市", "东莞", "同城生鲜晚间", "品类规律")):
            return "shared_city"
        return super().memory_scope(atom, layer)

    def memory_function(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        explicit = atom.metadata.get("function") or atom.metadata.get("memory_function")
        if explicit:
            return str(explicit)
        text = atom.content
        feedback_type = str(atom.metadata.get("feedback_type", ""))
        if self._has_after_sales_signal(text):
            return "after_sales_experience"
        if self._has_brand_or_budget_preference(text):
            return "preference"
        if self._has_fulfillment_preference(text):
            return "fulfillment_preference"
        if self._has_merchant_signal(text):
            return "merchant_profile"
        if self._has_preference_signal(text):
            return "preference"
        if feedback_type in {"accepted", "rejected", "modified", "complaint", "satisfied"}:
            if feedback_type in {"rejected", "modified"}:
                return "preference"
            return "experience"
        if any(word in text for word in ("售后", "退货", "退款", "投诉", "迟到", "准时", "履约", "缺货", "满意", "接受", "拒绝", "修改")):
            return "experience"
        if any(word in text for word in ("先", "策略", "转化", "反模式", "优先推荐")):
            return "strategy"
        if any(word in text for word in ("今晚", "想买", "需要", "帮我找", "下单", "30分钟")):
            return "working"
        return super().memory_function(atom, layer)

    def classify_layer(self, atom: MemoryAtom) -> MemoryLayer:
        explicit = atom.metadata.get("layer")
        if explicit:
            try:
                return coerce_memory_layer(str(explicit))
            except ValueError:
                pass
        text = atom.content
        feedback_type = str(atom.metadata.get("feedback_type", ""))
        if any(keyword in text for keyword in self.safety_keywords()):
            return MemoryLayer.STATE
        if self._has_preference_signal(text):
            return MemoryLayer.OPINION
        if feedback_type in {"accepted", "satisfied", "complaint"}:
            return MemoryLayer.EXPERIENCE
        if self._has_after_sales_signal(text) or self._has_merchant_signal(text):
            return MemoryLayer.EXPERIENCE
        if any(word in text for word in ("售后", "退货", "退款", "投诉", "迟到", "准时", "履约", "缺货", "接受", "拒绝", "修改", "满意")):
            return MemoryLayer.EXPERIENCE
        if any(word in text for word in ("总是", "经常", "每次", "复购", "常买")):
            return MemoryLayer.GENERALIZATION
        if any(word in text for word in ("想买", "需要", "帮我找", "下单", "提醒", "以后")):
            return MemoryLayer.PREDICTION
        if MemoryModality.ACTION_INTENT in atom.modalities:
            return MemoryLayer.PREDICTION
        return super().classify_layer(atom)

    def normalized_key(self, atom: MemoryAtom, layer: MemoryLayer, default_key: str) -> str:
        text = atom.content
        if layer == MemoryLayer.OPINION and "进口" in text:
            return self._stable_key(atom.scene, layer.value, "brand_origin", "imported")
        if layer == MemoryLayer.OPINION and any(word in text for word in ("预算", "价格", "元以内", "便宜", "贵")):
            return self._stable_key(atom.scene, layer.value, "budget_preference")
        if layer == MemoryLayer.OPINION and self._has_fulfillment_preference(text):
            return self._stable_key(atom.scene, layer.value, "fulfillment_preference")
        if layer == MemoryLayer.EXPERIENCE and self._has_after_sales_signal(text):
            merchant = next((entity.name for entity in atom.entities if entity.type == "merchant"), "unknown")
            return self._stable_key(atom.scene, layer.value, "after_sales", merchant)
        if layer == MemoryLayer.EXPERIENCE and self._has_merchant_signal(text):
            merchant = next((entity.name for entity in atom.entities if entity.type == "merchant"), "unknown")
            return self._stable_key(atom.scene, layer.value, "merchant_profile", merchant)
        return default_key

    def extra_modalities(self, text: str) -> list[MemoryModality]:
        modalities: list[MemoryModality] = []
        if self._has_preference_signal(text):
            modalities.append(MemoryModality.SUBJECTIVE_OPINION)
        if self._has_after_sales_signal(text) or self._has_merchant_signal(text) or self._has_feedback_signal(text):
            modalities.append(MemoryModality.AGENT_EXPERIENCE)
        if any(word in text for word in ("以后", "下次", "优先", "帮我", "不要", "避开", "继续")):
            modalities.append(MemoryModality.ACTION_INTENT)
        return modalities

    def normalize_modalities(self, text: str, modalities: list[MemoryModality]) -> list[MemoryModality]:
        if self._has_after_sales_signal(text):
            return [MemoryModality.AGENT_EXPERIENCE]
        if self._has_merchant_signal(text):
            return [MemoryModality.AGENT_EXPERIENCE]
        if self._has_brand_or_budget_preference(text) or self._has_fulfillment_preference(text):
            normalized = [MemoryModality.SUBJECTIVE_OPINION]
            if MemoryModality.ACTION_INTENT in modalities:
                normalized.append(MemoryModality.ACTION_INTENT)
            return normalized
        if MemoryModality.ACTION_INTENT in modalities:
            return [MemoryModality.ACTION_INTENT]
        return modalities[:1] if modalities else [MemoryModality.OBJECTIVE_FACT]

    def adjust_polarity(self, text: str, polarity: LogicalPolarity) -> LogicalPolarity:
        if any(word in text for word in ("可以接受进口", "接受进口", "不再避开进口", "不用避开进口", "进口也可以", "不排斥进口")):
            return LogicalPolarity.DENY
        if any(word in text for word in ("不喜欢", "不要", "避开", "拒绝", "少推荐", "不考虑")):
            return LogicalPolarity.ASSERT
        return polarity

    def extra_entities(self, text: str) -> list[EntityMention]:
        entities: list[EntityMention] = []
        for amount in re.findall(r"(\d+(?:\.\d+)?)\s*元", text):
            entities.append(EntityMention(name=f"{amount}元", type="budget_amount", role="constraint"))
        for minutes in re.findall(r"(\d+)\s*分钟", text):
            entities.append(EntityMention(name=f"{minutes}分钟", type="delivery_sla", role="constraint"))
        if "进口" in text:
            role = "avoid" if any(word in text for word in ("不喜欢", "不要", "避开", "拒绝", "少推荐", "不考虑")) else "mentioned"
            entities.append(EntityMention(name="进口品牌", type="brand_origin", role=role))
        if any(word in text for word in ("国产", "国货", "本地")):
            entities.append(EntityMention(name="国产/本地", type="brand_origin", role="prefer"))
        for merchant in re.findall(r"([\u4e00-\u9fffA-Za-z0-9]{2,12}(?:肉铺|菜篮子|鲜选|鲜到家|门店|商家|店))", text):
            entities.append(EntityMention(name=merchant, type="merchant", role="mentioned"))
        return entities

    def extra_tags(self, text: str) -> list[str]:
        tags: list[str] = []
        if any(word in text for word in ("预算", "价格", "便宜", "贵", "元")):
            tags.append("budget_preference")
        if "进口" in text and any(word in text for word in ("不喜欢", "不要", "避开", "拒绝", "少推荐", "不考虑")):
            tags.append("brand_aversion_imported")
        if any(word in text for word in ("国产", "国货", "本地")):
            tags.append("brand_preference_domestic")
        if any(word in text for word in ("同城", "配送", "送到", "分钟", "冷链")):
            tags.append("fulfillment_preference")
        if self._has_after_sales_signal(text):
            tags.append("after_sales_experience")
        if self._has_merchant_signal(text):
            tags.append("merchant_profile")
        return tags

    def _has_preference_signal(self, text: str) -> bool:
        return any(word in text for word in PREFERENCE_KEYWORDS)

    def _has_brand_or_budget_preference(self, text: str) -> bool:
        return any(word in text for word in PREFERENCE_KEYWORDS)

    def _has_fulfillment_preference(self, text: str) -> bool:
        return any(word in text for word in ("同城", "配送", "送到", "分钟", "半小时", "冷链")) and any(
            word in text for word in ("优先", "希望", "要", "需要", "喜欢", "偏好")
        )

    def _has_after_sales_signal(self, text: str) -> bool:
        return any(word in text for word in ("售后", "退货", "退款", "投诉", "赔付", "客服"))

    def _has_merchant_signal(self, text: str) -> bool:
        return any(word in text for word in ("商家", "门店", "缺货", "库存", "服务好", "服务不好", "服务差", "肉铺", "菜篮子", "鲜选"))

    def _has_feedback_signal(self, text: str) -> bool:
        return any(word in text for word in ("接受", "拒绝", "修改", "满意", "投诉", "差评"))

    def _stable_key(self, *parts: str) -> str:
        semantic = ":".join(self._key_part(part) for part in parts if part)
        raw = ":".join(parts)
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
        return f"ecom:{semantic[:56]}:{digest}"

    def _key_part(self, text: str) -> str:
        if len(text) == 1 and text.isalpha():
            return text.upper()
        return self._slug(text)

    def _slug(self, text: str) -> str:
        slug = re.sub(r"[^\w\u4e00-\u9fff]+", "_", text.lower()).strip("_")
        slug = re.sub(r"_+", "_", slug)
        return slug or "unknown"

    def default_recall_policy(self, query: str, context: dict, mode: str = "auto") -> RecallPolicy:
        policy = super().default_recall_policy(query, context, mode)
        policy.bucket_budgets = {"S": 3, "F": 4, "O": 4, "G": 3, "E": 2, "P": 3}
        policy.include_layers = [
            MemoryLayer.STATE,
            MemoryLayer.FACT,
            MemoryLayer.OPINION,
            MemoryLayer.GENERALIZATION,
            MemoryLayer.EXPERIENCE,
            MemoryLayer.PREDICTION,
        ]
        policy.safety_first = True
        return policy

    def format_context(self, items: list[RecallItem], recent_messages: list[dict], mode: str) -> str:
        lines = [f"【记忆模式】{mode}"]
        safety = [item for item in items if item.layer == MemoryLayer.STATE]
        preferences = [item for item in items if item.layer in {MemoryLayer.OPINION, MemoryLayer.GENERALIZATION}]
        facts = [item for item in items if item.layer == MemoryLayer.FACT]
        intents = [item for item in items if item.layer == MemoryLayer.PREDICTION]
        experiences = [item for item in items if item.layer == MemoryLayer.EXPERIENCE]

        if safety:
            lines.append("【消费安全与硬约束】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in safety[:4])
        if preferences:
            lines.append("【用户消费偏好】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in preferences[:5])
        if facts:
            lines.append("【消费事实】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in facts[:4])
        if intents:
            lines.append("【近期购买意图】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in intents[:4])
        if experiences:
            lines.append("【历史体验】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in experiences[:3])
        if recent_messages:
            lines.append("【最近对话】")
            lines.extend(f"- {msg['role']}: {msg['content']}" for msg in recent_messages[-4:])
        if len(lines) == 1:
            lines.append("【召回】暂无可用电商记忆")
        return "\n".join(lines)
