"""Static guardrails for Sophie repository ownership boundaries."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL = {"Wolin", "Education", "WorkFlow"}
TRANSITIONAL_SOPHIE_IMPORTS = {
    "Sophie/api/router.py": {"AGI", "Base"},
    "Sophie/agent/runtime.py": {"AGI"},
    "Sophie/context/assembler.py": {"AGI"},
    "Sophie/knowledge/processor.py": {"AGI", "Base"},
    "Sophie/knowledge/retrieval.py": {"AGI"},
    "Sophie/knowledge/service.py": {"AGI"},
    "Sophie/knowledge/worker.py": {"AGI"},
    "Sophie/mcp/gateway.py": {"AGI"},
    "Sophie/runtime/wake_listener.py": {"AGI"},
    "Sophie/services/local_voice_responder.py": {"AGI"},
    "Sophie/services/request_orchestrator.py": {"AGI"},
    "Sophie/settings/model_providers.py": {"Base"},
    "Sophie/settings/service.py": {"AGI"},
    "Sophie/voice/livekit_agent.py": {"AGI"},
}


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


class RepositoryBoundaryTest(unittest.TestCase):
    def test_historical_product_directories_are_absent(self) -> None:
        self.assertEqual([name for name in HISTORICAL if (ROOT / name).exists()], [])

    def test_base_does_not_import_product_or_historical_packages(self) -> None:
        forbidden = HISTORICAL | {"AGI", "Sophie"}
        violations = []
        for path in (ROOT / "Base").rglob("*.py"):
            overlap = imported_roots(path) & forbidden
            if overlap:
                violations.append(f"{path.relative_to(ROOT)}: {sorted(overlap)}")
        self.assertEqual(violations, [])

    def test_base_does_not_contain_historical_product_concepts(self) -> None:
        violations = []
        for path in (ROOT / "Base").rglob("*"):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            overlap = [name for name in HISTORICAL if name in text]
            if overlap:
                violations.append(f"{path.relative_to(ROOT)}: {overlap}")
        self.assertEqual(violations, [])

    def test_product_packages_do_not_import_historical_packages(self) -> None:
        violations = []
        for package in ("AGI", "Sophie"):
            for path in (ROOT / package).rglob("*.py"):
                overlap = imported_roots(path) & HISTORICAL
                if overlap:
                    violations.append(f"{path.relative_to(ROOT)}: {sorted(overlap)}")
        self.assertEqual(violations, [])

    def test_sophie_legacy_dependency_debt_does_not_expand(self) -> None:
        """Existing AGI adapters may shrink, but new cross-package imports fail."""
        violations = []
        for path in (ROOT / "Sophie").rglob("*.py"):
            relative = path.relative_to(ROOT).as_posix()
            allowed = TRANSITIONAL_SOPHIE_IMPORTS.get(relative, set())
            unexpected = (imported_roots(path) & {"AGI", "Base"}) - allowed
            if unexpected:
                violations.append(f"{relative}: {sorted(unexpected)}")
        self.assertEqual(violations, [])

    def test_stable_sophie_contracts_do_not_import_legacy_or_infrastructure(self) -> None:
        forbidden = {"AGI", "Base", "fastapi", "pymysql", "redis", "pymilvus"}
        violations = []
        for path in (ROOT / "Sophie/contracts").rglob("*.py"):
            overlap = imported_roots(path) & forbidden
            if overlap:
                violations.append(f"{path.relative_to(ROOT)}: {sorted(overlap)}")
        self.assertEqual(violations, [])

    def test_public_startup_surface_does_not_reference_historical_products(self) -> None:
        paths = (ROOT / "README.md", ROOT / "Dockerfile", ROOT / "docker-compose.yml", ROOT / "scripts/start_sophie.py")
        violations = []
        for path in paths:
            text = path.read_text(encoding="utf-8")
            if any(name in text for name in HISTORICAL):
                violations.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(violations, [])
