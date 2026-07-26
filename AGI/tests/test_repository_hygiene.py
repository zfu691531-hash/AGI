"""Repository hygiene assertions for reproducible local artifacts."""

from __future__ import annotations

import ast
import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_NAMES = {"__pycache__", ".pytest_cache", ".DS_Store", "dist", ".pnpm-store"}


REPRODUCIBLE_PATHS = (
    ".superpowers",
    ".pnpm-store/",
    ".pytest_cache/",
    "AGI/.DS_Store",
    "AGI/__pycache__/",
    "AGI/frontend/react/dist/",
    "logs/app.log",
)


class RepositoryHygieneTest(unittest.TestCase):
    def test_reproducible_artifacts_are_ignored(self) -> None:
        for path in REPRODUCIBLE_PATHS:
            result = subprocess.run(
                ["git", "check-ignore", "--no-index", "-q", path],
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, path)

    def test_reproducible_artifacts_are_not_tracked(self) -> None:
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.splitlines()
        artifacts = [
            path
            for path in tracked
            if any(part in ARTIFACT_NAMES for part in Path(path).parts)
            or (path.startswith("logs/") and path.endswith(".log"))
        ]
        self.assertEqual(artifacts, [])

    def test_email_example_does_not_embed_credentials_or_addresses(self) -> None:
        path = ROOT / "Base/Client/emailClient.py"
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        sensitive_names = {"SENDER_EMAIL", "SENDER_PASSWORD", "RECEIVER_EMAILS"}
        literals = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            targets = {target.id for target in node.targets if isinstance(target, ast.Name)}
            if not targets & sensitive_names:
                continue
            if isinstance(node.value, (ast.Constant, ast.List, ast.Tuple)):
                literals.append(f"line {node.lineno}: {sorted(targets)}")
        self.assertEqual(literals, [])

    def test_env_template_does_not_embed_external_service_credentials(self) -> None:
        template = (ROOT / ".env.template").read_text(encoding="utf-8-sig")
        allowed_local_defaults = {
            "AGI_LIVEKIT_API_KEY",
            "AGI_LIVEKIT_API_SECRET",
            "DB_PASSWORD",
            "JWT_SECRET",
            "AUTH_ACCESS_TOKEN_EXPIRE_MINUTES",
            "AUTH_REFRESH_TOKEN_EXPIRE_DAYS",
            "MINIO_ACCESS_KEY",
            "MINIO_SECRET_KEY",
            "NEO4J_PASSWORD",
        }
        unexpected = []
        for line_number, line in enumerate(template.splitlines(), 1):
            key, separator, value = line.partition("=")
            if not separator or not value.strip() or key in allowed_local_defaults:
                continue
            if re.search(r"(?:PASSWORD|SECRET|TOKEN|API_KEY|ACCESS_KEY)$", key):
                unexpected.append(f"line {line_number}: {key}")
        self.assertEqual(unexpected, [])

    def test_compose_published_ports_are_loopback_only(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        published_ports = re.findall(
            r'^\s*-\s+"([^"]*\d+:\d+)"\s*$',
            compose,
            flags=re.MULTILINE,
        )
        self.assertTrue(published_ports)
        self.assertEqual(
            [value for value in published_ports if not value.startswith("127.0.0.1:")],
            [],
        )
