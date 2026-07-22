import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { VoiceInputControls } from './VoiceInputControls';

const api = vi.hoisted(() => ({
  createVoiceInput: vi.fn(), uploadVoiceInputAudio: vi.fn(), transcribeVoiceInput: vi.fn(),
  updateVoiceTranscript: vi.fn(), cancelVoiceInput: vi.fn(),
}));
vi.mock('../api/client', () => api);

class FakeMediaRecorder {
  static isTypeSupported = () => true;
  state = 'inactive';
  mimeType = 'audio/webm;codecs=opus';
  ondataavailable?: (event: { data: Blob }) => void;
  onstop?: () => void;
  onerror?: () => void;
  constructor(_stream: MediaStream, _options?: MediaRecorderOptions) {}
  start() { this.state = 'recording'; }
  stop() {
    this.state = 'inactive';
    this.ondataavailable?.({ data: new Blob(['voice'], { type: this.mimeType }) });
    this.onstop?.();
  }
}

const created = {
  voice_input_id: 'v1', status: 'created', language: 'zh', raw_transcript: '', refined_transcript: '',
  refinement_status: 'not_requested', was_edited: false, expires_at: 999,
};
const ready = {
  ...created, status: 'ready', raw_transcript: '嗯 打开浏览器', refined_transcript: '打开浏览器。',
  refinement_status: 'success', duration_ms: 1000,
};

describe('VoiceInputControls', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => mock.mockReset());
    api.createVoiceInput.mockResolvedValue(created);
    api.uploadVoiceInputAudio.mockResolvedValue({ ...created, status: 'uploaded' });
    api.transcribeVoiceInput.mockResolvedValue(ready);
    api.cancelVoiceInput.mockResolvedValue({ ...created, status: 'cancelled' });
    vi.stubGlobal('MediaRecorder', FakeMediaRecorder);
  });

  it('records, transcribes, and returns editable refined text', async () => {
    const stop = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) },
    });
    const onInputChange = vi.fn();
    const onDraftChange = vi.fn();
    render(<VoiceInputControls input="已有文字" draft={null} onInputChange={onInputChange} onDraftChange={onDraftChange} onNotice={vi.fn()} />);

    fireEvent.click(screen.getByRole('button', { name: '开始录音' }));
    fireEvent.click(await screen.findByRole('button', { name: /停止/ }));

    await waitFor(() => expect(api.transcribeVoiceInput).toHaveBeenCalledWith('v1', true));
    expect(onInputChange).toHaveBeenCalledWith('已有文字\n打开浏览器。');
    expect(onDraftChange).toHaveBeenLastCalledWith(ready);
    expect(stop).toHaveBeenCalled();
  });

  it('explains denied microphone permission without creating a draft', async () => {
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError')) },
    });
    const onNotice = vi.fn();
    render(<VoiceInputControls input="" draft={null} onInputChange={vi.fn()} onDraftChange={vi.fn()} onNotice={onNotice} />);

    fireEvent.click(screen.getByRole('button', { name: '开始录音' }));

    await waitFor(() => expect(onNotice).toHaveBeenCalledWith(expect.stringContaining('麦克风权限被拒绝')));
    expect(api.createVoiceInput).not.toHaveBeenCalled();
  });
});
