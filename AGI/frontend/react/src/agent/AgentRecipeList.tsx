import { useEffect, useState } from 'react';

import { createAgent, listAgents } from './agentApi';
import type { AgentSummary, AgentStatus } from './agentTypes';

const statusLabels: Record<AgentStatus, string> = {
  draft: '草稿',
  published: '已发布',
  archived: '已归档',
};

const defaultSophie: AgentSummary = {
  agent_id: 'sophie',
  name: '默认 Sophie',
  description: '系统默认通用助手',
  avatar: 'sparkles',
  status: 'published',
  current_version_id: null,
  activation_mode: 'sophie_decides',
};

const activationLabels = {
  sophie_decides: 'Sophie 自动调度',
  explicit_only: '仅明确指令',
  sophie_or_explicit: '自动或明确指令',
} as const;

export function AgentRecipeList({ onNavigate }: { onNavigate: (pathname: string) => void }) {
  const [agents, setAgents] = useState<AgentSummary[]>([defaultSophie]);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [status, setStatus] = useState('');

  useEffect(() => {
    let active = true;
    listAgents()
      .then((items) => { if (active) setAgents([defaultSophie, ...items.filter((item) => item.agent_id !== defaultSophie.agent_id)]); })
      .catch((error: Error) => { if (active) setStatus(`加载失败：${error.message}`); });
    return () => { active = false; };
  }, []);

  async function handleCreate() {
    try {
      const created = await createAgent(name.trim());
      onNavigate(`/agent/agents/${encodeURIComponent(created.agent_id)}`);
    } catch (error) {
      setStatus(`创建失败：${(error as Error).message}`);
    }
  }

  return (
    <section className="agent-recipe-list" aria-labelledby="agent-recipe-list-title">
      <div className="registry-collection-heading">
        <div>
          <h2 id="agent-recipe-list-title">我的 Agent</h2>
          <p style={{ color: 'var(--muted)' }}>从默认 Sophie 开始，或创建自己的 Agent 配方。</p>
        </div>
        <button type="button" onClick={() => setCreating((value) => !value)}>新建 Agent</button>
      </div>

      {creating && (
        <section className="registry-create">
          <label>
            Agent 名称
            <input aria-label="Agent 名称" value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <button type="button" disabled={!name.trim()} onClick={handleCreate}>创建草稿</button>
        </section>
      )}

      {status && <p role="status">{status}</p>}
      <div className="agent-card-grid">
        {agents.map((agent) => (
          <article className="agent-card" key={agent.agent_id}>
            <div style={{ display: 'flex', alignItems: 'start', justifyContent: 'space-between', gap: '12px' }}>
              <h3 style={{ margin: 0, fontSize: '18px' }}>{agent.name}</h3>
              <span className="agent-status">{statusLabels[agent.status]}</span>
            </div>
            <p style={{ color: 'var(--muted)', lineHeight: 1.65 }}>{agent.description || '尚未添加说明'}</p>
            <p style={{ color: 'var(--muted)', fontSize: '12px' }}>{agent.agent_id === defaultSophie.agent_id ? '主 Agent · 统一接管' : `Sophie 子 Agent · ${activationLabels[agent.activation_mode ?? 'sophie_or_explicit']}`}</p>
            <a
              href={agent.agent_id === defaultSophie.agent_id ? '/' : `/agent/agents/${encodeURIComponent(agent.agent_id)}`}
              aria-label={agent.agent_id === defaultSophie.agent_id ? '开始对话' : `查看 ${agent.name}`}
              onClick={(event) => {
                event.preventDefault();
                onNavigate(agent.agent_id === defaultSophie.agent_id ? '/' : `/agent/agents/${encodeURIComponent(agent.agent_id)}`);
              }}
            >{agent.agent_id === defaultSophie.agent_id ? '开始对话' : '编辑 Agent'}</a>
          </article>
        ))}
      </div>
    </section>
  );
}
