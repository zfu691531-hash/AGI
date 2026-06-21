from __future__ import annotations

import os
from typing import Any

import httpx

from commerce_agent_cluster.domain.models import FeedbackEvent, MemoryRecallLog, TraceRecord


class MemoryClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        self.base_url = (base_url or os.getenv("MEMORY_PLATFORM_URL") or "http://127.0.0.1:8000").rstrip("/")
        if timeout is None:
            timeout = float(os.getenv("MEMORY_PLATFORM_TIMEOUT_SECONDS", "30"))
        self.timeout = timeout

    def recall(
        self,
        *,
        trace_id: str,
        tenant_id: str,
        subject_id: str,
        query: str,
        task_type: str,
        risk_level: str,
        city: str,
    ) -> MemoryRecallLog:
        user_id = subject_id.split(":", 1)[-1]
        payload = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": "ecommerce",
            "query": query,
            "trace_id": trace_id,
            "context": {
                "task_type": task_type,
                "risk_level": risk_level,
                "subject_type": "buyer",
                "subject_id": user_id,
                "include_shared_scopes": ["shared_city", "shared_category"],
                "city": city,
                "working_memory": {
                    "content": f"当前推荐任务：{query}",
                    "task_type": task_type,
                    "risk_level": risk_level,
                    "city": city,
                    "subject_type": "buyer",
                    "subject_id": user_id,
                    "trace_id": trace_id,
                    "ttl_seconds": 600,
                },
            },
            "policy": {"mode": "auto", "token_budget": 1200, "min_confidence": 0.2},
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(f"{self.base_url}/v1/memories/recall", json=payload)
                response.raise_for_status()
                body = response.json()
            return MemoryRecallLog(
                trace_id=trace_id,
                request=payload,
                status=body.get("status", "live"),
                mode=body.get("mode", "auto"),
                context_text=body.get("context_text", ""),
                items=[self._normalize_item(item, mock=False) for item in body.get("items", [])],
                groups=self._normalize_groups(body.get("groups", {}), mock=False),
                priority_order=body.get("priority_order", []),
                risk_notes=body.get("risk_notes", []),
                usage=body.get("usage", {}),
                fallback_used=bool(body.get("fallback_used", False)),
                mock=bool(body.get("mock", False)),
                error=body.get("error"),
            )
        except Exception as exc:
            return self._mock_recall(trace_id=trace_id, payload=payload, error=str(exc))

    def write_feedback(self, *, trace: TraceRecord, feedback: FeedbackEvent, selected_sku_id: str | None) -> dict[str, Any]:
        accepted = feedback.feedback_type in {"accepted", "satisfied"}
        user_id = feedback.subject_id.split(":", 1)[-1]
        content = feedback.content or self._feedback_default_content(trace=trace, feedback=feedback, selected_sku_id=selected_sku_id)
        payload = {
            "tenant_id": feedback.tenant_id,
            "user_id": user_id,
            "scene": "ecommerce",
            "target_id": trace.decisions[-1].decision_id if trace.decisions else trace.task.task_id,
            "accepted": accepted,
            "score": feedback.magnitude,
            "comment": content,
            "trace_id": trace.trace_id,
            "metadata": {
                "feedback_type": feedback.feedback_type,
                "selected_sku_id": selected_sku_id,
                "subject_type": "buyer",
                "subject_id": user_id,
                "scope": "private",
            },
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(f"{self.base_url}/v1/memories/feedback", json=payload)
                response.raise_for_status()
                body = response.json()
            return {"status": "succeeded", "mock": False, "payload": payload, "response": body}
        except Exception as exc:
            return {
                "status": "compensating",
                "mock": True,
                "fallback_used": True,
                "payload": payload,
                "response": {
                    "feedback_id": feedback.feedback_id,
                    "memory_write_status": "compensating",
                    "generated_memory": {
                        "event_id": f"mock:{feedback.feedback_id}",
                        "atoms": [
                            {
                                "content": content,
                                "function": "experience" if accepted else "preference",
                                "layer": "E" if accepted else "O",
                                "confidence": feedback.magnitude,
                                "metadata": payload["metadata"],
                            }
                        ],
                        "nodes": [
                            {
                                "memory_id": "mock_pending_memory",
                                "operation": "mock_pending_write",
                                "scope": "private",
                                "layer": "E" if accepted else "O",
                                "function": "experience" if accepted else "preference",
                                "confidence": feedback.magnitude,
                                "trace_id": trace.trace_id,
                                "content": content,
                            }
                        ],
                        "events": ["MemoryWriteCompensating"],
                        "trace_id": trace.trace_id,
                    },
                },
                "error": str(exc),
            }

    def extract_event(
        self,
        *,
        trace_id: str,
        tenant_id: str,
        subject_id: str,
        scene: str,
        source_type: str,
        source_event_id: str,
        content: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        user_id = subject_id.split(":", 1)[-1]
        subject_type = subject_id.split(":", 1)[0] if ":" in subject_id else metadata.get("subject_type", "buyer")
        payload = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": scene,
            "source_type": source_type,
            "source_event_id": source_event_id,
            "content": content,
            "trace_id": trace_id,
            "metadata": {
                "subject_type": subject_type,
                "subject_id": user_id,
                "scope": "private",
                **metadata,
            },
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(f"{self.base_url}/v1/events/ingest", json=payload)
                if response.status_code in {404, 405}:
                    response = client.post(f"{self.base_url}/v1/memories/extract", json=payload)
                response.raise_for_status()
                body = response.json()
            return {"status": "succeeded", "mock": False, "payload": payload, "response": body}
        except Exception as exc:
            return {
                "status": "compensating",
                "mock": True,
                "fallback_used": True,
                "payload": payload,
                "response": {
                    "event_id": f"mock:{source_event_id}",
                    "atoms": [
                        {
                            "content": content,
                            "function": metadata.get("function", "experience"),
                            "layer": metadata.get("layer", "E"),
                            "confidence": metadata.get("confidence", 0.62),
                            "metadata": payload["metadata"],
                        }
                    ],
                    "nodes": [
                        {
                            "memory_id": f"mock:{source_event_id}",
                            "operation": "mock_pending_write",
                            "subject_type": subject_type,
                            "subject_id": user_id,
                            "scope": payload["metadata"].get("scope", "private"),
                            "layer": metadata.get("layer", "E"),
                            "function": metadata.get("function", "experience"),
                            "confidence": metadata.get("confidence", 0.62),
                            "trace_id": trace_id,
                            "content": content,
                        }
                    ],
                    "events": ["MemoryWriteCompensating"],
                    "trace_id": trace_id,
                },
                "error": str(exc),
            }

    def _mock_recall(self, *, trace_id: str, payload: dict[str, Any], error: str) -> MemoryRecallLog:
        items = [
            {
                "memory_id": "mem_pref_budget",
                "scope": "private",
                "layer": "O",
                "function": "preference",
                "content": "用户买生鲜预算通常控制在100元以内，优先同城配送。",
                "confidence": 0.74,
                "activation": 0.68,
                "score": 0.93,
                "why_recalled": "与生鲜预算和30分钟同城配送需求直接相关",
                "evidence_refs": ["ev_mock_budget_delivery"],
                "mock": True,
            },
            {
                "memory_id": "mem_pref_no_import",
                "scope": "private",
                "layer": "O",
                "function": "preference",
                "content": "用户预算敏感，历史反馈中不喜欢进口品牌。",
                "confidence": 0.67,
                "activation": 0.55,
                "score": 0.86,
                "why_recalled": "用于候选排序和进口商品规避",
                "evidence_refs": ["ev_mock_import_brand"],
                "mock": True,
            },
            {
                "memory_id": "mem_shared_city_delivery",
                "scope": "shared_city",
                "layer": "G",
                "function": "shared",
                "content": "东莞同城生鲜晚间订单优先选择库存充足且30分钟内可达商家。",
                "confidence": 0.7,
                "activation": 0.62,
                "score": 0.79,
                "why_recalled": "共享城市履约经验可辅助同城配送排序",
                "evidence_refs": ["ev_mock_city_fresh"],
                "mock": True,
            },
        ]
        return MemoryRecallLog(
            trace_id=trace_id,
            request=payload,
            status="mock_fallback",
            mode="deep",
            context_text="【买家偏好】预算100元以内，优先同城配送；不喜欢进口品牌。\n【共享经验】晚间生鲜优先30分钟内履约商家。",
            items=[self._normalize_item(item, mock=True) for item in items],
            groups={
                "working": [],
                "private": [self._normalize_item(item, mock=True) for item in items if item.get("scope") == "private"],
                "shared": [self._normalize_item(item, mock=True) for item in items if str(item.get("scope", "")).startswith("shared")],
                "governance": [],
            },
            priority_order=["current_input", "working", "private", "shared"],
            risk_notes=[],
            usage={"token_budget": 1200, "estimated_tokens": 188},
            fallback_used=True,
            mock=True,
            error=error,
        )

    def _normalize_groups(self, groups: dict[str, list[dict[str, Any]]], *, mock: bool) -> dict[str, list[dict[str, Any]]]:
        normalized: dict[str, list[dict[str, Any]]] = {}
        for name, items in groups.items():
            normalized[name] = [self._normalize_item(item, mock=mock) for item in items]
        return normalized

    def _normalize_item(self, item: dict[str, Any], *, mock: bool) -> dict[str, Any]:
        evidence = item.get("evidence", [])
        evidence_refs = item.get("evidence_refs")
        if not evidence_refs:
            evidence_refs = [ev.get("source_event_id", ev.get("atom_id", "evidence")) for ev in evidence if isinstance(ev, dict)]
        metadata = item.get("metadata", {})
        impact = self._memory_impact(item)
        evidence_details = item.get("evidence_details") or self._evidence_details(
            evidence=evidence,
            evidence_refs=evidence_refs,
            metadata=metadata,
        )
        return {
            "memory_id": item.get("memory_id") or item.get("node_id"),
            "subject_type": item.get("subject_type", "buyer"),
            "subject_id": item.get("subject_id", "001"),
            "scope": item.get("scope", item.get("source", ["private"])[0] if item.get("source") else "private"),
            "layer": item.get("layer", "O"),
            "function": item.get("function", "preference"),
            "content": item.get("content", ""),
            "status": item.get("status", "active"),
            "confidence": item.get("confidence", 0.5),
            "activation": item.get("activation", 0.5),
            "score": item.get("score", 0.5),
            "why_recalled": item.get("why_recalled") or item.get("reason") or "memory_platform recall result",
            "reason": item.get("reason") or item.get("why_recalled") or "memory_platform recall result",
            "evidence_refs": evidence_refs,
            "evidence": evidence,
            "risk_notes": item.get("risk_notes", []),
            "evidence_details": evidence_details,
            "impact": impact,
            "metadata": metadata,
            "mock": mock,
        }

    def _memory_impact(self, item: dict[str, Any]) -> dict[str, Any]:
        content = str(item.get("content", ""))
        function = str(item.get("function", ""))
        layer = str(item.get("layer", ""))
        scope = str(item.get("scope", ""))
        ranking = True
        filtering = "进口" in content and any(word in content for word in ("不喜欢", "不要", "避开", "拒绝", "少推荐", "不考虑"))
        copy = function in {"preference", "experience", "working", "after_sales_experience"} or scope == "working"
        risk = function in {"after_sales_experience", "merchant_profile", "fact"} and any(
            word in content for word in ("售后", "投诉", "退款", "过敏", "风险", "服务不好")
        )
        labels = []
        if ranking:
            labels.append("ranking")
        if filtering:
            labels.append("filtering")
        if copy:
            labels.append("copy")
        if risk:
            labels.append("risk")
        return {
            "ranking": ranking,
            "filtering": filtering,
            "copy": copy,
            "risk": risk,
            "labels": labels,
        }

    def _evidence_details(
        self,
        *,
        evidence: list[dict[str, Any]],
        evidence_refs: list[str],
        metadata: dict[str, Any],
    ) -> list[dict[str, Any]]:
        details: list[dict[str, Any]] = []
        for ev in evidence:
            if not isinstance(ev, dict):
                continue
            details.append(
                {
                    "ref": ev.get("source_event_id") or ev.get("atom_id") or "evidence",
                    "atom_id": ev.get("atom_id"),
                    "object_uri": ev.get("object_uri"),
                    "content_hash": ev.get("content_hash"),
                    "excerpt": ev.get("content_excerpt") or ev.get("content"),
                    "confidence": ev.get("confidence"),
                }
            )
        if details:
            return details

        object_refs = metadata.get("object_refs", {}) if isinstance(metadata.get("object_refs"), dict) else {}
        evidence_refs_meta = object_refs.get("evidence", [])
        if isinstance(evidence_refs_meta, dict):
            evidence_refs_meta = [evidence_refs_meta]
        for index, ref in enumerate(evidence_refs_meta):
            if not isinstance(ref, dict):
                continue
            details.append(
                {
                    "ref": evidence_refs[index] if index < len(evidence_refs) else "evidence",
                    "object_uri": ref.get("object_uri"),
                    "content_hash": ref.get("content_hash"),
                    "excerpt": ref.get("content_excerpt"),
                    "confidence": None,
                }
            )
        if details:
            return details

        if metadata.get("object_uri") or metadata.get("content_hash") or metadata.get("content_excerpt"):
            return [
                {
                    "ref": evidence_refs[0] if evidence_refs else "memory",
                    "object_uri": metadata.get("object_uri"),
                    "content_hash": metadata.get("content_hash"),
                    "excerpt": metadata.get("content_excerpt"),
                    "confidence": None,
                }
            ]
        return [{"ref": ref, "object_uri": None, "content_hash": None, "excerpt": None, "confidence": None} for ref in evidence_refs]

    def _feedback_default_content(self, *, trace: TraceRecord, feedback: FeedbackEvent, selected_sku_id: str | None) -> str:
        action = {
            "accepted": "接受",
            "rejected": "拒绝",
            "modified": "修改",
            "complaint": "投诉",
            "satisfied": "满意",
        }[feedback.feedback_type]
        sku_text = f" sku={selected_sku_id}" if selected_sku_id else ""
        return f"用户对推荐结果的反馈是：{action}{sku_text}。"
