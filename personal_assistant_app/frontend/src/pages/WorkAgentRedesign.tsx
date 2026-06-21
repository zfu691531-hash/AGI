import { useEffect, useMemo, useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  ArrowUp,
  BarChart3,
  Bell,
  BookOpen,
  BriefcaseBusiness,
  CalendarClock,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Copy,
  CornerDownLeft,
  Database,
  Download,
  FileText,
  GraduationCap,
  Home,
  Link2,
  MessageSquare,
  MessageSquareText,
  Mic2,
  MoreHorizontal,
  PanelRightClose,
  PanelRightOpen,
  Paperclip,
  Play,
  Plus,
  Presentation,
  Search,
  Settings,
  Share2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Target,
  Users,
  WandSparkles,
  X,
  Zap,
} from "lucide-react";
import { generateWork } from "../api/client";
import type { PageKey, ProfileDashboard } from "../types";
import "./WorkAgentRedesign.css";

type WorkView = "home" | "workspace";

type WorkToolKey =
  | "chat"
  | "ppt"
  | "daily_plan"
  | "daily_report"
  | "weekly_report"
  | "polish"
  | "briefing_coach"
  | "communication"
  | "project"
  | "research"
  | "manage_up"
  | "manage_down"
  | "customer"
  | "todo"
  | "schedule"
  | "skill";

interface ChatMessage {
  id: string;
  role: "ai" | "user";
  content: string;
  time: string;
}

interface WorkTodo {
  id: string;
  title: string;
  detail: string;
  priority: "高" | "中" | "低";
  done: boolean;
}

interface WorkScheduleItem {
  id: string;
  time: string;
  title: string;
  people: string;
}

interface WorkOutput {
  title: string;
  content: string;
  status: string;
  risks: string[];
  actions: string[];
}

interface WorkAgentRedesignProps {
  profile: ProfileDashboard;
  onNavigate: (page: PageKey) => void;
}

const toolLabels: Record<WorkToolKey, string> = {
  chat: "对话工作助手",
  ppt: "PPT 生成/改稿",
  daily_plan: "今日工作计划",
  daily_report: "今日工作日报",
  weekly_report: "工作周报",
  polish: "口述润色转发",
  briefing_coach: "汇报教练",
  communication: "沟通代理",
  project: "项目推进",
  research: "项目研究",
  manage_up: "向上管理",
  manage_down: "向下管理",
  customer: "客户管理",
  todo: "记录待办",
  schedule: "编辑日程",
  skill: "拓展工作技能",
};

const toolCards: Array<{ key: WorkToolKey; label: string; desc: string; icon: LucideIcon }> = [
  { key: "chat", label: "对话执行", desc: "把领导需求转成动作", icon: MessageSquare },
  { key: "ppt", label: "PPT", desc: "生成大纲 / 上传改稿", icon: Presentation },
  { key: "daily_plan", label: "计划", desc: "今日安排和优先级", icon: CalendarClock },
  { key: "daily_report", label: "日报", desc: "成果、问题、明日计划", icon: FileText },
  { key: "weekly_report", label: "周报", desc: "本周进展和下周重点", icon: BookOpen },
  { key: "polish", label: "润色", desc: "口述转可复制文字", icon: Mic2 },
  { key: "briefing_coach", label: "汇报", desc: "结构、追问和答法", icon: Target },
  { key: "communication", label: "沟通", desc: "同事协作与冲突处理", icon: MessageSquareText },
  { key: "project", label: "推进", desc: "拆风险、卡节点", icon: BriefcaseBusiness },
  { key: "research", label: "研究", desc: "问题框架和调研结论", icon: Search },
  { key: "manage_up", label: "向上", desc: "管理领导预期", icon: Users },
  { key: "manage_down", label: "向下", desc: "委派、验收、反馈", icon: GraduationCap },
  { key: "customer", label: "客户", desc: "对外沟通和推进", icon: ShieldCheck },
  { key: "todo", label: "待办", desc: "记录和拆分任务", icon: Check },
  { key: "schedule", label: "日程", desc: "安排时间块", icon: CalendarDays },
  { key: "skill", label: "技能", desc: "岗位专家成长", icon: Sparkles },
];

const primaryToolKeys: WorkToolKey[] = ["chat", "ppt", "daily_plan", "daily_report"];

const commandItems: Array<{ icon: LucideIcon; label: string; shortcut: string; tool: WorkToolKey }> = [
  { icon: Presentation, label: "生成一份产品方案 PPT", shortcut: "P", tool: "ppt" },
  { icon: ClipboardList, label: "整理今日工作日报", shortcut: "D", tool: "daily_report" },
  { icon: CalendarClock, label: "规划今天的工作安排", shortcut: "T", tool: "daily_plan" },
  { icon: MessageSquareText, label: "润色一段向上汇报", shortcut: "R", tool: "briefing_coach" },
];

function nowTime() {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date());
}

function cx(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}

function normalizeWorkText(text: string) {
  return text.replace(/\s+/g, " ").trim();
}

async function copyToClipboard(text: string) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // Local preview can deny clipboard access; the textarea fallback keeps copy working.
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  document.execCommand("copy");
  textarea.remove();
}

function detectWorkTool(text: string): WorkToolKey {
  const lower = text.toLocaleLowerCase();
  if (lower.includes("ppt") || lower.includes("幻灯") || lower.includes("汇报材料")) return "ppt";
  if (text.includes("周报")) return "weekly_report";
  if (text.includes("日报")) return "daily_report";
  if (text.includes("计划") || text.includes("安排")) return "daily_plan";
  if (text.includes("口述") || text.includes("润色") || text.includes("转发") || text.includes("复制")) return "polish";
  if (text.includes("汇报") || text.includes("述职") || text.includes("答辩")) return "briefing_coach";
  if (text.includes("沟通") || text.includes("回复") || text.includes("同事")) return "communication";
  if (text.includes("向上") || text.includes("领导") || text.includes("老板")) return "manage_up";
  if (text.includes("下属") || text.includes("团队") || text.includes("委派")) return "manage_down";
  if (text.includes("客户") || text.includes("对外")) return "customer";
  if (text.includes("待办") || text.includes("todo") || text.includes("记一下")) return "todo";
  if (text.includes("日程") || text.includes("会议")) return "schedule";
  if (text.includes("研究") || text.includes("调研") || text.includes("竞品")) return "research";
  if (text.includes("项目") || text.includes("推进") || text.includes("风险")) return "project";
  if (text.includes("学习") || text.includes("技能") || text.includes("成长")) return "skill";
  return "chat";
}

function buildDefaultOutput(
  tool: WorkToolKey,
  rawText: string,
  counterpart: string,
  tone: string,
  pptFileName: string,
  todos: WorkTodo[],
  schedule: WorkScheduleItem[],
): WorkOutput {
  const text = normalizeWorkText(rawText) || "今天需要推进个人工作助手产品落地。";
  const todoLines = todos.length
    ? todos.map((item, index) => `${index + 1}. ${item.done ? "已完成" : `${item.priority}优先`}：${item.title}`).join("\n")
    : "暂无待办，可先新增今天最重要的 3 件事。";
  const scheduleLines = schedule.length ? schedule.map((item) => `${item.time} ${item.title}`).join("\n") : "暂无日程。";
  const commonActions = ["确认最终接收人", "复制发送或导出为 Markdown", "把关键事项同步到待办或日程"];
  const commonRisks = ["避免承诺不可控时间", "涉及数据结论时补充来源", "对外发送前确认敏感信息"];

  const contentByTool: Record<WorkToolKey, string> = {
    chat: `我已理解你的需求：${text}\n\n建议先按“目标 - 受众 - 产出物 - 下一步”的方式处理。当前可以先产出一份可汇报版本，再拆成今天的待办和日程，避免只停留在想法层。`,
    ppt: `PPT 任务单\n\n目标：围绕“个人工作助手如何帮助我成为岗位专家”生成一版可汇报材料。\n素材：${pptFileName || "暂未上传文件，可直接按需求生成新稿"}\n受众：${counterpart}\n语气：${tone}\n\n建议页结构：\n1. 封面：个人工作助手 · 岗位专家模式\n2. 背景：岗位中的高频痛点，沟通、汇报、计划、项目推进割裂\n3. 核心定位：不是聊天工具，而是持续理解岗位上下文的工作智能体\n4. 功能地图：PPT、计划、日报周报、润色、汇报教练、沟通代理、项目推进、上下级和客户管理\n5. 关键流程：领导需求输入 -> AI 拆解 -> 生成成果 -> 同步待办/日程 -> 复盘沉淀\n6. 可落地界面：今日入口、成果画布、上下文检查器\n7. 下一步：接入真实文档编辑、组织知识库和工作记忆\n\n如果是改稿：优先检查标题是否像结论、每页是否只有一个主张、风险和下一步是否清楚。`,
    daily_plan: `今日工作计划\n\n核心目标：把个人工作助手定位落成可演示、可汇报、可继续开发的产品界面。\n\n今日待办：\n${todoLines}\n\n日程安排：\n${scheduleLines}\n\n建议节奏：上午处理结构和关键风险，下午推动评审和沟通，傍晚生成日报并沉淀明天计划。`,
    daily_report: `今日工作日报\n\n今日完成：\n- 明确个人工作助手定位：帮助用户成为岗位专家，而不是泛聊天助手。\n- 梳理核心功能：PPT、计划、日报周报、润色、汇报教练、沟通、项目推进和关系管理。\n- 推进前端工作台：对话、成果画布、上下文、待办和日程可以在同一界面联动。\n\n问题与风险：\n- PPT 真实改稿需要后续接入文档解析和生成服务。\n- 工作记忆与权限边界需要明确，避免把敏感信息自动沉淀。\n\n明日计划：\n- 补充真实文件编辑能力。\n- 增加工作场景模板和岗位画像配置。\n- 准备一版面向领导的演示话术。`,
    weekly_report: `工作周报\n\n本周重点：围绕个人工作助手完成产品定位、功能地图和前端工作流升级。\n\n关键进展：\n1. 产品定位从“AI 助手”收敛为“岗位专家养成系统”。\n2. 功能覆盖对话执行、PPT 生成/改稿、计划日报周报、沟通与汇报、项目推进、关系管理和技能成长。\n3. 前端从展示页升级为可输入、可生成、可复制、可解释上下文的工作台。\n\n风险：真实 PPT 文件修改、组织知识库接入、长期记忆权限仍需后续工程化。\n\n下周计划：接入文档处理链路，补充模板库，打通工作记忆和项目复盘。`,
    polish: `可直接转发版本\n\n${text}。我这边建议先把目标、风险和下一步拆清楚：目标是尽快完成可演示版本；风险是范围过大导致交付发散；下一步我会先输出一版核心结构，并同步需要你确认的关键点。\n\n更正式版本\n\n关于这个需求，我建议先按最小可演示范围推进：优先保证核心工作流可用，包括对话输入、PPT 材料生成、计划日报周报、沟通与项目推进。文件真实改稿和组织知识库接入可以作为下一阶段能力补齐。`,
    briefing_coach: `汇报教练\n\n30 秒版本：这次界面我把它定位为个人工作助手，核心不是聊天，而是帮用户完成真实工作产出，逐步成为岗位专家。现在已经覆盖 PPT、计划、日报周报、沟通、汇报、项目推进和关系管理，下一步要接入真实文档编辑和工作记忆。\n\n3 分钟结构：\n1. 为什么做：工作信息分散，很多人会表达但难以沉淀成方法。\n2. 做什么：把自然语言需求转成工作成果。\n3. 怎么用：对话输入、能力中心生成、右侧同步上下文。\n4. 风险：文件处理和隐私记忆需要后续工程化。\n5. 要资源：需要文档解析、模板库、工作记忆三条链路支持。`,
    communication: `发给 ${counterpart} 的沟通稿\n\n我理解你担心当前节奏会带来交付风险。我的建议是先不扩大范围，先保留核心闭环：对话输入、工作产出生成、待办日程同步和可复制交付物。这样我们能尽快拿到可演示版本，也方便后续把 PPT 真实改稿、知识库和长期记忆逐步接上。\n\n需要你确认两点：\n1. 本轮演示是否以“可用工作台”为验收标准；\n2. PPT 文件真实编辑是否可以放到下一阶段。`,
    project: `项目推进方案\n\n项目目标：${text}\n\n推进链路：\n1. 需求收敛：确认必须可用的工作场景，不做泛化堆功能。\n2. 原型交付：对话、PPT、计划、日报周报、润色、汇报、项目推进和待办日程先闭环。\n3. 风险拆解：真实文档编辑、长期记忆、权限控制分别建任务。\n4. 评审节奏：今天确认范围，明天演示工作台，下周接入后端能力。`,
    research: `项目研究框架\n\n研究问题：${text}\n\n建议调研维度：\n1. 用户任务：每天最痛的工作产出是什么，PPT、日报、沟通还是项目推进？\n2. 竞品功能：通用聊天助手、办公套件 AI、项目管理工具分别解决到哪一步？\n3. 成功指标：生成内容可复制率、任务同步率、日报周报复用率、用户主动回访率。\n4. 风险边界：隐私数据、组织权限、文件真实性、AI 幻觉。`,
    manage_up: `向上管理方案\n\n给领导同步的版本：\n\n我先把这个产品定位收敛成“个人工作助手”，核心目标是让用户把日常工作沉淀为岗位专家能力。本轮我会先保证可演示闭环：对话输入、PPT 需求生成、计划日报周报、沟通汇报、项目推进、待办日程和技能成长。真实 PPT 文件编辑、组织知识库和长期记忆建议作为下一阶段工程能力。\n\n我需要你帮我确认：本轮优先看体验闭环，还是优先看真实文件处理深度？`,
    manage_down: `向下管理动作\n\n任务委派话术：\n\n这次我们先按“可演示工作台”推进，不追求一次性做完所有底层能力。你负责把 PPT 和日报周报两个场景的输入输出检查清楚：输入要自然，输出要能复制，风险要有提示。今天下班前给我一版问题清单，明天我们一起补交互细节。`,
    customer: `客户沟通稿\n\n我们这次提供的不是普通聊天工具，而是围绕真实工作场景的个人工作助手。它可以把口头需求转成 PPT 大纲、日报周报、项目计划和对外沟通稿，也能把事项同步到待办和日程。对于贵方更关注的客户沟通、项目推进和汇报材料，我们可以先用模板化方式落地，再逐步接入贵方知识库。`,
    todo: `已拆解为待办\n\n1. 明确最终汇报对象和验收标准。\n2. 产出一版 PPT 结构，突出岗位专家定位。\n3. 补齐今日计划、日报和周报模板。\n4. 给领导同步阶段范围，避免预期发散。\n\n这类事项适合记录在今天最重要事项中，按高/中/低优先级推进。`,
    schedule: `日程安排建议\n\n09:30 - 10:00 梳理今天最重要的 3 个目标\n10:30 - 11:00 确认产品定位和必须可用功能\n14:00 - 15:00 准备汇报材料或 PPT 大纲\n16:30 - 17:00 对齐风险和下一步\n17:40 - 18:00 生成日报并沉淀明日计划\n\n如果临时插入会议，优先保护“PPT 结构”和“向上同步”两个时间块。`,
    skill: `岗位专家成长计划\n\n当前成长目标：成为能独立定义、推进和汇报 AI 工作助手产品的人。\n\n4 周路径：\n第 1 周：掌握需求拆解，把领导口头需求转成目标、约束、产出物。\n第 2 周：强化沟通代理能力，能分别处理上级、同事、下属和客户。\n第 3 周：建立项目推进模型，熟悉风险拆解、节点管理和复盘。\n第 4 周：形成可复用资产，沉淀 PPT 模板、日报周报模板、汇报话术和项目研究框架。`,
  };

  return {
    title: tool === "chat" ? "工作助手响应" : toolLabels[tool],
    content: contentByTool[tool],
    status: "已生成可复制工作成果",
    risks: commonRisks,
    actions: commonActions,
  };
}

export function WorkAgentRedesign({ profile, onNavigate }: WorkAgentRedesignProps) {
  const [view, setView] = useState<WorkView>("home");
  const [contextOpen, setContextOpen] = useState(true);
  const [commandOpen, setCommandOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [activeTool, setActiveTool] = useState<WorkToolKey>("chat");
  const [activeTab, setActiveTab] = useState<"outline" | "slides">("outline");
  const [composerText, setComposerText] = useState("帮我把本周的工作进展整理成一份适合向上汇报的 6 页 PPT");
  const [assistantInput, setAssistantInput] = useState("把第 4 页的风险表达得更适合管理层阅读");
  const [workContext, setWorkContext] = useState("我负责 AI Personal OS 项目，需要把个人工作助手做成能对话、能做 PPT、能写计划日报周报、能帮我管理上下级和客户的岗位专家。");
  const [counterpart] = useState("直属领导 / 项目相关方");
  const [tone] = useState("专业、清晰、有推进感，不夸张");
  const [pptFileName, setPptFileName] = useState("");
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [todos, setTodos] = useState<WorkTodo[]>([
    { id: "todo_1", title: "确认「岗位专家」前端功能范围", detail: "10:30 · 产品站会", priority: "高", done: true },
    { id: "todo_2", title: "完成个人工作助手产品方案", detail: "今天 15:00 前 · 交付 PPT", priority: "中", done: false },
    { id: "todo_3", title: "同步客户 A 的下一步推进计划", detail: "今天 17:30 · 需要确认负责人", priority: "低", done: false },
  ]);
  const [schedule, setSchedule] = useState<WorkScheduleItem[]>([
    { id: "schedule_1", time: "10:30", title: "项目站会：确认前端功能范围", people: "产品、前端、设计" },
    { id: "schedule_2", time: "14:00", title: "向上同步：个人工作助手定位", people: "林屿、陈思" },
    { id: "schedule_3", time: "16:30", title: "客户 A 阶段复盘", people: "销售、交付" },
  ]);
  const [generated, setGenerated] = useState<WorkOutput>(() =>
    buildDefaultOutput("ppt", "帮我把本周的工作进展整理成一份适合向上汇报的 6 页 PPT", counterpart, tone, "", todos, schedule),
  );
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    { id: "user_seed", role: "user", time: "10:54", content: "帮我把本周工作进展整理成一份适合向上汇报的 6 页 PPT。" },
    {
      id: "ai_seed",
      role: "ai",
      time: "10:55",
      content: "已创建可编辑初稿。我按“结论先行 -> 关键进展 -> 风险 -> 下一步”组织了 6 页内容，并引用了你本周的项目记录。",
    },
  ]);

  const todayLabel = useMemo(
    () => new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" }).format(new Date()),
    [],
  );
  const userName = profile.user.name || "郑富";
  const avatar = profile.user.avatar || userName.slice(0, 1) || "郑";
  const doneCount = todos.filter((item) => item.done).length;
  const readiness = Math.min(96, 68 + doneCount * 7 + schedule.length * 2);
  const primaryToolCards = toolCards.filter((tool) => primaryToolKeys.includes(tool.key));
  const secondaryToolCards = toolCards.filter((tool) => !primaryToolKeys.includes(tool.key));

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((value) => !value);
      }
      if (event.key === "Escape") setCommandOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 2400);
    return () => window.clearTimeout(timer);
  }, [toast]);

  function syncSideEffects(tool: WorkToolKey, rawText: string) {
    const cleaned = normalizeWorkText(rawText);
    if (tool === "todo" && cleaned) {
      setTodos((items) => [
        {
          id: `todo_${crypto.randomUUID()}`,
          title: cleaned.slice(0, 32),
          detail: cleaned.length > 32 ? cleaned : "由工作助手从对话中记录，稍后可继续拆解。",
          priority: cleaned.includes("紧急") || cleaned.includes("今天") || cleaned.includes("领导") ? "高" : "中",
          done: false,
        },
        ...items,
      ]);
    }
    if (tool === "schedule" && cleaned) {
      setSchedule((items) => [
        ...items,
        {
          id: `schedule_${crypto.randomUUID()}`,
          time: /(\d{1,2}:\d{2})/.exec(cleaned)?.[1] ?? "16:30",
          title: cleaned.slice(0, 30),
          people: "智能排程",
        },
      ]);
    }
  }

  async function generateTool(tool: WorkToolKey, rawText = workContext, shouldAppendChat = false) {
    const cleaned = normalizeWorkText(rawText) || workContext;
    setActiveTool(tool);
    setWorkContext(cleaned);
    syncSideEffects(tool, cleaned);
    setLoading(true);
    const localOutput = buildDefaultOutput(tool, cleaned, counterpart, tone, pptFileName, todos, schedule);
    const apiTaskMap: Partial<Record<WorkToolKey, "reply" | "report" | "meeting" | "task_plan" | "advice">> = {
      communication: "reply",
      daily_report: "report",
      weekly_report: "report",
      project: "task_plan",
      manage_up: "advice",
      manage_down: "advice",
      customer: "reply",
      briefing_coach: "advice",
    };
    try {
      const apiTask = apiTaskMap[tool];
      if (!apiTask) {
        setGenerated(localOutput);
        if (shouldAppendChat) appendChat(cleaned, localOutput);
        return;
      }
      const response = await generateWork({
        task_type: apiTask,
        context: cleaned,
        counterpart,
        tone,
        material: pptFileName ? `已上传文件：${pptFileName}` : "",
        allow_memory_write: true,
      });
      const output = {
        title: toolLabels[tool],
        content: response.draft,
        status: `已结合 ${response.memory_sources.length} 条历史工作记忆生成`,
        risks: response.risks.length ? response.risks : localOutput.risks,
        actions: response.reasons.length ? response.reasons : localOutput.actions,
      };
      setGenerated(output);
      if (shouldAppendChat) appendChat(cleaned, output);
    } catch {
      const fallback = { ...localOutput, status: `${localOutput.status} · 网关未连接，已使用本地岗位专家模板` };
      setGenerated(fallback);
      if (shouldAppendChat) appendChat(cleaned, fallback);
    } finally {
      setLoading(false);
    }
  }

  function appendChat(userText: string, output: WorkOutput) {
    setChatMessages((items) => [
      ...items,
      { id: `user_${crypto.randomUUID()}`, role: "user", time: nowTime(), content: userText },
      {
        id: `ai_${crypto.randomUUID()}`,
        role: "ai",
        time: nowTime(),
        content: `已进入「${output.title}」。${output.status}，我已把内容放到中间成果画布，可继续让我改写、复制或导出。`,
      },
    ]);
  }

  function openWorkspace(tool: WorkToolKey, text: string) {
    setView("workspace");
    setActiveTab(tool === "ppt" ? "outline" : "outline");
    void generateTool(tool, text, true);
    setToast("已创建工作成果草稿");
  }

  function sendAssistantMessage() {
    const text = normalizeWorkText(assistantInput);
    if (!text) return;
    const nextTool = detectWorkTool(text);
    void generateTool(nextTool, text, true);
    setAssistantInput("");
  }

  async function copyGenerated() {
    await copyToClipboard(generated.content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  function downloadGenerated() {
    const blob = new Blob([`# ${generated.title}\n\n${generated.content}`], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${generated.title}.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="wa-shell">
      <WorkSidebar view={view} onViewChange={setView} onNavigate={onNavigate} avatar={avatar} />
      <div className="wa-stage">
        <WorkTopbar view={view} userName={userName} avatar={avatar} onCommand={() => setCommandOpen(true)} />
        {view === "home" ? (
          <main className="wa-home-layout">
            <section className="wa-home-main">
              <div className="wa-welcome-row">
                <div>
                  <p className="wa-eyebrow">{todayLabel}</p>
                  <h2>早上好，{userName}。</h2>
                  <p>今天聚焦三件重要的事，其余工作交给智能体协助推进。</p>
                </div>
                <ReadinessCard readiness={readiness} pending={todos.filter((item) => !item.done).length} scheduleCount={schedule.length} />
              </div>

              <section className="wa-composer-card">
                <div className="wa-composer-kicker"><WandSparkles size={17} /> 把想法变成可编辑的工作成果</div>
                <textarea value={composerText} onChange={(event) => setComposerText(event.target.value)} aria-label="描述你想完成的工作" />
                <div className="wa-composer-footer">
                  <div className="wa-composer-actions-left">
                    <button className="wa-round-button" onClick={() => document.getElementById("wa-file-upload")?.click()}><Paperclip size={17} /></button>
                    <button className="wa-round-button"><Mic2 size={17} /></button>
                    <span>{pptFileName ? `已选择：${pptFileName}` : "已关联：岗位目标、项目资料、最近对话"}</span>
                    <input
                      id="wa-file-upload"
                      className="wa-hidden-file"
                      type="file"
                      accept=".ppt,.pptx,.pdf,.doc,.docx"
                      onChange={(event) => setPptFileName(event.target.files?.[0]?.name ?? "")}
                    />
                  </div>
                  <button className="wa-primary-button" onClick={() => openWorkspace(detectWorkTool(composerText), composerText)}>
                    开始生成 <ArrowUp size={17} />
                  </button>
                </div>
                <div className="wa-quick-row">
                  {commandItems.map(({ icon: Icon, label, tool }) => (
                    <button key={label} onClick={() => setComposerText(label)}>
                      <Icon size={16} />{label.replace("一份产品方案 ", "").replace("今日工作", "")}
                    </button>
                  ))}
                </div>
              </section>

              <SectionHeader title="今天最重要的 3 件事" subtitle="按影响力排序，而不是按紧急程度堆叠" action="查看全部" />
              <div className="wa-focus-list">
                {todos.slice(0, 3).map((item, index) => (
                  <FocusItem
                    key={item.id}
                    item={item}
                    index={index}
                    onToggle={() => setTodos((items) => items.map((next) => (next.id === item.id ? { ...next, done: !next.done } : next)))}
                  />
                ))}
              </div>

              <SectionHeader title="最近的工作成果" subtitle="继续编辑、分享或交给智能体补全" action="全部成果" />
              <div className="wa-artifact-grid">
                {[
                  { icon: Presentation, title: "个人工作助手产品方案", type: "演示文稿", updated: "18 分钟前", status: "可评审", tool: "ppt" as WorkToolKey },
                  { icon: ClipboardList, title: "本周项目推进周报", type: "周报", updated: "昨天 18:42", status: "已发送", tool: "weekly_report" as WorkToolKey },
                  { icon: FileText, title: "客户 A 沟通纪要与行动项", type: "纪要", updated: "周五 16:20", status: "待确认", tool: "customer" as WorkToolKey },
                ].map((item, index) => (
                  <ArtifactCard key={item.title} item={item} emphasized={index === 0} onOpen={() => openWorkspace(item.tool, item.title)} />
                ))}
              </div>
            </section>

            <aside className="wa-home-rail">
              <ContextSummary />
              <AgendaCard schedule={schedule} />
              <ProgressCard />
            </aside>
          </main>
        ) : (
          <main className={cx("wa-workspace-layout", !contextOpen && "context-closed")}>
            <section className="wa-chat-pane">
              <div className="wa-pane-header">
                <div>
                  <button className="wa-back-link" onClick={() => setView("home")}><ChevronRight size={15} />返回今日</button>
                  <h2>工作助手</h2>
                </div>
                <button className="wa-ghost-icon"><MoreHorizontal size={19} /></button>
              </div>
              <div className="wa-chat-thread">
                <div className="wa-chat-day">今天 10:54</div>
                {chatMessages.map((message) => (
                  message.role === "user" ? (
                    <div className="wa-chat-bubble user" key={message.id}>{message.content}</div>
                  ) : (
                    <div className="wa-chat-agent-row" key={message.id}>
                      <span className="wa-mini-brand"><Sparkles size={15} /></span>
                      <div className="wa-chat-bubble agent">
                        <p>{message.content}</p>
                        <div className="wa-agent-status"><CheckCircle2 size={15} />已关联 8 条工作记忆、3 份项目资料</div>
                      </div>
                    </div>
                  )
                ))}
              </div>
              <div className="wa-chat-composer">
                <textarea value={assistantInput} onChange={(event) => setAssistantInput(event.target.value)} />
                <div>
                  <span><Paperclip size={17} /><Mic2 size={17} /></span>
                  <button onClick={sendAssistantMessage} disabled={loading}><ArrowUp size={17} /></button>
                </div>
              </div>
            </section>

            <section className="wa-canvas-pane">
              <div className="wa-canvas-toolbar">
                <div className="wa-document-meta">
                  <span className="wa-doc-icon"><Presentation size={18} /></span>
                  <div><strong>{generated.title}</strong><small>{loading ? "生成中..." : "自动保存 · 刚刚"}</small></div>
                </div>
                <div className="wa-canvas-actions">
                  <button><Play size={16} />演示</button>
                  <button><Share2 size={16} />分享</button>
                  <button className="wa-primary-compact" onClick={downloadGenerated}><Download size={16} />导出</button>
                </div>
              </div>
              <div className="wa-canvas-tabs">
                <button className={activeTab === "outline" ? "active" : ""} onClick={() => setActiveTab("outline")}>大纲</button>
                <button className={activeTab === "slides" ? "active" : ""} onClick={() => setActiveTab("slides")}>页面</button>
                <span />
                <button className="wa-icon-tab" onClick={() => void copyGenerated()}><Copy size={16} />{copied ? "已复制" : "复制内容"}</button>
              </div>
              <div className="wa-document-scroll">
                {activeTab === "outline" ? (
                  <DocumentOutline output={generated} userName={userName} />
                ) : (
                  <SlidePreview output={generated} />
                )}
              </div>
            </section>

            {contextOpen && <ContextInspector output={generated} />}
            <button className="wa-context-toggle" onClick={() => setContextOpen((value) => !value)} title={contextOpen ? "收起上下文" : "展开上下文"}>
              {contextOpen ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}
            </button>
          </main>
        )}
      </div>
      {commandOpen && (
        <CommandPalette
          onClose={() => setCommandOpen(false)}
          onRun={(tool, text) => {
            setCommandOpen(false);
            openWorkspace(tool, text);
          }}
        />
      )}
      {toast && <div className="wa-toast"><CheckCircle2 size={17} />{toast}</div>}
    </div>
  );
}

function WorkSidebar({
  view,
  onViewChange,
  onNavigate,
  avatar,
}: {
  view: WorkView;
  onViewChange: (view: WorkView) => void;
  onNavigate: (page: PageKey) => void;
  avatar: string;
}) {
  const items = [
    { id: "home", label: "今日", icon: Home, action: () => onViewChange("home") },
    { id: "workspace", label: "工作台", icon: BriefcaseBusiness, action: () => onViewChange("workspace") },
    { id: "calendar", label: "日程", icon: CalendarDays, action: () => onViewChange("home") },
    { id: "knowledge", label: "知识", icon: BookOpen, action: () => onNavigate("profile") },
    { id: "growth", label: "成长", icon: GraduationCap, action: () => onNavigate("learning") },
  ];

  return (
    <aside className="wa-sidebar">
      <button className="wa-brand-mark" aria-label="知伴首页" onClick={() => onNavigate("friend")}>
        <Sparkles size={23} strokeWidth={2.2} />
      </button>
      <nav className="wa-side-nav">
        {items.map((item) => {
          const Icon = item.icon;
          const active = item.id === view;
          return (
            <button key={item.id} className={cx("wa-side-nav-item", active && "active")} onClick={item.action} title={item.label}>
              <Icon size={20} strokeWidth={1.8} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
      <div className="wa-side-nav-footer">
        <button className="wa-side-nav-item" title="设置" onClick={() => onNavigate("profile")}><Settings size={20} strokeWidth={1.8} /><span>设置</span></button>
        <button className="wa-avatar wa-avatar-dark" onClick={() => onNavigate("profile")}>{avatar}</button>
      </div>
    </aside>
  );
}

function WorkTopbar({ view, userName, avatar, onCommand }: { view: WorkView; userName: string; avatar: string; onCommand: () => void }) {
  return (
    <header className="wa-topbar">
      <div className="wa-breadcrumbs">
        <span className="wa-eyebrow">PROFESSIONAL AGENT</span>
        <div className="wa-page-title-row">
          <h1>{view === "home" ? "今日工作台" : "个人工作助手产品方案"}</h1>
          <span className="wa-sync-pill"><span className="wa-sync-dot" />工作上下文已同步</span>
        </div>
      </div>
      <div className="wa-topbar-actions">
        <button className="wa-command-trigger" onClick={onCommand}><Search size={18} /><span>搜索或执行命令</span><kbd>⌘ K</kbd></button>
        <button className="wa-icon-button"><Bell size={19} /><span className="wa-notification-dot" /></button>
        <button className="wa-profile-button">
          <span className="wa-avatar">{avatar}</span>
          <span className="wa-profile-copy"><strong>{userName}</strong><small>产品负责人</small></span>
          <ChevronDown size={15} />
        </button>
      </div>
    </header>
  );
}

function ReadinessCard({ readiness, pending, scheduleCount }: { readiness: number; pending: number; scheduleCount: number }) {
  return (
    <div className="wa-readiness-card">
      <div className="wa-readiness-ring" style={{ background: `conic-gradient(#25baa0 0 ${readiness}%, #e5e8ef ${readiness}% 100%)` }}><strong>{readiness}</strong></div>
      <div><span>今日准备度</span><strong>状态良好</strong><small>{pending} 个待推进 · {scheduleCount} 个日程</small></div>
    </div>
  );
}

function SectionHeader({ title, subtitle, action }: { title: string; subtitle: string; action: string }) {
  return (
    <div className="wa-section-header">
      <div><h3>{title}</h3><p>{subtitle}</p></div>
      <button>{action}<ChevronRight size={15} /></button>
    </div>
  );
}

function FocusItem({ item, index, onToggle }: { item: WorkTodo; index: number; onToggle: () => void }) {
  const tone = item.priority === "高" ? "indigo" : item.priority === "中" ? "mint" : "amber";
  return (
    <div className={cx("wa-focus-item", item.done && "done")}>
      <button className={cx("wa-check-button", item.done && "checked")} onClick={onToggle}>{item.done && <Check size={15} />}</button>
      <div className="wa-focus-number">0{index + 1}</div>
      <div className="wa-focus-copy"><strong>{item.title}</strong><span>{item.detail}</span></div>
      <span className={cx("wa-status-pill", tone)}>{item.priority === "高" ? "高优先级" : item.priority === "中" ? "进行中" : "待推进"}</span>
      <button className="wa-ghost-icon"><ChevronRight size={18} /></button>
    </div>
  );
}

function ArtifactCard({
  item,
  emphasized,
  onOpen,
}: {
  item: { icon: LucideIcon; title: string; type: string; updated: string; status: string };
  emphasized: boolean;
  onOpen: () => void;
}) {
  const Icon = item.icon;
  return (
    <button className={cx("wa-artifact-card", emphasized && "emphasized")} onClick={onOpen}>
      <div className="wa-artifact-top"><span className="wa-artifact-icon"><Icon size={20} /></span><MoreHorizontal size={18} /></div>
      <strong>{item.title}</strong>
      <p>{item.type} · {item.updated}</p>
      <div className="wa-artifact-bottom"><span>{item.status}</span><span className="wa-open-link">打开 <ChevronRight size={15} /></span></div>
    </button>
  );
}

function ContextSummary() {
  return (
    <section className="wa-rail-card">
      <div className="wa-rail-card-head"><div><span className="wa-eyebrow">WORK CONTEXT</span><h3>当前工作上下文</h3></div><button className="wa-ghost-icon"><SlidersHorizontal size={17} /></button></div>
      <div className="wa-context-project">
        <div className="wa-project-avatar">WA</div>
        <div><strong>个人工作助手</strong><span>产品方案 · v0.8</span></div>
        <span className="wa-live-dot">进行中</span>
      </div>
      <div className="wa-context-mini-grid">
        <div><Target size={17} /><span>本周目标</span><strong>完成可评审方案</strong></div>
        <div><Users size={17} /><span>关键协作者</span><strong>5 人</strong></div>
        <div><Database size={17} /><span>关联资料</span><strong>12 份</strong></div>
        <div><Link2 size={17} /><span>记忆线索</span><strong>8 条</strong></div>
      </div>
      <button className="wa-secondary-button wa-full-width">查看完整上下文</button>
    </section>
  );
}

function AgendaCard({ schedule }: { schedule: WorkScheduleItem[] }) {
  return (
    <section className="wa-rail-card">
      <div className="wa-rail-card-head"><div><span className="wa-eyebrow">SCHEDULE</span><h3>今日日程</h3></div><button className="wa-small-action">智能排</button></div>
      <div className="wa-agenda-list">
        {schedule.map((item, index) => (
          <div className={cx("wa-agenda-item", index === 0 && "active")} key={item.id}>
            <span className="wa-agenda-time">{item.time}</span>
            <div><strong>{item.title}</strong><small>{item.people}</small></div>
          </div>
        ))}
      </div>
      <button className="wa-add-agenda"><Plus size={16} />添加日程</button>
    </section>
  );
}

function ProgressCard() {
  return (
    <section className="wa-rail-card wa-progress-card">
      <div className="wa-rail-card-head"><div><span className="wa-eyebrow">EXPERT GROWTH</span><h3>岗位能力成长</h3></div><BarChart3 size={19} /></div>
      <ProgressLine label="需求表达" value={86} />
      <ProgressLine label="向上管理" value={72} />
      <ProgressLine label="项目推进" value={64} />
      <div className="wa-growth-tip"><Zap size={17} /><span>建议：本周补强“风险前置同步”模板</span></div>
    </section>
  );
}

function ProgressLine({ label, value }: { label: string; value: number }) {
  return <div className="wa-progress-line"><div><span>{label}</span><strong>{value}%</strong></div><div className="wa-progress-track"><span style={{ width: `${value}%` }} /></div></div>;
}

function DocumentOutline({ output, userName }: { output: WorkOutput; userName: string }) {
  const coverTitle = output.title.includes("PPT") ? "个人工作助手" : output.title.replace(/方案$/, "");
  const fallbackSections = [
    ["01", "一句话结论", "岗位智能体的价值不是“多一个聊天入口”，而是持续把工作上下文转化为可交付成果。"],
    ["02", "本周关键进展", "完成首页信息架构、工作成果画布和上下文检查器三类核心体验设计。"],
    ["03", "用户价值验证", "目标用户更看重“减少重复整理”和“让输出直接可用”，而非工具数量。"],
    ["04", "风险与需要决策", "需尽快明确首期能力边界、数据权限策略和成果导出标准。"],
    ["05", "下周推进计划", "完成高保真原型、前端组件拆分与 5 位目标用户可用性测试。"],
    ["06", "所需支持", "申请 1 名前端协作资源，并确认 CRM、日历和知识库的接入优先级。"],
  ];
  const generatedSections = output.content
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
    .slice(0, 6);
  const sections = generatedSections.length >= 3
    ? generatedSections.map((line, index) => [String(index + 1).padStart(2, "0"), index === 0 ? output.title : line.slice(0, 18), line])
    : fallbackSections;

  return (
    <article className="wa-document-page">
      <div className="wa-document-cover">
        <span className="wa-cover-label">WEEKLY EXECUTIVE UPDATE</span>
        <h1>{coverTitle}<br />产品方案</h1>
        <p>把分散的对话、任务与资料，转化为可编辑、可推进、可交付的工作成果。</p>
        <div className="wa-cover-footer"><span>{userName} · 产品负责人</span><span>2026.06.21</span></div>
      </div>
      <div className="wa-document-body">
        <div className="wa-document-summary"><Sparkles size={18} /><div><strong>AI 摘要</strong><p>{output.status}。建议优先推进可交付成果页，并保持上下文来源可追溯。</p></div></div>
        {sections.map(([number, title, copy]) => (
          <section className="wa-outline-section" key={`${number}-${title}`}>
            <span>{number}</span>
            <div><h3>{title}</h3><p>{copy}</p></div>
            <button><WandSparkles size={15} />让 AI 改写</button>
          </section>
        ))}
      </div>
    </article>
  );
}

function SlidePreview({ output }: { output: WorkOutput }) {
  return (
    <div className="wa-slide-workbench">
      <div className="wa-slide-strip">
        {[1, 2, 3, 4, 5, 6].map((number) => <button className={number === 1 ? "active" : ""} key={number}><span>{number}</span><div className="wa-mini-slide"><i /><b /></div></button>)}
      </div>
      <div className="wa-slide-stage">
        <div className="wa-hero-slide">
          <div className="wa-hero-slide-copy"><span>PERSONAL WORK AGENT</span><h2>把工作上下文<br />转化为可交付成果</h2><p>{output.title} · v0.8</p></div>
          <div className="wa-hero-slide-graphic"><div className="wa-graphic-orbit"><Sparkles size={34} /></div><div className="wa-graphic-card one" /><div className="wa-graphic-card two" /><div className="wa-graphic-card three" /></div>
        </div>
      </div>
    </div>
  );
}

function ContextInspector({ output }: { output: WorkOutput }) {
  return (
    <aside className="wa-context-inspector">
      <div className="wa-inspector-header"><div><span className="wa-eyebrow">CONTEXT</span><h3>工作上下文</h3></div><span className="wa-verified"><ShieldCheck size={15} />可追溯</span></div>
      <div className="wa-inspector-tabs"><button className="active">引用</button><button>记忆</button><button>协作者</button></div>
      <section className="wa-inspector-section">
        <div className="wa-inspector-title"><h4>本次成果使用了</h4><span>8 项</span></div>
        <div className="wa-source-item"><span className="wa-source-icon purple"><FileText size={16} /></span><div><strong>产品周会纪要</strong><small>更新于 6 月 20 日</small></div><Check size={15} /></div>
        <div className="wa-source-item"><span className="wa-source-icon blue"><Database size={16} /></span><div><strong>项目「个人工作助手」</strong><small>目标、里程碑、风险</small></div><Check size={15} /></div>
        <div className="wa-source-item"><span className="wa-source-icon green"><MessageSquareText size={16} /></span><div><strong>最近 7 天相关对话</strong><small>5 段有效上下文</small></div><Check size={15} /></div>
      </section>
      <section className="wa-inspector-section"><div className="wa-inspector-title"><h4>表达偏好</h4><button>编辑</button></div><div className="wa-preference-chips"><span>结论先行</span><span>管理层视角</span><span>避免空话</span><span>附行动项</span></div></section>
      <section className="wa-inspector-section">
        <div className="wa-inspector-title"><h4>下一步</h4></div>
        {output.actions.slice(0, 2).map((item, index) => (
          <label className="wa-next-step" key={item}><input type="checkbox" defaultChecked={index === 0} /><span><strong>{item}</strong><small>{index === 0 ? "今天 15:00 前" : "关联 10:30 站会"}</small></span></label>
        ))}
      </section>
      <button className="wa-secondary-button wa-full-width"><Plus size={16} />添加上下文</button>
    </aside>
  );
}

function CommandPalette({ onClose, onRun }: { onClose: () => void; onRun: (tool: WorkToolKey, text: string) => void }) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => commandItems.filter((item) => item.label.includes(query)), [query]);
  return (
    <div className="wa-command-overlay" onMouseDown={onClose}>
      <div className="wa-command-palette" onMouseDown={(event) => event.stopPropagation()}>
        <div className="wa-command-input"><Search size={20} /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索资料，或让岗位专家执行任务..." /><button onClick={onClose}><X size={17} /></button></div>
        <div className="wa-command-hint"><span>建议操作</span><span>基于当前工作上下文</span></div>
        <div className="wa-command-results">
          {filtered.map(({ icon: Icon, label, shortcut, tool }, index) => (
            <button key={label} className={index === 0 ? "selected" : ""} onClick={() => onRun(tool, label)}>
              <span className="wa-command-icon"><Icon size={18} /></span><span>{label}</span><kbd>⌘ {shortcut}</kbd>
            </button>
          ))}
        </div>
        <div className="wa-command-footer"><span><CornerDownLeft size={14} />选择</span><span>↑↓ 导航</span><span>esc 关闭</span></div>
      </div>
    </div>
  );
}
