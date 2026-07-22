import { normalizeApiError } from '../api/client';
import type { PublishResponse, RegistryComponent, RegistryTestRun, RegistryVersion, RegistryVersionDiff } from './registryTypes';

async function registryRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } });
  if (!response.ok) throw new Error(await normalizeApiError(response));
  return ((await response.json()) as { data: T }).data;
}
export const getRegistryComponent = (id: string) => registryRequest<RegistryComponent>(`/agi/registry/components/${id}`);
export const listRegistryComponents = () => registryRequest<RegistryComponent[]>('/agi/registry/components');
export const createRegistryComponent = (componentType: 'prompt' | 'skill' | 'tool' | 'mcp', name: string) => registryRequest<RegistryComponent>('/agi/registry/components', { method: 'POST', body: JSON.stringify({ component_type: componentType, name }) });
export const saveRegistryDraft = (item: RegistryComponent) => registryRequest<RegistryComponent>(`/agi/registry/components/${item.component_id}/draft`, { method: 'PUT', body: JSON.stringify(item) });
export const testRegistryDraft = (id: string) => registryRequest<{ ok: boolean; mode?: string; errors?: Array<{ code: string; message: string }> }>(`/agi/registry/components/${id}/test`, { method: 'POST' });
export const listRegistryTestRuns = (id: string) => registryRequest<RegistryTestRun[]>(`/agi/registry/components/${id}/test-runs`);
export const publishRegistryComponent = (id: string) => registryRequest<PublishResponse>(`/agi/registry/components/${id}/publish`, { method: 'POST' });
export const listRegistryVersions = (id: string) => registryRequest<RegistryVersion[]>(`/agi/registry/components/${id}/versions`);
export const listRegistryDiffs = (id: string) => registryRequest<RegistryVersionDiff[]>(`/agi/registry/components/${id}/diff`);
export const rollbackRegistryVersion = (id: string, version: string) => registryRequest<PublishResponse>(`/agi/registry/components/${id}/rollback/${version}`, { method: 'POST' });
export const copyRegistryComponent = (id: string) => registryRequest<RegistryComponent>(`/agi/registry/components/${id}/copy`, { method: 'POST' });
