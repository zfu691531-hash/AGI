import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  listModelProviders,
  listRunRecords,
  listSessions,
  normalizeApiError,
  saveModelProvider,
  streamChat,
  testModelProvider,
} from './client';

function streamResponse(chunks: string[], status = 200) {
  const encoder = new TextEncoder();
  return new Response(new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
      controller.close();
    },
  }), { status, headers: { 'Content-Type': 'text/event-stream' } });
}

function openTerminalResponse(eventName: 'message_end' | 'error') {
  const encoder = new TextEncoder();
  const cancel = vi.fn();
  const response = new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(`event: ${eventName}\ndata: {"message":"done"}\n\n`));
    },
    cancel,
  }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
  return { response, cancel };
}

describe('Sophie API client', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it.each(['message_end', 'error'] as const)('stops and cancels an open reader after %s', async (eventName) => {
    const { response, cancel } = openTerminalResponse(eventName);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response));

    const result = await Promise.race([
      streamChat({ message: 'hi' }, vi.fn()),
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error('仍在等待 EOF')), 50)),
    ]);

    expect(result).toEqual({ terminalEvent: eventName });
    expect(cancel).toHaveBeenCalledOnce();
  });

  it('flushes a final SSE frame without a trailing blank line', async () => {
    const onEvent = vi.fn();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(streamResponse([
      'event: message_end\ndata: {"answer":"完成"}',
    ])));

    const result = await streamChat({ message: 'hi' }, onEvent);

    expect(result).toEqual({ terminalEvent: 'message_end' });
    expect(onEvent).toHaveBeenCalledWith('message_end', { answer: '完成' });
  });

  it('includes the selected agent in the stream request body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(streamResponse([
      'event: message_end\ndata: {"answer":"完成"}\n\n',
    ]));
    vi.stubGlobal('fetch', fetchMock);

    await streamChat({ message: 'hi', agent_id: 'writing-agent' }, vi.fn());

    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ agent_id: 'writing-agent' });
  });

  it('rejects malformed SSE JSON with a readable message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(streamResponse([
      'event: content\ndata: {broken}\n\n',
    ])));

    await expect(streamChat({ message: 'hi' }, vi.fn())).rejects.toThrow('流式响应格式错误');
  });

  it('normalizes FastAPI detail JSON instead of displaying raw JSON', async () => {
    const response = new Response(JSON.stringify({ detail: '服务不可用' }), {
      status: 502,
      headers: { 'Content-Type': 'application/json' },
    });

    await expect(normalizeApiError(response)).resolves.toBe('服务不可用');
  });

  it('does not send Authorization for Sophie requests', async () => {
    localStorage.setItem('agi_access_token', 'secret-token');
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    }));
    vi.stubGlobal('fetch', fetchMock);

    await listSessions();

    const headers = new Headers(fetchMock.mock.calls[0][1].headers);
    expect(headers.has('Authorization')).toBe(false);
  });

  it('serializes run search, attention, route and sort filters', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      data: {
        items: [],
        total: 0,
        summary: { total: 0, success: 0, failed: 0, pending_confirmation: 0, attention: 0 },
        evaluation: {
          total: 0, completed: 0, success: 0, failed: 0, pending_confirmation: 0, attention: 0,
          success_rate: null, duration_sample_count: 0, average_duration_ms: null, p95_duration_ms: null,
          source_runs: 0, source_rate: null, step_runs: 0, step_rate: null,
        },
        facets: { routes: [], route_stats: [] },
      },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);

    await listRunRecords({
      q: 'provider timeout',
      attention: true,
      route: 'local_tool',
      sort: 'duration_desc',
      limit: 30,
      offset: 0,
    });

    const url = new URL(fetchMock.mock.calls[0][0], 'http://sophie.local');
    expect(url.pathname).toBe('/agi/runs');
    expect(Object.fromEntries(url.searchParams)).toMatchObject({
      q: 'provider timeout',
      attention: 'true',
      route: 'local_tool',
      sort: 'duration_desc',
      limit: '30',
      offset: '0',
    });
  });

  it('uses separate write and connection-test contracts for model credentials', async () => {
    const provider = {
      id: 'qwen', label: 'Qwen', description: '', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      model: 'qwen3-max', editable: true, testable: true, api_key_supported: true, api_key_configured: true,
      credential_source: 'project_env', process_managed_fields: [], storage_location: '.env', effective_scope: 'restart', restart_required: true,
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ data: [provider] }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ data: provider }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ data: {
        provider_id: 'qwen', ok: true, code: 'connected', message: '连接成功', duration_ms: 12,
      } }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await listModelProviders();
    await saveModelProvider('qwen', {
      base_url: provider.base_url,
      model: provider.model,
      api_key_action: 'replace',
      api_key: 'sk-one-time-input',
    });
    await testModelProvider('qwen', { api_key: 'sk-test-only' });

    expect(fetchMock.mock.calls[0][0]).toBe('/sophie/settings/model-providers');
    expect(fetchMock.mock.calls[1][0]).toBe('/sophie/settings/model-providers/qwen');
    expect(fetchMock.mock.calls[1][1].method).toBe('PUT');
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toMatchObject({ api_key_action: 'replace', api_key: 'sk-one-time-input' });
    expect(fetchMock.mock.calls[2][0]).toBe('/sophie/settings/model-providers/qwen/test');
    expect(fetchMock.mock.calls[2][1].method).toBe('POST');
  });
});
