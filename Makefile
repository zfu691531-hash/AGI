.PHONY: test test-backend test-frontend build-frontend test-architecture compose-check verify

test: test-backend

test-backend:
	PYTHONPATH=. .venv/bin/python -m pytest AGI/tests -q

test-frontend:
	cd AGI/frontend/react && pnpm test -- --run

build-frontend:
	cd AGI/frontend/react && pnpm build

test-architecture:
	PYTHONPATH=. .venv/bin/python -m pytest -p no:cacheprovider \
		AGI/tests/test_public_api_contract.py \
		AGI/tests/test_repository_boundaries.py \
		AGI/tests/test_runtime_repository_boundaries.py \
		AGI/tests/test_repository_hygiene.py \
		AGI/tests/test_agent_messaging_contracts.py -q

compose-check:
	docker compose config --quiet

verify: test-backend test-frontend build-frontend compose-check
