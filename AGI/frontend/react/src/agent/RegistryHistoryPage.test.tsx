import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { RegistryHistoryPage } from './RegistryHistoryPage';
import * as api from './registryApi';

vi.mock('./registryApi', () => ({ listRegistryVersions: vi.fn(), listRegistryDiffs: vi.fn(), rollbackRegistryVersion: vi.fn() }));

it('shows immutable history and republishes a selected version', async () => {
  vi.mocked(api.listRegistryVersions).mockResolvedValue([{ component_id: 'p', component_type: 'prompt', origin: 'user', name: 'P', config: { content: 'old' }, version_id: 'v1', version_number: 1 }]);
  vi.mocked(api.listRegistryDiffs).mockResolvedValue([{ from_version: 1, to_version: 2, diff: '-old\n+new' }]);
  vi.mocked(api.rollbackRegistryVersion).mockResolvedValue({ applied: true, snapshot: { snapshot_id: 's2', components: [] } });
  render(<RegistryHistoryPage componentType="prompt" componentId="p" onNavigate={vi.fn()} />);
  expect(await screen.findByText('版本 1')).toBeInTheDocument();
  expect(screen.getByText('old')).toBeInTheDocument();
  expect(await screen.findByText('版本 1 → 2')).toBeInTheDocument();
  expect(screen.getByText(/-old/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '重新发布版本 1' }));
  expect(await screen.findByText('已回滚并生成新快照 s2')).toBeInTheDocument();
});
