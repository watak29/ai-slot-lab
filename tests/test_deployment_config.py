import tomllib
import unittest
from pathlib import Path


class FlyDeploymentConfigTests(unittest.TestCase):
    def test_fly_config_mounts_volume_and_only_exposes_mcp(self):
        config = tomllib.loads(Path("fly.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["app"], "ai-slot-lab")
        self.assertEqual(config["primary_region"], "nrt")
        self.assertEqual(config["mounts"], [{
            "source": "ai_slot_lab_data",
            "destination": "/data",
        }])
        services = config["services"]
        self.assertEqual(len(services), 1)
        service = services[0]
        self.assertEqual(service["internal_port"], 8000)
        public_ports = [port["port"] for port in service["ports"]]
        self.assertEqual(public_ports, [443, 80])
        self.assertNotIn(8501, public_ports)
        self.assertEqual(service["auto_stop_machines"], "off")
        self.assertFalse(service["auto_start_machines"])
        self.assertEqual(service["min_machines_running"], 1)
        self.assertEqual(config["vm"][0]["memory_mb"], 512)
        self.assertEqual(config["vm"][0]["cpus"], 1)

    def test_dockerignore_excludes_local_database_and_secrets(self):
        patterns = Path(".dockerignore").read_text(encoding="utf-8")
        self.assertIn(".env", patterns)
        self.assertIn("*.sqlite3", patterns)
        self.assertIn("data/ai_slot_lab.sqlite3*", patterns)


if __name__ == "__main__":
    unittest.main()
