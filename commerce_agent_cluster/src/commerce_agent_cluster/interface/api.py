from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from commerce_agent_cluster.agents.buyer_agent import BuyerAgent
from commerce_agent_cluster.agents.product_inventory_agent import ProductInventoryAgent
from commerce_agent_cluster.agents.strategy_agent import StrategyAgent
from commerce_agent_cluster.application.model_classifier import ModelClassifier
from commerce_agent_cluster.application.orchestrator import CommerceOrchestrator
from commerce_agent_cluster.domain.models import (
    AfterSalesRequest,
    DebugAnnotationRequest,
    FeedbackRequest,
    FulfillmentEventRequest,
    IntentClassifyRequest,
    MerchantCampaignEffectRequest,
    MerchantCampaignPlanRequest,
    MerchantItemDraftRequest,
    MemoryClassifyRequest,
    OrderDraftRequest,
    PlatformGovernanceRequest,
    PredictionResponse,
    RecommendationRequest,
    RecommendationResponse,
    ReplayRequest,
    RefundSuggestionRequest,
    ReviewDecisionRequest,
    RerankRequest,
    RerankResponse,
    StepRetryRequest,
    Step,
    Task,
    TraceRecord,
    TrainingLabelRequest,
    utc_now,
)
from commerce_agent_cluster.infrastructure.catalog_repository import CatalogRepository
from commerce_agent_cluster.infrastructure.memory_client import MemoryClient
from commerce_agent_cluster.infrastructure.rag_retriever import RagRetriever
from commerce_agent_cluster.infrastructure.business_repository import BusinessRepository
from commerce_agent_cluster.infrastructure.trace_repository import TraceNotFoundError, TraceRepository


@dataclass
class AppContainer:
    trace_repository: TraceRepository
    business_repository: BusinessRepository
    orchestrator: CommerceOrchestrator


def create_app(trace_store_path: str | None = None) -> FastAPI:
    trace_repository = TraceRepository(trace_store_path)
    business_repository = BusinessRepository(os.getenv("COMMERCE_BUSINESS_STORE_PATH") or trace_repository.path)
    catalog_repository = CatalogRepository()
    orchestrator = CommerceOrchestrator(
        trace_repository=trace_repository,
        business_repository=business_repository,
        classifier=ModelClassifier(),
        buyer_agent=BuyerAgent(),
        memory_client=MemoryClient(),
        rag_retriever=RagRetriever(),
        product_agent=ProductInventoryAgent(catalog_repository),
        strategy_agent=StrategyAgent(),
    )
    container = AppContainer(
        trace_repository=trace_repository,
        business_repository=business_repository,
        orchestrator=orchestrator,
    )

    app = FastAPI(
        title="Commerce Agent Cluster",
        version="0.1.0",
        description="Traceable MVP for an e-commerce multi-agent recommendation flow.",
    )
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    role_permissions = {
        "admin": {"*"},
        "operator": {
            "commerce.order_draft.write",
            "commerce.fulfillment.write",
            "commerce.refund_suggestion.write",
            "commerce.after_sales.write",
            "commerce.feedback.write",
            "commerce.merchant_ops.write",
            "commerce.platform_governance.write",
            "debug.annotation.write",
            "review.resolve",
            "training.label.write",
            "task.replay.write",
            "task.retry.write",
        },
        "reviewer": {"review.resolve", "commerce.refund_suggestion.write", "commerce.after_sales.write", "training.label.write"},
        "analyst": {"debug.annotation.write", "training.label.write"},
        "viewer": set(),
    }

    def operator_context(request: Request) -> dict[str, Any]:
        role = request.headers.get("x-operator-role", "admin")
        permissions = role_permissions.get(role, set())
        return {
            "operator_id": request.headers.get("x-operator-id", f"operator:{role}"),
            "role": role,
            "tenant_id": request.headers.get("x-tenant-id", "demo"),
            "permissions": sorted(permissions),
        }

    def require_permission(request: Request, required_permission: str, *, tenant_id: str | None = None) -> dict[str, Any]:
        context = operator_context(request)
        permissions = set(context["permissions"])
        allowed = "*" in permissions or required_permission in permissions
        tenant_allowed = tenant_id is None or context["tenant_id"] in {tenant_id, "*"}
        if not (allowed and tenant_allowed):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "PERMISSION_DENIED",
                    "required_permission": required_permission,
                    "operator": context,
                    "tenant_id": tenant_id,
                },
            )
        return context

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "commerce_agent_cluster"}

    @app.get("/v1/auth/context")
    def get_auth_context(request: Request):
        return operator_context(request)

    def begin_prediction_trace(
        *,
        trace_id: str,
        tenant_id: str,
        subject_id: str,
        task_type: str,
        input_payload: dict,
    ) -> tuple[TraceRecord, Step, bool]:
        try:
            trace = container.trace_repository.get(trace_id)
            created = False
        except TraceNotFoundError:
            task = Task(
                trace_id=trace_id,
                tenant_id=tenant_id,
                subject_id=subject_id,
                task_type=task_type,
                status="running",
                input=input_payload,
            )
            trace = TraceRecord(trace_id=trace_id, task=task)
            created = True
        step = Step(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_type="model_prediction",
            owner_agent="model_classifier",
            status="running",
            started_at=utc_now(),
            input=input_payload,
        )
        trace.steps.append(step)
        return trace, step, created

    def persist_prediction_trace(trace: TraceRecord, step: Step, prediction, *, created: bool) -> None:
        ended_at = utc_now()
        step.status = "succeeded"
        step.ended_at = ended_at
        step.result = {"prediction_log": prediction}
        trace.predictions.append(prediction)
        risk_level = prediction.prediction.get("risk_level")
        if risk_level in {"normal", "p2", "p1", "p0"}:
            trace.task.risk_level = risk_level
        if created:
            trace.task.status = "succeeded"
        trace.task.updated_at = ended_at
        trace.updated_at = ended_at
        container.trace_repository.save(trace)

    def prediction_response(prediction, *, trace: TraceRecord) -> PredictionResponse:
        return PredictionResponse(
            model_version=prediction.model_version,
            prediction=prediction.prediction,
            confidence=prediction.confidence,
            fallback_used=prediction.fallback_used,
            prediction_id=prediction.prediction_id,
            trace_id=prediction.trace_id,
            task_id=trace.task.task_id,
            step_id=prediction.step_id,
            persisted=True,
        )

    def collect_training_samples(limit: int = 500) -> list[dict[str, Any]]:
        samples = [
            sample
            for trace in container.trace_repository.list(limit=limit)
            for sample in trace.training_samples()
        ]
        return sorted(samples, key=lambda item: str(item.get("created_at", "")), reverse=True)

    def sample_is_bad_case(sample: dict[str, Any]) -> bool:
        features = sample.get("features", {})
        annotation_labels = features.get("annotation_labels", []) if isinstance(features, dict) else []
        labels = sample.get("labels", [])
        if any(label in {"bad_case", "wrong_prediction", "mis_recall", "stale_chunk", "low_quality"} for label in annotation_labels):
            return True
        return any(
            isinstance(label, dict)
            and label.get("label_type") == "quality"
            and str(label.get("value", {}).get("status", "")).lower() in {"bad_case", "wrong_prediction", "needs_review"}
            for label in labels
        )

    def dataset_version_summary(dataset_version_id: str, samples: list[dict[str, Any]]) -> dict[str, Any]:
        selected = [sample for sample in samples if sample.get("dataset_version_id") == dataset_version_id]
        sample_counts = {"train": 0, "validation": 0, "test": 0}
        task_family_counts: dict[str, int] = {}
        label_counts: dict[str, int] = {}
        model_versions: set[str] = set()
        created_values: list[str] = []
        bad_case_refs: list[str] = []
        for sample in selected:
            split = str(sample.get("split", "train"))
            sample_counts[split] = sample_counts.get(split, 0) + 1
            task_family = str(sample.get("task_family", "unknown"))
            task_family_counts[task_family] = task_family_counts.get(task_family, 0) + 1
            created_values.append(str(sample.get("created_at", "")))
            model_versions.update(str(item) for item in sample.get("model_versions", []))
            for label in sample.get("labels", []):
                if isinstance(label, dict):
                    label_type = str(label.get("label_type", "unknown"))
                    label_counts[label_type] = label_counts.get(label_type, 0) + 1
            if sample_is_bad_case(sample):
                bad_case_refs.append(str(sample.get("sample_id")))
        return {
            "dataset_version_id": dataset_version_id,
            "name": "commerce_trace_derived_dataset",
            "task_family": "mixed",
            "schema_version": "v1",
            "source_window": {
                "from": min(created_values) if created_values else None,
                "to": max(created_values) if created_values else None,
            },
            "sample_counts": sample_counts,
            "task_family_counts": task_family_counts,
            "label_counts": label_counts,
            "label_policy": "human_reviewed_or_rule_high_confidence",
            "model_versions": sorted(model_versions),
            "bad_case_refs": sorted(set(bad_case_refs))[:50],
            "created_at": utc_now().isoformat(),
        }

    @app.post("/v1/recommendations", response_model=RecommendationResponse)
    def recommend(request: RecommendationRequest):
        return container.orchestrator.recommend(request)

    @app.post("/v1/models/intent-classify", response_model=PredictionResponse)
    def classify_intent(request: IntentClassifyRequest):
        payload = request.model_dump(mode="json")
        trace, step, created = begin_prediction_trace(
            trace_id=request.trace_id,
            tenant_id=request.tenant_id,
            subject_id=request.subject_id,
            task_type="model_prediction",
            input_payload=payload,
        )
        prediction = container.orchestrator.classifier.classify(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_id=step.step_id,
            text=request.text,
        )
        persist_prediction_trace(trace, step, prediction, created=created)
        return prediction_response(prediction, trace=trace)

    @app.post("/v1/models/memory-classify", response_model=PredictionResponse)
    def classify_memory(request: MemoryClassifyRequest):
        subject_type = str(request.context.get("subject_type", "memory"))
        subject_ref = str(request.context.get("subject_id", "unknown"))
        subject_id = subject_ref if ":" in subject_ref else f"{subject_type}:{subject_ref}"
        payload = request.model_dump(mode="json")
        trace, step, created = begin_prediction_trace(
            trace_id=request.trace_id,
            tenant_id=request.tenant_id,
            subject_id=subject_id,
            task_type="model_prediction",
            input_payload=payload,
        )
        prediction = container.orchestrator.classifier.classify_memory(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_id=step.step_id,
            source_event_id=request.source_event_id,
            content=request.content,
            context=request.context,
        )
        persist_prediction_trace(trace, step, prediction, created=created)
        return prediction_response(prediction, trace=trace)

    @app.post("/v1/models/rerank", response_model=RerankResponse)
    def rerank(request: RerankRequest):
        payload = request.model_dump(mode="json")
        subject_ref = str(request.context.get("subject_id", "system:model"))
        trace, step, created = begin_prediction_trace(
            trace_id=request.trace_id,
            tenant_id=request.tenant_id,
            subject_id=subject_ref,
            task_type="model_prediction",
            input_payload=payload,
        )
        prediction = container.orchestrator.classifier.rerank(
            trace_id=trace.trace_id,
            task_id=trace.task.task_id,
            step_id=step.step_id,
            query=request.query,
            candidates=[candidate.model_dump(mode="json") for candidate in request.candidates],
            context=request.context,
        )
        persist_prediction_trace(trace, step, prediction, created=created)
        return RerankResponse(
            model_version=prediction.model_version,
            results=prediction.prediction["results"],
            confidence=prediction.confidence,
            fallback_used=prediction.fallback_used,
            prediction_id=prediction.prediction_id,
            trace_id=prediction.trace_id,
            task_id=trace.task.task_id,
            step_id=prediction.step_id,
            persisted=True,
        )

    @app.get("/v1/traces")
    def list_traces(limit: int = 100):
        traces = container.trace_repository.list(limit=limit)
        return {"items": [trace.summary() for trace in traces]}

    @app.get("/v1/traces/{trace_id}")
    def get_trace(trace_id: str):
        try:
            return container.trace_repository.get(trace_id).detail()
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": trace_id})

    @app.get("/v1/traces/{trace_id}/predictions")
    def get_predictions(trace_id: str):
        try:
            trace = container.trace_repository.get(trace_id)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": trace_id})
        return {"items": trace.predictions}

    @app.get("/v1/traces/{trace_id}/training-samples")
    def export_training_samples(trace_id: str):
        try:
            trace = container.trace_repository.get(trace_id)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": trace_id})
        return {"items": trace.training_samples()}

    @app.get("/v1/training-samples")
    def list_training_samples(
        dataset_version_id: str = "trace-derived-mvp",
        task_family: str | None = None,
        only_bad_cases: bool = False,
        limit: int = 100,
    ):
        samples = [
            sample
            for sample in collect_training_samples()
            if sample.get("dataset_version_id") == dataset_version_id
        ]
        if task_family:
            samples = [sample for sample in samples if sample.get("task_family") == task_family]
        if only_bad_cases:
            samples = [sample for sample in samples if sample_is_bad_case(sample)]
        limited = samples[:limit]
        return {"items": limited, "dataset_version": dataset_version_summary(dataset_version_id, samples)}

    @app.get("/v1/training-datasets/{dataset_version_id}")
    def get_training_dataset(dataset_version_id: str):
        samples = collect_training_samples()
        return dataset_version_summary(dataset_version_id, samples)

    @app.post("/v1/training-samples/{sample_id}/labels")
    def label_training_sample(sample_id: str, request: TrainingLabelRequest, http_request: Request):
        require_permission(http_request, "training.label.write")
        try:
            return container.orchestrator.label_training_sample(sample_id, request)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail={"code": "TRAINING_SAMPLE_NOT_FOUND", "message": str(exc)})

    @app.get("/v1/knowledge/search")
    def search_knowledge(query: str, trace_id: str = "trace_knowledge_preview"):
        rag = container.orchestrator.rag_retriever.search(
            trace_id=trace_id,
            query=query,
            demand={"category": "fresh_food", "budget_max": 100, "delivery_minutes_max": 30},
        )
        return rag

    @app.get("/v1/evaluations/{evaluation_run_id}")
    def get_evaluation(evaluation_run_id: str):
        traces = container.trace_repository.list(limit=500)
        predictions = [prediction for trace in traces for prediction in trace.predictions]
        annotated_bad_cases = [
            annotation.target_id
            for trace in traces
            for annotation in trace.annotations
            if annotation.label in {"bad_case", "wrong_prediction", "mis_recall", "stale_chunk", "low_quality"}
        ]
        fallback_count = sum(1 for prediction in predictions if prediction.fallback_used)
        return {
            "evaluation_run_id": evaluation_run_id,
            "dataset_version": "trace-derived-mvp",
            "sample_count": len(predictions),
            "metrics": {
                "prediction_count": len(predictions),
                "fallback_rate": round(fallback_count / len(predictions), 4) if predictions else 0.0,
                "schema_pass_rate": 1.0,
                "trace_linkage_rate": 1.0 if predictions else 0.0,
            },
            "model_versions": sorted({prediction.model_version for prediction in predictions}),
            "bad_case_refs": sorted(set(annotated_bad_cases + [
                prediction.prediction_id
                for prediction in predictions
                if prediction.fallback_used or prediction.confidence < 0.72
            ]))[:20],
        }

    @app.post("/v1/feedback")
    def feedback(request: FeedbackRequest, http_request: Request):
        require_permission(http_request, "commerce.feedback.write")
        try:
            return container.orchestrator.record_feedback(request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": request.trace_id})

    @app.post("/v1/orders/drafts")
    def create_order_draft(request: OrderDraftRequest, http_request: Request):
        require_permission(http_request, "commerce.order_draft.write")
        try:
            return container.orchestrator.create_order_draft(request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": request.trace_id})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "INVALID_REQUEST", "message": str(exc)})

    @app.get("/v1/orders")
    def list_orders(tenant_id: str | None = None):
        return {"items": container.orchestrator.list_orders(tenant_id=tenant_id)}

    @app.get("/v1/orders/{order_id}")
    def get_order(order_id: str):
        try:
            return container.orchestrator.get_order(order_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail={"code": "ORDER_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/orders/{order_id}/refund-suggestions")
    def suggest_refund(order_id: str, request: RefundSuggestionRequest, http_request: Request):
        require_permission(http_request, "commerce.refund_suggestion.write")
        try:
            return container.orchestrator.suggest_refund(order_id, request)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail={"code": "ORDER_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/orders/{order_id}/fulfillment-events")
    def record_fulfillment(order_id: str, request: FulfillmentEventRequest, http_request: Request):
        require_permission(http_request, "commerce.fulfillment.write")
        try:
            return container.orchestrator.record_fulfillment(order_id, request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": request.trace_id})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "INVALID_REQUEST", "message": str(exc)})

    @app.post("/v1/after-sales")
    def resolve_after_sales(request: AfterSalesRequest, http_request: Request):
        require_permission(http_request, "commerce.after_sales.write")
        try:
            return container.orchestrator.resolve_after_sales(request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": request.trace_id})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "INVALID_REQUEST", "message": str(exc)})

    @app.post("/v1/merchant/items/drafts")
    def create_merchant_item_draft(request: MerchantItemDraftRequest, http_request: Request):
        require_permission(http_request, "commerce.merchant_ops.write")
        return container.orchestrator.create_merchant_item_draft(request)

    @app.post("/v1/merchant/campaigns/plans")
    def create_merchant_campaign_plan(request: MerchantCampaignPlanRequest, http_request: Request):
        require_permission(http_request, "commerce.merchant_ops.write")
        return container.orchestrator.create_merchant_campaign_plan(request)

    @app.post("/v1/merchant/campaigns/{campaign_id}/effects")
    def record_merchant_campaign_effect(campaign_id: str, request: MerchantCampaignEffectRequest, http_request: Request):
        require_permission(http_request, "commerce.merchant_ops.write")
        try:
            return container.orchestrator.record_merchant_campaign_effect(campaign_id, request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": request.trace_id})
        except ValueError as exc:
            raise HTTPException(status_code=404, detail={"code": "CAMPAIGN_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/platform/governance/decisions")
    def create_platform_governance_decision(request: PlatformGovernanceRequest, http_request: Request):
        require_permission(http_request, "commerce.platform_governance.write")
        return container.orchestrator.create_platform_governance_decision(request)

    @app.get("/v1/dlq")
    def list_dlq():
        return {"items": container.trace_repository.dead_letters()}

    @app.get("/v1/agents/health")
    def agent_health():
        return {"items": container.orchestrator.agent_health()}

    @app.get("/v1/reviews")
    def list_reviews(include_resolved: bool = False):
        return {"items": container.orchestrator.list_reviews(include_resolved=include_resolved)}

    @app.post("/v1/reviews/{target_type}/{target_id}/resolve")
    def resolve_review(target_type: str, target_id: str, request: ReviewDecisionRequest, http_request: Request):
        require_permission(http_request, "review.resolve")
        try:
            return container.orchestrator.resolve_review(target_type, target_id, request)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail={"code": "REVIEW_TARGET_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/traces/{trace_id}/annotations")
    def add_annotation(trace_id: str, request: DebugAnnotationRequest, http_request: Request):
        require_permission(http_request, "debug.annotation.write")
        try:
            return container.orchestrator.add_annotation(trace_id, request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TRACE_NOT_FOUND", "trace_id": trace_id})

    @app.post("/v1/tasks/{task_id}/replay")
    def replay_task(task_id: str, request: ReplayRequest, http_request: Request):
        if not request.dry_run:
            require_permission(http_request, "task.replay.write")
        try:
            return container.orchestrator.replay_task(task_id, request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "task_id": task_id})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "INVALID_REQUEST", "message": str(exc)})

    @app.post("/v1/tasks/{task_id}/steps/{step_id}/retry")
    def retry_step(task_id: str, step_id: str, request: StepRetryRequest, http_request: Request):
        if not request.dry_run:
            require_permission(http_request, "task.retry.write")
        try:
            return container.orchestrator.retry_step(task_id, step_id, request)
        except TraceNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "task_id": task_id})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "INVALID_REQUEST", "message": str(exc)})

    return app


app = create_app()
