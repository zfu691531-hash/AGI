# Task 7B Report

## Delivered

- Added the Agent recipe editor with overview, personality, published Prompt/Skill capability selection, draft tests, guarded publishing, and history navigation.
- Added Agent version history with rollback-as-new-published-version behavior and list refresh.
- Routed Agent recipe and history pages through `AgentWorkspace`.
- Added `route_kind` and `agent_id` to Sophie assistant page context.
- Added only the required semantic recipe, capability picker, and test result CSS, extending the existing 900px breakpoint.

## TDD evidence

- RED: `pnpm test --run src/agent/AgentRecipePage.test.tsx src/agent/AgentRecipeHistoryPage.test.tsx` failed because both new page modules did not exist.
- GREEN: focused page and Sophie Studio tests passed (3 files, 6 tests).
- Regression/build: the specified Agent UI suite plus workspace routing passed (6 files, 20 tests), and `pnpm build` exited 0.

## Behavioral notes

- Registry version requests are issued concurrently after candidate components are listed.
- Publishing starts disabled, becomes enabled only after the current saved draft passes, and is invalidated immediately by any edit or save.
- Rollback does not mutate a historical row; it calls the rollback API and reloads history after the new version is published.

## P1 async race follow-up

- Added revision and active-agent request guards so save/test/publish responses cannot overwrite a newer edit or a newly selected Agent.
- Agent and capability state reset immediately on `agentId` changes; stale Agent and Registry responses are ignored.
- Agent history now ignores stale loads, and rollback refresh is verified to render the newly returned version 2.
- Added deferred-promise coverage for edits during both save and test requests, plus delayed agent/history responses after rerender.
- `RegistryVersion` has no draft/published status field; the Registry versions endpoint is the published-version contract, so the UI displays only values returned by `listRegistryVersions` and cannot construct a typed draft-version counterexample.

## Final action serialization follow-up

- Added one serialized `busy` action state backed by a synchronous ref and unique action tokens.
- Save, test, and publish reject overlapping handler entry; every editable field, capability checkbox, and action button is disabled until the current action settles.
- Only the matching current action token may clear busy state in `finally`, preventing stale actions from unlocking a newer action.
- Added deferred test coverage proving test/save cannot be triggered again while testing and that publishing unlocks only for the tested draft.
- Strengthened the delayed history test with `act` and `waitFor` so its assertion runs after the stale callback has actually completed.
