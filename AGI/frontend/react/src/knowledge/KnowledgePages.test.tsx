import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { listAgents } from '../agent/agentApi';
import { KnowledgeBaseListPage } from './KnowledgeBaseListPage';
import { KnowledgeBasePage } from './KnowledgeBasePage';
import {
  bindAgentKnowledge,
  createKnowledgeBase,
  getKnowledgeBase,
  listKnowledgeBases,
  listKnowledgeDocuments,
} from './knowledgeApi';
import type { KnowledgeBase, KnowledgeDocument } from './knowledgeTypes';

vi.mock('../agent/agentApi', () => ({ listAgents: vi.fn() }));
vi.mock('./knowledgeApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./knowledgeApi')>();
  return {
    ...original,
    bindAgentKnowledge: vi.fn(),
    createKnowledgeBase: vi.fn(),
    deleteKnowledgeBase: vi.fn(),
    deleteKnowledgeDocument: vi.fn(),
    getKnowledgeBase: vi.fn(),
    listKnowledgeBases: vi.fn(),
    listKnowledgeDocumentChunks: vi.fn(),
    listKnowledgeDocuments: vi.fn(),
    retryKnowledgeDocument: vi.fn(),
    setKnowledgeDocumentEnabled: vi.fn(),
    testKnowledgeRetrieval: vi.fn(),
    unbindAgentKnowledge: vi.fn(),
    updateKnowledgeBase: vi.fn(),
    uploadKnowledgeDocument: vi.fn(),
  };
});

const base: KnowledgeBase = {
  knowledge_base_id: 'kb-1',
  name: '产品使用手册',
  description: '供售后 Agent 回答安装问题',
  enabled: true,
  settings: {
    parser_profile: 'general-v1',
    chunker_profile: 'structure-aware-v1',
    embedding_profile: 'provider-default-v1',
    retrieval_profile: 'hybrid-rerank-v1',
  },
  document_count: 0,
  ready_count: 0,
  processing_count: 0,
  failed_count: 0,
  bound_agent_ids: [],
};

const readyDocument: KnowledgeDocument = {
  document_id: 'doc-1',
  knowledge_base_id: 'kb-1',
  filename: '安装手册.md',
  mime_type: 'text/markdown',
  size_bytes: 2048,
  enabled: true,
  lifecycle_status: 'active',
  ingestion_status: 'ready',
  ingestion_stage: 'finalizing',
  progress: 100,
  current_revision: 1,
  active_index_version: 1,
  char_count: 1200,
  chunk_count: 8,
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(listKnowledgeBases).mockResolvedValue([]);
  vi.mocked(getKnowledgeBase).mockResolvedValue(base);
  vi.mocked(listKnowledgeDocuments).mockResolvedValue([]);
  vi.mocked(listAgents).mockResolvedValue([]);
  vi.mocked(bindAgentKnowledge).mockResolvedValue({
    binding_id: 'binding-1',
    agent_id: 'support-agent',
    knowledge_base_id: 'kb-1',
    enabled: true,
  });
});

describe('KnowledgeBaseListPage', () => {
  it('explains the create-import-bind path before the first knowledge base exists', async () => {
    render(<KnowledgeBaseListPage onNavigate={vi.fn()} />);

    expect(await screen.findByText('还没有知识库')).toBeInTheDocument();
    expect(screen.getByText('1. 创建资料空间')).toBeInTheDocument();
    expect(screen.getByText('2. 导入并自动处理')).toBeInTheDocument();
    expect(screen.getByText('3. 绑定给 Agent')).toBeInTheDocument();
  });

  it('keeps form values after a failed create and lets the user retry the create action', async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();
    vi.mocked(createKnowledgeBase)
      .mockRejectedValueOnce(new Error('知识库暂时无法创建，请稍后重试。'))
      .mockResolvedValueOnce(base);
    render(<KnowledgeBaseListPage onNavigate={onNavigate} />);

    await screen.findByText('还没有知识库');
    await user.type(screen.getByRole('textbox', { name: '新知识库名称' }), '产品使用手册');
    await user.type(screen.getByRole('textbox', { name: '知识库用途说明' }), '回答安装问题');
    await user.click(screen.getByRole('button', { name: '创建并导入资料' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('名称和说明已保留');
    expect(screen.getByRole('textbox', { name: '新知识库名称' })).toHaveValue('产品使用手册');

    await user.click(screen.getByRole('button', { name: '创建并导入资料' }));

    expect(createKnowledgeBase).toHaveBeenCalledTimes(2);
    expect(createKnowledgeBase).toHaveBeenLastCalledWith({
      name: '产品使用手册',
      description: '回答安装问题',
    });
    expect(onNavigate).toHaveBeenCalledWith('/knowledge/kb-1');
  });
});

describe('KnowledgeBasePage', () => {
  it('shows the four-step state and gates Agent binding until a document is ready', async () => {
    render(<KnowledgeBasePage knowledgeBaseId="kb-1" onNavigate={vi.fn()} />);

    expect(await screen.findByRole('heading', { name: '产品使用手册' })).toBeInTheDocument();
    expect(screen.getByText('1. 创建知识库')).toBeInTheDocument();
    expect(screen.getByText('2. 导入资料')).toBeInTheDocument();
    expect(screen.getByText('3. 自动处理')).toBeInTheDocument();
    expect(screen.getByText('4. 绑定 Agent')).toBeInTheDocument();
    expect(screen.getByText('先等待至少一份资料处理完成')).toBeInTheDocument();
  });

  it('makes Agent binding discoverable after processing and confirms successful binding', async () => {
    const user = userEvent.setup();
    vi.mocked(getKnowledgeBase).mockResolvedValue({
      ...base,
      document_count: 1,
      ready_count: 1,
    });
    vi.mocked(listKnowledgeDocuments).mockResolvedValue([readyDocument]);
    vi.mocked(listAgents).mockResolvedValue([{
      agent_id: 'support-agent',
      name: '售后助手',
      description: '回答产品问题',
      avatar: 'bot',
      status: 'published',
      current_version_id: 'v1',
    }]);
    render(<KnowledgeBasePage knowledgeBaseId="kb-1" onNavigate={vi.fn()} />);

    const binding = await screen.findByRole('checkbox', { name: /售后助手/ });
    expect(binding).not.toBeChecked();
    await user.click(binding);

    await waitFor(() => expect(bindAgentKnowledge).toHaveBeenCalledWith('support-agent', 'kb-1'));
    expect(await screen.findByRole('status')).toHaveTextContent('已允许 售后助手 使用这个知识库');
  });
});
