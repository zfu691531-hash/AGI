import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { DatasetWorkbench } from './DatasetWorkbench';

const api = vi.hoisted(() => ({
  listDatasets: vi.fn(),
  getDataset: vi.fn(),
  importDataset: vi.fn(),
  deleteDataset: vi.fn(),
  createDatasetJob: vi.fn(),
}));
vi.mock('../api/client', () => api);

const dataset = {
  dataset_uuid: 'd1',
  name: 'Agent 回归集',
  description: '检查客服 Agent 的关键路径',
  purpose: 'evaluation' as const,
  source_type: 'manual' as const,
  data_format: 'jsonl' as const,
  status: 'ready' as const,
  sample_count: 12,
  valid_count: 11,
  warning_count: 1,
  token_estimate: 860,
  content_sha256: 'abc123def456abc123def456',
  schema: { input: 'string', expected: 'string' },
  tags: ['客服', '回归'],
  source_audit: { importer: 'sophie-dataset-importer/1', content_bytes: 2048 },
};
const detail = {
  ...dataset,
  samples: [{ sample_uuid: 's1', sample_index: 0, content: { input: '查询订单', expected: '先核验身份' }, validation_status: 'valid' as const }],
  jobs: [],
};

describe('DatasetWorkbench', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => mock.mockReset());
    api.listDatasets.mockResolvedValue([dataset]);
    api.getDataset.mockResolvedValue(detail);
    api.importDataset.mockResolvedValue({ ...dataset, dataset_uuid: 'd2', name: '新训练集', sample_count: 1 });
    api.createDatasetJob.mockResolvedValue({
      job_uuid: 'j1',
      dataset_uuid: 'd1',
      kind: 'agent_evaluation',
      status: 'waiting_for_executor',
      target_id: 'support-agent',
      config: {},
      next_step: '配置 Agent 评测执行器后提交此任务；执行结果将关联到运行记录。',
    });
  });

  it('loads dataset detail and creates an honest waiting evaluation job', async () => {
    render(<DatasetWorkbench onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: /Agent 回归集/ }));
    expect(await screen.findByRole('heading', { name: 'Agent 回归集' })).toBeInTheDocument();
    expect(screen.getByText((_, element) => element?.tagName === 'PRE' && Boolean(element.textContent?.includes('查询订单')))).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '配置评测' }));
    fireEvent.change(screen.getByPlaceholderText('例如：customer-support-agent'), { target: { value: 'support-agent' } });
    fireEvent.click(screen.getByRole('button', { name: '保存准备任务' }));

    await waitFor(() => expect(api.createDatasetJob).toHaveBeenCalledWith('d1', expect.objectContaining({
      kind: 'agent_evaluation',
      target_id: 'support-agent',
      metric: 'pass_rate',
    })));
    expect(await screen.findByText('Agent 评测配置已保存，正在等待评测执行器。')).toBeInTheDocument();
    expect(screen.getByText('等待执行器')).toBeInTheDocument();
  });

  it('imports pasted data through the backend contract', async () => {
    render(<DatasetWorkbench onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: '导入数据集' }));
    fireEvent.click(screen.getByRole('button', { name: /粘贴数据/ }));
    fireEvent.change(screen.getByPlaceholderText('例如：客服指令微调集 v1'), { target: { value: '新训练集' } });
    fireEvent.change(screen.getByPlaceholderText('{"instruction":"…","output":"…"}'), { target: { value: '{"instruction":"hi","output":"hello"}' } });
    fireEvent.click(screen.getByRole('button', { name: '校验并导入' }));

    await waitFor(() => expect(api.importDataset).toHaveBeenCalledWith(expect.objectContaining({
      name: '新训练集',
      source_type: 'manual',
      content: '{"instruction":"hi","output":"hello"}',
    })));
  });
});
