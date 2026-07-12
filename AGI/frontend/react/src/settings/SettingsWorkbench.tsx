import { useEffect, useState } from 'react';
import { Check, CircleAlert, ExternalLink, ShieldCheck } from 'lucide-react';
import { getSophieSettings, saveSophieSettings } from '../api/client';
import type { SophieSettingsResponse, SophieSettingsValues } from '../types';

const sections = [['answer', '回答方式'], ['network', '联网与定位'], ['desktop', '本机操作'], ['notifications', '通知'], ['privacy', '数据与隐私'], ['connections', '账号与连接']] as const;
const fallback: SophieSettingsValues = { answer_density: 'balanced', network_policy: 'ask_when_realtime', location_access: 'ask', desktop_permission_mode: 'unset', notifications: 'off', data_retention: 'standard' };

export function SettingsWorkbench({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [active, setActive] = useState<(typeof sections)[number][0]>('answer');
  const [data, setData] = useState<SophieSettingsResponse>();
  const [values, setValues] = useState<SophieSettingsValues>(fallback);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { getSophieSettings().then((result) => { setData(result); setValues(result.settings); }).catch((e) => setError(e instanceof Error ? e.message : '设置暂时无法读取')); }, []);
  const change = <K extends keyof SophieSettingsValues>(key: K, value: SophieSettingsValues[K]) => { setValues((current) => ({ ...current, [key]: value })); setDirty(true); };
  const save = async () => { setSaving(true); setError(''); try { const result = await saveSophieSettings(values); setData(result); setValues(result.settings); setDirty(false); } catch (e) { setError(e instanceof Error ? e.message : '设置保存失败'); } finally { setSaving(false); } };
  const capability = (key: string) => data?.capabilities[key];
  const planned = (key: string) => capability(key)?.status === 'planned' && <p className="planned-note">{capability(key)?.message}</p>;

  return <main className="workbench-page settings-page"><header className="workbench-hero"><div><p className="eyebrow">本机偏好</p><h1>设置</h1><p>决定 Sophie 怎样回答和请求权限。危险操作始终受运行时安全门保护。</p></div><span className="settings-source">{data?.source === 'persisted' ? <><Check size={15} />已使用你的设置</> : '当前使用安全默认值'}</span></header>
    {error && <div className="inline-error" role="alert"><CircleAlert size={18} />{error}</div>}
    <div className="settings-layout"><nav className="settings-nav" aria-label="设置分区">{sections.map(([id, label]) => <button key={id} className={active === id ? 'active' : ''} onClick={() => setActive(id)}>{label}</button>)}</nav><section className="settings-panel">
      {active === 'answer' && <><h2>回答方式</h2><p>选择你日常最舒服的信息密度。</p><div className="choice-grid">{([['brief', '简洁', '优先给结论和必要步骤'], ['balanced', '平衡', '结论、解释和下一步保持均衡'], ['detailed', '详细', '提供更多背景、边界和细节']] as const).map(([value, title, note]) => <button key={value} className={values.answer_density === value ? 'selected' : ''} onClick={() => change('answer_density', value)}><strong>{title}</strong><span>{note}</span></button>)}</div></>}
      {active === 'network' && <><h2>联网与定位</h2><SettingRow title="实时信息联网" description="天气、新闻等易变化事实如何使用网络。"><select value={values.network_policy} onChange={(e) => change('network_policy', e.target.value as SophieSettingsValues['network_policy'])}><option value="ask_when_realtime">实时问题按需使用</option><option value="allow_realtime">允许受限实时工具</option><option value="block_realtime">不使用实时网络</option></select>{planned('network_policy')}</SettingRow><SettingRow title="天气定位" description="无城市名称时是否允许页面请求本次位置。"><select value={values.location_access} onChange={(e) => change('location_access', e.target.value as SophieSettingsValues['location_access'])}><option value="ask">需要时询问</option><option value="deny">不要请求定位</option></select></SettingRow></>}
      {active === 'desktop' && <><h2>本机操作</h2><p>首次选择前仅推荐 B，并不代表你已经授权。</p><div className="permission-list">{([['auto_read_write', 'A', '读取和写入都自动执行'], ['confirm_writes', 'B', '读取自动，写入前确认'], ['confirm_all', 'C', '读取和写入都先确认']] as const).map(([value, code, text]) => <button key={value} className={`${values.desktop_permission_mode === value ? 'selected' : ''}${values.desktop_permission_mode === 'unset' && value === 'confirm_writes' ? ' recommended' : ''}`} onClick={() => change('desktop_permission_mode', value)}><span>{code}</span><strong>{text}</strong>{values.desktop_permission_mode === 'unset' && value === 'confirm_writes' && <small>推荐，但尚未选择</small>}</button>)}</div><div className="guardrail-note"><ShieldCheck size={18} /><span>付款、删除、权限变更和敏感信息仍由不可关闭的安全门保护。</span></div>{planned('desktop_permission_mode')}</>}
      {active === 'notifications' && <><h2>通知</h2><SettingRow title="任务通知" description="保存你希望接收通知的偏好。"><select value={values.notifications} onChange={(e) => change('notifications', e.target.value as SophieSettingsValues['notifications'])}><option value="off">关闭</option><option value="on">开启偏好</option></select>{planned('notifications')}</SettingRow></>}
      {active === 'privacy' && <><h2>数据与隐私</h2><SettingRow title="数据保留" description="选择本机数据保留偏好。"><select value={values.data_retention} onChange={(e) => change('data_retention', e.target.value as SophieSettingsValues['data_retention'])}><option value="standard">标准保留</option><option value="minimal">尽量少保留</option></select>{planned('data_retention')}</SettingRow></>}
      {active === 'connections' && <><h2>账号与连接</h2><p>当前不在 Sophie 页面保存账号密码、Token、Cookie 或验证码。</p><div className="system-links">{['model', 'provider', 'router', 'storage'].map((type) => <button key={type} onClick={() => onNavigate(`/agent/components/${type}`)}><span><strong>{type[0].toUpperCase() + type.slice(1)}</strong><small>在 Agent 中心查看当前状态</small></span><ExternalLink size={16} /></button>)}</div><p className="planned-note">外部账号连接与安全凭据引用尚未接入。</p></>}
      <footer className="settings-save"><span>{dirty ? '有尚未保存的更改' : data ? '设置已同步' : '正在读取设置…'}</span><button className="primary-action" disabled={!dirty || saving} onClick={save}>{saving ? '正在保存…' : '保存设置'}</button></footer>
    </section></div>
  </main>;
}

function SettingRow({ title, description, children }: { title: string; description: string; children: React.ReactNode }) { return <div className="setting-row"><div><h3>{title}</h3><p>{description}</p></div><div className="setting-control">{children}</div></div>; }
