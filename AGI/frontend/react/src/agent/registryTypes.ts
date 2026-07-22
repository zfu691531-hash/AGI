export type RegistryComponentType = 'prompt' | 'model' | 'provider' | 'router' | 'tool' | 'skill' | 'mcp' | 'trace' | 'storage';
export interface RegistryComponent { component_id: string; component_type: RegistryComponentType; origin: 'system' | 'user'; name: string; config: Record<string, unknown>; }
export interface RegistryVersion extends RegistryComponent { version_id: string; version_number: number; }
export interface RegistrySnapshot { snapshot_id: string; components: RegistryComponent[]; }
export interface PublishResponse { applied: boolean; snapshot: RegistrySnapshot; version?: RegistryVersion; }
export interface RegistryVersionDiff { from_version: number; to_version: number; diff: string; }
export interface RegistryTestRun { test_id: string; component_id: string; status: 'passed' | 'failed'; result: { ok: boolean; mode?: string }; created_at?: string | null; }
