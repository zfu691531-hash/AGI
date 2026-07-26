import { AlertCircle, CheckCircle2, ExternalLink, LoaderCircle } from 'lucide-react';
import { useState } from 'react';

import { formatAgentTrace, formatRouteSummary, repairSuggestion, visibleSources } from '../chat/runtime';
import type { ChatAnswer, Message } from '../types';
import { MessageMarkdown } from './MessageMarkdown';
import { decideProposal } from '../memory/memoryApi';

export function ChatMessage({ message, onResolveTool }: { message: Message | ChatAnswer; onResolveTool?: (confirmationId: string, allow: boolean) => void }) {
  const [proposalDone, setProposalDone] = useState(false);
  const [proposalContent, setProposalContent] = useState('');
  const [proposalError, setProposalError] = useState('');
  const isAssistant = message.role === 'assistant';
  const answer = message as ChatAnswer;
  const sources = visibleSources(message.runtime?.sources || []);
  const contextCounts = message.runtime?.context?.counts;
  const contextSummary = contextCounts
    ? [
        contextCounts.memory ? `记忆 ${contextCounts.memory}` : '',
        contextCounts.knowledge ? `知识 ${contextCounts.knowledge}` : '',
        contextCounts.tool_result ? `工具结果 ${contextCounts.tool_result}` : '',
      ].filter(Boolean).join(' · ')
    : '';
  return (
    <article className={`chat-message ${message.role}`}>
      <div className="message-author">{message.role === 'user' ? '你' : 'Sophie'}</div>
      <div className="message-content">
        {message.content ? <MessageMarkdown content={message.content} /> : (answer.loading ? <span className="generating"><LoaderCircle className="spin" size={16} />正在生成</span> : '')}
      </div>
      {isAssistant && message.runtime && <div className="answer-details">{formatAgentTrace(message.runtime) && <span className="agent-trace">{formatAgentTrace(message.runtime)}</span>}{formatRouteSummary(message.runtime)}</div>}
      {isAssistant && ['queued', 'running'].includes(message.runtime?.postprocessing?.status || '') && (
        <div className="background-activity" role="status">
          <LoaderCircle className="spin" size={13} />
          正在后台整理记忆，不影响继续对话
        </div>
      )}
      {sources.length > 0 && <div className="answer-sources"><strong>来源</strong>{sources.map((source, index) => source.source_type === 'knowledge_document' ? <details className="knowledge-citation" key={`${source.metadata?.chunk_id || source.title}-${index}`}><summary>[{String(source.metadata?.citation_id || 'K')}] {source.title}{source.metadata?.page_number ? ` · 第 ${source.metadata.page_number} 页` : source.metadata?.section_path ? ` · ${source.metadata.section_path}` : ''}</summary>{source.snippet && <p>{source.snippet}</p>}</details> : <a href={source.url!} target="_blank" rel="noreferrer" key={source.url}>{source.title}<ExternalLink size={13} /></a>)}</div>}
      {isAssistant && (message.runtime?.steps?.length || 0) > 0 && <div className="compact-tool-result"><div><strong>Agent 已执行</strong><small>{message.runtime!.steps.length} 个能力步骤</small></div>{message.runtime!.steps.map((step, index) => <span data-step-status={step.status} key={step.run_uuid || `${step.skill_name}-${index}`}><CheckCircle2 size={14} /><b>{step.title || step.skill_name}</b><small>{step.status === 'success' ? '完成' : step.status === 'denied' ? '已拒绝' : step.status === 'failed' ? '失败' : '已运行'}{typeof step.duration_ms === 'number' ? ` · ${step.duration_ms}ms` : ''}</small></span>)}</div>}
      {isAssistant && message.runtime?.tool_confirmation?.status === 'pending' && <div className="tool-confirmation-card"><strong>需要你的确认</strong><p>{message.runtime.tool_confirmation.summary}</p><div className="registry-actions"><button type="button" onClick={() => onResolveTool?.(message.runtime!.tool_confirmation!.confirmation_id, true)}>允许这一次</button><button type="button" className="quiet-button" onClick={() => onResolveTool?.(message.runtime!.tool_confirmation!.confirmation_id, false)}>拒绝</button></div></div>}
      {isAssistant && message.runtime?.memory_proposal && !proposalDone && <div className="memory-proposal-card"><strong>建议记住</strong><label>记忆内容<textarea aria-label="编辑建议记忆" value={proposalContent || message.runtime.memory_proposal.proposed_content} onChange={event => setProposalContent(event.target.value)} /></label><small>范围：{message.runtime.memory_proposal.agent_id ? '仅当前 Agent' : 'Sophie 通用记忆'}</small>{proposalError && <p role="alert">{proposalError}</p>}<div className="registry-actions"><button type="button" onClick={async () => { try { setProposalError(''); await decideProposal(message.runtime!.memory_proposal!.proposal_id, true, proposalContent || undefined); setProposalDone(true); } catch (error) { setProposalError(error instanceof Error ? error.message : '保存建议记忆失败'); } }}>确认记住</button><button type="button" className="quiet-button" onClick={async () => { try { setProposalError(''); await decideProposal(message.runtime!.memory_proposal!.proposal_id, false); setProposalDone(true); } catch (error) { setProposalError(error instanceof Error ? error.message : '忽略建议记忆失败'); } }}>忽略</button></div></div>}
      {answer.error && <div className="answer-error"><AlertCircle size={16} /><div><strong>{answer.error}</strong><p>{repairSuggestion(answer.error, message.runtime?.route)}</p></div></div>}
      {isAssistant && message.runtime && <details className="answer-diagnostics"><summary>高级诊断</summary><p>Provider：{message.runtime.provider || '未知'}</p><p>Model：{message.runtime.model || '未知'}</p>{contextSummary && <p>上下文：{contextSummary}</p>}{message.runtime.memory && <p>记忆：{message.runtime.memory.mode === 'deep' ? '深度思考' : '快速回忆'} · 使用 {message.runtime.memory.recalled.length} 条{message.runtime.memory.graph_hops ? ` · 图关系 ${message.runtime.memory.graph_hops} 跳` : ''}</p>}{message.runtime.memory_activity && <p>后台记忆动作：{message.runtime.memory_activity.action}</p>}{typeof message.runtime.postprocessing?.duration_ms === 'number' && <p>回答后处理：{message.runtime.postprocessing.duration_ms}ms</p>}</details>}
    </article>
  );
}
