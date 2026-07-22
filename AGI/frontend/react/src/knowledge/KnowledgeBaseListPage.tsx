import { FormEvent, useEffect, useState } from 'react';
import { BookOpen, CircleAlert, Plus } from 'lucide-react';
import { createKnowledgeBase, listKnowledgeBases } from './knowledgeApi';
import type { KnowledgeBase } from './knowledgeTypes';

export function KnowledgeBaseListPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [items, setItems] = useState<KnowledgeBase[]>([]);
  const [name, setName] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const load = () => { setLoading(true); listKnowledgeBases().then(setItems).catch((e) => setError(e.message)).finally(() => setLoading(false)); };
  useEffect(load, []);
  const create = async (event: FormEvent) => {
    event.preventDefault(); if (!name.trim() || busy) return;
    setBusy(true); setError('');
    try { const item = await createKnowledgeBase({ name: name.trim() }); onNavigate(`/knowledge/${item.knowledge_base_id}`); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  return <main className="workbench-page knowledge-page"><header className="workbench-hero"><div><p className="eyebrow">独立 RAG 资料空间</p><h1>知识库</h1><p>集中管理可追溯资料，再将知识库绑定给一个或多个 Agent。知识库与个人记忆完全分开。</p></div></header>
    <form className="knowledge-create" onSubmit={create}><label>新知识库名称<input aria-label="新知识库名称" value={name} onChange={(e) => setName(e.target.value)} placeholder="例如：产品资料库" maxLength={100} /></label><button disabled={busy || !name.trim()}><Plus size={16} />创建知识库</button></form>
    {error && <div className="inline-error"><CircleAlert size={18} />{error}<button onClick={load}>重试</button></div>}
    {loading ? <div className="workbench-empty">正在读取知识库…</div> : items.length === 0 ? <div className="workbench-empty"><BookOpen size={28} /><h2>还没有知识库</h2><p>创建后即可上传资料、检查切片并测试检索。</p></div> : <section className="agent-card-grid">{items.map((item) => <button className="agent-card knowledge-card" key={item.knowledge_base_id} onClick={() => onNavigate(`/knowledge/${item.knowledge_base_id}`)}><span className="agent-card-icon"><BookOpen size={20} /></span><strong>{item.name}</strong><p>{item.description || '尚未填写说明'}</p><small>{item.document_count} 份文档 · {item.ready_count} 可用 · {item.processing_count} 处理中{item.failed_count ? ` · ${item.failed_count} 失败` : ''}</small><small>已绑定 {item.bound_agent_ids.length} 个 Agent</small></button>)}</section>}
  </main>;
}
