# Task 7A Report: Agent Recipe List

## Scope

- Added `AgentRecipeList.tsx` and its focused UI tests.
- Embedded the recipe list and create form above the existing component catalog in `AgentCenterPage`.
- Reused `agent-card-grid`, `agent-card`, `registry-collection-heading`, and `registry-create`.
- Did not add recipe/history page shells, workspace routing, Sophie Studio changes, or CSS.

## TDD evidence

1. RED: `pnpm test --run src/agent/AgentRecipeList.test.tsx` failed because `./AgentRecipeList` did not exist.
2. GREEN: list and Center tests passed after the minimal implementation (2 files, 7 tests).
3. Full verification: `pnpm test --run && pnpm build` passed (19 files, 98 tests; production build succeeded).

## Behavior delivered

- Loads and displays the default Sophie and user-created agents from `listAgents`.
- Shows agent status, description, and system/user provenance in existing cards.
- Toggles a compact “新建 Agent” form.
- Calls `createAgent` with the trimmed name and navigates to `/agent/agents/:agentId` after creation.
- Reports list/create API failures through an accessible status message.
