"""Unit tests for seobuild-onpage Unbrowse client (offline)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from lib.unbrowse_client import domain_from_breadcrumb, extract_organic_rows, is_google_redirect  # noqa: E402
from lib.env import get_credentials, check_setup  # noqa: E402


class TestSeobuildUnbrowse(unittest.TestCase):
    def test_google_redirect_helpers(self):
        self.assertTrue(is_google_redirect("https://www.google.com/goto?url=CAES123"))
        self.assertTrue(is_google_redirect("https://google.com/url?q=https://example.com"))
        self.assertFalse(is_google_redirect("https://www.rust-lang.org/"))
        self.assertEqual(domain_from_breadcrumb("https://www.yelp.com › Home"), "www.yelp.com")

    def test_extract_organic_rows_handles_goto_breadcrumbs(self):
        rows = extract_organic_rows({
            "links": [
                {
                    "text": "Rust Programming Language Rust Programming Language https://www.rust-lang.org › en-US",
                    "url": "https://www.google.com/goto?url=CAES1",
                },
                {"text": "Privacy Policy", "url": "https://www.google.com/goto?url=CAES2"},
                {
                    "text": "Wikipedia Rust https://en.wikipedia.org › wiki › Rust",
                    "url": "https://www.google.com/goto?url=CAES3",
                },
            ]
        })
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["domain"], "rust-lang.org")
        self.assertEqual(rows[0]["url"], "https://www.rust-lang.org/en-US")
        self.assertEqual(rows[1]["url"], "https://en.wikipedia.org/wiki/Rust")

    def test_env_defaults_to_unbrowse(self):
        creds = get_credentials()
        self.assertTrue(creds["has_unbrowse"])
        self.assertTrue(creds["unbrowse_node"].startswith("http"))
        status = check_setup()
        self.assertIn(status["mode"], ("unbrowse", "full"))


if __name__ == "__main__":
    unittest.main()
