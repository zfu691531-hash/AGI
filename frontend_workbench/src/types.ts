export type TraceSummary = {
  trace_id: string;
  task_id: string;
  tenant_id: string;
  subject_id: string;
  task_type: string;
  status: string;
  risk_level: string;
  latency_ms: number;
  failed_steps: string[];
  agent_ids: string[];
  created_at: string;
  updated_at: string;
};

export type ProductCandidate = {
  sku_id: string;
  title: string;
  merchant_id: string;
  merchant_name: string;
  price: number;
  delivery_minutes: number;
  stock: number;
  tags: string[];
  origin: string;
  score: number;
  reasons: string[];
  evidence_refs: string[];
};

export type Step = {
  step_id: string;
  trace_id: string;
  task_id: string;
  step_type: string;
  owner_agent: string;
  status: string;
  depends_on: string[];
  started_at: string | null;
  ended_at: string | null;
  input: Record<string, unknown>;
  result: Record<string, unknown>;
  retry_count: number;
  error_code: string | null;
};

export type PredictionLog = {
  prediction_id: string;
  trace_id: string;
  task_id: string;
  step_id: string | null;
  model_version: string;
  model_family: string;
  input_summary: string;
  prediction: Record<string, unknown>;
  confidence: number;
  fallback_used: boolean;
  decision_impact: string[];
  created_at: string;
};

export type MemoryRecall = {
  trace_id: string;
  request: Record<string, unknown>;
  status: string;
  mode: string;
  context_text: string;
  items: MemoryRecallItem[];
  groups?: Record<string, MemoryRecallItem[]>;
  risk_notes: string[];
  usage: Record<string, unknown>;
  fallback_used: boolean;
  mock: boolean;
  error?: string | null;
};

export type MemoryRecallItem = {
  node_id?: string;
  memory_id?: string;
  tenant_id?: string;
  subject_type?: string;
  subject_id?: string;
  scope?: string;
  scene?: string;
  layer?: string;
  function?: string;
  title?: string;
  content?: string;
  status?: string;
  confidence?: number;
  activation?: number;
  score?: number;
  source?: string[];
  reason?: string;
  why_recalled?: string;
  evidence_refs?: string[];
  evidence?: Array<Record<string, unknown>>;
  evidence_details?: Array<Record<string, unknown>>;
  risk_notes?: string[];
  impact?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  mock?: boolean;
};

export type RagSearch = {
  trace_id: string;
  query: string;
  chunks: Array<Record<string, unknown>>;
  fallback_used: boolean;
  mock: boolean;
};

export type ToolCall = {
  tool_call_id: string;
  trace_id: string;
  task_id: string;
  agent_id: string;
  tool_name: string;
  idempotency_key: string;
  payload: Record<string, unknown>;
  timeout_ms: number;
  risk_level: string;
  approval_required: boolean;
  status: string;
  result: Record<string, unknown>;
  error_code: string | null;
  permission: Record<string, unknown>;
  audit_log_id: string | null;
};

export type Decision = {
  decision_id: string;
  trace_id: string;
  task_id: string;
  strategy: string;
  selected_candidate_ids: string[];
  rejected_candidate_ids: string[];
  evidence_refs: string[];
  conflicts: Array<Record<string, unknown>>;
  fallback_reasons: string[];
  explanation: string;
  created_at: string;
};

export type FeedbackEvent = {
  feedback_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  subject_id: string;
  feedback_type: string;
  polarity: string;
  magnitude: number;
  content: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type OrderDraft = {
  order_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  subject_id: string;
  sku_id: string;
  title: string;
  merchant_id: string;
  merchant_name: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  status: string;
  fulfillment_status: string;
  idempotency_key: string;
  created_at: string;
  updated_at: string;
  metadata: Record<string, unknown>;
};

export type FulfillmentEvent = {
  event_id: string;
  order_id: string;
  trace_id: string;
  task_id: string;
  status: string;
  delivered_minutes: number | null;
  note: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type AfterSalesResolution = {
  ticket_id: string;
  trace_id: string;
  task_id: string;
  order_id: string;
  issue_type: string;
  status: string;
  recommendation: string;
  approval_required: boolean;
  risk_level: string;
  evidence_refs: string[];
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type MerchantItemDraft = {
  draft_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  merchant_id: string;
  title: string;
  selling_points: string[];
  tags: string[];
  status: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type MerchantCampaignPlan = {
  campaign_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  merchant_id: string;
  title: string;
  goal: string;
  audience: string;
  offer: string;
  channels: string[];
  evidence_refs: string[];
  status: string;
  idempotency_key: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type MerchantCampaignEffect = {
  effect_id: string;
  campaign_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  merchant_id: string;
  impressions: number;
  conversions: number;
  revenue: number;
  cost: number;
  conversion_rate: number;
  roi: number;
  recommendation: string;
  status: string;
  idempotency_key: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type PlatformGovernanceDecision = {
  governance_id: string;
  trace_id: string;
  task_id: string;
  tenant_id: string;
  operator_id: string;
  governance_type: string;
  target_scope: string;
  target_ref: string;
  proposal: string;
  action_items: string[];
  evidence_refs: string[];
  risk_level: string;
  approval_required: boolean;
  status: string;
  memory_write_status: string;
  memory_result: Record<string, unknown> | null;
  created_at: string;
};

export type ReplayResult = {
  trace_id: string;
  task_id: string;
  dry_run: boolean;
  replayable_steps: string[];
  selected_step_id: string | null;
  status: string;
  message: string;
};

export type StepRetryResult = {
  trace_id: string;
  task_id: string;
  step_id: string;
  dry_run: boolean;
  retryable: boolean;
  retry_count: number;
  idempotency_key: string | null;
  status: string;
  message: string;
};

export type DebugAnnotationLabel =
  | "bad_case"
  | "mis_recall"
  | "stale_chunk"
  | "low_quality"
  | "wrong_prediction"
  | "needs_review";

export type DebugAnnotationTarget = "memory" | "rag_chunk" | "prediction" | "step" | "decision" | "tool" | "feedback";

export type DebugAnnotation = {
  annotation_id: string;
  trace_id: string;
  task_id: string;
  target_type: DebugAnnotationTarget;
  target_id: string;
  label: DebugAnnotationLabel;
  comment: string;
  created_by: string;
  created_at: string;
};

export type ReviewAction = "approve" | "reject" | "escalate";

export type ReviewDecision = {
  review_id: string;
  trace_id: string;
  task_id: string;
  target_type: "after_sales" | "annotation" | "trace" | "platform_governance";
  target_id: string;
  action: ReviewAction;
  status: "approved" | "rejected" | "escalated";
  comment: string;
  operator_id: string;
  created_at: string;
};

export type ReviewQueueItem = {
  review_key: string;
  trace_id: string;
  task_id: string;
  subject_id: string;
  target_type: "after_sales" | "annotation" | "trace" | "platform_governance";
  target_id: string;
  risk_level: string;
  status: string;
  approval_required: boolean;
  summary: string;
  evidence_refs: string[];
  created_at: string;
  latest_decision: ReviewDecision | null;
};

export type AuditLog = {
  audit_id: string;
  trace_id: string;
  task_id: string;
  actor_id: string;
  action: string;
  target_type: string;
  target_id: string;
  risk_level: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type MemoryGovernanceAction = "approve" | "publish" | "reject" | "escalate" | "freeze" | "rollback";

export type SharedMemoryCandidate = {
  memory_id: string;
  tenant_id: string;
  scene: string;
  subject_type: string;
  subject_id: string;
  scope: string;
  layer: string;
  function: string;
  status: string;
  review_status: string;
  content: string;
  confidence: number;
  activation: number;
  version: number;
  evidence_count: number;
  contradiction_count: number;
  evidence_refs: string[];
  trace_id: string | null;
  metadata: Record<string, unknown>;
  updated_at: string;
};

export type MemoryGovernanceResult = {
  memory_id: string;
  action: MemoryGovernanceAction;
  status: string;
  scope: string;
  review_status: string;
  memory_status: string;
  evidence_count: number;
  contradiction_count: number;
  governance_event: Record<string, unknown>;
  node: Record<string, unknown>;
};

export type MemoryLifecycleAction =
  | "merge"
  | "correction"
  | "counter-evidence"
  | "freeze"
  | "unfreeze"
  | "delete"
  | "restore"
  | "decay"
  | "promote"
  | "demote";

export type MemoryLifecycleResult = {
  memory_id: string;
  action: MemoryLifecycleAction;
  status: string;
  version: number;
  confidence: number;
  audit_event: Record<string, unknown>;
  node: Record<string, unknown>;
};

export type AgentHealth = {
  agent_id: string;
  step_count: number;
  succeeded: number;
  failed: number;
  degraded: number;
  success_rate: number;
  avg_latency_ms: number;
  recent_errors: Array<{ trace_id: string; step_id: string; error_code: string | null }>;
  status: string;
};

export type AuthContext = {
  operator_id: string;
  role: string;
  tenant_id: string;
  permissions: string[];
};

export type EvaluationSummary = {
  evaluation_run_id: string;
  dataset_version: string;
  sample_count: number;
  metrics: Record<string, number>;
  model_versions: string[];
  bad_case_refs: string[];
};

export type TrainingLabel = {
  label_id: string;
  sample_id: string;
  trace_id: string;
  task_id: string;
  label_type: string;
  value: Record<string, unknown>;
  source: string;
  confidence: number;
  reviewer_id: string;
  comment: string;
  created_at: string;
};

export type TrainingSample = {
  sample_id: string;
  dataset_version_id: string;
  trace_id: string;
  task_id: string;
  step_id: string | null;
  tenant_id: string;
  subject_id: string;
  source_type: string;
  source_ref: string;
  task_family: string;
  sample_type: string;
  input: Record<string, unknown>;
  context_refs: string[];
  split: string;
  label: Record<string, unknown>;
  features: Record<string, unknown>;
  targets: Record<string, unknown>;
  labels: TrainingLabel[];
  model_versions: string[];
  created_at: string;
  metadata: Record<string, unknown>;
};

export type TrainingDataset = {
  dataset_version_id: string;
  name: string;
  task_family: string;
  schema_version: string;
  source_window: { from: string | null; to: string | null };
  sample_counts: Record<string, number>;
  task_family_counts: Record<string, number>;
  label_counts: Record<string, number>;
  label_policy: string;
  model_versions: string[];
  bad_case_refs: string[];
  created_at: string;
};

export type TraceRecord = {
  trace_id: string;
  task: {
    task_id: string;
    trace_id: string;
    tenant_id: string;
    subject_id: string;
    task_type: string;
    status: string;
    risk_level: string;
    input: Record<string, unknown>;
    created_at: string;
    updated_at: string;
  };
  steps: Step[];
  predictions: PredictionLog[];
  memory: MemoryRecall[];
  rag: RagSearch[];
  tools: ToolCall[];
  decisions: Decision[];
  feedback: FeedbackEvent[];
  order_drafts: OrderDraft[];
  fulfillment_events: FulfillmentEvent[];
  after_sales: AfterSalesResolution[];
  merchant_drafts: MerchantItemDraft[];
  merchant_campaigns: MerchantCampaignPlan[];
  merchant_campaign_effects: MerchantCampaignEffect[];
  platform_governance: PlatformGovernanceDecision[];
  annotations: DebugAnnotation[];
  training_labels: TrainingLabel[];
  review_decisions: ReviewDecision[];
  audit_logs: AuditLog[];
  response: {
    recommendations?: ProductCandidate[];
    merchant_draft?: MerchantItemDraft;
    merchant_campaign?: MerchantCampaignPlan;
    merchant_campaign_effect?: MerchantCampaignEffect;
    platform_governance?: PlatformGovernanceDecision;
    summary?: string;
  };
  created_at: string;
  updated_at: string;
};

export type RecommendationResponse = {
  trace_id: string;
  task_id: string;
  status: string;
  recommendations: ProductCandidate[];
  summary: string;
  decision_id: string;
  fallback: Record<string, boolean>;
};
