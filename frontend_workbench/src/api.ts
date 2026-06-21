import type {
  AfterSalesResolution,
  AgentHealth,
  AuthContext,
  DebugAnnotation,
  DebugAnnotationLabel,
  DebugAnnotationTarget,
  EvaluationSummary,
  FeedbackEvent,
  FulfillmentEvent,
  MerchantCampaignEffect,
  MerchantCampaignPlan,
  MerchantItemDraft,
  MemoryGovernanceAction,
  MemoryGovernanceResult,
  MemoryLifecycleAction,
  MemoryLifecycleResult,
  OrderDraft,
  PlatformGovernanceDecision,
  RecommendationResponse,
  ReplayResult,
  RagSearch,
  ReviewAction,
  ReviewDecision,
  ReviewQueueItem,
  SharedMemoryCandidate,
  StepRetryResult,
  TrainingDataset,
  TrainingLabel,
  TrainingSample,
  TraceRecord,
  TraceSummary,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8010";
const MEMORY_API_BASE = import.meta.env.VITE_MEMORY_API_BASE_URL ?? API_BASE.replace(/:\d+$/, ":8000");

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export async function createRecommendation(text: string): Promise<RecommendationResponse> {
  const response = await fetch(`${API_BASE}/v1/recommendations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, tenant_id: "demo", subject_id: "buyer:001", city: "dongguan" }),
  });
  return parseResponse<RecommendationResponse>(response);
}

export async function listTraces(): Promise<TraceSummary[]> {
  const response = await fetch(`${API_BASE}/v1/traces`);
  const body = await parseResponse<{ items: TraceSummary[] }>(response);
  return body.items;
}

export async function getTrace(traceId: string): Promise<TraceRecord> {
  const response = await fetch(`${API_BASE}/v1/traces/${traceId}`);
  return parseResponse<TraceRecord>(response);
}

export async function submitFeedback(traceId: string, feedbackType: string, content: string): Promise<FeedbackEvent> {
  const response = await fetch(`${API_BASE}/v1/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trace_id: traceId,
      feedback_type: feedbackType,
      content,
      magnitude: feedbackType === "accepted" ? 0.9 : 0.65,
    }),
  });
  return parseResponse<FeedbackEvent>(response);
}

export async function createOrderDraft(traceId: string, skuId: string, quantity = 1): Promise<OrderDraft> {
  const response = await fetch(`${API_BASE}/v1/orders/drafts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trace_id: traceId, sku_id: skuId, quantity }),
  });
  return parseResponse<OrderDraft>(response);
}

export async function recordFulfillment(
  traceId: string,
  orderId: string,
  status: "fulfilled" | "failed" | "delayed",
): Promise<FulfillmentEvent> {
  const response = await fetch(`${API_BASE}/v1/orders/${orderId}/fulfillment-events`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trace_id: traceId,
      status,
      delivered_minutes: status === "fulfilled" ? 24 : undefined,
      note: status === "fulfilled" ? "前端工作台记录：配送准时。" : "前端工作台记录：履约异常。",
    }),
  });
  return parseResponse<FulfillmentEvent>(response);
}

export async function submitAfterSales(traceId: string, orderId: string, content: string): Promise<AfterSalesResolution> {
  const response = await fetch(`${API_BASE}/v1/after-sales`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trace_id: traceId, order_id: orderId, issue_type: "complaint", content }),
  });
  return parseResponse<AfterSalesResolution>(response);
}

export async function suggestRefund(orderId: string): Promise<AfterSalesResolution> {
  const response = await fetch(`${API_BASE}/v1/orders/${orderId}/refund-suggestions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      content: "前端工作台：用户申请未履约或履约异常退款。",
      operator_id: "operator:frontend",
    }),
  });
  return parseResponse<AfterSalesResolution>(response);
}

export async function createMerchantDraft(content: string): Promise<MerchantItemDraft> {
  const response = await fetch(`${API_BASE}/v1/merchant/items/drafts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tenant_id: "demo", merchant_id: "merchant:local-001", content }),
  });
  return parseResponse<MerchantItemDraft>(response);
}

export async function createMerchantCampaign(content: string, goal: string): Promise<MerchantCampaignPlan> {
  const response = await fetch(`${API_BASE}/v1/merchant/campaigns/plans`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tenant_id: "demo", merchant_id: "merchant:local-001", content, goal }),
  });
  return parseResponse<MerchantCampaignPlan>(response);
}

export async function recordMerchantCampaignEffect(
  traceId: string,
  campaignId: string,
): Promise<MerchantCampaignEffect> {
  const response = await fetch(`${API_BASE}/v1/merchant/campaigns/${campaignId}/effects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trace_id: traceId,
      impressions: 500,
      conversions: 48,
      revenue: 2688,
      cost: 300,
      feedback: "前端工作台记录：晚间时段转化较好，用户更关注30分钟送达。",
    }),
  });
  return parseResponse<MerchantCampaignEffect>(response);
}

export async function createPlatformGovernanceDecision(proposal: string): Promise<PlatformGovernanceDecision> {
  const response = await fetch(`${API_BASE}/v1/platform/governance/decisions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tenant_id: "demo",
      operator_id: "operator:frontend",
      governance_type: "category_support",
      target_scope: "shared_category",
      target_ref: "fresh_food",
      proposal,
      risk_level: "p1",
      evidence_refs: ["frontend:ops_signal", "category:fresh_food"],
    }),
  });
  return parseResponse<PlatformGovernanceDecision>(response);
}

export async function replayTask(taskId: string): Promise<ReplayResult> {
  const response = await fetch(`${API_BASE}/v1/tasks/${taskId}/replay`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dry_run: true }),
  });
  return parseResponse<ReplayResult>(response);
}

export async function retryStep(taskId: string, stepId: string, dryRun: boolean): Promise<StepRetryResult> {
  const response = await fetch(`${API_BASE}/v1/tasks/${taskId}/steps/${stepId}/retry`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dry_run: dryRun }),
  });
  return parseResponse<StepRetryResult>(response);
}

export async function addAnnotation(
  traceId: string,
  targetType: DebugAnnotationTarget,
  targetId: string,
  label: DebugAnnotationLabel,
  comment: string,
): Promise<DebugAnnotation> {
  const response = await fetch(`${API_BASE}/v1/traces/${traceId}/annotations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      target_type: targetType,
      target_id: targetId,
      label,
      comment,
    }),
  });
  return parseResponse<DebugAnnotation>(response);
}

export async function getAgentHealth(): Promise<AgentHealth[]> {
  const response = await fetch(`${API_BASE}/v1/agents/health`);
  const body = await parseResponse<{ items: AgentHealth[] }>(response);
  return body.items;
}

export async function getAuthContext(): Promise<AuthContext> {
  const response = await fetch(`${API_BASE}/v1/auth/context`);
  return parseResponse<AuthContext>(response);
}

export async function getEvaluation(evaluationRunId = "eval_mvp"): Promise<EvaluationSummary> {
  const response = await fetch(`${API_BASE}/v1/evaluations/${evaluationRunId}`);
  return parseResponse<EvaluationSummary>(response);
}

export async function listTrainingSamples(onlyBadCases = false): Promise<{
  items: TrainingSample[];
  dataset_version: TrainingDataset;
}> {
  const params = new URLSearchParams({ only_bad_cases: String(onlyBadCases), limit: "50" });
  const response = await fetch(`${API_BASE}/v1/training-samples?${params.toString()}`);
  return parseResponse<{ items: TrainingSample[]; dataset_version: TrainingDataset }>(response);
}

export async function labelTrainingSample(sampleId: string, comment: string): Promise<TrainingLabel> {
  const response = await fetch(`${API_BASE}/v1/training-samples/${sampleId}/labels`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      label_type: "quality",
      value: { status: "bad_case", correction: comment },
      source: "human",
      confidence: 0.95,
      reviewer_id: "operator:frontend",
      comment,
    }),
  });
  return parseResponse<TrainingLabel>(response);
}

export async function listDlq(): Promise<Array<Record<string, unknown>>> {
  const response = await fetch(`${API_BASE}/v1/dlq`);
  const body = await parseResponse<{ items: Array<Record<string, unknown>> }>(response);
  return body.items;
}

export async function listReviews(): Promise<ReviewQueueItem[]> {
  const response = await fetch(`${API_BASE}/v1/reviews`);
  const body = await parseResponse<{ items: ReviewQueueItem[] }>(response);
  return body.items;
}

export async function resolveReview(
  targetType: ReviewQueueItem["target_type"],
  targetId: string,
  action: ReviewAction,
  comment: string,
): Promise<ReviewDecision> {
  const response = await fetch(`${API_BASE}/v1/reviews/${targetType}/${targetId}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, comment }),
  });
  return parseResponse<ReviewDecision>(response);
}

export async function searchKnowledge(query: string): Promise<RagSearch> {
  const params = new URLSearchParams({ query });
  const response = await fetch(`${API_BASE}/v1/knowledge/search?${params.toString()}`);
  return parseResponse<RagSearch>(response);
}

export async function listSharedMemoryCandidates(includeResolved = true): Promise<SharedMemoryCandidate[]> {
  const params = new URLSearchParams({
    tenant_id: "demo",
    scene: "ecommerce",
    include_resolved: String(includeResolved),
  });
  const response = await fetch(`${MEMORY_API_BASE}/v1/memories/shared-candidates?${params.toString()}`);
  const body = await parseResponse<{ items: SharedMemoryCandidate[] }>(response);
  return body.items;
}

export async function governSharedMemory(
  memoryId: string,
  action: MemoryGovernanceAction,
  comment: string,
): Promise<MemoryGovernanceResult> {
  const response = await fetch(`${MEMORY_API_BASE}/v1/memories/${memoryId}/govern`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      action,
      comment,
      operator_id: "operator:frontend",
      published_scope: "shared_category",
    }),
  });
  return parseResponse<MemoryGovernanceResult>(response);
}

export async function governMemoryLifecycle(
  memoryId: string,
  action: MemoryLifecycleAction,
  comment: string,
  content?: string,
): Promise<MemoryLifecycleResult> {
  if (action === "delete") {
    const params = new URLSearchParams({
      operator_id: "operator:frontend",
      comment: comment || "frontend soft delete",
    });
    const response = await fetch(`${MEMORY_API_BASE}/v1/memories/${memoryId}?${params.toString()}`, {
      method: "DELETE",
    });
    return parseResponse<MemoryLifecycleResult>(response);
  }

  const body: Record<string, unknown> = {
    action,
    comment,
    operator_id: "operator:frontend",
  };
  if (action === "correction" || action === "merge") {
    body.content = content;
    body.evidence_content = comment || content;
  }
  if (action === "counter-evidence") {
    body.evidence_content = content || comment;
  }
  const response = await fetch(`${MEMORY_API_BASE}/v1/memories/${memoryId}/lifecycle`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseResponse<MemoryLifecycleResult>(response);
}
