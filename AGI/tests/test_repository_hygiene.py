"""Repository hygiene assertions for reproducible local artifacts."""

from __future__ import annotations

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
