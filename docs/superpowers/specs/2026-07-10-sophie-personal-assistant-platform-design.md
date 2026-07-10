# Sophie Personal Assistant Platform Design

Date: 2026-07-10

Status: Awaiting user review

## 1. Document Purpose

This document preserves the product and engineering decisions agreed during the Sophie platform discussion. It is the durable context for future module designs and implementation plans.

It is not a detailed implementation plan. Each major module will receive its own design and executable plan after this document is reviewed and approved.

The project master plan remains the authority for stage status. This document explains the refined product direction and the reasoning behind the next stages.

## 2. Product Definition

Sophie is a local-first, personalized macOS computer assistant for ordinary users rather than an engineering-oriented agent framework.

The intended user should not need to understand AI models, YAML, JSON, Markdown configuration, MCP server parameters, hook lifecycles, tool schemas, or command-line setup. The user describes a goal in ordinary language, and Sophie helps generate, validate, preview, and activate the required configuration through a graphical interface.

Sophie combines five product roles:

1. Conversation assistant: chat, question answering, writing, translation, and summarization.
2. Information assistant: weather, news, web research, document understanding, and source-based answers.
3. Computer assistant: applications, Finder, files, windows, browsers, and macOS actions.
4. Office assistant: messages, email, calendar, tasks, reminders, documents, and repeatable workflows.
5. Personal assistant: long-term preferences, people, projects, habits, personality, and proactive routines.

The product difference is not a new agent loop. The difference is turning mature agent capabilities into an accessible, personalized, observable, and locally controlled product.

## 3. Confirmed Strategic Decisions

The following decisions are approved as the basis for further design:

- Hermes Agent is the preferred primary agent runtime.
- Sophie owns the product interface, control plane, model-routing policy, local integration, and user experience.
- OpenClaw remains an important architecture and ecosystem reference rather than a second equal runtime.
- OpenAI Codex remains a reference for tasks, threads, tools, skills, connectors, hooks, approvals, progress visibility, and verified workflows.
- Only one primary agent runtime should control a task. Sophie must not create two competing routing, memory, task, and tool-execution systems.
- Third-party frameworks are integrated through stable APIs, plugins, adapters, MCP, ACP, or independent services. Their source is not copied throughout the Sophie business packages.
- Development is driven by user-visible capabilities and real macOS acceptance rather than internal module completion.
- Current development uses a permissive single-user developer mode. Comprehensive security hardening is deferred, while a small set of hard-to-retrofit safeguards remains.
- The current local `qwen3:8b` model handles bounded and privacy-sensitive tasks. Strong cloud models handle complex reasoning and natural conversation when the request may leave the device.
- A future training loop will improve a local model using reviewed, sanitized task data collected during real use.

## 4. Target User Experience

### 4.1 Natural-Language Configuration

A user should be able to say:

> Every weekday morning, summarize my important messages and prepare replies, but do not send anything without asking me.

Sophie translates this goal into a draft containing:

- an event or schedule trigger;
- the necessary message or email connector;
- a filtering and summarization skill;
- a reply-writing prompt;
- the required account connection;
- a model-routing decision;
- visible execution and failure behavior.

The generated configuration is schema-validated and previewed before activation. The agent may generate configuration, but it does not silently bypass the product control plane.

### 4.2 Graphical Control Center

The Sophie interface should ultimately provide the following areas:

- Home and conversation: chat, voice state, active task, quick actions, and results.
- Task center: running, waiting, completed, failed, scheduled, and cancelled work.
- Skill studio: create, generate, edit, test, enable, disable, import, and version skills.
- Prompt and personality: user preferences, response style, role instructions, and task templates.
- MCP and connections: discover, install, configure, test, and disable external capabilities.
- Hooks and automation: event triggers, schedules, workflow rules, and execution history.
- Personal memory: review, correct, confirm, forget, scope, and export remembered information.
- Project spaces: project-specific files, conversations, memories, skills, and working context.
- Accounts and credentials: connection status and local credential references.
- Model and routing: local, cloud, and hybrid behavior shown in ordinary language.
- Runtime diagnostics: route, tools, model, duration, failure, and sanitized execution events.

## 5. User Capability Map

### 5.1 Existing Formal Sophie Capabilities

- Local Ollama `qwen3:8b` conversation.
- Automatic distinction between desktop actions, weather, news, and ordinary conversation.
- Opening WeChat, the default browser, approved files, and approved directories.
- Creating directories under Home, Desktop, Documents, and Downloads.
- Current weather through Open-Meteo.
- Current news through RSS and public sources.
- Typed desktop actions, path constraints, application allowlists, and sanitized results.
- Structured runtime events, diagnostics, and page monitoring.
- Redis short-term conversation context.
- Reuse of Base provider and document parsing capabilities.

### 5.2 Existing AGI Assets Requiring Product Review

The AGI compatibility baseline contains sessions, documents, notes, tasks, skills, skill runs, memory extraction, drawing, and related frontend elements. Code presence does not make these formal Sophie capabilities. Each asset must be reviewed, adapted, and accepted through a Sophie user scenario before promotion.

### 5.3 Intended Product Capabilities

- Reliable text and voice interaction.
- Personalized cloud-assisted conversation with local memory retrieval.
- App, Finder, window, browser, and office operations.
- Message and email reading, summarization, drafting, and confirmed sending.
- Calendar, reminders, notes, tasks, and repeatable office workflows.
- Document creation and editing for common office formats.
- User-managed skills, prompts, personality, MCP connections, hooks, and automation.
- Personal, project, preference, people, episodic, and procedural memory.
- Local credential references and application login workflows.
- Scheduled and recoverable multi-step tasks.
- Later screen understanding, camera vision, and gesture control.

## 6. Target Architecture

```text
Sophie Web/Desktop UI
  chat / task center / skill studio / prompt and personality
  memory / MCP / hooks / credentials / model routing / diagnostics
                         |
                         v
Sophie Control Plane
  intent-to-configuration compiler
  user and project settings
  task state and visible events
  local/cloud/hybrid routing
  credential references
  developer-mode execution policy
                         |
                         v
Hermes Adapter
  pinned runtime contract
  conversation and task bridge
  selected toolsets
  plugin and hook integration
  skill and memory bridge
                         |
                         v
Hermes Agent Runtime
  agent loop / context / skill dispatch / memory / provider access
                         |
          +--------------+---------------+
          |                              |
          v                              v
Sophie Typed Local Tools             MCP and Service Adapters
macOS / files / apps / browser       weather / news / office / channels
                         |
                         v
Data and Observability
sessions / memory / configuration / sanitized traces / dataset candidates
```

Hermes is embedded or run behind an adapter; it does not become the Sophie product boundary. Sophie remains able to replace or upgrade the runtime without rewriting the UI, local tools, user data, or product workflows.

## 7. Upstream Source Reference Strategy

A separate future session will build an upstream reference library outside the Sophie repository. The initial sources should include:

- `NousResearch/hermes-agent`;
- `NousResearch/hermes-example-plugins`;
- `openclaw/openclaw`;
- `openai/codex`;
- selected high-quality open-source memory, MCP, skill, hook, browser, voice, and workflow projects.

The sources will be read-only, pinned to known commits, and recorded with repository URL, commit, license, relevant modules, and adoption decision.

Each module design must contain an upstream reference matrix:

| Sophie need | Existing upstream implementation | Adopt or adapt | Sophie-specific difference | Reason not reused directly |
|---|---|---|---|---|

Before creating a new agent, memory, skill, hook, MCP, gateway, browser, voice, or workflow foundation, the developer must search the reference library and document why an existing implementation cannot be used.

The local source library is useful only when actively inspected. Merely cloning repositories does not make them model context. Future plans must point to the exact upstream modules examined.

## 8. Model Responsibilities

### 8.1 Local Model

The current local 8B model is intended for bounded tasks with small output spaces:

- basic intent classification;
- typed desktop-command extraction;
- sensitive-content detection and local redaction assistance;
- local memory candidate selection;
- simple offline conversation;
- validation assistance for cloud-generated tool plans;
- privacy-sensitive requests that must not be sent to a remote API.

The local model is not expected to perform reliable long-horizon planning, broad autonomous tool use, or consistently natural high-quality conversation.

### 8.2 Cloud Model

Cloud models are intended for:

- natural personalized conversation;
- complex reasoning and planning;
- long-document understanding;
- high-quality writing and translation;
- difficult research and synthesis;
- generation of skill, prompt, MCP, and automation configuration drafts.

### 8.3 Hybrid Route

Hybrid execution follows this shape:

```text
raw request
  -> local classification and context selection
  -> local removal or replacement of private fields
  -> cloud reasoning or plan generation
  -> local schema validation
  -> local execution
  -> local or cloud-assisted final response
```

The interface should explain the route in user language, such as "processed locally", "used a cloud model after removing private fields", or "used cloud reasoning and executed locally".

## 9. Personal Memory Design Direction

Memory and skills are different:

- Memory stores durable facts, preferences, people, projects, events, and context.
- Skills store repeatable procedures and working methods.

The intended memory categories are:

- identity and profile;
- stable preferences;
- people and relationships;
- project memory;
- episodic history;
- procedural lessons;
- active-session context.

Long-term memory should be inspectable and editable through the UI. Each item should eventually retain source, time, scope, confidence, and sensitivity metadata. The detailed backend and open-source framework selection are explicitly deferred to the dedicated upstream-reference and memory-design sessions.

## 10. Skill, Prompt, MCP, and Hook Boundaries

- Skill: a reusable procedure for completing a class of tasks.
- Prompt: instructions controlling reasoning, style, or one type of output.
- Personality: stable identity, tone, and behavior preferences.
- Memory: durable information about the user, environment, projects, and past work.
- MCP connection: a live external capability or data source.
- Hook: a response to a lifecycle or external event.
- Automation: a trigger plus workflow plus execution policy.

The graphical interface may present them in one control center, but the storage and runtime boundaries remain separate. This prevents every customization from becoming one large system prompt.

## 11. Credentials and Developer-Mode Boundaries

Current development is single-user and local. The project will not prioritize enterprise-grade security, multi-user access control, formal compliance, signed skills, full sandboxing, or comprehensive permission matrices during the feature-building stages.

Four minimal constraints remain because they are expensive to retrofit:

1. Passwords and tokens are referenced rather than placed in ordinary prompts.
2. Secrets are not sent to cloud models or training datasets.
3. Computer actions use structured tool parameters so they can be debugged and reproduced.
4. Running tasks can be stopped from the product interface.

The future credential design should use macOS Keychain, while Sophie stores only metadata and credential references. Detailed hardening is deferred until the core user workflows are complete.

## 12. Function-Driven Development

Every stage starts with a statement of what the user can do in the real world. Internal abstractions, directories, schemas, and tests are supporting work rather than completion evidence.

Each planned capability must include:

- user-visible capability;
- prerequisites;
- exact user journey;
- expected visible result;
- failure behavior;
- current limitations;
- local, cloud, or hybrid model route;
- stop and recovery behavior;
- automated verification;
- real macOS verification;
- user acceptance steps.

Example:

> The user enters "open WeChat" in the Sophie page. Sophie displays the recognized action and processing state, opens or focuses WeChat on the real Mac, and reports success. If WeChat is unavailable, Sophie shows a clear reason and performs no unrelated action.

This user statement precedes the Hermes adapter, intent schema, tool, UI event, and test tasks that implement it.

## 13. Completion Levels

Capabilities use three evidence levels:

1. Code complete: implementation and automated tests exist.
2. System verified: the capability works with real macOS services, models, permissions, applications, and networks.
3. User accepted: the user follows the acceptance card and confirms the real-world result.

Only user-accepted capabilities are marked complete in the project master plan.

Model features require repeated and varied real inputs. A single successful prompt or mocked tool response is not sufficient evidence.

## 14. Collaboration Contract

The user primarily defines and evaluates outcomes:

- whether the capability is useful;
- whether the workflow is understandable;
- whether Sophie completed the real task;
- whether the visible behavior matches expectations.

Codex primarily translates outcomes into engineering work:

- inspect current project and upstream references;
- propose reuse before custom infrastructure;
- define module boundaries and failure behavior;
- implement and test;
- provide concrete real-world acceptance steps;
- report code, system, and user-acceptance status separately;
- avoid claiming delivery based only on mocks or internal tests.

## 15. Refined Stage Direction

### Stage 2B: Upstream Reference and Hermes Runtime Decision

User-visible outcome:

> The user can run one existing Sophie command through a pinned Hermes-backed path and see the same visible result and runtime trace as before.

Work direction:

- build the upstream source reference library in a dedicated session;
- create the upstream reference matrix;
- verify Hermes Python embedding or service integration;
- verify plugin, hook, tool interception, local Ollama, skill, memory, MCP, and event surfaces;
- decide the stable Sophie-to-Hermes adapter boundary;
- keep OpenClaw and Codex as active comparison sources;
- do not migrate all capabilities before the smallest real vertical slice passes.

### Stage 2C: Sophie Control Center Foundation

User-visible outcome:

> A non-technical user can open the Sophie page, describe a simple assistant behavior, inspect the generated configuration, test it, and enable or disable it without editing configuration files.

Initial scope:

- product navigation and task center;
- intent-to-configuration draft flow;
- basic Skill, prompt, MCP, and hook management surfaces;
- model connection and local/cloud route display;
- visible runtime events and stop control.

### Stage 3: Formal Local Voice Loop

User-visible outcome:

> The user can reliably wake Sophie, speak a supported request, observe the state, hear or read the result, interrupt the response, and return to idle without continuous unreliable recording.

### Stage 4: Computer and Office Toolboxes

User-visible outcome:

> The user can complete practical App, Finder, browser, message, document, and office workflows through Sophie, one approved vertical slice at a time.

### Stage 5: Local, Cloud, and Hybrid Model Routing

User-visible outcome:

> Sophie automatically uses an appropriate model path, explains the route simply, falls back visibly, and keeps local-only tasks working when cloud services fail.

### Stage 6: Personal Memory and Unified Storage

User-visible outcome:

> Sophie remembers approved preferences and project context across sessions, uses them in relevant conversations, and lets the user inspect, correct, and forget them.

### Stage 7: Credentials and Account Workflows

User-visible outcome:

> The user can configure an account through the Sophie interface and run an approved login workflow without manually pasting the secret into a conversation.

### Stage 8: Automation, Channels, and Recoverable Tasks

User-visible outcome:

> The user can create a scheduled or event-driven personal workflow in ordinary language, see its status, stop it, and understand failures.

### Stage 9: Visual and Gesture Interaction

User-visible outcome:

> Sophie can understand selected screen or camera context and use it in an explicitly activated workflow.

### Stage 10: Desktop Productization and Hardening

User-visible outcome:

> Sophie runs as a stable macOS product with onboarding, permissions guidance, startup behavior, updates, recovery, diagnostics, and the security hardening required for broader use.

## 16. Planning Rules for Future Sessions

- One major module receives one design and one implementation plan.
- Every design begins with user outcomes, not code components.
- Every design identifies the upstream source and extension points examined.
- Every plan delivers vertical user-visible slices rather than infrastructure-only batches.
- Automated tests support but do not replace real macOS and user acceptance.
- Framework selection requires a minimal integration result before it becomes a committed dependency.
- New discussion decisions are written back into this design or the master plan before context is lost.

## 17. Explicitly Deferred Work

The following work is not performed by this document:

- cloning upstream repositories;
- choosing the final memory backend;
- implementing Hermes integration;
- changing production dependencies;
- designing the final database schema;
- training or uploading a model;
- implementing enterprise-grade security;
- writing detailed task-by-task implementation plans.

These activities begin only after user review of this document and in their designated sessions.
