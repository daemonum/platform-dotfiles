"""Guard tests for the Ponytail block appended to builder.md: run with
python3 -I -m unittest discover -s opencode/.config/opencode/agents -p 'test_*.py'
"""
import hashlib
import pathlib
import unittest

BUILDER = pathlib.Path(__file__).with_name("builder.md")

SECTION = "## Ponytail rules (v5.3.3)"
SOURCE = ("Source: https://github.com/dietrichgebert/ponytail/blob/v5.3.3/AGENTS.md, "
          "MIT licence, Copyright (c) 2026 DietrichGebert")
OVERRIDE = ("These rules never override the task prompt or the rule to write tests: "
            "least code, not least testing. Your final line must still be BUILDER DONE or "
            "BUILDER BLOCKED.")
# sha256 of ponytail v5.3.3 AGENTS.md with its headings demoted by two levels.
BODY_SHA256 = "33bf2842f20b9e3ea32f5df70b365c3d564a655c459070358b2ee22640e044f1"


class BuilderPromptTest(unittest.TestCase):
    def setUp(self):
        self.text = BUILDER.read_text()
        self.marker = "\n" + SECTION + "\n"
        self.parts = self.text.split(self.marker, 1)

    def test_original_prompt_kept(self):
        self.assertTrue(self.text.startswith("---\ndescription: Implements a scoped task"))
        self.assertIn("- Your final line must be exactly: "
                      "BUILDER DONE or BUILDER BLOCKED: <reason>\n", self.parts[0])

    def test_ponytail_header(self):
        self.assertEqual(self.text.count(self.marker), 1)
        source, override, _ = self.parts[1].split("\n\n", 2)
        self.assertEqual(source, "\n" + SOURCE)
        self.assertEqual(override, OVERRIDE)

    def test_ponytail_text_verbatim(self):
        body = self.parts[1].split("\n\n", 2)[2]
        self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), BODY_SHA256)


if __name__ == "__main__":
    unittest.main()
