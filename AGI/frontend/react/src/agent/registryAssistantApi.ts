import { normalizeApiError } from '../api/client';
import type { SophieRoute } from '../navigation/sophieRoute';
import type { RegistryComponent } from './registryTypes';

export interface RegistryAssistantResult { reply: string; summary: string; diff: string; component?: RegistryComponent | null; }

export async function assistRegistryDraft(message: string, route: SophieRoute): Promise<RegistryAssistantResult> {
  const componentType = 'componentType' in route ? route.componentType : 'page';
  const componentId = 'componentId' in route ? route.componentId : undefined;
  const response = await fetch('/agi/registry/assistant/draft', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, page_context: { route: window.location.pathname, component_type: componentType, component_id: componentId } }),
  });
  if (!response.ok) throw new Error(await normalizeApiError(response));
  return ((await response.json()) as { data: RegistryAssistantResult }).data;
}
