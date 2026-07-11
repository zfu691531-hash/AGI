import { Volume2 } from 'lucide-react';

type VoiceControlsProps = {
  voiceReplyEnabled: boolean;
  voice: string;
  voiceDisabled?: boolean;
  voiceDisabledReason?: string;
  onVoiceReplyEnabledChange: (enabled: boolean) => void;
  onVoiceChange: (voice: string) => void;
};

export function VoiceControls({
  voiceReplyEnabled,
  voice,
  voiceDisabled = false,
  voiceDisabledReason = '',
  onVoiceReplyEnabledChange,
  onVoiceChange,
}: VoiceControlsProps) {
  return (
    <div className="voice-controls">
      <label className={`toggle ${voiceDisabled ? 'disabled-control' : ''}`} title={voiceDisabled ? voiceDisabledReason : ''}>
        <input
          type="checkbox"
          checked={voiceReplyEnabled}
          disabled={voiceDisabled}
          onChange={(event) => onVoiceReplyEnabledChange(event.target.checked)}
        />
        <Volume2 size={16} />语音回复
      </label>
      <label className={`select-control ${voiceDisabled ? 'disabled-control' : ''}`} title={voiceDisabled ? voiceDisabledReason : ''}>
        <select value={voice} disabled={voiceDisabled} onChange={(event) => onVoiceChange(event.target.value)}>
          <option value="default">默认</option>
          <option value="zh_female">中文女声</option>
          <option value="zh_male">中文男声</option>
        </select>
      </label>
    </div>
  );
}
