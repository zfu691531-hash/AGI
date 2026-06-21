from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


TaskStatus = Literal[
    "received",
    "planned",
    "context_ready",
    "running",
    "retrying",
    "waiting_approval",
    "succeeded",
    "failed",
    "degraded",
    "feedback_recorded",
]
StepStatus = Literal["pending", "running", "succeeded", "failed", "retrying", "degraded"]
RiskLevel = Literal["normal", "p2", "p1", "p0"]
OrderStatus = Literal["draft", "confirmed", "fulfilled", "failed", "cancelled", "after_sales"]
FulfillmentStatus = Literal["not_started", "fulfilled", "failed", "delayed"]
AfterSalesStatus = Literal["auto_resolved", "waiting_review", "rejected"]


class RecommendationRequest(BaseModel):
    text: str
    tenant_id: str = "demo"
    subject_id: str = "buyer:001"
    city: str = "dongguan"
    trace_id: str | None = None


class ProductCandidate(BaseModel):
    sku_id: str
    title: str
    merchant_id: str
    merchant_name: str
    price: float
    delivery_minutes: int
    stock: int
    tags: list[str] = Field(default_factory=list)
    origin: str = "local"
    score: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class RecommendationResponse(BaseModel):
    trace_id: str
    task_id: str
    status: TaskStatus
    recommendations: list[ProductCandidate]
    summary: str
    decision_id: str
    fallback: dict[str, bool] = Field(default_factory=dict)


class IntentClassifyRequest(BaseModel):
    trace_id: str = Field(default_factory=lambda: new_id("trace"))
    tenant_id: str = "demo"
    subject_id: str = "buyer:001"
    text: str
    context: dict[str, Any] = Field(default_factory=dict)


class MemoryClassifyRequest(BaseModel):
    trace_id: str = Field(default_factory=lambda: new_id("trace"))
    tenant_id: str = "demo"
    source_event_id: str = Field(default_factory=lambda: new_id("evt"))
    content: str
    context: dict[str, Any] = Field(default_factory=dict)


class RerankCandidate(BaseModel):
    candidate_id: str
    type: str
    text: str


class RerankRequest(BaseModel):
    trace_id: str = Field(default_factory=lambda: new_id("trace"))
    tenant_id: str = "demo"
    query: str
    candidates: list[RerankCandidate]
    context: dict[str, Any] = Field(default_factory=dict)


class PredictionResponse(BaseModel):
    model_version: str
    prediction: dict[str, Any]
    confidence: float
    fallback_used: bool
    prediction_id: str
    trace_id: str
    task_id: str
    step_id: str | None = None
    persisted: bool = True


class RerankResponse(BaseModel):
    model_version: str
    results: list[dict[str, Any]]
    confidence: float
    fallback_used: bool
    prediction_id: str
    trace_id: str
    task_id: str
    step_id: str | None = None
    persisted: bool = True


class Task(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("task"))
    trace_id: str
    tenant_id: str
    subject_id: str
    task_type: str
    status: TaskStatus = "received"
    risk_level: RiskLevel = "normal"
    input: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Step(BaseModel):
    step_id: str = Field(default_factory=lambda: new_id("step"))
    trace_id: str
    task_id: str
    step_type: str
    owner_agent: str
    status: StepStatus = "pending"
    depends_on: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    input: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    retry_count: int = 0
    error_code: str | None = None


class AgentCommand(BaseModel):
    command_id: str = Field(default_factory=lambda: new_id("cmd"))
    trace_id: str
    task_id: str
    target_agent: str
    command_type: str
    priority: int = 50
    deadline_ms: int = 2000
    idempotency_key: str
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel):
    command_id: str
    trace_id: str
    agent_id: str
    status: StepStatus = "succeeded"
    confidence: float = 0.8
    result: dict[str, Any] = Field(default_factory=dict)
    feedback_candidates: list[dict[str, Any]] = Field(default_factory=list)


class BuyerDemand(BaseModel):
    category: str = "unknown"
    budget_max: float = 100
    delivery_minutes_max: int = 30
    delivery_window: str = "asap"
    avoid_imported: bool = False


class DemandParseOutput(BaseModel):
    intent: str = "recommendation"
    demand: BuyerDemand
    missing_slots: list[str] = Field(default_factory=list)
    memory_needs: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    confidence_basis: dict[str, Any] = Field(default_factory=dict)


class CandidateRejection(BaseModel):
    sku_id: str
    reasons: list[str] = Field(default_factory=list)


class CandidateFilterOutput(BaseModel):
    approved_candidates: list[dict[str, Any]] = Field(default_factory=list)
    rejected: list[CandidateRejection] = Field(default_factory=list)
    rejected_candidate_ids: list[str] = Field(default_factory=list)
    approval_required: bool = False
    risk_notes: list[str] = Field(default_factory=list)
    confidence_basis: dict[str, Any] = Field(default_factory=dict)


class CandidateGenerationOutput(BaseModel):
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    avoid_imported_applied: bool = False
    confidence_basis: dict[str, Any] = Field(default_factory=dict)


class PredictionLog(BaseModel):
    prediction_id: str = Field(default_factory=lambda: new_id("pred"))
    trace_id: str
    task_id: str
    step_id: str | None = None
    model_version: str
    model_family: str = "classifier"
    input_summary: str
    prediction: dict[str, Any]
    confidence: float
    fallback_used: bool
    decision_impact: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class MemoryRecallLog(BaseModel):
    trace_id: str
    request: dict[str, Any]
    status: str = "mock"
    mode: str = "mock"
    context_text: str = ""
    items: list[dict[str, Any]] = Field(default_factory=list)
    groups: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    priority_order: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    fallback_used: bool = True
    mock: bool = True
    error: str | None = None


class RagChunk(BaseModel):
    chunk_id: str
    doc_id: str
    kb_id: str = "commerce_rules"
    title: str
    section: str
    content: str
    source: str
    version: str
    score: float
    tags: list[str] = Field(default_factory=list)
    mock: bool = True


class RagSearchLog(BaseModel):
    trace_id: str
    query: str
    chunks: list[RagChunk]
    fallback_used: bool = False
    mock: bool = True


class ToolCallLog(BaseModel):
    tool_call_id: str = Field(default_factory=lambda: new_id("tool"))
    trace_id: str
    task_id: str
    agent_id: str
    tool_name: str
    idempotency_key: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timeout_ms: int = 1000
    risk_level: RiskLevel = "normal"
    approval_required: bool = False
    status: StepStatus = "succeeded"
    result: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    permission: dict[str, Any] = Field(default_factory=dict)
    audit_log_id: str | None = None
    started_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime = Field(default_factory=utc_now)


class Decision(BaseModel):
    decision_id: str = Field(default_factory=lambda: new_id("decision"))
    trace_id: str
    task_id: str
    strategy: str
    selected_candidate_ids: list[str]
    rejected_candidate_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    fallback_reasons: list[str] = Field(default_factory=list)
    explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class FeedbackEvent(BaseModel):
    feedback_id: str = Field(default_factory=lambda: new_id("feedback"))
    trace_id: str
    task_id: str
    tenant_id: str
    subject_id: str
    feedback_type: Literal["accepted", "rejected", "modified", "complaint", "satisfied"]
    polarity: Literal["positive", "negative", "mixed", "neutral"]
    magnitude: float = Field(default=0.5, ge=0.0, le=1.0)
    content: str = ""
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class FeedbackRequest(BaseModel):
    trace_id: str
    feedback_type: Literal["accepted", "rejected", "modified", "complaint", "satisfied"]
    content: str = ""
    magnitude: float = Field(default=0.8, ge=0.0, le=1.0)
    selected_sku_id: str | None = None


class OrderDraftRequest(BaseModel):
    trace_id: str
    sku_id: str
    quantity: int = Field(default=1, ge=1, le=99)
    idempotency_key: str | None = None


class OrderDraft(BaseModel):
    order_id: str = Field(default_factory=lambda: new_id("order"))
    trace_id: str
    task_id: str
    tenant_id: str
    subject_id: str
    sku_id: str
    title: str
    merchant_id: str
    merchant_name: str
    quantity: int = 1
    unit_price: float
    total_price: float
    status: OrderStatus = "draft"
    fulfillment_status: FulfillmentStatus = "not_started"
    idempotency_key: str
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class FulfillmentEventRequest(BaseModel):
    trace_id: str
    status: Literal["fulfilled", "failed", "delayed"]
    delivered_minutes: int | None = Field(default=None, ge=0)
    note: str = ""


class FulfillmentEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: new_id("fulfillment"))
    order_id: str
    trace_id: str
    task_id: str
    status: FulfillmentStatus
    delivered_minutes: int | None = None
    note: str = ""
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class AfterSalesRequest(BaseModel):
    trace_id: str
    order_id: str
    issue_type: Literal["refund", "complaint", "compensation", "exchange"] = "refund"
    content: str = ""
    requested_action: str | None = None


class RefundSuggestionRequest(BaseModel):
    content: str = "用户申请未履约退款。"
    requested_action: str | None = "refund"
    operator_id: str = "operator:after-sales"


class AfterSalesResolution(BaseModel):
    ticket_id: str = Field(default_factory=lambda: new_id("ticket"))
    trace_id: str
    task_id: str
    order_id: str
    issue_type: str
    status: AfterSalesStatus
    recommendation: str
    approval_required: bool = False
    risk_level: RiskLevel = "normal"
    evidence_refs: list[str] = Field(default_factory=list)
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class MerchantItemDraftRequest(BaseModel):
    content: str
    tenant_id: str = "demo"
    merchant_id: str = "merchant:demo"
    trace_id: str | None = None


class MerchantItemDraft(BaseModel):
    draft_id: str = Field(default_factory=lambda: new_id("merchant_draft"))
    trace_id: str
    task_id: str
    tenant_id: str
    merchant_id: str
    title: str
    selling_points: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    status: Literal["draft", "accepted", "modified"] = "draft"
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class MerchantCampaignPlanRequest(BaseModel):
    content: str
    goal: str = "提升晚间生鲜转化"
    tenant_id: str = "demo"
    merchant_id: str = "merchant:demo"
    trace_id: str | None = None
    idempotency_key: str | None = None


class MerchantCampaignPlan(BaseModel):
    campaign_id: str = Field(default_factory=lambda: new_id("campaign"))
    trace_id: str
    task_id: str
    tenant_id: str
    merchant_id: str
    title: str
    goal: str
    audience: str
    offer: str
    channels: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    status: Literal["draft", "accepted", "completed"] = "draft"
    idempotency_key: str
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class MerchantCampaignEffectRequest(BaseModel):
    trace_id: str
    impressions: int = Field(default=0, ge=0)
    conversions: int = Field(default=0, ge=0)
    revenue: float = Field(default=0.0, ge=0.0)
    cost: float = Field(default=0.0, ge=0.0)
    feedback: str = ""
    idempotency_key: str | None = None


class MerchantCampaignEffect(BaseModel):
    effect_id: str = Field(default_factory=lambda: new_id("campaign_effect"))
    campaign_id: str
    trace_id: str
    task_id: str
    tenant_id: str
    merchant_id: str
    impressions: int
    conversions: int
    revenue: float
    cost: float
    conversion_rate: float
    roi: float
    recommendation: str
    status: Literal["recorded", "needs_review"] = "recorded"
    idempotency_key: str
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class PlatformGovernanceRequest(BaseModel):
    tenant_id: str = "demo"
    operator_id: str = "operator:platform"
    governance_type: Literal["content_compliance", "transaction_risk", "city_operation", "category_support", "agent_policy"] = "category_support"
    target_scope: str = "shared_category"
    target_ref: str = "fresh_food"
    proposal: str
    evidence_refs: list[str] = Field(default_factory=list)
    risk_level: RiskLevel = "p2"
    trace_id: str | None = None


class PlatformGovernanceDecision(BaseModel):
    governance_id: str = Field(default_factory=lambda: new_id("platform_governance"))
    trace_id: str
    task_id: str
    tenant_id: str
    operator_id: str
    governance_type: str
    target_scope: str
    target_ref: str
    proposal: str
    action_items: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    risk_level: RiskLevel = "normal"
    approval_required: bool = False
    status: Literal["proposed", "waiting_review", "approved", "rejected"] = "proposed"
    memory_write_status: Literal["pending", "succeeded", "failed", "compensating"] = "pending"
    memory_result: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=utc_now)


class ReplayRequest(BaseModel):
    dry_run: bool = True
    step_id: str | None = None


class ReplayResult(BaseModel):
    trace_id: str
    task_id: str
    dry_run: bool
    replayable_steps: list[str]
    selected_step_id: str | None = None
    status: str = "ready"
    message: str


class StepRetryRequest(BaseModel):
    dry_run: bool = True
    operator_id: str = "operator:debug"


class StepRetryResult(BaseModel):
    trace_id: str
    task_id: str
    step_id: str
    dry_run: bool
    retryable: bool
    retry_count: int
    idempotency_key: str | None = None
    status: str
    message: str


class DebugAnnotationRequest(BaseModel):
    target_type: Literal["memory", "rag_chunk", "prediction", "step", "decision", "tool", "feedback"]
    target_id: str
    label: Literal["bad_case", "mis_recall", "stale_chunk", "low_quality", "wrong_prediction", "needs_review"]
    comment: str = ""
    created_by: str = "operator:debug"


class DebugAnnotation(BaseModel):
    annotation_id: str = Field(default_factory=lambda: new_id("anno"))
    trace_id: str
    task_id: str
    target_type: str
    target_id: str
    label: str
    comment: str = ""
    created_by: str = "operator:debug"
    created_at: datetime = Field(default_factory=utc_now)


class TrainingLabelRequest(BaseModel):
    label_type: Literal["intent", "risk", "memory_classification", "quality", "preference", "correction"]
    value: dict[str, Any] = Field(default_factory=dict)
    source: Literal["human", "rule", "feedback", "review"] = "human"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    reviewer_id: str = "operator:labeler"
    comment: str = ""


class TrainingLabel(BaseModel):
    label_id: str = Field(default_factory=lambda: new_id("label"))
    sample_id: str
    trace_id: str
    task_id: str
    label_type: str
    value: dict[str, Any] = Field(default_factory=dict)
    source: str = "human"
    confidence: float = 1.0
    reviewer_id: str = "operator:labeler"
    comment: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class ReviewDecisionRequest(BaseModel):
    action: Literal["approve", "reject", "escalate"]
    comment: str = ""
    operator_id: str = "operator:reviewer"


class ReviewDecision(BaseModel):
    review_id: str = Field(default_factory=lambda: new_id("review"))
    trace_id: str
    task_id: str
    target_type: Literal["after_sales", "annotation", "trace", "platform_governance"]
    target_id: str
    action: Literal["approve", "reject", "escalate"]
    status: Literal["approved", "rejected", "escalated"]
    comment: str = ""
    operator_id: str = "operator:reviewer"
    created_at: datetime = Field(default_factory=utc_now)


class AuditLog(BaseModel):
    audit_id: str = Field(default_factory=lambda: new_id("audit"))
    trace_id: str
    task_id: str
    actor_id: str
    action: str
    target_type: str
    target_id: str
    risk_level: RiskLevel = "normal"
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class TraceRecord(BaseModel):
    trace_id: str
    task: Task
    steps: list[Step] = Field(default_factory=list)
    predictions: list[PredictionLog] = Field(default_factory=list)
    memory: list[MemoryRecallLog] = Field(default_factory=list)
    rag: list[RagSearchLog] = Field(default_factory=list)
    tools: list[ToolCallLog] = Field(default_factory=list)
    agent_commands: list[AgentCommand] = Field(default_factory=list)
    agent_results: list[AgentResult] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    feedback: list[FeedbackEvent] = Field(default_factory=list)
    order_drafts: list[OrderDraft] = Field(default_factory=list)
    fulfillment_events: list[FulfillmentEvent] = Field(default_factory=list)
    after_sales: list[AfterSalesResolution] = Field(default_factory=list)
    merchant_drafts: list[MerchantItemDraft] = Field(default_factory=list)
    merchant_campaigns: list[MerchantCampaignPlan] = Field(default_factory=list)
    merchant_campaign_effects: list[MerchantCampaignEffect] = Field(default_factory=list)
    platform_governance: list[PlatformGovernanceDecision] = Field(default_factory=list)
    annotations: list[DebugAnnotation] = Field(default_factory=list)
    training_labels: list[TrainingLabel] = Field(default_factory=list)
    review_decisions: list[ReviewDecision] = Field(default_factory=list)
    audit_logs: list[AuditLog] = Field(default_factory=list)
    response: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def summary(self) -> dict[str, Any]:
        ended = self.updated_at
        latency_ms = int((ended - self.created_at).total_seconds() * 1000)
        failed_steps = [step.step_id for step in self.steps if step.status == "failed"]
        agent_ids = sorted(
            {
                *[step.owner_agent for step in self.steps if step.owner_agent],
                *[result.agent_id for result in self.agent_results if result.agent_id],
                *[tool.agent_id for tool in self.tools if tool.agent_id],
            }
        )
        return {
            "trace_id": self.trace_id,
            "task_id": self.task.task_id,
            "tenant_id": self.task.tenant_id,
            "subject_id": self.task.subject_id,
            "task_type": self.task.task_type,
            "status": self.task.status,
            "risk_level": self.task.risk_level,
            "latency_ms": latency_ms,
            "failed_steps": failed_steps,
            "agent_ids": agent_ids,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def detail(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data["observability"] = {
            "sections": [
                {
                    "id": "memory_recall",
                    "title": "Memory Recall",
                    "items": [self._memory_panel(memory) for memory in self.memory],
                },
                {
                    "id": "rag",
                    "title": "RAG",
                    "items": [rag.model_dump(mode="json") for rag in self.rag],
                },
                {
                    "id": "tool",
                    "title": "Tool",
                    "items": [tool.model_dump(mode="json") for tool in self.tools],
                },
                {
                    "id": "decision",
                    "title": "Decision",
                    "items": [decision.model_dump(mode="json") for decision in self.decisions],
                },
                {
                    "id": "feedback",
                    "title": "Feedback",
                    "items": [feedback.model_dump(mode="json") for feedback in self.feedback],
                },
                {
                    "id": "orders",
                    "title": "Order / Fulfillment",
                    "items": {
                        "order_drafts": [order.model_dump(mode="json") for order in self.order_drafts],
                        "fulfillment_events": [event.model_dump(mode="json") for event in self.fulfillment_events],
                    },
                },
                {
                    "id": "after_sales",
                    "title": "After Sales",
                    "items": [item.model_dump(mode="json") for item in self.after_sales],
                },
                {
                    "id": "merchant",
                    "title": "Merchant Ops",
                    "items": {
                        "drafts": [item.model_dump(mode="json") for item in self.merchant_drafts],
                        "campaigns": [item.model_dump(mode="json") for item in self.merchant_campaigns],
                        "campaign_effects": [item.model_dump(mode="json") for item in self.merchant_campaign_effects],
                    },
                },
                {
                    "id": "platform_governance",
                    "title": "Platform Governance",
                    "items": [item.model_dump(mode="json") for item in self.platform_governance],
                },
                {
                    "id": "annotations",
                    "title": "Debug Annotations",
                    "items": [item.model_dump(mode="json") for item in self.annotations],
                },
                {
                    "id": "human_review",
                    "title": "Human Review",
                    "items": [item.model_dump(mode="json") for item in self.review_decisions],
                },
                {
                    "id": "audit",
                    "title": "Audit Log",
                    "items": [item.model_dump(mode="json") for item in self.audit_logs],
                },
            ],
            "memory_recall": [self._memory_panel(memory) for memory in self.memory],
            "rag": [rag.model_dump(mode="json") for rag in self.rag],
            "tools": [tool.model_dump(mode="json") for tool in self.tools],
            "decisions": [decision.model_dump(mode="json") for decision in self.decisions],
            "feedback": [feedback.model_dump(mode="json") for feedback in self.feedback],
            "orders": [order.model_dump(mode="json") for order in self.order_drafts],
            "fulfillment": [event.model_dump(mode="json") for event in self.fulfillment_events],
            "after_sales": [item.model_dump(mode="json") for item in self.after_sales],
            "merchant_drafts": [item.model_dump(mode="json") for item in self.merchant_drafts],
            "merchant_campaigns": [item.model_dump(mode="json") for item in self.merchant_campaigns],
            "merchant_campaign_effects": [item.model_dump(mode="json") for item in self.merchant_campaign_effects],
            "platform_governance": [item.model_dump(mode="json") for item in self.platform_governance],
            "annotations": [item.model_dump(mode="json") for item in self.annotations],
            "training_labels": [item.model_dump(mode="json") for item in self.training_labels],
            "review_decisions": [item.model_dump(mode="json") for item in self.review_decisions],
            "audit_logs": [item.model_dump(mode="json") for item in self.audit_logs],
        }
        return data

    def training_samples(self) -> list[dict[str, Any]]:
        memory_items = [item for memory in self.memory for item in memory.items]
        selected_ids = self.decisions[-1].selected_candidate_ids if self.decisions else []
        feedback = self.feedback[-1].model_dump(mode="json") if self.feedback else None
        sample_id = f"sample_{self.trace_id}"
        context_refs = [
            *[str(item.get("memory_id")) for item in memory_items if item.get("memory_id")],
            *[chunk.chunk_id for rag in self.rag for chunk in rag.chunks],
            *[tool.tool_call_id for tool in self.tools],
            *[prediction.prediction_id for prediction in self.predictions],
        ]
        return [
            {
                "sample_id": sample_id,
                "dataset_version_id": "trace-derived-mvp",
                "trace_id": self.trace_id,
                "task_id": self.task.task_id,
                "step_id": self.steps[0].step_id if self.steps else None,
                "tenant_id": self.task.tenant_id,
                "subject_id": self.task.subject_id,
                "source_type": "trace.record",
                "source_ref": f"trace:{self.trace_id}",
                "task_family": self._training_task_family(),
                "sample_type": self._training_task_family(),
                "input": self.task.input,
                "context_refs": context_refs,
                "split": self._training_split(),
                "label": {
                    "selected_candidate_ids": selected_ids,
                    "feedback_type": feedback["feedback_type"] if feedback else None,
                    "feedback_polarity": feedback["polarity"] if feedback else None,
                    "memory_write_status": feedback["memory_write_status"] if feedback else None,
                },
                "features": {
                    "intent": self.task.task_type,
                    "risk_level": self.task.risk_level,
                    "memory": [
                        {
                            "memory_id": item.get("memory_id"),
                            "function": item.get("function"),
                            "layer": item.get("layer"),
                            "scope": item.get("scope"),
                            "confidence": item.get("confidence"),
                            "impact": item.get("impact", {}),
                        }
                        for item in memory_items
                    ],
                    "rag_chunk_ids": [chunk.chunk_id for rag in self.rag for chunk in rag.chunks],
                    "prediction_ids": [prediction.prediction_id for prediction in self.predictions],
                    "order_ids": [order.order_id for order in self.order_drafts],
                    "fulfillment_statuses": [event.status for event in self.fulfillment_events],
                    "after_sales_ticket_ids": [ticket.ticket_id for ticket in self.after_sales],
                    "merchant_campaign_ids": [campaign.campaign_id for campaign in self.merchant_campaigns],
                    "merchant_campaign_effect_ids": [effect.effect_id for effect in self.merchant_campaign_effects],
                    "platform_governance_ids": [item.governance_id for item in self.platform_governance],
                    "annotation_labels": [annotation.label for annotation in self.annotations],
                    "training_label_ids": [label.label_id for label in self.training_labels if label.sample_id == sample_id],
                    "review_decision_ids": [review.review_id for review in self.review_decisions],
                    "audit_log_ids": [audit.audit_id for audit in self.audit_logs],
                },
                "targets": {
                    "decision": self.decisions[-1].model_dump(mode="json") if self.decisions else None,
                    "feedback": feedback,
                    "orders": [order.model_dump(mode="json") for order in self.order_drafts],
                    "fulfillment": [event.model_dump(mode="json") for event in self.fulfillment_events],
                    "after_sales": [ticket.model_dump(mode="json") for ticket in self.after_sales],
                    "merchant_campaigns": [campaign.model_dump(mode="json") for campaign in self.merchant_campaigns],
                    "merchant_campaign_effects": [effect.model_dump(mode="json") for effect in self.merchant_campaign_effects],
                    "platform_governance": [item.model_dump(mode="json") for item in self.platform_governance],
                    "annotations": [annotation.model_dump(mode="json") for annotation in self.annotations],
                    "training_labels": [
                        label.model_dump(mode="json") for label in self.training_labels if label.sample_id == sample_id
                    ],
                    "review_decisions": [review.model_dump(mode="json") for review in self.review_decisions],
                    "audit_logs": [audit.model_dump(mode="json") for audit in self.audit_logs],
                },
                "labels": [label.model_dump(mode="json") for label in self.training_labels if label.sample_id == sample_id],
                "model_versions": sorted({prediction.model_version for prediction in self.predictions}),
                "created_at": self.created_at.isoformat(),
                "metadata": {
                    "tenant_id": self.task.tenant_id,
                    "scene": "ecommerce",
                    "desensitized": True,
                    "risk_level": self.task.risk_level,
                    "task_type": self.task.task_type,
                },
            }
        ]

    def _training_task_family(self) -> str:
        if self.task.task_type == "model_prediction":
            return "model_prediction"
        if self.task.task_type == "platform_governance":
            return "platform_governance"
        if self.task.task_type == "merchant_ops":
            return "merchant_ops"
        if self.after_sales:
            return "after_sales_resolution"
        return "recommendation_decision"

    def _training_split(self) -> str:
        try:
            bucket = int(self.trace_id[-2:], 16) % 10 if len(self.trace_id) >= 2 else 0
        except ValueError:
            bucket = sum(ord(char) for char in self.trace_id) % 10
        if bucket < 8:
            return "train"
        if bucket == 8:
            return "validation"
        return "test"

    def _memory_panel(self, memory: MemoryRecallLog) -> dict[str, Any]:
        return {
            "trace_id": memory.trace_id,
            "status": memory.status,
            "mode": memory.mode,
            "fallback_used": memory.fallback_used,
            "mock": memory.mock,
            "context_text": memory.context_text,
            "items": memory.items,
            "groups": memory.groups,
            "priority_order": memory.priority_order,
            "risk_notes": memory.risk_notes,
            "usage": memory.usage,
        }
