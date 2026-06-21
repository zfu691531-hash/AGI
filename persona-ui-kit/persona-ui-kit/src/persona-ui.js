const DEFAULT_PERSONAS = [
  {
    id: "lin-xia",
    name: "林夏",
    englishName: "Lina",
    segment: "周末探索者",
    age: 26,
    occupation: "品牌策划",
    city: "杭州",
    quote: "好用是基础，让我愿意分享才算真正打动我。",
    bio: "工作节奏快，喜欢在周末寻找新鲜体验。购买前会浏览真实评价，也愿意为审美与服务体验支付溢价。",
    color: "#ef8b91",
    avatar: "../assets/avatars/avatar-01.svg",
    tags: ["审美驱动", "愿意尝鲜", "重视口碑"],
    metrics: { 数字熟练度: 88, 决策速度: 72, 品牌忠诚: 64, 社交影响: 86, 价格敏感: 48 },
    goals: ["快速发现高质量的新选择", "把体验分享给朋友", "减少踩雷成本"],
    pains: ["宣传图与真实体验差距大", "评价太多，筛选成本高", "优惠规则复杂"],
    needs: ["真实场景内容", "清晰的比较维度", "收藏与分享功能"],
    channels: ["小红书", "抖音", "微信"],
    scenario: "周五晚规划周末活动时，在多个平台对比内容并向朋友征求意见。"
  },
  {
    id: "zhou-yu",
    name: "周屿",
    englishName: "Evan",
    segment: "品质效率派",
    age: 32,
    occupation: "产品经理",
    city: "上海",
    quote: "信息可以多，但结论必须清楚。",
    bio: "目标明确、时间稀缺，偏好结构化信息与高确定性服务。对流程效率和售后响应非常敏感。",
    color: "#99cdbf",
    avatar: "../assets/avatars/avatar-02.svg",
    tags: ["效率优先", "理性比较", "重视服务"],
    metrics: { 数字熟练度: 94, 决策速度: 81, 品牌忠诚: 73, 社交影响: 42, 价格敏感: 38 },
    goals: ["在十分钟内完成判断", "获得稳定一致的服务", "跨设备继续任务"],
    pains: ["关键参数被营销话术淹没", "流程中断后需要重新填写", "售后入口难找"],
    needs: ["结论先行的信息层级", "自动保存进度", "明确的服务承诺"],
    channels: ["搜索引擎", "知乎", "邮件"],
    scenario: "通勤途中完成初筛，午休时在电脑端做最终比较和下单。"
  },
  {
    id: "chen-qiao",
    name: "陈乔",
    englishName: "Jo",
    segment: "新手研究者",
    age: 22,
    occupation: "研究生",
    city: "武汉",
    quote: "我不是不想选，只是不知道该从哪里开始。",
    bio: "第一次接触该品类，学习意愿强，但容易被术语和复杂参数劝退。依赖教程、榜单和同伴建议。",
    color: "#8299c4",
    avatar: "../assets/avatars/avatar-03.svg",
    tags: ["需要引导", "预算有限", "学习意愿强"],
    metrics: { 数字熟练度: 76, 决策速度: 44, 品牌忠诚: 31, 社交影响: 68, 价格敏感: 83 },
    goals: ["快速建立基础认知", "得到适合新手的推荐", "控制首次尝试成本"],
    pains: ["术语太多", "不知道参数优先级", "担心买错后退换麻烦"],
    needs: ["分步式引导", "新手解释模式", "低风险试用方案"],
    channels: ["B站", "社群", "电商评价"],
    scenario: "边看入门视频边记录候选项，最后把链接发到群里请朋友帮忙确认。"
  },
  {
    id: "su-he",
    name: "苏禾",
    englishName: "Hera",
    segment: "情绪价值型",
    age: 28,
    occupation: "自由插画师",
    city: "成都",
    quote: "一个贴心的小细节，会让我记住很久。",
    bio: "关注品牌表达、视觉氛围与互动温度。决策常由情绪触发，但会用评价验证自己的直觉。",
    color: "#f1c85f",
    avatar: "../assets/avatars/avatar-04.svg",
    tags: ["氛围感", "情感连接", "细节敏感"],
    metrics: { 数字熟练度: 81, 决策速度: 69, 品牌忠诚: 82, 社交影响: 75, 价格敏感: 55 },
    goals: ["获得愉悦且被理解的体验", "找到符合自我表达的产品", "积累长期信任品牌"],
    pains: ["模板化沟通", "视觉与文案不一致", "购买后缺少持续关怀"],
    needs: ["有温度的反馈", "一致的品牌语言", "个性化推荐"],
    channels: ["Instagram", "小红书", "线下活动"],
    scenario: "被一条有共鸣的内容吸引，进入主页了解品牌故事，再查看用户晒单。"
  },
  {
    id: "gu-yan",
    name: "顾言",
    englishName: "Ian",
    segment: "理性决策者",
    age: 38,
    occupation: "咨询顾问",
    city: "北京",
    quote: "让我看到依据，而不是让我相信口号。",
    bio: "经验丰富，习惯用明确标准进行筛选。愿意投入时间做高质量决策，但反感模糊承诺。",
    color: "#8f79a0",
    avatar: "../assets/avatars/avatar-05.svg",
    tags: ["证据导向", "标准明确", "长期价值"],
    metrics: { 数字熟练度: 86, 决策速度: 58, 品牌忠诚: 67, 社交影响: 36, 价格敏感: 46 },
    goals: ["验证关键结论", "评估长期总成本", "保留决策记录"],
    pains: ["缺少数据来源", "比较口径不一致", "历史方案难追溯"],
    needs: ["来源与更新时间", "统一比较框架", "可导出的决策摘要"],
    channels: ["行业报告", "官网", "专业社群"],
    scenario: "先建立评估表，再向供应方索取材料，最后形成可复核的决策记录。"
  },
  {
    id: "cheng-cheng",
    name: "程橙",
    englishName: "Orange",
    segment: "社交分享者",
    age: 25,
    occupation: "活动运营",
    city: "广州",
    quote: "好东西要能一键发给一起做决定的人。",
    bio: "高度依赖朋友与同事的共同决策。擅长组织讨论，但容易被反复转发、版本混乱拖慢。",
    color: "#e9a46f",
    avatar: "../assets/avatars/avatar-06.svg",
    tags: ["共同决策", "分享频繁", "组织者"],
    metrics: { 数字熟练度: 91, 决策速度: 66, 品牌忠诚: 52, 社交影响: 93, 价格敏感: 61 },
    goals: ["高效汇总群体意见", "让链接信息保持一致", "快速推动共识"],
    pains: ["截图和链接散落", "不同人看到的信息不一致", "缺少投票与备注"],
    needs: ["协作清单", "投票和评论", "分享预览可控"],
    channels: ["微信", "飞书", "社群"],
    scenario: "创建候选清单发到群聊，收集意见后统一调整，再提醒关键成员确认。"
  },
  {
    id: "tang-tang",
    name: "唐棠",
    englishName: "Tina",
    segment: "精打细算型",
    age: 34,
    occupation: "行政主管",
    city: "南京",
    quote: "不是只看便宜，而是要知道钱花得值不值。",
    bio: "预算意识强，擅长比较优惠与使用成本。愿意等待合适时机，但讨厌隐藏费用。",
    color: "#70b8b2",
    avatar: "../assets/avatars/avatar-07.svg",
    tags: ["预算意识", "总价比较", "耐心决策"],
    metrics: { 数字熟练度: 72, 决策速度: 47, 品牌忠诚: 61, 社交影响: 49, 价格敏感: 94 },
    goals: ["看清真实到手价", "比较长期使用成本", "不错过合适优惠"],
    pains: ["优惠门槛复杂", "附加费用出现太晚", "价格变化难追踪"],
    needs: ["总价计算器", "价格提醒", "费用明细前置"],
    channels: ["电商平台", "比价工具", "微信群"],
    scenario: "把多个方案加入收藏，等待价格提醒，并在下单前重新核对全部费用。"
  },
  {
    id: "jiang-che",
    name: "江澈",
    englishName: "Chet",
    segment: "重度用户",
    age: 30,
    occupation: "独立开发者",
    city: "深圳",
    quote: "别替我做决定，给我足够的控制权。",
    bio: "高频使用、熟悉高级功能，希望流程可配置、数据可迁移。对性能和细节一致性要求高。",
    color: "#566f98",
    avatar: "../assets/avatars/avatar-08.svg",
    tags: ["高频使用", "高级需求", "控制感"],
    metrics: { 数字熟练度: 99, 决策速度: 77, 品牌忠诚: 79, 社交影响: 57, 价格敏感: 41 },
    goals: ["缩短重复操作", "建立个人工作流", "迁移和复用数据"],
    pains: ["批量操作缺失", "默认设置无法关闭", "导出格式受限"],
    needs: ["快捷键与批处理", "高级自定义", "开放导入导出"],
    channels: ["GitHub", "文档", "技术社区"],
    scenario: "先阅读更新日志和文档，再用真实数据测试边界，最后决定是否迁移主流程。"
  }
];

const ICONS = {
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"></circle><path d="m16 16 4 4"></path></svg>',
  location: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s6-5.2 6-11a6 6 0 1 0-12 0c0 5.8 6 11 6 11Z"></path><circle cx="12" cy="10" r="2"></circle></svg>',
  briefcase: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="7" width="18" height="13" rx="2"></rect><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"></path></svg>',
  age: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"></circle><path d="M4.5 21a7.5 7.5 0 0 1 15 0"></path></svg>',
  print: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path><rect x="6" y="14" width="12" height="7"></rect></svg>',
  grid: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"></rect><rect x="14" y="3" width="7" height="7" rx="1"></rect><rect x="3" y="14" width="7" height="7" rx="1"></rect><rect x="14" y="14" width="7" height="7" rx="1"></rect></svg>',
  list: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h13M8 12h13M8 18h13"></path><circle cx="3.5" cy="6" r="1"></circle><circle cx="3.5" cy="12" r="1"></circle><circle cx="3.5" cy="18" r="1"></circle></svg>',
  arrow: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 18 6-6-6-6"></path></svg>',
  quote: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 11H5.5A3.5 3.5 0 0 0 2 14.5V18h7v-7Zm13 0h-3.5a3.5 3.5 0 0 0-3.5 3.5V18h7v-7Z"></path></svg>'
};

function icon(name) {
  return `<span class="icon">${ICONS[name] || ""}</span>`;
}

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function clamp(value, min = 0, max = 100) {
  const number = Number(value);
  if (Number.isNaN(number)) return min;
  return Math.min(max, Math.max(min, number));
}

function resolveAsset(url) {
  if (!url) return "";
  try {
    return new URL(url, document.baseURI).href;
  } catch {
    return url;
  }
}

function fallbackAvatar(persona, size = 220) {
  const initials = [...(persona?.name || "用户")].slice(-2).join("");
  const color = persona?.color || "#8299c4";
  return `
    <svg class="fallback-avatar" width="${size}" height="${size}" viewBox="0 0 220 220" role="img" aria-label="${escapeHtml(persona?.name || "用户")}头像">
      <defs>
        <pattern id="dots-${escapeHtml(persona?.id || "default")}" width="18" height="18" patternUnits="userSpaceOnUse">
          <circle cx="3" cy="3" r="1.5" fill="rgba(20,42,52,.12)"></circle>
        </pattern>
      </defs>
      <rect width="220" height="220" rx="52" fill="${escapeHtml(color)}"></rect>
      <rect width="220" height="220" rx="52" fill="url(#dots-${escapeHtml(persona?.id || "default")})"></rect>
      <circle cx="110" cy="96" r="46" fill="#f7d8bd"></circle>
      <path d="M61 93c2-46 25-65 51-65 33 0 52 22 50 69-17-18-34-24-51-24-15 0-32 7-50 20Z" fill="#153d49"></path>
      <path d="M49 220c4-55 28-82 61-82 37 0 61 29 63 82H49Z" fill="#173f4b"></path>
      <circle cx="93" cy="98" r="3.5" fill="#173f4b"></circle>
      <circle cx="127" cy="98" r="3.5" fill="#173f4b"></circle>
      <path d="M97 119c8 7 18 7 26 0" fill="none" stroke="#a55555" stroke-width="4" stroke-linecap="round"></path>
      <text x="110" y="185" text-anchor="middle" font-family="ui-sans-serif, system-ui" font-size="26" font-weight="800" fill="#fff">${escapeHtml(initials)}</text>
    </svg>`;
}

function avatarMarkup(persona, className = "") {
  const src = persona.avatar ? resolveAsset(persona.avatar) : "";
  if (!src) return `<div class="avatar ${className}" data-persona-avatar="${escapeHtml(persona.id || "")}">${fallbackAvatar(persona)}</div>`;
  return `<div class="avatar ${className}" data-persona-avatar="${escapeHtml(persona.id || "")}"><img src="${escapeHtml(src)}" alt="${escapeHtml(persona.name)}的插画头像" loading="lazy"></div>`;
}

function radarSvg(metrics, color = "#ef8b91") {
  const entries = Object.entries(metrics || {}).slice(0, 5);
  if (!entries.length) return "";
  const center = 90;
  const radius = 62;
  const pointsForLevel = (level) => entries.map((_, index) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
    return `${center + Math.cos(angle) * radius * level},${center + Math.sin(angle) * radius * level}`;
  }).join(" ");
  const dataPoints = entries.map(([, value], index) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
    const amount = clamp(value) / 100;
    return `${center + Math.cos(angle) * radius * amount},${center + Math.sin(angle) * radius * amount}`;
  }).join(" ");
  const axes = entries.map((_, index) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
    return `<line x1="${center}" y1="${center}" x2="${center + Math.cos(angle) * radius}" y2="${center + Math.sin(angle) * radius}"></line>`;
  }).join("");
  const labels = entries.map(([label], index) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / entries.length;
    const x = center + Math.cos(angle) * (radius + 24);
    const y = center + Math.sin(angle) * (radius + 18);
    const anchor = x < center - 8 ? "end" : x > center + 8 ? "start" : "middle";
    return `<text x="${x}" y="${y}" text-anchor="${anchor}" dominant-baseline="middle">${escapeHtml(label)}</text>`;
  }).join("");
  return `
    <svg class="radar" viewBox="0 0 180 180" role="img" aria-label="用户特征雷达图">
      <g class="radar-grid">
        <polygon points="${pointsForLevel(.33)}"></polygon>
        <polygon points="${pointsForLevel(.66)}"></polygon>
        <polygon points="${pointsForLevel(1)}"></polygon>
        ${axes}
      </g>
      <polygon class="radar-data" points="${dataPoints}" style="--radar-color:${escapeHtml(color)}"></polygon>
      ${labels}
    </svg>`;
}

function metricBars(metrics, color) {
  return Object.entries(metrics || {}).slice(0, 5).map(([label, value]) => `
    <div class="metric-row">
      <div class="metric-label"><span>${escapeHtml(label)}</span><strong>${clamp(value)}</strong></div>
      <div class="metric-track"><span style="width:${clamp(value)}%;background:${escapeHtml(color)}"></span></div>
    </div>`).join("");
}

function itemList(items, emptyText = "暂无数据") {
  if (!Array.isArray(items) || !items.length) return `<p class="empty">${emptyText}</p>`;
  return `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`;
}

class PersonaCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
  }

  set data(value) {
    this._data = value;
    this.render();
  }

  get data() {
    return this._data;
  }

  connectedCallback() {
    if (!this._data) {
      const raw = this.getAttribute("data-persona");
      if (raw) {
        try { this._data = JSON.parse(raw); } catch { this._data = null; }
      }
    }
    this.render();
  }

  render() {
    const p = this._data;
    if (!this.shadowRoot || !p) return;
    const color = p.color || "#ef8b91";
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;font-family:Inter,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;color:#18333c}
        *{box-sizing:border-box}
        button{font:inherit}
        .card{position:relative;min-height:380px;border:1px solid rgba(24,51,60,.1);border-radius:28px;overflow:hidden;background:${color};box-shadow:0 18px 44px rgba(57,49,52,.16);padding:22px;cursor:pointer;isolation:isolate;transition:transform .22s ease,box-shadow .22s ease}
        .card:hover{transform:translateY(-5px);box-shadow:0 24px 58px rgba(57,49,52,.22)}
        .card:focus-visible{outline:4px solid rgba(24,51,60,.25);outline-offset:3px}
        .card:before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 85% 15%,rgba(255,255,255,.4),transparent 34%),linear-gradient(180deg,rgba(255,255,255,.18),transparent 46%);z-index:-1}
        .eyebrow{font-size:11px;letter-spacing:.14em;text-transform:uppercase;font-weight:800;opacity:.78}
        .name{display:inline-flex;background:#132f38;color:#fff;border-radius:999px;padding:7px 12px;margin-top:10px;font-size:12px;font-weight:800}
        h3{font-size:31px;margin:17px 0 2px;line-height:1}.segment{font-size:13px;font-weight:750;margin:0;opacity:.78}.quote{max-width:70%;font-size:14px;line-height:1.6;margin:18px 0 0;font-weight:650}
        .tags{display:flex;gap:7px;flex-wrap:wrap;position:absolute;left:22px;right:22px;bottom:18px;z-index:2}.tag{background:rgba(255,255,255,.64);backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.6);font-size:11px;font-weight:750;border-radius:999px;padding:7px 10px}
        .avatar{position:absolute;right:-8px;bottom:32px;width:205px;height:205px;display:flex;align-items:flex-end;justify-content:flex-end}.avatar img,.avatar svg{width:100%;height:100%;object-fit:contain;filter:drop-shadow(0 16px 18px rgba(31,46,54,.18))}
        .arrow{position:absolute;right:19px;top:19px;width:34px;height:34px;border-radius:50%;display:grid;place-items:center;background:rgba(255,255,255,.58)}
        .icon{display:inline-flex;width:18px;height:18px}.icon svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
      </style>
      <article class="card" role="button" tabindex="0" aria-label="查看${escapeHtml(p.name)}的用户画像">
        <span class="arrow">${icon("arrow")}</span>
        <div class="eyebrow">User Persona · ${escapeHtml(p.englishName || "Profile")}</div>
        <div class="name">${escapeHtml(p.name)}</div>
        <h3>${escapeHtml(p.segment || "用户类型")}</h3>
        <p class="segment">${escapeHtml(p.occupation || "")} · ${escapeHtml(p.city || "")}</p>
        <p class="quote">“${escapeHtml(p.quote || "")}”</p>
        ${avatarMarkup(p)}
        <div class="tags">${(p.tags || []).slice(0, 3).map(tag => `<span class="tag">${escapeHtml(tag)}</span>`).join("")}</div>
      </article>`;
    const card = this.shadowRoot.querySelector(".card");
    this.shadowRoot.querySelector(".avatar img")?.addEventListener("error", (event) => {
      event.currentTarget.parentElement.innerHTML = fallbackAvatar(p);
    }, { once: true });
    const emit = () => this.dispatchEvent(new CustomEvent("persona-open", { bubbles: true, composed: true, detail: p }));
    card?.addEventListener("click", emit);
    card?.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); emit(); }
    });
  }
}

class PersonaBoard extends HTMLElement {
  static get observedAttributes() { return ["title", "subtitle", "density"]; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = DEFAULT_PERSONAS;
    this._selectedId = DEFAULT_PERSONAS[0].id;
    this._query = "";
    this._segment = "全部";
    this._view = "grid";
  }

  set data(value) {
    if (!Array.isArray(value)) throw new TypeError("persona-board.data 必须是数组");
    this._data = value;
    if (!value.some(item => item.id === this._selectedId)) this._selectedId = value[0]?.id || null;
    this.render();
  }

  get data() { return this._data; }

  connectedCallback() {
    const raw = this.getAttribute("data-personas");
    if (raw) {
      try { this._data = JSON.parse(raw); } catch { /* keep defaults */ }
    }
    this.render();
  }

  attributeChangedCallback() {
    if (this.isConnected) this.render();
  }

  get filteredData() {
    const query = this._query.trim().toLowerCase();
    return this._data.filter((p) => {
      const segmentMatch = this._segment === "全部" || p.segment === this._segment;
      const haystack = [p.name, p.englishName, p.segment, p.occupation, p.city, ...(p.tags || [])].join(" ").toLowerCase();
      return segmentMatch && (!query || haystack.includes(query));
    });
  }

  render() {
    if (!this.shadowRoot) return;
    const title = this.getAttribute("title") || "用户画像库";
    const subtitle = this.getAttribute("subtitle") || "把研究结论变成可浏览、可筛选、可复用的组件";
    const density = this.getAttribute("density") || "comfortable";
    const data = this.filteredData;
    const selected = this._data.find(item => item.id === this._selectedId) || data[0] || this._data[0];
    const segments = ["全部", ...new Set(this._data.map(item => item.segment).filter(Boolean))];

    this.shadowRoot.innerHTML = `
      <style>
        :host{
          --persona-bg:#f3dfe0;
          --persona-surface:#fffdf8;
          --persona-ink:#153740;
          --persona-muted:#6c7b7f;
          --persona-line:rgba(21,55,64,.11);
          --persona-radius:32px;
          display:block;
          color:var(--persona-ink);
          font-family:Inter,"PingFang SC","Microsoft YaHei",system-ui,-apple-system,sans-serif;
        }
        *{box-sizing:border-box}
        button,input{font:inherit}
        button{color:inherit}
        .shell{min-height:760px;background:var(--persona-bg);border-radius:40px;padding:clamp(18px,3vw,44px);overflow:hidden;position:relative}
        .shell:before{content:"";position:absolute;width:380px;height:380px;border-radius:50%;background:rgba(255,255,255,.24);right:-160px;top:-200px;pointer-events:none}
        .app{position:relative;max-width:1440px;margin:auto;background:var(--persona-surface);border:1px solid rgba(255,255,255,.62);border-radius:var(--persona-radius);box-shadow:0 28px 90px rgba(69,53,58,.18);overflow:hidden}
        .header{display:grid;grid-template-columns:1fr auto;gap:24px;align-items:end;padding:clamp(24px,3vw,40px);border-bottom:1px solid var(--persona-line);background:linear-gradient(180deg,#fff,#fffdf8)}
        .kicker{display:flex;align-items:center;gap:10px;font-size:11px;font-weight:900;letter-spacing:.14em;text-transform:uppercase;color:#c55b68}.kicker:before{content:"";width:34px;height:3px;background:#c55b68;border-radius:99px}
        h1{font-size:clamp(32px,4.2vw,58px);line-height:.96;margin:13px 0 14px;letter-spacing:-.055em}.subtitle{margin:0;max-width:680px;color:var(--persona-muted);line-height:1.7;font-size:14px}
        .header-meta{display:grid;grid-template-columns:repeat(2,minmax(88px,1fr));gap:10px}.meta-box{border:1px solid var(--persona-line);border-radius:20px;padding:14px 16px;background:#fff}.meta-box strong{font-size:24px;display:block}.meta-box span{font-size:11px;color:var(--persona-muted)}
        .toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:18px clamp(24px,3vw,40px);border-bottom:1px solid var(--persona-line);background:#fff}
        .search{min-width:240px;flex:1;display:flex;align-items:center;gap:10px;background:#f6f3ed;border:1px solid transparent;border-radius:16px;padding:0 14px}.search:focus-within{border-color:rgba(21,55,64,.28);background:#fff}.search input{width:100%;height:44px;border:0;outline:0;background:transparent;color:var(--persona-ink)}
        .icon{display:inline-flex;width:18px;height:18px}.icon svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
        .filters{display:flex;gap:8px;overflow:auto;max-width:100%;scrollbar-width:none}.filters::-webkit-scrollbar{display:none}.chip,.icon-btn{border:1px solid var(--persona-line);background:#fff;border-radius:999px;min-height:42px;padding:0 14px;font-size:12px;font-weight:750;cursor:pointer;white-space:nowrap}.chip:hover,.icon-btn:hover{background:#f6f3ed}.chip.active{background:var(--persona-ink);color:#fff;border-color:var(--persona-ink)}
        .view-switch{display:flex;border:1px solid var(--persona-line);border-radius:14px;padding:4px;background:#f6f3ed}.icon-btn{display:grid;place-items:center;border:0;border-radius:10px;min-width:34px;min-height:34px;padding:0;background:transparent}.icon-btn.active{background:#fff;box-shadow:0 4px 12px rgba(21,55,64,.09)}
        .main{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(350px,.9fr);min-height:600px}
        .library{padding:clamp(22px,3vw,36px);border-right:1px solid var(--persona-line);background:#faf8f3}.section-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.section-head h2{margin:0;font-size:18px}.section-head span{font-size:12px;color:var(--persona-muted)}
        .cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:${density === "compact" ? "12px" : "18px"}}
        .cards.list{grid-template-columns:1fr}.cards.list .persona-card{min-height:0}.persona-card{position:relative;min-height:${density === "compact" ? "310px" : "360px"};border:1px solid rgba(21,55,64,.08);border-radius:26px;overflow:hidden;padding:22px;cursor:pointer;isolation:isolate;transition:transform .2s ease,box-shadow .2s ease}.persona-card:hover{transform:translateY(-4px);box-shadow:0 18px 34px rgba(47,47,47,.15)}.persona-card.selected{outline:3px solid rgba(21,55,64,.2);outline-offset:2px}.persona-card:focus-visible{outline:3px solid var(--persona-ink);outline-offset:3px}
        .persona-card:before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 84% 14%,rgba(255,255,255,.44),transparent 30%),linear-gradient(180deg,rgba(255,255,255,.18),transparent 50%);z-index:-1}.persona-number{font-size:11px;font-weight:900;letter-spacing:.12em;opacity:.68}.persona-name{display:inline-flex;margin-top:9px;background:#153740;color:#fff;border-radius:999px;padding:7px 11px;font-size:11px;font-weight:850}.persona-card h3{font-size:26px;line-height:1.05;margin:16px 0 6px;max-width:70%}.persona-sub{font-size:12px;opacity:.75;font-weight:700}.persona-quote{font-size:13px;line-height:1.55;font-weight:650;max-width:61%;margin-top:15px}.persona-card .avatar{position:absolute;width:190px;height:190px;right:-4px;bottom:25px}.persona-card .avatar img,.persona-card .avatar svg{width:100%;height:100%;object-fit:contain;filter:drop-shadow(0 13px 18px rgba(31,46,54,.16))}.persona-tags{position:absolute;left:20px;right:18px;bottom:18px;display:flex;gap:6px;flex-wrap:wrap;z-index:2}.persona-tags span{padding:6px 9px;border-radius:999px;background:rgba(255,255,255,.63);border:1px solid rgba(255,255,255,.62);font-size:10px;font-weight:800;backdrop-filter:blur(8px)}
        .cards.list .persona-card{min-height:215px}.cards.list .persona-card .avatar{width:170px;height:170px}.cards.list .persona-card h3{max-width:74%}.cards.list .persona-tags{right:190px}
        .empty-state{display:grid;place-items:center;text-align:center;min-height:380px;border:1px dashed rgba(21,55,64,.2);border-radius:24px;color:var(--persona-muted);padding:30px}
        .detail{position:relative;padding:clamp(24px,3vw,38px);background:#fff;overflow:hidden}.detail:before{content:"";position:absolute;width:220px;height:220px;border-radius:50%;right:-80px;top:-80px;background:var(--detail-color);opacity:.18}.detail > *{position:relative}.detail-top{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}.detail-label{font-size:10px;font-weight:900;letter-spacing:.14em;text-transform:uppercase;color:var(--persona-muted)}.detail h2{font-size:34px;line-height:1;margin:10px 0 6px}.detail-segment{font-size:14px;font-weight:750;color:var(--persona-muted)}.detail-avatar{width:112px;height:112px;flex:0 0 auto}.detail-avatar img,.detail-avatar svg{width:100%;height:100%;object-fit:contain}.facts{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}.fact{display:inline-flex;align-items:center;gap:6px;background:#f7f4ee;border-radius:12px;padding:9px 11px;font-size:11px;font-weight:750}.fact .icon{width:14px;height:14px}.detail-quote{position:relative;margin:0 0 22px;padding:18px 18px 18px 46px;border-radius:18px;background:color-mix(in srgb,var(--detail-color) 14%,#fff);font-size:15px;line-height:1.65;font-weight:720}.detail-quote>.icon{position:absolute;left:16px;top:18px;color:var(--detail-color);width:20px;height:20px}.bio{font-size:13px;line-height:1.75;color:#50656c;margin:0 0 22px}.tabs{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin:0 0 20px}.tab{border:1px solid var(--persona-line);background:#fff;border-radius:11px;padding:10px 6px;font-size:11px;font-weight:800;cursor:pointer}.tab.active{background:var(--persona-ink);color:#fff;border-color:var(--persona-ink)}.tab-panel{min-height:230px}.insight-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.panel{border:1px solid var(--persona-line);border-radius:20px;padding:17px;background:#fff}.panel h3{font-size:13px;margin:0 0 12px}.panel ul{padding:0;margin:0;list-style:none}.panel li{position:relative;padding-left:14px;font-size:12px;line-height:1.55;margin:8px 0;color:#50656c}.panel li:before{content:"";position:absolute;width:5px;height:5px;border-radius:50%;left:0;top:.55em;background:var(--detail-color)}.empty{font-size:12px;color:var(--persona-muted)}
        .metrics-layout{display:grid;grid-template-columns:180px 1fr;gap:18px;align-items:center}.radar{width:100%;height:auto;overflow:visible}.radar-grid polygon,.radar-grid line{fill:none;stroke:rgba(21,55,64,.13);stroke-width:1}.radar-data{fill:color-mix(in srgb,var(--radar-color) 25%,transparent);stroke:var(--radar-color);stroke-width:2}.radar text{font-size:8px;fill:#6c7b7f}.metric-row{margin:10px 0}.metric-label{display:flex;justify-content:space-between;gap:8px;font-size:10px;margin-bottom:5px}.metric-label strong{font-size:10px}.metric-track{height:7px;border-radius:99px;background:#edf0ec;overflow:hidden}.metric-track span{display:block;height:100%;border-radius:inherit}.channel-list{display:flex;gap:8px;flex-wrap:wrap}.channel{border:1px solid var(--persona-line);border-radius:999px;padding:8px 11px;font-size:11px;font-weight:750;background:#faf8f3}.scenario{font-size:13px;line-height:1.75;color:#50656c;margin:0}.detail-footer{margin-top:18px;padding-top:16px;border-top:1px solid var(--persona-line);display:flex;justify-content:space-between;gap:12px;align-items:center}.detail-footer small{font-size:10px;color:var(--persona-muted)}.print-btn{display:inline-flex;align-items:center;gap:7px;border:0;background:var(--persona-ink);color:#fff;border-radius:12px;padding:10px 13px;font-size:11px;font-weight:800;cursor:pointer}
        @media(max-width:1040px){.main{grid-template-columns:1fr}.library{border-right:0;border-bottom:1px solid var(--persona-line)}.detail{min-height:0}.header{grid-template-columns:1fr}.header-meta{max-width:260px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.detail{display:grid;grid-template-columns:1fr 1fr;gap:22px}.detail-top,.facts,.detail-quote,.bio,.tabs,.tab-panel,.detail-footer{grid-column:1/-1}}
        @media(max-width:680px){.shell{padding:0;border-radius:0}.app{border-radius:0}.header{padding:24px}.toolbar{padding:14px 18px}.view-switch{display:none}.library{padding:18px}.cards,.cards.list{grid-template-columns:1fr}.persona-card{min-height:330px}.header-meta{grid-template-columns:1fr 1fr}.detail{display:block;padding:24px}.insight-grid,.metrics-layout{grid-template-columns:1fr}.radar{max-width:210px;margin:auto}.filters{order:3;width:100%}.search{min-width:100%}}
        @media print{.shell{background:#fff;padding:0}.app{box-shadow:none;border:0}.header,.toolbar,.detail{display:none}.main{display:block}.library{padding:0;border:0;background:#fff}.section-head{display:none}.cards,.cards.list{grid-template-columns:repeat(2,1fr);gap:12mm}.persona-card,.cards.list .persona-card{break-inside:avoid;min-height:120mm;box-shadow:none}.persona-card:hover{transform:none}}
      </style>
      <section class="shell">
        <div class="app">
          <header class="header">
            <div>
              <div class="kicker">Persona Design System</div>
              <h1>${escapeHtml(title)}</h1>
              <p class="subtitle">${escapeHtml(subtitle)}</p>
            </div>
            <div class="header-meta" aria-label="画像统计">
              <div class="meta-box"><strong>${this._data.length}</strong><span>Persona Profiles</span></div>
              <div class="meta-box"><strong>${segments.length - 1}</strong><span>User Segments</span></div>
            </div>
          </header>
          <div class="toolbar">
            <label class="search">${icon("search")}<input type="search" value="${escapeHtml(this._query)}" placeholder="搜索姓名、职业、城市或标签" aria-label="搜索用户画像"></label>
            <div class="filters" role="tablist" aria-label="用户类型筛选">
              ${segments.map(segment => `<button class="chip ${segment === this._segment ? "active" : ""}" data-segment="${escapeHtml(segment)}">${escapeHtml(segment)}</button>`).join("")}
            </div>
            <div class="view-switch" aria-label="视图切换">
              <button class="icon-btn ${this._view === "grid" ? "active" : ""}" data-view="grid" aria-label="卡片视图">${icon("grid")}</button>
              <button class="icon-btn ${this._view === "list" ? "active" : ""}" data-view="list" aria-label="列表视图">${icon("list")}</button>
            </div>
          </div>
          <main class="main">
            <section class="library">
              <div class="section-head"><h2>画像卡片</h2><span>显示 ${data.length} / ${this._data.length}</span></div>
              ${data.length ? `<div class="cards ${this._view}">${data.map((p, index) => this.cardTemplate(p, index)).join("")}</div>` : `<div class="empty-state"><div><strong>没有匹配的用户画像</strong><p>换一个关键词或清除筛选条件。</p></div></div>`}
            </section>
            ${selected ? this.detailTemplate(selected) : ""}
          </main>
        </div>
      </section>`;

    this.bindEvents();
  }

  cardTemplate(p, index) {
    return `
      <article class="persona-card ${p.id === this._selectedId ? "selected" : ""}" data-id="${escapeHtml(p.id)}" style="background:${escapeHtml(p.color || "#ef8b91")}" role="button" tabindex="0" aria-pressed="${p.id === this._selectedId}">
        <div class="persona-number">${String(index + 1).padStart(2, "0")} / USER PERSONA</div>
        <span class="persona-name">${escapeHtml(p.name)} · ${escapeHtml(p.englishName || "")}</span>
        <h3>${escapeHtml(p.segment || "用户类型")}</h3>
        <div class="persona-sub">${escapeHtml(p.occupation || "")} · ${escapeHtml(p.city || "")}</div>
        <p class="persona-quote">“${escapeHtml(p.quote || "")}”</p>
        ${avatarMarkup(p)}
        <div class="persona-tags">${(p.tags || []).slice(0, 3).map(tag => `<span>${escapeHtml(tag)}</span>`).join("")}</div>
      </article>`;
  }

  detailTemplate(p) {
    const tab = this._activeTab || "insights";
    const tabPanel = tab === "metrics"
      ? `<div class="metrics-layout"><div>${radarSvg(p.metrics, p.color)}</div><div>${metricBars(p.metrics, p.color)}</div></div>`
      : tab === "journey"
        ? `<div class="panel"><h3>典型场景 · Context</h3><p class="scenario">${escapeHtml(p.scenario || "暂无场景描述")}</p><h3 style="margin-top:18px">常用渠道 · Channels</h3><div class="channel-list">${(p.channels || []).map(item => `<span class="channel">${escapeHtml(item)}</span>`).join("")}</div></div>`
        : `<div class="insight-grid"><div class="panel"><h3>核心目标 · Goals</h3>${itemList(p.goals)}</div><div class="panel"><h3>主要痛点 · Pains</h3>${itemList(p.pains)}</div><div class="panel" style="grid-column:1/-1"><h3>关键需求 · Needs</h3>${itemList(p.needs)}</div></div>`;

    return `
      <aside class="detail" style="--detail-color:${escapeHtml(p.color || "#ef8b91")}">
        <div class="detail-top">
          <div><div class="detail-label">Selected Persona</div><h2>${escapeHtml(p.name)}</h2><div class="detail-segment">${escapeHtml(p.segment)} · ${escapeHtml(p.englishName || "")}</div></div>
          ${avatarMarkup(p, "detail-avatar")}
        </div>
        <div class="facts">
          <span class="fact">${icon("age")} ${escapeHtml(p.age || "-")} 岁</span>
          <span class="fact">${icon("briefcase")} ${escapeHtml(p.occupation || "-")}</span>
          <span class="fact">${icon("location")} ${escapeHtml(p.city || "-")}</span>
        </div>
        <blockquote class="detail-quote">${icon("quote")}“${escapeHtml(p.quote || "")}”</blockquote>
        <p class="bio">${escapeHtml(p.bio || "")}</p>
        <div class="tabs" role="tablist">
          <button class="tab ${tab === "insights" ? "active" : ""}" data-tab="insights">洞察</button>
          <button class="tab ${tab === "metrics" ? "active" : ""}" data-tab="metrics">特征数据</button>
          <button class="tab ${tab === "journey" ? "active" : ""}" data-tab="journey">场景渠道</button>
        </div>
        <div class="tab-panel">${tabPanel}</div>
        <div class="detail-footer"><small>点击左侧卡片切换画像 · 支持键盘操作</small><button class="print-btn" data-action="print">${icon("print")}打印画像</button></div>
      </aside>`;
  }

  bindEvents() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-persona-avatar] img").forEach((image) => image.addEventListener("error", (event) => {
      const holder = event.currentTarget.parentElement;
      const persona = this._data.find(item => item.id === holder.dataset.personaAvatar);
      holder.innerHTML = fallbackAvatar(persona || { id: "fallback", name: "用户" });
    }, { once: true }));
    root.querySelector("input[type=search]")?.addEventListener("input", (event) => {
      this._query = event.target.value;
      this.render();
      requestAnimationFrame(() => {
        const input = this.shadowRoot.querySelector("input[type=search]");
        input?.focus();
        input?.setSelectionRange(this._query.length, this._query.length);
      });
    });
    root.querySelectorAll("[data-segment]").forEach((button) => button.addEventListener("click", () => {
      this._segment = button.dataset.segment;
      this.render();
    }));
    root.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => {
      this._view = button.dataset.view;
      this.render();
    }));
    root.querySelectorAll("[data-id]").forEach((card) => {
      const select = () => {
        this._selectedId = card.dataset.id;
        const persona = this._data.find(item => item.id === this._selectedId);
        this.render();
        this.dispatchEvent(new CustomEvent("persona-select", { detail: persona, bubbles: true, composed: true }));
      };
      card.addEventListener("click", select);
      card.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
      });
    });
    root.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", () => {
      this._activeTab = button.dataset.tab;
      this.render();
    }));
    root.querySelector("[data-action=print]")?.addEventListener("click", () => window.print());
  }
}

if (!customElements.get("persona-card")) customElements.define("persona-card", PersonaCard);
if (!customElements.get("persona-board")) customElements.define("persona-board", PersonaBoard);

export { DEFAULT_PERSONAS, PersonaBoard, PersonaCard };
