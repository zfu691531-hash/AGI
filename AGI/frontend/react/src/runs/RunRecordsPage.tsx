import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Clock3,
  FilterX,
  RefreshCw,
  Route,
  Search,
  Timer,
} from 'lucide-react';
import { listRunRecords } from '../api/client';
import { formatAgentTrace } from '../chat/runtime';
import type {
  RunRecord,
  RunRecordFilters,
  RunRecordPage,
  RunRecordSort,
  RunRecordStatus,
} from '../types';

const PAGE_SIZE = 30;
const EMPTY_PAGE: RunRecordPage = {
  items: [],
  total: 0,
  summary: { total: 0, success: 0, failed: 0, pending_confirmation: 0, attention: 0 },
  evaluation: {
    total: 0,
    completed: 0,
    success: 0,
    failed: 0,
    pending_confirmation: 0,
    attention: 0,
    success_rate: null,
    duration_sample_count: 0,
    average_duration_ms: null,
    p95_duration_ms: null,
    source_runs: 0,
    source_rate: null,
    step_runs: 0,
    step_rate: null,
  },
  facets: { routes: [], route_stats: [] },
};

const ROUTE_LABELS: Record<string, string> = {
  agent_loop: 'Agent 协作',
  blocked: '已阻止',
  cloud_fast: '云端快速回答',
  cloud_search: '联网检索',
  local_fallback: '本地回退',
  local_tool: '本地工具',
  mcp_tool: 'MCP 工具',
};

function routeLabel(route?: string) {
  return route ? ROUTE_LABELS[route] || route : '路线未记录';
}

function durationOf(item: RunRecord) {
  return item.duration_ms ?? item.runtime.duration_ms;
}

function formatDuration(value?: number) {
  if (value == null) return '耗时未记录';
  if (value < 1000) return `${value} ms`;
  return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} 秒`;
}

function formatRate(value: number | null) {
  return value == null ? '—' : `${Math.round(value * 100)}%`;
}

function formatRunTime(value?: string) {
  if (!value) return '时间未记录';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '时间未记录';
  return new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

function dateGroup(value?: string) {
  if (!value) return '时间未记录';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '时间未记录';
  const today = new Date();
  const runDay = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  if (runDay === todayStart) return '今天';
  if (runDay === todayStart - 86400000) return '昨天';
  return new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' }).format(date);
}

function statusMeta(status?: string) {
  if (status === 'failed') return { label: '失败', className: 'failed', icon: <CircleAlert size={16} /> };
  if (status === 'pending_confirmation') return { label: '待确认', className: 'pending', icon: <Clock3 size={16} /> };
  return { label: '成功', className: 'success', icon: <CheckCircle2 size={16} /> };
}

function groupedRuns(items: RunRecord[], sort: RunRecordSort) {
  if (sort === 'attention') {
    const attention = items.filter((item) => item.status === 'failed' || item.status === 'pending_confirmation');
    const other = items.filter((item) => item.status !== 'failed' && item.status !== 'pending_confirmation');
    return [
      ...(attention.length ? [{ key: 'attention', label: '需要处理', hint: '失败和等待确认的运行', items: attention }] : []),
      ...(other.length ? [{ key: 'other', label: '其他运行', hint: '最近完成的运行', items: other }] : []),
    ];
  }
  if (sort === 'duration_desc') {
    return [{ key: 'duration', label: '按耗时排序', hint: '耗时较长的运行排在前面', items }];
  }
  const groups = new Map<string, RunRecord[]>();
  items.forEach((item) => {
    const label = dateGroup(item.created_at);
    groups.set(label, [...(groups.get(label) || []), item]);
  });
  return [...groups.entries()].map(([label, records]) => ({
    key: label,
    label,
    hint: `${records.length} 次运行`,
    items: records,
  }));
}

export function RunRecordsPage({
  currentSessionId,
  onNavigate,
}: {
  currentSessionId?: string;
  onNavigate: (path: string) => void;
}) {
  const [filters, setFilters] = useState<RunRecordFilters>({
    sort: 'attention',
    limit: PAGE_SIZE,
    offset: 0,
  });
  const [searchDraft, setSearchDraft] = useState('');
  const [page, setPage] = useState<RunRecordPage>(EMPTY_PAGE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    listRunRecords(filters)
      .then((nextPage) => {
        if (active) {
          const success = nextPage.items.filter((item) => item.status === 'success').length;
          const failed = nextPage.items.filter((item) => item.status === 'failed').length;
          const pending = nextPage.items.filter((item) => item.status === 'pending_confirmation').length;
          setPage({
            ...nextPage,
            summary: nextPage.summary ?? {
              total: nextPage.total,
              success,
              failed,
              pending_confirmation: pending,
              attention: failed + pending,
            },
            evaluation: nextPage.evaluation ?? EMPTY_PAGE.evaluation,
            facets: nextPage.facets ?? { routes: [], route_stats: [] },
          });
        }
      })
      .catch((caught) => {
        if (active) setError(caught instanceof Error ? caught.message : '读取运行记录失败');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [filters, reloadKey]);

  const updateFilters = (patch: Partial<RunRecordFilters>) => {
    setFilters((current) => ({ ...current, ...patch, offset: 0 }));
  };
  const statusFilter = filters.attention ? 'attention' : filters.status || '';
  const hasFilters = Boolean(
    filters.status || filters.attention || filters.route || filters.session_uuid || filters.q,
  );
  const sort = filters.sort || 'attention';
  const offset = filters.offset || 0;
  const resultStart = page.total === 0 ? 0 : offset + 1;
  const resultEnd = Math.min(offset + PAGE_SIZE, page.total);

  const submitSearch = (event: FormEvent) => {
    event.preventDefault();
    updateFilters({ q: searchDraft.trim() || undefined });
  };
  const clearFilters = () => {
    setSearchDraft('');
    setFilters({ sort, limit: PAGE_SIZE, offset: 0 });
  };

  return (
    <main className="workbench-page runs-page">
      <header className="workbench-hero runs-hero">
        <div>
          <p className="eyebrow">质量、性能与执行观察</p>
          <h1>运行评估</h1>
          <p>用真实运行样本评估 Sophie 的可靠性、响应性能、路线选择与执行质量。</p>
        </div>
        <button type="button" onClick={() => setReloadKey((value) => value + 1)}>
          <RefreshCw size={15} />刷新
        </button>
      </header>

      <section className="run-evaluation" aria-labelledby="run-evaluation-title">
        <header className="evaluation-heading">
          <div>
            <h2 id="run-evaluation-title">可靠性与性能</h2>
            <p>{filters.session_uuid ? '当前对话的全部可见运行' : '全部可见运行'}，不受下方明细筛选影响。</p>
          </div>
          <span>{page.evaluation.duration_sample_count} / {page.evaluation.total} 条包含耗时</span>
        </header>
        <div className="run-metrics-grid">
          <button
            type="button"
            className={!filters.status && !filters.attention ? 'active' : ''}
            onClick={() => updateFilters({ status: undefined, attention: undefined })}
          >
            <span>总运行</span>
            <strong>{page.evaluation.total}</strong>
            <small>当前评估样本</small>
          </button>
          <button
            type="button"
            className={filters.status === 'success' ? 'active positive' : 'positive'}
            onClick={() => updateFilters({ status: 'success', attention: undefined })}
          >
            <span>成功率</span>
            <strong>{formatRate(page.evaluation.success_rate)}</strong>
            <small>{page.evaluation.success} / {page.evaluation.completed} 次已结束运行</small>
          </button>
          <button
            type="button"
            className={filters.status === 'failed' ? 'active' : ''}
            onClick={() => updateFilters({ status: 'failed', attention: undefined })}
          >
            <span>失败</span>
            <strong>{page.evaluation.failed}</strong>
            <small>运行已报告错误</small>
          </button>
          <button
            type="button"
            className={filters.status === 'pending_confirmation' ? 'active' : ''}
            onClick={() => updateFilters({ status: 'pending_confirmation', attention: undefined })}
          >
            <span>待确认</span>
            <strong>{page.evaluation.pending_confirmation}</strong>
            <small>等待用户决定</small>
          </button>
          <article>
            <span>平均耗时</span>
            <strong>{formatDuration(page.evaluation.average_duration_ms ?? undefined)}</strong>
            <small>{page.evaluation.duration_sample_count} 条有效样本</small>
          </article>
          <article>
            <span>P95 耗时</span>
            <strong>{formatDuration(page.evaluation.p95_duration_ms ?? undefined)}</strong>
            <small>{page.evaluation.duration_sample_count} 条耗时样本的 95 分位</small>
          </article>
          <article>
            <span>来源记录率</span>
            <strong>{formatRate(page.evaluation.source_rate)}</strong>
            <small>{page.evaluation.source_runs} / {page.evaluation.total} 次运行</small>
          </article>
          <article>
            <span>步骤记录率</span>
            <strong>{formatRate(page.evaluation.step_rate)}</strong>
            <small>{page.evaluation.step_runs} / {page.evaluation.total} 次运行</small>
          </article>
        </div>
        <p className="evaluation-definition">
          成功率只统计成功或失败的已结束运行；待确认不进入分母。耗时指标只使用已记录且非负的总耗时。
        </p>
      </section>

      <section className="route-evaluation" aria-labelledby="route-evaluation-title">
        <header className="evaluation-heading">
          <div><h2 id="route-evaluation-title">路线分布</h2><p>比较各执行路线的使用量、结果与平均耗时。</p></div>
          {filters.route && <button type="button" onClick={() => updateFilters({ route: undefined })}>查看全部路线</button>}
        </header>
        {page.facets.route_stats.length ? (
          <div className="route-stat-list">
            {page.facets.route_stats.map((stat) => (
              <button
                key={stat.route}
                type="button"
                className={filters.route === stat.route ? 'active' : ''}
                onClick={() => updateFilters({ route: filters.route === stat.route ? undefined : stat.route })}
              >
                <span className="route-stat-name"><strong>{routeLabel(stat.route)}</strong><small>{stat.route}</small></span>
                <span className="route-stat-bar" aria-hidden="true"><i style={{ width: `${Math.max(3, stat.share * 100)}%` }} /></span>
                <span className="route-stat-value"><strong>{stat.count}</strong><small>{formatRate(stat.share)}</small></span>
                <span className="route-stat-meta">成功 {stat.success} · 失败 {stat.failed} · 平均 {formatDuration(stat.average_duration_ms ?? undefined)}（{stat.duration_sample_count} 个耗时样本）</span>
              </button>
            ))}
          </div>
        ) : <p className="muted-copy">还没有足够的路线数据。</p>}
      </section>

      <section className="run-log-section" aria-labelledby="run-log-title">
        <header className="evaluation-heading">
          <div><h2 id="run-log-title">运行明细</h2><p>用于定位异常和追溯一次具体任务。</p></div>
          <button
            type="button"
            className={filters.attention ? 'active attention' : 'attention'}
            onClick={() => updateFilters({ attention: true, status: undefined })}
          >
            需关注 {page.summary.attention}
          </button>
        </header>
      </section>

      <section className="run-controls" aria-label="筛选运行记录">
        <form className="run-search" role="search" onSubmit={submitSearch}>
          <Search size={16} />
          <label className="sr-only" htmlFor="run-search-input">搜索运行</label>
          <input
            id="run-search-input"
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            placeholder="搜索回答、运行 ID、会话、路线或错误"
          />
          <button type="submit">搜索</button>
        </form>
        <div className="run-filter-grid">
          <label>
            <span>结果</span>
            <select
              value={statusFilter}
              onChange={(event) => {
                const value = event.target.value;
                updateFilters({
                  attention: value === 'attention' ? true : undefined,
                  status: value && value !== 'attention' ? value as RunRecordStatus : undefined,
                });
              }}
            >
              <option value="">全部结果</option>
              <option value="attention">需关注</option>
              <option value="failed">失败</option>
              <option value="pending_confirmation">待确认</option>
              <option value="success">成功</option>
            </select>
          </label>
          <label>
            <span>路线</span>
            <select value={filters.route || ''} onChange={(event) => updateFilters({ route: event.target.value || undefined })}>
              <option value="">全部路线</option>
              {page.facets.routes.map((route) => <option key={route} value={route}>{routeLabel(route)} · {route}</option>)}
            </select>
          </label>
          <label>
            <span>排序</span>
            <select value={sort} onChange={(event) => updateFilters({ sort: event.target.value as RunRecordSort })}>
              <option value="attention">需关注优先</option>
              <option value="newest">最新运行</option>
              <option value="oldest">最早运行</option>
              <option value="duration_desc">耗时从长到短</option>
            </select>
          </label>
          {currentSessionId && (
            <label className="run-session-filter">
              <input
                type="checkbox"
                checked={filters.session_uuid === currentSessionId}
                onChange={(event) => updateFilters({ session_uuid: event.target.checked ? currentSessionId : undefined })}
              />
              <span>只看当前对话</span>
            </label>
          )}
          {hasFilters && <button className="clear-run-filters" type="button" onClick={clearFilters}><FilterX size={15} />清除筛选</button>}
        </div>
      </section>

      <div className="run-results-heading">
        <div>
          <h2>{filters.attention ? '需要你关注的运行' : '运行列表'}</h2>
          <p>{page.total ? `显示 ${resultStart}–${resultEnd}，共 ${page.total} 条匹配记录` : '没有匹配记录'}</p>
        </div>
        {filters.q && <span>关键词：{filters.q}</span>}
      </div>

      {loading ? (
        <div className="workbench-empty">正在读取真实运行记录…</div>
      ) : error ? (
        <div className="inline-error">
          <CircleAlert size={18} />
          <span>{error}</span>
          <button type="button" onClick={() => setReloadKey((value) => value + 1)}>重试</button>
        </div>
      ) : page.items.length === 0 ? (
        <div className="workbench-empty">
          <Clock3 size={28} />
          <h2>{hasFilters ? '没有符合条件的运行' : '还没有可查看的记录'}</h2>
          <p>{hasFilters ? '换个关键词或清除筛选后再看。' : '完成一次 Sophie 请求后，真实路线和结果会出现在这里。'}</p>
          {hasFilters && <button className="quiet-button" type="button" onClick={clearFilters}>清除筛选</button>}
        </div>
      ) : (
        <div className="run-groups">
          {groupedRuns(page.items, sort).map((group) => (
            <section className="run-group" key={group.key}>
              <header>
                <div><h3>{group.label}</h3><p>{group.hint}</p></div>
                <span>{group.items.length}</span>
              </header>
              <div className="run-list">
                {group.items.map((item) => {
                  const status = statusMeta(item.status);
                  const agent = formatAgentTrace(item.runtime);
                  const stepCount = item.runtime.steps?.length || 0;
                  const sourceCount = item.runtime.sources?.length || 0;
                  return (
                    <button
                      className={`run-card run-card-${status.className}`}
                      key={item.message_uuid}
                      type="button"
                      onClick={() => onNavigate(`/runs/${item.message_uuid}`)}
                    >
                      <span className={`run-status ${status.className}`}>{status.icon}<b>{status.label}</b></span>
                      <span className="run-copy">
                        <strong>{item.content || '本次回答没有文本摘要'}</strong>
                        {item.status === 'pending_confirmation' && <span className="run-attention-copy">等待你的确认后才会执行</span>}
                        <small>
                          <span title={item.runtime.route}><Route size={13} />{routeLabel(item.runtime.route)}</span>
                          <span><Timer size={13} />{formatDuration(durationOf(item))}</span>
                          <span><Clock3 size={13} />{formatRunTime(item.created_at)}</span>
                          {agent && <span>Agent：{agent}</span>}
                        </small>
                      </span>
                      <span className="run-evidence">
                        <small>{stepCount ? `${stepCount} 步` : '无步骤'}</small>
                        <small>{sourceCount ? `${sourceCount} 个来源` : `会话 ${item.session_uuid.slice(0, 8)}`}</small>
                      </span>
                      <ArrowRight className="run-open-icon" size={17} />
                    </button>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {!loading && !error && page.total > PAGE_SIZE && (
        <nav className="run-pagination" aria-label="运行记录分页">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setFilters((current) => ({ ...current, offset: Math.max(0, offset - PAGE_SIZE) }))}
          >
            <ChevronLeft size={15} />上一页
          </button>
          <span>{resultStart}–{resultEnd} / {page.total}</span>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setFilters((current) => ({ ...current, offset: offset + PAGE_SIZE }))}
          >
            下一页<ChevronRight size={15} />
          </button>
        </nav>
      )}
    </main>
  );
}
