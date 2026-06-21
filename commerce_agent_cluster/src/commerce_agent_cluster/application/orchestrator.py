from __future__ import annotations

from typing import Any

from commerce_agent_cluster.agents.after_sales_agent import AfterSalesAgent, candidate_to_order_metadata
from commerce_agent_cluster.agents.buyer_agent import BuyerAgent
from commerce_agent_cluster.agents.merchant_ops_agent import MerchantOpsAgent
from commerce_agent_cluster.agents.product_inventory_agent import ProductInventoryAgent
from commerce_agent_cluster.agents.strategy_agent import StrategyAgent
from commerce_agent_cluster.application.model_classifier import ModelClassifier
from commerce_agent_cluster.domain.models import (
    AgentCommand,
    AfterSalesRequest,
    AfterSalesResolution,
    AuditLog,
    DebugAnnotation,
    DebugAnnotationRequest,
    Decision,
    FeedbackEvent,
    FeedbackRequest,
    FulfillmentEvent,
    FulfillmentEventRequest,
    MerchantCampaignEffect,
    MerchantCampaignEffectRequest,
    MerchantCampaignPlan,
    MerchantCampaignPlanRequest,
    MerchantItemDraft,
    MerchantItemDraftRequest,
    OrderDraft,
    OrderDraftRequest,
    PlatformGovernanceDecision,
    PlatformGovernanceRequest,
    PredictionLog,
    ProductCandidate,
    RecommendationRequest,
    RecommendationResponse,
    ReplayRequest,
    ReplayResult,
    RefundSuggestionRequest,
    ReviewDecision,
    ReviewDecisionRequest,
    Step,
    StepRetryRequest,
    StepRetryResult,
    Task,
    ToolCallLog,
    TraceRecord,
    TrainingLabel,
    TrainingLabelRequest,
    new_id,
    utc_now,
)
from commerce_agent_cluster.infrastructure.memory_client import MemoryClient
from commerce_agent_cluster.infrastructure.rag_retriever import RagRetriever
from commerce_agent_cluster.infrastructure.business_repository import BusinessEntityNotFoundError, BusinessRepository
from commerce_agent_cluster.infrastructure.trace_repository import TraceRepository


class CommerceOrchestrator:
    def __init__(
        self,
        *,
        trace_repository: TraceRepository,
        classifier: ModelClassifier,
        buyer_agent: BuyerAgent,
        memory_client: MemoryClient,
        rag_retriever: RagRetriever,
        product_agent: ProductInventoryAgent,
        strategy_agent: StrategyAgent,
        business_repository: BusinessRepository | None = None,
        after_sales_agent: AfterSalesAgent | None = None,
        merchant_ops_agent: MerchantOpsAgent | None = None,
    ) -> None:
        self.trace_repository = trace_repository
        self.business_repository = business_repository or BusinessRepository()
        self.classifier = classifier
        self.buyer_agent = buyer_agent
        self.memory_client = memory_client
        self.rag_retriever = rag_retriever
        self.product_agent = product_agent
        self.strategy_agent = strategy_agent
        self.after_sales_agent = after_sales_agent or AfterSalesAgent()
        self.merchant_ops_agent = merchant_ops_agent or MerchantOpsAgent()

    def recommend(self, request: RecommendationRequest) -> RecommendationResponse:
        trace_id = request.trace_id or new_id("trace")
        classifier_seed = {"intent": "recommendation", "task_type": "recommendation", "risk_level": "normal"}
        task = Task(
            trace_id=trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.subject_id,
            task_type="recommendation",
            input={"text": request.text, "city": request.city},
        )
        trace = TraceRecord(trace_id=trace_id, task=task)
        self.trace_repository.save(trace)

        prediction_step = self._run_step(
            trace,
            step_type="model_prediction",
            owner_agent="model_classifier",
            input_payload={"text": request.text},
            fn=lambda step: self.classifier.classify(
                trace_id=trace_id,
                task_id=task.task_id,
                step_id=step.step_id,
                text=request.text,
            ),
        )
        prediction = prediction_step.result["prediction_log"]
        trace.predictions.append(prediction)
        task.task_type = prediction.prediction.get("task_type", classifier_seed["task_type"])
        task.risk_level = prediction.prediction.get("risk_level", classifier_seed["risk_level"])
        task.status = "planned"

        buyer_command = AgentCommand(
            trace_id=trace_id,
            task_id=task.task_id,
            target_agent="buyer_agent",
            command_type="parse_demand",
            priority=90,
            idempotency_key=f"{task.task_id}:buyer_parse:v1",
            payload={"text": request.text, "classifier_slots": prediction.prediction.get("slots", {})},
        )
        trace.agent_commands.append(buyer_command)
        buyer_step = self._run_step(
            trace,
            step_type="agent_call",
            owner_agent="buyer_agent",
            input_payload=buyer_command.model_dump(mode="json"),
            fn=lambda _step: self.buyer_agent.parse_demand(buyer_command),
        )
        buyer_result = buyer_step.result["agent_result"]
        trace.agent_results.append(buyer_result)
        demand = buyer_result.result["demand"]

        memory_step = self._run_step(
            trace,
            step_type="memory_recall",
            owner_agent="memory_agent",
            depends_on=[buyer_step.step_id],
            input_payload={"query": request.text, "demand": demand},
            fn=lambda _step: self.memory_client.recall(
                trace_id=trace_id,
                tenant_id=request.tenant_id,
                subject_id=request.subject_id,
                query=request.text,
                task_type=task.task_type,
                risk_level=task.risk_level,
                city=request.city,
            ),
        )
        memory_log = memory_step.result["memory_recall"]
        trace.memory.append(memory_log)
        trace.predictions.append(
            self._build_memory_prediction(
                trace=trace,
                step_id=memory_step.step_id,
                task_type=task.task_type,
                risk_level=task.risk_level,
                memory_log=memory_log,
            )
        )

        rag_step = self._run_step(
            trace,
            step_type="rag_search",
            owner_agent="commerce_rag",
            depends_on=[buyer_step.step_id],
            input_payload={"query": request.text, "demand": demand},
            fn=lambda _step: self.rag_retriever.search(trace_id=trace_id, query=request.text, demand=demand),
        )
        rag_log = rag_step.result["rag_search"]
        trace.rag.append(rag_log)
        task.status = "context_ready"

        product_command = AgentCommand(
            trace_id=trace_id,
            task_id=task.task_id,
            target_agent="product_inventory_agent",
            command_type="generate_candidates",
            priority=70,
            idempotency_key=f"{task.task_id}:candidate_search:v1",
            payload={"demand": demand, "memory": memory_log.model_dump(mode="json"), "rag": rag_log.model_dump(mode="json")},
        )
        trace.agent_commands.append(product_command)
        product_step = self._run_step(
            trace,
            step_type="tool_call",
            owner_agent="product_inventory_agent",
            depends_on=[memory_step.step_id, rag_step.step_id],
            input_payload=product_command.model_dump(mode="json"),
            fn=lambda _step: self.product_agent.generate_candidates(product_command),
        )
        product_result = product_step.result["agent_result"]
        trace.agent_results.append(product_result)
        for tool_call in product_step.result["tool_calls"]:
            self._record_tool_call(trace, tool_call, required_permission="commerce.catalog.read")

        strategy_command = AgentCommand(
            trace_id=trace_id,
            task_id=task.task_id,
            target_agent="strategy_agent",
            command_type="filter_risk",
            priority=80,
            idempotency_key=f"{task.task_id}:strategy_filter:v1",
            payload={"demand": demand, "candidates": product_result.result["candidates"], "memory": memory_log.model_dump(mode="json")},
        )
        trace.agent_commands.append(strategy_command)
        strategy_step = self._run_step(
            trace,
            step_type="agent_call",
            owner_agent="strategy_agent",
            depends_on=[product_step.step_id],
            input_payload=strategy_command.model_dump(mode="json"),
            fn=lambda _step: self.strategy_agent.filter_candidates(strategy_command),
        )
        strategy_result = strategy_step.result["agent_result"]
        trace.agent_results.append(strategy_result)

        decision = self._build_decision(
            trace=trace,
            demand=demand,
            candidates=[ProductCandidate(**item) for item in strategy_result.result["approved_candidates"]],
            rejected_ids=strategy_result.result["rejected_candidate_ids"],
            memory_fallback=memory_log.fallback_used,
            rag_mock=rag_log.mock,
        )
        trace.decisions.append(decision)
        trace.response = {
            "recommendations": strategy_result.result["approved_candidates"],
            "summary": decision.explanation,
        }
        task.status = "succeeded" if strategy_result.result["approved_candidates"] else "degraded"
        task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)

        return RecommendationResponse(
            trace_id=trace_id,
            task_id=task.task_id,
            status=task.status,
            recommendations=[ProductCandidate(**item) for item in strategy_result.result["approved_candidates"]],
            summary=decision.explanation,
            decision_id=decision.decision_id,
            fallback={"memory": memory_log.fallback_used, "rag": rag_log.fallback_used, "classifier": prediction.fallback_used},
        )

    def record_feedback(self, request: FeedbackRequest) -> FeedbackEvent:
        trace = self.trace_repository.get(request.trace_id)
        task = trace.task
        polarity = {
            "accepted": "positive",
            "satisfied": "positive",
            "rejected": "negative",
            "complaint": "negative",
            "modified": "mixed",
        }[request.feedback_type]
        event = FeedbackEvent(
            trace_id=trace.trace_id,
            task_id=task.task_id,
            tenant_id=task.tenant_id,
            subject_id=task.subject_id,
            feedback_type=request.feedback_type,
            polarity=polarity,
            magnitude=request.magnitude,
            content=request.content,
        )
        memory_result = self.memory_client.write_feedback(trace=trace, feedback=event, selected_sku_id=request.selected_sku_id)
        event.memory_write_status = memory_result["status"]
        event.memory_result = memory_result
        trace.feedback.append(event)
        task.status = "feedback_recorded"
        task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return event

    def create_order_draft(self, request: OrderDraftRequest) -> OrderDraft:
        trace = self.trace_repository.get(request.trace_id)
        idempotency_key = request.idempotency_key or f"{trace.task.task_id}:order_draft:{request.sku_id}:v1"
        existing = self.business_repository.get_order_by_idempotency(idempotency_key)
        if existing is not None:
            return existing

        candidate = self._find_candidate(trace, request.sku_id)
        order = OrderDraft(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            tenant_id=trace.task.tenant_id,
            subject_id=trace.task.subject_id,
            sku_id=candidate.sku_id,
            title=candidate.title,
            merchant_id=candidate.merchant_id,
            merchant_name=candidate.merchant_name,
            quantity=request.quantity,
            unit_price=candidate.price,
            total_price=round(candidate.price * request.quantity, 2),
            idempotency_key=idempotency_key,
            metadata=candidate_to_order_metadata(candidate),
        )
        tool = ToolCallLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            agent_id="order_fulfillment_agent",
            tool_name="mock_order.create_draft",
            idempotency_key=idempotency_key,
            payload={"sku_id": request.sku_id, "quantity": request.quantity},
            result=order.model_dump(mode="json"),
        )
        self._record_tool_call(trace, tool, required_permission="commerce.order_draft.write")
        step = self._business_step(
            trace,
            step_type="tool_call",
            owner_agent="order_fulfillment_agent",
            input_payload=tool.payload,
            result_payload={"order_draft": order.model_dump(mode="json"), "tool_call": tool.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_order(order)
        self._upsert_projection(trace.order_drafts, order, "order_id")
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return order

    def list_orders(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        snapshots = []
        for order in self.business_repository.list_orders(tenant_id=tenant_id):
            try:
                trace = self.trace_repository.get(order.trace_id)
            except Exception:
                continue
            snapshots.append(self._order_snapshot(trace, order))
        return sorted(snapshots, key=lambda item: item["updated_at"], reverse=True)

    def get_order(self, order_id: str) -> dict[str, Any]:
        trace, order = self._find_order_trace(order_id)
        return self._order_snapshot(trace, order)

    def suggest_refund(self, order_id: str, request: RefundSuggestionRequest) -> AfterSalesResolution:
        trace, order = self._find_order_trace(order_id)
        for ticket in self.business_repository.list_after_sales(order_id=order.order_id):
            if ticket.order_id == order.order_id and ticket.issue_type == "refund":
                return ticket
        resolution = self.resolve_after_sales(
            AfterSalesRequest(
                trace_id=trace.trace_id,
                order_id=order.order_id,
                issue_type="refund",
                content=request.content,
                requested_action=request.requested_action,
            )
        )
        trace = self.trace_repository.get(trace.trace_id)
        trace.audit_logs.append(
            AuditLog(
                trace_id=trace.trace_id,
                task_id=trace.task.task_id,
                actor_id=request.operator_id,
                action="refund_suggestion.created",
                target_type="order",
                target_id=order.order_id,
                risk_level=resolution.risk_level,
                payload=resolution.model_dump(mode="json"),
            )
        )
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return resolution

    def record_fulfillment(self, order_id: str, request: FulfillmentEventRequest) -> FulfillmentEvent:
        trace = self.trace_repository.get(request.trace_id)
        order = self._find_order(trace, order_id)
        order.fulfillment_status = request.status
        order.status = "fulfilled" if request.status == "fulfilled" else "failed"
        order.updated_at = utc_now()
        content = self._fulfillment_content(order, request)
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=order.tenant_id,
            subject_id=order.subject_id,
            scene="ecommerce",
            source_type="agent_result",
            source_event_id=f"order:{order.order_id}:fulfillment:{request.status}",
            content=content,
            metadata={
                "order_id": order.order_id,
                "sku_id": order.sku_id,
                "merchant_id": order.merchant_id,
                "category": "fresh_food",
                "function": "experience",
                "layer": "E",
            },
        )
        event = FulfillmentEvent(
            order_id=order.order_id,
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            status=request.status,
            delivered_minutes=request.delivered_minutes,
            note=request.note,
            memory_write_status=memory_result["status"],
            memory_result=memory_result,
        )
        tool = ToolCallLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            agent_id="order_fulfillment_agent",
            tool_name="mock_fulfillment.record_event",
            idempotency_key=f"{trace.task.task_id}:fulfillment:{order.order_id}:{request.status}",
            payload=request.model_dump(mode="json"),
            status="succeeded" if request.status == "fulfilled" else "degraded",
            result=event.model_dump(mode="json"),
        )
        self._record_tool_call(trace, tool, required_permission="commerce.fulfillment.write")
        step = self._business_step(
            trace,
            step_type="tool_call",
            owner_agent="order_fulfillment_agent",
            input_payload=tool.payload,
            result_payload={"fulfillment_event": event.model_dump(mode="json"), "tool_call": tool.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_order(order)
        self.business_repository.save_fulfillment_event(event)
        self._upsert_projection(trace.order_drafts, order, "order_id")
        self._upsert_projection(trace.fulfillment_events, event, "event_id")
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return event

    def resolve_after_sales(self, request: AfterSalesRequest) -> AfterSalesResolution:
        trace = self.trace_repository.get(request.trace_id)
        order = self._find_order(trace, request.order_id)
        evidence_refs = list(order.metadata.get("evidence_refs", []))
        evidence_refs.extend(event.event_id for event in self.business_repository.list_fulfillment_events(order_id=order.order_id))
        resolution = self.after_sales_agent.resolve(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            order=order,
            issue_type=request.issue_type,
            content=request.content,
            evidence_refs=sorted(set(evidence_refs)),
        )
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=order.tenant_id,
            subject_id=order.subject_id,
            scene="ecommerce",
            source_type="feedback",
            source_event_id=f"after_sales:{resolution.ticket_id}",
            content=f"售后诉求：{request.content or request.issue_type}。处理建议：{resolution.recommendation}",
            metadata={
                "order_id": order.order_id,
                "ticket_id": resolution.ticket_id,
                "issue_type": request.issue_type,
                "function": "after_sales_experience",
                "layer": "E",
            },
        )
        resolution.memory_write_status = memory_result["status"]
        resolution.memory_result = memory_result
        order.status = "after_sales"
        order.updated_at = utc_now()
        step = self._business_step(
            trace,
            step_type="agent_call",
            owner_agent="after_sales_agent",
            input_payload=request.model_dump(mode="json"),
            result_payload={"after_sales": resolution.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_order(order)
        self.business_repository.save_after_sales(resolution)
        self._upsert_projection(trace.order_drafts, order, "order_id")
        self._upsert_projection(trace.after_sales, resolution, "ticket_id")
        trace.audit_logs.append(
            AuditLog(
                trace_id=trace.trace_id,
                task_id=trace.task.task_id,
                actor_id="after_sales_agent",
                action="after_sales.resolved",
                target_type="after_sales",
                target_id=resolution.ticket_id,
                risk_level=resolution.risk_level,
                payload=resolution.model_dump(mode="json"),
            )
        )
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return resolution

    def create_merchant_item_draft(self, request: MerchantItemDraftRequest) -> MerchantItemDraft:
        trace_id = request.trace_id or new_id("trace")
        task = Task(
            trace_id=trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.merchant_id,
            task_type="merchant_ops",
            input={"content": request.content},
        )
        trace = TraceRecord(trace_id=trace_id, task=task)
        draft = self.merchant_ops_agent.create_item_draft(
            trace_id=trace_id,
            task_id=task.task_id,
            tenant_id=request.tenant_id,
            merchant_id=request.merchant_id,
            content=request.content,
        )
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.merchant_id,
            scene="ecommerce",
            source_type="agent_result",
            source_event_id=f"merchant_draft:{draft.draft_id}",
            content=f"商家商品草稿：{draft.title}。卖点：{'；'.join(draft.selling_points)}",
            metadata={
                "subject_type": "merchant",
                "scope": "private",
                "merchant_id": request.merchant_id,
                "draft_id": draft.draft_id,
                "function": "strategy",
                "layer": "E",
            },
        )
        draft.memory_write_status = memory_result["status"]
        draft.memory_result = memory_result
        step = self._business_step(
            trace,
            step_type="agent_call",
            owner_agent="merchant_ops_agent",
            input_payload=request.model_dump(mode="json"),
            result_payload={"merchant_draft": draft.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_merchant_item_draft(draft)
        self._upsert_projection(trace.merchant_drafts, draft, "draft_id")
        trace.response = {"merchant_draft": draft.model_dump(mode="json"), "summary": "已生成商家商品/服务草稿并写入商家记忆。"}
        task.status = "succeeded"
        task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return draft

    def create_merchant_campaign_plan(self, request: MerchantCampaignPlanRequest) -> MerchantCampaignPlan:
        trace_id = request.trace_id or new_id("trace")
        idempotency_key = request.idempotency_key or f"{trace_id}:merchant_campaign:{request.merchant_id}:v1"
        existing = self.business_repository.get_merchant_campaign_by_idempotency(idempotency_key)
        if existing is not None:
            return existing
        task = Task(
            trace_id=trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.merchant_id,
            task_type="merchant_ops",
            input={"content": request.content, "goal": request.goal},
        )
        trace = TraceRecord(trace_id=trace_id, task=task)
        plan = self.merchant_ops_agent.create_campaign_plan(
            trace_id=trace_id,
            task_id=task.task_id,
            tenant_id=request.tenant_id,
            merchant_id=request.merchant_id,
            content=request.content,
            goal=request.goal,
            idempotency_key=idempotency_key,
        )
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.merchant_id,
            scene="ecommerce",
            source_type="agent_result",
            source_event_id=f"merchant_campaign:{plan.campaign_id}:plan",
            content=f"商家活动建议：{plan.title}。目标：{plan.goal}。客群：{plan.audience}。权益：{plan.offer}。",
            metadata={
                "subject_type": "merchant",
                "scope": "private",
                "merchant_id": request.merchant_id,
                "campaign_id": plan.campaign_id,
                "function": "strategy",
                "layer": "E",
            },
        )
        plan.memory_write_status = memory_result["status"]
        plan.memory_result = memory_result
        step = self._business_step(
            trace,
            step_type="agent_call",
            owner_agent="merchant_ops_agent",
            input_payload=request.model_dump(mode="json"),
            result_payload={"merchant_campaign": plan.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_merchant_campaign(plan)
        self._upsert_projection(trace.merchant_campaigns, plan, "campaign_id")
        trace.response = {"merchant_campaign": plan.model_dump(mode="json"), "summary": "已生成商家活动建议并写入商家策略记忆。"}
        audit = AuditLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            actor_id="system:orchestrator",
            action="merchant_campaign.plan_created",
            target_type="merchant_campaign",
            target_id=plan.campaign_id,
            payload={"idempotency_key": idempotency_key, "goal": plan.goal, "channels": plan.channels},
        )
        trace.audit_logs.append(audit)
        task.status = "succeeded"
        task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return plan

    def record_merchant_campaign_effect(self, campaign_id: str, request: MerchantCampaignEffectRequest) -> MerchantCampaignEffect:
        trace = self.trace_repository.get(request.trace_id)
        try:
            plan = self.business_repository.get_merchant_campaign(campaign_id)
        except BusinessEntityNotFoundError:
            raise ValueError(f"campaign {campaign_id} not found in trace {request.trace_id}")
        idempotency_key = request.idempotency_key or f"{trace.task.task_id}:merchant_campaign_effect:{campaign_id}:v1"
        existing = self.business_repository.get_merchant_campaign_effect_by_idempotency(idempotency_key)
        if existing is not None:
            return existing

        conversion_rate = round(request.conversions / request.impressions, 4) if request.impressions else 0.0
        roi = round((request.revenue - request.cost) / request.cost, 4) if request.cost else 0.0
        status = "needs_review" if conversion_rate < 0.02 or roi < 0 else "recorded"
        recommendation = (
            "活动效果较弱，建议复盘客群、权益和履约承诺。"
            if status == "needs_review"
            else "活动效果可继续沉淀为商家运营策略经验。"
        )
        effect = MerchantCampaignEffect(
            campaign_id=campaign_id,
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            tenant_id=plan.tenant_id,
            merchant_id=plan.merchant_id,
            impressions=request.impressions,
            conversions=request.conversions,
            revenue=request.revenue,
            cost=request.cost,
            conversion_rate=conversion_rate,
            roi=roi,
            recommendation=recommendation,
            status=status,  # type: ignore[arg-type]
            idempotency_key=idempotency_key,
        )
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=plan.tenant_id,
            subject_id=plan.merchant_id,
            scene="ecommerce",
            source_type="agent_result",
            source_event_id=f"merchant_campaign:{campaign_id}:effect",
            content=(
                f"商家活动效果复盘：{plan.title}，曝光{request.impressions}，转化{request.conversions}，"
                f"转化率{conversion_rate:.2%}，ROI {roi:.2f}。{request.feedback} {recommendation}"
            ),
            metadata={
                "subject_type": "merchant",
                "scope": "private",
                "merchant_id": plan.merchant_id,
                "campaign_id": campaign_id,
                "function": "strategy",
                "layer": "E",
                "conversion_rate": conversion_rate,
                "roi": roi,
            },
        )
        effect.memory_write_status = memory_result["status"]
        effect.memory_result = memory_result
        plan.status = "completed"
        plan.updated_at = utc_now()

        tool = ToolCallLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            agent_id="merchant_ops_agent",
            tool_name="mock_merchant.record_campaign_effect",
            idempotency_key=idempotency_key,
            payload=request.model_dump(mode="json"),
            risk_level="p2" if status == "needs_review" else "normal",
            approval_required=status == "needs_review",
            status="degraded" if status == "needs_review" else "succeeded",
            result=effect.model_dump(mode="json"),
        )
        self._record_tool_call(trace, tool, required_permission="commerce.merchant_ops.write")
        step = self._business_step(
            trace,
            step_type="tool_call",
            owner_agent="merchant_ops_agent",
            input_payload=tool.payload,
            result_payload={"merchant_campaign_effect": effect.model_dump(mode="json"), "tool_call": tool.model_dump(mode="json")},
        )
        trace.steps.append(step)
        self.business_repository.save_merchant_campaign(plan)
        self.business_repository.save_merchant_campaign_effect(effect)
        self._upsert_projection(trace.merchant_campaigns, plan, "campaign_id")
        self._upsert_projection(trace.merchant_campaign_effects, effect, "effect_id")
        trace.response = {**trace.response, "merchant_campaign_effect": effect.model_dump(mode="json"), "summary": recommendation}
        trace.updated_at = utc_now()
        trace.task.updated_at = trace.updated_at
        self.trace_repository.save(trace)
        return effect

    def create_platform_governance_decision(self, request: PlatformGovernanceRequest) -> PlatformGovernanceDecision:
        trace_id = request.trace_id or new_id("trace")
        task = Task(
            trace_id=trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.operator_id,
            task_type="platform_governance",
            risk_level=request.risk_level,
            input=request.model_dump(mode="json"),
        )
        approval_required = request.risk_level in {"p1", "p0"} or request.governance_type in {"content_compliance", "transaction_risk"}
        action_items = self._platform_action_items(request)
        decision = PlatformGovernanceDecision(
            trace_id=trace_id,
            task_id=task.task_id,
            tenant_id=request.tenant_id,
            operator_id=request.operator_id,
            governance_type=request.governance_type,
            target_scope=request.target_scope,
            target_ref=request.target_ref,
            proposal=request.proposal,
            action_items=action_items,
            evidence_refs=request.evidence_refs or ["ops:manual_signal", f"scope:{request.target_scope}:{request.target_ref}"],
            risk_level=request.risk_level,
            approval_required=approval_required,
            status="waiting_review" if approval_required else "proposed",
        )
        trace = TraceRecord(trace_id=trace_id, task=task)
        memory_result = self.memory_client.extract_event(
            trace_id=trace.trace_id,
            tenant_id=request.tenant_id,
            subject_id=f"shared:{request.target_ref}",
            scene="ecommerce",
            source_type="strategy.decision_made",
            source_event_id=f"platform_governance:{decision.governance_id}",
            content=f"平台治理策略候选：{request.proposal}。执行项：{'；'.join(action_items)}",
            metadata={
                "subject_type": "shared",
                "subject_id": request.target_ref,
                "scope": "shared_candidate",
                "published_scope": request.target_scope,
                "governance_type": request.governance_type,
                "target_ref": request.target_ref,
                "function": "shared_candidate",
                "memory_status": "candidate",
                "review_status": "pending",
                "layer": "G",
            },
        )
        decision.memory_write_status = memory_result["status"]
        decision.memory_result = memory_result
        self.business_repository.save_platform_governance(decision)
        self._upsert_projection(trace.platform_governance, decision, "governance_id")
        step = self._business_step(
            trace,
            step_type="agent_call",
            owner_agent="platform_governance_agent",
            input_payload=request.model_dump(mode="json"),
            result_payload={"platform_governance": decision.model_dump(mode="json")},
        )
        trace.steps.append(step)
        audit = AuditLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            actor_id=request.operator_id,
            action="platform_governance.proposed",
            target_type="platform_governance",
            target_id=decision.governance_id,
            risk_level=request.risk_level,
            payload={
                "governance_type": request.governance_type,
                "target_scope": request.target_scope,
                "target_ref": request.target_ref,
                "approval_required": approval_required,
                "shared_candidate_write": decision.memory_write_status,
            },
        )
        trace.audit_logs.append(audit)
        trace.response = {
            "platform_governance": decision.model_dump(mode="json"),
            "summary": "平台治理策略已生成，并作为共享记忆候选进入治理链路。",
        }
        task.status = "waiting_approval" if approval_required else "succeeded"
        task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return decision

    def replay_task(self, task_id: str, request: ReplayRequest) -> ReplayResult:
        trace = self.trace_repository.find_by_task_id(task_id)
        replayable = [
            step.step_id
            for step in trace.steps
            if step.step_type not in {"payment", "refund"} and step.status in {"failed", "degraded", "succeeded"}
        ]
        if request.step_id and request.step_id not in replayable:
            raise ValueError(f"step {request.step_id} is not replayable")
        return ReplayResult(
            trace_id=trace.trace_id,
            task_id=task_id,
            dry_run=request.dry_run,
            replayable_steps=replayable,
            selected_step_id=request.step_id,
            status="dry_run_ready" if request.dry_run else "queued",
            message="Replay plan generated. Non-dry-run execution is queued for a future worker.",
        )

    def retry_step(self, task_id: str, step_id: str, request: StepRetryRequest) -> StepRetryResult:
        trace = self.trace_repository.find_by_task_id(task_id)
        step = next((item for item in trace.steps if item.step_id == step_id), None)
        if step is None:
            raise ValueError(f"step {step_id} not found")

        retryable = step.status in {"failed", "degraded"} and step.step_type not in {"payment", "refund"}
        idempotency_key = self._step_idempotency_key(step)
        if not retryable:
            raise ValueError(f"step {step_id} is not retryable")

        if request.dry_run:
            return StepRetryResult(
                trace_id=trace.trace_id,
                task_id=task_id,
                step_id=step.step_id,
                dry_run=True,
                retryable=True,
                retry_count=step.retry_count,
                idempotency_key=idempotency_key,
                status="dry_run_ready",
                message="Retry plan generated. No trace state was changed.",
            )

        step.retry_count += 1
        step.status = "retrying"
        step.result = {
            **step.result,
            "retry": {
                "status": "queued",
                "operator_id": request.operator_id,
                "queued_at": utc_now().isoformat(),
                "idempotency_key": idempotency_key,
                "previous_error_code": step.error_code,
            },
        }
        trace.task.status = "retrying"
        trace.task.updated_at = utc_now()
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return StepRetryResult(
            trace_id=trace.trace_id,
            task_id=task_id,
            step_id=step.step_id,
            dry_run=False,
            retryable=True,
            retry_count=step.retry_count,
            idempotency_key=idempotency_key,
            status="queued",
            message="Retry queued for a future worker. The failed payload and error remain in trace detail.",
        )

    def list_reviews(self, include_resolved: bool = False) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for trace in self.trace_repository.list(limit=500):
            for ticket in trace.after_sales:
                if not (ticket.approval_required or ticket.status == "waiting_review"):
                    continue
                latest = self._latest_review(trace, "after_sales", ticket.ticket_id)
                status = latest.status if latest else "pending"
                if status != "pending" and not include_resolved:
                    continue
                items.append(
                    {
                        "review_key": f"after_sales:{ticket.ticket_id}",
                        "trace_id": trace.trace_id,
                        "task_id": trace.task.task_id,
                        "subject_id": trace.task.subject_id,
                        "target_type": "after_sales",
                        "target_id": ticket.ticket_id,
                        "risk_level": ticket.risk_level,
                        "status": status,
                        "approval_required": ticket.approval_required,
                        "summary": ticket.recommendation,
                        "evidence_refs": ticket.evidence_refs,
                        "created_at": ticket.created_at,
                        "latest_decision": latest.model_dump(mode="json") if latest else None,
                    }
                )

            for annotation in trace.annotations:
                if annotation.label != "needs_review":
                    continue
                latest = self._latest_review(trace, "annotation", annotation.annotation_id)
                status = latest.status if latest else "pending"
                if status != "pending" and not include_resolved:
                    continue
                items.append(
                    {
                        "review_key": f"annotation:{annotation.annotation_id}",
                        "trace_id": trace.trace_id,
                        "task_id": trace.task.task_id,
                        "subject_id": trace.task.subject_id,
                        "target_type": "annotation",
                        "target_id": annotation.annotation_id,
                        "risk_level": trace.task.risk_level,
                        "status": status,
                        "approval_required": False,
                        "summary": annotation.comment or f"{annotation.target_type}:{annotation.target_id}",
                        "evidence_refs": [annotation.target_id],
                        "created_at": annotation.created_at,
                        "latest_decision": latest.model_dump(mode="json") if latest else None,
                    }
                )

            for item in trace.platform_governance:
                if not (item.approval_required or item.status == "waiting_review"):
                    continue
                latest = self._latest_review(trace, "platform_governance", item.governance_id)
                status = latest.status if latest else "pending"
                if status != "pending" and not include_resolved:
                    continue
                items.append(
                    {
                        "review_key": f"platform_governance:{item.governance_id}",
                        "trace_id": trace.trace_id,
                        "task_id": trace.task.task_id,
                        "subject_id": item.operator_id,
                        "target_type": "platform_governance",
                        "target_id": item.governance_id,
                        "risk_level": item.risk_level,
                        "status": status,
                        "approval_required": item.approval_required,
                        "summary": item.proposal,
                        "evidence_refs": item.evidence_refs,
                        "created_at": item.created_at,
                        "latest_decision": latest.model_dump(mode="json") if latest else None,
                    }
                )

        return sorted(items, key=lambda item: str(item["created_at"]), reverse=True)

    def resolve_review(self, target_type: str, target_id: str, request: ReviewDecisionRequest) -> ReviewDecision:
        trace, target = self._find_review_target(target_type, target_id)
        status = {"approve": "approved", "reject": "rejected", "escalate": "escalated"}[request.action]
        decision = ReviewDecision(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            target_type=target_type,  # type: ignore[arg-type]
            target_id=target_id,
            action=request.action,
            status=status,  # type: ignore[arg-type]
            comment=request.comment,
            operator_id=request.operator_id,
        )
        trace.review_decisions.append(decision)

        if isinstance(target, AfterSalesResolution):
            if request.action == "approve":
                target.status = "auto_resolved"
                target.approval_required = False
            elif request.action == "reject":
                target.status = "rejected"
                target.approval_required = False
            else:
                target.status = "waiting_review"
                target.approval_required = True
        elif isinstance(target, PlatformGovernanceDecision):
            if request.action == "approve":
                target.status = "approved"
                target.approval_required = False
                trace.task.status = "succeeded"
            elif request.action == "reject":
                target.status = "rejected"
                target.approval_required = False
                trace.task.status = "failed"
            else:
                target.status = "waiting_review"
                target.approval_required = True
                trace.task.status = "waiting_approval"

        if isinstance(target, AfterSalesResolution):
            self.business_repository.save_after_sales(target)
            self._upsert_projection(trace.after_sales, target, "ticket_id")
        elif isinstance(target, PlatformGovernanceDecision):
            self.business_repository.save_platform_governance(target)
            self._upsert_projection(trace.platform_governance, target, "governance_id")

        audit = AuditLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            actor_id=request.operator_id,
            action=f"review.{request.action}",
            target_type=target_type,
            target_id=target_id,
            risk_level=target.risk_level if isinstance(target, (AfterSalesResolution, PlatformGovernanceDecision)) else trace.task.risk_level,
            payload={
                "review_id": decision.review_id,
                "status": decision.status,
                "comment": request.comment,
            },
        )
        trace.audit_logs.append(audit)
        trace.updated_at = utc_now()
        trace.task.updated_at = utc_now()
        self.trace_repository.save(trace)
        return decision

    def _platform_action_items(self, request: PlatformGovernanceRequest) -> list[str]:
        if request.governance_type == "content_compliance":
            return ["标记疑似违规内容", "保留证据快照", "进入人工复核队列"]
        if request.governance_type == "transaction_risk":
            return ["冻结自动化高风险动作", "核对订单和履约证据", "转交风控复核"]
        if request.governance_type == "city_operation":
            return ["记录城市运营策略候选", "观察履约和转化指标", "复盘后决定是否发布共享记忆"]
        if request.governance_type == "agent_policy":
            return ["记录 Agent 协作策略", "关联失败/成功 trace", "进入共享候选审核"]
        return ["记录品类扶持策略候选", "跟踪推荐转化和售后指标", "进入共享候选审核"]

    def _latest_review(self, trace: TraceRecord, target_type: str, target_id: str) -> ReviewDecision | None:
        matches = [
            decision
            for decision in trace.review_decisions
            if decision.target_type == target_type and decision.target_id == target_id
        ]
        return matches[-1] if matches else None

    def _find_review_target(self, target_type: str, target_id: str) -> tuple[TraceRecord, Any]:
        if target_type == "after_sales":
            try:
                ticket = self.business_repository.get_after_sales(target_id)
                return self.trace_repository.get(ticket.trace_id), ticket
            except BusinessEntityNotFoundError:
                pass
        if target_type == "platform_governance":
            try:
                decision = self.business_repository.get_platform_governance(target_id)
                return self.trace_repository.get(decision.trace_id), decision
            except BusinessEntityNotFoundError:
                pass
        for trace in self.trace_repository.list(limit=500):
            if target_type == "after_sales":
                for ticket in trace.after_sales:
                    if ticket.ticket_id == target_id:
                        return trace, ticket
            elif target_type == "annotation":
                for annotation in trace.annotations:
                    if annotation.annotation_id == target_id:
                        return trace, annotation
            elif target_type == "platform_governance":
                for item in trace.platform_governance:
                    if item.governance_id == target_id:
                        return trace, item
            elif target_type == "trace" and trace.trace_id == target_id:
                return trace, trace
        raise ValueError(f"review target {target_type}:{target_id} not found")

    def _find_trace_by_sample_id(self, sample_id: str) -> TraceRecord:
        for trace in self.trace_repository.list(limit=500):
            if any(sample["sample_id"] == sample_id for sample in trace.training_samples()):
                return trace
        raise ValueError(f"training sample {sample_id} not found")

    def _record_tool_call(self, trace: TraceRecord, tool: ToolCallLog, *, required_permission: str) -> ToolCallLog:
        approval_required = tool.approval_required or tool.risk_level in {"p1", "p0"}
        allowed = tool.risk_level != "p0"
        permission = {
            "actor_id": "system:orchestrator",
            "required_permission": required_permission,
            "allowed": allowed,
            "approval_required": approval_required,
            "reason": "allowed_by_mvp_policy" if allowed else "p0_tool_call_requires_manual_resolution",
        }
        tool.permission = permission
        if not allowed:
            tool.status = "failed"
            tool.error_code = "TOOL_PERMISSION_DENIED"
            tool.result = {**tool.result, "error": "tool permission denied by risk policy"}

        action = "tool_call.permission_denied"
        if allowed and tool.status == "degraded":
            action = "tool_call.degraded"
        elif allowed:
            action = "tool_call.succeeded"
        audit = AuditLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            actor_id=permission["actor_id"],
            action=action,
            target_type="tool_call",
            target_id=tool.tool_call_id,
            risk_level=tool.risk_level,
            payload={
                "tool_name": tool.tool_name,
                "idempotency_key": tool.idempotency_key,
                "timeout_ms": tool.timeout_ms,
                "permission": permission,
                "status": tool.status,
                "error_code": tool.error_code,
            },
        )
        trace.audit_logs.append(audit)
        tool.audit_log_id = audit.audit_id
        trace.tools.append(tool)
        return tool

    def _step_idempotency_key(self, step: Step) -> str | None:
        value = step.input.get("idempotency_key")
        return str(value) if value else None

    def add_annotation(self, trace_id: str, request: DebugAnnotationRequest) -> DebugAnnotation:
        trace = self.trace_repository.get(trace_id)
        annotation = DebugAnnotation(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            target_type=request.target_type,
            target_id=request.target_id,
            label=request.label,
            comment=request.comment,
            created_by=request.created_by,
        )
        trace.annotations.append(annotation)
        trace.updated_at = utc_now()
        self.trace_repository.save(trace)
        return annotation

    def label_training_sample(self, sample_id: str, request: TrainingLabelRequest) -> TrainingLabel:
        trace = self._find_trace_by_sample_id(sample_id)
        label = TrainingLabel(
            sample_id=sample_id,
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            label_type=request.label_type,
            value=request.value,
            source=request.source,
            confidence=request.confidence,
            reviewer_id=request.reviewer_id,
            comment=request.comment,
        )
        trace.training_labels.append(label)
        trace.audit_logs.append(
            AuditLog(
                trace_id=trace.trace_id,
                task_id=trace.task.task_id,
                actor_id=request.reviewer_id,
                action="training_label.created",
                target_type="training_sample",
                target_id=sample_id,
                risk_level=trace.task.risk_level,
                payload=label.model_dump(mode="json"),
            )
        )
        trace.updated_at = utc_now()
        trace.task.updated_at = utc_now()
        self.trace_repository.save(trace)
        return label

    def agent_health(self) -> list[dict[str, Any]]:
        stats: dict[str, dict[str, Any]] = {}
        for step in self.trace_repository.list_step_rows(limit=1000):
            owner = step["owner_agent"]
            row = stats.setdefault(
                owner,
                {
                    "agent_id": owner,
                    "step_count": 0,
                    "succeeded": 0,
                    "failed": 0,
                    "degraded": 0,
                    "latencies_ms": [],
                    "recent_errors": [],
                },
            )
            row["step_count"] += 1
            if step["status"] == "succeeded":
                row["succeeded"] += 1
            elif step["status"] == "failed":
                row["failed"] += 1
                row["recent_errors"].append(
                    {"trace_id": step["trace_id"], "step_id": step["step_id"], "error_code": step["error_code"]}
                )
            elif step["status"] == "degraded":
                row["degraded"] += 1
            if step.get("latency_ms") is not None:
                row["latencies_ms"].append(step["latency_ms"])

        health = []
        for row in stats.values():
            latencies = row.pop("latencies_ms")
            count = row["step_count"] or 1
            row["success_rate"] = round(row["succeeded"] / count, 4)
            row["avg_latency_ms"] = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
            row["recent_errors"] = row["recent_errors"][-5:]
            row["status"] = "healthy" if row["failed"] == 0 else "degraded"
            health.append(row)
        return sorted(health, key=lambda item: item["agent_id"])

    def _run_step(
        self,
        trace: TraceRecord,
        *,
        step_type: str,
        owner_agent: str,
        input_payload: dict[str, Any],
        fn,
        depends_on: list[str] | None = None,
    ) -> Step:
        step = Step(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_type=step_type,
            owner_agent=owner_agent,
            depends_on=depends_on or [],
            status="running",
            started_at=utc_now(),
            input=input_payload,
        )
        trace.steps.append(step)
        try:
            output = fn(step)
            key = {
                "model_prediction": "prediction_log",
                "memory_recall": "memory_recall",
                "rag_search": "rag_search",
                "tool_call": "agent_result",
                "agent_call": "agent_result",
            }.get(step_type, "result")
            if step_type == "tool_call" and isinstance(output, tuple):
                step.result = {"agent_result": output[0], "tool_calls": output[1]}
            else:
                step.result = {key: output}
            step.status = "succeeded"
        except Exception as exc:  # pragma: no cover - defensive trace guard
            step.status = "failed"
            step.error_code = exc.__class__.__name__.upper()
            step.result = {"error": str(exc)}
            trace.task.status = "degraded"
        finally:
            step.ended_at = utc_now()
            trace.updated_at = step.ended_at
        return step

    def _build_decision(
        self,
        *,
        trace: TraceRecord,
        demand: dict[str, Any],
        candidates: list[ProductCandidate],
        rejected_ids: list[str],
        memory_fallback: bool,
        rag_mock: bool,
    ) -> Decision:
        selected_ids = [candidate.sku_id for candidate in candidates[:3]]
        fallback_reasons = []
        if memory_fallback:
            fallback_reasons.append("memory_agent unavailable, used mock buyer memory")
        if rag_mock:
            fallback_reasons.append("RAG is rule/mock table for MVP")

        evidence_refs = []
        memory_ref_count = 0
        for memory in trace.memory:
            for item in memory.items:
                refs = item.get("evidence_refs", [])
                memory_ref_count += len(refs)
                evidence_refs.extend(refs)
        rag_ref_count = 0
        for rag in trace.rag:
            chunks = [chunk.chunk_id for chunk in rag.chunks]
            rag_ref_count += len(chunks)
            evidence_refs.extend(chunks)

        if candidates:
            selected_titles = "、".join(candidate.title for candidate in candidates[:3])
            budget_max = demand.get("budget_max", 100)
            delivery_max = demand.get("delivery_minutes_max", 30)
            avoid_imported = "，并应用进口品牌规避" if demand.get("avoid_imported") else ""
            explanation = (
                f"选出{len(selected_ids)}个候选（{selected_titles}），均满足预算≤{budget_max}元、"
                f"配送≤{delivery_max}分钟、库存和基础合规约束{avoid_imported}；"
                f"本次引用{memory_ref_count}条记忆证据和{rag_ref_count}条RAG规则。"
            )
            if fallback_reasons:
                explanation = f"{explanation} 降级说明：{'；'.join(fallback_reasons)}。"
        else:
            explanation = (
                f"没有候选同时满足预算≤{demand.get('budget_max', 100)}元、"
                f"配送≤{demand.get('delivery_minutes_max', 30)}分钟、库存和基础合规约束；"
                f"已拒绝{len(rejected_ids)}个候选。"
            )

        return Decision(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            strategy="current_input_first_then_memory_and_rules",
            selected_candidate_ids=selected_ids,
            rejected_candidate_ids=rejected_ids,
            evidence_refs=sorted(set(evidence_refs)),
            conflicts=[],
            fallback_reasons=fallback_reasons,
            explanation=explanation,
        )

    def _find_candidate(self, trace: TraceRecord, sku_id: str) -> ProductCandidate:
        for raw in trace.response.get("recommendations", []):
            candidate = ProductCandidate(**raw)
            if candidate.sku_id == sku_id:
                return candidate
        raise ValueError(f"sku_id {sku_id} was not found in trace recommendations")

    def _find_order(self, trace: TraceRecord, order_id: str) -> OrderDraft:
        try:
            order = self.business_repository.get_order(order_id)
            if order.trace_id == trace.trace_id:
                return order
        except BusinessEntityNotFoundError:
            pass
        for order in trace.order_drafts:
            if order.order_id == order_id:
                return order
        raise ValueError(f"order_id {order_id} was not found in trace {trace.trace_id}")

    def _find_order_trace(self, order_id: str) -> tuple[TraceRecord, OrderDraft]:
        try:
            order = self.business_repository.get_order(order_id)
            return self.trace_repository.get(order.trace_id), order
        except BusinessEntityNotFoundError:
            pass
        for trace in self.trace_repository.list(limit=500):
            for order in trace.order_drafts:
                if order.order_id == order_id:
                    return trace, order
        raise ValueError(f"order_id {order_id} was not found")

    def _order_snapshot(self, trace: TraceRecord, order: OrderDraft) -> dict[str, Any]:
        fulfillment_events = self.business_repository.list_fulfillment_events(order_id=order.order_id)
        if not fulfillment_events:
            fulfillment_events = [event for event in trace.fulfillment_events if event.order_id == order.order_id]
        after_sales = self.business_repository.list_after_sales(order_id=order.order_id)
        if not after_sales:
            after_sales = [ticket for ticket in trace.after_sales if ticket.order_id == order.order_id]
        refund_eligible = order.fulfillment_status in {"not_started", "failed", "delayed"}
        if order.fulfillment_status == "not_started":
            refund_reason = "订单尚未履约，可建议按未履约退款规则处理。"
        elif order.fulfillment_status in {"failed", "delayed"}:
            refund_reason = "履约异常，可建议退款或补偿并进入售后证据链。"
        else:
            refund_reason = "订单已履约，退款建议需要客服复核。"
        return {
            "order": order.model_dump(mode="json"),
            "trace_id": trace.trace_id,
            "task_id": trace.task.task_id,
            "tenant_id": trace.task.tenant_id,
            "subject_id": trace.task.subject_id,
            "fulfillment_events": [event.model_dump(mode="json") for event in fulfillment_events],
            "after_sales": [ticket.model_dump(mode="json") for ticket in after_sales],
            "refund_eligible": refund_eligible,
            "refund_reason": refund_reason,
            "evidence_refs": sorted(
                set(
                    [
                        *[str(ref) for ref in order.metadata.get("evidence_refs", [])],
                        *[event.event_id for event in fulfillment_events],
                        *[ticket.ticket_id for ticket in after_sales],
                    ]
                )
            ),
            "updated_at": order.updated_at.isoformat(),
        }

    def _upsert_projection(self, items: list[Any], item: Any, id_field: str) -> None:
        item_id = getattr(item, id_field)
        for index, existing in enumerate(items):
            if getattr(existing, id_field) == item_id:
                items[index] = item
                return
        items.append(item)

    def _business_step(
        self,
        trace: TraceRecord,
        *,
        step_type: str,
        owner_agent: str,
        input_payload: dict[str, Any],
        result_payload: dict[str, Any],
    ) -> Step:
        now = utc_now()
        return Step(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_type=step_type,
            owner_agent=owner_agent,
            status="succeeded",
            started_at=now,
            ended_at=now,
            input=input_payload,
            result=result_payload,
        )

    def _fulfillment_content(self, order: OrderDraft, request: FulfillmentEventRequest) -> str:
        if request.status == "fulfilled":
            minutes = f"{request.delivered_minutes}分钟内" if request.delivered_minutes is not None else ""
            return f"用户购买的{order.title}已由{order.merchant_name}{minutes}送达，履约成功。{request.note}"
        if request.status == "delayed":
            return f"用户购买的{order.title}履约延迟，商家为{order.merchant_name}。{request.note}"
        return f"用户购买的{order.title}履约失败，商家为{order.merchant_name}。{request.note}"

    def _build_memory_prediction(
        self,
        *,
        trace: TraceRecord,
        step_id: str,
        task_type: str,
        risk_level: str,
        memory_log,
    ) -> PredictionLog:
        memory_units = [
            {
                "memory_id": item.get("memory_id"),
                "function": item.get("function"),
                "layer": item.get("layer"),
                "scope": item.get("scope"),
                "confidence": item.get("confidence"),
                "impact": item.get("impact", {}),
            }
            for item in memory_log.items
        ]
        return PredictionLog(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_id=step_id,
            model_version="memory-context-rule-baseline-v1",
            model_family="memory_classifier",
            input_summary=memory_log.request.get("query", "")[:160],
            prediction={
                "intent": task_type,
                "risk_level": risk_level,
                "memory": memory_units,
                "status": memory_log.status,
                "mode": memory_log.mode,
                "priority_order": memory_log.priority_order,
            },
            confidence=0.86 if memory_log.items else 0.5,
            fallback_used=memory_log.fallback_used,
            decision_impact=["intent", "risk_level", "memory_function", "memory_layer", "memory_scope"],
        )
