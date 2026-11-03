import os
import unittest

from nexus.config import Settings

class SettingsTests(unittest.TestCase):
    def test_env_overrides_defaults(self):
        old = os.environ.copy()
        try:
            os.environ["NEXUS_HOST"] = "0.0.0.0"
            os.environ["NEXUS_PORT"] = "9090"
            os.environ["NEXUS_DEMO_SEED"] = "0"
            settings = Settings.from_env()
            self.assertEqual(settings.host, "0.0.0.0")
            self.assertEqual(settings.port, 9090)
            self.assertFalse(settings.demo_seed)
        finally:
            os.environ.clear()
            os.environ.update(old)

if __name__ == "__main__":
    unittest.main()
