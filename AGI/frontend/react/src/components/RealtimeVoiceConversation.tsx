import { useEffect, useRef, useState } from 'react';
import { AudioLines, Mic, MicOff, Pause, Radio, Square } from 'lucide-react';
import {
  Room,
  RoomEvent,
  Track,
  type RemoteTrack,
  type RemoteTrackPublication,
  type RemoteParticipant,
  type TranscriptionSegment,
} from 'livekit-client';

import { createRealtimeVoiceSession } from '../api/client';

type Phase = 'off' | 'connecting' | 'listening' | 'hearing' | 'thinking' | 'speaking' | 'approval' | 'paused' | 'error';

const PHASE_LABEL: Record<Phase, string> = {
  off: '实时语音通话',
  connecting: '正在建立本机加密通话',
  listening: '正在听，你可以直接说话',
  hearing: '听到了，请继续说',
  thinking: 'Sophie 正在思考，可随时插话',
  speaking: 'Sophie 正在说话，可直接插话',
  approval: '电脑操作等待你的确认',
  paused: '语音通话已暂停',
  error: '实时语音暂时不可用',
};

const NATURAL_VOICES = [
  ['kokoro-xiaobei', '小北 · 松弛清亮'],
  ['kokoro-xiaoni', '小妮 · 温柔亲近'],
  ['kokoro-xiaoxiao', '晓晓 · 活泼灵动'],
  ['kokoro-xiaoyi', '小艺 · 沉静细腻'],
  ['kokoro-yunjian', '云健 · 稳重质感'],
  ['kokoro-yunxi', '云希 · 年轻自然'],
  ['kokoro-yunxia', '云夏 · 明快鲜活'],
  ['kokoro-yunyang', '云扬 · 成熟舒展'],
  ['kokoro-qinglan', '清岚 · 清透克制'],
  ['kokoro-nuanju', '暖橘 · 温暖活泼'],
  ['kokoro-songmo', '松墨 · 低沉从容'],
  ['kokoro-chenxing', '晨星 · 年轻明快'],
] as const;

type RuntimePacket = { event: string; payload?: Record<string, unknown> };

type Props = {
  active?: boolean;
  disabled?: boolean;
  sessionUuid?: string;
  agentId?: string;
  memoryMode: 'auto' | 'quick' | 'deep';
  onSessionCommitted: (sessionUuid: string) => void;
  onNotice: (message: string) => void;
};

export function RealtimeVoiceConversation({
  active = true,
  disabled,
  sessionUuid,
  agentId,
  memoryMode,
  onSessionCommitted,
  onNotice,
}: Props) {
  const [phase, setPhase] = useState<Phase>('off');
  const [transcript, setTranscript] = useState('');
  const [transport, setTransport] = useState('LiveKit WebRTC · 本机 Runtime');
  const [voiceId, setVoiceId] = useState('kokoro-qinglan');
  const [desktopControlEnabled, setDesktopControlEnabled] = useState(false);
  const [desktopRunActive, setDesktopRunActive] = useState(false);
  const [desktopPendingApproval, setDesktopPendingApproval] = useState(false);
  const roomRef = useRef<Room | null>(null);
  const remoteAudioRef = useRef<HTMLMediaElement[]>([]);
  const activeRef = useRef(false);
  const pausedRef = useRef(false);
  const voiceReadyRef = useRef(false);
  const readinessTimerRef = useRef<number | null>(null);
  const runtimeSessionRef = useRef<string | undefined>(sessionUuid);
  const desktopPendingApprovalRef = useRef(false);

  const clearReadinessTimer = () => {
    if (readinessTimerRef.current !== null) {
      window.clearTimeout(readinessTimerRef.current);
      readinessTimerRef.current = null;
    }
  };

  const updateDesktopPendingApproval = (pending: boolean) => {
    desktopPendingApprovalRef.current = pending;
    setDesktopPendingApproval(pending);
  };

  const detachRemoteAudio = () => {
    remoteAudioRef.current.forEach((element) => element.remove());
    remoteAudioRef.current = [];
  };

  const stopSession = async (notify = true) => {
    clearReadinessTimer();
    activeRef.current = false;
    pausedRef.current = false;
    voiceReadyRef.current = false;
    const room = roomRef.current;
    roomRef.current = null;
    if (room) {
      await room.localParticipant.setMicrophoneEnabled(false).catch(() => undefined);
      await room.disconnect();
    }
    detachRemoteAudio();
    setDesktopRunActive(false);
    updateDesktopPendingApproval(false);
    setTranscript('');
    setPhase('off');
    if (notify) onNotice('实时语音通话已结束，麦克风已关闭。');
  };

  const attachAudio = (track: RemoteTrack) => {
    if (track.kind !== Track.Kind.Audio) return;
    const element = track.attach();
    element.autoplay = true;
    element.setAttribute('data-sophie-realtime-audio', 'true');
    document.body.appendChild(element);
    remoteAudioRef.current.push(element);
  };

  const handleTranscription = (
    segments: TranscriptionSegment[],
    participant?: { isLocal?: boolean },
  ) => {
    const latest = segments[segments.length - 1];
    if (!latest?.text.trim()) return;
    setTranscript(latest.text.trim());
    if (participant?.isLocal) {
      setPhase(latest.final ? 'thinking' : 'hearing');
    } else {
      setPhase('speaking');
      if (latest.final) window.setTimeout(() => {
        if (activeRef.current && !pausedRef.current && !desktopPendingApprovalRef.current) setPhase('listening');
      }, 220);
    }
  };

  const handleRuntimePacket = (payload: Uint8Array, topic?: string) => {
    if (topic !== 'sophie.runtime') return;
    try {
      const packet = JSON.parse(new TextDecoder().decode(payload)) as RuntimePacket;
      const body = packet.payload || {};
      if (typeof body.session_uuid === 'string' && body.session_uuid) {
        runtimeSessionRef.current = body.session_uuid;
      }
      if (packet.event === 'voice_ready') {
        voiceReadyRef.current = true;
        clearReadinessTimer();
        setTransport(`${String(body.transport || 'livekit-webrtc')} · ${String(body.asr || '本地 ASR')} · ${String(body.tts || '本地音色')}`);
        if (typeof body.desktop_control_enabled === 'boolean') setDesktopControlEnabled(body.desktop_control_enabled);
        setPhase('listening');
        onNotice('实时通话已连接：直接说话即可，Sophie 回答时可以插话。');
      } else if (packet.event === 'desktop.intent') {
        if (typeof body.enabled === 'boolean') setDesktopControlEnabled(body.enabled);
        if (typeof body.active === 'boolean') setDesktopRunActive(body.active);
        if (typeof body.pending_approval === 'boolean') updateDesktopPendingApproval(body.pending_approval);
      } else if (packet.event === 'desktop.run.started') {
        setDesktopRunActive(true);
        setPhase('thinking');
      } else if (packet.event === 'desktop.approval.request') {
        updateDesktopPendingApproval(true);
        setPhase('approval');
        onNotice(`电脑操作等待确认：${String(body.summary || '请核对屏幕上的下一步操作。')}`);
      } else if (packet.event === 'desktop.approval.responded') {
        updateDesktopPendingApproval(false);
        setPhase('thinking');
      } else if (packet.event === 'desktop.run.completed') {
        setDesktopRunActive(false);
        updateDesktopPendingApproval(false);
        setPhase('listening');
        onNotice('电脑任务已完成。');
      } else if (packet.event === 'desktop.run.failed' || packet.event === 'desktop.run.cancelled') {
        setDesktopRunActive(false);
        updateDesktopPendingApproval(false);
        setPhase('listening');
        onNotice(packet.event.endsWith('cancelled') ? '电脑任务已停止。' : '电脑任务未完成，已安全停止。');
      } else if (packet.event === 'message_start') {
        setPhase('thinking');
      } else if (packet.event === 'location_required') {
        setPhase('thinking');
        onNotice('实时通话无法直接读取浏览器定位；我会继续询问需要的城市。');
      } else if (packet.event === 'content') {
        setPhase('speaking');
      } else if (packet.event === 'message_end') {
        const nextSession = runtimeSessionRef.current;
        if (nextSession) onSessionCommitted(nextSession);
      } else if (packet.event === 'error') {
        onNotice(String(body.message || '实时语音请求失败，请再说一次。'));
        setPhase('listening');
      }
    } catch {
      onNotice('收到无法解析的实时通话状态。');
    }
  };

  const startSession = async () => {
    if (disabled || activeRef.current) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      setPhase('error');
      onNotice('当前浏览器不支持麦克风实时通话，请使用最新版 Chrome。');
      return;
    }
    setPhase('connecting');
    try {
      const credentials = await createRealtimeVoiceSession({
        session_uuid: sessionUuid,
        agent_id: agentId || undefined,
        memory_mode: memoryMode,
        voice_id: voiceId,
        desktop_control_enabled: desktopControlEnabled,
      });
      const room = new Room({ adaptiveStream: true, dynacast: true, disconnectOnPageLeave: true });
      roomRef.current = room;
      room.on(RoomEvent.TrackSubscribed, (
        track: RemoteTrack,
        _publication: RemoteTrackPublication,
        _participant: RemoteParticipant,
      ) => attachAudio(track));
      room.on(RoomEvent.TranscriptionReceived, handleTranscription);
      room.on(RoomEvent.DataReceived, (data, _participant, _kind, topic) => handleRuntimePacket(data, topic));
      room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
        if (!activeRef.current || pausedRef.current || speakers.length === 0) return;
        setPhase(speakers.some((speaker) => speaker.isLocal) ? 'hearing' : 'speaking');
      });
      room.on(RoomEvent.Reconnecting, () => setPhase('connecting'));
      room.on(RoomEvent.Reconnected, () => setPhase('listening'));
      room.on(RoomEvent.Disconnected, () => {
        if (activeRef.current) {
          activeRef.current = false;
          setPhase('error');
          onNotice('实时通话连接已断开，请重新连接。');
        }
      });
      await room.connect(credentials.url, credentials.token, { autoSubscribe: true });
      activeRef.current = true;
      pausedRef.current = false;
      voiceReadyRef.current = false;
      await room.localParticipant.setMicrophoneEnabled(true, {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      });
      setPhase('connecting');
      readinessTimerRef.current = window.setTimeout(() => {
        if (!activeRef.current || voiceReadyRef.current) return;
        void stopSession(false).then(() => {
          setPhase('error');
          onNotice('实时语音 Agent 未能加入通话，请检查本机 LiveKit 日志后重试。');
        });
      }, 15_000);
    } catch (error) {
      await stopSession(false);
      setPhase('error');
      const name = error instanceof DOMException ? error.name : '';
      onNotice(name === 'NotAllowedError'
        ? '麦克风权限被拒绝，请在地址栏的网站设置中允许后重试。'
        : error instanceof Error ? error.message : '无法建立实时语音通话。');
    }
  };

  const togglePause = async () => {
    const room = roomRef.current;
    if (!room) return;
    pausedRef.current = !pausedRef.current;
    await room.localParticipant.setMicrophoneEnabled(!pausedRef.current);
    setPhase(pausedRef.current ? 'paused' : 'listening');
    onNotice(pausedRef.current ? '通话已暂停，麦克风已关闭。' : '通话已继续，麦克风已重新打开。');
  };

  const interrupt = async () => {
    const room = roomRef.current;
    if (!room) return;
    await room.localParticipant.publishData(
      new TextEncoder().encode(JSON.stringify({ action: 'interrupt' })),
      { reliable: true, topic: 'sophie.control' },
    );
    setPhase('listening');
  };

  const sendDesktopControl = async (action: 'desktop_approve' | 'desktop_deny' | 'desktop_stop') => {
    const room = roomRef.current;
    if (!room) return;
    await room.localParticipant.publishData(
      new TextEncoder().encode(JSON.stringify({ action })),
      { reliable: true, topic: 'sophie.control' },
    );
  };

  const toggleDesktopControl = async () => {
    const enabled = !desktopControlEnabled;
    setDesktopControlEnabled(enabled);
    const room = roomRef.current;
    if (room) {
      await room.localParticipant.publishData(
        new TextEncoder().encode(JSON.stringify({ action: 'desktop_mode', enabled })),
        { reliable: true, topic: 'sophie.control' },
      );
    }
  };

  useEffect(() => {
    runtimeSessionRef.current = sessionUuid;
  }, [sessionUuid]);

  useEffect(() => {
    if (active || !roomRef.current) return;
    void stopSession(false).then(() => onNotice('已离开对话，实时语音通话已结束，麦克风已关闭。'));
  }, [active]);

  useEffect(() => () => { void stopSession(false); }, []);

  if (phase === 'off' || phase === 'error') {
    return <div className="realtime-voice-launch">
      <button className="realtime-voice-start" type="button" disabled={disabled} onClick={() => void startSession()}>
        <Radio size={17} />
        <span><strong>实时语音通话</strong><small>LiveKit WebRTC · 可连续对话和插话</small></span>
      </button>
      <label className="realtime-voice-picker">音色
        <select aria-label="实时通话音色" value={voiceId} onChange={(event) => setVoiceId(event.target.value)}>
          {NATURAL_VOICES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <label className="realtime-desktop-toggle">
        <input type="checkbox" checked={desktopControlEnabled} onChange={() => void toggleDesktopControl()} />
        <span>语音控制电脑<small>普通操作自动执行 · 敏感操作需确认</small></span>
      </label>
    </div>;
  }

  return <section className={`realtime-voice-panel phase-${phase}`} aria-live="polite">
    <div className="realtime-orb" data-active={phase === 'hearing' || phase === 'speaking'}>
      {phase === 'speaking' ? <AudioLines size={22} /> : phase === 'paused' ? <MicOff size={22} /> : <Mic size={22} />}
    </div>
    <div className="realtime-voice-copy">
      <strong>{PHASE_LABEL[phase]}</strong>
      <span>{transcript || (phase === 'approval' ? '说“确认允许”或“拒绝执行”' : phase === 'listening' ? '无需按住按钮；停顿后自动回应' : transport)}</span>
      <small>{transport}</small>
    </div>
    {desktopPendingApproval && <div className="realtime-desktop-approval">
      <button type="button" onClick={() => void sendDesktopControl('desktop_approve')}>允许</button>
      <button type="button" onClick={() => void sendDesktopControl('desktop_deny')}>拒绝</button>
    </div>}
    {desktopRunActive && <button type="button" onClick={() => void sendDesktopControl('desktop_stop')}><Square size={14} />停止电脑</button>}
    {(phase === 'thinking' || phase === 'speaking') && <button type="button" onClick={() => void interrupt()}><Square size={14} />打断</button>}
    <button type="button" aria-pressed={desktopControlEnabled} onClick={() => void toggleDesktopControl()}>{desktopControlEnabled ? '电脑控制开' : '电脑控制关'}</button>
    <button type="button" onClick={() => void togglePause()}>{phase === 'paused' ? <Mic size={14} /> : <Pause size={14} />}{phase === 'paused' ? '继续' : '暂停'}</button>
    <button type="button" onClick={() => void stopSession()}><MicOff size={14} />结束</button>
  </section>;
}
