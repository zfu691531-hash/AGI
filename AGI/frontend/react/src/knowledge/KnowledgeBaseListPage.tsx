import { FormEvent, useCallback, useEffect, useState } from 'react';
import { ArrowRight, BookOpen, CheckCircle2, CircleAlert, FileUp, Link2, Plus, RefreshCw } from 'lucide-react';

import { createKnowledgeBase, listKnowledgeBases } from './knowledgeApi';
import type { KnowledgeBase } from './knowledgeTypes';

const starterSteps = [
  { icon: BookOpen, title: '1. 创建资料空间', description: '先用一个容易辨认的名称归拢同一主题的资料。' },
  { icon: FileUp, title: '2. 导入并自动处理', description: '上传 TXT、Markdown、PDF 或 DOCX，系统会解析、切片并建立索引。' },
  { icon: Link2, title: '3. 绑定给 Agent', description: '资料处理完成后再选择 Agent；未绑定的 Agent 不会读取。' },
];

function summary(item: KnowledgeBase): string {
  if (item.failed_count) return `${item.failed_count} 份处理失败，可进入恢复`;
  if (item.processing_count) return `${item.processing_count} 份正在处理`;
  if (item.ready_count) return `${item.ready_count} 份资料可使用`;
  return '等待导入第一份资料';
}

export function KnowledgeBaseListPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [items, setItems] = useState<KnowledgeBase[]>([]);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [createError, setCreateError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      setItems(await listKnowledgeBases());
    } catch (error) {
      setLoadError((error as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setCreateError('');
    try {
      const item = await createKnowledgeBase({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      onNavigate(`/knowledge/${item.knowledge_base_id}`);
    } catch (error) {
      setCreateError((error as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="workbench-page knowledge-page">
      <header className="workbench-hero knowledge-hero">
        <div>
          <p className="eyebrow">独立 RAG 资料空间</p>
          <h1>让 Agent 使用你的可靠资料</h1>
          <p>知识库会把同一主题的文档整理成可检索资料。只有完成处理并明确绑定后，Agent 才能在回答中引用它们；它与个人记忆完全分开。</p>
        </div>
      </header>

      <ol className="knowledge-starter-steps" aria-label="知识库使用步骤">
        {starterSteps.map(({ icon: Icon, title, description }) => (
          <li key={title}>
            <span><Icon size={18} /></span>
            <div><strong>{title}</strong><p>{description}</p></div>
          </li>
        ))}
      </ol>

      <form className="knowledge-create" onSubmit={create}>
        <div className="knowledge-create-heading">
          <span><Plus size={18} /></span>
          <div><strong>创建一个知识库</strong><p>现在只需填写名称，处理方式可沿用安全默认值。</p></div>
        </div>
        <div className="knowledge-create-fields">
          <label>
            名称
            <input
              aria-label="新知识库名称"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="例如：产品使用手册"
              maxLength={100}
              autoComplete="off"
            />
          </label>
          <label>
            用途说明 <small>选填</small>
            <input
              aria-label="知识库用途说明"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="例如：供售后 Agent 回答安装和故障问题"
              maxLength={500}
              autoComplete="off"
            />
          </label>
          <button type="submit" disabled={busy || !name.trim()}>
            {busy ? <RefreshCw className="spin" size={16} /> : <Plus size={16} />}
            {busy ? '正在创建…' : '创建并导入资料'}
          </button>
        </div>
        {createError && (
          <div className="knowledge-form-error" role="alert">
            <CircleAlert size={17} />
            <span><strong>创建失败</strong>{createError} 名称和说明已保留，可以直接再次创建。</span>
          </div>
        )}
      </form>

      <section className="knowledge-library">
        <div className="knowledge-section-heading">
          <div><h2>已有知识库</h2><p>{items.length ? `共 ${items.length} 个资料空间` : '从上方创建第一个资料空间'}</p></div>
          {!loading && <button className="quiet-button" type="button" onClick={() => void load()}><RefreshCw size={14} />刷新</button>}
        </div>

        {loadError && (
          <div className="inline-error" role="alert">
            <CircleAlert size={18} /><span>知识库列表读取失败：{loadError}</span>
            <button type="button" onClick={() => void load()}>重新加载</button>
          </div>
        )}

        {loading ? (
          <div className="workbench-empty knowledge-loading"><RefreshCw className="spin" size={24} /><p>正在读取知识库…</p></div>
        ) : items.length === 0 ? (
          <div className="workbench-empty knowledge-empty">
            <BookOpen size={30} />
            <h2>还没有知识库</h2>
            <p>先在上方命名资料空间。创建完成后会立即带你去导入第一份文档。</p>
          </div>
        ) : (
          <div className="knowledge-card-grid">
            {items.map((item) => (
              <button
                className={`knowledge-card${item.failed_count ? ' has-failure' : ''}`}
                key={item.knowledge_base_id}
                type="button"
                onClick={() => onNavigate(`/knowledge/${item.knowledge_base_id}`)}
              >
                <span className="knowledge-card-icon"><BookOpen size={20} /></span>
                <span className="knowledge-card-copy">
                  <strong>{item.name}</strong>
                  <p>{item.description || '尚未填写用途说明'}</p>
                  <small className={item.failed_count ? 'is-failed' : ''}>
                    {item.failed_count ? <CircleAlert size={13} /> : <CheckCircle2 size={13} />}
                    {summary(item)}
                  </small>
                  <small>{item.document_count} 份文档 · 已绑定 {item.bound_agent_ids.length} 个 Agent</small>
                </span>
                <ArrowRight size={18} />
              </button>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
