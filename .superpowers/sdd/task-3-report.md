# Task 3 Report: Agent Service and Fixed-Version Publishing

## Status

Implemented the Task 3 service boundary without changing schemas or database models.

## RED / GREEN evidence

- RED 1: `OPENAI_API_KEY=test .venv/bin/python -m pytest -q AGI/tests/test_agent_service.py` failed during collection with `ModuleNotFoundError: AGI.agents.runtime`.
- GREEN 1: lifecycle implementation made the original publish, missing-component, fingerprint, rollback and runtime tests pass.
- RED 2: the published-version assertion failed because the created immutable version retained `status="draft"`.
- GREEN 2: publish now creates an immutable version with `status="published"`.
- RED 3: the MySQL lifecycle-status regression test failed because `list_drafts()` returned the stale status embedded in `draft_json`.
- GREEN 3: MySQL reads now merge the authoritative profile `status` column into the draft model.

## Implementation

- `AGI/agents/runtime.py`
  - Added locked `load`, `remove`, and deep-copying `pin` operations.
- `AGI/agents/service.py`
  - Added the exact `AgentStore` protocol operations from the brief.
  - Added `InMemoryAgentStore` and `MySQLAgentStore`.
  - Added draft creation/saving/testing, SHA-256 draft fingerprints, fixed component-version pinning, publishing, rollback-as-new-version, agent summaries, and runtime restoration after commit failure.
  - MySQL version/profile activation is transactional.
- `AGI/tests/test_agent_service.py`
  - Added lifecycle, unchanged-draft fingerprint, missing component, atomic failure recovery, rollback immutability, MySQL result JSON, MySQL lifecycle status, and concurrent runtime copy tests.

## Verification

Final command:

```text
OPENAI_API_KEY=test .venv/bin/python -m compileall -q AGI/agents AGI/tests/test_agent_service.py
OPENAI_API_KEY=test .venv/bin/python -m pytest -q AGI/tests/test_agent_service.py AGI/tests/test_registry_service.py AGI/tests/test_agent_models.py AGI/tests/test_agent_schemas.py
git diff --check
```

Result: `17 passed in 0.30s`; compile and whitespace checks exited 0.

## Review and concerns

- Independent review found no Critical issues and one Important MySQL status-read inconsistency; it was fixed with a RED/GREEN regression test.
- No live MySQL integration test was run; MySQL behavior is covered at the store serialization/read boundary and reuses the repository's transaction API.
- The environment does not provide `ruff`; syntax was verified with `compileall`.
