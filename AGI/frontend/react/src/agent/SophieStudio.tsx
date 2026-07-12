import { FormEvent, ReactNode, useState } from 'react';
import type { SophieRoute } from '../navigation/sophieRoute';
import { assistRegistryDraft, type RegistryAssistantResult } from './registryAssistantApi';

export function SophieStudio({ route, onNavigate, children }: { route: SophieRoute; onNavigate: (path: string) => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<RegistryAssistantResult | null>(null);
  const [error, setError] = useState('');
  const submit = async (event: FormEvent) => {
    event.preventDefault(); const message = input.trim(); if (!message || sending) return;
    setSending(true); setError('');
    try {
      const next = await assistRegistryDraft(message, route); setResult(next); setInput('');
      if (next.component) {
        window.dispatchEvent(new CustomEvent('registry-draft-updated', { detail: next.component }));
        if (!('componentId' in route)) onNavigate(`/agent/components/${next.component.component_type}/${next.component.component_id}`);
      }
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Sophie 暂时无法修改草稿'); }
    finally { setSending(false); }
  };
  return <div className={`sophie-studio-shell${open ? ' is-open' : ''}`}>
    <div className="sophie-studio-workspace"><div className="sophie-studio-entry"><button type="button" onClick={() => setOpen(value => !value)}>{open ? '关闭共创室' : '✦ 与 Sophie 共创'}</button></div>{children}</div>
    {open && <aside className="sophie-studio-panel" aria-label="Sophie 共创室"><header><span className="sophie-studio-mark">✦</span><div><h2>Sophie 共创室</h2><p>正在协助当前页面</p></div></header><div className="sophie-studio-conversation"><p className="sophie-studio-intro">告诉我想创建、修改或理解什么。我只会更新草稿，发布仍由你确认。</p>{result && <article><p>{result.reply}</p><strong>{result.summary}</strong>{result.diff && <pre>{result.diff}</pre>}</article>}{error && <p role="alert">{error}</p>}</div><form onSubmit={submit}><textarea aria-label="告诉 Sophie 想怎么修改" value={input} onChange={event => setInput(event.target.value)} placeholder="告诉 Sophie 想怎么修改…" /><button type="submit" aria-label="发送给 Sophie" disabled={sending || !input.trim()}>发送</button></form></aside>}
  </div>;
}
