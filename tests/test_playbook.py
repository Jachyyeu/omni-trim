"""Private documents are unnecessary for these routing regressions."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/omni-trim"))
import engine
import server


class PlaybookTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(home)
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.enterContext(patch.dict(os.environ, OMNI_TRIM_BACKEND="lite"))
        self.source = "Basic materials.\n$45\nNo animation.\nReview before sending.\n$70\n"
        self.path = Path("menu.md")
        self.path.write_bytes(self.source.encode())
        self.rules = {
            "sha256": hashlib.sha256(self.source.encode()).hexdigest(),
            "policy": [4],
            "restrictions": ["no AI"],
            "approval": ["send"],
            "topics": [
                {"name": "Props", "hints": ["figurine"], "terms": ["prop"], "lines": [1, 2, 3]},
                {"name": "Site", "terms": ["site"], "lines": [5]},
            ],
        }

    def query(self, q, mode="auto", budget=1500):
        Path("menu.md.rules.json").write_text(json.dumps(self.rules))
        return server.focus("menu.md", q, mode, budget)

    def test_exact(self):
        with patch.object(engine, "rank", side_effect=AssertionError):
            for mode in ["auto", "search", "semantic"]:
                result = self.query("PROP?", mode)
                for text in ["Basic materials.", "$45", "No animation.", "Human approval"]:
                    self.assertIn(text, result)

    def test_restrictions_first(self):
        with patch.object(engine, "rank", side_effect=AssertionError):
            for q in [
                "prop no AI",
                "site AI tools are not permitted",
                "send site",
                "prop and site",
                "opposite",
            ]:
                out = self.query(q)
                self.assertIn("HOLD", out)
                self.assertNotIn("$", out)

    def test_changed_source(self):
        self.path.write_text("changed price")
        self.assertIn("HOLD", self.query("site"))

    def test_masked_or_missing(self):
        for line in [42, False, -1, 0]:
            self.rules["policy"] = [line]
            self.assertIn("HOLD", self.query("prop"))

    def test_auth(self):
        for text in ["Basic dTpw", "Basic dXNlcjpwYXNz", "Authorization: Basic abc", "Bearer abc"]:
            self.assertEqual(engine.scrub(text), "[REDACTED]")
        self.assertEqual(
            engine.scrub("basic materials and basic illustrations"),
            "basic materials and basic illustrations",
        )

    def test_suggestion_never_quotes(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(engine, "rank", side_effect=[[1], [2]]) as mock,
        ):
            first = self.query("figurine")
            self.assertIn("Possible topic: Props", first)
            self.assertNotIn("$", first)
            self.assertIn("HOLD", first)
            self.assertTrue(self.query("figurine").startswith("cache"))
            self.assertEqual(mock.call_count, 2)
            self.assertNotIn("$45", str(mock.call_args))
            self.rules["restrictions"].append("figurine")
            self.assertIn("restricted", self.query("figurine"))

    def test_fallback(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(engine, "rank", side_effect=ValueError),
        ):
            self.assertIn("unknown", self.query("unrelated"))

    def test_budget(self):
        self.rules["topics"][0]["lines"] = [1, 2, 3] * 30
        result = self.query("prop", budget=400)
        self.assertIn("HOLD", result)
        self.assertNotIn("$", result)

    def test_invalid_ids(self):
        with patch("httpx.Client.post") as post:
            reply = post.return_value.raise_for_status.return_value
            for value in ["true", "[1]", "3", "-1", "null", "1.0"]:
                reply.json.return_value = {"choices": [{"message": {"content": value}}]}
                with self.assertRaises(ValueError):
                    engine.rank("test", {1: "one"}, classify=True)

    def test_conflicting_model_votes(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(engine, "rank", return_value=[1]),
        ):
            result = self.query("figurine")
            self.assertIn("unknown", result)
            self.assertNotIn("Possible topic", result)

    def test_unrelated_guess(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(engine, "rank", return_value=[1]),
        ):
            self.assertIn("unknown", self.query("Unrelated legal translation"))
