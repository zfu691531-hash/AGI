"""Compatibility guard for routes currently consumed by the Sophie frontend."""

import unittest

from AGI.main import app


EXPECTED_PUBLIC_ROUTES = frozenset(
    {
        ("GET", "/agi/capabilities"),
        ("POST", "/agi/chat"),
        ("POST", "/agi/chat/stream"),
        ("GET", "/agi/datasets"),
        ("POST", "/agi/datasets/import"),
        ("DELETE", "/agi/datasets/{dataset_uuid}"),
        ("GET", "/agi/datasets/{dataset_uuid}"),
        ("POST", "/agi/datasets/{dataset_uuid}/jobs"),
        ("GET", "/agi/documents"),
        ("POST", "/agi/documents/upload"),
        ("GET", "/agi/documents/{document_uuid}/chunks"),
        ("GET", "/agi/drawings"),
        ("POST", "/agi/drawings"),
        ("GET", "/agi/health"),
        ("GET", "/agi/memory/recall"),
        ("POST", "/agi/memory/reindex"),
        ("DELETE", "/agi/memory/short-term/{session_uuid}"),
        ("GET", "/agi/memory/short-term/{session_uuid}"),
        ("GET", "/agi/notes"),
        ("POST", "/agi/notes"),
        ("POST", "/agi/registry/assistant/draft"),
        ("GET", "/agi/registry/components"),
        ("POST", "/agi/registry/components"),
        ("POST", "/agi/registry/components/{component_id}/copy"),
        ("GET", "/agi/registry/components/{component_id}/diff"),
        ("GET", "/agi/registry/components/{component_id}"),
        ("PUT", "/agi/registry/components/{component_id}/draft"),
        ("POST", "/agi/registry/components/{component_id}/publish"),
        ("POST", "/agi/registry/components/{component_id}/rollback/{version_id}"),
        ("POST", "/agi/registry/components/{component_id}/test"),
        ("GET", "/agi/registry/components/{component_id}/test-runs"),
        ("GET", "/agi/registry/components/{component_id}/versions"),
        ("GET", "/agi/registry/current-snapshot"),
        ("GET", "/agi/runs"),
        ("GET", "/agi/runs/{message_uuid}"),
        ("GET", "/agi/sessions"),
        ("POST", "/agi/sessions"),
        ("GET", "/agi/sessions/{session_uuid}/messages"),
        ("GET", "/agi/skills"),
        ("GET", "/agi/skills/runs"),
        ("GET", "/agi/tasks"),
        ("POST", "/agi/tasks"),
        ("PATCH", "/agi/tasks/{task_uuid}"),
        ("GET", "/agi/voice/health"),
        ("POST", "/agi/voice/synthesize"),
        ("POST", "/agi/voice/transcribe"),
        ("POST", "/api/auth/login"),
        ("GET", "/api/auth/me"),
        ("POST", "/api/auth/refresh"),
        ("POST", "/api/auth/register"),
        ("POST", "/sophie/commands"),
        ("GET", "/sophie/diagnostics"),
        ("GET", "/sophie/health"),
        ("GET", "/sophie/runtime/hermes"),
        ("POST", "/sophie/runtime/hermes/runs"),
        ("POST", "/sophie/runtime/hermes/runs/{run_id}/approval"),
        ("POST", "/sophie/runtime/hermes/runs/{run_id}/stop"),
        ("GET", "/sophie/settings"),
        ("PUT", "/sophie/settings"),
        ("POST", "/sophie/wake"),
    }
)


class PublicApiContractTest(unittest.TestCase):
    def test_public_route_methods_and_paths_are_preserved(self) -> None:
        prefixes = ("/agi", "/sophie", "/api/auth")
        actual = {
            (method, route.path)
            for route in app.routes
            if route.path.startswith(prefixes)
            for method in getattr(route, "methods", set())
            if method not in {"HEAD", "OPTIONS"}
        }

        missing = EXPECTED_PUBLIC_ROUTES - actual
        self.assertEqual(
            missing,
            set(),
            "Architecture work must not remove or rename a route consumed by the "
            f"existing Sophie frontend: {sorted(missing)}",
        )


if __name__ == "__main__":
    unittest.main()
