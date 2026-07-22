import { AlertCircle, CheckCircle2, ExternalLink, LoaderCircle } from 'lucide-react';

import { formatAgentTrace, formatRouteSummary, repairSuggestion, visibleSources } from '../chat/runtime';
import type { ChatAnswer, Message } from '../types';
import { MessageMarkdown } from './MessageMarkdown';

export function ChatMessage({ message }: { message: Message | ChatAnswer }) {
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
      {sources.length > 0 && <div className="answer-sources"><strong>来源</strong>{sources.map((source, index) => source.source_type === 'knowledge_document' ? <details className="knowledge-citation" key={`${source.metadata?.chunk_id || source.title}-${index}`}><summary>[{String(source.metadata?.citation_id || 'K')}] {source.title}{source.metadata?.page_number ? ` · 第 ${source.metadata.page_number} 页` : source.metadata?.section_path ? ` · ${source.metadata.section_path}` : ''}</summary>{source.snippet && <p>{source.snippet}</p>}</details> : <a href={source.url!} target="_blank" rel="noreferrer" key={source.url}>{source.title}<ExternalLink size={13} /></a>)}</div>}
      {isAssistant && (message.runtime?.steps?.length || 0) > 0 && <div className="compact-tool-result"><strong>执行步骤</strong>{message.runtime!.steps.map((step, index) => <span key={step.run_uuid || `${step.skill_name}-${index}`}><CheckCircle2 size={14} />{step.title || step.skill_name}</span>)}</div>}
      {answer.error && <div className="answer-error"><AlertCircle size={16} /><div><strong>{answer.error}</strong><p>{repairSuggestion(answer.error, message.runtime?.route)}</p></div></div>}
      {isAssistant && message.runtime && <details className="answer-diagnostics"><summary>高级诊断</summary><p>Provider：{message.runtime.provider || '未知'}</p><p>Model：{message.runtime.model || '未知'}</p>{contextSummary && <p>上下文：{contextSummary}</p>}</details>}
    </article>
  );
}
