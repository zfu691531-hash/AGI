import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { RealtimeVoiceConversation } from './RealtimeVoiceConversation';

const api = vi.hoisted(() => ({ createRealtimeVoiceSession: vi.fn() }));
const livekit = vi.hoisted(() => {
  class FakeRoom {
    static instance: FakeRoom;
    handlers = new Map<string, (...args: any[]) => void>();
    localParticipant = {
      setMicrophoneEnabled: vi.fn().mockResolvedValue(undefined),
      publishData: vi.fn().mockResolvedValue(undefined),
    };
    connect = vi.fn().mockResolvedValue(undefined);
    disconnect = vi.fn().mockResolvedValue(undefined);
    constructor() { FakeRoom.instance = this; }
    on(event: string, callback: (...args: any[]) => void) { this.handlers.set(event, callback); return this; }
    emit(event: string, ...args: any[]) { this.handlers.get(event)?.(...args); }
  }
  return { FakeRoom };
});

vi.mock('../api/client', () => api);
vi.mock('livekit-client', () => ({
  Room: livekit.FakeRoom,
  RoomEvent: {
    TrackSubscribed: 'trackSubscribed', TranscriptionReceived: 'transcriptionReceived', DataReceived: 'dataReceived',
    ActiveSpeakersChanged: 'activeSpeakersChanged', Reconnecting: 'reconnecting', Reconnected: 'reconnected', Disconnected: 'disconnected',
  },
  Track: { Kind: { Audio: 'audio' } },
}));

const defaultProps = {
  memoryMode: 'auto' as const,
  onSessionCommitted: vi.fn(),
  onNotice: vi.fn(),
};

describe('RealtimeVoiceConversation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.createRealtimeVoiceSession.mockResolvedValue({
      url: 'ws://127.0.0.1:7880', token: 'token', room_name: 'room', participant_identity: 'user',
      agent_name: 'sophie-realtime-voice', expires_at: 1, transport: 'livekit-webrtc', microphone_active: false,
      desktop_control_enabled: false,
    });
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn() },
    });
  });

  it('connects through LiveKit and enables the microphone only after the user starts a call', async () => {
    render(<RealtimeVoiceConversation {...defaultProps} sessionUuid="session-1" agentId="agent-1" />);

    fireEvent.click(screen.getByRole('button', { name: /实时语音通话/ }));

    await waitFor(() => expect(api.createRealtimeVoiceSession).toHaveBeenCalledWith({
      session_uuid: 'session-1', agent_id: 'agent-1', memory_mode: 'auto', voice_id: 'kokoro-qinglan',
      desktop_control_enabled: false,
    }));
    await waitFor(() => expect(livekit.FakeRoom.instance.connect).toHaveBeenCalled());
    expect(livekit.FakeRoom.instance.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true, expect.objectContaining({ echoCancellation: true }));
    expect(screen.getByText('正在建立本机加密通话')).toBeInTheDocument();
    const readyPacket = new TextEncoder().encode(JSON.stringify({ event: 'voice_ready', payload: {} }));
    livekit.FakeRoom.instance.emit('dataReceived', readyPacket, undefined, undefined, 'sophie.runtime');
    expect(await screen.findByText('正在听，你可以直接说话')).toBeInTheDocument();
  });

  it('shows live transcripts, sends interrupt control, and refreshes the persisted Runtime session', async () => {
    const onSessionCommitted = vi.fn();
    render(<RealtimeVoiceConversation {...defaultProps} onSessionCommitted={onSessionCommitted} />);
    fireEvent.click(screen.getByRole('button', { name: /实时语音通话/ }));
    await waitFor(() => expect(livekit.FakeRoom.instance.connect).toHaveBeenCalled());
    livekit.FakeRoom.instance.emit('dataReceived', new TextEncoder().encode(JSON.stringify({ event: 'voice_ready', payload: {} })), undefined, undefined, 'sophie.runtime');
    await screen.findByText('正在听，你可以直接说话');

    livekit.FakeRoom.instance.emit('transcriptionReceived', [{ text: '正在回答你', final: false }], { isLocal: false });
    expect(await screen.findByText('正在回答你')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /打断/ }));
    expect(livekit.FakeRoom.instance.localParticipant.publishData).toHaveBeenCalledWith(
      expect.anything(), { reliable: true, topic: 'sophie.control' },
    );

    const startPacket = new TextEncoder().encode(JSON.stringify({ event: 'message_start', payload: { session_uuid: 'voice-session' } }));
    livekit.FakeRoom.instance.emit('dataReceived', startPacket, undefined, undefined, 'sophie.runtime');
    const packet = new TextEncoder().encode(JSON.stringify({ event: 'message_end', payload: {} }));
    livekit.FakeRoom.instance.emit('dataReceived', packet, undefined, undefined, 'sophie.runtime');
    expect(onSessionCommitted).toHaveBeenCalledWith('voice-session');
  });

  it('disconnects and closes the microphone when the chat route becomes inactive', async () => {
    const onNotice = vi.fn();
    const { rerender } = render(
      <RealtimeVoiceConversation {...defaultProps} active onNotice={onNotice} />,
    );
    fireEvent.click(screen.getByRole('button', { name: /实时语音通话/ }));
    await waitFor(() => expect(livekit.FakeRoom.instance.connect).toHaveBeenCalled());
    livekit.FakeRoom.instance.emit('dataReceived', new TextEncoder().encode(JSON.stringify({ event: 'voice_ready', payload: {} })), undefined, undefined, 'sophie.runtime');
    await screen.findByText('正在听，你可以直接说话');

    rerender(<RealtimeVoiceConversation {...defaultProps} active={false} onNotice={onNotice} />);

    await waitFor(() => expect(livekit.FakeRoom.instance.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(false));
    expect(livekit.FakeRoom.instance.disconnect).toHaveBeenCalled();
    expect(onNotice).toHaveBeenCalledWith('已离开对话，实时语音通话已结束，麦克风已关闭。');
  });

  it('opts into supervised desktop control and exposes approval controls', async () => {
    render(<RealtimeVoiceConversation {...defaultProps} />);
    fireEvent.click(screen.getByRole('checkbox', { name: /语音控制电脑/ }));
    fireEvent.click(screen.getByRole('button', { name: /实时语音通话/ }));

    await waitFor(() => expect(api.createRealtimeVoiceSession).toHaveBeenCalledWith(
      expect.objectContaining({ desktop_control_enabled: true }),
    ));
    const approvalPacket = new TextEncoder().encode(JSON.stringify({
      event: 'desktop.approval.request',
      payload: { run_id: 'run_voice', summary: '点击计算器按钮' },
    }));
    livekit.FakeRoom.instance.emit('dataReceived', approvalPacket, undefined, undefined, 'sophie.runtime');

    expect(await screen.findByText('电脑操作等待你的确认')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '允许' }));
    expect(livekit.FakeRoom.instance.localParticipant.publishData).toHaveBeenCalledWith(
      expect.anything(), { reliable: true, topic: 'sophie.control' },
    );
    const calls = livekit.FakeRoom.instance.localParticipant.publishData.mock.calls;
    const bytes = calls[calls.length - 1]?.[0];
    expect(JSON.parse(new TextDecoder().decode(bytes))).toEqual({ action: 'desktop_approve' });
  });
});
