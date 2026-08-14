import { useEffect, useMemo, useState } from 'react';
import { Check, CircleAlert, Clock3, Plus, RotateCcw } from 'lucide-react';
import { createTask, listTasks, updateTask } from '../api/client';
import type { Task } from '../types';

const groups: Array<{ title: string; statuses: Task['status'][]; hint: string }> = [
  { title: '需要你确认', statuses: ['pending_confirmation'], hint: 'Sophie 提出的任务，确认后才会安排。' },
  { title: '正在处理', statuses: ['in_progress'], hint: '现在值得集中注意力的事项。' },
  { title: '接下来', statuses: ['scheduled'], hint: '已经安排，等待你开始。' },
  { title: '已结束', statuses: ['completed', 'failed'], hint: '最近完成或需要重新安排的事项。' },
];

export function TaskWorkbench() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState('');
  const [title, setTitle] = useState('');
  const [nextStep, setNextStep] = useState('');
  const [dueAt, setDueAt] = useState('');
  const load = () => { setLoading(true); setError(''); listTasks().then(setTasks).catch((e) => setError(e instanceof Error ? e.message : '任务暂时无法读取')).finally(() => setLoading(false)); };
  useEffect(() => { load(); const timer = window.setInterval(() => { listTasks().then(setTasks).catch(() => undefined); }, 5000); return () => window.clearInterval(timer); }, []);
  const counts = useMemo(() => ({ pending: tasks.filter((t) => t.status === 'pending_confirmation').length, active: tasks.filter((t) => t.status === 'in_progress').length, next: tasks.filter((t) => t.status === 'scheduled').length }), [tasks]);
  const add = async (event: React.FormEvent) => { event.preventDefault(); if (!title.trim()) return; setBusy('new'); setError(''); try { const item = await createTask({ title: title.trim(), next_step: nextStep.trim() || undefined, due_at: dueAt ? new Date(dueAt).toISOString() : undefined }); setTasks((current) => [item, ...current]); setTitle(''); setNextStep(''); setDueAt(''); setCreating(false); } catch (e) { setError(e instanceof Error ? e.message : '创建任务失败'); } finally { setBusy(''); } };
  const change = async (task: Task, status: Task['status'] | 'dismissed') => { setBusy(task.task_uuid); setError(''); try { const item = await updateTask(task.task_uuid, { status }); setTasks((current) => status === 'dismissed' ? current.filter((value) => value.task_uuid !== task.task_uuid) : current.map((value) => value.task_uuid === item.task_uuid ? item : value)); } catch (e) { setError(e instanceof Error ? e.message : '任务更新失败'); } finally { setBusy(''); } };
  const primary = (task: Task) => task.status === 'pending_confirmation' ? ['确认并安排', 'scheduled'] as const : task.status === 'scheduled' ? ['开始处理', 'in_progress'] as const : task.status === 'in_progress' ? ['标记完成', 'completed'] as const : task.status === 'failed' || task.status === 'completed' ? ['重新安排', 'scheduled'] as const : null;

  return <main className="workbench-page task-page"><header className="workbench-hero"><div><p className="eyebrow">个人行动</p><h1>任务</h1><p>把对话中的想法变成下一步，但任何建议都由你确认。</p></div><button className="primary-action" onClick={() => setCreating((v) => !v)}><Plus size={17} />创建任务</button></header>
    <section className="summary-strip" aria-label="任务概览"><div><strong>{counts.pending}</strong><span>待确认</span></div><div><strong>{counts.active}</strong><span>进行中</span></div><div><strong>{counts.next}</strong><span>已安排</span></div></section>
    {creating && <form className="create-panel" onSubmit={add}><div><label htmlFor="task-title">想完成什么</label><input id="task-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="例如：整理明天会议需要的材料" autoFocus /></div><div><label htmlFor="task-next">明确下一步（可选）</label><input id="task-next" value={nextStep} onChange={(e) => setNextStep(e.target.value)} placeholder="例如：先确认参会名单" /></div><div><label htmlFor="task-due">自动开始时间（可选）</label><input id="task-due" type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} /></div><div className="form-actions"><button type="button" className="quiet-button" onClick={() => setCreating(false)}>取消</button><button className="primary-action" disabled={!title.trim() || busy === 'new'}>{busy === 'new' ? '正在创建…' : dueAt ? '安排自动任务' : '加入任务'}</button></div></form>}
    {error && <div className="inline-error" role="alert"><CircleAlert size={18} /><span>{error}</span><button onClick={load}>重试</button></div>}
    {loading ? <div className="workbench-empty">正在读取任务…</div> : tasks.length === 0 ? <div className="workbench-empty"><Clock3 size={28} /><h2>目前没有任务</h2><p>你可以直接创建，或在对话中让 Sophie 提出任务建议。</p></div> : <div className="task-groups">{groups.map((group) => { const items = tasks.filter((task) => group.statuses.includes(task.status)); if (!items.length) return null; return <section className="task-group" key={group.title}><header><div><h2>{group.title}</h2><p>{group.hint}</p></div><span>{items.length}</span></header><div className="task-list">{items.map((task) => { const action = primary(task); return <article className={`task-card status-${task.status}`} key={task.task_uuid}><div className="task-state-mark">{task.status === 'completed' ? <Check size={16} /> : task.status === 'failed' ? <CircleAlert size={16} /> : <span />}</div><div className="task-copy"><h3>{task.title}</h3><p>{task.metadata.next_step || '还没有填写下一步。'}</p><small>{task.triggered_at ? `已由 Sophie 定时启动 · ${new Date(task.triggered_at).toLocaleString()}` : task.due_at ? `将在 ${new Date(task.due_at).toLocaleString()} 自动开始` : task.metadata.suggested_by === 'chat' ? '来自 Sophie 建议' : '手动创建'}{task.created_at ? ` · 创建于 ${new Date(task.created_at).toLocaleString()}` : ''}</small>{task.metadata.failure_reason && <p className="failure-copy">失败原因：{task.metadata.failure_reason}</p>}</div><div className="task-actions">{action && <button disabled={busy === task.task_uuid} onClick={() => change(task, action[1])}>{action[0]}</button>}{task.status === 'pending_confirmation' && <button className="quiet-button" disabled={busy === task.task_uuid} onClick={() => change(task, 'dismissed')}>忽略</button>}{task.status === 'in_progress' && <button className="quiet-button" disabled={busy === task.task_uuid} onClick={() => change(task, 'scheduled')}><RotateCcw size={14} />稍后处理</button>}</div></article>; })}</div></section>; })}</div>}
  </main>;
}
