import { describe, expect, it } from 'vitest';

import type { ChatAnswer } from '../types';
import { applyStreamEvent, formatAgentTrace, formatRouteSummary, repairSuggestion, visibleRuntimeSources, visibleSources } from './runtime';

const answer = (id: string): ChatAnswer => ({
  message_uuid: id,
  session_uuid: 's1',
  role: 'assistant',
  content: '',
  loading: true,
  runtime: { sources: [], steps: [] },
});

describe('answer runtime reducer', () => {
  it('updates only the supplied answer', () => {
    const a = answer('a');
    const b = answer('b');
    const nextA = applyStreamEvent(a, 'content', { content: '一' });

    expect(nextA.content).toBe('一');
    expect(b.content).toBe('');
  });

  it('records fallback route and ends loading on message_end', () => {
    const routed = applyStreamEvent(answer('a'), 'route', { route: 'local_fallback', provider: 'ollama' });
    const ended = applyStreamEvent(routed, 'message_end', { answer: '完成', duration_ms: 25 });

    expect(ended.runtime?.route).toBe('local_fallback');
    expect(ended.loading).toBe(false);
    expect(ended.content).toBe('完成');
  });

  it('keeps context trace and labels local model routes', () => {
    const context = {
      version: 'baseline-v1', memory_needed: true, knowledge_needed: false,
      requires_local_model: true, counts: { memory: 1, knowledge: 0, tool_result: 0 }, items: [],
    };
    const routed = applyStreamEvent(answer('a'), 'message_start', {
      route: 'local_model', provider: 'ollama', context,
    });

    expect(routed.runtime?.context).toEqual(context);
    expect(formatRouteSummary(routed.runtime)).toBe('本地模型');
  });

  it('merges agent trace from message_start', () => {
    const next = applyStreamEvent(answer('a'), 'message_start', {
      agent_id: 'writing-agent',
      agent_name: '写作助手',
      agent_version_id: 'agent-v1',
      component_versions: { prompt: 'prompt-v1' },
    });

    expect(next.runtime).toMatchObject({
      agent_id: 'writing-agent',
      agent_name: '写作助手',
      agent_version_id: 'agent-v1',
      component_versions: { prompt: 'prompt-v1' },
    });
  });

  it('keeps voice input trace and playback controls from stream events', () => {
    const next = applyStreamEvent(answer('a'), 'message_end', {
      answer: '完成',
      input: { type: 'voice_transcript', asr_provider: 'whisper.cpp' },
      voice_reply: { status: 'success', playback_id: 'play-1' },
    });
    expect(next.runtime?.input).toMatchObject({ type: 'voice_transcript', asr_provider: 'whisper.cpp' });
    expect(next.runtime?.voice_reply?.playback_id).toBe('play-1');
  });

  it('tracks background post-processing and accepts an explicit empty proposal', () => {
    const pending = applyStreamEvent(answer('a'), 'message_end', {
      answer: '完成',
      postprocessing: { status: 'queued', memory: 'queued' },
      memory_proposal: { proposal_id: 'proposal-1', proposed_content: '偏好中文' },
    });
    const completed = applyStreamEvent(pending, 'message_end', {
      postprocessing: { status: 'completed', memory: 'completed', duration_ms: 120 },
      memory_proposal: null,
    });

    expect(pending.runtime?.postprocessing?.status).toBe('queued');
    expect(completed.runtime?.postprocessing?.status).toBe('completed');
    expect(completed.runtime?.memory_proposal).toBeNull();
  });

  it('marks an error as terminal and offers a scoped suggestion', () => {
    const failed = applyStreamEvent(answer('a'), 'error', { message: '实时来源不可用', route: 'cloud_search' });

    expect(failed.status).toBe('failed');
    expect(failed.loading).toBe(false);
    expect(repairSuggestion(failed.error, failed.runtime?.route)).toContain('稍后重试');
  });

  it('shows only clickable http sources', () => {
    expect(visibleSources([
      { title: '有效', url: 'https://example.com' },
      { title: '缺失' },
      { title: '危险', url: 'javascript:alert(1)' },
    ])).toEqual([{ title: '有效', url: 'https://example.com' }]);
  });

  it('recovers knowledge citation cards from the persisted knowledge trace', () => {
    const sources = visibleRuntimeSources({
      route: 'local_model',
      sources: [],
      steps: [],
      knowledge: {
        citations: [{
          citation_id: 'K1',
          filename: 'BGE-M3.pdf',
          page_number: 8,
          chunk_id: 'chunk-1',
        }],
      },
    });

    expect(sources).toEqual([{
      title: 'BGE-M3.pdf',
      url: null,
      source_type: 'knowledge_document',
      metadata: expect.objectContaining({
        citation_id: 'K1',
        page_number: 8,
        chunk_id: 'chunk-1',
      }),
    }]);
  });

  it('formats routes in plain Chinese', () => {
    expect(formatRouteSummary({ route: 'weather_tool', provider: 'open-meteo', duration_ms: 20, sources: [], steps: [] })).toBe('天气工具 · 20ms');
  });

  it('formats the numeric Agent version from trace metadata', () => {
    expect(formatAgentTrace({ agent_name: '写作助手', agent_version_id: 'random-uuid-no-number', agent_version_number: 7, sources: [], steps: [] })).toBe('写作助手 · v7');
    expect(formatAgentTrace({ agent_name: '写作助手', agent_version_id: 'random-uuid-99', sources: [], steps: [] })).toBe('写作助手');
    expect(formatAgentTrace({ sources: [], steps: [] })).toBe('');
  });
});
