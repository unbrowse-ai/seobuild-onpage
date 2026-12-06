"""Tests for Unbrowse-only scripts/lib/env.py."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from lib.env import get_credentials, check_setup, load_config

class TestEnv(unittest.TestCase):
    def test_defaults(self):
        cfg = load_config()
        self.assertEqual(cfg["default_language"], "en")
        creds = get_credentials()
        self.assertTrue(creds["has_unbrowse"])
        self.assertNotIn("has_dataforseo", creds)
        self.assertNotIn("has_massive", creds)
        self.assertIn(check_setup()["mode"], ("unbrowse", "full"))

if __name__ == "__main__":
    unittest.main()
