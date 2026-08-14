import { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Check,
  ChevronRight,
  CircleAlert,
  Cloud,
  Eye,
  EyeOff,
  KeyRound,
  Mic2,
  RefreshCw,
  RotateCcw,
  Save,
  ServerCog,
  ShieldCheck,
  Trash2,
  Wrench,
} from 'lucide-react';

import {
  getCapabilities,
  getSophieDiagnostics,
  getSophieSettings,
  listModelProviders,
  saveModelProvider,
  saveSophieSettings,
  testModelProvider,
} from '../api/client';
import { listRegistryComponents } from '../agent/registryApi';
import type { RegistryComponent } from '../agent/registryTypes';
import type {
  AGICapabilities,
  ModelProviderSettings,
  SophieDiagnostics,
  SophieSettingsResponse,
  SophieSettingsValues,
} from '../types';

const sections = [
  ['models', '模型与密钥', KeyRound],
  ['voice', '语音与实时服务', Mic2],
  ['tools', '工具与 MCP', Wrench],
  ['privacy', '隐私与数据', ShieldCheck],
  ['runtime', '运行与诊断', Activity],
] as const;
type SectionId = (typeof sections)[number][0];

const fallback: SophieSettingsValues = {
  answer_density: 'balanced',
  network_policy: 'ask_when_realtime',
  location_access: 'ask',
  desktop_permission_mode: 'unset',
  notifications: 'off',
  data_retention: 'standard',
};

export function SettingsWorkbench({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [active, setActive] = useState<SectionId>('models');
  const [data, setData] = useState<SophieSettingsResponse>();
  const [values, setValues] = useState<SophieSettingsValues>(fallback);
  const [providers, setProviders] = useState<ModelProviderSettings[]>([]);
  const [capabilities, setCapabilities] = useState<AGICapabilities>();
  const [registry, setRegistry] = useState<RegistryComponent[]>([]);
  const [diagnostics, setDiagnostics] = useState<SophieDiagnostics>();
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [savedNotice, setSavedNotice] = useState('');

  useEffect(() => {
    let mounted = true;
    void Promise.allSettled([
      getSophieSettings(),
      listModelProviders(),
      getCapabilities(),
      listRegistryComponents(),
      getSophieDiagnostics(12),
    ]).then(([settingsResult, providerResult, capabilityResult, registryResult, diagnosticsResult]) => {
      if (!mounted) return;
      if (settingsResult.status === 'fulfilled') {
        setData(settingsResult.value);
        setValues(settingsResult.value.settings);
      } else {
        setError(settingsResult.reason instanceof Error ? settingsResult.reason.message : '个人设置暂时无法读取');
      }
      if (providerResult.status === 'fulfilled') setProviders(providerResult.value);
      if (capabilityResult.status === 'fulfilled') setCapabilities(capabilityResult.value);
      if (registryResult.status === 'fulfilled') setRegistry(registryResult.value);
      if (diagnosticsResult.status === 'fulfilled') setDiagnostics(diagnosticsResult.value);
      setLoading(false);
    });
    return () => { mounted = false; };
  }, []);

  const change = <K extends keyof SophieSettingsValues>(key: K, value: SophieSettingsValues[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setDirty(true);
    setSavedNotice('');
  };
  const savePreferences = async () => {
    setSaving(true);
    setError('');
    try {
      const result = await saveSophieSettings(values);
      setData(result);
      setValues(result.settings);
      setDirty(false);
      setSavedNotice('个人设置已保存');
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '设置保存失败');
    } finally {
      setSaving(false);
    }
  };
  const refreshDiagnostics = async () => {
    try {
      setDiagnostics(await getSophieDiagnostics(12));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '诊断状态刷新失败');
    }
  };
  const capability = (key: string) => data?.capabilities[key];
  const updateProvider = (updated: ModelProviderSettings) => {
    setProviders((current) => current.map((provider) => provider.id === updated.id ? updated : provider));
  };

  return <main className="workbench-page settings-page">
    <header className="settings-hero">
      <div>
        <p className="eyebrow">SOPHIE CONTROL ROOM</p>
        <h1>设置与连接</h1>
        <p>从模型密钥到本机权限，每项配置都说明保存位置、作用范围与当前状态。</p>
      </div>
      <div className="settings-health" aria-label="配置状态">
        <span className={diagnostics?.status.backend.active ? 'ready' : ''} />
        {loading ? '正在读取配置…' : diagnostics?.status.backend.active ? '本地后端在线' : '后端状态未知'}
      </div>
    </header>

    {error && <div className="inline-error" role="alert"><CircleAlert size={18} /><span>{error}</span><button type="button" onClick={() => setError('')}>关闭</button></div>}
    <div className="settings-layout">
      <nav className="settings-nav" aria-label="设置分区">
        {sections.map(([id, label, Icon]) => <button
          key={id}
          type="button"
          aria-current={active === id ? 'page' : undefined}
          className={active === id ? 'active' : ''}
          onClick={() => setActive(id)}
        ><Icon size={17} /><span>{label}</span><ChevronRight size={15} /></button>)}
      </nav>

      <section className="settings-panel" aria-live="polite">
        {active === 'models' && <ModelSettings
          providers={providers}
          loading={loading}
          onProviderChange={updateProvider}
        />}
        {active === 'voice' && <VoiceSettings capabilities={capabilities} />}
        {active === 'tools' && <ToolsSettings registry={registry} onNavigate={onNavigate} />}
        {active === 'privacy' && <PrivacySettings
          values={values}
          onChange={change}
          dataRetentionMessage={capability('data_retention')?.message}
        />}
        {active === 'runtime' && <RuntimeSettings
          values={values}
          data={data}
          capabilities={capabilities}
          diagnostics={diagnostics}
          onChange={change}
          onRefreshDiagnostics={refreshDiagnostics}
        />}

        {(active === 'privacy' || active === 'runtime') && <footer className="settings-save">
          <span role="status">{dirty ? '有尚未保存的个人设置' : savedNotice || (data ? '个人设置已同步' : '使用安全默认值')}</span>
          <button className="primary-action" type="button" disabled={!dirty || saving} onClick={savePreferences}>
            <Save size={16} />{saving ? '正在保存…' : '保存个人设置'}
          </button>
        </footer>}
      </section>
    </div>
  </main>;
}

function ModelSettings({ providers, loading, onProviderChange }: {
  providers: ModelProviderSettings[];
  loading: boolean;
  onProviderChange: (provider: ModelProviderSettings) => void;
}) {
  return <>
    <SectionHeading
      eyebrow="MODEL SERVICES"
      title="模型与 API 密钥"
      description="密钥提交后不会再返回到浏览器；页面只显示遮罩状态。替换或清除后，重启后端才会影响新建模型客户端。"
    />
    <div className="security-callout"><ShieldCheck size={18} /><div><strong>密钥不会进入个人设置、日志或 API 响应</strong><span>页面写入项目根目录的 `.env`（权限 600）；若由进程环境注入，则页面保持只读。</span></div></div>
    {loading && !providers.length ? <div className="settings-skeleton">正在读取模型服务…</div> : <div className="provider-list">
      {providers.map((provider) => <ProviderCard key={provider.id} provider={provider} onChange={onProviderChange} />)}
      {!providers.length && <div className="settings-empty">模型配置接口不可用，未提供不可执行的占位操作。</div>}
    </div>}
  </>;
}

function ProviderCard({ provider, onChange }: {
  provider: ModelProviderSettings;
  onChange: (provider: ModelProviderSettings) => void;
}) {
  const [baseUrl, setBaseUrl] = useState(provider.base_url);
  const [model, setModel] = useState(provider.model);
  const [apiKey, setApiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [working, setWorking] = useState<'save' | 'test' | 'clear'>();
  const [confirmClear, setConfirmClear] = useState(false);
  const [status, setStatus] = useState<{ ok?: boolean; message: string }>();
  const processManagedFields = provider.process_managed_fields || [];
  const externallyManaged = processManagedFields.length > 0;
  const baseUrlReadOnly = !provider.editable || processManagedFields.includes('base_url');
  const modelReadOnly = !provider.editable || processManagedFields.includes('model');
  const keyReadOnly = processManagedFields.includes('api_key');
  const saveBlocked = baseUrlReadOnly || modelReadOnly || Boolean(apiKey && keyReadOnly);

  useEffect(() => {
    setBaseUrl(provider.base_url);
    setModel(provider.model);
  }, [provider.base_url, provider.model]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setWorking('save');
    setStatus(undefined);
    try {
      const updated = await saveModelProvider(provider.id, {
        base_url: baseUrl,
        model,
        api_key_action: apiKey ? 'replace' : 'keep',
        ...(apiKey ? { api_key: apiKey } : {}),
      });
      setApiKey('');
      onChange(updated);
      setStatus({ ok: true, message: '已安全保存。重启后端后影响新建客户端。' });
    } catch (caught) {
      setStatus({ ok: false, message: caught instanceof Error ? caught.message : '保存失败' });
    } finally {
      setWorking(undefined);
    }
  };
  const test = async () => {
    setWorking('test');
    setStatus(undefined);
    try {
      const result = await testModelProvider(provider.id, {
        base_url: baseUrl,
        model,
        ...(apiKey ? { api_key: apiKey } : {}),
      });
      setStatus({ ok: result.ok, message: `${result.message} · ${result.duration_ms} ms` });
    } catch (caught) {
      setStatus({ ok: false, message: caught instanceof Error ? caught.message : '连接测试失败' });
    } finally {
      setWorking(undefined);
    }
  };
  const clear = async () => {
    setWorking('clear');
    setStatus(undefined);
    try {
      const updated = await saveModelProvider(provider.id, {
        base_url: baseUrl,
        model,
        api_key_action: 'clear',
      });
      onChange(updated);
      setConfirmClear(false);
      setApiKey('');
      setStatus({ ok: true, message: '项目 `.env` 中的密钥已清除；重启后端后完全生效。' });
    } catch (caught) {
      setStatus({ ok: false, message: caught instanceof Error ? caught.message : '密钥清除失败' });
    } finally {
      setWorking(undefined);
    }
  };

  return <form className="provider-card" onSubmit={save}>
    <header>
      <div className="provider-icon">{provider.id === 'ollama' ? <ServerCog size={19} /> : <Cloud size={19} />}</div>
      <div><h3>{provider.label}</h3><p>{provider.description}</p></div>
      <StatusPill ready={provider.api_key_configured}>{provider.api_key_supported ? provider.api_key_configured ? '已配置密钥' : '需要密钥' : '本地服务'}</StatusPill>
    </header>
    <div className="provider-fields">
      <label>服务地址<input value={baseUrl} readOnly={baseUrlReadOnly} onChange={(event) => setBaseUrl(event.target.value)} autoComplete="url" /></label>
      <label>默认模型<input value={model} readOnly={modelReadOnly} onChange={(event) => setModel(event.target.value)} autoComplete="off" /></label>
      {provider.api_key_supported && <label className="secret-field">API 密钥
        <span className="secret-input">
          <input
            aria-label={`${provider.label} API 密钥`}
            type={showKey ? 'text' : 'password'}
            value={apiKey}
            readOnly={keyReadOnly}
            onChange={(event) => setApiKey(event.target.value)}
            placeholder={provider.api_key_configured ? provider.api_key_hint || '已安全保存' : '粘贴新密钥'}
            autoComplete="new-password"
            spellCheck={false}
          />
          <button type="button" aria-label={showKey ? '隐藏本次输入的密钥' : '显示本次输入的密钥'} onClick={() => setShowKey((value) => !value)}>
            {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
          </button>
        </span>
        <small>{provider.api_key_configured ? '保存后不可读取原值；留空表示保留当前密钥。' : '密钥仅发送给本机 Sophie 后端。'}</small>
      </label>}
    </div>
    <dl className="provider-scope">
      <div><dt>保存位置</dt><dd>{provider.storage_location}</dd></div>
      <div><dt>生效范围</dt><dd>{provider.effective_scope}</dd></div>
    </dl>
    {provider.restart_required && <div className="restart-note"><RotateCcw size={15} />配置已写入，等待后端重启生效。</div>}
    {externallyManaged && <p className="managed-note">标记为只读的字段由启动进程环境管理。页面可以测试连接，但不能覆盖这些原值。</p>}
    {status && <p className={`connection-result ${status.ok ? 'success' : 'failed'}`} role={status.ok ? 'status' : 'alert'}>{status.ok ? <Check size={15} /> : <CircleAlert size={15} />}{status.message}</p>}
    <footer className="provider-actions">
      <button className="quiet-button" type="button" disabled={Boolean(working)} onClick={test}><RefreshCw size={15} />{working === 'test' ? '测试中…' : '测试连接'}</button>
      {provider.editable && <>
        <button className="primary-action" type="submit" disabled={Boolean(working) || saveBlocked}><Save size={15} />{working === 'save' ? '保存中…' : apiKey ? '保存并替换' : '保存配置'}</button>
        {provider.api_key_configured && !confirmClear && <button className="danger-quiet" type="button" disabled={Boolean(working) || keyReadOnly} onClick={() => setConfirmClear(true)}><Trash2 size={15} />清除密钥</button>}
        {confirmClear && <span className="clear-confirm"><span>确定清除？</span><button type="button" disabled={Boolean(working)} onClick={clear}>{working === 'clear' ? '清除中…' : '确认'}</button><button type="button" disabled={Boolean(working)} onClick={() => setConfirmClear(false)}>取消</button></span>}
      </>}
    </footer>
  </form>;
}

function VoiceSettings({ capabilities }: { capabilities?: AGICapabilities }) {
  const items = [
    ['语音输入与播报', capabilities?.voice, 'whisper.cpp / macOS Speech 或 Piper'],
    ['实时语音对话', capabilities?.realtime_voice, 'LiveKit / Sherpa-ONNX / Kokoro'],
    ['绘图服务', capabilities?.drawing, 'DashScope Qwen Image'],
  ] as const;
  return <>
    <SectionHeading eyebrow="VOICE & LIVE" title="语音与实时服务" description="这里展示运行时真实探测结果。尚无安全配置接口的服务只显示状态与修复说明，不提供无效按钮。" />
    <div className="runtime-grid">{items.map(([title, item, fallbackProvider]) => <article className="runtime-card" key={title}>
      <header><Mic2 size={18} /><StatusPill ready={item?.enabled}>{item ? item.enabled ? '可用' : '未就绪' : '状态未知'}</StatusPill></header>
      <h3>{title}</h3>
      <p>{item?.reason || (item?.enabled ? '运行时依赖已就绪。' : '暂未取得运行时状态。')}</p>
      <dl><div><dt>服务链</dt><dd>{item?.provider || fallbackProvider}</dd></div>{item?.model && <div><dt>模型</dt><dd>{item.model}</dd></div>}</dl>
    </article>)}</div>
    <div className="planned-note">LiveKit 密钥、语音模型路径与进程地址仍由启动环境管理；当前后端没有安全热更新能力，因此本页不提供编辑按钮。</div>
  </>;
}

function ToolsSettings({ registry, onNavigate }: { registry: RegistryComponent[]; onNavigate: (path: string) => void }) {
  const items = useMemo(() => registry.filter((item) => item.component_type === 'tool' || item.component_type === 'mcp'), [registry]);
  const mcpCount = items.filter((item) => item.component_type === 'mcp').length;
  const toolCount = items.filter((item) => item.component_type === 'tool').length;
  return <>
    <SectionHeading eyebrow="TOOLS & MCP" title="工具与 MCP" description="连接测试、权限白名单与发布都在真实组件工作台完成；设置页只汇总当前 Registry。" />
    <div className="settings-metrics"><div><strong>{toolCount}</strong><span>Tool</span></div><div><strong>{mcpCount}</strong><span>MCP 连接</span></div><div><strong>{items.filter((item) => item.origin === 'system').length}</strong><span>系统内置</span></div></div>
    <div className="connection-list">{items.map((item) => <button key={item.component_id} type="button" onClick={() => onNavigate(`/components/${item.component_type}/${item.component_id}`)}>
      <span className="connection-mark"><Wrench size={16} /></span>
      <span><strong>{item.name}</strong><small>{item.component_type === 'mcp' ? `${(item.config.enabled_tools as string[] | undefined)?.length || 0} 个白名单工具 · ${item.config.confirmation_policy === 'confirm_writes' ? '写入前确认' : '只读/自动'}` : `${item.config.read_only ? '只读' : '可写'} · ${item.config.timeout_ms || '—'} ms`}</small></span>
      <span>配置与测试<ChevronRight size={15} /></span>
    </button>)}</div>
    {!items.length && <div className="settings-empty">未能读取 Registry；请确认后端和数据库状态。</div>}
    <div className="section-actions"><button type="button" className="quiet-button" onClick={() => onNavigate('/components/tool')}>打开 Tool 目录</button><button type="button" className="quiet-button" onClick={() => onNavigate('/components/mcp')}>打开 MCP 目录</button></div>
  </>;
}

function PrivacySettings({ values, onChange, dataRetentionMessage }: {
  values: SophieSettingsValues;
  onChange: <K extends keyof SophieSettingsValues>(key: K, value: SophieSettingsValues[K]) => void;
  dataRetentionMessage?: string;
}) {
  return <>
    <SectionHeading eyebrow="PRIVACY & DATA" title="隐私与数据" description="区分已经接入 Runtime 的安全边界与仅保存、尚未执行的偏好。" />
    <SettingRow title="数据保留偏好" description="选择希望 Sophie 如何保留本机数据。">
      <select aria-label="数据保留偏好" value={values.data_retention} onChange={(event) => onChange('data_retention', event.target.value as SophieSettingsValues['data_retention'])}>
        <option value="standard">标准保留</option><option value="minimal">尽量少保留</option>
      </select>
      <CapabilityNote status="planned">{dataRetentionMessage || '偏好会保存，但自动清理能力尚未接入。'}</CapabilityNote>
    </SettingRow>
    <SettingRow title="天气定位" description="未给出城市时，页面是否可以请求一次浏览器定位。">
      <select aria-label="天气定位" value={values.location_access} onChange={(event) => onChange('location_access', event.target.value as SophieSettingsValues['location_access'])}>
        <option value="ask">需要时询问</option><option value="deny">不要请求定位</option>
      </select>
      <CapabilityNote status="active">已接入：拒绝后 Sophie 会请你直接提供城市名称。</CapabilityNote>
    </SettingRow>
    <div className="security-callout"><ShieldCheck size={18} /><div><strong>不可关闭的安全门</strong><span>付款、删除、权限变更与敏感信息不因本页偏好而自动放行；更严格的组件策略始终优先。</span></div></div>
  </>;
}

function RuntimeSettings({ values, data, capabilities, diagnostics, onChange, onRefreshDiagnostics }: {
  values: SophieSettingsValues;
  data?: SophieSettingsResponse;
  capabilities?: AGICapabilities;
  diagnostics?: SophieDiagnostics;
  onChange: <K extends keyof SophieSettingsValues>(key: K, value: SophieSettingsValues[K]) => void;
  onRefreshDiagnostics: () => void;
}) {
  const runtimeItems = [
    ['文字对话', capabilities?.chat],
    ['Agent 与组件', capabilities?.agents],
    ['知识库', capabilities?.knowledge],
    ['个人记忆', capabilities?.memory],
    ['数据集', capabilities?.datasets],
    ['Hermes 电脑控制', capabilities?.hermes_desktop],
    ['自动化任务', capabilities?.automation],
    ['账号与凭据', capabilities?.credentials],
    ['办公连接', capabilities?.office_connectors],
  ] as const;
  return <>
    <SectionHeading eyebrow="RUNTIME & DIAGNOSTICS" title="运行与诊断" description="常用行为偏好保存在当前本地用户的 MySQL 设置记录中；标为“规划中”的选项尚不改变 Runtime。" />
    <SettingRow title="回答信息密度" description="选择 Sophie 日常回答的篇幅偏好。">
      <select aria-label="回答信息密度" value={values.answer_density} onChange={(event) => onChange('answer_density', event.target.value as SophieSettingsValues['answer_density'])}>
        <option value="brief">简洁</option><option value="balanced">平衡</option><option value="detailed">详细</option>
      </select>
      <CapabilityNote status={data?.capabilities.answer_density?.status || 'planned'}>{data?.capabilities.answer_density?.message || '偏好已保存，回答组织能力尚未接入。'}</CapabilityNote>
    </SettingRow>
    <SettingRow title="联网策略" description="天气、新闻等实时事实如何使用受限网络工具。">
      <select aria-label="联网策略" value={values.network_policy} onChange={(event) => onChange('network_policy', event.target.value as SophieSettingsValues['network_policy'])}>
        <option value="ask_when_realtime">实时问题按需使用</option><option value="allow_realtime">允许受限实时工具</option><option value="block_realtime">不使用实时网络</option>
      </select>
      <CapabilityNote status={data?.capabilities.network_policy?.status || 'planned'}>{data?.capabilities.network_policy?.message || '偏好已保存，联网确认能力尚未接入。'}</CapabilityNote>
    </SettingRow>
    <SettingRow title="本机操作确认" description="决定 Tool/MCP 读取与写入何时需要确认。">
      <select aria-label="本机操作确认" value={values.desktop_permission_mode} onChange={(event) => onChange('desktop_permission_mode', event.target.value as SophieSettingsValues['desktop_permission_mode'])}>
        <option value="unset">尚未选择（推荐写入前确认）</option><option value="auto_read_write">读取与写入自动执行</option><option value="confirm_writes">读取自动，写入前确认</option><option value="confirm_all">每次操作都确认</option>
      </select>
      <CapabilityNote status="active">{data?.capabilities.desktop_permission_mode?.message || '已接入 Tool/MCP Runtime；安全门始终优先。'}</CapabilityNote>
    </SettingRow>
    <SettingRow title="任务通知" description="保存你希望接收任务完成通知的偏好。">
      <select aria-label="任务通知" value={values.notifications} onChange={(event) => onChange('notifications', event.target.value as SophieSettingsValues['notifications'])}>
        <option value="off">关闭</option><option value="on">开启偏好</option>
      </select>
      <CapabilityNote status="planned">{data?.capabilities.notifications?.message || '偏好已保存，通知能力尚未接入。'}</CapabilityNote>
    </SettingRow>
    <section className="diagnostics-card capability-readiness-card">
      <header><div><h3>核心能力自检</h3><p>状态来自当前机器的真实依赖探测；“部分可用”表示已有准备流程但缺少执行器。</p></div></header>
      <div className="runtime-grid">{runtimeItems.map(([label, item]) => <article className="runtime-card" key={label}>
        <header><Activity size={17} /><StatusPill ready={item?.enabled}>{item?.status === 'planned' ? '未实现' : item?.status === 'partial' ? '部分可用' : item?.enabled ? '可用' : '未就绪'}</StatusPill></header>
        <h3>{label}</h3>
        <p>{item?.reason || (item?.enabled ? '当前运行依赖已就绪。' : '尚未取得能力状态。')}</p>
        {item?.provider && <dl><div><dt>服务链</dt><dd>{item.provider}</dd></div></dl>}
      </article>)}</div>
    </section>
    <section className="diagnostics-card">
      <header><div><h3>本机诊断</h3><p>仅展示脱敏运行状态，不显示密钥或请求正文。</p></div><button type="button" className="quiet-button" onClick={onRefreshDiagnostics}><RefreshCw size={15} />刷新</button></header>
      <div className="diagnostic-items">
        <DiagnosticItem label="后端" active={diagnostics?.status.backend.active} detail={diagnostics ? 'API 正常响应' : '尚未取得状态'} />
        <DiagnosticItem label="运行日志" active={diagnostics?.status.runtime_log.active} detail={diagnostics ? `${diagnostics.status.runtime_log.event_count} 条脱敏事件` : '尚未取得状态'} />
        <DiagnosticItem label="语音监听" active={diagnostics?.status.voice_listener.active} detail={diagnostics?.status.voice_listener.microphone_active ? '麦克风正在使用' : '麦克风未占用'} />
      </div>
    </section>
  </>;
}

function SectionHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return <header className="settings-section-heading"><p>{eyebrow}</p><h2>{title}</h2><span>{description}</span></header>;
}

function SettingRow({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return <div className="setting-row"><div><h3>{title}</h3><p>{description}</p></div><div className="setting-control">{children}</div></div>;
}

function CapabilityNote({ status, children }: { status: 'active' | 'planned'; children: React.ReactNode }) {
  return <p className={`capability-note ${status}`}><span>{status === 'active' ? '已接入' : '规划中'}</span>{children}</p>;
}

function StatusPill({ ready, children }: { ready?: boolean; children: React.ReactNode }) {
  return <span className={`status-pill ${ready ? 'ready' : ''}`}><i />{children}</span>;
}

function DiagnosticItem({ label, active, detail }: { label: string; active?: boolean; detail: string }) {
  return <div><span className={active ? 'ready' : ''} /><strong>{label}</strong><small>{detail}</small></div>;
}
