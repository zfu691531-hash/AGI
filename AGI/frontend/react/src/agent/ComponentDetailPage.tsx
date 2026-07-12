import { getComponentInstance, getComponentType } from './catalog';
import type { ComponentStatus } from './catalog';

const statusLabels: Record<ComponentStatus, string> = {
  'connected-readonly': '已接入（只读）',
  'not-connected': '尚未接入',
  planned: '规划中',
};

function InformationBlock({ title, children }: { title: string; children: React.ReactNode }) {
  return <section><h2 style={{ fontSize: '18px' }}>{title}</h2>{children}</section>;
}

export function ComponentDetailPage({ componentType, componentId, onNavigate }: {
  componentType: string;
  componentId: string;
  onNavigate: (pathname: string) => void;
}) {
  const definition = getComponentType(componentType);
  const instance = getComponentInstance(componentType, componentId);
  if (!definition || (definition.instances.length > 0 && !instance)) {
    return <main className="agent-page agent-main"><h1>未找到组件详情</h1><p>这个条目不在当前只读目录中。</p></main>;
  }

  const status = instance?.status ?? definition.status;
  const name = instance?.name ?? definition.name;
  const returnPath = definition.collectionTitle ? `/agent/components/${componentType}` : '/agent';
  const returnLabel = definition.collectionTitle ? `返回${definition.name}目录` : '返回 Agent 中心';
  return (
    <main className="agent-page">
      <article className="agent-main agent-detail">
        <a href={returnPath} onClick={(event) => { event.preventDefault(); onNavigate(returnPath); }}>{returnLabel}</a>
        <header><h1>{name}</h1>{instance && <p>{instance.summary}</p>}</header>
        <div className="agent-detail-grid">
          <InformationBlock title="它是什么"><p>{definition.what}</p></InformationBlock>
          <InformationBlock title="能解决什么问题"><p>{definition.problem}</p></InformationBlock>
          <InformationBlock title="生活化例子"><p>{definition.example}</p></InformationBlock>
          <InformationBlock title="修改会影响什么"><p>{definition.impact}</p></InformationBlock>
        </div>
        <InformationBlock title="当前状态">
          <p className="agent-status" data-component-status={status}>{statusLabels[status]}</p>
          {status === 'not-connected' && <p>尚未接入 Runtime；当前只能阅读规划说明。</p>}
        </InformationBlock>
        <InformationBlock title="连接的组件">
          {definition.dependencies.length > 0 ? <ul>{definition.dependencies.map((type) => <li key={type}>{getComponentType(type)?.name ?? type}</li>)}</ul> : <p>当前目录没有声明依赖。</p>}
        </InformationBlock>
        <InformationBlock title="结构化配置">
          <p>以下内容是只读预览，不是 Runtime 配置，也不会被执行。</p>
          {instance?.configPreview.length ? <dl className="agent-readonly-config">{instance.configPreview.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl> : <p className="agent-readonly-config">当前没有实例配置预览。</p>}
        </InformationBlock>
        <section>
          <h2 style={{ fontSize: '18px' }}>后续阶段能力</h2>
          <p>这些位置将在后续阶段开放；当前只说明规划，不提供操作控件。</p>
          <ul>{['草稿', '测试', '发布', '历史版本', '版本差异', '回滚', '最近运行'].map((item) => <li key={item}>{item}</li>)}</ul>
          <p>错误与修复建议也将在这里展示，不会包含密钥、Token 或敏感配置原文。</p>
        </section>
      </article>
    </main>
  );
}
