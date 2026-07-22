.PHONY: test

test:
	PYTHONPATH=. .venv/bin/python -m pytest AGI/tests -q
