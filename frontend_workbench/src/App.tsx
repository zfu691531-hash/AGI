import {
  Activity,
  AlertTriangle,
  Brain,
  Bug,
  CheckCircle2,
  ClipboardCheck,
  Database,
  GitBranch,
  LifeBuoy,
  PackageSearch,
  Pencil,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Server,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  Snowflake,
  Store,
  Trash2,
  Truck,
  Wrench,
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  addAnnotation,
  createMerchantCampaign,
  createMerchantDraft,
  createOrderDraft,
  createPlatformGovernanceDecision,
  createRecommendation,
  getAgentHealth,
  getAuthContext,
  getEvaluation,
  getTrace,
  governMemoryLifecycle,
  governSharedMemory,
  labelTrainingSample,
  listDlq,
  listReviews,
  listSharedMemoryCandidates,
  listTrainingSamples,
  listTraces,
  recordFulfillment,
  recordMerchantCampaignEffect,
  replayTask,
  resolveReview,
  retryStep,
  searchKnowledge,
  suggestRefund,
  submitAfterSales,
  submitFeedback,
} from "./api";
import { JsonBlock, MemoryWritebackDetails, Panel, StatusPill } from "./components/common";
import {
  asRecord,
  asRecordArray,
  asStringArray,
  canGovernMemoryItem,
  memoryItemId,
  numberText,
} from "./lib/traceUtils";
import type {
  AgentHealth,
  AuthContext,
  DebugAnnotation,
  DebugAnnotationLabel,
  DebugAnnotationTarget,
  EvaluationSummary,
  FeedbackEvent,
  MemoryGovernanceAction,
  MemoryGovernanceResult,
  MemoryLifecycleAction,
  MemoryLifecycleResult,
  MemoryRecallItem,
  RagSearch,
  ReplayResult,
  ReviewAction,
  ReviewDecision,
  ReviewQueueItem,
  SharedMemoryCandidate,
  StepRetryResult,
  TrainingDataset,
  TrainingSample,
  TraceRecord,
  TraceSummary,
} from "./types";

const DEFAULT_QUERY = "今晚100元以内生鲜，30分钟能送到";
export function App() {
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<TraceRecord | null>(null);
  const [traceQuery, setTraceQuery] = useState("");
  const [traceStatusFilter, setTraceStatusFilter] = useState("all");
  const [traceTaskFilter, setTraceTaskFilter] = useState("all");
  const [traceRiskFilter, setTraceRiskFilter] = useState("all");
  const [traceAgentFilter, setTraceAgentFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedbackType, setFeedbackType] = useState("accepted");
  const [feedbackText, setFeedbackText] = useState("接受这个同城生鲜方案，预算和配送都合适。");
  const [lastFeedback, setLastFeedback] = useState<FeedbackEvent | null>(null);
  const [afterSalesText, setAfterSalesText] = useState("包装有破损，希望客服复核。");
  const [merchantText, setMerchantText] = useState("同城生鲜蔬果套餐，30分钟配送，国产本地商家，支持售后退款。");
  const [campaignText, setCampaignText] = useState("同城生鲜蔬果套餐，30分钟配送，强调国产本地商家和售后退款保障。");
  const [campaignGoal, setCampaignGoal] = useState("提升晚间生鲜转化");
  const [platformProposal, setPlatformProposal] = useState("东莞晚间生鲜优先扶持30分钟达和售后保障明确的本地商家。");
  const [lastReplay, setLastReplay] = useState<ReplayResult | null>(null);
  const [lastStepRetry, setLastStepRetry] = useState<StepRetryResult | null>(null);
  const [lastAnnotation, setLastAnnotation] = useState<DebugAnnotation | null>(null);
  const [authContext, setAuthContext] = useState<AuthContext | null>(null);
  const [agentHealth, setAgentHealth] = useState<AgentHealth[]>([]);
  const [evaluation, setEvaluation] = useState<EvaluationSummary | null>(null);
  const [trainingSamples, setTrainingSamples] = useState<TrainingSample[]>([]);
  const [trainingDataset, setTrainingDataset] = useState<TrainingDataset | null>(null);
  const [trainingLabelComment, setTrainingLabelComment] = useState("样本需要进入 bad case 池，复核标签与解释。");
  const [dlqItems, setDlqItems] = useState<Array<Record<string, unknown>>>([]);
  const [reviewItems, setReviewItems] = useState<ReviewQueueItem[]>([]);
  const [lastReviewDecision, setLastReviewDecision] = useState<ReviewDecision | null>(null);
  const [reviewComment, setReviewComment] = useState("人工审核通过，保留 trace 和证据链。");
  const [sharedCandidates, setSharedCandidates] = useState<SharedMemoryCandidate[]>([]);
  const [lastGovernance, setLastGovernance] = useState<MemoryGovernanceResult | null>(null);
  const [lastLifecycle, setLastLifecycle] = useState<MemoryLifecycleResult | null>(null);
  const [governanceComment, setGovernanceComment] = useState("共享候选已完成证据核验。");
  const [lifecycleComment, setLifecycleComment] = useState("前端治理操作：基于 trace 观测结果调整记忆生命周期。");
  const [knowledgeQuery, setKnowledgeQuery] = useState("生鲜履约异常怎么处理");
  const [knowledgeResult, setKnowledgeResult] = useState<RagSearch | null>(null);

  async function refreshTraces(nextTraceId?: string) {
    const items = await listTraces();
    setTraces(items);
    const preferred = nextTraceId ?? selectedTrace?.trace_id ?? items[0]?.trace_id;
    if (preferred) {
      const detail = await getTrace(preferred);
      setSelectedTrace(detail);
    }
  }

  async function refreshOps() {
    const [auth, health, evaluationSummary, training, dlq, reviews, candidates] = await Promise.all([
      getAuthContext(),
      getAgentHealth(),
      getEvaluation(),
      listTrainingSamples(false),
      listDlq(),
      listReviews(),
      listSharedMemoryCandidates(true),
    ]);
    setAuthContext(auth);
    setAgentHealth(health);
    setEvaluation(evaluationSummary);
    setTrainingSamples(training.items);
    setTrainingDataset(training.dataset_version);
    setDlqItems(dlq);
    setReviewItems(reviews);
    setSharedCandidates(candidates);
  }

  useEffect(() => {
    refreshTraces().catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    refreshOps().catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setLastFeedback(null);
    try {
      const result = await createRecommendation(query);
      await refreshTraces(result.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleFeedback() {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      const event = await submitFeedback(selectedTrace.trace_id, feedbackType, feedbackText);
      setLastFeedback(event);
      await refreshTraces(selectedTrace.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateOrder(skuId: string) {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      await createOrderDraft(selectedTrace.trace_id, skuId, 1);
      await refreshTraces(selectedTrace.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleFulfillment(orderId: string, status: "fulfilled" | "failed" | "delayed") {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      await recordFulfillment(selectedTrace.trace_id, orderId, status);
      await refreshTraces(selectedTrace.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleAfterSales(orderId: string) {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      await submitAfterSales(selectedTrace.trace_id, orderId, afterSalesText);
      await refreshTraces(selectedTrace.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleSuggestRefund(orderId: string) {
    setBusy(true);
    setError(null);
    try {
      const resolution = await suggestRefund(orderId);
      await refreshTraces(resolution.trace_id);
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleMerchantDraft(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const draft = await createMerchantDraft(merchantText);
      await refreshTraces(draft.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleMerchantCampaign(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const campaign = await createMerchantCampaign(campaignText, campaignGoal);
      await refreshTraces(campaign.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCampaignEffect(campaignId: string) {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      await recordMerchantCampaignEffect(selectedTrace.trace_id, campaignId);
      await refreshTraces(selectedTrace.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handlePlatformGovernance(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const decision = await createPlatformGovernanceDecision(platformProposal);
      await refreshOps();
      await refreshTraces(decision.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleReplay() {
    if (!selectedTrace) return;
    setBusy(true);
    setError(null);
    try {
      setLastReplay(await replayTask(selectedTrace.task.task_id));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCopyTraceId() {
    if (!selectedTrace) return;
    try {
      await navigator.clipboard.writeText(selectedTrace.trace_id);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleRetryStep(taskId: string, stepId: string, dryRun: boolean) {
    setBusy(true);
    setError(null);
    try {
      const result = await retryStep(taskId, stepId, dryRun);
      setLastStepRetry(result);
      await refreshTraces(result.trace_id);
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleResolveReview(item: ReviewQueueItem, action: ReviewAction) {
    setBusy(true);
    setError(null);
    try {
      const decision = await resolveReview(item.target_type, item.target_id, action, reviewComment);
      setLastReviewDecision(decision);
      await refreshTraces(decision.trace_id);
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleGovernMemory(memoryId: string, action: MemoryGovernanceAction) {
    setBusy(true);
    setError(null);
    try {
      setLastGovernance(await governSharedMemory(memoryId, action, governanceComment));
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleMemoryLifecycle(item: MemoryRecallItem, action: MemoryLifecycleAction) {
    const memoryId = memoryItemId(item);
    if (!memoryId || !canGovernMemoryItem(item)) return;
    let content: string | undefined;
    let comment = lifecycleComment;
    if (action === "correction") {
      const nextContent = window.prompt("纠错后的记忆内容", String(item.content ?? ""));
      if (nextContent === null || nextContent.trim() === "") return;
      content = nextContent.trim();
      comment = lifecycleComment || "frontend correction";
    }
    if (action === "merge") {
      const evidence = window.prompt("merge evidence", String(item.content ?? ""));
      if (evidence === null || evidence.trim() === "") return;
      content = evidence.trim();
      comment = lifecycleComment || "frontend merge";
    }
    if (action === "counter-evidence") {
      const evidence = window.prompt("反证内容", "当前 trace 显示这条记忆存在反例。");
      if (evidence === null || evidence.trim() === "") return;
      content = evidence.trim();
      comment = lifecycleComment || "frontend counter-evidence";
    }
    setBusy(true);
    setError(null);
    try {
      const result = await governMemoryLifecycle(memoryId, action, comment, content);
      setLastLifecycle(result);
      if (selectedTrace) {
        await refreshTraces(selectedTrace.trace_id);
      }
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleLabelTrainingSample(sample: TrainingSample) {
    setBusy(true);
    setError(null);
    try {
      await labelTrainingSample(sample.sample_id, trainingLabelComment);
      await refreshTraces(sample.trace_id);
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleKnowledgeSearch(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setKnowledgeResult(await searchKnowledge(knowledgeQuery));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleAnnotation(
    targetType: DebugAnnotationTarget,
    targetId: string,
    label: DebugAnnotationLabel,
    comment: string,
  ) {
    if (!selectedTrace || !targetId) return;
    setBusy(true);
    setError(null);
    try {
      const annotation = await addAnnotation(selectedTrace.trace_id, targetType, targetId, label, comment);
      setLastAnnotation(annotation);
      await refreshTraces(selectedTrace.trace_id);
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRefreshOps() {
    setBusy(true);
    setError(null);
    try {
      await refreshOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const selectedSummary = useMemo(
    () => traces.find((item) => item.trace_id === selectedTrace?.trace_id),
    [traces, selectedTrace],
  );
  const filteredTraces = useMemo(() => {
    const normalizedQuery = traceQuery.trim().toLowerCase();
    return traces.filter((trace) => {
      const matchesQuery =
        !normalizedQuery ||
        [
          trace.trace_id,
          trace.task_id,
          trace.subject_id,
          trace.task_type,
          trace.status,
          trace.risk_level,
          ...(trace.agent_ids ?? []),
        ]
          .join(" ")
          .toLowerCase()
          .includes(normalizedQuery);
      const matchesStatus = traceStatusFilter === "all" || trace.status === traceStatusFilter;
      const matchesTask = traceTaskFilter === "all" || trace.task_type === traceTaskFilter;
      const matchesRisk = traceRiskFilter === "all" || trace.risk_level === traceRiskFilter;
      const matchesAgent = traceAgentFilter === "all" || (trace.agent_ids ?? []).includes(traceAgentFilter);
      return matchesQuery && matchesStatus && matchesTask && matchesRisk && matchesAgent;
    });
  }, [traceAgentFilter, traceQuery, traceRiskFilter, traceStatusFilter, traceTaskFilter, traces]);
  const statusOptions = useMemo(() => Array.from(new Set(traces.map((trace) => trace.status))).sort(), [traces]);
  const taskTypeOptions = useMemo(() => Array.from(new Set(traces.map((trace) => trace.task_type))).sort(), [traces]);
  const riskOptions = useMemo(() => Array.from(new Set(traces.map((trace) => trace.risk_level))).sort(), [traces]);
  const agentOptions = useMemo(
    () => Array.from(new Set(traces.flatMap((trace) => trace.agent_ids ?? []))).sort(),
    [traces],
  );

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <Activity size={22} />
          <div>
            <h1>Trace Workbench</h1>
            <p>commerce_agent_cluster</p>
          </div>
        </div>

        <form className="request-box" onSubmit={handleSubmit}>
          <label htmlFor="query">请求输入</label>
          <textarea id="query" value={query} onChange={(event) => setQuery(event.target.value)} />
          <button type="submit" disabled={busy}>
            <Send size={16} />
            <span>{busy ? "运行中" : "提交推荐请求"}</span>
          </button>
        </form>

        <form className="request-box" onSubmit={handleMerchantDraft}>
          <label htmlFor="merchant">商家草稿</label>
          <textarea id="merchant" value={merchantText} onChange={(event) => setMerchantText(event.target.value)} />
          <button type="submit" disabled={busy}>
            <Store size={16} />
            <span>生成商家草稿</span>
          </button>
        </form>

        <form className="request-box" onSubmit={handleMerchantCampaign}>
          <label htmlFor="campaign">商家活动</label>
          <input
            id="campaign-goal"
            aria-label="活动目标"
            placeholder="活动目标"
            value={campaignGoal}
            onChange={(event) => setCampaignGoal(event.target.value)}
          />
          <textarea id="campaign" value={campaignText} onChange={(event) => setCampaignText(event.target.value)} />
          <button type="submit" disabled={busy}>
            <Store size={16} />
            <span>生成活动建议</span>
          </button>
        </form>

        <form className="request-box" onSubmit={handlePlatformGovernance}>
          <label htmlFor="platform-governance">平台治理</label>
          <textarea
            id="platform-governance"
            value={platformProposal}
            onChange={(event) => setPlatformProposal(event.target.value)}
          />
          <button type="submit" disabled={busy}>
            <ShieldCheck size={16} />
            <span>生成治理策略</span>
          </button>
        </form>

        <form className="request-box" onSubmit={handleKnowledgeSearch}>
          <label htmlFor="knowledge">知识检索</label>
          <input id="knowledge" value={knowledgeQuery} onChange={(event) => setKnowledgeQuery(event.target.value)} />
          <button type="submit" disabled={busy}>
            <Search size={16} />
            <span>检索知识片段</span>
          </button>
        </form>

        <div className="list-header">
          <span>Trace 列表</span>
          <button className="icon-button" type="button" title="刷新 Trace" onClick={() => refreshTraces()}>
            <RefreshCw size={16} />
          </button>
        </div>
        <div className="filter-box">
          <input
            aria-label="搜索 Trace"
            placeholder="搜索 trace/task/subject"
            value={traceQuery}
            onChange={(event) => setTraceQuery(event.target.value)}
          />
          <div className="filter-row">
            <select value={traceStatusFilter} onChange={(event) => setTraceStatusFilter(event.target.value)}>
              <option value="all">全部状态</option>
              {statusOptions.map((status) => (
                <option value={status} key={status}>
                  {status}
                </option>
              ))}
            </select>
            <select value={traceTaskFilter} onChange={(event) => setTraceTaskFilter(event.target.value)}>
              <option value="all">全部任务</option>
              {taskTypeOptions.map((taskType) => (
                <option value={taskType} key={taskType}>
                  {taskType}
                </option>
              ))}
            </select>
            <select value={traceRiskFilter} onChange={(event) => setTraceRiskFilter(event.target.value)}>
              <option value="all">全部风险</option>
              {riskOptions.map((risk) => (
                <option value={risk} key={risk}>
                  {risk}
                </option>
              ))}
            </select>
            <select value={traceAgentFilter} onChange={(event) => setTraceAgentFilter(event.target.value)}>
              <option value="all">全部 Agent</option>
              {agentOptions.map((agent) => (
                <option value={agent} key={agent}>
                  {agent}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="trace-list">
          {traces.length === 0 ? (
            <div className="empty-state">暂无 trace。提交一次推荐请求后会出现在这里。</div>
          ) : filteredTraces.length === 0 ? (
            <div className="empty-state">没有匹配当前筛选条件的 trace。</div>
          ) : (
            filteredTraces.map((trace) => (
              <button
                className={`trace-row ${trace.trace_id === selectedTrace?.trace_id ? "active" : ""}`}
                type="button"
                key={trace.trace_id}
                onClick={() => {
                  setError(null);
                  getTrace(trace.trace_id).then(setSelectedTrace).catch((err: unknown) => setError(String(err)));
                }}
              >
                <span className="trace-id">{trace.trace_id}</span>
                <span className="trace-meta">
                  {trace.task_type} · {trace.latency_ms}ms
                </span>
                <span className="trace-pills">
                  <StatusPill value={trace.status} />
                  <StatusPill value={trace.risk_level} />
                </span>
              </button>
            ))
          )}
        </div>
      </aside>

      <section className="detail-pane">
        {error && <div className="error-state">{error}</div>}
        {!selectedTrace ? (
          <div className="empty-detail">选择或提交一条 trace 查看完整链路。</div>
        ) : (
          <>
            <header className="detail-header">
              <div>
                <span className="eyebrow">Trace Detail</span>
                <h2>{selectedTrace.trace_id}</h2>
              </div>
              <div className="header-facts">
                <span>{selectedTrace.task.task_id}</span>
                <StatusPill value={selectedTrace.task.status} />
                <StatusPill value={selectedTrace.task.risk_level} />
                {selectedSummary && <span>{selectedSummary.latency_ms}ms</span>}
                <button className="icon-button" type="button" title="复制 trace_id" onClick={handleCopyTraceId}>
                  <ClipboardCheck size={16} />
                </button>
                <button className="mini-button" type="button" disabled={busy} onClick={handleReplay}>
                  dry-run replay
                </button>
              </div>
            </header>
            {lastReplay && (
              <div className="success-state">
                {lastReplay.status}: {lastReplay.replayable_steps.length} replayable steps
              </div>
            )}

            <Panel title="Task 概览" icon={<GitBranch size={18} />}>
              <div className="fact-grid">
                <div>
                  <span>输入</span>
                  <strong>{String(selectedTrace.task.input.text ?? "")}</strong>
                </div>
                <div>
                  <span>主体</span>
                  <strong>{selectedTrace.task.subject_id}</strong>
                </div>
                <div>
                  <span>类型</span>
                  <strong>{selectedTrace.task.task_type}</strong>
                </div>
                <div>
                  <span>输出摘要</span>
                  <strong>{selectedTrace.response.summary ?? "尚无输出"}</strong>
                </div>
              </div>
            </Panel>

            <Panel title="Knowledge Search" icon={<Search size={18} />}>
              {!knowledgeResult ? (
                <div className="empty-state">左侧检索一次知识片段后会展示在这里。</div>
              ) : (
                <div className="item-grid">
                  {knowledgeResult.chunks.map((chunk, chunkIndex) => (
                    <div className="item-card" key={String(chunk.chunk_id ?? chunkIndex)}>
                      <strong>{String(chunk.title)}</strong>
                      <span>
                        {String(chunk.doc_id)} · {String(chunk.version)} · score {String(chunk.score)}
                      </span>
                      <p>{String(chunk.content)}</p>
                      <small>{String(chunk.source)}</small>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Step 时间线" icon={<Activity size={18} />}>
              <div className="timeline">
                {selectedTrace.steps.map((step) => (
                  <div className="timeline-item" key={step.step_id}>
                    <div className="timeline-marker" />
                    <div>
                      <div className="timeline-top">
                        <strong>{step.owner_agent}</strong>
                        <StatusPill value={step.status} />
                      </div>
                      <div className="timeline-meta">
                        {step.step_type} · {step.step_id}
                      </div>
                      {step.error_code && <div className="error-code">{step.error_code}</div>}
                      <details className="step-details">
                        <summary>input / result</summary>
                        <div className="step-detail-grid">
                          <JsonBlock value={step.input} />
                          <JsonBlock value={step.result} />
                        </div>
                      </details>
                      <button
                        className="mini-button compact secondary"
                        type="button"
                        disabled={busy}
                        onClick={() => handleAnnotation("step", step.step_id, "needs_review", "人工标记：该 step 需要复核。")}
                      >
                        标记复核
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Model Prediction" icon={<Brain size={18} />}>
              {selectedTrace.predictions.map((prediction) => (
                <div className="repeated" key={prediction.prediction_id}>
                  <div className="split-row">
                    <strong>{prediction.model_version}</strong>
                    <span>{Math.round(prediction.confidence * 100)}%</span>
                    <StatusPill value={prediction.fallback_used ? "fallback" : "baseline"} />
                  </div>
                  <JsonBlock value={prediction.prediction} />
                  <div className="tag-line">{prediction.decision_impact.join(" · ")}</div>
                  <button
                    className="mini-button compact"
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      handleAnnotation(
                        "prediction",
                        prediction.prediction_id,
                        "wrong_prediction",
                        "人工标记：模型分类或置信度需要复核。",
                      )
                    }
                  >
                    标记错判
                  </button>
                </div>
              ))}
            </Panel>

            <Panel title="Memory Recall" icon={<Database size={18} />}>
              {selectedTrace.memory.map((memory, index) => (
                <div className="repeated" key={`${memory.trace_id}-${index}`}>
                  <div className="split-row">
                    <strong>{memory.mode}</strong>
                    <StatusPill value={memory.status ?? (memory.mock ? "mock" : "live")} />
                    <StatusPill value={memory.fallback_used ? "fallback" : "live"} />
                    <span>{String(memory.usage.estimated_tokens ?? 0)} tokens</span>
                  </div>
                  <div className="tag-line">
                    query: {String(asRecord(memory.request).query ?? "")} · items {String(memory.usage.items_count ?? memory.items.length)}
                  </div>
                  {memory.risk_notes.length > 0 && <div className="warn-line">{memory.risk_notes.join(" · ")}</div>}
                  <p className="context-text">{memory.context_text}</p>
                  <div className="single-input-row">
                    <input
                      aria-label="记忆生命周期治理备注"
                      value={lifecycleComment}
                      onChange={(event) => setLifecycleComment(event.target.value)}
                    />
                  </div>
                  <div className="item-grid">
                    {memory.items.map((item, itemIndex) => (
                      <div className="item-card" key={String(item.memory_id ?? itemIndex)}>
                        <div className="split-row">
                          <strong>{memoryItemId(item)}</strong>
                          <StatusPill value={String(item.status ?? "active")} />
                        </div>
                        <span>
                          {String(item.scope)} · {String(item.layer)} · {String(item.function)}
                        </span>
                        <span>
                          confidence {numberText(item.confidence)} · activation {numberText(item.activation)} · score{" "}
                          {numberText(item.score)}
                        </span>
                        {asStringArray(asRecord(item.impact).labels).length > 0 && (
                          <div className="tag-line">impact: {asStringArray(asRecord(item.impact).labels).join(", ")}</div>
                        )}
                        <p>{String(item.content)}</p>
                        <small>{String(item.why_recalled)}</small>
                        {asStringArray(item.evidence_refs).length > 0 && (
                          <div className="tag-line">evidence: {asStringArray(item.evidence_refs).join(", ")}</div>
                        )}
                        {asStringArray(item.risk_notes).length > 0 && (
                          <div className="warn-line">{asStringArray(item.risk_notes).join(" · ")}</div>
                        )}
                        {asRecordArray(item.evidence_details).length > 0 && (
                          <details className="evidence-details">
                            <summary>证据明细</summary>
                            {asRecordArray(item.evidence_details).map((evidence, evidenceIndex) => (
                              <div className="evidence-row" key={String(evidence.ref ?? evidenceIndex)}>
                                <strong>{String(evidence.ref ?? "evidence")}</strong>
                                <span>{String(evidence.excerpt ?? "")}</span>
                                {evidence.object_uri != null && <small>{String(evidence.object_uri)}</small>}
                              </div>
                            ))}
                          </details>
                        )}
                        <div className="button-row">
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              handleAnnotation(
                                "memory",
                                String(item.memory_id ?? `memory_item_${itemIndex}`),
                                "mis_recall",
                                "人工标记：该记忆召回与当前请求不匹配。",
                              )
                            }
                          >
                            标记误召回
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="纠错"
                            onClick={() => handleMemoryLifecycle(item, "correction")}
                          >
                            <Pencil size={13} />
                            纠错
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="合并证据"
                            onClick={() => handleMemoryLifecycle(item, "merge")}
                          >
                            合并
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="加反证"
                            onClick={() => handleMemoryLifecycle(item, "counter-evidence")}
                          >
                            <ShieldAlert size={13} />
                            加反证
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="冻结"
                            onClick={() => handleMemoryLifecycle(item, "freeze")}
                          >
                            <Snowflake size={13} />
                            冻结
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="解冻"
                            onClick={() => handleMemoryLifecycle(item, "unfreeze")}
                          >
                            解冻
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="衰减"
                            onClick={() => handleMemoryLifecycle(item, "decay")}
                          >
                            衰减
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="软删除"
                            onClick={() => handleMemoryLifecycle(item, "delete")}
                          >
                            <Trash2 size={13} />
                            软删除
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy || !canGovernMemoryItem(item)}
                            title="恢复"
                            onClick={() => handleMemoryLifecycle(item, "restore")}
                          >
                            <RotateCcw size={13} />
                            恢复
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </Panel>

            <Panel title="RAG" icon={<PackageSearch size={18} />}>
              {selectedTrace.rag.map((rag, index) => (
                <div className="item-grid" key={`${rag.trace_id}-${index}`}>
                  {rag.chunks.map((chunk, chunkIndex) => (
                    <div className="item-card" key={String(chunk.chunk_id ?? chunkIndex)}>
                      <strong>{String(chunk.title)}</strong>
                      <span>{String(chunk.doc_id)} · {String(chunk.version)} · score {String(chunk.score)}</span>
                      <p>{String(chunk.content)}</p>
                      <small>{String(chunk.source)}</small>
                      <div className="button-row">
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleAnnotation(
                              "rag_chunk",
                              String(chunk.chunk_id ?? `rag_chunk_${chunkIndex}`),
                              "stale_chunk",
                              "人工标记：该知识片段可能过期。",
                            )
                          }
                        >
                          标记过期
                        </button>
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleAnnotation(
                              "rag_chunk",
                              String(chunk.chunk_id ?? `rag_chunk_${chunkIndex}`),
                              "low_quality",
                              "人工标记：该知识片段质量不足。",
                            )
                          }
                        >
                          标记低质
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ))}
            </Panel>

            <Panel title="Tool / 商品候选" icon={<Wrench size={18} />}>
              <div className="tool-grid">
                {selectedTrace.tools.map((tool) => (
                  <div className="tool-row" key={tool.tool_call_id}>
                    <div>
                      <strong>{tool.tool_name}</strong>
                      <span>{tool.idempotency_key}</span>
                      <span>
                        {tool.agent_id} · timeout {tool.timeout_ms}ms
                      </span>
                      <div className="button-row">
                        <StatusPill value={tool.risk_level} />
                        <StatusPill value={tool.approval_required ? "approval_required" : "auto_allowed"} />
                      </div>
                      {tool.audit_log_id && <small>audit: {tool.audit_log_id}</small>}
                    </div>
                    <StatusPill value={tool.status} />
                    <details className="evidence-details">
                      <summary>payload / permission</summary>
                      <JsonBlock value={{ payload: tool.payload, permission: tool.permission, error_code: tool.error_code }} />
                    </details>
                    <JsonBlock value={tool.result} />
                  </div>
                ))}
              </div>
              <div className="candidate-grid">
                {(selectedTrace.response.recommendations ?? []).map((candidate) => (
                  <div className="candidate-card" key={candidate.sku_id}>
                    <div>
                      <strong>{candidate.title}</strong>
                      <span>{candidate.merchant_name}</span>
                    </div>
                    <div className="candidate-stats">
                      <span>¥{candidate.price}</span>
                      <span>{candidate.delivery_minutes}min</span>
                      <span>stock {candidate.stock}</span>
                    </div>
                    <p>{candidate.reasons.join("；")}</p>
                    <button className="mini-button" type="button" disabled={busy} onClick={() => handleCreateOrder(candidate.sku_id)}>
                      创建订单草案
                    </button>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Order / Fulfillment" icon={<ShoppingCart size={18} />}>
              {selectedTrace.order_drafts.length === 0 ? (
                <div className="empty-state">暂无订单草案。可从商品候选创建。</div>
              ) : (
                <div className="item-grid">
                  {selectedTrace.order_drafts.map((order) => (
                    <div className="item-card" key={order.order_id}>
                      <strong>{order.title}</strong>
                      <span>{order.order_id}</span>
                      <span>
                        {order.status} · {order.fulfillment_status} · ¥{order.total_price}
                      </span>
                      <div className="button-row">
                        <button className="mini-button" type="button" disabled={busy} onClick={() => handleFulfillment(order.order_id, "fulfilled")}>
                          <Truck size={14} /> 履约成功
                        </button>
                        <button className="mini-button secondary" type="button" disabled={busy} onClick={() => handleFulfillment(order.order_id, "delayed")}>
                          履约延迟
                        </button>
                        <button className="mini-button secondary" type="button" disabled={busy} onClick={() => handleSuggestRefund(order.order_id)}>
                          退款建议
                        </button>
                      </div>
                      <div className="feedback-row compact">
                        <input value={afterSalesText} onChange={(event) => setAfterSalesText(event.target.value)} />
                        <button type="button" disabled={busy} onClick={() => handleAfterSales(order.order_id)}>
                          售后
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {selectedTrace.fulfillment_events.map((event) => (
                <div className="repeated" key={event.event_id}>
                  <div className="split-row">
                    <strong>{event.status}</strong>
                    <StatusPill value={event.memory_write_status} />
                    <span>{event.order_id}</span>
                  </div>
                  <p>{event.note}</p>
                  <MemoryWritebackDetails value={event.memory_result} />
                </div>
              ))}
            </Panel>

            <Panel title="After Sales" icon={<LifeBuoy size={18} />}>
              {selectedTrace.after_sales.length === 0 ? (
                <div className="empty-state">暂无售后记录。</div>
              ) : (
                selectedTrace.after_sales.map((ticket) => (
                  <div className="repeated" key={ticket.ticket_id}>
                    <div className="split-row">
                      <strong>{ticket.issue_type}</strong>
                      <StatusPill value={ticket.status} />
                      <StatusPill value={ticket.risk_level} />
                      <StatusPill value={ticket.memory_write_status} />
                    </div>
                    <p>{ticket.recommendation}</p>
                    <div className="tag-line">evidence: {ticket.evidence_refs.join(", ")}</div>
                    <MemoryWritebackDetails value={ticket.memory_result} />
                  </div>
                ))
              )}
            </Panel>

            <Panel title="Merchant Ops" icon={<Store size={18} />}>
              {selectedTrace.merchant_drafts.length === 0 &&
              selectedTrace.merchant_campaigns.length === 0 &&
              selectedTrace.merchant_campaign_effects.length === 0 ? (
                <div className="empty-state">暂无商家运营记录。左侧可生成草稿或活动建议。</div>
              ) : (
                <>
                  {selectedTrace.merchant_drafts.map((draft) => (
                    <div className="repeated" key={draft.draft_id}>
                      <div className="split-row">
                        <strong>{draft.title}</strong>
                        <StatusPill value={draft.status} />
                        <StatusPill value={draft.memory_write_status} />
                      </div>
                      <div className="tag-line">{draft.tags.join(" · ")}</div>
                      <ul className="simple-list">
                        {draft.selling_points.map((point) => (
                          <li key={point}>{point}</li>
                        ))}
                      </ul>
                      <MemoryWritebackDetails value={draft.memory_result} />
                    </div>
                  ))}
                  {selectedTrace.merchant_campaigns.map((campaign) => (
                    <div className="repeated" key={campaign.campaign_id}>
                      <div className="split-row">
                        <strong>{campaign.title}</strong>
                        <StatusPill value={campaign.status} />
                        <StatusPill value={campaign.memory_write_status} />
                      </div>
                      <p>
                        {campaign.goal} · {campaign.audience} · {campaign.offer}
                      </p>
                      <div className="tag-line">channels: {campaign.channels.join(", ")}</div>
                      <MemoryWritebackDetails value={campaign.memory_result} />
                      <div className="button-row">
                        <button
                          className="mini-button compact"
                          type="button"
                          disabled={busy || campaign.status === "completed"}
                          onClick={() => handleCampaignEffect(campaign.campaign_id)}
                        >
                          记录效果
                        </button>
                      </div>
                    </div>
                  ))}
                  {selectedTrace.merchant_campaign_effects.map((effect) => (
                    <div className="repeated" key={effect.effect_id}>
                      <div className="split-row">
                        <strong>活动效果</strong>
                        <StatusPill value={effect.status} />
                        <StatusPill value={effect.memory_write_status} />
                      </div>
                      <span>
                        impressions {effect.impressions} · conversions {effect.conversions} · CR{" "}
                        {(effect.conversion_rate * 100).toFixed(2)}% · ROI {effect.roi.toFixed(2)}
                      </span>
                      <p>{effect.recommendation}</p>
                      <MemoryWritebackDetails value={effect.memory_result} />
                    </div>
                  ))}
                </>
              )}
            </Panel>

            <Panel title="Platform Governance" icon={<ShieldCheck size={18} />}>
              {selectedTrace.platform_governance.length === 0 ? (
                <div className="empty-state">暂无平台治理记录。左侧可生成治理策略。</div>
              ) : (
                <div className="item-grid">
                  {selectedTrace.platform_governance.map((decision) => (
                    <div className="item-card" key={decision.governance_id}>
                      <div className="split-row">
                        <strong>{decision.governance_type}</strong>
                        <StatusPill value={decision.status} />
                        <StatusPill value={decision.risk_level} />
                        <StatusPill value={decision.memory_write_status} />
                        {decision.approval_required && <StatusPill value="approval_required" />}
                      </div>
                      <span>
                        {decision.target_scope} · {decision.target_ref} · {decision.operator_id}
                      </span>
                      <p>{decision.proposal}</p>
                      {decision.action_items.length > 0 && (
                        <ul className="simple-list">
                          {decision.action_items.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      )}
                      {decision.evidence_refs.length > 0 && (
                        <div className="tag-line">evidence: {decision.evidence_refs.join(", ")}</div>
                      )}
                      <details className="evidence-details">
                        <summary>shared memory candidate</summary>
                        <JsonBlock value={decision.memory_result ?? { status: decision.memory_write_status }} />
                      </details>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Decision" icon={<ShieldCheck size={18} />}>
              {selectedTrace.decisions.map((decision) => (
                <div className="repeated" key={decision.decision_id}>
                  <strong>{decision.strategy}</strong>
                  <p>{decision.explanation}</p>
                  <div className="tag-line">selected: {decision.selected_candidate_ids.join(", ")}</div>
                  {decision.fallback_reasons.length > 0 && (
                    <div className="warn-line">{decision.fallback_reasons.join(" · ")}</div>
                  )}
                  <button
                    className="mini-button compact"
                    type="button"
                    disabled={busy}
                    onClick={() => handleAnnotation("decision", decision.decision_id, "bad_case", "人工标记：该决策样本需要进入坏例集。")}
                  >
                    标记坏例
                  </button>
                </div>
              ))}
            </Panel>

            <Panel title="Debug / Evaluation" icon={<Bug size={18} />}>
              <div className="ops-toolbar">
                <button className="mini-button" type="button" disabled={busy} onClick={handleRefreshOps}>
                  <RefreshCw size={14} />
                  刷新运维数据
                </button>
                {authContext && (
                  <span className="inline-success">
                    {authContext.role}: {authContext.operator_id} · {authContext.permissions.length} permissions
                  </span>
                )}
                {lastAnnotation && (
                  <span className="inline-success">
                    已标注 {lastAnnotation.target_type}: {lastAnnotation.target_id}
                  </span>
                )}
                {lastStepRetry && (
                  <span className="inline-success">
                    retry {lastStepRetry.status}: {lastStepRetry.step_id} · count {lastStepRetry.retry_count}
                  </span>
                )}
                {lastReviewDecision && (
                  <span className="inline-success">
                    review {lastReviewDecision.status}: {lastReviewDecision.target_id}
                  </span>
                )}
                {lastGovernance && (
                  <span className="inline-success">
                    memory {lastGovernance.action}: {lastGovernance.memory_id}
                  </span>
                )}
                {lastLifecycle && (
                  <span className="inline-success">
                    lifecycle {lastLifecycle.action}: {lastLifecycle.memory_id} · v{lastLifecycle.version}
                  </span>
                )}
              </div>

              <div className="section-label">
                <ClipboardCheck size={15} />
                Evaluation
              </div>
              {!evaluation ? (
                <div className="empty-state">暂无评估摘要。</div>
              ) : (
                <>
                  <div className="metric-grid">
                    <div>
                      <span>样本数</span>
                      <strong>{evaluation.sample_count}</strong>
                    </div>
                    {Object.entries(evaluation.metrics).map(([name, value]) => (
                      <div key={name}>
                        <span>{name}</span>
                        <strong>{typeof value === "number" ? value.toFixed(3) : String(value)}</strong>
                      </div>
                    ))}
                  </div>
                  <div className="tag-line">models: {evaluation.model_versions.join(", ") || "n/a"}</div>
                  <div className="tag-line">bad cases: {evaluation.bad_case_refs.join(", ") || "n/a"}</div>
                </>
              )}

              <div className="section-label">
                <Brain size={15} />
                Training Samples
              </div>
              {!trainingDataset ? (
                <div className="empty-state">暂无训练数据集摘要。</div>
              ) : (
                <>
                  <div className="metric-grid">
                    <div>
                      <span>train</span>
                      <strong>{trainingDataset.sample_counts.train ?? 0}</strong>
                    </div>
                    <div>
                      <span>validation</span>
                      <strong>{trainingDataset.sample_counts.validation ?? 0}</strong>
                    </div>
                    <div>
                      <span>test</span>
                      <strong>{trainingDataset.sample_counts.test ?? 0}</strong>
                    </div>
                    <div>
                      <span>bad cases</span>
                      <strong>{trainingDataset.bad_case_refs.length}</strong>
                    </div>
                  </div>
                  <div className="tag-line">
                    {trainingDataset.dataset_version_id} · labels {JSON.stringify(trainingDataset.label_counts)}
                  </div>
                </>
              )}
              {trainingSamples.length === 0 ? (
                <div className="empty-state">暂无训练样本。运行一次链路后会生成 trace-derived 样本。</div>
              ) : (
                <>
                  <div className="feedback-row compact">
                    <input value={trainingLabelComment} onChange={(event) => setTrainingLabelComment(event.target.value)} />
                    <button type="button" disabled={busy} onClick={() => handleLabelTrainingSample(trainingSamples[0])}>
                      打标
                    </button>
                  </div>
                  <div className="review-grid">
                    {trainingSamples.slice(0, 6).map((sample) => (
                      <div className="item-card" key={sample.sample_id}>
                        <div className="split-row">
                          <strong>{sample.task_family}</strong>
                          <StatusPill value={sample.split} />
                          <StatusPill value={sample.metadata.risk_level ? String(sample.metadata.risk_level) : "normal"} />
                        </div>
                        <span>{sample.sample_id}</span>
                        <span>{sample.trace_id}</span>
                        <p>{String(sample.input.text ?? sample.input.content ?? sample.source_ref)}</p>
                        <div className="tag-line">
                          predictions: {asStringArray(asRecord(sample.features).prediction_ids).join(", ") || "n/a"}
                        </div>
                        <div className="tag-line">labels: {sample.labels.map((label) => label.label_type).join(", ") || "n/a"}</div>
                        <div className="button-row">
                          <button
                            className="mini-button compact"
                            type="button"
                            disabled={busy}
                            onClick={() => handleLabelTrainingSample(sample)}
                          >
                            标记 bad case
                          </button>
                          <button
                            className="mini-button compact secondary"
                            type="button"
                            disabled={busy}
                            onClick={() => refreshTraces(sample.trace_id)}
                          >
                            打开 trace
                          </button>
                        </div>
                        <details className="evidence-details">
                          <summary>sample payload</summary>
                          <JsonBlock value={{ label: sample.label, features: sample.features, labels: sample.labels }} />
                        </details>
                      </div>
                    ))}
                  </div>
                </>
              )}

              <div className="section-label">
                <Server size={15} />
                Agent Health
              </div>
              {agentHealth.length === 0 ? (
                <div className="empty-state">暂无 agent 执行数据。</div>
              ) : (
                <div className="health-grid">
                  {agentHealth.map((agent) => (
                    <div className="item-card" key={agent.agent_id}>
                      <div className="split-row">
                        <strong>{agent.agent_id}</strong>
                        <StatusPill value={agent.status} />
                      </div>
                      <span>
                        steps {agent.step_count} · success {(agent.success_rate * 100).toFixed(1)}% · avg{" "}
                        {agent.avg_latency_ms}ms
                      </span>
                      <span>
                        succeeded {agent.succeeded} · degraded {agent.degraded} · failed {agent.failed}
                      </span>
                      {agent.recent_errors.length > 0 && <JsonBlock value={agent.recent_errors} />}
                    </div>
                  ))}
                </div>
              )}

              <div className="section-label">
                <ShieldCheck size={15} />
                Human Review
              </div>
              {reviewItems.length === 0 ? (
                <div className="empty-state">暂无待人工审核事项。</div>
              ) : (
                <div className="review-grid">
                  {reviewItems.map((item) => (
                    <div className="item-card" key={item.review_key}>
                      <div className="split-row">
                        <strong>{item.target_type}</strong>
                        <StatusPill value={item.status} />
                        <StatusPill value={item.risk_level} />
                      </div>
                      <span>{item.trace_id}</span>
                      <p>{item.summary}</p>
                      {item.evidence_refs.length > 0 && <div className="tag-line">evidence: {item.evidence_refs.join(", ")}</div>}
                      <div className="feedback-row compact">
                        <input value={reviewComment} onChange={(event) => setReviewComment(event.target.value)} />
                        <button type="button" disabled={busy} onClick={() => handleResolveReview(item, "approve")}>
                          通过
                        </button>
                      </div>
                      <div className="button-row">
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy}
                          onClick={() => handleResolveReview(item, "reject")}
                        >
                          驳回
                        </button>
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy}
                          onClick={() => handleResolveReview(item, "escalate")}
                        >
                          升级
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="section-label">
                <Database size={15} />
                Memory Governance
              </div>
              {sharedCandidates.length === 0 ? (
                <div className="empty-state">暂无共享记忆候选。</div>
              ) : (
                <div className="review-grid">
                  {sharedCandidates.map((candidate) => (
                    <div className="item-card" key={candidate.memory_id}>
                      <div className="split-row">
                        <strong>{candidate.scope}</strong>
                        <StatusPill value={candidate.review_status} />
                        <StatusPill value={candidate.status} />
                      </div>
                      <span>
                        evidence {candidate.evidence_count} · contradictions {candidate.contradiction_count} · confidence{" "}
                        {candidate.confidence.toFixed(2)}
                      </span>
                      <p>{candidate.content}</p>
                      {candidate.evidence_refs.length > 0 && <div className="tag-line">evidence: {candidate.evidence_refs.join(", ")}</div>}
                      <div className="feedback-row compact">
                        <input value={governanceComment} onChange={(event) => setGovernanceComment(event.target.value)} />
                        <button
                          type="button"
                          disabled={busy || candidate.review_status === "approved"}
                          onClick={() => handleGovernMemory(candidate.memory_id, "approve")}
                        >
                          通过
                        </button>
                      </div>
                      <div className="button-row">
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy || candidate.review_status === "rejected"}
                          onClick={() => handleGovernMemory(candidate.memory_id, "reject")}
                        >
                          驳回
                        </button>
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy || candidate.review_status === "frozen"}
                          onClick={() => handleGovernMemory(candidate.memory_id, "freeze")}
                        >
                          冻结
                        </button>
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy || candidate.review_status === "escalated"}
                          onClick={() => handleGovernMemory(candidate.memory_id, "escalate")}
                        >
                          升级
                        </button>
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy || candidate.review_status === "pending"}
                          onClick={() => handleGovernMemory(candidate.memory_id, "rollback")}
                        >
                          回滚
                        </button>
                      </div>
                      <details className="evidence-details">
                        <summary>governance metadata</summary>
                        <JsonBlock value={candidate.metadata} />
                      </details>
                    </div>
                  ))}
                </div>
              )}

              <div className="section-label">
                <AlertTriangle size={15} />
                DLQ
              </div>
              {dlqItems.length === 0 ? (
                <div className="empty-state">暂无失败 trace。</div>
              ) : (
                <div className="tool-grid">
                  {dlqItems.map((item, itemIndex) => (
                    <div className="tool-row" key={String(item.trace_id ?? itemIndex)}>
                      <div className="split-row">
                        <strong>{String(item.trace_id ?? "unknown_trace")}</strong>
                        <StatusPill value={String(item.replayable ?? false) === "true" ? "replayable" : "blocked"} />
                      </div>
                      <div className="tag-line">
                        step: {String(item.original_message_id ?? "unknown_step")} · retries {String(item.retry_count ?? 0)}
                      </div>
                      <div className="button-row">
                        <button
                          className="mini-button compact secondary"
                          type="button"
                          disabled={busy || String(item.replayable ?? false) !== "true"}
                          onClick={() =>
                            handleRetryStep(String(item.task_id ?? ""), String(item.original_message_id ?? ""), true)
                          }
                        >
                          dry-run retry
                        </button>
                        <button
                          className="mini-button compact"
                          type="button"
                          disabled={busy || String(item.replayable ?? false) !== "true"}
                          onClick={() =>
                            handleRetryStep(String(item.task_id ?? ""), String(item.original_message_id ?? ""), false)
                          }
                        >
                          入队重试
                        </button>
                      </div>
                      <JsonBlock value={item} />
                    </div>
                  ))}
                </div>
              )}

              <div className="section-label">
                <ClipboardCheck size={15} />
                当前 Trace 审计
              </div>
              {(selectedTrace.audit_logs ?? []).length === 0 ? (
                <div className="empty-state">暂无审计记录。</div>
              ) : (
                <div className="annotation-list">
                  {selectedTrace.audit_logs.map((audit) => (
                    <div className="annotation-row" key={audit.audit_id}>
                      <div>
                        <strong>{audit.action}</strong>
                        <span>
                          {audit.actor_id} · {audit.target_type}:{audit.target_id}
                        </span>
                      </div>
                      <JsonBlock value={audit.payload} />
                    </div>
                  ))}
                </div>
              )}

              <div className="section-label">
                <Bug size={15} />
                当前 Trace 标注
              </div>
              {(selectedTrace.annotations ?? []).length === 0 ? (
                <div className="empty-state">暂无人工标注。</div>
              ) : (
                <div className="annotation-list">
                  {selectedTrace.annotations.map((annotation) => (
                    <div className="annotation-row" key={annotation.annotation_id}>
                      <div>
                        <strong>{annotation.label}</strong>
                        <span>
                          {annotation.target_type} · {annotation.target_id}
                        </span>
                      </div>
                      <p>{annotation.comment || "无备注"}</p>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Feedback" icon={<CheckCircle2 size={18} />}>
              <div className="feedback-row">
                <select value={feedbackType} onChange={(event) => setFeedbackType(event.target.value)}>
                  <option value="accepted">accepted</option>
                  <option value="rejected">rejected</option>
                  <option value="modified">modified</option>
                </select>
                <input value={feedbackText} onChange={(event) => setFeedbackText(event.target.value)} />
                <button type="button" disabled={busy} onClick={handleFeedback}>
                  提交反馈
                </button>
              </div>
              {lastFeedback && <div className="success-state">最新反馈写回状态：{lastFeedback.memory_write_status}</div>}
              {selectedTrace.feedback.map((feedback) => (
                <div className="feedback-event" key={feedback.feedback_id}>
                  <strong>{feedback.feedback_type}</strong>
                  <span>{feedback.memory_write_status}</span>
                  <p>{feedback.content}</p>
                  {(() => {
                    const memoryResult = asRecord(feedback.memory_result);
                    const response = asRecord(memoryResult.response);
                    const generated = asRecord(response.generated_memory);
                    const nodes = asRecordArray(generated.nodes);
                    const atoms = asRecordArray(generated.atoms);
                    return (
                      <>
                        <div className="tag-line">
                          write: {String(memoryResult.status ?? feedback.memory_write_status)} · mock{" "}
                          {String(memoryResult.mock ?? false)}
                        </div>
                        {nodes.length > 0 && (
                          <div className="item-grid">
                            {nodes.map((node, nodeIndex) => (
                              <div className="item-card" key={`${feedback.feedback_id}-node-${nodeIndex}`}>
                                <strong>{String(node.memory_id ?? node.node_id ?? "memory_node")}</strong>
                                <span>
                                  {String(node.operation ?? "created")} · {String(node.scope ?? "private")} ·{" "}
                                  {String(node.layer ?? "E")} · {String(node.function ?? "experience")}
                                </span>
                                <span>confidence {numberText(node.confidence)}</span>
                                {node.content != null && <p>{String(node.content)}</p>}
                              </div>
                            ))}
                          </div>
                        )}
                        {atoms.length > 0 && (
                          <div className="tag-line">
                            atoms: {atoms.map((atom) => String(atom.content ?? "")).filter(Boolean).join(" / ")}
                          </div>
                        )}
                      </>
                    );
                  })()}
                  <JsonBlock value={feedback.memory_result} />
                </div>
              ))}
            </Panel>
          </>
        )}
      </section>
    </main>
  );
}
