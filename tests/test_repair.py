"""Offline regression checks. Temporary local data, no calls to OpenAI."""

import csv
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document

import lab
import report


def sample(text, i=0, inn=1, out=1, usd="0"):
    return {
        "time": "2026-12-29T00:00:00",
        "model": lab.MODEL,
        "id": "demo_" + str(i),
        "status": "completed",
        "reason": None,
        "answer": text,
        "usage": {"input_tokens": inn, "output_tokens": out, "total_tokens": inn + out},
        "usd": usd,
    }


class TestRepair(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.results = self.root / "results"
        for k, v in [("RESULTS", self.results), ("ROOT", self.root)]:
            obj = patch.object(lab, k, v)
            obj.start()
            self.addCleanup(obj.stop)
        self.enterContext(patch.object(report, "ROOT", self.root))
        self.old = lab.read_state()
        self.old["hello"] = [
            sample("Orbit 团队，大家好！Hello World", 0, 24, 14, "0.000009400")
        ]
        self.old["manual"] = [
            sample(t, n, inn, out, usd)
            for n, (t, inn, out, usd) in enumerate(
                [
                    ("Q7", 51, 6, "0.000008100"),
                    ("Q7，90", 85, 8, "0.000012500"),
                    ("12:20", 128, 7, "0.000016300"),
                    ("Q7，12:35", 168, 10, "0.000021800"),
                    ("青禾，Q7，12:45", 210, 13, "0.000027500"),
                ],
                1,
            )
        ]
        self.old["compare"] = [sample("comparison sample")]
        self.old["errors"] = [
            ["t", "manual", 1, "old error", "retry"],
            ["t", "hello", 1, "hello error", "hint"],
        ]
        self.old["partial"] = [
            dict(sample("test"), group="manual"),
            dict(sample("another"), group="compare"),
        ]
        lab.save(self.old)
        self.shot = self.root / "screenshots"
        self.shot.mkdir()
        for g in ["manual", "hello", "chain"]:
            (self.shot / (g + ".png")).write_bytes(b"offline-placeholder")
        (self.results / "Orbit-Responses.docx").write_bytes(b"old report stub")

    def run_cmd(self, *args, expected=0):
        out = io.StringIO()
        with (
            patch.object(sys, "argv", ["lab.py", *args]),
            redirect_stdout(out),
            patch("openai.OpenAI", side_effect=AssertionError("no network")),
        ):
            self.assertEqual(lab.main(), expected, out.getvalue())
        return out.getvalue()

    def test_blocks_wrong_pairs(self):
        for argv in [("manual",), ("show", "manual"), ("show",), ("all",), ("report",)]:
            output = self.run_cmd(*argv, expected=1)
            self.assertIn("repair", output)
            self.assertNotIn("Q7", output)
        self.assertIn("Hello World", self.run_cmd("show", "hello"))
        self.assertEqual(lab.read_state(), self.old)

    def test_legacy_backup_and_new_csv(self):
        original = {f.name: f.read_bytes() for f in self.results.iterdir()}
        output = self.run_cmd("repair")
        self.assertIn("manual", output)
        (backup,) = (self.results / "backups").iterdir()
        for name, content in original.items():
            self.assertEqual((backup / name).read_bytes(), content)
        self.assertTrue((backup / "screenshots" / "manual.png").is_file())
        self.assertFalse((self.shot / "manual.png").exists())
        for g in ["hello", "chain"]:
            self.assertTrue((self.shot / (g + ".png")).is_file())
        state = lab.read_state()
        self.assertFalse(state["manual"])
        for g in ["hello", "compare"]:
            self.assertEqual(state[g], self.old[g])
        self.assertEqual([p["group"] for p in state["partial"]], ["compare"])
        self.assertEqual([r[1] for r in state["errors"]], ["hello"])
        with (self.results / "usage.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(
                [r["group"] for r in csv.DictReader(f)], ["hello", "compare"]
            )
        self.assertIn("0/5", self.run_cmd("show", "manual"))
        self.run_cmd("repair")
        self.assertEqual(len(list((self.results / "backups").iterdir())), 1)
        # Ignore placeholder files when rendering a report without real screenshots.
        with patch.object(report, "ROOT", self.root / "without-images"):
            self.run_cmd("report")
        xml = Document(self.results / "Orbit-Responses.docx")._element.xml
        self.assertNotIn("Q7", xml)
        self.assertIn("小明", xml)
        self.assertIn("Hello World", xml)

    def test_selective_and_chain_archive(self):
        self.old["chain"] = self.old["manual"][:2]
        lab.save(self.old)
        self.run_cmd("repair", "manual")
        self.assertEqual(lab.read_state()["chain"], self.old["chain"])
        self.run_cmd("chain", expected=1)
        self.run_cmd("repair", "chain")
        self.assertEqual(lab.read_state()["chain"], [])
        self.assertIn("0/5", self.run_cmd("show", "chain"))

    def test_replay_and_topic_change(self):
        self.run_cmd("repair")
        state = lab.read_state()
        answers = ["苹果", "8 个", "6 个", "4 个", "小明，苹果，4 个"]

        def fake(_, group, rows):
            n = len(rows)
            return SimpleNamespace(
                usage=None,
                model=lab.MODEL,
                id="fixture" + str(n),
                status="completed",
                output_text=answers[n],
            )

        with (
            patch.object(lab, "ask", side_effect=fake) as transport,
            redirect_stdout(io.StringIO()),
        ):
            for name in lab.CHATS:
                self.assertTrue(lab.collect(None, name, state))
                self.assertTrue(lab.collect(None, name, lab.read_state()))
            self.assertEqual(transport.call_count, 10)
        self.assertIn("小明，苹果，4 个", self.run_cmd("show", "manual"))
        self.assertNotIn("Q7", self.run_cmd("show", "manual"))
        self.run_cmd("repair")
        self.assertEqual(lab.read_state(), state)
        with patch.object(lab, "QUESTIONS", ["题目修改", *lab.QUESTIONS[1:]]):
            self.run_cmd("all", expected=1)
            self.run_cmd("report", expected=1)
            self.run_cmd("repair")
            self.assertEqual(lab.read_state()["manual"], [])
            self.assertEqual(lab.read_state()["chain"], [])
        self.assertEqual(lab.read_state()["hello"], self.old["hello"])

    def test_backup_error_leaves_session(self):
        with (
            patch("shutil.copy2", side_effect=PermissionError("test")),
            self.assertRaises(PermissionError),
        ):
            self.run_cmd("repair")
        self.assertEqual(lab.read_state(), self.old)
        self.assertTrue((self.shot / "manual.png").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
