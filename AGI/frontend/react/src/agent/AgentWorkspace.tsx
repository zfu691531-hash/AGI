import type { SophieRoute } from '../navigation/sophieRoute';
import { MemoryBrainPage } from '../memory/MemoryBrainPage';
import { AgentCenterPage } from './AgentCenterPage';
import { AgentGuidePage } from './AgentGuidePage';
import { ComponentCollectionPage } from './ComponentCollectionPage';
import { ComponentDetailPage } from './ComponentDetailPage';
import { RegistryComponentPage } from './RegistryComponentPage';
import { RegistryHistoryPage } from './RegistryHistoryPage';
import { AgentRecipePage } from './AgentRecipePage';
import { AgentRecipeHistoryPage } from './AgentRecipeHistoryPage';
import { ComponentLibraryPage } from './ComponentLibraryPage';

export function AgentWorkspace({ route, onNavigate }: {
  route: SophieRoute;
  onNavigate: (pathname: string) => void;
}) {
  if (route.kind === 'agent-home') return <AgentCenterPage onNavigate={onNavigate} />;
  if (route.kind === 'agent-guide') return <AgentGuidePage onNavigate={onNavigate} />;
  if (route.kind === 'agent-recipe') return <AgentRecipePage agentId={route.agentId} onNavigate={onNavigate} />;
  if (route.kind === 'agent-recipe-history') return <AgentRecipeHistoryPage agentId={route.agentId} onNavigate={onNavigate} />;
  if (route.kind === 'component-home') return <ComponentLibraryPage onNavigate={onNavigate} />;
  if (route.kind === 'agent-memory') return <MemoryBrainPage agentId={route.agentId} onNavigate={onNavigate} />;
  if (route.kind === 'component-collection') return <ComponentCollectionPage componentType={route.componentType} onNavigate={onNavigate} />;
  if (route.kind === 'component-history') return <RegistryHistoryPage componentType={route.componentType} componentId={route.componentId} onNavigate={onNavigate} />;
  const registryTypes = new Set(['prompt', 'model', 'provider', 'router', 'tool', 'skill', 'mcp', 'trace', 'storage']);
  if (route.kind === 'component-detail' && registryTypes.has(route.componentType)) return <RegistryComponentPage componentType={route.componentType} componentId={route.componentId} onNavigate={onNavigate} />;
  if (route.kind === 'component-detail') return <ComponentDetailPage componentType={route.componentType} componentId={route.componentId} onNavigate={onNavigate} />;
  return <AgentCenterPage onNavigate={onNavigate} />;
}
