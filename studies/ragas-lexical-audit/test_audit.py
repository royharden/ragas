"""Bounded offline acceptance tests; launch exclusively via offline.py."""
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

# These assertions run before the first Ragas import, rather than in a late fixture.
assert "ragas" not in sys.modules
assert os.environ["RAGAS_DO_NOT_TRACK"] == "true"
assert not any(x in os.environ for x in ("OPENAI_API_KEY", "AWS_PROFILE",
                                       "ANTHROPIC_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS"))
for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME",
            "XDG_DATA_HOME", "XDG_CACHE_HOME", "HF_HOME"):
    assert os.environ[key] == os.environ["LEXICAL_AUDIT_TEMP"]
try:
    socket.create_connection(("127.0.0.1", 9))
except OSError as exc:
    assert "network disabled" in str(exc)
else:
    raise AssertionError("network guard missing before import")

import audit
from ragas import _analytics
from ragas.metrics.collections import ExactMatch, StringPresence
assert Path(_analytics.user_data_dir(appname="ragas")).is_relative_to(
    Path(os.environ["LEXICAL_AUDIT_TEMP"]))


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_real_metrics_and_adapter_calls(self):
        case = {"id": "probe", "reference": "Paris", "response": "not Paris"}
        with patch.object(ExactMatch, "ascore", autospec=True,
                          side_effect=ExactMatch.ascore) as exact, patch.object(
                              StringPresence, "ascore", autospec=True,
                              side_effect=StringPresence.ascore) as presence:
            result = audit.score_case(case)
        for spy, cls in ((exact, ExactMatch), (presence, StringPresence)):
            self.assertEqual(spy.call_count, 1)
            self.assertIsInstance(spy.call_args.args[0], cls)
            self.assertEqual(spy.call_args.kwargs, {"reference": "Paris", "response": "not Paris"})
        self.assertEqual((result["exact_match"], result["string_presence"]), (0, 1))

    def test_fixture_and_repeatability(self):
        first, second = self.root / "a.json", self.root / "b.json"
        fixture = Path(__file__).with_name("cases.jsonl")
        self.assertEqual(audit.main([str(fixture), str(first)]), 0)
        self.assertEqual(audit.main([str(fixture), str(second)]), 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        report = json.loads(first.read_text(encoding="utf-8"))
        self.assertEqual(report["note"], "Lexical presence is not factual correctness.")
        self.assertEqual(report["count"], 4)
        self.assertEqual([row["id"] for row in report["cases"]],
                         ["case-mismatch", "different", "equal", "substring-contradiction"])
        self.assertEqual([(row["exact_match"], row["string_presence"])
                          for row in report["cases"]], [(0, 0), (0, 0), (1, 1), (0, 1)])

    def test_invalid_inputs_never_write_results(self):
        good = '{"id":"x","reference":"Paris","response":"Paris"}\n'
        invalid = [("", "zero cases"), ("{", "malformed JSON"),
                   (good + "{", "line 2"), (good + good, "duplicate ID"),
                   (good.replace('"x"', '""'), "empty"),
                   (good.replace('"x"', '"  "'), "empty"),
                   (good.replace('"Paris"', "null", 1), "strings"),
                   (good.replace('"Paris"', "42", 1), "strings"),
                   (good.replace('"x"', "false"), "strings"),
                   ('[]\n', "fields"), ('{}\n', "fields")]
        for text, message in invalid:
            with self.subTest(text=text):
                source, output = self.root / "input.jsonl", self.root / "out.json"
                source.write_text(text, encoding="utf-8")
                for exists in (False, True):
                    if exists:
                        output.write_bytes(b"existing result")
                    errors = io.StringIO()
                    with contextlib.redirect_stderr(errors), patch.object(audit, "score_case") as scorer:
                        self.assertNotEqual(audit.main([str(source), str(output)]), 0)
                    scorer.assert_not_called()
                    self.assertIn(message, errors.getvalue())
                    if exists:
                        self.assertEqual(output.read_bytes(), b"existing result")
                        output.unlink()
                    else:
                        self.assertFalse(output.exists())
                self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["input.jsonl"])

    def test_telemetry_disabled_and_forced_connections_blocked(self):
        import httpx
        import requests
        self.assertTrue(_analytics.do_not_track())
        with patch.object(_analytics.requests, "post") as post:
            _analytics.track(_analytics.IsCompleteEvent(event_type="synthetic-probe"))
        post.assert_not_called()
        for path in ("telemetry", "provider"):
            url = f"http://127.0.0.1:9/{path}"
            with self.subTest(url=url), requests.Session() as session:
                session.trust_env = False
                with self.assertRaisesRegex(OSError, "network disabled"):
                    session.post(url, json={}, timeout=1)
                with self.assertRaisesRegex(httpx.ConnectError, "network disabled"):
                    with httpx.Client(trust_env=False) as client:
                        client.get(url, timeout=1)
        with self.assertRaisesRegex(OSError, "network disabled"):
            with socket.socket() as sock:
                sock.connect_ex(("127.0.0.1", 9))


if __name__ == "__main__":
    unittest.main(verbosity=2)
