from __future__ import annotations

import importlib
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class RootSophieEntrypointTest(unittest.TestCase):
    def test_root_main_delegates_to_sophie_launcher(self) -> None:
        entrypoint = importlib.import_module("main")

        with patch.object(entrypoint, "sophie_main", return_value=7) as launcher:
            self.assertEqual(entrypoint.main(["--check"]), 7)

        launcher.assert_called_once_with(["--check"])

    def test_legacy_sql_service_is_not_the_root_entrypoint(self) -> None:
        self.assertTrue((ROOT / "Base/diagnostics/legacy_sql_service.py").is_file())
        self.assertNotIn("execute_sql", (ROOT / "main.py").read_text(encoding="utf-8"))

    def test_docker_starts_the_sophie_backend(self) -> None:
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

        self.assertIn('"AGI.main:app"', dockerfile)
        self.assertNotIn('"main:app"', dockerfile)

    def test_compose_does_not_keep_the_legacy_root_app_service(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertNotIn("\n  app:\n", compose)
        self.assertIn("\n  agi-app:\n", compose)

    def test_readme_uses_the_root_sophie_entrypoint(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn(".venv/bin/python main.py", readme)
