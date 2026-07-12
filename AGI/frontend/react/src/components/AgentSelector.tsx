import type { AgentSummary } from '../agent/agentTypes';

export function AgentSelector({ agents, value, onChange }: {
  agents: AgentSummary[];
  value: string;
  onChange: (agentId: string) => void;
}) {
  return <label className="agent-selector">
    <span>Agent</span>
    <select aria-label="选择 Agent" value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">默认 Sophie</option>
      {agents.filter((agent) => agent.status === 'published').map((agent) => <option key={agent.agent_id} value={agent.agent_id}>{agent.name}</option>)}
    </select>
  </label>;
}
