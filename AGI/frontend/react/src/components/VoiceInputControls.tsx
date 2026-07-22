import { useEffect, useRef, useState } from 'react';
import { LoaderCircle, Mic, RotateCcw, Square, Undo2, X } from 'lucide-react';

import {
  cancelVoiceInput,
  createVoiceInput,
  transcribeVoiceInput,
  updateVoiceTranscript,
  uploadVoiceInputAudio,
} from '../api/client';
import type { VoiceInputDraft } from '../types';

type VoiceStage = 'idle' | 'requesting_permission' | 'recording' | 'uploading' | 'transcribing' | 'failed';

type Props = {
  disabled?: boolean;
  input: string;
  draft: VoiceInputDraft | null;
  onInputChange: (value: string) => void;
  onDraftChange: (draft: VoiceInputDraft | null) => void;
  onNotice: (message: string) => void;
};

const MAX_RECORDING_MS = 120_000;

function preferredMimeType() {
  if (typeof MediaRecorder === 'undefined') return '';
  return ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/webm']
    .find((type) => typeof MediaRecorder.isTypeSupported !== 'function' || MediaRecorder.isTypeSupported(type)) || '';
}

function stageLabel(stage: VoiceStage, elapsedMs: number) {
  if (stage === 'requesting_permission') return '正在请求麦克风权限…';
  if (stage === 'recording') return `正在录音 ${String(Math.floor(elapsedMs / 60000)).padStart(2, '0')}:${String(Math.floor(elapsedMs / 1000) % 60).padStart(2, '0')}`;
  if (stage === 'uploading') return '正在准备本地转写…';
  if (stage === 'transcribing') return '正在转写并轻度整理…';
  if (stage === 'failed') return '语音处理未完成';
  return '';
}

export function VoiceInputControls({ disabled, input, draft, onInputChange, onDraftChange, onNotice }: Props) {
  const [stage, setStage] = useState<VoiceStage>('idle');
  const [elapsedMs, setElapsedMs] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const blobRef = useRef<Blob | null>(null);
  const startedRef = useRef(0);
  const beforeInputRef = useRef('');
  const cancelledRef = useRef(false);

  const stopTracks = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  };

  useEffect(() => {
    if (stage !== 'recording') return;
    const timer = window.setInterval(() => {
      const elapsed = Date.now() - startedRef.current;
      setElapsedMs(elapsed);
      if (elapsed >= MAX_RECORDING_MS && recorderRef.current?.state === 'recording') recorderRef.current.stop();
    }, 250);
    return () => window.clearInterval(timer);
  }, [stage]);

  useEffect(() => () => stopTracks(), []);

  const processRecording = async (voiceDraft: VoiceInputDraft, blob: Blob, durationMs: number) => {
    try {
      setStage('uploading');
      await uploadVoiceInputAudio(voiceDraft.voice_input_id, blob, durationMs);
      if (cancelledRef.current) return;
      setStage('transcribing');
      const result = await transcribeVoiceInput(voiceDraft.voice_input_id, true);
      if (cancelledRef.current) return;
      onDraftChange(result);
      const transcript = result.refined_transcript || result.raw_transcript;
      const original = beforeInputRef.current.trim();
      onInputChange(original ? `${original}\n${transcript}` : transcript);
      setStage('idle');
      onNotice(result.refinement_status === 'success'
        ? '语音已转写并轻度整理，请检查后发送。'
        : '语音已转写；本地整理不可用，已保留原始结果。');
    } catch (error) {
      if (cancelledRef.current) return;
      setStage('failed');
      onNotice(error instanceof Error ? error.message : '语音转写失败，请重试。');
    }
  };

  const startRecording = async () => {
    if (disabled || stage !== 'idle') return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      onNotice('当前浏览器不支持录音，请使用最新版 Chrome 或 Safari。');
      return;
    }
    setStage('requesting_permission');
    beforeInputRef.current = input;
    cancelledRef.current = false;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (cancelledRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        setStage('idle');
        return;
      }
      streamRef.current = stream;
      const created = await createVoiceInput('zh');
      onDraftChange(created);
      chunksRef.current = [];
      const mimeType = preferredMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => { if (event.data.size > 0) chunksRef.current.push(event.data); };
      recorder.onerror = () => {
        stopTracks();
        setStage('failed');
        onNotice('录音设备中断，请检查麦克风后重试。');
      };
      recorder.onstop = () => {
        stopTracks();
        const duration = Math.min(Date.now() - startedRef.current, MAX_RECORDING_MS);
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || mimeType || 'audio/webm' });
        blobRef.current = blob;
        if (cancelledRef.current) return;
        void processRecording(created, blob, duration);
      };
      startedRef.current = Date.now();
      setElapsedMs(0);
      recorder.start(250);
      setStage('recording');
      onNotice('麦克风仅在本次录音期间开启。');
    } catch (error) {
      stopTracks();
      setStage('idle');
      const name = error instanceof DOMException ? error.name : '';
      onNotice(name === 'NotAllowedError'
        ? '麦克风权限被拒绝。请在浏览器地址栏的网站设置中允许麦克风后重试。'
        : error instanceof Error ? error.message : '无法启动麦克风。');
    }
  };

  const stopRecording = () => {
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
  };

  const discard = async () => {
    cancelledRef.current = true;
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
    stopTracks();
    if (draft) await cancelVoiceInput(draft.voice_input_id).catch(() => undefined);
    onDraftChange(null);
    onInputChange(beforeInputRef.current);
    blobRef.current = null;
    setStage('idle');
    onNotice('已取消并删除本次临时录音。');
  };

  const retry = async () => {
    if (!draft || !blobRef.current) return;
    await processRecording(draft, blobRef.current, draft.duration_ms || elapsedMs);
  };

  const useVersion = async (text: string) => {
    if (!draft) return;
    onInputChange(text);
    try {
      onDraftChange(await updateVoiceTranscript(draft.voice_input_id, text));
    } catch (error) {
      onNotice(error instanceof Error ? error.message : '无法更新转写草稿。');
    }
  };

  if (draft?.status === 'ready' && stage === 'idle') {
    const hasRefinement = Boolean(draft.raw_transcript && draft.refined_transcript && draft.raw_transcript !== draft.refined_transcript);
    return <div className="voice-review" role="status">
      <span>语音转写，可编辑</span>
      {hasRefinement && <button type="button" onClick={() => void useVersion(draft.raw_transcript)} title="恢复 Whisper 原文"><Undo2 size={14} />原文</button>}
      {hasRefinement && <button type="button" onClick={() => void useVersion(draft.refined_transcript)} title="使用轻度整理结果">整理稿</button>}
      <button type="button" onClick={() => void discard()} title="放弃本次语音"><X size={14} />放弃</button>
    </div>;
  }

  if (stage === 'idle') {
    return <button className="voice-record-button" type="button" aria-label="开始录音" title="录音转文字" disabled={disabled} onClick={() => void startRecording()}><Mic size={19} /></button>;
  }

  return <div className={`voice-status ${stage}`} role="status" aria-live="polite">
    {stage === 'recording' ? <span className="recording-dot" /> : <LoaderCircle className="spin" size={16} />}
    <span>{stageLabel(stage, elapsedMs)}</span>
    {stage === 'recording' && <button type="button" onClick={stopRecording}><Square size={14} />停止</button>}
    {stage === 'failed' && blobRef.current && <button type="button" onClick={() => void retry()}><RotateCcw size={14} />重试</button>}
    <button type="button" onClick={() => void discard()}><X size={14} />取消</button>
  </div>;
}
