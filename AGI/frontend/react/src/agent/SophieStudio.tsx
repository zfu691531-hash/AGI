import { FormEvent, ReactNode, useEffect, useId, useRef, useState } from 'react';
import type { SophieRoute } from '../navigation/sophieRoute';
import { assistRegistryDraft, type RegistryAssistantResult } from './registryAssistantApi';

export function SophieStudio({ route, onNavigate, children }: { route: SophieRoute; onNavigate: (path: string) => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<RegistryAssistantResult | null>(null);
  const [error, setError] = useState('');
  const panelId = useId();
  const panelTitleId = useId();
  const entryButton = useRef<HTMLButtonElement>(null);
  const promptInput = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    promptInput.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      entryButton.current?.focus();
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [open]);

  const closePanel = () => {
    setOpen(false);
    entryButton.current?.focus();
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault(); const message = input.trim(); if (!message || sending) return;
    setSending(true); setError('');
    try {
      const next = await assistRegistryDraft(message, route); setResult(next); setInput('');
      if (next.component) {
        window.dispatchEvent(new CustomEvent('registry-draft-updated', { detail: next.component }));
        if (!('componentId' in route)) onNavigate(`/components/${next.component.component_type}/${next.component.component_id}`);
      }
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Sophie 暂时无法修改草稿'); }
    finally { setSending(false); }
  };
  return <div className={`sophie-studio-shell${open ? ' is-open' : ''}`}>
    <div className="sophie-studio-workspace">
      <div className="sophie-studio-toolbar" aria-label="页面共创操作">
        <div className="sophie-studio-entry"><button ref={entryButton} type="button" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(value => !value)}>{open ? '关闭共创室' : '✦ 与 Sophie 共创'}</button></div>
      </div>
      {children}
    </div>
    {open && <aside id={panelId} className="sophie-studio-panel" aria-labelledby={panelTitleId}><header><span className="sophie-studio-mark">✦</span><div><h2 id={panelTitleId}>Sophie 共创室</h2><p>正在协助当前页面</p></div><button className="sophie-studio-panel-close" type="button" onClick={closePanel} aria-label="关闭 Sophie 共创室">关闭</button></header><div className="sophie-studio-conversation"><p className="sophie-studio-intro">告诉我想创建、修改或理解什么。我只会更新草稿，发布仍由你确认。</p>{result && <article><p>{result.reply}</p><strong>{result.summary}</strong>{result.diff && <pre>{result.diff}</pre>}</article>}{error && <p role="alert">{error}</p>}</div><form onSubmit={submit}><textarea ref={promptInput} aria-label="告诉 Sophie 想怎么修改" value={input} onChange={event => setInput(event.target.value)} placeholder="告诉 Sophie 想怎么修改…" /><button type="submit" aria-label="发送给 Sophie" disabled={sending || !input.trim()}>发送</button></form></aside>}
  </div>;
}
