from __future__ import annotations

import re
from typing import Any

from commerce_agent_cluster.domain.models import PredictionLog


class ModelClassifier:
    """Rule baseline that keeps the same contract as a future classifier service."""

    model_version = "intent-risk-rule-baseline-v1"
    memory_model_version = "memory-cls-rule-baseline-v1"
    reranker_model_version = "reranker-rule-baseline-v1"

    def classify(self, *, trace_id: str, task_id: str, step_id: str, text: str) -> PredictionLog:
        normalized = text.replace(" ", "")
        slots: dict[str, Any] = {}

        if any(word in normalized for word in ("生鲜", "水果", "蔬菜", "鲜肉", "海鲜")):
            slots["category"] = "fresh_food"
        if any(word in normalized for word in ("今晚", "今天", "晚饭")):
            slots["delivery_window"] = "tonight"

        budget_match = re.search(r"(\d+)\s*元?(?:以内|以下|内)?", normalized)
        if budget_match:
            slots["budget_max"] = int(budget_match.group(1))

        delivery_match = re.search(r"(\d+)\s*分钟", normalized)
        if delivery_match:
            slots["delivery_minutes_max"] = int(delivery_match.group(1))

        if "进口" in normalized and any(word in normalized for word in ("不要", "不想", "避开", "不喜欢")):
            slots["avoid_imported"] = True

        risk_level = "normal"
        if any(word in normalized for word in ("处方", "药", "过敏", "孕妇", "儿童")):
            risk_level = "p2"
        if any(word in normalized for word in ("退款", "投诉", "赔偿")):
            risk_level = "p1"

        intent = "recommendation"
        task_type = "recommendation"
        confidence = 0.9 if "category" in slots and ("budget_max" in slots or "delivery_minutes_max" in slots) else 0.68
        fallback_used = confidence < 0.72

        return PredictionLog(
            trace_id=trace_id,
            task_id=task_id,
            step_id=step_id,
            model_version=self.model_version,
            input_summary=text[:160],
            prediction={
                "intent": intent,
                "task_type": task_type,
                "slots": slots,
                "risk_level": risk_level,
                "agent_route": ["buyer_agent", "product_inventory_agent", "strategy_agent"],
            },
            confidence=confidence,
            fallback_used=fallback_used,
            decision_impact=["task_type", "agent_route", "memory_recall_policy", "risk_level"],
        )

    def classify_memory(
        self,
        *,
        trace_id: str,
        task_id: str,
        step_id: str,
        source_event_id: str,
        content: str,
        context: dict[str, Any] | None = None,
    ) -> PredictionLog:
        context = context or {}
        normalized = content.replace(" ", "")
        function = "fact"
        layer = "R"
        scope = str(context.get("scope") or "private")
        confidence = 0.68

        preference_words = ("喜欢", "不喜欢", "偏好", "优先", "预算", "禁忌", "不要", "更想", "品牌")
        experience_words = ("体验", "满意", "投诉", "退款", "赔偿", "履约", "送达", "延迟", "破损")
        strategy_words = ("建议", "策略", "转化", "先问", "活动", "运营", "效果")
        working_words = ("本次", "当前", "临时", "今天", "今晚", "这次")
        shared_words = ("多个用户", "多次", "跨用户", "品类", "城市", "平台", "商圈")

        if any(word in normalized for word in strategy_words):
            function = "strategy"
            layer = "S"
            confidence = 0.76
        elif any(word in normalized for word in experience_words):
            function = "experience"
            layer = "E"
            confidence = 0.8
        elif any(word in normalized for word in preference_words):
            function = "preference"
            layer = "O"
            confidence = 0.82
        elif any(word in normalized for word in working_words):
            function = "working"
            layer = "W"
            confidence = 0.72

        shared_candidate = scope.startswith("shared") or any(word in normalized for word in shared_words)
        if shared_candidate and scope == "private":
            scope = "shared_candidate"

        fallback_used = confidence < 0.72
        return PredictionLog(
            trace_id=trace_id,
            task_id=task_id,
            step_id=step_id,
            model_version=self.memory_model_version,
            model_family="memory_classifier",
            input_summary=content[:160],
            prediction={
                "function": function,
                "layer": layer,
                "scope": scope,
                "shared_candidate": shared_candidate,
                "source_event_id": source_event_id,
                "subject_type": context.get("subject_type", "buyer"),
                "subject_id": context.get("subject_id", "001"),
                "scene": context.get("scene", "ecommerce"),
            },
            confidence=confidence,
            fallback_used=fallback_used,
            decision_impact=["memory_function", "memory_layer", "memory_scope", "shared_candidate"],
        )

    def rerank(
        self,
        *,
        trace_id: str,
        task_id: str,
        step_id: str,
        query: str,
        candidates: list[dict[str, Any]],
        context: dict[str, Any] | None = None,
    ) -> PredictionLog:
        context = context or {}
        query_terms = set(self._terms(query))
        results: list[dict[str, Any]] = []
        for index, candidate in enumerate(candidates):
            text = str(candidate.get("text", ""))
            candidate_terms = set(self._terms(text))
            overlap = len(query_terms & candidate_terms)
            base_score = 0.35 + min(overlap * 0.12, 0.36)
            type_boost = {"memory": 0.12, "rag_chunk": 0.08, "product": 0.1}.get(str(candidate.get("type")), 0.04)
            context_boost = 0.06 if str(context.get("risk_level", "normal")) != "normal" and "规则" in text else 0.0
            score = round(min(base_score + type_boost + context_boost - index * 0.01, 0.99), 4)
            reason = "query term overlap"
            if type_boost >= 0.1:
                reason = f"{candidate.get('type')} candidate matches the active request"
            if context_boost:
                reason = "risk context prefers rule-backed candidate"
            results.append(
                {
                    "candidate_id": candidate.get("candidate_id"),
                    "score": score,
                    "reason": reason,
                    "type": candidate.get("type"),
                }
            )
        results.sort(key=lambda item: item["score"], reverse=True)
        confidence = round(sum(item["score"] for item in results[:3]) / max(len(results[:3]), 1), 4) if results else 0.0
        return PredictionLog(
            trace_id=trace_id,
            task_id=task_id,
            step_id=step_id,
            model_version=self.reranker_model_version,
            model_family="reranker",
            input_summary=query[:160],
            prediction={
                "query": query,
                "results": results,
                "context": context,
            },
            confidence=confidence,
            fallback_used=not bool(candidates),
            decision_impact=["memory_rerank", "rag_rerank", "candidate_order"],
        )

    def _terms(self, text: str) -> list[str]:
        normalized = text.lower()
        chinese_terms = re.findall(r"[\u4e00-\u9fff]{2,}", normalized)
        ascii_terms = re.findall(r"[a-z0-9_]+", normalized)
        return chinese_terms + ascii_terms
