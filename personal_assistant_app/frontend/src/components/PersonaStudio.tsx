import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";
import {
  BriefcaseBusiness,
  Check,
  ChevronLeft,
  Grid2X2,
  GraduationCap,
  Heart,
  List,
  Lock,
  MapPin,
  Pencil,
  Plus,
  Printer,
  Quote,
  Search,
  SlidersHorizontal,
  Target,
  Trash2,
  UserRound,
} from "lucide-react";
import type { PersonaItem, ProfileDashboard } from "../types";

interface PersonaProfileCard {
  id: string;
  name: string;
  englishName: string;
  segment: string;
  age: string;
  occupation: string;
  city: string;
  quote: string;
  bio: string;
  color: string;
  avatar: string;
  tags: string[];
  metrics: Record<string, number>;
  goals: string[];
  pains: string[];
  needs: string[];
  channels: string[];
  scenario: string;
}

interface PersonaStudioProps {
  profile: ProfileDashboard;
  personaDraft: PersonaItem[];
  rulesDraft: string;
  notice: string;
  onBack: () => void;
  onPersonaDraftChange: (items: PersonaItem[]) => void;
  onRulesDraftChange: (value: string) => void;
  onSave: () => void;
}

const personaColors = ["#ef8791", "#8fcdbc", "#8299c4", "#f1c85f", "#8f79a0", "#e9a46f", "#70b8b2", "#566f98"];

function cx(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}

function splitRules(value: string) {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

function clamp(value: number) {
  return Math.min(100, Math.max(0, value));
}

function metricObject(items: PersonaItem[], offset = 0) {
  const source = items.length ? items : [{ label: "理解度", value: 76 }];
  return Object.fromEntries(
    source.slice(0, 5).map((item, index) => [item.label || `维度 ${index + 1}`, clamp(item.value + offset - index * 2)]),
  );
}

function buildPersonaProfiles(profile: ProfileDashboard, personaDraft: PersonaItem[], rulesDraft: string): PersonaProfileCard[] {
  const name = profile.user.name || "我";
  const tags = profile.user.tags.length ? profile.user.tags : ["长期主义者", "结构化思考", "温和而坚定"];
  const rules = splitRules(rulesDraft);
  const goals = rules.length ? rules : profile.rules;
  const knowledge = profile.knowledge_base.map((item) => item.name).join("、") || "个人知识库";
  const avatarBase = "/persona-avatars";

  return [
    {
      id: "core-self",
      name,
      englishName: "Digital Self",
      segment: tags[0] ?? "核心画像",
      age: `${profile.user.days_together} 天`,
      occupation: profile.user.title,
      city: "长期记忆",
      quote: "先看长期价值，再决定当下动作。",
      bio: `知伴围绕 ${knowledge} 持续更新对你的理解，并把画像维度保持在可查看、可修正、可删除的状态。`,
      color: personaColors[0],
      avatar: `${avatarBase}/avatar-01.svg`,
      tags: tags.slice(0, 3),
      metrics: metricObject(personaDraft, 4),
      goals: goals.slice(0, 3),
      pains: ["跨场景信息容易混在一起", "旧记忆需要定期复核", "重要判断需要保留证据"],
      needs: ["可编辑画像维度", "可追溯记忆来源", "隐私边界可控"],
      channels: ["知己", "工作", "学习", "智购"],
      scenario: "进入任意 Agent 前，先用这份核心画像判断语气、证据密度、行动颗粒度和记忆权限。",
    },
    {
      id: "work-self",
      name: `工作中的${name}`,
      englishName: "Work Mode",
      segment: "工作决策型",
      age: `${profile.stats.work_rules || goals.length} 条规则`,
      occupation: "产品与协作",
      city: "工作区",
      quote: goals[0] ?? "先给结论，再给风险和下一步。",
      bio: "工作画像强调结构化表达、边界感、复盘意识和对同事协作成本的敏感度。",
      color: personaColors[1],
      avatar: `${avatarBase}/avatar-02.svg`,
      tags: ["结构化表达", "风险前置", "结论清晰"],
      metrics: metricObject(personaDraft, 0),
      goals: ["把模糊需求拆成可执行计划", "让汇报先有结论和证据", "保留关键沟通规则"],
      pains: ["过度发散会拖慢决策", "上下文缺失会让语气失准", "多人协作时版本容易漂移"],
      needs: ["岗位规则沉淀", "项目上下文召回", "可复制交付物"],
      channels: ["工作 Agent", "项目文档", "会议纪要"],
      scenario: "处理汇报、日报、计划和跨团队沟通时，优先调用工作画像和岗位规则。",
    },
    {
      id: "learning-self",
      name: `学习中的${name}`,
      englishName: "Learning Mode",
      segment: "学习成长型",
      age: `${profile.stats.learning_assets || 0} 个素材`,
      occupation: "持续学习者",
      city: "学习区",
      quote: "把碎片输入变成能复习、能迁移的知识。",
      bio: "学习画像关注概念掌握、错题轨迹、资料沉淀和下一步练习安排。",
      color: personaColors[2],
      avatar: `${avatarBase}/avatar-03.svg`,
      tags: ["概念卡片", "错题复盘", "导图学习"],
      metrics: metricObject(personaDraft, -4),
      goals: ["形成可复习的知识资产", "发现高频误区", "把资料整理成路径"],
      pains: ["概念边界容易混淆", "学习材料分散", "复习节奏容易被打断"],
      needs: ["导师式讲解", "错题回看", "学习计划"],
      channels: ["学习 Agent", "知识库", "日记"],
      scenario: "导入资料、提问或做练习时，围绕学习画像给出讲解深度和复习安排。",
    },
    {
      id: "life-self",
      name: `生活里的${name}`,
      englishName: "Life Mode",
      segment: "生活关系型",
      age: `${profile.diary.length} 篇日记`,
      occupation: "生活记录者",
      city: "生活区",
      quote: "重要体验不只被记住，也要被温柔地整理。",
      bio: "生活画像把关系、习惯、情绪、健康和日常偏好沉淀成可解释的长期记忆。",
      color: personaColors[3],
      avatar: `${avatarBase}/avatar-04.svg`,
      tags: ["关系节奏", "习惯记录", "情绪线索"],
      metrics: metricObject(personaDraft, -1),
      goals: ["记录值得保留的共同经历", "让提醒更贴合真实关系", "减少重复解释个人偏好"],
      pains: ["私人信息需要更高边界", "生活记忆容易过期", "情绪内容不适合粗暴归纳"],
      needs: ["日记编辑", "敏感信息隔离", "授权共享"],
      channels: ["知己", "日记", "生活知识库"],
      scenario: "写日记、整理关系或回看生活片段时，优先使用生活画像和隐私偏好。",
    },
    {
      id: "memory-guardian",
      name: "记忆守护者",
      englishName: "Memory Guard",
      segment: "记忆控制型",
      age: `${profile.stats.memory_count.toLocaleString()} 条记忆`,
      occupation: "隐私与证据",
      city: "记忆中心",
      quote: "画像可以进化，但控制权始终留在你手里。",
      bio: "记忆守护画像负责检查可编辑性、敏感信息隔离、跨场景授权和长期记忆的可信度。",
      color: personaColors[4],
      avatar: `${avatarBase}/avatar-05.svg`,
      tags: ["权限控制", "证据追溯", "长期维护"],
      metrics: metricObject(personaDraft, 2),
      goals: ["及时纠正不准确记忆", "清理过期或敏感内容", "让画像来源可解释"],
      pains: ["自动学习可能过度", "跨场景调用需要授权", "删除和导出入口必须清楚"],
      needs: ["记忆搜索", "一键纠正", "偏好开关"],
      channels: ["记忆管理中心", "隐私控制", "知识库"],
      scenario: "当你查看、修改、删除记忆或关闭自动学习时，使用这份画像判断安全边界。",
    },
  ];
}

function PersonaRadar({ metrics, color }: { metrics: Record<string, number>; color: string }) {
  const entries = Object.entries(metrics).slice(0, 5);
  const center = 90;
  const radius = 58;
  const pointsForLevel = (level: number) =>
    entries
      .map((_, index) => {
        const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
        return `${center + Math.cos(angle) * radius * level},${center + Math.sin(angle) * radius * level}`;
      })
      .join(" ");
  const dataPoints = entries
    .map(([, value], index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
      const amount = clamp(value) / 100;
      return `${center + Math.cos(angle) * radius * amount},${center + Math.sin(angle) * radius * amount}`;
    })
    .join(" ");

  return (
    <svg className="persona-kit-radar" viewBox="0 0 180 180" role="img" aria-label="画像维度雷达图">
      <g className="persona-kit-radar-grid">
        {[0.33, 0.66, 1].map((level) => (
          <polygon key={level} points={pointsForLevel(level)} />
        ))}
        {entries.map(([label], index) => {
          const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
          const x = center + Math.cos(angle) * radius;
          const y = center + Math.sin(angle) * radius;
          return <line key={label} x1={center} y1={center} x2={x} y2={y} />;
        })}
      </g>
      <polygon className="persona-kit-radar-fill" points={dataPoints} style={{ "--persona-accent": color } as CSSProperties} />
      {entries.map(([label], index) => {
        const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
        const x = center + Math.cos(angle) * (radius + 22);
        const y = center + Math.sin(angle) * (radius + 16);
        return (
          <text key={label} x={x} y={y} textAnchor={x < center - 8 ? "end" : x > center + 8 ? "start" : "middle"} dominantBaseline="middle">
            {label}
          </text>
        );
      })}
    </svg>
  );
}

function PersonaCardButton({
  persona,
  index,
  active,
  viewMode,
  onSelect,
}: {
  persona: PersonaProfileCard;
  index: number;
  active: boolean;
  viewMode: "grid" | "list";
  onSelect: () => void;
}) {
  return (
    <button
      className={cx("persona-kit-card", active && "active", viewMode === "list" && "list")}
      style={{ "--persona-accent": persona.color } as CSSProperties}
      onClick={onSelect}
    >
      <span className="persona-kit-card-kicker">{String(index + 1).padStart(2, "0")} / USER PERSONA</span>
      <span className="persona-kit-card-name">{persona.name} · {persona.englishName}</span>
      <span className="persona-kit-card-title">{persona.segment}</span>
      <span className="persona-kit-card-meta">{persona.occupation} · {persona.city}</span>
      <span className="persona-kit-card-quote">“{persona.quote}”</span>
      <img className="persona-kit-avatar" src={persona.avatar} alt={`${persona.name} 画像头像`} />
      <span className="persona-kit-tags">
        {persona.tags.slice(0, 3).map((tag) => (
          <i key={tag}>{tag}</i>
        ))}
      </span>
    </button>
  );
}

export function PersonaStudio({
  profile,
  personaDraft,
  rulesDraft,
  notice,
  onBack,
  onPersonaDraftChange,
  onRulesDraftChange,
  onSave,
}: PersonaStudioProps) {
  const [query, setQuery] = useState("");
  const [segment, setSegment] = useState("全部");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const personas = useMemo(() => buildPersonaProfiles(profile, personaDraft, rulesDraft), [personaDraft, profile, rulesDraft]);
  const [selectedId, setSelectedId] = useState(personas[0]?.id ?? "");
  const segments = useMemo(() => ["全部", ...Array.from(new Set(personas.map((item) => item.segment)))], [personas]);
  const filteredPersonas = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase();
    return personas.filter((persona) => {
      const matchesSegment = segment === "全部" || persona.segment === segment;
      const text = `${persona.name} ${persona.englishName} ${persona.segment} ${persona.occupation} ${persona.city} ${persona.tags.join(" ")}`.toLocaleLowerCase();
      return matchesSegment && (!normalized || text.includes(normalized));
    });
  }, [personas, query, segment]);
  const selectedPersona = personas.find((persona) => persona.id === selectedId) ?? filteredPersonas[0] ?? personas[0];

  useEffect(() => {
    if (!selectedPersona) return;
    if (!filteredPersonas.some((persona) => persona.id === selectedPersona.id)) {
      setSelectedId(filteredPersonas[0]?.id ?? personas[0]?.id ?? "");
    }
  }, [filteredPersonas, personas, selectedPersona]);

  function updatePersonaItem(index: number, patch: Partial<PersonaItem>) {
    onPersonaDraftChange(personaDraft.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)));
  }

  return (
    <section className="persona-studio">
      <div className="persona-kit-hero">
        <button className="persona-back-button" onClick={onBack}>
          <ChevronLeft size={18} />
          返回档案
        </button>
        <div>
          <span className="persona-kit-eyebrow">
            <i />
            PERSONA DESIGN SYSTEM
          </span>
          <h2>我的画像库</h2>
          <p>把长期记忆、知识库、做事原则和隐私边界整理成可浏览、可筛选、可修正的个人画像。</p>
        </div>
        <div className="persona-kit-stats">
          <div>
            <b>{personas.length}</b>
            <span>Persona Profiles</span>
          </div>
          <div>
            <b>{segments.length - 1}</b>
            <span>User Segments</span>
          </div>
        </div>
      </div>

      {notice && <div className="profile-notice">{notice}</div>}

      <div className="persona-kit-toolbar">
        <label className="persona-kit-search">
          <Search size={20} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索姓名、职业、城市或标签" />
        </label>
        <div className="persona-kit-filters">
          <SlidersHorizontal size={17} />
          {segments.map((item) => (
            <button className={cx(segment === item && "active")} key={item} onClick={() => setSegment(item)}>
              {item}
            </button>
          ))}
        </div>
        <div className="persona-kit-view-toggle">
          <button className={cx(viewMode === "grid" && "active")} onClick={() => setViewMode("grid")} title="卡片视图">
            <Grid2X2 size={18} />
          </button>
          <button className={cx(viewMode === "list" && "active")} onClick={() => setViewMode("list")} title="列表视图">
            <List size={18} />
          </button>
          <button onClick={() => window.print()} title="打印画像">
            <Printer size={18} />
          </button>
        </div>
      </div>

      <div className="persona-kit-shell">
        <section className="persona-kit-gallery">
          <div className="persona-kit-section-head">
            <h3>画像卡片</h3>
            <span>显示 {filteredPersonas.length} / {personas.length}</span>
          </div>
          <div className={cx("persona-kit-cards", viewMode === "list" && "list")}>
            {filteredPersonas.map((persona, index) => (
              <PersonaCardButton
                key={persona.id}
                persona={persona}
                index={index}
                active={selectedPersona?.id === persona.id}
                viewMode={viewMode}
                onSelect={() => setSelectedId(persona.id)}
              />
            ))}
          </div>
        </section>

        <aside className="persona-kit-detail">
          {selectedPersona ? (
            <>
              <span className="persona-kit-detail-label">SELECTED PERSONA</span>
              <div className="persona-kit-detail-top">
                <div>
                  <h3>{selectedPersona.name}</h3>
                  <p>{selectedPersona.segment} · {selectedPersona.englishName}</p>
                </div>
                <img src={selectedPersona.avatar} alt={`${selectedPersona.name} 画像头像`} />
              </div>
              <div className="persona-kit-pills">
                <span><UserRound size={14} />{selectedPersona.age}</span>
                <span><BriefcaseBusiness size={14} />{selectedPersona.occupation}</span>
                <span><MapPin size={14} />{selectedPersona.city}</span>
              </div>
              <blockquote>
                <Quote size={20} />
                {selectedPersona.quote}
              </blockquote>
              <p className="persona-kit-bio">{selectedPersona.bio}</p>
              <div className="persona-kit-detail-tabs">
                <span className="active">洞察</span>
                <span>特征数据</span>
                <span>场景渠道</span>
              </div>
              <div className="persona-kit-detail-grid">
                <div>
                  <h4><Target size={15} />核心目标 · Goals</h4>
                  {selectedPersona.goals.map((item) => <p key={item}>{item}</p>)}
                </div>
                <div>
                  <h4><Lock size={15} />主要痛点 · Pains</h4>
                  {selectedPersona.pains.map((item) => <p key={item}>{item}</p>)}
                </div>
              </div>
              <div className="persona-kit-needs">
                <h4><Heart size={15} />关键需求 · Needs</h4>
                <div>
                  {selectedPersona.needs.map((item) => <span key={item}>{item}</span>)}
                </div>
              </div>
              <div className="persona-kit-radar-wrap">
                <PersonaRadar metrics={selectedPersona.metrics} color={selectedPersona.color} />
                <div>
                  <h4><GraduationCap size={15} />场景</h4>
                  <p>{selectedPersona.scenario}</p>
                  <div className="persona-kit-channel-row">
                    {selectedPersona.channels.map((item) => <span key={item}>{item}</span>)}
                  </div>
                </div>
              </div>
            </>
          ) : (
            <p className="empty-state">暂无画像。</p>
          )}
        </aside>
      </div>

      <div className="persona-kit-editors">
        <section className="card persona-editor-card">
          <div className="card-headline">
            <div>
              <div className="card-label">EDIT PERSONA</div>
              <h2>画像维度</h2>
            </div>
            <button className="primary-button" onClick={onSave}>
              <Check size={16} />
              保存画像
            </button>
          </div>
          <div className="persona-edit-list">
            {personaDraft.map((item, index) => (
              <div className="persona-edit-row enhanced" key={`${item.label}-${index}`}>
                <input value={item.label} onChange={(event) => updatePersonaItem(index, { label: event.target.value })} />
                <input type="range" min={0} max={100} value={item.value} onChange={(event) => updatePersonaItem(index, { value: Number(event.target.value) })} />
                <b>{item.value}</b>
                <button
                  className="tiny-action"
                  onClick={() => onPersonaDraftChange(personaDraft.filter((_, itemIndex) => itemIndex !== index))}
                  disabled={personaDraft.length <= 3}
                  title="删除维度"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
          <button className="outline-button" onClick={() => onPersonaDraftChange([...personaDraft, { label: "新维度", value: 60 }])} disabled={personaDraft.length >= 8}>
            <Plus size={16} />
            增加维度
          </button>
        </section>

        <section className="card rules-card persona-kit-rules-editor">
          <div className="card-headline">
            <div>
              <div className="card-label">MY RULES</div>
              <h2>画像规则</h2>
            </div>
            <button className="outline-button" onClick={onSave}>
              <Pencil size={16} />
              更新
            </button>
          </div>
          <textarea className="rules-editor" value={rulesDraft} onChange={(event) => onRulesDraftChange(event.target.value)} />
        </section>
      </div>
    </section>
  );
}
