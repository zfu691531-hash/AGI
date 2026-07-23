export type MemoryRegion = {
  id: string;
  neuralId: string;
  label: string;
  detail: string;
  description: string;
  marker: string;
  memoryTypes: string[];
  mapping: string;
  processorOnly?: boolean;
};

export const memoryRegions: MemoryRegion[] = [
  {
    id: 'language',
    neuralId: 'language',
    label: '语言网络',
    detail: '理解与表达',
    description: '理解、叙事化和显式推理；它会参与所有记忆的使用，但不是一个记忆文件夹。',
    marker: '01',
    memoryTypes: [],
    mapping: '处理区 · 不单独存储记忆',
    processorOnly: true,
  },
  {
    id: 'thalamus',
    neuralId: 'thalamus',
    label: '丘脑',
    detail: '信息门控',
    description: '按目标、注意、权限与风险路由信息；它会决定哪些记忆进入当前上下文。',
    marker: '02',
    memoryTypes: [],
    mapping: '处理区 · 不单独存储记忆',
    processorOnly: true,
  },
  {
    id: 'working',
    neuralId: 'prefrontal',
    label: '前额叶',
    detail: '工作记忆',
    description: '维持当前目标、任务规则和临时上下文。',
    marker: '03',
    memoryTypes: ['working'],
    mapping: '实际类型：工作记忆',
  },
  {
    id: 'episodic',
    neuralId: 'hippocampus',
    label: '海马体',
    detail: '情景与事件',
    description: '绑定人物、时间、地点和经历线索，适合回看发生过什么。',
    marker: '04',
    memoryTypes: ['episodic', 'event', 'conversation'],
    mapping: '实际类型：情景、事件、对话',
  },
  {
    id: 'preference',
    neuralId: 'amygdala',
    label: '杏仁核',
    detail: '偏好与边界',
    description: '保存稳定偏好、禁忌和边界，让 Sophie 的选择更符合你。',
    marker: '05',
    memoryTypes: ['preference', 'boundary'],
    mapping: '实际类型：偏好、边界',
  },
  {
    id: 'basal_ganglia',
    neuralId: 'basal_ganglia',
    label: '基底节',
    detail: '奖励与习惯',
    description: '根据反馈强化选择和行动倾向；它会调制程序与偏好记忆，但不单独存储。',
    marker: '06',
    memoryTypes: [],
    mapping: '处理区 · 不单独存储记忆',
    processorOnly: true,
  },
  {
    id: 'procedural',
    neuralId: 'cerebellum',
    label: '小脑',
    detail: '程序与纠正',
    description: '保存做事步骤、可复用经验和纠错规则。',
    marker: '07',
    memoryTypes: ['procedural', 'correction'],
    mapping: '实际类型：程序、纠正',
  },
  {
    id: 'semantic',
    neuralId: 'neocortex',
    label: '新皮层',
    detail: '事实与关系',
    description: '保存逐渐稳定的事实、概念、个人资料、项目和关系。',
    marker: '08',
    memoryTypes: ['semantic', 'fact', 'profile', 'project', 'relationship', 'drawing'],
    mapping: '实际类型：语义、事实、资料、项目、关系',
  },
  {
    id: 'dream',
    neuralId: 'default_mode',
    label: '默认模式网络',
    detail: '梦境整理',
    description: '离线重放和抽象记忆；建议经你确认后才会写入正式记忆。',
    marker: '09',
    memoryTypes: ['dream'],
    mapping: '实际类型：梦境整理结果',
  },
];

export const memoryTypeLabels: Record<string, string> = {
  working: '工作',
  episodic: '情景',
  event: '事件',
  conversation: '对话',
  preference: '偏好',
  boundary: '边界',
  procedural: '程序',
  correction: '纠正',
  semantic: '语义',
  fact: '事实',
  profile: '个人资料',
  project: '项目',
  relationship: '关系',
  drawing: '绘图',
  dream: '梦境',
};

export function memoryTypeLabel(type: string) {
  return memoryTypeLabels[type] || type || '未分类';
}

export function regionForMemoryType(type: string) {
  return memoryRegions.find(region => region.memoryTypes.includes(type));
}
