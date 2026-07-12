function GuideLink({ pathname, children, onNavigate }: {
  pathname: string;
  children: React.ReactNode;
  onNavigate: (pathname: string) => void;
}) {
  return (
    <a href={pathname} onClick={(event) => {
      event.preventDefault();
      onNavigate(pathname);
    }}>
      {children}
    </a>
  );
}

const articleStyle = {
  width: 'min(760px, 100%)',
  margin: '0 auto',
  lineHeight: 1.75,
} as const;

export function AgentGuidePage({ onNavigate }: { onNavigate: (pathname: string) => void }) {
  return (
    <main className="agent-page">
      <article className="agent-main" style={articleStyle}>
        <header>
          <p style={{ color: 'var(--muted)', marginBottom: '6px' }}>Agent 入门</p>
          <h1 style={{ marginTop: 0 }}>第一次了解 Agent</h1>
          <p>
            Agent 可以理解为一个会按规则协调不同组件的助手。它不只是把一句话交给语言模型——一种理解输入并生成文字的计算能力，
            还要先检查边界、选择路线，必要时取得资料，最后留下便于排查的记录。
          </p>
        </header>

        <section>
          <h2>一次回答怎样完成</h2>
          <p>一条请求会依次经过下面六站。每站职责不同，前一站不会被后一站偷偷替代。</p>
          <ol>
            <li data-testid="answer-step"><strong>请求：</strong>你提出问题，并说明想得到的结果。</li>
            <li data-testid="answer-step"><strong>本地安全门：</strong>代码先检查敏感信息、权限和网络边界；Prompt（交给模型的工作说明）不能关闭这道门。</li>
            <li data-testid="answer-step"><strong>Router：</strong>分诊台根据请求特点选择合适的模型和处理路线。</li>
            <li data-testid="answer-step"><strong>模型、搜索或 Tool：</strong>模型负责理解和组织语言；只有需要新资料或明确动作时，路线才会使用获准的搜索，或使用 Tool（一项用途明确的动作）。</li>
            <li data-testid="answer-step"><strong>回答：</strong>系统把处理结果整理成你看到的文字和来源说明。</li>
            <li data-testid="answer-step"><strong>Trace：</strong>未来的运行记录将说明这次请求走过哪些组件、步骤和版本，方便排查问题。</li>
          </ol>
        </section>

        <section>
          <h2>Prompt 是什么</h2>
          <p>
            Prompt 是交给模型的工作说明，告诉它此刻做什么、遵守哪些表达要求。它像给厨师的点菜单：
            菜单会影响成品，却不能拆掉厨房的门禁。未来 Prompt 将可以按模型、路线、任务或操作流程选择适用范围；
            当前页面只解释已有条目，不会修改负责实际协调请求的运行环境（Runtime）。
          </p>
          <GuideLink pathname="/agent/components/prompt" onNavigate={onNavigate}>查看 Prompt 组件</GuideLink>
        </section>

        <section>
          <h2>Router 是什么</h2>
          <p>
            Router 是请求的分诊台。它像医院先判断来访者需要哪个科室，再选择合适的模型或处理路线。
            Router 会影响去向、速度和成本，但不会绕过本地安全门。
          </p>
          <GuideLink pathname="/agent/components/router/router" onNavigate={onNavigate}>查看 Router 组件</GuideLink>
        </section>

        <section>
          <h2>Tool 和 Skill 有什么不同</h2>
          <p>
            Tool 是一项明确动作，例如查询天气或读取获准内容；Skill 是可版本化的操作手册，
            它会说明完成复杂工作需要哪些输入、步骤、Tool 和失败处理。螺丝刀是一件 Tool，
            按顺序说明怎样组装书架的说明书则是一项 Skill。当前 Tool 仅有只读说明，Skill 仍是规划内容，都不能从本页执行。
          </p>
          <p>
            <GuideLink pathname="/agent/components/tool/tool" onNavigate={onNavigate}>查看 Tool 组件</GuideLink>
            {' · '}
            <GuideLink pathname="/agent/components/skill" onNavigate={onNavigate}>查看 Skill 组件</GuideLink>
          </p>
        </section>

        <section>
          <h2>MCP 是什么</h2>
          <p>
            MCP 是一种让外部服务用统一格式描述工具和数据的连接协议，像通用插座：设备遵循相同接口，
            仍要经过授权和测试才能通电。未来 MCP 将连接本地进程或网络服务，并发现获准工具；当前尚未接入，
            没有连接、测试、发现工具或执行能力。
          </p>
          <GuideLink pathname="/agent/components/mcp" onNavigate={onNavigate}>查看 MCP 组件</GuideLink>
        </section>

        <section>
          <h2>版本为什么重要</h2>
          <p>
            草稿是尚在整理、不会影响正式运行的修改；发布快照是某次发布时冻结下来的完整内容；
            版本是每次快照的身份编号；回滚是未来把正式使用内容恢复到一个已知版本；
            Trace 则会记录一次运行实际用了哪些组件和版本。它们共同回答“改了什么、现在用哪份、出错后怎样查”。
            当前阶段不会创建草稿、发布快照、版本、回滚或 Trace 记录。
          </p>
          <GuideLink pathname="/agent/components/trace/trace" onNavigate={onNavigate}>查看 Trace 组件</GuideLink>
        </section>

        <section aria-labelledby="part-2-limits">
          <h2 id="part-2-limits">当前阶段能做什么</h2>
          <p>
            Part 2 只提供可阅读的组件目录和说明。MCP、事件发生前后用于响应的扩展点 Hook，以及用来编排流程的画布都尚未接入：
            MCP 不能连接外部服务，Hook 不会响应事件，画布也不能编排或运行流程。未来阶段将分别实现连接、自动化和画布能力，并另行测试与验收。
          </p>
          <GuideLink pathname="/agent" onNavigate={onNavigate}>返回全部组件</GuideLink>
        </section>
      </article>
    </main>
  );
}
