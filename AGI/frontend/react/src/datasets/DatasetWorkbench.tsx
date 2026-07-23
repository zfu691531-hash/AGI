import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  Check,
  ChevronRight,
  Database,
  FileJson,
  FlaskConical,
  Github,
  Import,
  Link2,
  LoaderCircle,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';

import { createDatasetJob, deleteDataset, getDataset, importDataset, listDatasets } from '../api/client';
import type { Dataset, DatasetJob, DatasetPurpose, DatasetSource } from '../types';

const purposeLabels: Record<DatasetPurpose, string> = {
  fine_tuning: '模型微调',
  evaluation: 'Agent 评测',
  both: '微调与评测',
};
const sourceLabels: Record<DatasetSource, string> = {
  manual: '手动创建',
  file: '本地文件',
  huggingface: 'Hugging Face',
  github: 'GitHub',
  url: '公开链接',
};
const sourceOptions: Array<{ id: DatasetSource; title: string; note: string; icon: typeof FileJson }> = [
  { id: 'file', title: '上传文件', note: 'JSONL、JSON 或 CSV，最大 8 MB', icon: FileJson },
  { id: 'huggingface', title: 'Hugging Face', note: '导入官方域名上的原始数据文件', icon: Sparkles },
  { id: 'github', title: 'GitHub', note: '导入仓库中的公开原始数据文件', icon: Github },
  { id: 'url', title: '公开链接', note: '从公网 HTTP(S) 地址读取数据', icon: Link2 },
  { id: 'manual', title: '粘贴数据', note: '直接粘贴 JSONL、JSON 或 CSV', icon: Import },
];

type ImportDraft = {
  name: string;
  description: string;
  purpose: DatasetPurpose;
  source_type: DatasetSource;
  source_uri: string;
  data_format: 'jsonl' | 'json' | 'csv';
  content: string;
  tags: string;
};

const emptyDraft: ImportDraft = {
  name: '',
  description: '',
  purpose: 'both',
  source_type: 'file',
  source_uri: '',
  data_format: 'jsonl',
  content: '',
  tags: '',
};

export function DatasetWorkbench({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selected, setSelected] = useState<Dataset>();
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [purpose, setPurpose] = useState<'all' | DatasetPurpose>('all');
  const [importing, setImporting] = useState(false);
  const [draft, setDraft] = useState<ImportDraft>(emptyDraft);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    listDatasets().then(setDatasets).catch((e) => setError(e instanceof Error ? e.message : '数据集暂时无法读取')).finally(() => setLoading(false));
  };
  useEffect(load, []);

  const filtered = useMemo(() => datasets.filter((dataset) => {
    const matchesQuery = !query || `${dataset.name} ${dataset.description} ${dataset.tags.join(' ')}`.toLowerCase().includes(query.toLowerCase());
    const matchesPurpose = purpose === 'all' || dataset.purpose === purpose || dataset.purpose === 'both';
    return matchesQuery && matchesPurpose;
  }), [datasets, purpose, query]);
  const summary = useMemo(() => ({
    count: datasets.length,
    samples: datasets.reduce((sum, item) => sum + item.sample_count, 0),
    ready: datasets.filter((item) => item.status === 'ready').length,
  }), [datasets]);

  const openDataset = async (dataset: Dataset) => {
    setDetailLoading(true);
    setError('');
    try {
      setSelected(await getDataset(dataset.dataset_uuid));
    } catch (e) {
      setError(e instanceof Error ? e.message : '数据集详情暂时无法读取');
    } finally {
      setDetailLoading(false);
    }
  };
  const updateDraft = <K extends keyof ImportDraft>(key: K, value: ImportDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const chooseFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const extension = file.name.split('.').pop()?.toLowerCase();
    if (!['jsonl', 'json', 'csv'].includes(extension || '')) {
      setError('仅支持 JSONL、JSON 和 CSV 文件。');
      event.target.value = '';
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      setError('数据文件不能超过 8 MB。');
      event.target.value = '';
      return;
    }
    updateDraft('name', draft.name || file.name.replace(/\.[^.]+$/, ''));
    updateDraft('source_uri', file.name);
    updateDraft('data_format', extension as ImportDraft['data_format']);
    updateDraft('content', await file.text());
    setError('');
  };
  const submitImport = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft.name.trim()) return;
    if (draft.source_type === 'file' && !draft.content) {
      setError('请选择一个数据文件。');
      return;
    }
    if (['huggingface', 'github', 'url'].includes(draft.source_type) && !draft.source_uri.trim()) {
      setError('请填写公开的原始数据文件地址。');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const dataset = await importDataset({
        name: draft.name.trim(),
        description: draft.description.trim() || undefined,
        purpose: draft.purpose,
        source_type: draft.source_type,
        source_uri: draft.source_uri.trim() || undefined,
        data_format: draft.data_format,
        content: ['file', 'manual'].includes(draft.source_type) ? draft.content : undefined,
        tags: draft.tags.split(',').map((tag) => tag.trim()).filter(Boolean),
      });
      setDatasets((current) => [dataset, ...current]);
      setImporting(false);
      setDraft(emptyDraft);
      setNotice(`已导入 ${dataset.sample_count.toLocaleString()} 条样本，并完成基础质量检查。`);
      await openDataset(dataset);
    } catch (e) {
      setError(e instanceof Error ? e.message : '数据集导入失败');
    } finally {
      setSaving(false);
    }
  };
  const remove = async () => {
    if (!selected || !window.confirm(`删除“${selected.name}”及其样本和准备任务？此操作无法撤销。`)) return;
    setSaving(true);
    setError('');
    try {
      await deleteDataset(selected.dataset_uuid);
      setDatasets((current) => current.filter((item) => item.dataset_uuid !== selected.dataset_uuid));
      setSelected(undefined);
      setNotice('数据集已删除。');
    } catch (e) {
      setError(e instanceof Error ? e.message : '数据集删除失败');
    } finally {
      setSaving(false);
    }
  };
  const addJob = async (body: Parameters<typeof createDatasetJob>[1]) => {
    if (!selected) return;
    setSaving(true);
    setError('');
    try {
      const job = await createDatasetJob(selected.dataset_uuid, body);
      setSelected((current) => current ? { ...current, jobs: [job, ...(current.jobs || [])] } : current);
      setNotice(job.kind === 'fine_tuning' ? '微调配置已保存，正在等待训练执行器。' : 'Agent 评测配置已保存，正在等待评测执行器。');
    } catch (e) {
      setError(e instanceof Error ? e.message : '任务配置创建失败');
    } finally {
      setSaving(false);
    }
  };

  if (selected || detailLoading) {
    return <DatasetDetail dataset={selected} loading={detailLoading} saving={saving} notice={notice} error={error} onBack={() => { setSelected(undefined); setNotice(''); }} onDelete={remove} onCreateJob={addJob} onNavigate={onNavigate} />;
  }

  return <main className="workbench-page dataset-page">
    <header className="workbench-hero dataset-hero">
      <div><p className="eyebrow">训练与评测资产</p><h1>数据集</h1><p>集中管理模型微调的训练燃料和 Agent 评测用例。每次导入都会记录来源、内容摘要和质量结果。</p></div>
      <button className="primary-action" onClick={() => { setImporting(true); setNotice(''); }}><Plus size={17} />导入数据集</button>
    </header>
    <section className="summary-strip" aria-label="数据集概览"><div><strong>{summary.count}</strong><span>数据集</span></div><div><strong>{summary.samples.toLocaleString()}</strong><span>样本</span></div><div><strong>{summary.ready}</strong><span>可用于配置</span></div></section>
    {notice && <div className="dataset-notice" role="status"><Check size={16} />{notice}</div>}
    {error && <div className="inline-error" role="alert"><AlertTriangle size={18} /><span>{error}</span><button onClick={load}>重试</button></div>}
    <div className="dataset-toolbar">
      <label className="dataset-search"><Search size={16} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索名称、描述或标签" aria-label="搜索数据集" /></label>
      <select value={purpose} onChange={(e) => setPurpose(e.target.value as typeof purpose)} aria-label="筛选用途"><option value="all">全部用途</option><option value="fine_tuning">模型微调</option><option value="evaluation">Agent 评测</option><option value="both">微调与评测</option></select>
    </div>
    {loading ? <div className="workbench-empty"><LoaderCircle className="spin" size={26} /><p>正在读取数据集…</p></div> : filtered.length === 0 ? <div className="workbench-empty"><Database size={29} /><h2>{datasets.length ? '没有匹配的数据集' : '还没有数据集'}</h2><p>{datasets.length ? '换一个关键词或筛选条件。' : '从本地文件或开源渠道导入第一份训练与评测数据。'}</p></div> : <section className="dataset-list" aria-label="数据集列表">
      <div className="dataset-list-head"><span>数据集</span><span>用途</span><span>质量</span><span>样本</span><span>更新</span><span /></div>
      {filtered.map((dataset) => <button className="dataset-row" key={dataset.dataset_uuid} onClick={() => void openDataset(dataset)}>
        <span className="dataset-title-cell"><span className="dataset-icon"><Database size={17} /></span><span><strong>{dataset.name}</strong><small>{sourceLabels[dataset.source_type]} · {dataset.data_format.toUpperCase()}</small></span></span>
        <span><span className="purpose-pill">{purposeLabels[dataset.purpose]}</span></span>
        <span className="quality-cell"><span className="quality-meter"><i style={{ width: `${dataset.sample_count ? Math.round(dataset.valid_count / dataset.sample_count * 100) : 0}%` }} /></span><small>{dataset.warning_count ? `${dataset.warning_count} 条需检查` : '通过'}</small></span>
        <span>{dataset.sample_count.toLocaleString()}</span>
        <span className="muted-cell">{formatDate(dataset.updated_at || dataset.created_at)}</span>
        <ChevronRight size={16} />
      </button>)}
    </section>}
    {importing && <ImportPanel draft={draft} saving={saving} error={error} onUpdate={updateDraft} onFile={chooseFile} onSubmit={submitImport} onClose={() => { setImporting(false); setError(''); }} />}
  </main>;
}

function ImportPanel({ draft, saving, error, onUpdate, onFile, onSubmit, onClose }: {
  draft: ImportDraft;
  saving: boolean;
  error: string;
  onUpdate: <K extends keyof ImportDraft>(key: K, value: ImportDraft[K]) => void;
  onFile: (event: ChangeEvent<HTMLInputElement>) => void;
  onSubmit: (event: FormEvent) => void;
  onClose: () => void;
}) {
  const remote = ['huggingface', 'github', 'url'].includes(draft.source_type);
  return <div className="dataset-overlay" role="presentation"><section className="dataset-import-panel" role="dialog" aria-modal="true" aria-labelledby="import-title">
    <header><div><p className="eyebrow">安全导入</p><h2 id="import-title">导入数据集</h2><p>内容仅保存到本机数据服务。远程地址会经过公网、重定向、体积和格式校验。</p></div><button className="icon-button" onClick={onClose} aria-label="关闭"><X size={19} /></button></header>
    <form onSubmit={onSubmit}>
      <fieldset><legend>1. 选择来源</legend><div className="source-choice-grid">{sourceOptions.map(({ id, title, note, icon: Icon }) => <button type="button" key={id} className={draft.source_type === id ? 'selected' : ''} onClick={() => onUpdate('source_type', id)}><Icon size={18} /><strong>{title}</strong><small>{note}</small></button>)}</div></fieldset>
      <fieldset><legend>2. 描述数据</legend><div className="dataset-form-grid"><label><span>名称</span><input value={draft.name} onChange={(e) => onUpdate('name', e.target.value)} placeholder="例如：客服指令微调集 v1" autoFocus /></label><label><span>用途</span><select value={draft.purpose} onChange={(e) => onUpdate('purpose', e.target.value as DatasetPurpose)}><option value="both">微调与评测</option><option value="fine_tuning">仅模型微调</option><option value="evaluation">仅 Agent 评测</option></select></label><label className="wide"><span>说明（可选）</span><input value={draft.description} onChange={(e) => onUpdate('description', e.target.value)} placeholder="记录数据范围、版本和适用边界" /></label><label className="wide"><span>标签（逗号分隔）</span><input value={draft.tags} onChange={(e) => onUpdate('tags', e.target.value)} placeholder="客服, 中文, v1" /></label></div></fieldset>
      <fieldset><legend>3. 提供数据</legend><div className="dataset-data-input"><label><span>格式</span><select value={draft.data_format} onChange={(e) => onUpdate('data_format', e.target.value as ImportDraft['data_format'])}><option value="jsonl">JSONL</option><option value="json">JSON</option><option value="csv">CSV</option></select></label>{draft.source_type === 'file' ? <label className="file-drop"><input type="file" accept=".jsonl,.json,.csv" onChange={onFile} /><FileJson size={22} /><strong>{draft.source_uri || '选择本地文件'}</strong><small>浏览器只读取所选文件，不会访问其他路径</small></label> : remote ? <label className="wide"><span>公开原始文件地址</span><input type="url" value={draft.source_uri} onChange={(e) => onUpdate('source_uri', e.target.value)} placeholder={draft.source_type === 'github' ? 'https://raw.githubusercontent.com/…/dataset.jsonl' : draft.source_type === 'huggingface' ? 'https://huggingface.co/datasets/…/resolve/main/train.jsonl' : 'https://example.com/dataset.jsonl'} /></label> : <label className="wide"><span>粘贴数据内容</span><textarea value={draft.content} onChange={(e) => onUpdate('content', e.target.value)} rows={7} placeholder={'{"instruction":"…","output":"…"}'} /></label>}</div></fieldset>
      {error && <div className="inline-error compact" role="alert"><AlertTriangle size={17} />{error}</div>}
      <footer><span><ShieldCheck size={15} />最多 10,000 条样本 / 8 MB</span><div><button type="button" className="quiet-button" onClick={onClose}>取消</button><button className="primary-action" disabled={saving || !draft.name.trim()}>{saving ? '正在校验并导入…' : '校验并导入'}</button></div></footer>
    </form>
  </section></div>;
}

function DatasetDetail({ dataset, loading, saving, notice, error, onBack, onDelete, onCreateJob, onNavigate }: {
  dataset?: Dataset;
  loading: boolean;
  saving: boolean;
  notice: string;
  error: string;
  onBack: () => void;
  onDelete: () => void;
  onCreateJob: (body: Parameters<typeof createDatasetJob>[1]) => Promise<void>;
  onNavigate: (path: string) => void;
}) {
  const [tab, setTab] = useState<'samples' | 'quality' | 'jobs'>('samples');
  const [jobKind, setJobKind] = useState<DatasetJob['kind']>();
  const [target, setTarget] = useState('');
  const [model, setModel] = useState('');
  if (loading || !dataset) return <main className="workbench-page dataset-page"><button className="back-button" onClick={onBack}><ArrowLeft size={16} />返回数据集</button><div className="workbench-empty"><LoaderCircle className="spin" size={26} /><p>正在读取数据集详情…</p></div></main>;
  const validPercent = dataset.sample_count ? Math.round(dataset.valid_count / dataset.sample_count * 100) : 0;
  const submitJob = async (event: FormEvent) => {
    event.preventDefault();
    if (!jobKind) return;
    await onCreateJob({ kind: jobKind, target_id: target.trim() || undefined, model: model.trim() || undefined, metric: jobKind === 'agent_evaluation' ? 'pass_rate' : undefined });
    setJobKind(undefined);
    setTarget('');
    setModel('');
    setTab('jobs');
  };
  return <main className="workbench-page dataset-page dataset-detail-page">
    <button className="back-button" onClick={onBack}><ArrowLeft size={16} />返回数据集</button>
    <header className="dataset-detail-header"><div className="dataset-detail-title"><span className="dataset-icon large"><Database size={22} /></span><div><p className="eyebrow">{sourceLabels[dataset.source_type]} · {dataset.data_format.toUpperCase()}</p><h1>{dataset.name}</h1><p>{dataset.description || '未填写数据集说明。'}</p></div></div><div className="dataset-detail-actions"><button className="quiet-button danger-button" onClick={onDelete} disabled={saving}><Trash2 size={16} />删除</button><button className="quiet-button" onClick={() => setJobKind('agent_evaluation')} disabled={dataset.purpose === 'fine_tuning'}><BarChart3 size={16} />配置评测</button><button className="primary-action" onClick={() => setJobKind('fine_tuning')} disabled={dataset.purpose === 'evaluation'}><FlaskConical size={16} />配置微调</button></div></header>
    {notice && <div className="dataset-notice" role="status"><Check size={16} />{notice}</div>}
    {error && <div className="inline-error" role="alert"><AlertTriangle size={18} />{error}</div>}
    <section className="dataset-kpis"><article><span>样本数</span><strong>{dataset.sample_count.toLocaleString()}</strong><small>约 {dataset.token_estimate.toLocaleString()} tokens</small></article><article><span>基础质量</span><strong>{validPercent}%</strong><small>{dataset.warning_count ? `${dataset.warning_count} 条需要检查` : '全部通过字段检查'}</small></article><article><span>用途</span><strong>{purposeLabels[dataset.purpose]}</strong><small>{dataset.tags.length ? dataset.tags.join(' · ') : '尚未添加标签'}</small></article><article><span>内容指纹</span><strong className="hash-value">{dataset.content_sha256?.slice(0, 12) || '—'}</strong><small>SHA-256 来源追踪</small></article></section>
    <nav className="dataset-tabs" aria-label="数据集详情">{([['samples', '样本预览'], ['quality', '质量与来源'], ['jobs', `任务配置 ${dataset.jobs?.length || ''}`]] as const).map(([id, label]) => <button key={id} className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>{label}</button>)}</nav>
    {tab === 'samples' && <section className="dataset-section"><header><div><h2>样本预览</h2><p>显示前 {dataset.samples?.length || 0} 条；导入内容已规范化为记录对象。</p></div></header>{dataset.samples?.length ? <div className="sample-table"><div className="sample-head"><span>#</span><span>内容</span><span>校验</span></div>{dataset.samples.map((sample) => <div className="sample-row" key={sample.sample_uuid}><span>{sample.sample_index + 1}</span><pre>{JSON.stringify(sample.content, null, 2)}</pre><span className={`sample-status ${sample.validation_status}`}>{sample.validation_status === 'valid' ? <><Check size={14} />通过</> : <><AlertTriangle size={14} />{sample.validation_issue}</>}</span></div>)}</div> : <div className="workbench-empty"><FileJson size={25} /><h2>空数据集</h2><p>重新导入包含样本的文件后才能配置训练或评测。</p></div>}</section>}
    {tab === 'quality' && <section className="dataset-section quality-layout"><article><h2>字段结构</h2><dl className="schema-list">{Object.entries(dataset.schema).map(([key, type]) => <div key={key}><dt>{key}</dt><dd>{type}</dd></div>)}</dl>{!Object.keys(dataset.schema).length && <p className="muted-copy">尚未检测到字段。</p>}</article><article><h2>来源审计</h2><dl className="audit-list"><div><dt>导入方式</dt><dd>{sourceLabels[dataset.source_type]}</dd></div><div><dt>请求地址</dt><dd>{dataset.source_audit.requested_uri || '本机粘贴'}</dd></div><div><dt>最终地址</dt><dd>{dataset.source_audit.resolved_uri || '—'}</dd></div><div><dt>内容大小</dt><dd>{formatBytes(dataset.source_audit.content_bytes || 0)}</dd></div><div><dt>导入时间</dt><dd>{formatDate(dataset.source_audit.imported_at)}</dd></div></dl></article></section>}
    {tab === 'jobs' && <section className="dataset-section"><header><div><h2>训练与评测配置</h2><p>这里保存可复现配置；当前没有训练/评测执行器，任务会明确停在“等待执行器”。</p></div><button className="quiet-button" onClick={() => onNavigate('/runs')}><BarChart3 size={16} />打开运行记录</button></header>{dataset.jobs?.length ? <div className="dataset-job-list">{dataset.jobs.map((job) => <article key={job.job_uuid}><span className="job-icon">{job.kind === 'fine_tuning' ? <FlaskConical size={17} /> : <BarChart3 size={17} />}</span><div><strong>{job.kind === 'fine_tuning' ? '模型微调配置' : 'Agent 评测配置'}</strong><p>{job.target_id || '尚未指定目标'} · {formatDate(job.created_at)}</p><small>{job.next_step}</small></div><span className="waiting-badge">等待执行器</span></article>)}</div> : <div className="workbench-empty"><FlaskConical size={26} /><h2>还没有任务配置</h2><p>选择“配置微调”或“配置评测”，生成可追踪的准备任务。</p></div>}</section>}
    {jobKind && <div className="dataset-overlay"><section className="job-panel" role="dialog" aria-modal="true" aria-labelledby="job-title"><header><div><p className="eyebrow">准备任务</p><h2 id="job-title">{jobKind === 'fine_tuning' ? '配置模型微调' : '配置 Agent 评测'}</h2><p>保存配置后状态为“等待执行器”，不会立即开始训练或评测。</p></div><button className="icon-button" onClick={() => setJobKind(undefined)} aria-label="关闭"><X size={19} /></button></header><form onSubmit={submitJob}><label><span>{jobKind === 'fine_tuning' ? '目标模型（可选）' : '目标 Agent（可选）'}</span><input value={target} onChange={(e) => setTarget(e.target.value)} placeholder={jobKind === 'fine_tuning' ? '例如：Qwen2.5-7B-Instruct' : '例如：customer-support-agent'} /></label>{jobKind === 'fine_tuning' && <label><span>训练运行时（可选）</span><input value={model} onChange={(e) => setModel(e.target.value)} placeholder="例如：PEFT / LoRA 执行器标识" /></label>}<div className="capability-boundary"><ShieldCheck size={18} /><p><strong>能力边界</strong><span>当前仅完成数据校验与任务配置持久化。接入执行器后，评测结果应回填 run_message_uuid，并在运行元数据写入 dataset_uuid、dataset_job_uuid、metric 和 score。</span></p></div><footer><button type="button" className="quiet-button" onClick={() => setJobKind(undefined)}>取消</button><button className="primary-action" disabled={saving}>{saving ? '正在保存…' : '保存准备任务'}</button></footer></form></section></div>}
  </main>;
}

function formatDate(value?: string) {
  if (!value) return '刚刚';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' });
}

function formatBytes(bytes: number) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(bytes < 1024 * 100 ? 1 : 0)} KB`;
}
