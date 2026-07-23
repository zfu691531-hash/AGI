import { Bot } from 'lucide-react';
import type { MouseEvent } from 'react';

interface Props {
  currentPath: string;
  runtimeOnline: boolean;
  onNavigate: (pathname: string) => void;
}

export function SophieTopbar({ currentPath, runtimeOnline, onNavigate }: Props) {
  const items = [
    { label: '对话', path: '/' },
    { label: '任务', path: '/tasks' },
    { label: 'Agent', path: '/agent' },
    { label: '组件库', path: '/components' },
    { label: '知识库', path: '/knowledge' },
    { label: '记忆', path: '/memory' },
    { label: '数据集', path: '/datasets' },
    { label: '运行评估', path: '/runs' },
    { label: '设置', path: '/settings' },
  ];
  const navigate = (pathname: string) => (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    onNavigate(pathname);
  };

  return (
    <header className="sophie-topbar">
      <div className="topbar-brand">
        <span className="brand-mark"><Bot size={20} /></span>
        <span><strong>Sophie</strong><small>Personal Agent</small></span>
      </div>
      <nav aria-label="Sophie 主导航">
        {items.map(({ label, path }) => {
          const active = path === '/' ? currentPath === '/' : currentPath.startsWith(path);
          return <a key={path} href={path} className={`topbar-nav-item${active ? ' active' : ''}`} aria-current={active ? 'page' : undefined} onClick={navigate(path)}>{label}</a>;
        })}
      </nav>
      <span className="runtime-status" data-online={runtimeOnline}>
        {runtimeOnline ? '本地运行中' : '本地运行不可用'}
      </span>
    </header>
  );
}
