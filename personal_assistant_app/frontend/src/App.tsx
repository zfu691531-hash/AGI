import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import type { LucideIcon } from "lucide-react";
import {
  Armchair,
  Bell,
  BedDouble,
  BookOpen,
  Boxes,
  Brain,
  BriefcaseBusiness,
  Camera,
  Check,
  Clock,
  Copy,
  Dumbbell,
  FileText,
  Footprints,
  FolderOpen,
  Gamepad2,
  GraduationCap,
  Gift,
  Heart,
  Home,
  ImagePlus,
  Keyboard,
  LampDesk,
  LayoutDashboard,
  Loader2,
  Lock,
  Map,
  MessageSquare,
  Mic,
  Monitor,
  Mouse,
  Network,
  PackageCheck,
  Paperclip,
  Palette,
  Pencil,
  Plus,
  RefreshCcw,
  ScanSearch,
  Search,
  Send,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Smartphone,
  Sofa,
  Target,
  Trash2,
  Tv,
  UploadCloud,
  UserRound,
  UsersRound,
  X,
} from "lucide-react";
import {
  askLearning,
  chatWithFriend,
  createOrderDraft,
  createDiaryEntry,
  deleteDiaryEntry,
  deleteMemory,
  generateWork,
  getCommerceHome,
  getKnowledgeBaseMemories,
  getLearningAssets,
  getLearningWorkspace,
  getProfileDashboard,
  listMemories,
  recommendCommerce,
  streamChatWithFriend,
  submitLearningExercise,
  summarizeLearningDay,
  updateMemory,
  updateDiarySchedule,
  updateDiaryEntry,
  updateLearningMindmapEnabled,
  updateLearningPlan,
  updateKnowledgeFolder,
  updatePersona,
  updatePreference,
  updateProfileUser,
  uploadLearningDocument,
} from "./api/client";
import { PersonaStudio } from "./components/PersonaStudio";
import { WorkAgentRedesign } from "./pages/WorkAgentRedesign";
import type {
  ChatAttachment,
  DiaryEntry,
  KnowledgeFolder,
  LearningAsset,
  LearningExercise,
  LearningExerciseResult,
  LearningFlashcard,
  LearningMindmapNode,
  LearningPlanItem,
  LearningResponse,
  LearningWorkspace,
  MemoryNode,
  OrderDraft,
  PageKey,
  PersonaItem,
  Product,
  ProfileDashboard,
  ProfileUser,
  WorkGenerateResponse,
} from "./types";

interface NavItem {
  key: PageKey;
  label: string;
  kicker: string;
  title: string;
  icon: LucideIcon;
}

interface ChatMessage {
  id: string;
  role: "ai" | "user";
  content: string;
  time: string;
  streaming?: boolean;
}

interface ConversationThread {
  id: string;
  title: string;
  summary: string;
  updatedAt: string;
  messages: ChatMessage[];
}

const chatAttachmentLimitBytes = 10 * 1024 * 1024;

function chatAttachmentKind(file: File): ChatAttachment["kind"] | null {
  if (file.type.startsWith("image/")) return "image";
  if (file.type.startsWith("audio/")) return "audio";
  if (file.type.startsWith("video/")) return "video";
  return null;
}

function readAsDataUrl(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error ?? new Error("failed to read file"));
    reader.readAsDataURL(file);
  });
}

type ChatMode = "butler" | "friend" | "assistant" | "digital_twin";
type ResponseMode = "quick" | "deep_think" | "web_search";
type AgentTarget = "friend" | "work" | "learning" | "commerce" | "profile";
type VoiceCaptureState = "idle" | "recording" | "processing" | "speaking";
type VoiceRecordMode = "quick" | "continuous";

interface SendMessageOptions {
  message?: string;
  attachment?: ChatAttachment | null;
  attachmentName?: string;
  speakReply?: boolean;
  continueVoice?: boolean;
}

type TopPanel = "search" | "notifications" | "settings" | null;

interface AgentCommandContext {
  label: string;
  agentName: string;
  status: string;
  title: string;
  prompt: string;
  memory: string[];
  commands: string[];
  icon: LucideIcon;
}

interface SearchResultItem {
  label: string;
  detail: string;
  page: PageKey;
  icon: LucideIcon;
}

interface CartLine {
  product: Product;
  quantity: number;
  draft?: OrderDraft;
}

type CommerceSceneKey = "home" | "workstation" | "relationships" | "hobbies";

interface SceneProduct extends Product {
  visual: "pillow" | "shoe" | "screen" | "chair" | "keyboard" | "gift" | "book" | "fitness" | "creative" | "default";
}

interface RelationshipProfile {
  relation: string;
  birthday: string;
  traits: string[];
  recentSignal: string;
}

interface SceneHotspot {
  id: string;
  label: string;
  category: string;
  icon: LucideIcon;
  x: number;
  y: number;
  width: number;
  height: number;
  shape: "bed" | "desk" | "cabinet" | "device" | "seat" | "person" | "shelf" | "hobby";
  intent: string;
  insight: string;
  evidence: string[];
  products: SceneProduct[];
  relationship?: RelationshipProfile;
}

interface CommerceScene {
  key: CommerceSceneKey;
  label: string;
  subtitle: string;
  icon: LucideIcon;
  uploadHint: string;
  proactive: string;
  agentFocus: string;
  metrics: Array<{ label: string; value: string }>;
  items: SceneHotspot[];
}

const navItems: NavItem[] = [
  { key: "friend", label: "知己", kicker: "PERSONAL AI OS", title: "知己 · AI 好友", icon: MessageSquare },
  { key: "work", label: "工作", kicker: "PROFESSIONAL AGENT", title: "工作 · 岗位专家", icon: BriefcaseBusiness },
  { key: "learning", label: "学习", kicker: "AI LEARNING SPACE", title: "学习 · 专属导师", icon: GraduationCap },
  { key: "commerce", label: "智购", kicker: "AGENTIC COMMERCE", title: "智购 · 电商智能体集群", icon: ShoppingCart },
  { key: "profile", label: "我的", kicker: "MY DIGITAL SELF", title: "我的 · 个人数字档案", icon: UserRound },
];

const agentCommandContexts: Record<PageKey, AgentCommandContext> = {
  friend: {
    label: "知己",
    agentName: "小知",
    status: "陪伴中",
    title: "随时对话，也能把想法分发给其他 Agent",
    prompt: "你正在知己页，优先理解用户情绪、想法和长期记忆，再决定是否建议进入工作、学习、智购或我的页面。",
    memory: ["长期记忆", "今日计划", "共同经历"],
    commands: ["把刚才的想法沉淀成候选记忆", "复盘今天的状态并安排晚上", "把这个想法转成工作任务"],
    icon: MessageSquare,
  },
  work: {
    label: "工作",
    agentName: "岗位专家",
    status: "可执行",
    title: "把口头需求变成可复制的工作成果",
    prompt: "你正在工作页，优先把模糊需求拆成目标、受众、产出物、风险和下一步，输出可直接复制的工作成果。",
    memory: ["岗位规则", "项目上下文", "表达风格"],
    commands: ["把当前工作拆成三步计划", "生成一版给领导的汇报口径", "把风险和下一步整理成日报"],
    icon: BriefcaseBusiness,
  },
  learning: {
    label: "学习",
    agentName: "周教授 · 专属导师",
    status: "跟学中",
    title: "围绕文档、错题和导图继续讲课",
    prompt: "你正在学习页，优先结合用户当前主题、学习计划、文档和错题，输出讲解、练习、复习卡或导图结构。",
    memory: ["学习计划", "资料切块", "错题轨迹"],
    commands: ["判断当前需求适合 Agent 还是工作流", "生成三道测验题并给评分标准", "把今天内容整理成复习卡"],
    icon: GraduationCap,
  },
  commerce: {
    label: "智购",
    agentName: "智购参谋",
    status: "比选中",
    title: "从真实需求、预算和记忆里判断要不要买",
    prompt: "你正在智购页，优先澄清用户真实需求、预算、场景、已有物品和售后风险，避免无证据地推动消费。",
    memory: ["消费偏好", "场景物品", "售后记录"],
    commands: ["判断这次需求是否真的该买", "按预算给我三个可解释选项", "帮我写售后沟通话术"],
    icon: ShoppingCart,
  },
  profile: {
    label: "我的",
    agentName: "档案管家",
    status: "守护中",
    title: "管理画像、记忆、知识库和隐私边界",
    prompt: "你正在我的页面，优先帮助用户查看、修正、删除、关闭或解释记忆和画像，不越权写入敏感信息。",
    memory: ["个人画像", "记忆权限", "知识库"],
    commands: ["找出需要我确认的记忆", "解释这条画像从哪里来", "帮我清理过期或不准确记忆"],
    icon: UserRound,
  },
};

const defaultProfile: ProfileDashboard = {
  user: {
    name: "林屿",
    title: "个人数字世界",
    days_together: 128,
    tags: ["长期主义者", "结构化思考", "产品创造者", "温和而坚定"],
    avatar: "屿",
  },
  stats: {
    memory_count: 1286,
    milestones: 47,
    profile_score: 93,
    work_rules: 4,
    learning_assets: 94,
    commerce_memories: 37,
  },
  persona: [
    { label: "求知欲", value: 84 },
    { label: "执行力", value: 78 },
    { label: "共情力", value: 68 },
    { label: "创造力", value: 76 },
    { label: "稳定性", value: 81 },
  ],
  rules: ["先判断长期价值，再判断短期效率", "面对分歧，先承认风险，再给解决路径", "复杂问题必须结构化，不靠情绪推进", "重要知识必须沉淀为可复用资产"],
  diary: [
    {
      id: "diary_product_problem",
      title: "我们第一次明确了产品真正想解决的问题",
      time: "今天 · 19:46",
      summary: "这次对话把个人 AI 的目标从聊天工具推进到了可持续成长的第二大脑。",
      content: "你说它不应该只是回答问题，而应该能在工作、学习、生活和消费之间形成连续的理解。知伴把这次对话沉淀为产品原点：记忆由你拥有，画像可以被你修改，AI 的帮助要能解释来源。",
      tags: ["产品原点", "长期记忆", "个人 AI"],
      messages: [
        { role: "user", content: "我想让它成为真正理解人的个人助手，而不是只会聊天。" },
        { role: "ai", content: "那它需要能记住、能解释、能被你纠正，也需要在不同页面里共享同一套个人上下文。" },
      ],
    },
    {
      id: "diary_work_draft",
      title: "你第一次把 AI 草稿原样发给同事",
      time: "6 月 18 日",
      summary: "工作 Agent 学会了你的表达边界：自然、专业、有结论，但不过度讨好。",
      content: "那天你保留了 AI 草稿的大部分结构，只修改了语气里的几个硬词。知伴记录下这条规则：对外沟通先给结论，再给风险和下一步。",
      tags: ["工作表达", "沟通规则"],
      messages: [
        { role: "user", content: "这版可以发，但语气再温和一点。" },
        { role: "ai", content: "我会把反对意见改成可选方案，并保留明确的行动建议。" },
      ],
    },
    {
      id: "diary_learning_streak",
      title: "连续学习满 18 天",
      time: "6 月 16 日",
      summary: "学习页把碎片材料整理成了可复习的概念卡片和导图。",
      content: "你连续 18 天围绕 Agent 产品设计做输入，知伴已经能识别你的易错概念：把固定流程误判为 Agent、忽略评估闭环、低估工具权限边界。",
      tags: ["学习轨迹", "Agent 产品"],
      messages: [
        { role: "user", content: "帮我判断这个功能到底该不该做成 Agent。" },
        { role: "ai", content: "先看它是否有不确定路径、工具调用、反馈闭环和成本边界。" },
      ],
    },
  ],
  knowledge_base: [
    { name: "工作", count: 3, description: "项目 · 规则 · 关系", scene: "generic_assistant", query: "工作" },
    { name: "学习", count: 3, description: "课程 · 笔记 · 图谱", scene: "education", query: "学习" },
    { name: "生活", count: 3, description: "习惯 · 健康 · 日记", scene: "generic_assistant", query: "生活" },
    { name: "灵感", count: 3, description: "想法 · 收藏 · 草稿", scene: "generic_assistant", query: "灵感" },
  ],
  preferences: [
    { key: "cross_scene_memory", label: "跨场景共享记忆", description: "工作、学习、生活之间按授权规则调用", enabled: true },
    { key: "sensitive_auto_isolation", label: "敏感信息自动隔离", description: "密码、证件与财务数据不进入长期记忆", enabled: true },
    { key: "document_auto_learning", label: "文档自动学习", description: "投递后由对应 Agent 结构化沉淀", enabled: true },
  ],
};

const fallbackProducts: Product[] = [
  {
    sku_id: "commute_headphone_pro",
    title: "轻量降噪头戴式耳机 Pro",
    merchant_id: "merchant:audio-01",
    merchant_name: "声境旗舰店",
    price: 899,
    delivery_minutes: 120,
    stock: 36,
    tags: ["匹配度 96%", "通勤场景最优"],
    reasons: ["你每天通勤时间较长", "更在意久戴舒适与稳定降噪"],
    evidence_refs: ["profile:commute"],
  },
  {
    sku_id: "low_acid_drip_coffee_30",
    title: "低酸精品挂耳咖啡 30 包",
    merchant_id: "merchant:daily-02",
    merchant_name: "晨间补给社",
    price: 128,
    delivery_minutes: 60,
    stock: 88,
    tags: ["习惯性消耗品"],
    reasons: ["近三周下午容易疲惫", "低酸口味与你历史反馈一致"],
    evidence_refs: ["diary:energy"],
  },
  {
    sku_id: "adaptive_eye_lamp_s2",
    title: "智能自适应护眼台灯 S2",
    merchant_id: "merchant:desk-03",
    merchant_name: "明作生活",
    price: 469,
    delivery_minutes: 180,
    stock: 24,
    tags: ["学习升级"],
    reasons: ["深度学习多在晚间", "当前书桌照度偏低"],
    evidence_refs: ["learning:night-focus"],
  },
];

function sceneProduct(
  skuId: string,
  title: string,
  price: number,
  merchantName: string,
  tags: string[],
  reasons: string[],
  visual: SceneProduct["visual"] = "default",
  stock = 36,
): SceneProduct {
  return {
    sku_id: skuId,
    title,
    merchant_id: `merchant:${skuId}`,
    merchant_name: merchantName,
    price,
    delivery_minutes: 90,
    stock,
    tags,
    reasons,
    evidence_refs: reasons.map((_, index) => `scene-evidence:${skuId}:${index + 1}`),
    score: 92,
    visual,
  };
}

const commerceScenes: CommerceScene[] = [
  {
    key: "home",
    label: "个人住所",
    subtitle: "把你的卧室、客厅、鞋柜和随身设备变成可点击的生活画像。",
    icon: Home,
    uploadHint: "上传卧室/客厅/鞋柜照片，生成卡通住所布局",
    proactive: "今晚 23:30 前后通常会进入深度工作后的恢复期，优先检查睡眠、颈肩和明早通勤。",
    agentFocus: "生活状态 Agent 正在判断哪些物品真的影响你的恢复效率。",
    metrics: [
      { label: "住所物件", value: "18" },
      { label: "可推荐节点", value: "7" },
      { label: "主动提醒", value: "3" },
    ],
    items: [
      {
        id: "home-pillow",
        label: "床与枕头",
        category: "睡眠恢复",
        icon: BedDouble,
        x: 8,
        y: 42,
        width: 34,
        height: 32,
        shape: "bed",
        intent: "最近深夜学习和工作较多，帮我评估枕头、床品和睡眠恢复装备。",
        insight: "你近三周多在夜间完成深度任务，醒后肩颈不适会直接影响第二天输出。",
        evidence: ["夜间学习记录增加", "偏好耐用且低维护", "不喜欢被营销噪音推动消费"],
        products: [
          sceneProduct(
            "home_sleep_pillow_cervical",
            "分区承托记忆棉枕",
            269,
            "栖息研究所",
            ["睡眠恢复", "颈肩友好"],
            ["适合长时间伏案后的颈肩放松", "可水洗枕套，维护成本低"],
            "pillow",
          ),
          sceneProduct(
            "home_weighted_blanket_light",
            "四季轻压感助眠毯",
            389,
            "慢眠生活",
            ["主动推荐", "低刺激"],
            ["适合高脑力工作后的入睡过渡", "颜色和材质克制，不破坏卧室风格"],
            "default",
          ),
        ],
      },
      {
        id: "home-shoe-cabinet",
        label: "鞋柜",
        category: "通勤装备",
        icon: Footprints,
        x: 60,
        y: 57,
        width: 24,
        height: 24,
        shape: "cabinet",
        intent: "结合我的通勤和工作节奏，推荐真正需要的鞋和护理用品。",
        insight: "本周外出沟通和通勤增加，鞋柜更像一个出门状态预测器。",
        evidence: ["工作日高频通勤", "偏好舒适耐穿", "预算更看重单次使用成本"],
        products: [
          sceneProduct(
            "home_commute_sneaker_black",
            "全天候通勤步行鞋",
            599,
            "步履计划",
            ["通勤", "耐穿"],
            ["适合地铁加步行的混合通勤", "黑灰配色能覆盖工作和生活场景"],
            "shoe",
          ),
          sceneProduct(
            "home_shoe_care_kit",
            "鞋柜除味护理套装",
            89,
            "整洁生活",
            ["低价补给", "空间维护"],
            ["比继续买新鞋更先解决当前鞋柜维护问题", "小件低风险，适合主动补给"],
            "default",
            120,
          ),
        ],
      },
      {
        id: "home-tv-sofa",
        label: "沙发与电视",
        category: "放松场景",
        icon: Sofa,
        x: 45,
        y: 21,
        width: 34,
        height: 22,
        shape: "seat",
        intent: "帮我判断客厅放松场景是否需要升级，不要推荐华而不实的大件。",
        insight: "你更需要低负担的休息触发，而不是复杂的娱乐系统。",
        evidence: ["周末常把客厅用于恢复", "偏好少而好的耐用品", "对大额消费会要求解释证据"],
        products: [
          sceneProduct(
            "home_sofa_lumbar_cushion",
            "沙发腰靠支撑垫",
            159,
            "坐感实验室",
            ["小升级", "恢复"],
            ["比换沙发更符合当前需求强度", "能改善长时间阅读和看剧坐姿"],
            "chair",
          ),
          sceneProduct(
            "home_tv_ambient_light",
            "低眩光电视氛围灯条",
            129,
            "明作生活",
            ["低成本", "护眼"],
            ["夜间放松时减少屏幕亮暗落差", "安装简单，不改变客厅结构"],
            "default",
          ),
        ],
      },
      {
        id: "home-phone",
        label: "手机与充电区",
        category: "随身设备",
        icon: Smartphone,
        x: 80,
        y: 30,
        width: 13,
        height: 20,
        shape: "device",
        intent: "围绕我每天高频使用的手机，判断配件和电量风险。",
        insight: "手机是你工作、学习、关系提醒的入口，配件推荐要优先降低焦虑和打断。",
        evidence: ["跨页面记忆需要稳定入口", "经常移动办公", "偏好整洁桌面"],
        products: [
          sceneProduct(
            "home_mag_charge_stand",
            "立式磁吸快充支架",
            199,
            "轻桌面",
            ["桌面整洁", "高频使用"],
            ["把通知、日程和充电合并到一个固定点", "减少充电线占用"],
            "screen",
          ),
          sceneProduct(
            "home_power_bank_slim",
            "轻薄通勤移动电源",
            169,
            "电量伙伴",
            ["出门保障", "通勤"],
            ["适合短途出差和全天外出", "重量低，不会增加背包负担"],
            "default",
          ),
        ],
      },
    ],
  },
  {
    key: "workstation",
    label: "工作场景",
    subtitle: "以你的工位、会议节奏和输出习惯预测真正提升效率的装备。",
    icon: BriefcaseBusiness,
    uploadHint: "上传工位照片，识别椅子、键盘、屏幕和桌面光线",
    proactive: "下午长文档与会议并行时，优先推荐能降低疲劳和切换成本的物品。",
    agentFocus: "工作 Agent 正在把你的职业画像、表达规则和当前项目压力合并判断。",
    metrics: [
      { label: "工位节点", value: "12" },
      { label: "效率风险", value: "4" },
      { label: "预算护栏", value: "¥1200" },
    ],
    items: [
      {
        id: "work-chair",
        label: "工位椅",
        category: "久坐支撑",
        icon: Armchair,
        x: 13,
        y: 47,
        width: 24,
        height: 31,
        shape: "seat",
        intent: "结合我每天久坐和工作强度，推荐椅子或更低成本替代方案。",
        insight: "你的工位升级应先解决支撑和疲劳，再考虑外观。",
        evidence: ["工作输出时间长", "偏好先做风险评估", "不希望直接被推高价椅子"],
        products: [
          sceneProduct(
            "work_ergonomic_chair_mini",
            "人体工学椅轻量版",
            899,
            "支点工坊",
            ["久坐", "预算内"],
            ["适合每天 6 小时以上伏案", "比旗舰款更符合当前预算护栏"],
            "chair",
          ),
          sceneProduct(
            "work_lumbar_support_mesh",
            "可调节腰靠网垫",
            139,
            "坐感实验室",
            ["低成本替代", "先验证"],
            ["如果暂不换椅子，可先验证腰背支撑收益", "安装和退换成本低"],
            "chair",
          ),
        ],
      },
      {
        id: "work-monitor",
        label: "电脑屏幕",
        category: "信息密度",
        icon: Monitor,
        x: 42,
        y: 26,
        width: 31,
        height: 25,
        shape: "device",
        intent: "根据我的多窗口工作流，判断是否需要外接屏或护眼显示器。",
        insight: "你处理产品文档、代码和资料时经常跨窗口，屏幕空间会影响思考连续性。",
        evidence: ["产品/工程资料并行", "学习资料上传频繁", "重视结构化思考"],
        products: [
          sceneProduct(
            "work_monitor_27_2k",
            "27 英寸 2K 护眼显示器",
            1099,
            "明作办公",
            ["信息密度", "护眼"],
            ["适合文档、代码和网页并排", "刷新率不是重点，文字清晰度优先"],
            "screen",
          ),
          sceneProduct(
            "work_monitor_arm_single",
            "单屏气动显示器支架",
            239,
            "桌面秩序",
            ["桌面空间", "姿态调整"],
            ["比继续堆桌面收纳更直接释放空间", "能把屏幕调到更合适高度"],
            "default",
          ),
        ],
      },
      {
        id: "work-keyboard",
        label: "键盘与鼠标",
        category: "输入效率",
        icon: Keyboard,
        x: 45,
        y: 57,
        width: 29,
        height: 17,
        shape: "desk",
        intent: "围绕我写作、代码和沟通的输入量，推荐键盘鼠标组合。",
        insight: "你的输入设备不是装饰，而是每天把想法落地的核心工具。",
        evidence: ["长文本沟通频繁", "代码和产品文档并行", "偏好清爽稳定的桌面"],
        products: [
          sceneProduct(
            "work_keyboard_low_noise",
            "低噪短键程机械键盘",
            459,
            "轻敲实验室",
            ["长文输入", "低噪"],
            ["适合夜间和办公环境", "减少长时间输入的手腕压力"],
            "keyboard",
          ),
          sceneProduct(
            "work_mouse_vertical",
            "轻量垂直办公鼠标",
            229,
            "手感计划",
            ["腕部友好", "高频工具"],
            ["适合长时间浏览资料和整理界面", "不会显著改变原工作流"],
            "default",
          ),
        ],
      },
      {
        id: "work-desk-lamp",
        label: "桌面灯光",
        category: "专注环境",
        icon: LampDesk,
        x: 76,
        y: 38,
        width: 15,
        height: 30,
        shape: "device",
        intent: "判断夜间学习和工作是否需要更稳定的桌面光线。",
        insight: "光线是你晚间持续学习时最容易被忽略的基础设施。",
        evidence: ["深夜学习占比高", "当前书桌照度偏低", "希望减少非必要刺激"],
        products: [
          sceneProduct(
            "work_adaptive_eye_lamp",
            "智能自适应护眼台灯",
            469,
            "明作生活",
            ["学习办公", "主动补齐"],
            ["晚间深度学习时能自动调光", "符合你对低维护设备的偏好"],
            "default",
          ),
        ],
      },
    ],
  },
  {
    key: "relationships",
    label: "人际关系网",
    subtitle: "把你记录的人物画像、关系节奏和纪念日变成可解释的礼物推荐。",
    icon: Network,
    uploadHint: "上传合照/名片/聊天截图，沉淀人物画像和纪念日提醒",
    proactive: "今天有一位重要联系人生日，推荐会先考虑关系温度和对方真实偏好。",
    agentFocus: "关系 Agent 正在合并你记录的画像、对方偏好和近期互动信号。",
    metrics: [
      { label: "联系人画像", value: "36" },
      { label: "纪念日", value: "5" },
      { label: "礼物候选", value: "11" },
    ],
    items: [
      {
        id: "rel-mom",
        label: "妈妈",
        category: "家人",
        icon: Heart,
        x: 15,
        y: 39,
        width: 22,
        height: 27,
        shape: "person",
        intent: "今天是妈妈生日，帮我结合她的画像推荐礼物。",
        insight: "她更在意实用、安心和被记得，而不是昂贵本身。",
        evidence: ["生日提醒", "偏好健康实用", "你希望礼物表达稳定陪伴"],
        relationship: {
          relation: "家人",
          birthday: "今天",
          traits: ["实用", "重视健康", "不喜欢浮夸"],
          recentSignal: "最近提到睡眠浅、肩颈紧。",
        },
        products: [
          sceneProduct(
            "gift_mom_sleep_neck_massager",
            "温热肩颈按摩仪",
            399,
            "暖心健康",
            ["生日礼物", "健康"],
            ["匹配她最近的肩颈反馈", "礼物表达关心但不过度昂贵"],
            "gift",
          ),
          sceneProduct(
            "gift_mom_flower_tea_box",
            "低糖花果茶礼盒",
            168,
            "清饮小铺",
            ["轻礼物", "日常可用"],
            ["适合生日当天快速送达", "比装饰品更符合她的实用偏好"],
            "gift",
            80,
          ),
        ],
      },
      {
        id: "rel-colleague",
        label: "合作同事",
        category: "工作关系",
        icon: UsersRound,
        x: 42,
        y: 17,
        width: 20,
        height: 24,
        shape: "person",
        intent: "给近期合作紧密的同事准备不冒犯、低负担的感谢礼。",
        insight: "职场礼物需要边界清晰，重点是轻量、专业和可分享。",
        evidence: ["近期项目协作", "关系边界需要克制", "避免过高价格造成压力"],
        relationship: {
          relation: "同事",
          birthday: "本月",
          traits: ["效率导向", "爱喝咖啡", "重视边界"],
          recentSignal: "最近帮你推进了一次跨团队沟通。",
        },
        products: [
          sceneProduct(
            "gift_colleague_drip_coffee",
            "精品挂耳咖啡分享盒",
            128,
            "晨间补给社",
            ["感谢礼", "职场边界"],
            ["价格克制，适合办公室分享", "匹配对方咖啡偏好"],
            "gift",
          ),
          sceneProduct(
            "gift_colleague_notebook",
            "简洁商务笔记本套装",
            96,
            "纸面计划",
            ["低负担", "实用"],
            ["适合工作关系，不显得私人", "可用于会议和项目记录"],
            "book",
          ),
        ],
      },
      {
        id: "rel-friend",
        label: "老朋友",
        category: "朋友",
        icon: MessageSquare,
        x: 64,
        y: 48,
        width: 21,
        height: 25,
        shape: "person",
        intent: "根据我和朋友最近的聊天和共同爱好，推荐一个有记忆点的小礼物。",
        insight: "朋友礼物应该带一点共同记忆，而不是只看热门榜单。",
        evidence: ["近期重新联系", "共同喜欢游戏和数码", "关系更适合有趣但不贵的小物"],
        relationship: {
          relation: "朋友",
          birthday: "下周五",
          traits: ["幽默", "喜欢数码", "游戏玩家"],
          recentSignal: "聊过最近想重新布置桌面。",
        },
        products: [
          sceneProduct(
            "gift_friend_desk_mat",
            "像素风桌垫",
            119,
            "有趣桌面",
            ["共同爱好", "桌面布置"],
            ["符合对方游戏和桌面兴趣", "有记忆点但价格轻"],
            "creative",
          ),
          sceneProduct(
            "gift_friend_controller_stand",
            "手柄与耳机展示支架",
            149,
            "玩家收纳",
            ["游戏", "收纳"],
            ["能解决桌面杂乱", "和你们共同话题相关"],
            "creative",
          ),
        ],
      },
      {
        id: "rel-mentor",
        label: "导师",
        category: "学习关系",
        icon: GraduationCap,
        x: 70,
        y: 18,
        width: 19,
        height: 24,
        shape: "person",
        intent: "为长期帮助我的导师准备克制、有质感的表达。",
        insight: "这类关系更适合表达感谢和长期尊重，而不是追求惊喜。",
        evidence: ["学习成长轨迹相关", "关系需要正式感", "你重视表达分寸"],
        relationship: {
          relation: "导师",
          birthday: "下月",
          traits: ["专业", "阅读多", "重视品质"],
          recentSignal: "最近给过你产品方向上的关键建议。",
        },
        products: [
          sceneProduct(
            "gift_mentor_book_light",
            "便携阅读灯",
            189,
            "阅读伙伴",
            ["阅读", "克制"],
            ["与导师阅读习惯相关", "实用但不越界"],
            "book",
          ),
          sceneProduct(
            "gift_mentor_pen_set",
            "低调签字笔礼盒",
            268,
            "书写研究所",
            ["正式", "质感"],
            ["适合正式关系的感谢表达", "价格不过分夸张"],
            "gift",
          ),
        ],
      },
    ],
  },
  {
    key: "hobbies",
    label: "个人爱好橱柜",
    subtitle: "把你的书、运动、游戏、摄影和创作工具纳入长期兴趣画像。",
    icon: Boxes,
    uploadHint: "上传书架/器材柜/兴趣角照片，重构爱好橱柜",
    proactive: "你的学习和创作兴趣正在变成长期资产，推荐会优先服务持续投入。",
    agentFocus: "兴趣 Agent 正在区分一时冲动和能长期陪伴你的工具。",
    metrics: [
      { label: "兴趣资产", value: "42" },
      { label: "复用频率", value: "高" },
      { label: "冲动拦截", value: "6" },
    ],
    items: [
      {
        id: "hobby-books",
        label: "书与课程资料",
        category: "学习资产",
        icon: BookOpen,
        x: 9,
        y: 20,
        width: 24,
        height: 52,
        shape: "shelf",
        intent: "围绕我正在学的 AI Agent 和产品设计，推荐书、课程和资料管理工具。",
        insight: "你的学习消费应该沉淀为知识库，而不是散落在收藏夹里。",
        evidence: ["连续学习记录", "上传资料数量增长", "偏好结构化笔记"],
        products: [
          sceneProduct(
            "hobby_agent_design_book",
            "AI Agent 产品设计案例集",
            88,
            "知识岛",
            ["学习", "产品"],
            ["与你当前项目方向高度相关", "可以作为知识库输入源"],
            "book",
          ),
          sceneProduct(
            "hobby_book_scanner_stand",
            "便携文档扫描支架",
            139,
            "资料整理",
            ["知识库", "低成本"],
            ["把纸质资料快速转为可检索内容", "适合持续沉淀学习资产"],
            "default",
          ),
        ],
      },
      {
        id: "hobby-fitness",
        label: "运动装备",
        category: "健康习惯",
        icon: Dumbbell,
        x: 38,
        y: 56,
        width: 22,
        height: 18,
        shape: "hobby",
        intent: "根据我久坐和精力状态，推荐能持续执行的运动小装备。",
        insight: "你需要的是降低启动阻力，而不是把运动变成新负担。",
        evidence: ["久坐工作", "希望恢复精力", "不适合复杂大器械"],
        products: [
          sceneProduct(
            "hobby_resistance_band_set",
            "弹力带训练套装",
            79,
            "轻训练",
            ["低门槛", "恢复"],
            ["适合工间和居家短训练", "占地小，不要求完整运动场景"],
            "fitness",
            160,
          ),
          sceneProduct(
            "hobby_yoga_mat_compact",
            "折叠防滑运动垫",
            129,
            "日常恢复",
            ["居家", "可持续"],
            ["能服务拉伸和轻训练", "收纳友好"],
            "fitness",
          ),
        ],
      },
      {
        id: "hobby-gaming",
        label: "游戏与手柄",
        category: "放松娱乐",
        icon: Gamepad2,
        x: 62,
        y: 28,
        width: 24,
        height: 20,
        shape: "hobby",
        intent: "帮我选择能真正放松、不会吞掉太多时间的游戏配件。",
        insight: "娱乐推荐应保护恢复质量，而不是制造新的沉迷入口。",
        evidence: ["需要低负担放松", "偏好有边界的娱乐", "桌面整洁要求高"],
        products: [
          sceneProduct(
            "hobby_controller_clip",
            "手机手柄夹与收纳包",
            99,
            "轻娱乐",
            ["低负担", "收纳"],
            ["让碎片放松更舒适", "不会引导你投入高价新设备"],
            "creative",
          ),
          sceneProduct(
            "hobby_game_timer_cube",
            "实体时间提醒方块",
            69,
            "边界工具",
            ["防沉迷", "主动提醒"],
            ["用物理提醒保护休息边界", "比 App 提醒更不容易被忽略"],
            "default",
          ),
        ],
      },
      {
        id: "hobby-camera",
        label: "摄影与创作",
        category: "创作工具",
        icon: Camera,
        x: 47,
        y: 15,
        width: 18,
        height: 20,
        shape: "hobby",
        intent: "围绕我的表达、记录和产品演示，推荐创作小工具。",
        insight: "创作设备要服务表达效率，不应该变成器材收集。",
        evidence: ["产品原型需要展示", "重视长期复用", "预算需要解释收益"],
        products: [
          sceneProduct(
            "hobby_tripod_light",
            "桌面补光三脚架",
            169,
            "创作支点",
            ["演示", "轻量"],
            ["适合录制产品演示和资料整理", "比升级相机更符合当前阶段"],
            "creative",
          ),
          sceneProduct(
            "hobby_cable_organizer",
            "创作设备线材收纳包",
            59,
            "整洁生活",
            ["低价补给", "复用"],
            ["先解决器材使用前的准备成本", "提高已有设备复用率"],
            "default",
            200,
          ),
        ],
      },
    ],
  },
];

function nowTime() {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date());
}

function cx(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}

function priceLabel(value: number) {
  return `¥${value.toLocaleString("zh-CN")}`;
}

async function copyToClipboard(text: string) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // Some embedded or headless browsers deny clipboard access even on localhost.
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

export default function App() {
  const [activePage, setActivePage] = useState<PageKey>("friend");
  const [profile, setProfile] = useState<ProfileDashboard>(defaultProfile);
  const [topPanel, setTopPanel] = useState<TopPanel>(null);
  const [globalQuery, setGlobalQuery] = useState("");

  useEffect(() => {
    getProfileDashboard()
      .then(setProfile)
      .catch(() => setProfile(defaultProfile));
  }, []);

  const activeMeta = navItems.find((item) => item.key === activePage) ?? navItems[0];
  const searchResults = useMemo<SearchResultItem[]>(() => {
    const base: SearchResultItem[] = [
      { label: "和小知对话", detail: "长期记忆好友、情绪感知、候选记忆", page: "friend", icon: MessageSquare },
      { label: "工作草稿生成", detail: "回复、简报、会议纪要、任务拆解", page: "work", icon: BriefcaseBusiness },
      { label: "AI 产品学习", detail: "导师问答、笔记、导图、测验", page: "learning", icon: GraduationCap },
      { label: "智购 Agent", detail: "个性化选品、购物车、订单草稿", page: "commerce", icon: ShoppingCart },
      { label: "记忆管理中心", detail: "搜索、修改、删除、隐私偏好", page: "profile", icon: Brain },
    ];
    const diary = profile.diary.map((item) => ({
      label: item.title,
      detail: `共同经历 · ${item.time}`,
      page: "profile" as PageKey,
      icon: Clock,
    }));
    const rules = profile.rules.map((rule) => ({
      label: rule,
      detail: "做事原则",
      page: "profile" as PageKey,
      icon: ShieldCheck,
    }));
    const folders = profile.knowledge_base.map((folder) => ({
      label: folder.name,
      detail: `${folder.description} · ${folder.count} 条`,
      page: "profile" as PageKey,
      icon: FolderOpen,
    }));
    return [...base, ...diary, ...rules, ...folders];
  }, [profile.diary, profile.knowledge_base, profile.rules]);

  const filteredSearchResults = useMemo(() => {
    const query = globalQuery.trim().toLocaleLowerCase();
    if (!query) return searchResults.slice(0, 8);
    return searchResults
      .filter((item) => `${item.label} ${item.detail}`.toLocaleLowerCase().includes(query))
      .slice(0, 12);
  }, [globalQuery, searchResults]);

  if (activePage === "friend") {
    return (
      <>
        <FriendPage profile={profile} onNavigate={setActivePage} onOpenTopPanel={setTopPanel} />
        {topPanel && (
          <TopUtilityPanel
            panel={topPanel}
            query={globalQuery}
            results={filteredSearchResults}
            profile={profile}
            onQueryChange={setGlobalQuery}
            onClose={() => setTopPanel(null)}
            onNavigate={(page) => {
              setActivePage(page);
              setTopPanel(null);
            }}
          />
        )}
      </>
    );
  }

  if (activePage === "work") {
    return <WorkAgentRedesign profile={profile} onNavigate={setActivePage} />;
  }

  return (
    <div className={cx("app-shell", activePage === "learning" && "learning-app-shell")}>
      <aside className="sidebar">
        <button className="logo-button" aria-label="知伴首页" onClick={() => setActivePage("friend")}>
          <Sparkles size={25} />
        </button>
        <nav className="nav-stack">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                className={cx("nav-item", activePage === item.key && "active")}
                onClick={() => setActivePage(item.key)}
                title={item.title}
              >
                <Icon size={22} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <button className="nav-round" title="系统设置" onClick={() => setTopPanel("settings")}>
            <Settings size={19} />
          </button>
          <button className="avatar-mini" title={profile.user.name} onClick={() => setActivePage("profile")}>
            {profile.user.avatar || profile.user.name.slice(0, 1) || "我"}
          </button>
        </div>
      </aside>

      <section className={cx("workspace", activePage === "learning" && "learning-workspace-shell")}>
        <header className="topbar">
          <div className="top-title">
            <span>{activeMeta.kicker}</span>
            <div>
              <h1>{activeMeta.title}</h1>
              <div className="sync-pill">
                <i />
                全局记忆已同步
              </div>
            </div>
          </div>
          <div className="top-actions">
            <button className="icon-button" title="搜索" onClick={() => setTopPanel("search")}>
              <Search size={20} />
            </button>
            <button className="icon-button has-dot" title="通知" onClick={() => setTopPanel("notifications")}>
              <Bell size={20} />
            </button>
            <button className="profile-chip" onClick={() => setActivePage("profile")}>
              <div className="chip-avatar">{profile.user.avatar || profile.user.name.slice(0, 1) || "我"}</div>
              <div>
                <b>{profile.user.name}</b>
                <span>Lv.12 共生伙伴</span>
              </div>
            </button>
          </div>
        </header>

        <div className={cx("workbench-frame", activePage === "learning" && "learning-frame")}>
          <main className={cx("page-host", activePage === "learning" && "learning-page-host")}>
            {activePage === "learning" && <LearningWorkbenchPage />}
            {activePage === "commerce" && <CommercePage />}
            {activePage === "profile" && <ProfilePage profile={profile} onProfileChange={setProfile} />}
          </main>
          {activePage === "learning" && <AgentCommandDock activePage={activePage} profile={profile} />}
        </div>
        {topPanel && (
          <TopUtilityPanel
            panel={topPanel}
            query={globalQuery}
            results={filteredSearchResults}
            profile={profile}
            onQueryChange={setGlobalQuery}
            onClose={() => setTopPanel(null)}
            onNavigate={(page) => {
              setActivePage(page);
              setTopPanel(null);
            }}
          />
        )}
      </section>
    </div>
  );
}

function TopUtilityPanel({
  panel,
  query,
  results,
  profile,
  onQueryChange,
  onClose,
  onNavigate,
}: {
  panel: Exclude<TopPanel, null>;
  query: string;
  results: SearchResultItem[];
  profile: ProfileDashboard;
  onQueryChange: (value: string) => void;
  onClose: () => void;
  onNavigate: (page: PageKey) => void;
}) {
  const title = panel === "search" ? "全局搜索" : panel === "notifications" ? "通知中心" : "系统设置";
  const notifications = [
    { title: "已识别新的记忆候选", detail: "你可以在“我的”中查看、修正或删除。" },
    { title: "工作 Agent 等待确认", detail: "运营排期回复草稿已准备好。" },
    { title: "学习计划有新资产", detail: "本周新增 14 条结构化笔记。" },
  ];

  return (
    <div className="floating-backdrop" onMouseDown={onClose}>
      <section className="utility-panel" onMouseDown={(event) => event.stopPropagation()}>
        <div className="panel-head">
          <div>
            <span>PERSONAL AI OS</span>
            <h2>{title}</h2>
          </div>
          <button className="panel-close" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </div>

        {panel === "search" && (
          <>
            <div className="panel-search">
              <Search size={18} />
              <input
                value={query}
                onChange={(event) => onQueryChange(event.target.value)}
                placeholder="搜索页面、记忆、规则或知识库"
                autoFocus
              />
            </div>
            <div className="panel-list">
              {results.map((item) => {
                const Icon = item.icon;
                return (
                  <button className="search-result" key={`${item.page}-${item.label}`} onClick={() => onNavigate(item.page)}>
                    <span>
                      <Icon size={17} />
                    </span>
                    <div>
                      <b>{item.label}</b>
                      <small>{item.detail}</small>
                    </div>
                  </button>
                );
              })}
              {!results.length && <p className="empty-state">没有匹配结果，换个关键词试试。</p>}
            </div>
          </>
        )}

        {panel === "notifications" && (
          <div className="notice-list">
            {notifications.map((item, index) => (
              <button
                className="notice-row"
                key={item.title}
                onClick={() => onNavigate(index === 0 ? "profile" : index === 1 ? "work" : "learning")}
              >
                <span>{index + 1}</span>
                <div>
                  <b>{item.title}</b>
                  <small>{item.detail}</small>
                </div>
              </button>
            ))}
          </div>
        )}

        {panel === "settings" && (
          <div className="settings-list">
            <div className="settings-summary">
              <b>{profile.user.name}</b>
              <span>{profile.stats.memory_count.toLocaleString()} 条长期记忆 · 画像理解度 {profile.stats.profile_score}%</span>
            </div>
            {profile.preferences.slice(0, 4).map((item) => (
              <div className="settings-row" key={item.key}>
                <div>
                  <b>{item.label}</b>
                  <span>{item.description}</span>
                </div>
                <em>{item.enabled ? "已开启" : "已关闭"}</em>
              </div>
            ))}
            <button className="primary-button" onClick={() => onNavigate("profile")}>
              进入记忆与隐私控制
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

function AgentCommandDock({ activePage, profile }: { activePage: PageKey; profile: ProfileDashboard }) {
  const context = agentCommandContexts[activePage];
  const ContextIcon = context.icon;
  const sessionIdRef = useRef(`dock_${crypto.randomUUID()}`);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "dock_welcome",
      role: "ai",
      content: "我会在右侧保留当前页面的 AI 建议。把想法或指令发给我，我只给你下一步能执行的内容。",
      time: nowTime(),
    },
  ]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [status, setStatus] = useState(`${context.status} · ${context.label}上下文`);

  useEffect(() => {
    setStatus(`${context.status} · ${context.label}上下文`);
  }, [context.label, context.status]);

  async function sendDockCommand(commandText = input) {
    const trimmed = commandText.trim();
    if (!trimmed || isSending) return;
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: "user", content: trimmed, time: nowTime() };
    const assistantId = crypto.randomUUID();
    const history = [...messages, userMessage].slice(-8).map((message) => ({
      role: message.role,
      content: message.content,
    }));
    setInput("");
    setIsSending(true);
    setStatus("正在理解当前页面");
    setMessages((items) => [
      ...items,
      userMessage,
      { id: assistantId, role: "ai", content: "", time: nowTime(), streaming: true },
    ]);
    try {
      const fallback = await streamChatWithFriend(
        {
          message: trimmed,
          session_id: sessionIdRef.current,
          allow_memory_write: true,
          chat_mode: activePage === "friend" ? "friend" : "assistant",
          response_mode: trimmed.includes("搜索") || trimmed.includes("联网") ? "web_search" : "deep_think",
          agent_target: activePage as AgentTarget,
          allow_web_search: trimmed.includes("搜索") || trimmed.includes("联网"),
          conversation_summary: `${context.agentName}跨页面命令窗，当前页面是${context.label}。${context.prompt}`,
          conversation_history: history,
          recent_turns: 8,
        },
        {
          onMeta: (meta) => {
            if (typeof meta.status === "string") setStatus(meta.status === "context_building" ? "正在组装上下文" : "正在生成回应");
          },
          onToken: (delta) => {
            setMessages((items) =>
              items.map((message) =>
                message.id === assistantId ? { ...message, content: `${message.content}${delta}` } : message,
              ),
            );
          },
          onDone: (response) => {
            setMessages((items) =>
              items.map((message) =>
                message.id === assistantId ? { ...message, streaming: false, time: nowTime() } : message,
              ),
            );
            setStatus(response.memory_write_status === "succeeded" ? "已沉淀为记忆候选" : `${context.status} · 已回应`);
          },
        },
      );
      if (fallback?.reply) {
        setMessages((items) =>
          items.map((message) =>
            message.id === assistantId ? { ...message, content: fallback.reply, streaming: false, time: nowTime() } : message,
          ),
        );
        setStatus(fallback.memory_write_status === "succeeded" ? "已沉淀为记忆候选" : `${context.status} · 已回应`);
      }
    } catch {
      setMessages((items) =>
        items.map((message) =>
          message.id === assistantId
            ? {
                ...message,
                streaming: false,
                time: nowTime(),
                content: `${context.agentName}已接到这条命令：${trimmed}\n\n当前网关暂时不可用，我先按本地思路给你一个执行框架：先确认目标和约束，再把下一步拆成可点击、可复制、可追踪的动作。`,
              }
            : message,
        ),
      );
      setStatus("本地模式 · 待网关恢复");
    } finally {
      setIsSending(false);
    }
  }

  if (collapsed) {
    return (
      <aside className="agent-command-dock collapsed">
        <button className="dock-collapsed-button" onClick={() => setCollapsed(false)} title="展开 AI 命令窗">
          <Sparkles size={20} />
          <span>AI</span>
        </button>
      </aside>
    );
  }

  return (
    <aside className="agent-command-dock" aria-label="AI 命令窗口">
      <div className="agent-cover">
        <div className="agent-cover-overlay">
          <span>{activePage === "learning" ? "AI TUTOR" : "AI ADVISOR"}</span>
          <button onClick={() => setCollapsed(true)} title="收起 AI 命令窗">
            <X size={16} />
          </button>
        </div>
      </div>

      <div className="dock-head">
        <div className="dock-agent-avatar">
          <ContextIcon size={20} />
        </div>
        <div>
          <b>{context.agentName}</b>
          <span>{context.title}</span>
        </div>
      </div>

      <div className="dock-status-row">
        <span className="green-pill">
          <i />
          {status}
        </span>
        <span>{profile.stats.memory_count.toLocaleString()} 条记忆可调度</span>
      </div>

      <div className="dock-memory-row">
        {context.memory.map((item) => (
          <span key={item}>{item}</span>
        ))}
      </div>

      <div className="dock-message-list">
        {messages.slice(-5).map((message) => (
          <div className={cx("dock-message", message.role === "user" && "user")} key={message.id}>
            <b>{message.role === "user" ? profile.user.name : context.agentName}</b>
            <p>
              {message.role === "ai" ? cleanDockMessage(message.content) : message.content}
              {message.streaming && <span className="stream-cursor" />}
            </p>
            <time>{message.time}</time>
          </div>
        ))}
      </div>

      <div className="dock-quick-grid">
        {context.commands.map((command) => (
          <button key={command} onClick={() => void sendDockCommand(command)} disabled={isSending}>
            {command}
          </button>
        ))}
      </div>

      <div className="dock-composer">
        <textarea
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void sendDockCommand();
            }
          }}
          placeholder={`对${context.agentName}下达当前页面命令...`}
        />
        <button onClick={() => void sendDockCommand()} disabled={isSending || !input.trim()} title="发送命令">
          {isSending ? <Loader2 className="spin" size={17} /> : <Send size={17} />}
        </button>
      </div>
    </aside>
  );
}

function cleanDockMessage(content: string) {
  const hiddenLinePatterns = [
    /用户命令[:：]/,
    /系统提示[:：]/,
    /页面背景仅供理解/,
    /\[当前页面[:：]/,
    /context_strategy|memory_context|prefix cache|api key|trace_id|rag|召回|检索过程|上游服务/i,
  ];
  const cleaned = content
    .replace(/\[当前页面：[^\\\]]+\]\s*/g, "")
    .replace(/页面背景仅供理解：[^。！？\n]*(?:[。！？]\s*)?/g, "")
    .replace(/(?:我记得一些相关背景[:：][\s\S]*?)?用户命令[:：]\s*[^。！？\n]*(?:[。！？]\s*)?/g, "")
    .replace(/我记得一些相关背景[:：]\s*(?:暂无强相关长期记忆。?)?/g, "")
    .replace(/关于[「“"]?当前页面[^。！？\n]*(?:[。！？]\s*)?/g, "")
    .replace(/用户命令[:：]\s*[^。！？\n]*(?:[。！？]\s*)?/g, "")
    .replace(/系统提示[:：][^。！？\n]*(?:[。！？]\s*)?/g, "")
    .split("\n")
    .filter((line) => !hiddenLinePatterns.some((pattern) => pattern.test(line)))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return cleaned || "我已经收到，会直接给你可执行的下一步。";
}

function FriendPage({
  profile,
  onNavigate,
  onOpenTopPanel,
}: {
  profile: ProfileDashboard;
  onNavigate: (page: PageKey) => void;
  onOpenTopPanel: (panel: Exclude<TopPanel, null>) => void;
}) {
  const initialSessionIdRef = useRef(`session_${crypto.randomUUID()}`);
  const [dark, setDark] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => typeof window !== "undefined" && window.innerWidth <= 680);
  const [projectPanelOpen, setProjectPanelOpen] = useState(() => typeof window === "undefined" || window.innerWidth > 960);
  const [sessionId, setSessionId] = useState(initialSessionIdRef.current);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [status, setStatus] = useState("朋友模式 · 快速响应");
  const [chatMode, setChatMode] = useState<ChatMode>("friend");
  const [responseMode, setResponseMode] = useState<ResponseMode>("quick");
  const [agentTarget, setAgentTarget] = useState<AgentTarget>("friend");
  const [streamMeta, setStreamMeta] = useState("长期记忆已就绪");
  const [attachmentName, setAttachmentName] = useState("");
  const [attachmentPayload, setAttachmentPayload] = useState<ChatAttachment | null>(null);
  const [voiceMode, setVoiceMode] = useState(false);
  const [voiceCaptureState, setVoiceCaptureState] = useState<VoiceCaptureState>("idle");
  const [voiceLevel, setVoiceLevel] = useState(0);
  const [continuousVoiceActive, setContinuousVoiceActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const voiceChunksRef = useRef<Blob[]>([]);
  const voiceSubmitOnStopRef = useRef(false);
  const voiceRecordModeRef = useRef<VoiceRecordMode>("quick");
  const voiceAnimationRef = useRef<number | null>(null);
  const voiceAudioContextRef = useRef<AudioContext | null>(null);
  const continuousVoiceRef = useRef(false);
  const isSendingRef = useRef(false);
  const voiceCaptureStateRef = useRef<VoiceCaptureState>("idle");
  const [conversations, setConversations] = useState<ConversationThread[]>([
    { id: initialSessionIdRef.current, title: "个人 AI 产品讨论", summary: "第二大脑、跨场景记忆与个人成长", updatedAt: "19:45", messages: [] },
    { id: `session_${crypto.randomUUID()}`, title: "今日工作安排", summary: "把复杂任务拆成可执行卡片", updatedAt: "17:20", messages: [] },
    { id: `session_${crypto.randomUUID()}`, title: "电商助手调度", summary: "通勤装备、预算和售后偏好", updatedAt: "昨天", messages: [] },
  ]);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "m1",
      role: "ai",
      content: "晚上好，林屿。你上次说想把“个人助手”做成真正理解人的产品。今天工作怎么样，有没有出现新的想法？",
      time: "19:42",
    },
    {
      id: "m2",
      role: "user",
      content: "有。我越来越确定它不只是聊天工具，而是能陪用户成长、工作、学习和生活的第二大脑。",
      time: "19:44",
    },
    {
      id: "m3",
      role: "ai",
      content: "这和你过去的判断很一致：产品真正的壁垒，是跨场景记忆形成的连续人格。我会把这个新想法沉淀成候选记忆，你可以稍后在个人中心确认。",
      time: "19:45",
    },
  ]);
  const [memoryCandidates, setMemoryCandidates] = useState<Array<{ node_id: string; title?: string; content?: string }>>([]);
  const chatModes: Array<{ key: ChatMode; label: string; hint: string }> = [
    { key: "butler", label: "管家", hint: "主动提醒，稳妥推进" },
    { key: "friend", label: "朋友", hint: "自然陪伴，先理解你" },
    { key: "assistant", label: "助手", hint: "直接高效，偏执行" },
    { key: "digital_twin", label: "分身", hint: "沿用你的判断框架" },
  ];
  const responseModes: Array<{ key: ResponseMode; label: string; icon: LucideIcon }> = [
    { key: "quick", label: "快速", icon: Sparkles },
    { key: "deep_think", label: "深度思考", icon: Brain },
    { key: "web_search", label: "联网搜索", icon: Search },
  ];
  const agentTargets: Array<{ key: AgentTarget; label: string; icon: LucideIcon }> = [
    { key: "friend", label: "对话", icon: MessageSquare },
    { key: "work", label: "工作", icon: BriefcaseBusiness },
    { key: "learning", label: "学习", icon: GraduationCap },
    { key: "commerce", label: "电商", icon: ShoppingCart },
    { key: "profile", label: "我的", icon: UserRound },
  ];

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  useEffect(() => {
    isSendingRef.current = isSending;
  }, [isSending]);

  useEffect(() => {
    voiceCaptureStateRef.current = voiceCaptureState;
  }, [voiceCaptureState]);

  useEffect(() => () => {
    continuousVoiceRef.current = false;
    cleanupVoiceCapture();
    stopVoicePlayback();
  }, []);

  function storeConversationMessages(updater: (items: ChatMessage[]) => ChatMessage[]) {
    setMessages((items) => {
      const next = updater(items);
      setConversations((threads) =>
        threads.map((thread) => (thread.id === sessionId ? { ...thread, messages: next, updatedAt: nowTime() } : thread)),
      );
      return next;
    });
  }

  function syncConversation(message: string) {
    setConversations((items) =>
      items.map((item) =>
        item.id === sessionId
          ? {
              ...item,
              title: !item.title || item.title === "新的对话" ? message.slice(0, 18) : item.title,
              summary: message.slice(0, 34),
              updatedAt: nowTime(),
            }
          : item,
      ),
    );
  }

  function startConversation() {
    const nextId = `session_${crypto.randomUUID()}`;
    const nextMessages: ChatMessage[] = [];
    setSessionId(nextId);
    setConversations((items) => [
      { id: nextId, title: "新的对话", summary: "等待第一条指令", updatedAt: nowTime(), messages: nextMessages },
      ...items,
    ]);
    setMessages(nextMessages);
    setMemoryCandidates([]);
    setStatus("新会话 · 等待开始");
  }

  function openConversation(id: string) {
    setSessionId(id);
    const target = conversations.find((item) => item.id === id);
    setMessages(
      target?.messages.length
        ? target.messages
        : [
            {
              id: crypto.randomUUID(),
              role: "ai",
              content: target ? `已切换到「${target.title}」。这条会话会继续使用同一个后端 session。` : "已切换会话。",
              time: nowTime(),
            },
          ],
    );
    setStatus("会话已切换");
  }

  function pickRecordingMimeType() {
    if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) return "";
    return ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
  }

  function cleanupVoiceCapture() {
    if (voiceAnimationRef.current !== null) {
      cancelAnimationFrame(voiceAnimationRef.current);
      voiceAnimationRef.current = null;
    }
    if (voiceAudioContextRef.current) {
      void voiceAudioContextRef.current.close().catch(() => undefined);
      voiceAudioContextRef.current = null;
    }
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    mediaRecorderRef.current = null;
    setVoiceLevel(0);
  }

  function stopVoicePlayback() {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (voiceCaptureStateRef.current === "speaking") {
      setVoiceCaptureState("idle");
    }
  }

  function speakAssistantReply(text: string, continueAfterSpeech: boolean) {
    const spokenText = text.replace(/\s+/g, " ").trim();
    if (!spokenText) {
      if (continueAfterSpeech && continuousVoiceRef.current) void startVoiceRecording("continuous");
      return;
    }
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      if (continueAfterSpeech && continuousVoiceRef.current) void startVoiceRecording("continuous");
      return;
    }
    stopVoicePlayback();
    const utterance = new SpeechSynthesisUtterance(spokenText.slice(0, 1800));
    utterance.lang = /[\u4e00-\u9fff]/.test(spokenText) ? "zh-CN" : "en-US";
    utterance.rate = 1.02;
    utterance.pitch = 1;
    utterance.onstart = () => {
      setVoiceCaptureState("speaking");
      setStatus("语音对话 · 正在朗读");
    };
    utterance.onend = () => {
      setVoiceCaptureState("idle");
      if (continueAfterSpeech && continuousVoiceRef.current) {
        window.setTimeout(() => void startVoiceRecording("continuous"), 280);
      }
    };
    utterance.onerror = () => {
      setVoiceCaptureState("idle");
      if (continueAfterSpeech && continuousVoiceRef.current) {
        window.setTimeout(() => void startVoiceRecording("continuous"), 280);
      }
    };
    window.speechSynthesis.speak(utterance);
  }

  function watchVoiceLevel(stream: MediaStream, mode: VoiceRecordMode) {
    const AudioContextCtor = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioContextCtor) return;
    const audioContext = new AudioContextCtor();
    const analyser = audioContext.createAnalyser();
    const source = audioContext.createMediaStreamSource(stream);
    source.connect(analyser);
    analyser.fftSize = 512;
    const data = new Uint8Array(analyser.fftSize);
    const startedAt = Date.now();
    let lastSoundAt = Date.now();
    voiceAudioContextRef.current = audioContext;

    const tick = () => {
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const value of data) {
        const normalized = (value - 128) / 128;
        sum += normalized * normalized;
      }
      const level = Math.min(1, Math.sqrt(sum / data.length) * 5);
      setVoiceLevel(level);
      if (level > 0.12) lastSoundAt = Date.now();
      const elapsed = Date.now() - startedAt;
      const silentFor = Date.now() - lastSoundAt;
      if (mode === "continuous" && elapsed > 1300 && silentFor > 1500) {
        stopVoiceRecording(true);
        return;
      }
      if (elapsed > 60_000) {
        stopVoiceRecording(true);
        return;
      }
      voiceAnimationRef.current = requestAnimationFrame(tick);
    };
    voiceAnimationRef.current = requestAnimationFrame(tick);
  }

  async function submitRecordedVoice(blob: Blob, mode: VoiceRecordMode) {
    if (blob.size < 900) {
      setVoiceCaptureState("idle");
      setStatus(mode === "continuous" ? "没听清，继续听" : "录音太短");
      if (mode === "continuous" && continuousVoiceRef.current) {
        window.setTimeout(() => void startVoiceRecording("continuous"), 500);
      }
      return;
    }
    setVoiceCaptureState("processing");
    setStatus("语音处理中");
    try {
      const url = await readAsDataUrl(blob);
      const mimeType = blob.type || "audio/webm";
      const extension = mimeType.includes("mp4") ? "m4a" : mimeType.includes("ogg") ? "ogg" : "webm";
      const attachment: ChatAttachment = {
        kind: "audio",
        url,
        name: `voice-${Date.now()}.${extension}`,
        mime_type: mimeType,
      };
      await sendMessage({
        message: "请转写这段语音，并根据内容回复我。",
        attachment,
        attachmentName: "语音输入",
        speakReply: mode === "continuous",
        continueVoice: mode === "continuous",
      });
      if (mode === "quick") setVoiceCaptureState("idle");
    } catch {
      setVoiceCaptureState("idle");
      setStatus("语音处理失败");
      if (mode === "continuous" && continuousVoiceRef.current) {
        window.setTimeout(() => void startVoiceRecording("continuous"), 800);
      }
    }
  }

  async function startVoiceRecording(mode: VoiceRecordMode) {
    if (isSendingRef.current || voiceCaptureStateRef.current === "recording") return;
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setStatus("当前浏览器不支持录音");
      return;
    }
    stopVoicePlayback();
    setVoiceMode(true);
    setAttachmentName("");
    setAttachmentPayload(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const mimeType = pickRecordingMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      voiceChunksRef.current = [];
      voiceSubmitOnStopRef.current = true;
      voiceRecordModeRef.current = mode;
      mediaStreamRef.current = stream;
      mediaRecorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) voiceChunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const chunks = voiceChunksRef.current;
        const shouldSubmit = voiceSubmitOnStopRef.current;
        const recordMode = voiceRecordModeRef.current;
        const type = recorder.mimeType || mimeType || "audio/webm";
        cleanupVoiceCapture();
        if (!shouldSubmit) {
          setVoiceCaptureState("idle");
          return;
        }
        void submitRecordedVoice(new Blob(chunks, { type }), recordMode);
      };
      recorder.start();
      setVoiceCaptureState("recording");
      setStatus(mode === "continuous" ? "语音对话 · 正在听" : "正在录音");
      watchVoiceLevel(stream, mode);
    } catch {
      cleanupVoiceCapture();
      setVoiceCaptureState("idle");
      setStatus("无法访问麦克风");
      if (mode === "continuous") {
        continuousVoiceRef.current = false;
        setContinuousVoiceActive(false);
      }
    }
  }

  function stopVoiceRecording(submit: boolean) {
    voiceSubmitOnStopRef.current = submit;
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    } else {
      cleanupVoiceCapture();
      setVoiceCaptureState("idle");
    }
  }

  function toggleQuickVoiceRecording() {
    if (voiceCaptureState === "recording") {
      stopVoiceRecording(true);
      return;
    }
    if (continuousVoiceActive) {
      stopVoiceConversation();
      return;
    }
    void startVoiceRecording("quick");
  }

  function startVoiceConversation() {
    continuousVoiceRef.current = true;
    setContinuousVoiceActive(true);
    setVoiceMode(true);
    void startVoiceRecording("continuous");
  }

  function stopVoiceConversation() {
    continuousVoiceRef.current = false;
    setContinuousVoiceActive(false);
    setVoiceMode(false);
    if (voiceCaptureStateRef.current === "recording") {
      stopVoiceRecording(false);
    }
    stopVoicePlayback();
    setVoiceCaptureState("idle");
    setStatus("语音对话已结束");
  }

  function toggleVoiceConversation() {
    if (continuousVoiceActive) {
      stopVoiceConversation();
    } else {
      startVoiceConversation();
    }
  }

  async function handleChatAttachmentChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const kind = chatAttachmentKind(file);
    setAttachmentName(file.name);
    setAttachmentPayload(null);
    if (!kind) {
      setStatus("已附加文件名 · 当前仅图片、音频、视频会进入模型");
      return;
    }
    if (file.size > chatAttachmentLimitBytes) {
      setAttachmentName("");
      setStatus("附件超过 10MB，请换一个更小的文件");
      return;
    }
    try {
      const url = await readAsDataUrl(file);
      setAttachmentPayload({ kind, url, name: file.name, mime_type: file.type });
      setVoiceMode(kind === "audio");
      setStatus(kind === "audio" ? "语音已附加 · 将先转写" : "多模态附件已附加");
    } catch {
      setAttachmentName("");
      setStatus("附件读取失败");
    }
  }

  async function sendMessage(options: SendMessageOptions = {}) {
    const activeAttachment = options.attachment !== undefined ? options.attachment : attachmentPayload;
    const activeAttachmentName = options.attachmentName ?? attachmentName;
    const trimmed = (options.message ?? input).trim();
    if ((!trimmed && !activeAttachment) || isSendingRef.current) return;
    const promptText = trimmed || (activeAttachment?.kind === "audio" ? "请转写这段语音，并根据内容回复我。" : "请帮我理解这个附件。");
    const outbound = activeAttachmentName ? `${promptText}\n\n[附件：${activeAttachmentName}]` : promptText;
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: "user", content: outbound, time: nowTime() };
    const assistantId = crypto.randomUUID();
    const history = [...messages, userMessage].slice(-8).map((message) => ({
      role: message.role,
      content: message.content,
    }));
    let replyForSpeech = "";
    setInput("");
    setIsSending(true);
    storeConversationMessages((items) => [
      ...items,
      userMessage,
      { id: assistantId, role: "ai", content: "", time: nowTime(), streaming: true },
    ]);
    syncConversation(outbound);
    try {
      const fallback = await streamChatWithFriend(
        {
          message: outbound,
          session_id: sessionId,
          allow_memory_write: true,
          chat_mode: chatMode,
          response_mode: responseMode,
          agent_target: agentTarget,
          allow_web_search: responseMode === "web_search",
          conversation_summary: conversations.find((item) => item.id === sessionId)?.summary ?? "",
          conversation_history: history,
          recent_turns: 8,
          attachments: activeAttachment ? [activeAttachment] : undefined,
        },
        {
          onMeta: (meta) => {
            if (typeof meta.status === "string") setStatus(meta.status === "context_building" ? "正在组装上下文" : "正在流式输出");
            if (meta.context_strategy && typeof meta.context_strategy === "object") {
              const strategy = meta.context_strategy as { recent_turns?: number };
              const llm = typeof meta.llm === "object" && meta.llm ? (meta.llm as { status?: string; model?: string }) : null;
              const modelLabel = llm?.status === "configured" ? `模型已连接 · ${llm.model ?? "默认模型"}` : "长期记忆已就绪";
              setStreamMeta(`${modelLabel} · 最近 ${strategy.recent_turns ?? 0} 轮`);
            }
          },
          onToken: (delta) => {
            replyForSpeech += delta;
            storeConversationMessages((items) =>
              items.map((message) =>
                message.id === assistantId ? { ...message, content: `${message.content}${delta}` } : message,
              ),
            );
          },
          onDone: (response) => {
            storeConversationMessages((items) =>
              items.map((message) =>
                message.id === assistantId ? { ...message, streaming: false, time: nowTime() } : message,
              ),
            );
            setMemoryCandidates(response.memory_candidates ?? []);
            const action = response.agent_actions?.[0]?.target;
            setStatus(action ? `${action} · 已接手` : response.memory_write_status === "succeeded" ? "已生成记忆候选" : "已理解当下语境");
          },
        },
      );
      if (fallback?.reply) {
        replyForSpeech = fallback.reply;
        storeConversationMessages((items) =>
          items.map((message) =>
            message.id === assistantId ? { ...message, content: fallback.reply, streaming: false, time: nowTime() } : message,
          ),
        );
        setMemoryCandidates(fallback.memory_candidates);
      }
      if (options.speakReply && replyForSpeech.trim()) {
        speakAssistantReply(replyForSpeech, Boolean(options.continueVoice));
      } else if (options.continueVoice && continuousVoiceRef.current) {
        window.setTimeout(() => void startVoiceRecording("continuous"), 450);
      }
    } catch (error) {
      storeConversationMessages((items) => [
        ...items.filter((message) => message.id !== assistantId),
        { id: crypto.randomUUID(), role: "ai", content: `我这边暂时连不上个人网关，但你的这句话我先接住：${outbound}`, time: nowTime() },
      ]);
      setStatus("本地模式");
      if (options.continueVoice) stopVoiceConversation();
    } finally {
      setAttachmentName("");
      setAttachmentPayload(null);
      if (!continuousVoiceRef.current) setVoiceMode(false);
      setIsSending(false);
    }
  }

  function startQuickNote() {
    setInput((value) => (value.trim() ? `${value}\n我想补充记录：` : "我想记录一个新的想法："));
    setStatus("快记模式 · 等待补充");
  }

  function selectChatMode(nextMode: ChatMode) {
    setChatMode(nextMode);
    const next = chatModes.find((item) => item.key === nextMode);
    setStatus(`${next?.label ?? "朋友"}模式 · ${responseMode === "deep_think" ? "深度思考" : responseMode === "web_search" ? "联网搜索" : "快速响应"}`);
  }

  const appClassName = cx(
    "ai-chat-redesign-shell",
    dark && "theme-dark",
    sidebarCollapsed && "sidebar-collapsed",
    projectPanelOpen ? "project-open" : "project-closed",
  );
  const activeThread = conversations.find((item) => item.id === sessionId) ?? conversations[0];
  const activeResponseMode = responseModes.find((item) => item.key === responseMode) ?? responseModes[0];
  const ActiveResponseIcon = activeResponseMode.icon;
  const memoryCount = profile.stats.memory_count.toLocaleString("zh-CN");
  const quickPrompts = [
    {
      title: "整理个人记忆",
      description: "把零散想法沉淀为长期上下文",
      icon: Brain,
      tone: "green",
      prompt: "把我最近关于个人 AI 的想法整理成长期记忆条目。",
    },
    {
      title: "生成产品方案",
      description: "界面、结构与落地路径",
      icon: Sparkles,
      tone: "blue",
      prompt: "请基于当前项目，给我一版个人 AI 对话页的产品方案。",
    },
    {
      title: "拆成工作任务",
      description: "转成可执行卡片",
      icon: BriefcaseBusiness,
      tone: "amber",
      prompt: "把这个想法拆成今天可以推进的工作任务。",
    },
    {
      title: "复盘今日状态",
      description: "结合计划与长期记忆",
      icon: Clock,
      tone: "pink",
      prompt: "复盘今天的状态，并帮我安排晚上最重要的一件事。",
    },
  ];
  const voiceStateLabel =
    voiceCaptureState === "recording"
      ? "正在听"
      : voiceCaptureState === "processing"
        ? "转写中"
        : voiceCaptureState === "speaking"
          ? "正在说"
          : continuousVoiceActive
            ? "待命"
            : "空闲";
  const canSend = Boolean(input.trim() || attachmentPayload);

  return (
    <div className={appClassName}>
      <aside className={cx("ai-redesign-sidebar", sidebarCollapsed && "is-collapsed")}>
        <div className="ai-redesign-brand-row">
          <button className="ai-redesign-brand-mark" aria-label="知己 AI" onClick={() => onNavigate("friend")}>
            <Sparkles size={21} />
          </button>
          <div className="ai-redesign-brand-copy">
            <strong>知己</strong>
            <span>Personal AI</span>
          </div>
          <button className="ai-redesign-icon-button sidebar-collapse" onClick={() => setSidebarCollapsed((value) => !value)} aria-label="收起侧边栏">
            <LayoutDashboard size={17} />
          </button>
        </div>

        <button className="ai-redesign-new-chat" onClick={startConversation}>
          <Plus size={17} />
          <span>新建对话</span>
          <kbd>⌘ K</kbd>
        </button>

        <button className="ai-redesign-search-shell" onClick={() => onOpenTopPanel("search")}>
          <Search size={16} />
          <span>搜索对话与项目</span>
        </button>

        <nav className="ai-redesign-nav" aria-label="主导航">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                className={cx("ai-redesign-nav-item", item.key === "friend" && "is-active")}
                onClick={() => onNavigate(item.key)}
                title={sidebarCollapsed ? item.label : undefined}
              >
                <span className="ai-redesign-nav-icon"><Icon size={18} /></span>
                <span className="ai-redesign-nav-label">{item.label}</span>
                {item.key === "profile" && <span className="ai-redesign-nav-badge">记忆</span>}
              </button>
            );
          })}
        </nav>

        <div className="ai-redesign-sidebar-bottom">
          <div className="ai-redesign-theme-switch" role="group" aria-label="主题切换">
            <button className={!dark ? "is-active" : ""} onClick={() => setDark(false)}>
              <Sparkles size={15} />
              <span>浅色</span>
            </button>
            <button className={dark ? "is-active" : ""} onClick={() => setDark(true)}>
              <Brain size={15} />
              <span>深色</span>
            </button>
          </div>
          <button className="ai-redesign-profile-row" onClick={() => onNavigate("profile")}>
            <span className="ai-redesign-profile-avatar">{profile.user.avatar || profile.user.name.slice(0, 1) || "我"}</span>
            <span className="ai-redesign-profile-copy">
              <strong>{profile.user.name}</strong>
              <small>已同步 {memoryCount} 条记忆</small>
            </span>
            <Settings size={17} />
          </button>
        </div>
      </aside>

      <section className="ai-redesign-workspace">
        <header className="ai-redesign-topbar">
          <div className="ai-redesign-topbar-title">
            <button className="ai-redesign-icon-button mobile-menu" onClick={() => setSidebarCollapsed((value) => !value)} aria-label="打开导航">
              <LayoutDashboard size={19} />
            </button>
            <div>
              <h1>AI 对话</h1>
              <p><span className="ai-redesign-status-dot" />长期记忆已同步</p>
            </div>
          </div>

          <div className="ai-redesign-topbar-actions">
            <button
              className={cx("ai-redesign-voice-session-button", continuousVoiceActive && "active", voiceCaptureState !== "idle" && "live")}
              onClick={toggleVoiceConversation}
              title={continuousVoiceActive ? "结束语音对话" : "开启连续语音对话"}
            >
              {voiceCaptureState === "processing" ? <Loader2 className="spin" size={16} /> : <Mic size={16} />}
              <span>{continuousVoiceActive ? "结束语音" : "语音对话"}</span>
              <i>{voiceStateLabel}</i>
            </button>
            <button
              className="ai-redesign-mode-button"
              onClick={() => {
                const next = responseMode === "deep_think" ? "quick" : "deep_think";
                setResponseMode(next);
                setStatus(`${chatModes.find((mode) => mode.key === chatMode)?.label ?? "朋友"}模式 · ${next === "deep_think" ? "深度思考" : "快速响应"}`);
              }}
            >
              <ActiveResponseIcon size={16} />
              <span>{activeResponseMode.label}</span>
            </button>
            <button className="ai-redesign-upgrade-button"><Sparkles size={14} />升级</button>
            <button className="ai-redesign-icon-button" aria-label="搜索" onClick={() => onOpenTopPanel("search")}><Search size={18} /></button>
            <button className="ai-redesign-icon-button" aria-label="通知" onClick={() => onOpenTopPanel("notifications")}><Bell size={18} /></button>
            <button className="ai-redesign-icon-button" aria-label="礼物"><Gift size={18} /></button>
            <button
              className={cx("ai-redesign-icon-button", "panel-toggle", projectPanelOpen && "is-active")}
              aria-label="切换项目面板"
              onClick={() => setProjectPanelOpen((value) => !value)}
            >
              <FolderOpen size={18} />
            </button>
          </div>
        </header>

        <div className="ai-redesign-main-stage">
          <div className="ai-redesign-chat-column">
            <main className="ai-redesign-chat-canvas">
              <div className="ai-redesign-chat-scroll">
                {messages.length === 0 ? (
                  <section className="ai-redesign-welcome-panel">
                    <div className="ai-redesign-welcome-mark"><Sparkles size={27} /></div>
                    <p className="ai-redesign-eyebrow">你的个人 AI 工作台</p>
                    <h2>今天想一起完成什么？</h2>
                    <p className="ai-redesign-welcome-subtitle">从一个任务开始，小知会结合你的长期记忆与当前上下文继续工作。</p>
                    <div className="ai-redesign-prompt-grid">
                      {quickPrompts.map((item) => {
                        const Icon = item.icon;
                        return (
                          <button
                            key={item.title}
                            className="ai-redesign-prompt-card"
                            onClick={() => setInput(item.prompt)}
                          >
                            <span className={cx("ai-redesign-prompt-icon", item.tone)}><Icon size={19} /></span>
                            <span className="ai-redesign-prompt-copy">
                              <strong>{item.title}</strong>
                              <small>{item.description}</small>
                            </span>
                            <span className="ai-redesign-prompt-add"><Plus size={15} /></span>
                          </button>
                        );
                      })}
                    </div>
                  </section>
                ) : (
                  <div className="ai-redesign-conversation">
                    <div className="ai-redesign-conversation-date">今天 · 19:42</div>
                    {messages.map((message) => (
                      <article className={cx("ai-redesign-message-row", message.role === "user" && "user-row")} key={message.id}>
                        {message.role === "ai" && <span className="ai-redesign-message-avatar assistant-avatar"><Sparkles size={15} /></span>}
                        <div className={message.role === "user" ? "ai-redesign-user-message" : "ai-redesign-assistant-message"}>
                          {message.content || (message.streaming ? "正在组织回答…" : "")}
                          {message.streaming && <span className="stream-cursor" />}
                          {message.role === "ai" && (
                            <div className="ai-redesign-message-actions">
                              <button aria-label="复制" onClick={() => void copyToClipboard(message.content)}><Copy size={15} />复制</button>
                              <button aria-label="分享"><Network size={15} />分享</button>
                            </div>
                          )}
                          <time>{message.time}</time>
                        </div>
                        {message.role === "user" && <span className="ai-redesign-message-avatar user-avatar">{profile.user.avatar || "屿"}</span>}
                      </article>
                    ))}
                    {memoryCandidates.length > 0 && (
                      <div className="ai-redesign-memory-note">
                        <Brain size={15} />
                        已识别 {memoryCandidates.length} 条记忆候选，可在“我的”中查看、修正或删除
                      </div>
                    )}
                    <button className="ai-redesign-regenerate-button" onClick={() => void sendMessage()} disabled={isSending || !input.trim()}>
                      <RefreshCcw size={15} />重新生成
                    </button>
                    <div ref={messagesEndRef} />
                  </div>
                )}
              </div>
            </main>

            <div className="ai-redesign-composer-wrap">
              <div className="ai-redesign-composer">
                {(continuousVoiceActive || voiceCaptureState !== "idle") && (
                  <div className={cx("ai-redesign-voice-panel", voiceCaptureState)}>
                    <span className="ai-redesign-voice-state">
                      <Mic size={15} />
                      {continuousVoiceActive ? "连续语音" : "语音输入"} · {voiceStateLabel}
                    </span>
                    <div className="ai-redesign-voice-wave" aria-hidden="true">
                      {Array.from({ length: 12 }).map((_, index) => (
                        <i
                          key={index}
                          style={{ height: `${7 + Math.max(0.06, voiceLevel) * (index % 4 === 0 ? 24 : index % 3 === 0 ? 18 : 13)}px` }}
                        />
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        if (continuousVoiceActive) {
                          stopVoiceConversation();
                        } else if (voiceCaptureState === "recording") {
                          stopVoiceRecording(true);
                        } else {
                          stopVoicePlayback();
                        }
                      }}
                    >
                      <X size={14} />
                    </button>
                  </div>
                )}
                <textarea
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      void sendMessage();
                    }
                  }}
                  placeholder={continuousVoiceActive ? "语音对话进行中，也可以随时输入文字。" : voiceMode ? "点击麦克风录音，或继续输入文字。" : "和小知聊点什么……"}
                  rows={1}
                />
                <button className="ai-redesign-send-button" onClick={() => void sendMessage()} disabled={isSending || !canSend} title="发送">
                  {isSending ? <Loader2 className="spin" size={18} /> : <Send size={18} />}
                </button>
                <div className="ai-redesign-composer-toolbar">
                  <div className="ai-redesign-composer-tools">
                    {responseModes.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          className={cx(responseMode === item.key && "active")}
                          key={item.key}
                          onClick={() => {
                            setResponseMode(item.key);
                            setStatus(`${chatModes.find((mode) => mode.key === chatMode)?.label ?? "朋友"}模式 · ${item.label}`);
                          }}
                        >
                          <Icon size={16} />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                  <div className="ai-redesign-composer-selectors">
                    <label>
                      <MessageSquare size={15} />
                      <select value={chatMode} onChange={(event) => selectChatMode(event.target.value as ChatMode)} aria-label="对话模式">
                        {chatModes.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}
                      </select>
                    </label>
                    <label>
                      <Network size={15} />
                      <select value={agentTarget} onChange={(event) => setAgentTarget(event.target.value as AgentTarget)} aria-label="目标智能体">
                        {agentTargets.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}
                      </select>
                    </label>
                  </div>
                </div>
                {(attachmentName || voiceMode) && (
                  <div className="ai-redesign-composer-state">
                    {attachmentName && <span>已附加：{attachmentName}</span>}
                    {voiceMode && <span>语音模式开启</span>}
                  </div>
                )}
                <div className="ai-redesign-compose-bottom">
                  <div className="ai-redesign-tool-row">
                    <button title="添加快记" onClick={startQuickNote}><Plus size={18} /></button>
                    <button title="附件" onClick={() => fileInputRef.current?.click()}><Paperclip size={18} /></button>
                    <button
                      className={cx((voiceMode || voiceCaptureState === "recording") && "active", voiceCaptureState === "recording" && "recording")}
                      title={voiceCaptureState === "recording" ? "停止录音并发送" : "录音发送"}
                      onClick={toggleQuickVoiceRecording}
                      disabled={isSending && voiceCaptureState !== "recording"}
                    >
                      {voiceCaptureState === "processing" && !continuousVoiceActive ? <Loader2 className="spin" size={18} /> : <Mic size={18} />}
                    </button>
                    <input ref={fileInputRef} type="file" hidden accept="image/*,audio/*,video/*" onChange={handleChatAttachmentChange} />
                  </div>
                  <span className="ai-redesign-char-count">{input.length} / 3,000</span>
                </div>
              </div>
              <p className="ai-redesign-composer-note">AI 可能会生成不准确的信息，请核对关键事实。模型：小知 AI 2.0</p>
            </div>
          </div>

          <aside className={cx("ai-redesign-project-panel", projectPanelOpen && "is-open")}>
            <div className="ai-redesign-panel-header">
              <div>
                <strong>最近项目</strong>
                <span>{conversations.length}</span>
              </div>
              <button className="ai-redesign-icon-button panel-close" onClick={() => setProjectPanelOpen(false)} aria-label="关闭项目面板"><X size={17} /></button>
            </div>

            <button className="ai-redesign-new-project-card" onClick={startConversation}>
              <span className="ai-redesign-new-project-icon"><Plus size={18} /></span>
              <span><strong>新建项目</strong><small>将对话、文件与记忆放在一起</small></span>
            </button>

            <div className="ai-redesign-project-list">
              {conversations.map((item) => (
                <button
                  key={item.id}
                  className={cx("ai-redesign-project-card", item.id === sessionId && "is-active")}
                  onClick={() => openConversation(item.id)}
                >
                  <span className="ai-redesign-project-copy">
                    <strong>{item.title}</strong>
                    <small>{item.summary}</small>
                  </span>
                  <span className="ai-redesign-project-check">{item.id === sessionId && <Check size={13} />}</span>
                </button>
              ))}
            </div>

            <div className="ai-redesign-memory-card">
              <div className="ai-redesign-memory-card-title">
                <span><Brain size={17} /></span>
                <strong>个人记忆</strong>
              </div>
              <p>小知已从近期对话中沉淀 {memoryCount} 条长期记忆。当前项目：{activeThread?.title ?? "新的对话"}。</p>
              <button onClick={() => onNavigate("profile")}>查看与管理</button>
            </div>
          </aside>
        </div>
      </section>

      {projectPanelOpen && <button className="ai-redesign-panel-backdrop" aria-label="关闭项目面板" onClick={() => setProjectPanelOpen(false)} />}
    </div>
  );
}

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
}

interface WorkOutput {
  title: string;
  content: string;
  status: string;
  risks: string[];
  actions: string[];
}

function WorkPage() {
  const todayLabel = useMemo(
    () => new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" }).format(new Date()),
    [],
  );
  const [activeTool, setActiveTool] = useState<WorkToolKey>("chat");
  const [assistantInput, setAssistantInput] = useState("");
  const [workContext, setWorkContext] = useState("我负责 AI Personal OS 项目，需要把个人工作助手做成能对话、能做 PPT、能写计划日报周报、能帮我管理上下级和客户的岗位专家。");
  const [counterpart, setCounterpart] = useState("直属领导 / 项目相关方");
  const [tone, setTone] = useState("专业、清晰、有推进感，不夸张");
  const [pptFileName, setPptFileName] = useState("");
  const [generated, setGenerated] = useState<WorkOutput>(() =>
    buildDefaultOutput(
      "chat",
      "我会把你的自然语言需求转成可执行工作成果。你可以让我做 PPT、改 PPT、生成计划日报周报、润色口述、准备汇报、推进项目、管理领导下属和客户。",
      "直属领导 / 项目相关方",
      "专业、清晰、有推进感，不夸张",
      "",
      [],
      [],
    ),
  );
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "ai",
      time: nowTime(),
      content:
        "Hi 郑富，今天有什么可以帮您？你可以直接转述领导需求、粘贴口述内容或上传 PPT，我会先帮你整理成可执行成果。",
    },
  ]);
  const [todos, setTodos] = useState<WorkTodo[]>([
    { id: "todo_1", title: "整理个人工作助手 PPT 逻辑", detail: "先讲岗位痛点，再讲 AI 工作流和可落地功能", priority: "高", done: false },
    { id: "todo_2", title: "补齐今日项目风险", detail: "区分设计风险、数据风险和交付风险", priority: "中", done: false },
    { id: "todo_3", title: "给运营负责人发排期确认", detail: "保留协作空间，明确今天需要确认的输入", priority: "中", done: true },
  ]);
  const [schedule, setSchedule] = useState<WorkScheduleItem[]>([
    { id: "schedule_1", time: "10:30", title: "项目站会：确认前端功能范围" },
    { id: "schedule_2", time: "14:00", title: "向上同步：个人工作助手定位" },
    { id: "schedule_3", time: "17:40", title: "生成日报并沉淀明日计划" },
  ]);
  const [newTodo, setNewTodo] = useState("");
  const [newSchedule, setNewSchedule] = useState({ time: "16:30", title: "" });
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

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

  const toolCards: Array<{ key: WorkToolKey; label: string; desc: string; icon: LucideIcon; color: string }> = [
    { key: "chat", label: "对话执行", desc: "把领导需求转成动作", icon: MessageSquare, color: "brand" },
    { key: "ppt", label: "PPT", desc: "生成大纲 / 上传改稿", icon: FileText, color: "brand" },
    { key: "daily_plan", label: "计划", desc: "今日安排和优先级", icon: Clock, color: "brand" },
    { key: "daily_report", label: "日报", desc: "成果、问题、明日计划", icon: FileText, color: "brand" },
    { key: "weekly_report", label: "周报", desc: "本周进展和下周重点", icon: BookOpen, color: "brand" },
    { key: "polish", label: "润色", desc: "口述转可复制文字", icon: Mic, color: "brand" },
    { key: "briefing_coach", label: "汇报", desc: "结构、追问和答法", icon: Target, color: "brand" },
    { key: "communication", label: "沟通", desc: "同事协作与冲突处理", icon: MessageSquare, color: "brand" },
    { key: "project", label: "推进", desc: "拆风险、卡节点", icon: BriefcaseBusiness, color: "brand" },
    { key: "research", label: "研究", desc: "问题框架和调研结论", icon: Search, color: "brand" },
    { key: "manage_up", label: "向上", desc: "管理领导预期", icon: UserRound, color: "brand" },
    { key: "manage_down", label: "向下", desc: "委派、验收、反馈", icon: GraduationCap, color: "brand" },
    { key: "customer", label: "客户", desc: "对外沟通和推进", icon: ShieldCheck, color: "brand" },
    { key: "todo", label: "待办", desc: "记录和拆分任务", icon: Check, color: "brand" },
    { key: "schedule", label: "日程", desc: "安排时间块", icon: Clock, color: "brand" },
    { key: "skill", label: "技能", desc: "岗位专家成长", icon: Map, color: "brand" },
  ];

  const doneCount = todos.filter((item) => item.done).length;
  const readiness = Math.min(96, 68 + doneCount * 7 + schedule.length * 2);
  const pendingTodos = todos.filter((item) => !item.done);
  const primaryToolKeys: WorkToolKey[] = ["chat", "ppt", "daily_plan", "daily_report"];
  const primaryToolCards = toolCards.filter((tool) => primaryToolKeys.includes(tool.key));
  const secondaryToolCards = toolCards.filter((tool) => !primaryToolKeys.includes(tool.key));

  function buildOutput(tool: WorkToolKey, rawText = workContext): WorkOutput {
    return buildDefaultOutput(tool, rawText, counterpart, tone, pptFileName, todos, schedule);
  }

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
        },
      ]);
    }
  }

  async function generateTool(tool = activeTool, rawText = workContext) {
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
      setGenerated({
        title: toolLabels[tool],
        content: response.draft,
        status: `已结合 ${response.memory_sources.length} 条历史工作记忆生成`,
        risks: response.risks.length ? response.risks : localOutput.risks,
        actions: response.reasons.length ? response.reasons : localOutput.actions,
      });
    } catch {
      setGenerated({ ...localOutput, status: `${localOutput.status} · 网关未连接，已使用本地岗位专家模板` });
    } finally {
      setLoading(false);
    }
  }

  function sendAssistantMessage() {
    const text = normalizeWorkText(assistantInput);
    if (!text) return;
    const nextTool = detectWorkTool(text);
    const output = buildDefaultOutput(nextTool, text, counterpart, tone, pptFileName, todos, schedule);
    setActiveTool(nextTool);
    setWorkContext(text);
    setGenerated(output);
    syncSideEffects(nextTool, text);
    setChatMessages((items) => [
      ...items,
      { id: `user_${crypto.randomUUID()}`, role: "user", time: nowTime(), content: text },
      {
        id: `ai_${crypto.randomUUID()}`,
        role: "ai",
        time: nowTime(),
        content: `已进入「${toolLabels[nextTool]}」。\n\n${output.content}`,
      },
    ]);
    setAssistantInput("");
  }

  function addTodo() {
    const title = normalizeWorkText(newTodo);
    if (!title) return;
    setTodos((items) => [{ id: `todo_${crypto.randomUUID()}`, title, detail: "手动记录", priority: "中", done: false }, ...items]);
    setNewTodo("");
  }

  function addSchedule() {
    const title = normalizeWorkText(newSchedule.title);
    if (!title) return;
    setSchedule((items) => [...items, { id: `schedule_${crypto.randomUUID()}`, time: newSchedule.time || "16:30", title }]);
    setNewSchedule({ time: "16:30", title: "" });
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
    <div className="work-layout personal-workspace">
      <section className="card work-hero personal-work-hero">
        <div>
          <div className="hero-kicker">
            <i />
            个人工作助手 · 岗位专家模式 · {todayLabel}
          </div>
          <h2>
            把想法转化为<span>可执行的工作成果</span>
          </h2>
          <p>对话、PPT、计划日报和汇报准备集中在一个工作台里，今天先把关键产出推进起来。</p>
        </div>
        <div className="readiness-card">
          <div className="score-ring" style={{ background: `conic-gradient(#34d6a6 0 ${readiness}%, rgba(255,255,255,0.14) ${readiness}% 100%)` }}>
            <b>{readiness}</b>
          </div>
          <div>
            <b>今日工作准备度</b>
            <span>{pendingTodos[0]?.title ?? "今日暂无阻塞事项"}</span>
            <small>{pendingTodos.length} 个待推进 · {schedule.length} 个日程块</small>
          </div>
        </div>
      </section>

      <section className="work-os-grid">
        <section className="card work-chat-card">
          <div className="chat-welcome">
            <span className="chat-orb">
              <Sparkles size={21} />
            </span>
            <div>
              <div className="card-label">WORK ASSISTANT CHAT</div>
              <h2>Hi 郑富，今天有什么可以帮您？</h2>
              <p>输入需求、上传材料或选择快捷动作，我会把它整理成可复制的工作成果。</p>
            </div>
          </div>
          <div className="quick-command-strip" aria-label="工作快捷动作">
            {(["ppt", "daily_plan", "daily_report", "polish", "briefing_coach", "manage_up"] as WorkToolKey[]).map((key) => (
              <button key={key} onClick={() => void generateTool(key, workContext)}>
                {toolLabels[key]}
              </button>
            ))}
          </div>
          <div className="assistant-thread">
            {chatMessages.map((message) => (
              <div className={cx("assistant-message", message.role === "user" && "user")} key={message.id}>
                <b>{message.role === "user" ? "你" : "工作助手"}</b>
                <p>{message.content}</p>
                <time>{message.time}</time>
              </div>
            ))}
          </div>
          <div className="work-composer">
            <textarea
              value={assistantInput}
              onChange={(event) => setAssistantInput(event.target.value)}
              placeholder="输入需求，例如：帮我把这段领导要求整理成明天能汇报的 PPT 大纲..."
            />
            <div>
              <button className="outline-button" title="上传附件" onClick={() => document.getElementById("work-ppt-upload")?.click()}>
                <Paperclip size={17} />
                {pptFileName || "上传 PPT"}
              </button>
              <button className="primary-button" onClick={sendAssistantMessage}>
                <Send size={17} />
                发送给助手
              </button>
            </div>
          </div>
        </section>

        <section className="card work-tool-card">
          <div className="card-headline">
            <div>
              <div className="card-label">CAPABILITY CENTER</div>
              <h2>{toolLabels[activeTool]}</h2>
            </div>
            <span className="soft-chip">前端可用 · 可复制</span>
          </div>

          <div className="priority-tool-grid">
            {primaryToolCards.map((tool) => {
              const Icon = tool.icon;
              return (
                <button className={cx("priority-tool-card", activeTool === tool.key && "active")} key={tool.key} onClick={() => setActiveTool(tool.key)}>
                  <span className={cx("mini-icon", tool.color)}>
                    <Icon size={18} />
                  </span>
                  <b>{tool.label}</b>
                  <small>{tool.desc}</small>
                </button>
              );
            })}
          </div>

          <div className="tool-library">
            <div className="tool-library-head">
              <b>全部工具</b>
              <span>{secondaryToolCards.length} 个可用能力</span>
            </div>
            <div className="capability-grid compact">
              {secondaryToolCards.map((tool) => {
                const Icon = tool.icon;
                return (
                  <button className={cx("capability-tile", activeTool === tool.key && "active")} key={tool.key} onClick={() => setActiveTool(tool.key)}>
                    <span className={cx("mini-icon", tool.color)}>
                      <Icon size={15} />
                    </span>
                    <span>
                      <b>{tool.label}</b>
                      <small>{tool.desc}</small>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="work-input-panel">
            <div className="form-row">
              <input value={counterpart} onChange={(event) => setCounterpart(event.target.value)} />
              <input value={tone} onChange={(event) => setTone(event.target.value)} />
            </div>
            {activeTool === "ppt" && (
              <div className="upload-line">
                <input
                  id="work-ppt-upload"
                  type="file"
                  accept=".ppt,.pptx,.pdf,.doc,.docx"
                  onChange={(event) => setPptFileName(event.target.files?.[0]?.name ?? "")}
                />
                <span>{pptFileName ? `已选择：${pptFileName}` : "可上传 PPT/PPTX，生成改稿清单与新版本结构"}</span>
              </div>
            )}
            {activeTool !== "ppt" && (
              <input
                id="work-ppt-upload"
                className="hidden-file-input"
                type="file"
                accept=".ppt,.pptx,.pdf,.doc,.docx"
                onChange={(event) => {
                  setPptFileName(event.target.files?.[0]?.name ?? "");
                  setActiveTool("ppt");
                }}
              />
            )}
            <textarea value={workContext} onChange={(event) => setWorkContext(event.target.value)} />
            <div className="reply-actions">
              <button className="outline-button" onClick={() => setGenerated(buildOutput(activeTool))}>
                <RefreshCcw size={17} />
                预览模板
              </button>
              <button className="primary-button" onClick={() => void generateTool(activeTool)} disabled={loading}>
                {loading ? <Loader2 className="spin" size={17} /> : <Sparkles size={17} />}
                生成
              </button>
            </div>
          </div>

          <div className="work-output-box">
            <div className="output-head">
              <div>
                <span>{generated.status}</span>
                <h3>{generated.title}</h3>
              </div>
              <div className="button-row">
                <button className="outline-button" onClick={() => void copyGenerated()}>
                  {copied ? <Check size={16} /> : <Copy size={16} />}
                  {copied ? "已复制" : "复制"}
                </button>
                <button className="outline-button" onClick={downloadGenerated}>
                  <FileText size={16} />
                  导出
                </button>
              </div>
            </div>
            <p>{generated.content}</p>
            <div className="output-meta-grid">
              <div>
                <b>下一步</b>
                {generated.actions.map((item) => (
                  <span key={item}>{item}</span>
                ))}
              </div>
              <div>
                <b>注意点</b>
                {generated.risks.map((item) => (
                  <span key={item}>{item}</span>
                ))}
              </div>
            </div>
          </div>
        </section>

        <aside className="work-side-rail">
          <section className="card work-rail-card">
            <div className="card-headline">
              <div>
                <div className="card-label">TODAY PLAN</div>
                <h2>待办</h2>
              </div>
              <span>{doneCount}/{todos.length}</span>
            </div>
            <div className="todo-editor">
              <input value={newTodo} onChange={(event) => setNewTodo(event.target.value)} onKeyDown={(event) => event.key === "Enter" && addTodo()} />
              <button onClick={addTodo}>
                <Plus size={16} />
              </button>
            </div>
            <div className="live-list">
              {todos.map((todo) => (
                <div className={cx("live-row", todo.done && "done")} key={todo.id}>
                  <button
                    className={cx("task-check", todo.done && "done")}
                    onClick={() => setTodos((items) => items.map((item) => (item.id === todo.id ? { ...item, done: !item.done } : item)))}
                  >
                    {todo.done && <Check size={13} />}
                  </button>
                  <div>
                    <b>{todo.title}</b>
                    <span>{todo.detail}</span>
                  </div>
                  <em>{todo.priority}</em>
                  <button className="tiny-action" onClick={() => setTodos((items) => items.filter((item) => item.id !== todo.id))}>
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          </section>

          <section className="card work-rail-card">
            <div className="card-headline">
              <div>
                <div className="card-label">SCHEDULE</div>
                <h2>日程</h2>
              </div>
              <button className="soft-button" onClick={() => void generateTool("schedule", newSchedule.title || workContext)}>
                智能排
              </button>
            </div>
            <div className="schedule-editor">
              <input value={newSchedule.time} onChange={(event) => setNewSchedule({ ...newSchedule, time: event.target.value })} />
              <input value={newSchedule.title} onChange={(event) => setNewSchedule({ ...newSchedule, title: event.target.value })} />
              <button onClick={addSchedule}>
                <Plus size={16} />
              </button>
            </div>
            <div className="schedule-list">
              {schedule.map((item) => (
                <div className="schedule-row" key={item.id}>
                  <time>{item.time}</time>
                  <span>{item.title}</span>
                  <button onClick={() => setSchedule((items) => items.filter((next) => next.id !== item.id))}>
                    <X size={13} />
                  </button>
                </div>
              ))}
            </div>
          </section>

          <section className="card work-rail-card expert-card">
            <div className="card-headline">
              <div>
                <div className="card-label">EXPERT GROWTH</div>
                <h2>岗位专家成长</h2>
              </div>
              <BookOpen size={19} />
            </div>
            <div className="expert-meter">
              <span>需求表达</span>
              <i style={{ width: "86%" }} />
            </div>
            <div className="expert-meter">
              <span>向上管理</span>
              <i style={{ width: "72%" }} />
            </div>
            <div className="expert-meter">
              <span>项目推进</span>
              <i style={{ width: "78%" }} />
            </div>
            <button className="primary-button" onClick={() => void generateTool("skill", workContext)}>
              <GraduationCap size={17} />
              生成成长计划
            </button>
          </section>
        </aside>
      </section>
    </div>
  );
}

function normalizeWorkText(text: string) {
  return text.replace(/\s+/g, " ").trim();
}

function detectWorkTool(text: string): WorkToolKey {
  const lower = text.toLocaleLowerCase();
  if (lower.includes("ppt") || lower.includes("幻灯") || lower.includes("汇报材料")) return "ppt";
  if (text.includes("周报")) return "weekly_report";
  if (text.includes("日报")) return "daily_report";
  if (text.includes("今日计划") || text.includes("工作计划") || text.includes("今天计划")) return "daily_plan";
  if (text.includes("口述") || text.includes("润色") || text.includes("转发") || text.includes("复制")) return "polish";
  if (text.includes("汇报") || text.includes("述职") || text.includes("答辩")) return "briefing_coach";
  if (text.includes("沟通") || text.includes("回复") || text.includes("同事")) return "communication";
  if (text.includes("向上") || text.includes("领导") || text.includes("老板")) return "manage_up";
  if (text.includes("下属") || text.includes("团队") || text.includes("委派")) return "manage_down";
  if (text.includes("客户") || text.includes("对外")) return "customer";
  if (text.includes("待办") || text.includes("todo") || text.includes("记一下")) return "todo";
  if (text.includes("日程") || text.includes("会议") || text.includes("安排")) return "schedule";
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
    ? todos.map((item, index) => `${index + 1}. ${item.done ? "已完成" : item.priority + "优先"}：${item.title}`).join("\n")
    : "暂无待办，可先新增今天最重要的 3 件事。";
  const scheduleLines = schedule.length ? schedule.map((item) => `${item.time} ${item.title}`).join("\n") : "暂无日程。";
  const commonActions = ["确认最终接收人", "复制发送或导出为 Markdown", "把关键事项同步到右侧待办/日程"];
  const commonRisks = ["避免承诺不可控时间", "涉及数据结论时补充来源", "对外发送前确认敏感信息"];

  const contentByTool: Record<WorkToolKey, string> = {
    chat: `我已理解你的需求：${text}\n\n我会按“目标 - 受众 - 产出物 - 下一步”的方式处理。当前建议先产出一份可汇报版本，再拆成今天的待办和日程，避免只停留在想法层。`,
    ppt: `PPT任务单\n\n目标：围绕“个人工作助手如何帮助我成为岗位专家”生成一版可汇报材料。\n素材：${pptFileName || "暂未上传文件，可直接按需求生成新稿"}\n受众：${counterpart}\n语气：${tone}\n\n建议页结构：\n1. 封面：个人工作助手 · 岗位专家模式\n2. 背景：岗位中的高频痛点，沟通、汇报、计划、项目推进割裂\n3. 核心定位：不是聊天工具，而是持续理解岗位上下文的工作智能体\n4. 功能地图：PPT、计划、日报周报、润色、汇报教练、沟通代理、项目推进、上下级和客户管理\n5. 关键流程：领导需求输入 -> AI拆解 -> 生成成果 -> 同步待办/日程 -> 复盘沉淀\n6. 可落地界面：对话区、能力中心、待办日程、岗位成长面板\n7. 下一步：接入真实文档编辑、组织知识库和工作记忆\n\n如果是改稿：优先检查标题是否像结论、每页是否只有一个主张、风险和下一步是否清楚。`,
    daily_plan: `今日工作计划\n\n核心目标：把个人工作助手定位落成可演示、可汇报、可继续开发的产品界面。\n\n今日待办：\n${todoLines}\n\n日程安排：\n${scheduleLines}\n\n建议节奏：上午处理结构和关键风险，下午推动评审和沟通，傍晚生成日报并沉淀明天计划。`,
    daily_report: `今日工作日报\n\n今日完成：\n- 明确个人工作助手定位：帮助用户成为岗位专家，而不是泛聊天助手。\n- 梳理核心功能：PPT、计划、日报周报、润色、汇报教练、沟通代理、项目推进、上下级和客户管理。\n- 推进前端工作台：对话、生成、待办、日程和技能成长可在同一界面联动。\n\n问题与风险：\n- PPT真实改稿需要后续接入文档解析和生成服务。\n- 工作记忆与权限边界需要明确，避免把敏感信息自动沉淀。\n\n明日计划：\n- 补充真实文件编辑能力。\n- 增加工作场景模板和岗位画像配置。\n- 准备一版面向领导的演示话术。`,
    weekly_report: `工作周报\n\n本周重点：围绕个人工作助手完成产品定位、功能地图和前端工作流升级。\n\n关键进展：\n1. 产品定位从“AI助手”收敛为“岗位专家养成系统”。\n2. 功能覆盖对话执行、PPT生成/改稿、计划日报周报、沟通与汇报、项目推进、关系管理和技能成长。\n3. 前端从展示页升级为可输入、可生成、可复制、可维护待办日程的工作台。\n\n风险：真实 PPT 文件修改、组织知识库接入、长期记忆权限仍需后续工程化。\n\n下周计划：接入文档处理链路，补充模板库，打通工作记忆和项目复盘。`,
    polish: `可直接转发版本\n\n${text}。我这边建议先把目标、风险和下一步拆清楚：目标是尽快完成可演示版本；风险是范围过大导致交付发散；下一步我会先输出一版核心结构，并同步需要你确认的关键点。\n\n更正式版本\n\n关于这个需求，我建议先按最小可演示范围推进：优先保证核心工作流可用，包括对话输入、PPT材料生成、计划日报周报、沟通与项目推进。文件真实改稿和组织知识库接入可以作为下一阶段能力补齐。\n\n更口语版本\n\n我先把核心版本做出来，保证能演示、能生成内容、能记录待办和日程。后面再补真实 PPT 改稿和知识库，这样节奏更稳。`,
    briefing_coach: `汇报教练\n\n30秒版本：这次界面我把它定位为个人工作助手，核心不是聊天，而是帮用户完成真实工作产出，逐步成为岗位专家。现在已经覆盖 PPT、计划、日报周报、沟通、汇报、项目推进和关系管理，下一步要接入真实文档编辑和工作记忆。\n\n3分钟结构：\n1. 为什么做：工作信息分散，很多人会表达但难以沉淀成方法。\n2. 做什么：把自然语言需求转成工作成果。\n3. 怎么用：对话输入、能力中心生成、右侧同步待办日程。\n4. 风险：文件处理和隐私记忆需要后续工程化。\n5. 要资源：需要文档解析、模板库、工作记忆三条链路支持。\n\n领导可能追问：它和普通 AI 聊天有什么区别？\n建议回答：区别在于它绑定岗位上下文和工作流，产出直接进入待办、日程、汇报和复盘。`,
    communication: `发给 ${counterpart} 的沟通稿\n\n我理解你担心当前节奏会带来交付风险。我的建议是先不扩大范围，先保留核心闭环：对话输入、工作产出生成、待办日程同步和可复制交付物。这样我们能尽快拿到可演示版本，也方便后续把 PPT 真实改稿、知识库和长期记忆逐步接上。\n\n需要你确认两点：\n1. 本轮演示是否以“可用工作台”为验收标准；\n2. PPT 文件真实编辑是否可以放到下一阶段。`,
    project: `项目推进方案\n\n项目目标：${text}\n\n推进链路：\n1. 需求收敛：确认必须可用的工作场景，不做泛化堆功能。\n2. 原型交付：对话、PPT、计划、日报周报、润色、汇报、项目推进和待办日程先闭环。\n3. 风险拆解：真实文档编辑、长期记忆、权限控制分别建任务。\n4. 评审节奏：今天确认范围，明天演示工作台，下周接入后端能力。\n\n卡点处理：如果有人要求一次性做全，建议用“本轮可演示，下一轮可自动化”拆阶段。`,
    research: `项目研究框架\n\n研究问题：${text}\n\n建议调研维度：\n1. 用户任务：用户每天最痛的工作产出是什么，PPT、日报、沟通还是项目推进？\n2. 竞品功能：通用聊天助手、办公套件 AI、项目管理工具分别解决到哪一步？\n3. 成功指标：生成内容可复制率、任务同步率、日报周报复用率、用户主动回访率。\n4. 风险边界：隐私数据、组织权限、文件真实性、AI 幻觉。\n\n输出物：一页竞品矩阵、一页用户场景地图、一页落地优先级。`,
    manage_up: `向上管理方案\n\n给领导同步的版本：\n\n我先把这个产品定位收敛成“个人工作助手”，核心目标是让用户把日常工作沉淀为岗位专家能力。本轮我会先保证可演示闭环：对话输入、PPT需求生成、计划日报周报、沟通汇报、项目推进、待办日程和技能成长。真实 PPT 文件编辑、组织知识库和长期记忆建议作为下一阶段工程能力。\n\n我需要你帮我确认：本轮优先看体验闭环，还是优先看真实文件处理深度？`,
    manage_down: `向下管理动作\n\n任务委派话术：\n\n这次我们先按“可演示工作台”推进，不追求一次性做完所有底层能力。你负责把 PPT 和日报周报两个场景的输入输出检查清楚：输入要自然，输出要能复制，风险要有提示。今天下班前给我一版问题清单，明天我们一起补交互细节。\n\n验收标准：\n1. 用户知道从哪里输入需求；\n2. 输出文本可直接使用；\n3. 待办和日程能增删改；\n4. PPT 上传后能生成改稿清单。`,
    customer: `客户沟通稿\n\n我们这次提供的不是普通聊天工具，而是围绕真实工作场景的个人工作助手。它可以把口头需求转成 PPT 大纲、日报周报、项目计划和对外沟通稿，也能把事项同步到待办和日程。对于贵方更关注的客户沟通、项目推进和汇报材料，我们可以先用模板化方式落地，再逐步接入贵方知识库。\n\n下一步建议：先选 2 个高频岗位场景做试点，每个场景定义输入、输出和验收标准。`,
    todo: `已拆解为待办\n\n1. 明确最终汇报对象和验收标准。\n2. 产出一版 PPT 结构，突出岗位专家定位。\n3. 补齐今日计划、日报和周报模板。\n4. 给领导同步阶段范围，避免预期发散。\n\n这类事项适合记录在右侧待办，按高/中/低优先级推进。`,
    schedule: `日程安排建议\n\n09:30 - 10:00 梳理今天最重要的 3 个目标\n10:30 - 11:00 确认产品定位和必须可用功能\n14:00 - 15:00 准备汇报材料或 PPT 大纲\n16:30 - 17:00 对齐风险和下一步\n17:40 - 18:00 生成日报并沉淀明日计划\n\n如果临时插入会议，优先保护“PPT结构”和“向上同步”两个时间块。`,
    skill: `岗位专家成长计划\n\n当前成长目标：成为能独立定义、推进和汇报 AI 工作助手产品的人。\n\n4周路径：\n第1周：掌握需求拆解，把领导口头需求转成目标、约束、产出物。\n第2周：强化沟通代理能力，能分别处理上级、同事、下属和客户。\n第3周：建立项目推进模型，熟悉风险拆解、节点管理和复盘。\n第4周：形成可复用资产，沉淀 PPT 模板、日报周报模板、汇报话术和项目研究框架。\n\n每日训练：让助手复盘一次真实工作对话，提取一条可复用规则。`,
  };

  return {
    title: tool === "chat" ? "工作助手响应" : contentTitle(tool),
    content: contentByTool[tool],
    status: "已生成可复制工作成果",
    risks: commonRisks,
    actions: commonActions,
  };
}

function contentTitle(tool: WorkToolKey) {
  const titles: Record<WorkToolKey, string> = {
    chat: "工作助手响应",
    ppt: "PPT 生成/改稿方案",
    daily_plan: "今日工作计划",
    daily_report: "今日工作日报",
    weekly_report: "工作周报",
    polish: "口述润色文本",
    briefing_coach: "汇报教练稿",
    communication: "沟通代理草稿",
    project: "项目推进方案",
    research: "项目研究框架",
    manage_up: "向上管理话术",
    manage_down: "向下管理动作",
    customer: "客户管理沟通稿",
    todo: "待办拆解",
    schedule: "日程安排",
    skill: "岗位技能成长计划",
  };
  return titles[tool];
}

function findMindmapNode(nodes: LearningMindmapNode[], nodeId: string): LearningMindmapNode | null {
  for (const node of nodes) {
    if (node.id === nodeId) return node;
    const child = findMindmapNode(node.children ?? [], nodeId);
    if (child) return child;
  }
  return null;
}

function fileSizeLabel(value: number) {
  if (!Number.isFinite(value) || value <= 0) return "0 KB";
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

function planStatusLabel(status: LearningPlanItem["status"]) {
  return {
    next: "进行中",
    planned: "待学习",
    done: "已完成",
    auto: "自动",
  }[status];
}

const safeLearningTextExtensions = new Set([".txt", ".md", ".markdown", ".csv", ".json", ".html", ".htm"]);
const blockedLearningBinaryExtensions = new Set([".doc", ".docx", ".pdf", ".ppt", ".pptx", ".xls", ".xlsx", ".zip"]);

function fileExtension(fileName: string) {
  const index = fileName.lastIndexOf(".");
  return index >= 0 ? fileName.slice(index).toLowerCase() : "";
}

function isSafeLearningTextFile(file: File) {
  const extension = fileExtension(file.name);
  if (blockedLearningBinaryExtensions.has(extension)) return false;
  return safeLearningTextExtensions.has(extension) || file.type.startsWith("text/") || file.type === "application/json";
}

function normalizeLearningUploadText(text: string) {
  return text
    .replace(/\uFFFD/g, "")
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, " ")
    .replace(/[ \t]{2,}/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function looksLikeBinaryText(text: string) {
  const sample = text.slice(0, 4000);
  if (!sample.trim()) return true;
  if (sample.includes("PK\u0003\u0004") || sample.startsWith("%PDF")) return true;
  const replacementCount = (sample.match(/\uFFFD/g) ?? []).length;
  const controlCount = [...sample].filter((char) => {
    const code = char.charCodeAt(0);
    return code < 32 && char !== "\n" && char !== "\r" && char !== "\t";
  }).length;
  return replacementCount > 2 || controlCount / Math.max(sample.length, 1) > 0.02;
}

function LearningWorkbenchPage() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [workspace, setWorkspace] = useState<LearningWorkspace | null>(null);
  const [assets, setAssets] = useState<LearningAsset[]>([]);
  const [question, setQuestion] = useState("如何判断一个需求适合用 Agent，还是传统工作流？");
  const [mode, setMode] = useState<"qa" | "notes" | "mindmap" | "plan" | "quiz">("qa");
  const [response, setResponse] = useState<LearningResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [planOpen, setPlanOpen] = useState(false);
  const [planDraft, setPlanDraft] = useState<LearningPlanItem[]>([]);
  const [selectedNodeId, setSelectedNodeId] = useState("");
  const [activeAssetTab, setActiveAssetTab] = useState<"cards" | "exercises" | "mistakes">("cards");
  const [revealedCards, setRevealedCards] = useState<Record<string, boolean>>({});
  const [selectedExerciseId, setSelectedExerciseId] = useState("");
  const [exerciseAnswer, setExerciseAnswer] = useState("");
  const [exerciseResult, setExerciseResult] = useState<LearningExerciseResult | null>(null);
  const [summaryFocus, setSummaryFocus] = useState("我今天把 Agent 和固定工作流的边界想清楚了。");
  const [summaryMinutes, setSummaryMinutes] = useState(45);

  function applyWorkspace(nextWorkspace: LearningWorkspace) {
    setWorkspace(nextWorkspace);
    setAssets(nextWorkspace.assets ?? []);
    setPlanDraft(nextWorkspace.plan ?? []);
    setSelectedNodeId((current) => current || nextWorkspace.mindmap?.[0]?.id || "");
    setSelectedExerciseId((current) =>
      nextWorkspace.exercises?.some((exercise) => exercise.id === current) ? current : nextWorkspace.exercises?.[0]?.id || "",
    );
  }

  useEffect(() => {
    let alive = true;
    getLearningWorkspace()
      .then((nextWorkspace) => {
        if (alive) applyWorkspace(nextWorkspace);
      })
      .catch((error: unknown) => {
        if (!alive) return;
        setNotice(error instanceof Error ? error.message : "学习工作台暂时不可用。");
        getLearningAssets().then(setAssets).catch(() => setAssets([]));
      });
    return () => {
      alive = false;
    };
  }, []);

  const rootNode = workspace?.mindmap?.[0] ?? null;
  const selectedNode = useMemo(
    () => (workspace ? findMindmapNode(workspace.mindmap, selectedNodeId) ?? rootNode : null),
    [rootNode, selectedNodeId, workspace],
  );
  const selectedExercise = useMemo<LearningExercise | null>(
    () => workspace?.exercises.find((exercise) => exercise.id === selectedExerciseId) ?? workspace?.exercises[0] ?? null,
    [selectedExerciseId, workspace],
  );
  const nextPlan = workspace?.plan.find((item) => item.status === "next") ?? workspace?.plan[0];

  async function ask(nextQuestion = question, nextMode = mode) {
    setQuestion(nextQuestion);
    setMode(nextMode);
    setLoading(true);
    setNotice("");
    try {
      const answer = await askLearning({
        topic: workspace?.topic ?? "AI 产品经理 · 系统成长路径",
        question: nextQuestion,
        material:
          workspace?.documents[0]?.summary ??
          "从不确定性、工具调用、反馈闭环和成本边界四个维度建立判断框架。",
        output_mode: nextMode,
        allow_memory_write: true,
      });
      setResponse(answer);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "导师暂时没有回应。");
    } finally {
      setLoading(false);
    }
  }

  async function ingestFile(file: File) {
    setUploading(true);
    setNotice("");
    try {
      if (!isSafeLearningTextFile(file)) {
        setNotice("当前安全上传支持 TXT、Markdown、CSV、JSON、HTML。Word/PDF 请先导出为文本后再投递，避免生成乱码课程包。");
        return;
      }
      const raw = await file.text();
      if (looksLikeBinaryText(raw)) {
        setNotice("这份文件像是二进制文档，不能直接作为文本切块。请先转成可复制文本后再投递。");
        return;
      }
      const content = normalizeLearningUploadText(raw).slice(0, 230_000);
      if (!content) {
        setNotice("这个文件没有读到可用文本。");
        return;
      }
      const result = await uploadLearningDocument({
        file_name: file.name,
        content,
        mime_type: file.type,
        size: file.size,
      });
      applyWorkspace(result.workspace);
      setQuestion(`请像老师一样带我学习《${result.document.name}》，先讲整体结构，再给我课后练习。`);
      setNotice(`《${result.document.name}》已切成 ${result.document.chunk_count} 个片段，并进入学习知识库。`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "文档读取失败。");
    } finally {
      setUploading(false);
      setDragActive(false);
    }
  }

  async function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    await ingestFile(file);
  }

  async function savePlan() {
    const cleaned = planDraft
      .map((item) => ({ ...item, title: item.title.trim(), detail: item.detail.trim() }))
      .filter((item) => item.title);
    if (!cleaned.length) return;
    setLoading(true);
    try {
      applyWorkspace(await updateLearningPlan(cleaned));
      setPlanOpen(false);
      setNotice("学习计划已更新。");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "计划保存失败。");
    } finally {
      setLoading(false);
    }
  }

  async function toggleMindmap() {
    if (!workspace) return;
    const enabled = !workspace.mindmap_enabled;
    setWorkspace({ ...workspace, mindmap_enabled: enabled });
    try {
      applyWorkspace(await updateLearningMindmapEnabled(enabled));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "导图开关同步失败。");
    }
  }

  async function finishToday() {
    setLoading(true);
    setNotice("");
    try {
      const result = await summarizeLearningDay(summaryFocus, summaryMinutes);
      applyWorkspace(result.workspace);
      setNotice("今日总结完成：计划、导图、记忆卡和课后题都已更新。");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "总结失败。");
    } finally {
      setLoading(false);
    }
  }

  async function gradeExercise() {
    if (!selectedExercise || !exerciseAnswer.trim()) return;
    setLoading(true);
    setExerciseResult(null);
    try {
      const result = await submitLearningExercise(selectedExercise.id, exerciseAnswer);
      applyWorkspace(result.workspace);
      setExerciseResult(result.result);
      if (!result.result.correct) setActiveAssetTab("mistakes");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "练习评分失败。");
    } finally {
      setLoading(false);
    }
  }

  function updatePlanItem(index: number, patch: Partial<LearningPlanItem>) {
    setPlanDraft((items) => items.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)));
  }

  function addPlanItem() {
    setPlanDraft((items) => [
      ...items,
      { id: `plan_${crypto.randomUUID()}`, time: "明天", title: "新的学习安排", detail: "写下下一步要学什么。", status: "planned" },
    ]);
  }

  function renderFlashcard(card: LearningFlashcard) {
    const revealed = revealedCards[card.id];
    return (
      <button
        className={cx("flashcard", revealed && "revealed")}
        key={card.id}
        onClick={() => setRevealedCards((items) => ({ ...items, [card.id]: !items[card.id] }))}
      >
        <span>{card.source}</span>
        <b>{revealed ? card.back : card.front}</b>
        <em>{revealed ? "再看一遍" : `掌握度 ${card.mastery}%`}</em>
      </button>
    );
  }

  if (!workspace) {
    return (
      <div className="learning-workbench">
        <section className="card learning-loading">
          <Loader2 className="spin" size={22} />
          <span>正在整理学习工作台</span>
        </section>
      </div>
    );
  }

  return (
    <div className="learning-workbench learning-studio">
      <section className="learning-studio-shell">
        <aside className="learning-course-pane">
          <div className="learning-pane-header">
            <strong>课程目录</strong>
            <div>
              <button title="搜索课程">
                <Search size={14} />
              </button>
              <button
                title="编辑计划"
                onClick={() => {
                  setPlanDraft(workspace.plan ?? []);
                  setPlanOpen(true);
                }}
              >
                <Pencil size={14} />
              </button>
            </div>
          </div>

          <section className="learning-course-summary">
            <div className="course-summary-icon">
              <GraduationCap size={22} />
            </div>
            <span>AI 产品经理</span>
            <strong>{workspace.topic.replace("AI 产品经理 · ", "")}</strong>
            <div className="course-progress-line">
              <i style={{ width: `${workspace.progress_percent}%` }} />
            </div>
            <small>
              {workspace.stage} · 连续学习 {workspace.streak_days} 天
            </small>
          </section>

          <div className="learning-section-title">
            <span>阶段计划</span>
            <b>{workspace.progress_percent}%</b>
          </div>

          <div className="learning-plan-list">
            {workspace.plan.slice(0, 6).map((item, index) => (
              <button
                className={cx("learning-plan-row", item.status === "next" && "active", item.status === "done" && "done")}
                key={item.id}
                onClick={() => {
                  setSummaryFocus(item.detail);
                  setQuestion(`围绕「${item.title}」继续讲解，并给我一个可执行练习。`);
                }}
              >
                <span className="learning-plan-status">{item.status === "done" ? <Check size={12} /> : index + 1}</span>
                <span>
                  <small>{item.time} · {planStatusLabel(item.status)}</small>
                  <strong>{item.title}</strong>
                  <em>{item.detail}</em>
                </span>
              </button>
            ))}
          </div>

          <section
            className={cx("learning-upload-pane", dragActive && "dragging")}
            onDragEnter={(event) => {
              event.preventDefault();
              setDragActive(true);
            }}
            onDragOver={(event) => event.preventDefault()}
            onDragLeave={() => setDragActive(false)}
            onDrop={(event) => {
              event.preventDefault();
              void handleFiles(event.dataTransfer.files);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt,.md,.markdown,.csv,.json,.html,.htm,text/plain,text/markdown,text/csv,application/json,text/html"
              onChange={(event) => void handleFiles(event.target.files)}
            />
            <div className="learning-upload-title">
              <span>{uploading ? <Loader2 className="spin" size={15} /> : <Paperclip size={15} />}</span>
              <strong>资料接入</strong>
            </div>
            <p>把文本、Markdown 或网页资料拖进来，自动切块成课程上下文。</p>
            <button onClick={() => fileInputRef.current?.click()} disabled={uploading}>
              <FileText size={14} />
              选择文档
            </button>
            <div className="learning-document-list">
              {workspace.documents.slice(0, 2).map((document) => (
                <div className="learning-document-row" key={document.id}>
                  <PackageCheck size={14} />
                  <span>
                    <b>{document.name}</b>
                    <small>
                      {document.chunk_count} 个切块 · {fileSizeLabel(document.size)}
                    </small>
                  </span>
                </div>
              ))}
            </div>
          </section>
        </aside>

        <main className={cx("learning-paper-pane", planOpen && "plan-mode")}>
          {planOpen && (
            <section className="learning-plan-page">
              <div className="learning-plan-page-head">
                <div>
                  <span>LEARNING PLAN</span>
                  <h2>可编辑学习计划</h2>
                  <p>把学习安排放在主工作区里编辑，时间、任务、细节和状态都能一次看清。</p>
                </div>
                <div className="learning-plan-page-actions">
                  <button className="outline-button" onClick={() => setPlanOpen(false)}>
                    <X size={17} />
                    返回课程
                  </button>
                  <button className="primary-button" onClick={() => void savePlan()} disabled={loading}>
                    <Check size={17} />
                    保存计划
                  </button>
                </div>
              </div>
              <div className="learning-plan-editor-table">
                <div className="learning-plan-editor-labels">
                  <span>时间</span>
                  <span>任务</span>
                  <span>学习细节</span>
                  <span>状态</span>
                </div>
                <div className="plan-editor-list">
                  {(planDraft.length ? planDraft : workspace.plan).map((item, index) => (
                    <div className="plan-editor-row" key={item.id}>
                      <input aria-label="计划时间" value={item.time} onChange={(event) => updatePlanItem(index, { time: event.target.value })} />
                      <input aria-label="计划标题" value={item.title} onChange={(event) => updatePlanItem(index, { title: event.target.value })} />
                      <textarea aria-label="计划细节" value={item.detail} onChange={(event) => updatePlanItem(index, { detail: event.target.value })} />
                      <select
                        aria-label="计划状态"
                        value={item.status}
                        onChange={(event) => updatePlanItem(index, { status: event.target.value as LearningPlanItem["status"] })}
                      >
                        {(["next", "planned", "done", "auto"] as const).map((status) => (
                          <option key={status} value={status}>
                            {planStatusLabel(status)}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
              <button className="learning-plan-add-row" onClick={addPlanItem}>
                <Plus size={17} />
                添加一个学习安排
              </button>
            </section>
          )}
          <div className="learning-paper-toolbar">
            <span>
              <i />
              自动保存 · 学习上下文已同步
            </span>
            <div>
              <button onClick={() => void ask("把今天这节课整理成课前复习卡，保留定义、反例和一个我的项目例子。", "notes")}>
                <FileText size={14} />
                生成卡片
              </button>
              <button onClick={() => void ask("把当前知识点更新成思维导图结构，节点要能展开知识点。", "mindmap")}>
                <Map size={14} />
                更新导图
              </button>
              <button className="dark" onClick={() => void finishToday()} disabled={loading}>
                {loading ? <Loader2 className="spin" size={14} /> : <Check size={14} />}
                今天学到这里
              </button>
            </div>
          </div>

          {notice && <div className="learning-notice">{notice}</div>}

          <div className="learning-paper-scroll">
            <article className="learning-paper">
              <div className="lesson-kicker">
                <BookOpen size={14} />
                {workspace.stage} · 当前课
              </div>
              <h1>{workspace.current_lesson.title}</h1>
              <p className="lesson-lead">{workspace.current_lesson.subtitle}</p>

              <div className="lesson-meta-cards">
                <div>
                  <Clock size={16} />
                  <span>
                    <small>预计用时</small>
                    <strong>{workspace.current_lesson.duration_minutes} 分钟</strong>
                  </span>
                </div>
                <div>
                  <Target size={16} />
                  <span>
                    <small>课堂练习</small>
                    <strong>{workspace.current_lesson.practice_count} 道练习</strong>
                  </span>
                </div>
                <div>
                  <FileText size={16} />
                  <span>
                    <small>学习资产</small>
                    <strong>{workspace.flashcards.length} 张卡片 · {workspace.exercises.length} 题</strong>
                  </span>
                </div>
              </div>

              <section className="lesson-block">
                <h2>一、先判断任务结构，而不是先判断模型能力</h2>
                <p>
                  Agent 的价值来自开放路径、动态判断和可恢复的反馈闭环。固定步骤、强审计和可预期输出的任务，更适合由工作流承接；只有当下一步依赖中间结果时，才值得让 Agent 参与规划。
                </p>
                <div className="lesson-diagram">
                  <div>
                    <span>任务意图</span>
                    <small>目标是否稳定</small>
                  </div>
                  <b>→</b>
                  <div>
                    <span>执行路径</span>
                    <small>步骤是否开放</small>
                  </div>
                  <b>→</b>
                  <div>
                    <span>结果验证</span>
                    <small>错误能否恢复</small>
                  </div>
                </div>
              </section>

              <section className="lesson-block">
                <h2>二、工具、反馈和记忆要成为一套系统</h2>
                <p>
                  一个可用的产品级 Agent，需要清楚说明工具权限、失败状态、用户可见反馈和记忆写入规则。它不是“能调用 API”就够了，而是每一步都要能被用户理解、追踪和纠正。
                </p>
                <div className="lesson-callout">
                  <Sparkles size={17} />
                  <div>
                    <strong>关键原则</strong>
                    <p>不要把每次对话都存成记忆，只保存未来会改变决策、且用户可以理解和修改的信息。</p>
                  </div>
                </div>
              </section>

              <section className="studio-map-section">
                <div className="studio-section-head">
                  <div>
                    <span>AUTO MIND MAP</span>
                    <h2>根据进度生长的知识图谱</h2>
                  </div>
                  <button className={cx("toggle", workspace.mindmap_enabled && "on")} onClick={() => void toggleMindmap()} aria-label="切换思维导图">
                    <i />
                  </button>
                </div>
                {workspace.mindmap_enabled && rootNode ? (
                  <div className="studio-map-board">
                    <button
                      className={cx("studio-map-node root", selectedNode?.id === rootNode.id && "active")}
                      onClick={() => setSelectedNodeId(rootNode.id)}
                    >
                      <b>{rootNode.title}</b>
                      <span>{rootNode.progress}%</span>
                    </button>
                    <div className="studio-map-branches">
                      {rootNode.children.map((node) => (
                        <button
                          className={cx("studio-map-node", selectedNode?.id === node.id && "active")}
                          key={node.id}
                          onClick={() => setSelectedNodeId(node.id)}
                        >
                          <b>{node.title}</b>
                          <span>{node.progress}% · {node.children.length} 个子点</span>
                        </button>
                      ))}
                    </div>
                    <div className="studio-map-detail">
                      <small>KNOWLEDGE POINT</small>
                      <h3>{selectedNode?.title ?? rootNode.title}</h3>
                      <p>{selectedNode?.detail ?? rootNode.detail}</p>
                    </div>
                  </div>
                ) : (
                  <div className="mindmap-off-state">
                    <Map size={22} />
                    <span>思维导图已关闭</span>
                  </div>
                )}
              </section>

              <section className="studio-tutor-inline">
                <div className="studio-section-head">
                  <div>
                    <span>GUIDED READING</span>
                    <h2>当前讲解</h2>
                  </div>
                  <div className="studio-mode-tabs">
                    {[
                      ["qa", "问答"],
                      ["notes", "笔记"],
                      ["mindmap", "导图"],
                      ["plan", "计划"],
                      ["quiz", "测验"],
                    ].map(([value, label]) => (
                      <button className={mode === value ? "active" : ""} key={value} onClick={() => setMode(value as typeof mode)}>
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="studio-answer">
                  {(loading ? "正在生成新的讲解..." : response?.answer ?? workspace.last_summary)
                    .split("\n")
                    .map((line, index) => (
                      <p key={`${line}-${index}`}>{line || "\u00A0"}</p>
                    ))}
                </div>
                {response?.next_steps?.length ? (
                  <div className="response-next-list">
                    {response.next_steps.slice(0, 3).map((item) => (
                      <span key={item}>{item}</span>
                    ))}
                  </div>
                ) : null}
                <div className="studio-question-row">
                  <textarea value={question} onChange={(event) => setQuestion(event.target.value)} />
                  <button onClick={() => void ask()} disabled={loading || !question.trim()}>
                    {loading ? <Loader2 className="spin" size={15} /> : <Send size={15} />}
                  </button>
                </div>
              </section>

              <section className="studio-assets-section">
                <div className="learning-tabs">
                  {[
                    ["cards", "卡片", workspace.flashcards.length],
                    ["exercises", "习题", workspace.exercises.length],
                    ["mistakes", "错题", workspace.mistakes.length],
                  ].map(([key, label, count]) => (
                    <button
                      className={activeAssetTab === key ? "active" : ""}
                      key={key}
                      onClick={() => setActiveAssetTab(key as typeof activeAssetTab)}
                    >
                      {label}
                      <span>{count}</span>
                    </button>
                  ))}
                </div>

                {activeAssetTab === "cards" && <div className="flashcard-grid compact">{workspace.flashcards.slice(0, 4).map((card) => renderFlashcard(card))}</div>}

                {activeAssetTab === "exercises" && (
                  <div className="exercise-panel">
                    <div className="exercise-list">
                      {workspace.exercises.slice(0, 4).map((exercise) => (
                        <button
                          className={cx(selectedExercise?.id === exercise.id && "active")}
                          key={exercise.id}
                          onClick={() => {
                            setSelectedExerciseId(exercise.id);
                            setExerciseAnswer(exercise.last_answer ?? "");
                            setExerciseResult(null);
                          }}
                        >
                          <b>{exercise.source}</b>
                          <span>{exercise.last_score == null ? "未作答" : `${exercise.last_score} 分`}</span>
                        </button>
                      ))}
                    </div>
                    {selectedExercise && (
                      <>
                        <p className="exercise-question">{selectedExercise.question}</p>
                        <textarea value={exerciseAnswer} onChange={(event) => setExerciseAnswer(event.target.value)} />
                        <button className="primary-button" onClick={() => void gradeExercise()} disabled={loading || !exerciseAnswer.trim()}>
                          <Check size={17} />
                          交卷评分
                        </button>
                      </>
                    )}
                    {exerciseResult && (
                      <div className={cx("score-result", exerciseResult.correct ? "good" : "bad")}>
                        <b>{exerciseResult.score} 分</b>
                        {exerciseResult.feedback.map((item) => (
                          <span key={item}>{item}</span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {activeAssetTab === "mistakes" && (
                  <div className="mistake-list">
                    {workspace.mistakes.length ? (
                      workspace.mistakes.map((mistake) => (
                        <article className="mistake-item" key={mistake.id}>
                          <b>{mistake.question}</b>
                          <span>我的答案：{mistake.user_answer}</span>
                          <p>订正：{mistake.correct_answer}</p>
                        </article>
                      ))
                    ) : (
                      <p className="empty-state">目前没有错题。</p>
                    )}
                  </div>
                )}
              </section>

              <section className="studio-summary-section">
                <div>
                  <span>今日总结</span>
                  <textarea value={summaryFocus} onChange={(event) => setSummaryFocus(event.target.value)} />
                </div>
                <label>
                  <span>分钟</span>
                  <input
                    type="number"
                    min={1}
                    max={360}
                    value={summaryMinutes}
                    onChange={(event) => setSummaryMinutes(Number(event.target.value) || 45)}
                    aria-label="学习分钟数"
                  />
                </label>
              </section>

              <section className="studio-asset-links">
                <div className="studio-section-head">
                  <div>
                    <span>LEARNING ASSETS</span>
                    <h2>自动整理的学习资产</h2>
                  </div>
                  <b>本周 +{Math.max(assets.length, 1)}</b>
                </div>
                {assets.slice(0, 4).map((asset) => (
                  <button
                    className="asset-row"
                    key={`${asset.type}-${asset.title}`}
                    onClick={() => void ask(`基于《${asset.title}》继续讲解，并给我一个可执行的小练习。`, "qa")}
                  >
                    <div className="asset-icon">{asset.type === "mindmap" ? <Map size={18} /> : asset.type === "folder" ? <FolderOpen size={18} /> : <FileText size={18} />}</div>
                    <div>
                      <b>{asset.title}</b>
                      <span>{asset.meta}</span>
                    </div>
                    <em>查看</em>
                  </button>
                ))}
              </section>
            </article>
          </div>
        </main>
      </section>

    </div>
  );
}

function LearningPage() {
  const [assets, setAssets] = useState<LearningAsset[]>([]);
  const [question, setQuestion] = useState("如何判断一个需求适合用 Agent，还是传统工作流？");
  const [mode, setMode] = useState<"qa" | "notes" | "mindmap" | "plan" | "quiz">("quiz");
  const [response, setResponse] = useState<LearningResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedAsset, setSelectedAsset] = useState<LearningAsset | null>(null);
  const [showMindmap, setShowMindmap] = useState(false);

  useEffect(() => {
    getLearningAssets().then(setAssets).catch(() => setAssets([]));
  }, []);

  async function ask(nextQuestion = question, nextMode = mode) {
    setQuestion(nextQuestion);
    setMode(nextMode);
    setLoading(true);
    try {
      const answer = await askLearning({
        topic: "AI 产品经理 · 系统成长路径",
        question: nextQuestion,
        material: "从不确定性、工具调用、反馈闭环和成本边界四个维度建立判断框架。",
        output_mode: nextMode,
        allow_memory_write: true,
      });
      setResponse(answer);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="learning-layout">
      <section className="card learning-hero">
        <div className="learning-topic">
          <div className="topic-icon">
            <GraduationCap size={30} />
          </div>
          <div>
            <h2>AI 产品经理 · 系统成长路径</h2>
            <p>你的专属导师已根据工作经历、知识缺口和学习节奏动态规划课程。</p>
            <div className="chip-row">
              <span>12 周计划</span>
              <span className="green">已学习 18 天</span>
              <span>每日 45 分钟</span>
            </div>
          </div>
        </div>
        <div className="progress-block">
          <div>
            <span>阶段进度 · 第 2 阶段 / 共 5 阶段</span>
            <b>42%</b>
          </div>
          <div className="progress-line">
            <i />
          </div>
          <small>已掌握 36 个知识点 · 预计 7 月 27 日完成</small>
        </div>
      </section>

      <section className="learning-grid">
        <div className="learning-left">
          <section className="card today-learning">
            <div className="card-headline">
              <div>
                <div className="card-label">TODAY'S LEARNING</div>
                <h2>今天为你安排的学习</h2>
              </div>
              <span className="orange-pill">预计 38 分钟</span>
            </div>
            <div className="lesson-grid">
              <div className="lesson-main">
                <span>第 18 课 · 模型能力与产品边界</span>
                <h3>如何判断一个需求适合用 Agent，还是传统工作流？</h3>
                <p>从不确定性、工具调用、反馈闭环和成本四个维度建立判断框架。</p>
                <div>
                  <small>16 分钟</small>
                  <small>3 个案例</small>
                  <small>1 次实战</small>
                </div>
              </div>
              <div className="lesson-actions">
                <button onClick={() => void ask("把今天这节课整理成课前复习卡，重点列出判断 Agent 场景的四个维度。", "notes")}>
                  <FileText size={20} />
                  <span>课前复习卡</span>
                </button>
                <button onClick={() => void ask("用我当前的个人助手项目做一个工作场景练习，帮我判断哪些功能适合 Agent。", "quiz")}>
                  <Target size={20} />
                  <span>工作场景练习</span>
                </button>
              </div>
            </div>
          </section>

          <section className="card mind-card">
            <div className="card-headline">
              <div>
                <div className="card-label">AUTO MIND MAP</div>
                <h2>自动生长的知识图谱</h2>
              </div>
              <div className="button-row">
                <span className="green-pill">已关联工作知识库</span>
                <button className="outline-button" onClick={() => setShowMindmap(true)}>打开全图</button>
              </div>
            </div>
            <div className="mind-map">
              <svg viewBox="0 0 680 300" preserveAspectRatio="none">
                <path d="M320 145 C235 145 220 70 150 70" />
                <path d="M320 155 C235 165 220 230 150 230" />
                <path d="M410 145 C505 145 510 65 570 65" className="blue-path" />
                <path d="M410 158 C500 165 515 230 570 230" className="blue-path" />
              </svg>
              <div className="mind-node root">Agent 产品判断框架<span>今日新增 4 个连接</span></div>
              <div className="mind-node n1">不确定性<span>任务路径是否固定</span></div>
              <div className="mind-node n2">工具调用<span>是否需要外部执行</span></div>
              <div className="mind-node n3">反馈闭环<span>结果能否持续评估</span></div>
              <div className="mind-node n4">成本边界<span>延迟、Token 与风险</span></div>
            </div>
          </section>
        </div>

        <div className="learning-right">
          <section className="card tutor-card">
            <div className="tutor-head">
              <div className="ai-avatar small">
                <Sparkles size={20} />
              </div>
              <div>
                <b>周教授 · 你的 AI 产品导师</b>
                <span>会根据你的理解程度调整讲解方式</span>
              </div>
              <span className="green-pill">在线</span>
            </div>
            <div className="mode-row">
              {[
                ["qa", "问答"],
                ["notes", "笔记"],
                ["mindmap", "导图"],
                ["plan", "计划"],
                ["quiz", "测验"],
              ].map(([value, label]) => (
                <button className={mode === value ? "active" : ""} key={value} onClick={() => setMode(value as typeof mode)}>
                  {label}
                </button>
              ))}
            </div>
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} />
            <button className="primary-button" onClick={() => void ask()} disabled={loading}>
              {loading ? <Loader2 className="spin" size={17} /> : <Send size={17} />}
              提交给导师
            </button>
            <div className="answer-box">
              {(response?.answer ?? "先做一个快速判断题：下面哪个场景最适合 Agent，而不是固定流程？\n\nB. 根据客户反馈，自主调查原因并给解决建议。因为它需要动态判断、工具调用和反馈修正。")
                .split("\n")
                .map((line, index) => (
                  <p key={`${line}-${index}`}>{line || "\u00A0"}</p>
                ))}
            </div>
          </section>

          <section className="card assets-card">
            <div className="card-headline">
              <div>
                <div className="card-label">LEARNING ASSETS</div>
                <h2>自动整理的学习资产</h2>
              </div>
              <span>本周 +14</span>
            </div>
            {(assets.length ? assets : [
              { title: "Agent 产品设计 · 章节思维导图", type: "mindmap", meta: "18 个节点" },
              { title: "我的易错概念与纠偏记录", type: "review", meta: "8 个概念 · 掌握度 71%" },
              { title: "AI 产品案例知识库", type: "folder", meta: "126 个案例 · 已结构化" },
            ]).map((asset) => (
              <button
                className={cx("asset-row", selectedAsset?.title === asset.title && "active")}
                key={asset.title}
                onClick={() => {
                  setSelectedAsset(asset);
                  setQuestion(`基于《${asset.title}》继续讲解，并给我一个可执行的小练习。`);
                }}
              >
                <div className="asset-icon">{asset.type === "mindmap" ? <Map size={18} /> : asset.type === "folder" ? <FolderOpen size={18} /> : <FileText size={18} />}</div>
                <div>
                  <b>{asset.title}</b>
                  <span>{asset.meta}</span>
                </div>
                <em>查看</em>
              </button>
            ))}
            {selectedAsset && (
              <div className="asset-preview">
                <b>{selectedAsset.title}</b>
                <p>{selectedAsset.meta} · 已装入导师输入框，可继续提问或生成练习。</p>
              </div>
            )}
          </section>
        </div>
      </section>
      {showMindmap && (
        <div className="floating-backdrop" onMouseDown={() => setShowMindmap(false)}>
          <section className="mindmap-modal" onMouseDown={(event) => event.stopPropagation()}>
            <div className="panel-head">
              <div>
                <span>AUTO MIND MAP</span>
                <h2>Agent 产品判断框架</h2>
              </div>
              <button className="panel-close" onClick={() => setShowMindmap(false)} title="关闭">
                <X size={18} />
              </button>
            </div>
            <div className="full-map-grid">
              {[
                ["不确定性", "路径不固定，需要根据中间结果改变下一步"],
                ["工具调用", "需要检索、写入、下单、发消息等外部动作"],
                ["反馈闭环", "结果要被评估，并反过来修正策略"],
                ["成本边界", "延迟、Token、权限和风险都可被清晰约束"],
                ["不适合 Agent", "重复、固定、可脚本化的流程优先用工作流"],
                ["适合 Agent", "目标明确但路径开放，需要持续判断和协作"],
              ].map(([title, detail]) => (
                <div className="map-card" key={title}>
                  <b>{title}</b>
                  <span>{detail}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function CommercePage() {
  const [activeSceneKey, setActiveSceneKey] = useState<CommerceSceneKey>("home");
  const [selectedItemId, setSelectedItemId] = useState(commerceScenes[0]?.items[0]?.id ?? "");
  const [products, setProducts] = useState<Product[]>(commerceScenes[0]?.items[0]?.products ?? fallbackProducts);
  const [query, setQuery] = useState("根据我当前住所、工位、关系提醒和爱好资产，主动找真正需要的东西");
  const [traceId, setTraceId] = useState("trace_scene_local");
  const [summary, setSummary] = useState("点击空间里的物品或人物，小知会结合你的画像、学习、工作和关系状态给出可解释推荐。");
  const [loading, setLoading] = useState(false);
  const [order, setOrder] = useState<OrderDraft | null>(null);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [uploadHistory, setUploadHistory] = useState<Array<{ id: string; scene: string; file: string; time: string; detected: string[] }>>([]);
  const [detectedByScene, setDetectedByScene] = useState<Record<CommerceSceneKey, string[]>>({
    home: ["床与枕头", "鞋柜", "沙发与电视", "手机与充电区"],
    workstation: ["工位椅", "电脑屏幕", "键盘与鼠标", "桌面灯光"],
    relationships: ["妈妈", "合作同事", "老朋友", "导师"],
    hobbies: ["书与课程资料", "运动装备", "游戏与手柄", "摄影与创作"],
  });

  const scene = commerceScenes.find((item) => item.key === activeSceneKey) ?? commerceScenes[0];
  const selectedItem = scene.items.find((item) => item.id === selectedItemId) ?? scene.items[0];
  const cartCount = cart.reduce((sum, item) => sum + item.quantity, 0);
  const sceneDetected = detectedByScene[scene.key] ?? [];

  useEffect(() => {
    getCommerceHome()
      .then((home) => {
        if (home.products.length && !selectedItem) setProducts(home.products);
      })
      .catch(() => undefined);
  }, [selectedItem]);

  useEffect(() => {
    const nextItem = scene.items[0];
    if (!scene.items.some((item) => item.id === selectedItemId) && nextItem) {
      setSelectedItemId(nextItem.id);
      setProducts(nextItem.products);
      setQuery(nextItem.intent);
      setSummary(`已切换到「${scene.label}」，先从「${nextItem.label}」开始判断真实需求。`);
    }
  }, [scene, selectedItemId]);

  async function runRecommend() {
    setLoading(true);
    try {
      const response = await recommendCommerce(query);
      setProducts(response.products.length ? response.products : selectedItem?.products ?? fallbackProducts);
      setTraceId(response.trace_id);
      setSummary(response.summary);
    } catch {
      setProducts(selectedItem?.products ?? fallbackProducts);
      setSummary("电商推荐服务暂不可用，已使用本地画像与场景规则生成候选方案。");
    } finally {
      setLoading(false);
    }
  }

  function makeLocalDraft(product: Product): OrderDraft {
    return {
      order_id: `local_${product.sku_id}`,
      trace_id: traceId,
      sku_id: product.sku_id,
      title: product.title,
      merchant_name: product.merchant_name,
      quantity: 1,
      total_price: product.price,
      status: "draft",
      fulfillment_status: "not_started",
    };
  }

  async function orderProduct(product: Product) {
    let draft: OrderDraft;
    try {
      draft = await createOrderDraft(traceId, product.sku_id, 1);
    } catch {
      draft = makeLocalDraft(product);
    }
    setOrder(draft);
    setCart((items) => {
      const exists = items.find((item) => item.product.sku_id === product.sku_id);
      if (exists) {
        return items.map((item) =>
          item.product.sku_id === product.sku_id ? { ...item, quantity: item.quantity + 1, draft } : item,
        );
      }
      return [...items, { product, quantity: 1, draft }];
    });
  }

  function openHotspot(item: SceneHotspot) {
    setSelectedItemId(item.id);
    setProducts(item.products);
    setQuery(item.intent);
    setTraceId(`trace_${scene.key}_${item.id}`);
    setSummary(`你点击了「${item.label}」。小知已根据当前场景、画像证据和真实状态生成推荐。`);
  }

  function handlePhotoUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const detected = scene.items.map((item) => item.label);
    setDetectedByScene((current) => ({ ...current, [scene.key]: detected }));
    setUploadHistory((items) => [
      {
        id: `${scene.key}_${Date.now()}`,
        scene: scene.label,
        file: file.name,
        time: nowTime(),
        detected,
      },
      ...items,
    ]);
    setSummary(`已接收「${file.name}」，并重构为「${scene.label}」的卡通布局草案。`);
    event.currentTarget.value = "";
  }

  function resetSceneLayout() {
    const detected = scene.items.map((item) => item.label);
    setDetectedByScene((current) => ({ ...current, [scene.key]: detected }));
    setSummary(`已根据默认画像重新生成「${scene.label}」布局。`);
  }

  async function confirmPlan() {
    if (!cart.length && products[0]) {
      await orderProduct(products[0]);
    }
    setCartOpen(true);
  }

  function productVisualClass(product: Product, index: number) {
    const visual = (product as Partial<SceneProduct>).visual;
    if (visual && visual !== "default") return visual;
    return index === 0 ? "headphone" : index === 1 ? "coffee" : "lamp";
  }

  const SelectedItemIcon = selectedItem?.icon;

  return (
    <div className="commerce-layout scene-commerce">
      <section className="card commerce-scene-hero">
        <div className="shop-brand">
          <div className="shop-mark">
            <Sparkles size={23} />
          </div>
          <div>
            <b>知选 · 场景智购</b>
            <span>从真实生活状态预判需求</span>
          </div>
        </div>
        <div className="scene-ask">
          <Search size={19} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void runRecommend();
            }}
            aria-label="输入你希望 AI 判断的真实需求"
          />
          <button onClick={runRecommend} disabled={loading} title="让 AI 重新判断">
            {loading ? <Loader2 className="spin" size={17} /> : <ScanSearch size={17} />}
            <span>重新判断</span>
          </button>
        </div>
        <label className="upload-scene-button">
          <UploadCloud size={18} />
          <span>上传照片重构</span>
          <input type="file" accept="image/*" onChange={handlePhotoUpload} />
        </label>
        <button className="cart-button" onClick={() => setCartOpen(true)}>
          <ShoppingCart size={19} />
          方案
          <i>{cartCount}</i>
        </button>
      </section>

      <section className="card commerce-scene-tabs">
        {commerceScenes.map((item) => {
          const Icon = item.icon;
          return (
            <button
              className={item.key === scene.key ? "active" : ""}
              key={item.key}
              onClick={() => {
                setActiveSceneKey(item.key);
                setSummary(`已进入「${item.label}」。你可以点击物品/人物，或上传照片让界面重新布局。`);
              }}
            >
              <Icon size={18} />
              <span>{item.label}</span>
            </button>
          );
        })}
        <div>
          <span>画像驱动</span>
          <span>解释证据</span>
          <span>主动预测</span>
        </div>
      </section>

      <section className="scene-commerce-grid">
        <div className="scene-main-stack">
          <section className="card scene-status-card">
            <div>
              <div className="card-label">REAL STATE COMMERCE</div>
              <h2>{scene.label}</h2>
              <p>{scene.subtitle}</p>
            </div>
            <div className="scene-metrics">
              {scene.metrics.map((metric) => (
                <div key={metric.label}>
                  <b>{metric.value}</b>
                  <span>{metric.label}</span>
                </div>
              ))}
            </div>
          </section>

          <section className={cx("card scene-board", `scene-board-${scene.key}`)}>
            <div className="scene-board-head">
              <div>
                <div className="card-label">SIM-LIFE LAYOUT</div>
                <h2>点击一个物件或人物</h2>
              </div>
              <div className="button-row">
                <span className="soft-chip">
                  <LayoutDashboard size={14} />
                  卡通布局
                </span>
                <button className="outline-button" onClick={resetSceneLayout}>
                  <RefreshCcw size={16} />
                  重构
                </button>
              </div>
            </div>
            <div className="scene-room">
              <div className="scene-wall">
                <span>{scene.label}</span>
                {scene.key === "home" && <Tv size={36} />}
                {scene.key === "workstation" && <Mouse size={34} />}
                {scene.key === "relationships" && <UsersRound size={36} />}
                {scene.key === "hobbies" && <Palette size={36} />}
              </div>
              <div className="scene-floor">
                {scene.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      className={cx("scene-hotspot", item.shape, item.id === selectedItem?.id && "active")}
                      key={item.id}
                      style={{ left: `${item.x}%`, top: `${item.y}%`, width: `${item.width}%`, height: `${item.height}%` }}
                      onClick={() => openHotspot(item)}
                      title={`查看${item.label}推荐`}
                    >
                      <span>
                        <Icon size={20} />
                      </span>
                      <b>{item.label}</b>
                      <small>{item.category}</small>
                    </button>
                  );
                })}
                <div className="scene-avatar">
                  <UserRound size={18} />
                  <span>我</span>
                </div>
              </div>
            </div>
            <div className="scene-detected-row">
              <ImagePlus size={16} />
              <span>{scene.uploadHint}</span>
              {sceneDetected.map((label) => (
                <em key={label}>{label}</em>
              ))}
            </div>
          </section>

          <section className="card product-section scene-product-section">
            <div className="card-headline">
              <div>
                <div className="card-label">RECOMMENDATION POPUP</div>
                <h2>「{selectedItem?.label ?? "当前场景"}」推荐商品</h2>
              </div>
              <div className="button-row">
                <span className="soft-chip">基于 {selectedItem?.evidence.length ?? 0} 条画像证据</span>
                <button className="outline-button" onClick={runRecommend}>
                  <ScanSearch size={16} />
                  接入推荐接口
                </button>
              </div>
            </div>
            <div className="product-grid scene-products-grid">
              {products.map((product, index) => (
                <article className="product-card" key={product.sku_id}>
                  <div className={cx("product-visual", index === 1 && "warm", index === 2 && "cool")}>
                    <span>{product.tags[0] ?? "AI 推荐"}</span>
                    <div className={cx("product-shape", productVisualClass(product, index))} />
                  </div>
                  <div className="product-info">
                    <em>{product.tags[1] ?? "个性化匹配"}</em>
                    <h3>{product.title}</h3>
                    <p>{product.reasons[0] ?? "符合你的长期偏好和当前场景。"}</p>
                    <div className="price-row">
                      <b>{priceLabel(product.price)}</b>
                      <small>库存 {product.stock}</small>
                      <button onClick={() => void orderProduct(product)} title="加入方案">
                        <Plus size={18} />
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>
        </div>

        <aside className="card commerce-agent scene-agent-panel">
          <div className="agent-title-row">
            <div className="ai-avatar">
              <ShoppingCart size={21} />
            </div>
            <div>
              <b>场景智购 Agent</b>
              <span>{scene.agentFocus}</span>
            </div>
            <span className="green-pill">运行中</span>
          </div>

          <div className="scene-active-card">
            <div className="card-label">当前点击</div>
            <div className="scene-active-title">
              {SelectedItemIcon && <SelectedItemIcon size={22} />}
              <b>{selectedItem?.label ?? "暂无节点"}</b>
            </div>
            <p>{selectedItem?.insight ?? summary}</p>
            <div className="brief-tags">
              {(selectedItem?.evidence ?? []).map((item) => (
                <span key={item}>{item}</span>
              ))}
            </div>
          </div>

          {selectedItem?.relationship && (
            <div className="relationship-card">
              <div>
                <b>{selectedItem.relationship.relation}</b>
                <span>生日：{selectedItem.relationship.birthday}</span>
              </div>
              <p>{selectedItem.relationship.recentSignal}</p>
              <div>
                {selectedItem.relationship.traits.map((trait) => (
                  <em key={trait}>{trait}</em>
                ))}
              </div>
            </div>
          )}

          <div className="shopping-goal">
            <div className="card-label">主动预测</div>
            <b>{scene.proactive}</b>
            <p>{summary}</p>
          </div>

          {["真实状态识别", "画像证据召回", "商品与预算评估", "订单草案与售后守护"].map((step, index) => (
            <div className="agent-step" key={step}>
              <span>{index < 2 ? <Check size={15} /> : index + 1}</span>
              <div>
                <b>{step}</b>
                <p>{index < 2 ? "已完成场景和记忆匹配" : index === 2 ? "正在排除低相关和高冲动商品" : "确认后进入待下单方案"}</p>
              </div>
            </div>
          ))}

          <div className="agent-summary">
            <div><span>当前候选</span><b>{products.length} 件</b></div>
            <div><span>预计总支出</span><b>{priceLabel(products.reduce((sum, item) => sum + item.price, 0))}</b></div>
            <div><span>冲动消费风险</span><b className="safe">已拦截</b></div>
          </div>

          <div className="upload-history">
            <div className="card-label">照片重构记录</div>
            {uploadHistory.slice(0, 3).map((item) => (
              <div className="upload-history-row" key={item.id}>
                <span>{item.time}</span>
                <b>{item.scene}</b>
                <small>{item.file}</small>
              </div>
            ))}
            {!uploadHistory.length && <p className="empty-state">还没有上传照片。上传后会在这里记录识别到的物件和布局草案。</p>}
          </div>

          {order && (
            <div className="order-toast">
              <PackageCheck size={16} />
              已生成订单草案：{order.title}
            </div>
          )}
          <button className="primary-button" onClick={() => void confirmPlan()}>
            确认方案并由 Agent 下单
          </button>
        </aside>
      </section>

      {cartOpen && (
        <div className="floating-backdrop" onMouseDown={() => setCartOpen(false)}>
          <section className="cart-drawer" onMouseDown={(event) => event.stopPropagation()}>
            <div className="panel-head">
              <div>
                <span>SHOPPING PLAN</span>
                <h2>本次智购方案</h2>
              </div>
              <button className="panel-close" onClick={() => setCartOpen(false)} title="关闭">
                <X size={18} />
              </button>
            </div>
            <div className="cart-list">
              {cart.map((item) => (
                <div className="cart-line" key={item.product.sku_id}>
                  <div>
                    <b>{item.product.title}</b>
                    <span>{item.product.merchant_name} · {item.draft?.status ?? "draft"}</span>
                  </div>
                  <em>x{item.quantity}</em>
                  <strong>{priceLabel(item.product.price * item.quantity)}</strong>
                </div>
              ))}
              {!cart.length && <p className="empty-state">还没有加入商品。点商品卡片右下角的加号即可加入方案。</p>}
            </div>
            <div className="cart-total">
              <span>方案合计</span>
              <b>{priceLabel(cart.reduce((sum, item) => sum + item.product.price * item.quantity, 0))}</b>
            </div>
            <button className="primary-button" disabled={!cart.length}>
              生成待确认订单
            </button>
          </section>
        </div>
      )}
    </div>
  );
}

function ProfilePage({ profile, onProfileChange }: { profile: ProfileDashboard; onProfileChange: (profile: ProfileDashboard) => void }) {
  const [profileSection, setProfileSection] = useState<"overview" | "identity" | "persona" | "diary" | "knowledge">("overview");
  const [memories, setMemories] = useState<MemoryNode[]>([]);
  const [folderMemories, setFolderMemories] = useState<MemoryNode[]>([]);
  const [query, setQuery] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [selectedFolder, setSelectedFolder] = useState(profile.knowledge_base[0]?.name ?? "");
  const [folderDraft, setFolderDraft] = useState<KnowledgeFolder>(
    profile.knowledge_base[0] ?? { name: "知识库", count: 0, description: "", scene: "generic_assistant", query: "" },
  );
  const [selectedDiaryId, setSelectedDiaryId] = useState(profile.diary[0]?.id ?? "");
  const [folderLoading, setFolderLoading] = useState(false);
  const [userDraft, setUserDraft] = useState<ProfileUser>(profile.user);
  const [tagDraft, setTagDraft] = useState(profile.user.tags.join("、"));
  const [personaDraft, setPersonaDraft] = useState<PersonaItem[]>(profile.persona);
  const [rulesDraft, setRulesDraft] = useState(profile.rules.join("\n"));
  const [diaryDraft, setDiaryDraft] = useState({
    title: "我和知伴的新日记",
    summary: "记录一次有价值的对话和它留下的理解。",
    content: "",
    tags: "对话、成长",
  });
  const [editingDiaryId, setEditingDiaryId] = useState<string | null>(null);
  const [scheduleTime, setScheduleTime] = useState(profile.diary_schedule?.time ?? "22:30");
  const [scheduleEnabled, setScheduleEnabled] = useState(profile.diary_schedule?.enabled ?? true);

  const selectedDiary = profile.diary.find((item) => item.id === selectedDiaryId) ?? profile.diary[0];
  const avatarText = profile.user.avatar || profile.user.name.slice(0, 1) || "我";
  const personaPoints = useMemo(() => {
    const center = { x: 150, y: 80 };
    return profile.persona
      .map((item, index) => {
        const angle = -Math.PI / 2 + (index * Math.PI * 2) / profile.persona.length;
        const radius = (item.value / 100) * 62;
        return `${center.x + Math.cos(angle) * radius},${center.y + Math.sin(angle) * radius}`;
      })
      .join(" ");
  }, [profile.persona]);

  useEffect(() => {
    void refreshMemories("");
  }, []);

  useEffect(() => {
    setUserDraft(profile.user);
    setTagDraft(profile.user.tags.join("、"));
  }, [profile.user]);

  useEffect(() => {
    setPersonaDraft(profile.persona);
    setRulesDraft(profile.rules.join("\n"));
  }, [profile.persona, profile.rules]);

  useEffect(() => {
    if (!profile.diary.some((item) => item.id === selectedDiaryId)) {
      setSelectedDiaryId(profile.diary[0]?.id ?? "");
    }
  }, [profile.diary, selectedDiaryId]);

  useEffect(() => {
    setScheduleTime(profile.diary_schedule?.time ?? "22:30");
    setScheduleEnabled(profile.diary_schedule?.enabled ?? true);
  }, [profile.diary_schedule]);

  useEffect(() => {
    const firstFolder = profile.knowledge_base[0]?.name ?? "";
    if (!selectedFolder && firstFolder) {
      setSelectedFolder(firstFolder);
    }
  }, [profile.knowledge_base, selectedFolder]);

  useEffect(() => {
    const nextFolder = profile.knowledge_base.find((item) => item.name === selectedFolder) ?? profile.knowledge_base[0];
    if (nextFolder) setFolderDraft(nextFolder);
  }, [profile.knowledge_base, selectedFolder]);

  useEffect(() => {
    if (profileSection === "knowledge" && selectedFolder) {
      void loadFolderMemories(selectedFolder);
    }
  }, [profileSection, selectedFolder]);

  function splitTags(value: string) {
    return value
      .split(/[、,\n]/)
      .map((item) => item.trim())
      .filter(Boolean)
      .slice(0, 8);
  }

  async function refreshDashboard() {
    try {
      onProfileChange(await getProfileDashboard());
    } catch {
      onProfileChange(profile);
    }
  }

  async function refreshMemories(nextQuery = query) {
    try {
      setMemories(await listMemories(nextQuery));
    } catch {
      setMemories([]);
    }
  }

  async function loadFolderMemories(folderName: string) {
    setFolderLoading(true);
    try {
      const body = await getKnowledgeBaseMemories(folderName);
      setFolderMemories(body.items);
      setNotice(`已打开「${folderName}」知识库，看到 ${body.items.length} 条相关记忆。`);
    } catch {
      try {
        setFolderMemories(await listMemories(folderName));
      } catch {
        setFolderMemories([]);
      }
      setNotice("知识库详情暂时使用本地降级数据。");
    } finally {
      setFolderLoading(false);
    }
  }

  async function saveUserInfo() {
    const nextUser = {
      ...userDraft,
      name: userDraft.name.trim() || "我",
      title: userDraft.title.trim() || "个人数字世界",
      avatar: (userDraft.avatar || userDraft.name.slice(0, 1) || "我").slice(0, 2),
      tags: splitTags(tagDraft),
    };
    try {
      onProfileChange(await updateProfileUser(nextUser));
      setNotice("你的信息已保存。");
    } catch {
      onProfileChange({ ...profile, user: nextUser });
      setNotice("网关暂不可用，已先在当前页面更新。");
    }
  }

  async function savePersonaInfo() {
    const nextPersona = personaDraft
      .filter((item) => item.label.trim())
      .map((item) => ({ label: item.label.trim(), value: Math.min(100, Math.max(0, Number(item.value) || 0)) }));
    const nextRules = rulesDraft
      .split("\n")
      .map((item) => item.trim())
      .filter(Boolean)
      .slice(0, 8);
    try {
      onProfileChange(await updatePersona({ persona: nextPersona, rules: nextRules }));
      setNotice("画像已保存，后续页面会按新的画像理解你。");
    } catch {
      onProfileChange({ ...profile, persona: nextPersona, rules: nextRules });
      setNotice("网关暂不可用，画像已先在当前页面更新。");
    }
  }

  async function togglePreference(key: string, enabled: boolean) {
    try {
      const preferences = await updatePreference(key, enabled);
      onProfileChange({ ...profile, preferences });
      setNotice("偏好已同步到个人网关。");
    } catch {
      onProfileChange({
        ...profile,
        preferences: profile.preferences.map((item) => (item.key === key ? { ...item, enabled } : item)),
      });
      setNotice("网关暂不可用，已先在本地切换。");
    }
  }

  async function saveMemory(memory: MemoryNode) {
    setBusyId(memory.node_id);
    try {
      await updateMemory(memory.node_id, editText);
      setEditingId(null);
      await refreshMemories();
      if (selectedFolder) await loadFolderMemories(selectedFolder);
      setNotice("记忆已更新。");
    } catch {
      setNotice("记忆服务暂不可用，稍后再试。");
    } finally {
      setBusyId(null);
    }
  }

  async function removeMemory(memory: MemoryNode) {
    setBusyId(memory.node_id);
    try {
      await deleteMemory(memory.node_id);
      await refreshMemories();
      if (selectedFolder) await loadFolderMemories(selectedFolder);
      await refreshDashboard();
      setNotice("记忆已删除。");
    } catch {
      setNotice("记忆服务暂不可用，未能删除。");
    } finally {
      setBusyId(null);
    }
  }

  async function writeDiary() {
    const entryMessages: DiaryEntry["messages"] = [
      { role: "user", content: diaryDraft.content.trim() || diaryDraft.summary },
      { role: "ai", content: "我已经把这次对话整理成日记，并同步到你的个人数字档案。" },
    ];
    try {
      const payload = {
        title: diaryDraft.title,
        summary: diaryDraft.summary,
        content: diaryDraft.content,
        tags: splitTags(diaryDraft.tags),
        messages: editingDiaryId ? selectedDiary?.messages ?? entryMessages : entryMessages,
      };
      const nextProfile = editingDiaryId ? await updateDiaryEntry(editingDiaryId, payload) : await createDiaryEntry(payload);
      onProfileChange(nextProfile);
      setSelectedDiaryId(editingDiaryId ?? nextProfile.diary[0]?.id ?? "");
      setNotice(editingDiaryId ? "这篇知伴日记已更新。" : "新的知伴日记已保存。");
    } catch {
      if (editingDiaryId) {
        const nextDiary = profile.diary.map((item) =>
          item.id === editingDiaryId
            ? {
                ...item,
                title: diaryDraft.title,
                summary: diaryDraft.summary,
                content: diaryDraft.content || diaryDraft.summary,
                tags: splitTags(diaryDraft.tags),
              }
            : item,
        );
        onProfileChange({ ...profile, diary: nextDiary });
      } else {
        const localEntry: DiaryEntry = {
          id: `local_${crypto.randomUUID()}`,
          title: diaryDraft.title,
          time: `今天 · ${nowTime()}`,
          summary: diaryDraft.summary,
          content: diaryDraft.content || diaryDraft.summary,
          tags: splitTags(diaryDraft.tags),
          messages: entryMessages,
        };
        onProfileChange({ ...profile, diary: [localEntry, ...profile.diary] });
        setSelectedDiaryId(localEntry.id);
      }
      setNotice("网关暂不可用，已先在当前页面加入日记。");
    }
    setEditingDiaryId(null);
    setDiaryDraft({ title: "我和知伴的新日记", summary: "记录一次有价值的对话和它留下的理解。", content: "", tags: "对话、成长" });
  }

  function editSelectedDiary() {
    if (!selectedDiary) return;
    setEditingDiaryId(selectedDiary.id);
    setDiaryDraft({
      title: selectedDiary.title,
      summary: selectedDiary.summary,
      content: selectedDiary.content,
      tags: selectedDiary.tags.join("、"),
    });
    setNotice(`正在编辑「${selectedDiary.title}」。`);
  }

  async function removeSelectedDiary() {
    if (!selectedDiary) return;
    try {
      const nextProfile = await deleteDiaryEntry(selectedDiary.id);
      onProfileChange(nextProfile);
      setSelectedDiaryId(nextProfile.diary[0]?.id ?? "");
      setNotice("这篇知伴日记已删除。");
    } catch {
      const nextDiary = profile.diary.filter((item) => item.id !== selectedDiary.id);
      onProfileChange({ ...profile, diary: nextDiary });
      setSelectedDiaryId(nextDiary[0]?.id ?? "");
      setNotice("网关暂不可用，已先在当前页面删除。");
    }
    if (editingDiaryId === selectedDiary.id) {
      setEditingDiaryId(null);
      setDiaryDraft({ title: "我和知伴的新日记", summary: "记录一次有价值的对话和它留下的理解。", content: "", tags: "对话、成长" });
    }
  }

  async function saveDiarySchedule() {
    try {
      const nextProfile = await updateDiarySchedule({ enabled: scheduleEnabled, time: scheduleTime });
      onProfileChange(nextProfile);
      setNotice(`每日整理已设置为 ${scheduleTime}。`);
    } catch {
      onProfileChange({ ...profile, diary_schedule: { ...(profile.diary_schedule ?? { last_run_date: "" }), enabled: scheduleEnabled, time: scheduleTime } });
      setNotice("网关暂不可用，已先在当前页面保留整理时间。");
    }
  }

  function openFolder(folderName: string) {
    setProfileSection("knowledge");
    setSelectedFolder(folderName);
    setQuery(folderName);
  }

  async function saveKnowledgeFolderInfo() {
    const currentName = selectedFolder || folderDraft.name;
    const nextFolder: KnowledgeFolder = {
      ...folderDraft,
      name: folderDraft.name.trim() || currentName || "知识库",
      count: Math.max(0, Number(folderDraft.count) || 0),
      description: folderDraft.description.trim() || "未设置描述",
      query: (folderDraft.query || folderDraft.name).trim(),
    };
    try {
      onProfileChange(await updateKnowledgeFolder(currentName, nextFolder));
      setNotice(`「${nextFolder.name}」知识库信息已保存。`);
    } catch {
      const nextKnowledgeBase = profile.knowledge_base.map((item) => (item.name === currentName ? nextFolder : item));
      onProfileChange({ ...profile, knowledge_base: nextKnowledgeBase });
      setNotice("网关暂不可用，知识库信息已先在当前页面更新。");
    }
    setSelectedFolder(nextFolder.name);
    setQuery(nextFolder.query || nextFolder.name);
  }

  const memoryList = (items: MemoryNode[]) => (
    <div className="memory-list">
      {items.map((memory) => (
        <article className="memory-item" key={memory.node_id}>
          {editingId === memory.node_id ? (
            <textarea value={editText} onChange={(event) => setEditText(event.target.value)} />
          ) : (
            <>
              <b>{memory.title || "记忆"}</b>
              <p>{memory.content}</p>
              <span>{memory.scene} · 可信度 {Math.round((memory.confidence ?? 0) * 100)}%</span>
            </>
          )}
          <div className="memory-actions">
            {editingId === memory.node_id ? (
              <>
                <button onClick={() => void saveMemory(memory)} disabled={busyId === memory.node_id} title="保存">
                  <Check size={15} />
                </button>
                <button onClick={() => setEditingId(null)} disabled={busyId === memory.node_id} title="取消">
                  <X size={15} />
                </button>
              </>
            ) : (
              <button
                onClick={() => {
                  setEditingId(memory.node_id);
                  setEditText(memory.content);
                }}
                title="编辑"
              >
                <Pencil size={15} />
              </button>
            )}
            <button onClick={() => void removeMemory(memory)} disabled={busyId === memory.node_id} title="删除">
              {busyId === memory.node_id ? <Loader2 className="spin" size={15} /> : <Trash2 size={15} />}
            </button>
          </div>
        </article>
      ))}
      {!items.length && <p className="empty-state">暂无匹配记忆。选择知识库或换个关键词试试。</p>}
    </div>
  );

  return (
    <div className="profile-layout">
      <section className="card profile-hero">
        <div className="profile-main">
          <div className="profile-avatar-lg">{avatarText}</div>
          <div>
            <h2>{profile.user.name}的{profile.user.title}</h2>
            <p>你与知伴共同生活的第 {profile.user.days_together} 天 · 所有记忆都由你拥有与控制</p>
            <div className="chip-row">
              {profile.user.tags.map((tag) => (
                <span key={tag}>{tag}</span>
              ))}
            </div>
            <div className="profile-hero-actions">
              <button className="outline-button" onClick={() => setProfileSection("identity")}>
                <Pencil size={16} />
                编辑资料
              </button>
              <button className="outline-button" onClick={() => setProfileSection("persona")}>
                <UserRound size={16} />
                打开画像
              </button>
            </div>
          </div>
        </div>
        <div className="profile-stat-grid">
          <div><b>{profile.stats.memory_count.toLocaleString()}</b><span>专属长期记忆</span></div>
          <div><b>{profile.stats.milestones}</b><span>成长里程碑</span></div>
          <div><b>{profile.stats.profile_score}%</b><span>画像理解度</span></div>
        </div>
      </section>

      {notice && profileSection !== "overview" && <div className="profile-notice">{notice}</div>}

      {profileSection === "overview" && (
        <section className="profile-overview-grid">
          <div className="profile-col">
            <section className="card persona-card profile-dashboard-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">PERSONA</div>
                  <h2>你的专属画像</h2>
                </div>
                <button className="soft-chip profile-card-action" onClick={() => setProfileSection("persona")}>
                  打开画像库
                </button>
              </div>
              <svg className="persona-chart" viewBox="0 0 300 160">
                <g className="persona-grid-lines">
                  <polygon points="150,14 270,58 225,140 75,140 30,58" />
                  <polygon points="150,38 232,68 202,124 98,124 68,68" />
                  <polygon points="150,61 194,77 178,108 122,108 106,77" />
                  <line x1="150" y1="84" x2="150" y2="14" />
                  <line x1="150" y1="84" x2="270" y2="58" />
                  <line x1="150" y1="84" x2="225" y2="140" />
                  <line x1="150" y1="84" x2="75" y2="140" />
                  <line x1="150" y1="84" x2="30" y2="58" />
                </g>
                <polygon className="persona-fill" points={personaPoints} />
                {profile.persona.map((item, index) => {
                  const angle = -Math.PI / 2 + (index * Math.PI * 2) / profile.persona.length;
                  return (
                    <text key={item.label} x={150 + Math.cos(angle) * 138} y={84 + Math.sin(angle) * 72} textAnchor="middle">
                      {item.label}
                    </text>
                  );
                })}
              </svg>
              <div className="persona-tags">
                {profile.user.tags.slice(0, 4).map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>
            </section>

            <section className="card rules-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">MY RULES</div>
                  <h2>知伴为你总结的做事原则</h2>
                </div>
                <button className="text-action" onClick={() => setProfileSection("persona")}>可编辑</button>
              </div>
              {profile.rules.map((rule, index) => (
                <div className="rule-row" key={rule}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <div>
                    <b>{rule}</b>
                    <p>{index === 0 ? "适用于产品、职业与重要消费决策。" : "AI 会在对应场景温和提醒并给出证据。"}</p>
                  </div>
                </div>
              ))}
            </section>
          </div>

          <div className="profile-col middle">
            <section className="card growth-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">GROWTH TRAJECTORY</div>
                  <h2>你的成长轨迹</h2>
                </div>
                <span className="green-pill">近 90 天 +18%</span>
              </div>
              <svg className="growth-chart" viewBox="0 0 430 175" preserveAspectRatio="none">
                <g className="growth-grid-lines">
                  <line x1="20" y1="35" x2="410" y2="35" />
                  <line x1="20" y1="75" x2="410" y2="75" />
                  <line x1="20" y1="115" x2="410" y2="115" />
                  <line x1="20" y1="145" x2="410" y2="145" />
                </g>
                <path className="area" d="M20 145 L20 118 C55 112 75 125 105 103 S155 87 180 94 S225 57 255 65 S310 44 338 50 S382 24 410 30 L410 145 Z" />
                <path className="line" d="M20 118 C55 112 75 125 105 103 S155 87 180 94 S225 57 255 65 S310 44 338 50 S382 24 410 30" />
                <circle className="growth-marker" cx="338" cy="50" r="5" />
                <path className="dash" d="M20 132 C70 129 90 118 130 122 S190 105 225 110 S285 80 320 86 S380 68 410 73" />
                <g className="growth-axis">
                  <text x="20" y="166">3月</text>
                  <text x="150" y="166">4月</text>
                  <text x="280" y="166">5月</text>
                  <text x="392" y="166">6月</text>
                </g>
              </svg>
              <div className="growth-legend">
                <span><i />综合能力指数</span>
                <span><i />目标进度</span>
              </div>
            </section>

            <section className="card diary-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">OUR DIARY</div>
                  <h2>我和知伴的日记</h2>
                </div>
                <button className="outline-button" onClick={() => setProfileSection("diary")}>
                  <Plus size={17} />
                  写一篇
                </button>
              </div>
              {profile.diary.slice(0, 4).map((item, index) => (
                <button
                  className="diary-row diary-button"
                  key={item.id}
                  onClick={() => {
                    setSelectedDiaryId(item.id);
                    setProfileSection("diary");
                  }}
                >
                  <span>{index === 0 ? <Heart size={15} /> : index === 1 ? <BriefcaseBusiness size={15} /> : <GraduationCap size={15} />}</span>
                  <div>
                    <b>{item.title}</b>
                    <p>{item.summary}</p>
                    <time>{item.time}</time>
                  </div>
                </button>
              ))}
            </section>
          </div>

          <div className="profile-col right">
            <section className="card kb-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">KNOWLEDGE BASE</div>
                  <h2>我的知识库</h2>
                </div>
                <button className="text-action" onClick={() => setProfileSection("knowledge")}>
                  管理
                </button>
              </div>
              <span className="kb-total">{profile.knowledge_base.reduce((sum, item) => sum + item.count, 0)} 个文档</span>
              <div className="folder-grid">
                {profile.knowledge_base.map((folder, index) => (
                  <button className={cx("folder-tile", selectedFolder === folder.name && "active")} key={folder.name} onClick={() => openFolder(folder.name)}>
                    <div className={cx("folder-icon", index === 1 && "blue", index === 2 && "green", index === 3 && "orange")}>
                      {index === 0 ? <BriefcaseBusiness size={17} /> : index === 1 ? <GraduationCap size={17} /> : index === 2 ? <BookOpen size={17} /> : <FolderOpen size={17} />}
                    </div>
                    <b>{folder.name}</b>
                    <span>{folder.description}</span>
                    <em>{folder.count}</em>
                  </button>
                ))}
              </div>
            </section>

            <section className="card privacy-card">
              <div className="card-headline">
                <div>
                  <div className="card-label">MEMORY CONTROL</div>
                  <h2>记忆与隐私控制</h2>
                </div>
                <ShieldCheck size={20} />
              </div>
              {profile.preferences.slice(0, 3).map((item) => (
                <div className="privacy-row" key={item.key}>
                  <div className="privacy-icon">{item.key.includes("sensitive") ? <Lock size={16} /> : item.key.includes("document") ? <FileText size={16} /> : <Brain size={16} />}</div>
                  <div>
                    <b>{item.label}</b>
                    <span>{item.description}</span>
                  </div>
                  <button
                    className={cx("toggle", item.enabled && "on")}
                    onClick={() => void togglePreference(item.key, !item.enabled)}
                    aria-label={`切换${item.label}`}
                  >
                    <i />
                  </button>
                </div>
              ))}
              <p className="privacy-footnote">你的所有画像、记忆与知识资产支持一键查看、纠正、导出和永久删除。</p>
              <button className="memory-center-button" onClick={() => setProfileSection("identity")}>
                进入记忆管理中心
              </button>
            </section>
          </div>
        </section>
      )}

      {profileSection === "identity" && (
        <section className="profile-detail-grid identity-detail-layout">
          <section className="card profile-form-card">
            <div className="card-headline">
              <div>
                <div className="card-label">MY INFO</div>
                <h2>设置我的信息</h2>
              </div>
              <button className="primary-button" onClick={() => void saveUserInfo()}>
                <Check size={16} />
                保存
              </button>
            </div>
            <div className="profile-form">
              <label>
                <span>昵称</span>
                <input value={userDraft.name} onChange={(event) => setUserDraft({ ...userDraft, name: event.target.value })} />
              </label>
              <label>
                <span>档案标题</span>
                <input value={userDraft.title} onChange={(event) => setUserDraft({ ...userDraft, title: event.target.value })} />
              </label>
              <label>
                <span>头像字</span>
                <input value={userDraft.avatar ?? ""} onChange={(event) => setUserDraft({ ...userDraft, avatar: event.target.value })} maxLength={2} />
              </label>
              <label>
                <span>共处天数</span>
                <input
                  type="number"
                  value={userDraft.days_together}
                  onChange={(event) => setUserDraft({ ...userDraft, days_together: Number(event.target.value) || 0 })}
                />
              </label>
              <label className="wide">
                <span>我的标签</span>
                <input value={tagDraft} onChange={(event) => setTagDraft(event.target.value)} placeholder="用顿号或逗号分隔" />
              </label>
            </div>
          </section>

          <section className="card memory-manager">
            <div className="card-headline">
              <div>
                <div className="card-label">MEMORY MANAGER</div>
                <h2>记忆管理中心</h2>
              </div>
            </div>
            <div className="memory-search">
              <Search size={16} />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void refreshMemories();
                }}
                placeholder="搜索全部记忆"
              />
              <button onClick={() => void refreshMemories()}>搜索</button>
            </div>
            {memoryList(memories)}
          </section>

          <section className="card privacy-card">
            <div className="card-headline">
              <div>
                <div className="card-label">MEMORY CONTROL</div>
                <h2>记忆与隐私控制</h2>
              </div>
              <ShieldCheck size={20} />
            </div>
            {profile.preferences.slice(0, 5).map((item) => (
              <div className="privacy-row" key={item.key}>
                <div className="privacy-icon">{item.key.includes("sensitive") ? <Lock size={16} /> : item.key.includes("document") ? <FileText size={16} /> : <Brain size={16} />}</div>
                <div>
                  <b>{item.label}</b>
                  <span>{item.description}</span>
                </div>
                <button
                  className={cx("toggle", item.enabled && "on")}
                  onClick={() => void togglePreference(item.key, !item.enabled)}
                  aria-label={`切换${item.label}`}
                >
                  <i />
                </button>
              </div>
            ))}
          </section>
        </section>
      )}

      {profileSection === "persona" && (
        <PersonaStudio
          profile={profile}
          personaDraft={personaDraft}
          rulesDraft={rulesDraft}
          notice={notice}
          onBack={() => setProfileSection("overview")}
          onPersonaDraftChange={setPersonaDraft}
          onRulesDraftChange={setRulesDraft}
          onSave={() => void savePersonaInfo()}
        />
      )}

      {profileSection === "diary" && (
        <section className="profile-detail-grid diary-detail-layout">
          <section className="card diary-list-card">
            <div className="card-headline">
              <div>
                <div className="card-label">OUR DIARY</div>
                <h2>一篇篇对话日记</h2>
              </div>
            </div>
            {profile.diary.map((item, index) => (
              <button
                className={cx("diary-row diary-button", selectedDiary?.id === item.id && "active")}
                key={item.id}
                onClick={() => setSelectedDiaryId(item.id)}
              >
                <span>{index === 0 ? <Heart size={15} /> : index === 1 ? <BriefcaseBusiness size={15} /> : <GraduationCap size={15} />}</span>
                <div>
                  <b>{item.title}</b>
                  <p>{item.summary}</p>
                  <time>{item.time}</time>
                </div>
              </button>
            ))}
          </section>

          <section className="card diary-reader-card">
            {selectedDiary ? (
              <>
                <div className="card-headline">
                  <div>
                    <div className="card-label">{selectedDiary.time}</div>
                    <h2>{selectedDiary.title}</h2>
                  </div>
                  <div className="button-row">
                    <button className="outline-button" onClick={editSelectedDiary}>
                      <Pencil size={16} />
                      编辑
                    </button>
                    <button className="outline-button danger" onClick={() => void removeSelectedDiary()}>
                      <Trash2 size={16} />
                      删除
                    </button>
                  </div>
                </div>
                <p className="diary-full-text">{selectedDiary.content}</p>
                <div className="chip-row">
                  {selectedDiary.tags.map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>
                <div className="diary-message-list">
                  {selectedDiary.messages.map((message, index) => (
                    <div className={cx("diary-message", message.role === "user" && "user")} key={`${message.role}-${index}`}>
                      <b>{message.role === "user" ? profile.user.name : "知伴"}</b>
                      <p>{message.content}</p>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="empty-state">还没有日记。</p>
            )}
          </section>

          <section className="card diary-compose-card">
            <div className="card-headline">
              <div>
                <div className="card-label">NEW ENTRY</div>
                <h2>{editingDiaryId ? "编辑这篇" : "写一篇"}</h2>
              </div>
              <button className="outline-button" onClick={() => void writeDiary()}>
                <Plus size={17} />
                {editingDiaryId ? "更新" : "保存"}
              </button>
            </div>
            <div className="diary-schedule">
              <label>
                <span>每日自动整理</span>
                <input type="time" value={scheduleTime} onChange={(event) => setScheduleTime(event.target.value)} />
              </label>
              <button className={cx("toggle", scheduleEnabled && "on")} onClick={() => setScheduleEnabled((value) => !value)} title="启用每日整理">
                <i />
              </button>
              <button className="outline-button" onClick={() => void saveDiarySchedule()}>
                <Clock size={16} />
                设置
              </button>
            </div>
            <div className="profile-form single">
              <label>
                <span>标题</span>
                <input value={diaryDraft.title} onChange={(event) => setDiaryDraft({ ...diaryDraft, title: event.target.value })} />
              </label>
              <label>
                <span>摘要</span>
                <input value={diaryDraft.summary} onChange={(event) => setDiaryDraft({ ...diaryDraft, summary: event.target.value })} />
              </label>
              <label>
                <span>标签</span>
                <input value={diaryDraft.tags} onChange={(event) => setDiaryDraft({ ...diaryDraft, tags: event.target.value })} />
              </label>
              <label>
                <span>正文</span>
                <textarea value={diaryDraft.content} onChange={(event) => setDiaryDraft({ ...diaryDraft, content: event.target.value })} />
              </label>
            </div>
          </section>
        </section>
      )}

      {profileSection === "knowledge" && (
        <section className="profile-detail-grid knowledge-detail-layout">
          <section className="card kb-card">
            <div className="card-headline">
              <div>
                <div className="card-label">KNOWLEDGE BASE</div>
                <h2>我的知识库</h2>
              </div>
              <button className="primary-button" onClick={() => void saveKnowledgeFolderInfo()}>
                <Check size={16} />
                保存
              </button>
            </div>
            <div className="folder-grid">
              {profile.knowledge_base.map((folder, index) => (
                <button className={cx("folder-tile", selectedFolder === folder.name && "active")} key={folder.name} onClick={() => openFolder(folder.name)}>
                  <div className={cx("folder-icon", index === 1 && "blue", index === 2 && "green", index === 3 && "orange")}>
                    {index === 0 ? <BriefcaseBusiness size={17} /> : index === 1 ? <GraduationCap size={17} /> : index === 2 ? <BookOpen size={17} /> : <FolderOpen size={17} />}
                  </div>
                  <b>{folder.name}</b>
                  <span>{folder.description}</span>
                  <em>{folder.count}</em>
                </button>
              ))}
            </div>
            <div className="profile-form single knowledge-folder-editor">
              <label>
                <span>知识库名称</span>
                <input value={folderDraft.name} onChange={(event) => setFolderDraft({ ...folderDraft, name: event.target.value })} />
              </label>
              <label>
                <span>描述</span>
                <input value={folderDraft.description} onChange={(event) => setFolderDraft({ ...folderDraft, description: event.target.value })} />
              </label>
              <label>
                <span>文档数量</span>
                <input type="number" min={0} value={folderDraft.count} onChange={(event) => setFolderDraft({ ...folderDraft, count: Number(event.target.value) || 0 })} />
              </label>
              <label>
                <span>检索关键词</span>
                <input value={folderDraft.query ?? ""} onChange={(event) => setFolderDraft({ ...folderDraft, query: event.target.value })} />
              </label>
            </div>
          </section>

          <section className="card knowledge-memory-panel">
            <div className="card-headline">
              <div>
                <div className="card-label">MEMORIES</div>
                <h2>{selectedFolder || "知识库"}的记忆信息</h2>
              </div>
              {folderLoading && <Loader2 className="spin" size={18} />}
            </div>
            {memoryList(folderMemories)}
          </section>

          <section className="card memory-manager">
            <div className="card-headline">
              <div>
                <div className="card-label">SEARCH</div>
                <h2>搜索全部记忆</h2>
              </div>
            </div>
            <div className="memory-search">
              <Search size={16} />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void refreshMemories();
                }}
              />
              <button onClick={() => void refreshMemories()}>搜索</button>
            </div>
            {memoryList(memories)}
          </section>
        </section>
      )}
    </div>
  );
}

