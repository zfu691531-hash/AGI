import { Boxes, ShieldCheck, Sparkles } from 'lucide-react';

import { AgentRecipeList } from './AgentRecipeList';

export function AgentCenterPage({ onNavigate }: { onNavigate: (pathname: string) => void }) {
  return <main className="agent-page">
    <div className="agent-main agent-home-main">
      <header className="agent-home-hero">
        <div><p className="agent-eyebrow">Agent 工作室</p><h1>设计 Sophie 的子 Agent</h1><p>创建专注于不同职责的子 Agent，并由 Sophie 统一判断何时委派、如何授权和怎样接管结果。</p></div>
        <button type="button" onClick={() => onNavigate('/components')}><Boxes size={16} />打开组件库</button>
      </header>

      <div className="agent-control-strip" aria-label="Sophie 调度关系">
        <div><span><Sparkles size={17} /></span><strong>Sophie 主 Agent</strong><small>理解请求与统一调度</small></div>
        <i aria-hidden="true">→</i>
        <div><span><ShieldCheck size={17} /></span><strong>子 Agent</strong><small>执行获委派的专门任务</small></div>
        <i aria-hidden="true">→</i>
        <div><span><Boxes size={17} /></span><strong>组件与资产</strong><small>Prompt、Skill、Tool、MCP、知识库</small></div>
      </div>

      <AgentRecipeList onNavigate={onNavigate} />
    </div>
  </main>;
}
