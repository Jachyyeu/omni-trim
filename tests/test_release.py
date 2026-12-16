import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/omni-trim"))
import engine as e
import server as s


class Release(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(home)
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.enterContext(patch.dict(os.environ, OMNI_TRIM_BACKEND="lite"))
        self.file = Path("data.txt")

    def test_long_line(self):
        self.assertIn("FOUND", e.focus_text("x" * 3000 + "FOUND" + "x" * 9000, "FOUND", budget=400))

    def test_repeated_events(self):
        out = e.focus_text("A\nTIMEOUT\nrecovered\nB\nTIMEOUT\nfailed permanently", "TIMEOUT")
        self.assertIn("recovered", out)
        self.assertIn("failed permanently", out)

    def test_group(self):
        out = e.focus_text("retry\n" * 1000, "retry")
        self.assertIn("1000 hits", out)
        self.assertIn("×998", out)
        self.assertLess(len(out), 300)

    def test_budget(self):
        out = e.focus_text("\n".join(f"TIMEOUT job {n}" for n in range(100)), "TIMEOUT", budget=400)
        self.assertIn("job 99", out)
        self.assertLessEqual(len(out), 400)

    def test_cache(self):
        self.file.write_text("retry 10")
        self.assertNotIn("cache |", s.focus("data.txt", "retry"))
        self.assertIn("cache |", s.focus("data.txt", "retry"))
        self.file.write_text("retry 20")
        self.assertIn("retry 20", s.focus("data.txt", "retry"))
        self.assertIn("33.3%", s.stats())

    def test_private(self):
        self.file.write_text(
            "hello\nSYNTHETIC_TOKEN=example\nhello\nAuthorization: Bearer abcdef\nhello\n-----BEGIN PRIVATE KEY-----\nhello hidden\n-----END PRIVATE KEY-----"
        )
        out = s.focus("data.txt", "hello")
        for value in ["example", "abcdef", "hidden"]:
            self.assertNotIn(value, out)
        self.assertIn("[REDACTED]", out)
        with self.assertRaises(ValueError):
            s.focus("data.txt", "password=example")

    def test_paths(self):
        self.file.write_text("ok")
        for path in ["../data.txt", str(self.file.resolve()), ".env", "secret.txt"]:
            with self.assertRaises(ValueError):
                e.read(path)
        try:
            Path("alias").symlink_to(self.file)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            e.read("alias")

    def test_binary(self):
        self.file.write_bytes(b"abc\0")
        with self.assertRaises(ValueError):
            e.read(self.file)

    def test_json(self):
        self.file.write_text(
            '{"users":[{"name":"Eva","api_key":"hidden","password":{"value":"hidden"}}]}'
        )
        result = s.json_focus("data.txt", "users")
        self.assertIn('["users"][0]["name"]', result)
        self.assertNotIn("hidden", result)

    def test_terminal(self):
        self.file.write_text("\033[31mERROR\033[0m")
        self.assertNotIn("\033", s.terminal("data.txt"))

    def test_local(self):
        source = (
            "".join(f"desk {n}\n" for n in range(99)) + "token=example\nRefunds within 14 days."
        )
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(e, "rank", return_value=[101]) as rank,
        ):
            out = e.focus_text(source, "How long can I return goods?")
            self.assertIn("14 days", out)
            self.assertIn(101, rank.call_args.args[1])
            self.assertNotIn("example", str(rank.call_args))

    def test_fallback(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(e, "rank", side_effect=ValueError),
        ):
            self.assertIn("fallback", e.focus_text("payment due today", "payment", "semantic"))
            self.assertIn("today", e.focus_text("payment due today", "payment", "semantic"))

    def test_lite(self):
        with patch.object(e, "rank", side_effect=AssertionError):
            e.focus_text("routine\n" * 50, "how long until expiration")
            self.assertIn("fallback", e.focus_text("routine", "routine", "semantic"))

    def test_git(self):
        def git(*args):
            subprocess.run(["git", *args], check=True, capture_output=True)

        git("init", "-q")
        Path("app.py").write_text("import util\n# example\n")
        Path("util.py").write_text("value=1\n")
        git("add", "app.py", "util.py")
        self.assertIn("app.py imports util.py", s.repository("example").replace("\\", "/"))
        self.assertIn("example", s.changes("example", True))
        Path("app.py").write_text("import util\n# updated\n")
        self.assertIn("updated", s.changes("updated"))

    def test_bad_model_output(self):
        with patch("httpx.Client.post") as post:
            response = post.return_value.raise_for_status.return_value
            for raw in ["[false]", "[999]", '["1"]', "[]", "not JSON"]:
                response.json.return_value = {"choices": [{"message": {"content": raw}}]}
                with self.assertRaises(ValueError):
                    e.rank("query", {1: "row"})

    def test_cache_contains_no_plaintext(self):
        e.focus_text("MARKER_SOURCE_23998", "MARKER_QUERY_90716")
        db = Path.home() / ".cache/omni-trim/v2.sqlite"
        self.assertNotIn(b"MARKER_", db.read_bytes())

    def test_staged_private_path(self):
        subprocess.run(["git", "init", "-q"], check=True)
        Path(".env").write_text("hidden-value")
        subprocess.run(["git", "add", "-f", ".env"], check=True)
        self.assertNotIn("hidden-value", s.changes("hidden-value", True))
        self.assertNotIn("hidden-value", s.repository("hidden-value"))

    def test_exact_skips_inference(self):
        with (
            patch.dict(os.environ, OMNI_TRIM_BACKEND="ollama"),
            patch.object(e, "rank", side_effect=AssertionError),
        ):
            self.assertIn("literal", e.focus_text("hello there world\n" * 45, "hello there world"))
