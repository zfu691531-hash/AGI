# Persona Profile UI Kit

![组件预览](./preview.png)

一个受用户画像海报/卡片排版启发的前端组件包。视觉采用柔和配色、插画头像、标签、雷达图和洞察卡片；交互包含搜索、类型筛选、卡片/列表切换、详情联动和打印。

## 目录

- `src/persona-ui.js`：零依赖 Web Components，可直接使用。
- `src/persona-ui.d.ts`：TypeScript 类型。
- `src/react/PersonaBoard.tsx`：React 包装组件。
- `assets/avatars/`：8 张原创 SVG 与 PNG 头像插画，可直接替换。
- `demo/index.html`：模块化示例。
- `demo/standalone.html`：单文件示例，下载后可直接打开。
- `preview.png`：组件预览图。

## 直接使用（任意前端）

```html
<script type="module" src="./src/persona-ui.js"></script>

<persona-board
  title="用户画像库"
  subtitle="以研究洞察为核心的可交互 Persona 组件"
></persona-board>

<script type="module">
  const board = document.querySelector("persona-board");
  board.data = [
    {
      id: "persona-01",
      name: "林夏",
      englishName: "Lina",
      segment: "周末探索者",
      age: 26,
      occupation: "品牌策划",
      city: "杭州",
      quote: "好用是基础，让我愿意分享才算真正打动我。",
      bio: "一句用户背景描述。",
      color: "#ef8b91",
      avatar: "./assets/avatars/avatar-01.svg",
      tags: ["审美驱动", "愿意尝鲜", "重视口碑"],
      metrics: {
        数字熟练度: 88,
        决策速度: 72,
        品牌忠诚: 64,
        社交影响: 86,
        价格敏感: 48
      },
      goals: ["快速发现高质量的新选择"],
      pains: ["评价筛选成本高"],
      needs: ["真实场景内容"],
      channels: ["小红书", "抖音", "微信"],
      scenario: "周五晚规划周末活动。"
    }
  ];

  board.addEventListener("persona-select", (event) => {
    console.log(event.detail);
  });
</script>
```

## React 使用

```tsx
import { PersonaBoard } from "persona-profile-ui-kit/react";

export default function App() {
  return (
    <PersonaBoard
      data={personas}
      title="用户画像库"
      onSelect={(persona) => console.log(persona)}
    />
  );
}
```

## 可配置属性

- `title`：主标题。
- `subtitle`：副标题。
- `density="compact | comfortable"`：卡片密度。
- `data`：Persona 数组属性。
- `persona-select`：切换当前画像时触发的自定义事件。

## 主题变量

```css
persona-board {
  --persona-bg: #f3dfe0;
  --persona-surface: #fffdf8;
  --persona-ink: #153740;
  --persona-muted: #6c7b7f;
  --persona-radius: 32px;
}
```

## 运行 Demo

在项目目录执行：

```bash
python3 -m http.server 8080
```

打开 `http://localhost:8080/demo/`。

## 图片替换

`avatar` 接受任意图片 URL，包括 SVG、PNG、WebP。建议使用透明背景插画，比例接近 1:1。未提供图片时，组件会自动生成文字占位头像。
