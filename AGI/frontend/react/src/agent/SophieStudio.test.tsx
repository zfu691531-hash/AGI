import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { SophieStudio } from './SophieStudio';
import * as api from './registryAssistantApi';

vi.mock('./registryAssistantApi', () => ({ assistRegistryDraft: vi.fn() }));

it('opens as a native collaboration pane and applies a returned draft to the current page', async () => {
  const component = { component_id: 'mine', component_type: 'prompt', origin: 'user', name: 'Mine', config: { content: 'new' } } as const;
  vi.mocked(api.assistRegistryDraft).mockResolvedValue({ reply: '已修改', summary: '语气更自然', diff: '-old\n+new', component });
  const listener = vi.fn(); window.addEventListener('registry-draft-updated', listener);
  render(<SophieStudio route={{ kind: 'component-detail', componentType: 'prompt', componentId: 'mine' }} onNavigate={vi.fn()}><div>编辑工作区</div></SophieStudio>);
  fireEvent.click(screen.getByRole('button', { name: /与 Sophie 共创/ }));
  expect(screen.getByRole('heading', { name: 'Sophie 共创室' })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('告诉 Sophie 想怎么修改'), { target: { value: '改得自然' } });
  fireEvent.click(screen.getByRole('button', { name: '发送给 Sophie' }));
  expect(await screen.findByText('语气更自然')).toBeInTheDocument();
  expect(screen.getByText(/\+new/)).toBeInTheDocument();
  await waitFor(() => expect(listener).toHaveBeenCalled());
  window.removeEventListener('registry-draft-updated', listener);
});
