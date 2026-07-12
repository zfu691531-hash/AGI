import unittest

from AGI.main import SOPHIE_HOST
from scripts.start_sophie import SophieLauncher


class SophieNetworkBoundaryTest(unittest.TestCase):
    def test_direct_backend_defaults_to_loopback(self):
        self.assertEqual(SOPHIE_HOST, "127.0.0.1")

    def test_launcher_spawns_only_loopback_services(self):
        commands = []

        class Process:
            def poll(self):
                return None

        launcher = SophieLauncher(
            get_text=lambda _url: "" if not commands else "ready",
            spawner=lambda command, _cwd: commands.append(command) or Process(),
            which=lambda name: f"/usr/bin/{name}",
        )
        launcher._wait_for_url = lambda *_args: None
        launcher.ensure_application_ready()

        self.assertTrue(commands)
        for command in commands:
            if "--host" in command:
                self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
