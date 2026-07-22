import type { AgentSummary } from '../agent/agentTypes';
import { Bot, CheckCircle2 } from 'lucide-react';

export function AgentSelector({ agents, value, onChange }: {
  agents: AgentSummary[];
  value: string;
  onChange: (agentId: string) => void;
}) {
  const selected = agents.find(agent => agent.agent_id === value);
  const counts = selected?.capability_counts;
  const labels = selected ? [
    counts?.skill ? `${counts.skill} Skills` : null,
    counts?.tool ? `${counts.tool} Tools` : null,
    counts?.mcp ? `${counts.mcp} MCP` : null,
  ].filter(Boolean) : ['自动路由', '内置能力'];
  return <div className="agent-selector-shell">
    <div className="agent-selector-identity"><span><Bot size={16} /></span><div><strong>{selected?.name ?? 'Sophie'}</strong><small>{selected?.description || (selected ? '使用已发布的固定能力版本' : '通用智能体 · 根据任务选择能力')}</small></div></div>
    <div className="agent-selector-capabilities">{labels.map(label => <span key={label}><CheckCircle2 size={11} />{label}</span>)}</div>
    <label className="agent-selector"><span>切换 Agent</span><select aria-label="选择 Agent" value={value} onChange={(event) => onChange(event.target.value)}><option value="">默认 Sophie</option>{agents.filter((agent) => agent.status === 'published').map((agent) => <option key={agent.agent_id} value={agent.agent_id}>{agent.name}</option>)}</select></label>
  </div>;
}
