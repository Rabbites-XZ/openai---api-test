"""单元测试及真实 SDK + 模拟传输。不会读取 .env 或连接付费接口。"""

import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx2
from openai import OpenAI

import lab
from accounting import estimated_usd
from experiments import COUNTS, MODEL, QUESTIONS, request_for


class Tests(unittest.TestCase):
    def test_manual_preserves_history(self):
        rows = [{"answer": f"回复{i}"} for i in range(4)]
        args = request_for("manual", rows)
        self.assertFalse(args["store"])
        self.assertNotIn("previous_response_id", args)
        self.assertEqual([m["content"] for m in args["input"][::2]], QUESTIONS)
        self.assertEqual(
            [m["content"] for m in args["input"][1::2]], [r["answer"] for r in rows]
        )

    def test_chain_sends_only_current_prompt_and_id(self):
        first = request_for("chain", [])
        self.assertNotIn("previous_response_id", first)
        current = request_for("chain", [{"id": "first"}, {"id": "second"}])
        self.assertTrue(current["store"])
        self.assertEqual(current["input"], QUESTIONS[2])
        self.assertEqual(current["previous_response_id"], "second")
        self.assertEqual(first["instructions"], current["instructions"])

    def test_one_variable_at_a_time(self):
        for n, key in enumerate(["instructions", "max_output_tokens", "text"]):
            a, b = [request_for("compare", [{}] * (2 * n + i)) for i in (0, 1)]
            self.assertEqual([k for k in a if a[k] != b[k]], [key])
            self.assertEqual(a["input"], b["input"])

    def test_cost_includes_reasoning_only_once(self):
        u = {
            "input_tokens": 100,
            "output_tokens": 20,
            "output_tokens_details": {"reasoning_tokens": 6},
        }
        self.assertEqual(estimated_usd(u), Decimal("0.000020"))
        self.assertIsNone(estimated_usd(u, tier="priority"))
        self.assertIsNone(estimated_usd({}))

    def test_cache_reads_and_writes(self):
        u = {
            "input_tokens": 12000,
            "input_tokens_details": {
                "cached_tokens": 4000,
                "cache_write_tokens": 7000,
                "cache_write_tokens_details": {
                    "ttl_30m_tokens": 3000,
                    "ttl_12h_tokens": 4000,
                },
            },
            "output_tokens": 50,
        }
        self.assertEqual(estimated_usd(u), Decimal("0.001540"))
        u["input_tokens"] = 1
        self.assertIsNone(estimated_usd(u))

    def test_context_boundary(self):
        self.assertEqual(
            estimated_usd({"input_tokens": 272000, "output_tokens": 10}),
            Decimal("0.027205"),
        )
        self.assertEqual(
            estimated_usd({"input_tokens": 272001, "output_tokens": 10}),
            Decimal("0.0544077"),
        )

    def test_all_groups_and_replay(self):
        payloads = []

        def fixture(req):
            self.assertTrue(req.url.path.endswith("/v1/responses"))
            args = json.loads(req.content)
            payloads.append(args)
            n = len(payloads)
            capped = args["max_output_tokens"] == 32
            return httpx2.Response(
                200,
                json={
                    "id": f"resp_offline_{n}",
                    "object": "response",
                    "created_at": 1700000000,
                    "status": "incomplete" if capped else "completed",
                    "incomplete_details": {"reason": "max_output_tokens"}
                    if capped
                    else None,
                    "model": MODEL,
                    "service_tier": "default",
                    "output": [
                        {
                            "id": f"msg_{n}",
                            "type": "message",
                            "role": "assistant",
                            "status": "completed",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": f"offline {n}",
                                    "annotations": [],
                                }
                            ],
                        }
                    ],
                    "usage": {
                        "input_tokens": 30,
                        "input_tokens_details": {
                            "cached_tokens": 0,
                            "cache_write_tokens": 0,
                        },
                        "output_tokens": 5,
                        "output_tokens_details": {"reasoning_tokens": 0},
                        "total_tokens": 35,
                    },
                },
            )

        with (
            TemporaryDirectory() as d,
            patch.object(lab, "RESULTS", Path(d)),
            redirect_stdout(io.StringIO()),
        ):
            data = lab.read_state()
            with OpenAI(
                api_key="offline-only",
                base_url="https://offline.invalid/v1",
                max_retries=0,
                http_client=httpx2.Client(
                    transport=httpx2.MockTransport(fixture), trust_env=False
                ),
            ) as client:
                for group in COUNTS:
                    self.assertTrue(lab.collect(client, group, data))
                for group in COUNTS:
                    self.assertTrue(lab.collect(client, group, lab.read_state()))
            self.assertEqual(len(payloads), 17)
            self.assertTrue(all(p["model"] == MODEL for p in payloads))
            self.assertEqual(payloads[5]["input"][7]["content"], "offline 5")
            self.assertNotIn("previous_response_id", payloads[6])
            self.assertEqual(payloads[10]["previous_response_id"], "resp_offline_10")
            self.assertEqual(data["compare"][2]["status"], "incomplete")
            self.assertEqual(len(Path(d, "usage.csv").read_text().splitlines()), 18)
            self.assertNotIn("offline-only", Path(d, "session.json").read_text())

    def test_report_requires_no_key_or_network(self):
        from docx import Document

        from report import make_report

        with TemporaryDirectory() as d, patch.object(lab, "RESULTS", Path(d)):
            path = Path(d) / "report.docx"
            data = lab.read_state()
            make_report(data, path)
            doc = Document(path)
            self.assertEqual(len(doc.tables[3].rows), 13)
            self.assertIn("待", doc.tables[0].cell(2, 1).text)
            data["hello"] = [
                {
                    "answer": "LOCAL FIXTURE",
                    "status": "completed",
                    "usage": {},
                    "id": "not-for-the-report",
                    "usd": None,
                }
            ]
            make_report(data, path)
            doc = Document(path)
            self.assertEqual(doc.tables[0].cell(2, 1).text, "LOCAL FIXTURE")
            self.assertNotIn("not-for-the-report", doc._element.xml)

    def test_no_secret_during_local_check(self):
        with (
            TemporaryDirectory() as d,
            patch.object(lab, "ROOT", Path(d)),
            patch.object(lab, "RESULTS", Path(d)),
            patch("sys.argv", ["lab.py", "check"]),
        ):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(lab.main(), 1)
                dummy = "sk-" + "local" * 6
                Path(d, ".env").write_text("OPENAI_API_KEY=" + dummy, encoding="utf-8")
                self.assertEqual(lab.main(), 0)
            self.assertNotIn(dummy, out.getvalue())

    def test_sanitized_error(self):
        def deny(req):
            return httpx2.Response(
                401,
                json={
                    "error": {"message": "do-not-copy-this", "code": "invalid_api_key"}
                },
            )

        out = io.StringIO()
        with (
            TemporaryDirectory() as d,
            patch.object(lab, "RESULTS", Path(d)),
            redirect_stdout(out),
        ):
            with OpenAI(
                api_key="offline-only",
                base_url="https://offline.invalid/v1",
                max_retries=0,
                http_client=httpx2.Client(
                    transport=httpx2.MockTransport(deny), trust_env=False
                ),
            ) as client:
                self.assertFalse(lab.collect(client, "hello", lab.read_state()))
            self.assertIn("401", out.getvalue())
            self.assertNotIn(
                "do-not-copy-this", out.getvalue() + Path(d, "session.json").read_text()
            )


if __name__ == "__main__":
    unittest.main()
