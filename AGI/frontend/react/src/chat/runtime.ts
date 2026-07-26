import type { AnswerRuntime, ChatAnswer, SkillSource } from '../types';

const ROUTE_LABELS: Record<string, string> = {
  cloud_fast: '云端处理',
  cloud_reasoning: '云端推理',
  cloud_search: '实时搜索',
  local_tool: '本地工具',
  local_model: '本地模型',
  weather_tool: '天气工具',
  local_fallback: '本地回退',
  failed: '处理失败',
};

function mergeRuntime(answer: ChatAnswer, payload: Record<string, any>): AnswerRuntime {
  const current = answer.runtime || { sources: [], steps: [] };
  const has = (key: string) => Object.prototype.hasOwnProperty.call(payload, key);
  return {
    ...current,
    agent_id: payload.agent_id ?? current.agent_id,
    agent_name: payload.agent_name ?? current.agent_name,
    agent_version_id: payload.agent_version_id ?? current.agent_version_id,
    agent_version_number: payload.agent_version_number ?? current.agent_version_number,
    component_versions: payload.component_versions ?? current.component_versions,
    knowledge: payload.knowledge ?? current.knowledge,
    route: payload.route ?? current.route,
    provider: payload.provider ?? current.provider,
    model: payload.model ?? current.model,
    duration_ms: payload.duration_ms ?? current.duration_ms,
    sources: payload.sources ?? payload.online_sources ?? current.sources,
    steps: payload.skill_runs ?? payload.steps ?? current.steps,
    desktop_action: payload.desktop_action ?? current.desktop_action,
    context: payload.context ?? current.context,
    tool_confirmation: payload.tool_confirmation ?? current.tool_confirmation,
    memory: payload.memory ?? current.memory,
    memory_proposal: has('memory_proposal') ? payload.memory_proposal : current.memory_proposal,
    memory_activity: has('memory_activity') ? payload.memory_activity : current.memory_activity,
    postprocessing: payload.postprocessing ?? current.postprocessing,
    input: payload.input ?? current.input,
    voice_reply: payload.voice_reply ?? current.voice_reply,
  };
}

export function applyStreamEvent(answer: ChatAnswer, event: string, payload: Record<string, any>): ChatAnswer {
  const runtime = mergeRuntime(answer, payload);
  if (event === 'content') return { ...answer, content: `${answer.content}${payload.content || ''}`, runtime };
  if (event === 'reasoning') return { ...answer, content: `${answer.content}${payload.content || ''}`, runtime };
  if (event === 'message_end') {
    return { ...answer, content: payload.answer ?? answer.content, message_uuid: payload.message_uuid ?? answer.message_uuid, runtime, loading: false, status: 'success' };
  }
  if (event === 'error') {
    const error = payload.message || '请求失败';
    return { ...answer, content: answer.content || error, error, runtime: { ...runtime, route: payload.route || runtime.route || 'failed' }, loading: false, status: 'failed' };
  }
  if (event === 'message_start' || event === 'route' || event === 'tool_confirmation_required' || event === 'tool_started' || event === 'tool_result') return { ...answer, runtime };
  return answer;
}

export function visibleSources(sources: SkillSource[] = []): SkillSource[] {
  return sources.filter((source) => /^https?:\/\//i.test(source.url || '') || source.source_type === 'knowledge_document');
}

export function visibleRuntimeSources(runtime?: AnswerRuntime | null): SkillSource[] {
  if (!runtime) return [];
  const visible = visibleSources(runtime.sources || []);
  const knownCitationIds = new Set(
    visible
      .filter((source) => source.source_type === 'knowledge_document')
      .map((source) => String(source.metadata?.citation_id || '')),
  );
  const knowledge = (runtime.knowledge?.citations || []).flatMap((citation) => {
    const citationId = String(citation.citation_id || '');
    const title = String(citation.filename || '');
    if (!citationId || !title || knownCitationIds.has(citationId)) return [];
    return [{
      title,
      url: null,
      source_type: 'knowledge_document',
      metadata: {
        citation_id: citationId,
        knowledge_base_id: citation.knowledge_base_id,
        document_id: citation.document_id,
        document_revision: citation.document_revision,
        index_version: citation.index_version,
        chunk_id: citation.chunk_id,
        page_number: citation.page_number,
        section_path: citation.section_path,
        score: citation.score,
      },
    } satisfies SkillSource];
  });
  return [...visible, ...knowledge];
}

export function formatRouteSummary(runtime?: AnswerRuntime | null): string {
  if (!runtime?.route) return '自动调度';
  const duration = runtime.duration_ms != null ? ` · ${runtime.duration_ms}ms` : '';
  return `${ROUTE_LABELS[runtime.route] || runtime.route}${duration}`;
}

export function formatAgentTrace(runtime?: AnswerRuntime | null): string {
  if (!runtime?.agent_name) return '';
  if (runtime.agent_version_number == null) return runtime.agent_name;
  return `${runtime.agent_name} · v${runtime.agent_version_number}`;
}

export function repairSuggestion(error?: string, route?: string): string {
  if (route === 'cloud_search') return '实时来源暂时不可用，请稍后重试或换一个更明确的问题。';
  if (route === 'weather_tool') return '请检查定位授权，或在问题中直接写明城市后重试。';
  return error ? '请检查服务状态后重试。' : '';
}
