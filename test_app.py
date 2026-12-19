"""Offline verification. Provider responses are fixtures, never live credentials."""
from __future__ import annotations

import contextlib
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from config import ConfigurationError, DEFAULT_MODEL, load_settings
from agents import MAX_SEARCHES
from crew import build_crew, run_research
import main as cli
import requests
from streamlit.testing.v1 import AppTest
from utils import Claim, ReportDraft, ResearchError, ResearchRequest, Source, assemble_report, render_report, safe_source_url, save_report

ROOT = Path(__file__).resolve().parents[1]
REQ = ResearchRequest.checked("Electric vehicle charging trends", "Electric vehicles", "Pakistan")
NOW = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
SETTINGS = load_settings(
    {"GEMINI_API_KEY": "fixture-gemini-not-a-real-key", "SERPER_API_KEY": "fixture-serper-not-a-real-key"},
    dotenv_path=ROOT / "no_test_dotenv",
)
SOURCES = {
    1: Source(1, "Fixture A", "https://example.org/fixture-a", "A pilot covered 24 public sites.", "example.org"),
    2: Source(2, "Fixture B", "https://example.net/fixture-b", "An industry review noted local constraints.", "example.net"),
}


def fixture_draft() -> ReportDraft:
    first = Claim(text="A pilot covered 24 public sites.", kind="fact", source_ids=[1])
    second = Claim(text="An industry review noted local constraints.", kind="analysis", source_ids=[2])
    return ReportDraft(
        status="ok", title="Electric vehicle charging: test fixture", overview=[first],
        findings=[first, second], facts=[first], trends=[second], challenges=[second],
        opportunities=[], conclusion=[second],
    )


def search_response():
    response = Mock(status_code=200)
    response.json.return_value = {
        "organic": [{"title": s.title, "link": s.url, "snippet": s.snippet} for s in SOURCES.values()]
        + [{"title": "Bad URL", "link": "javascript:alert()", "snippet": "Drop this entry."}],
    }
    return response


class ConfigurationTests(unittest.TestCase):
    def test_default_and_empty_config(self):
        self.assertEqual(SETTINGS.model, DEFAULT_MODEL)
        self.assertNotIn("fixture", repr(SETTINGS))
        with patch.dict("os.environ", {}, clear=True), tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ConfigurationError):
                load_settings({}, dotenv_path=Path(root) / ".env")

    def test_env_and_secret_precedence(self):
        with tempfile.TemporaryDirectory() as root, patch.dict("os.environ", {}, clear=True):
            f = Path(root) / ".env"
            f.write_text("GEMINI_API_KEY=fixture-environment-one\nSERPER_API_KEY=fixture-environment-two\n")
            config = load_settings({"GEMINI_API_KEY": "fixture-streamlit-secret"}, dotenv_path=f)
            self.assertEqual(config.gemini_key.get_secret_value(), "fixture-streamlit-secret")
            self.assertEqual(config.serper_key.get_secret_value(), "fixture-environment-two")


class EvidenceTests(unittest.TestCase):
    def test_rejects_unsafe_urls_and_escapes_link_delimiters(self):
        for url in ("javascript:alert(1)", "http://127.0.0.1", "https://m.example.internal",
                    "https://login@host.com", "https://a.net/\n/path", "https://site.com:23"):
            self.assertIsNone(safe_source_url(url))
        self.assertEqual(safe_source_url("https://example.org/a(b)#test")[0], "https://example.org/a%28b%29")

    def test_output_filters_fake_reference_and_unsupported_number(self):
        draft = fixture_draft()
        draft.findings += [
            Claim(text="This invented statistic is 89%.", kind="fact", source_ids=[1]),
            Claim(text="This invented fact has no source.", kind="fact", source_ids=[99]),
        ]
        output, refs = render_report(REQ, draft, SOURCES, NOW)
        self.assertNotIn("invented", output)
        self.assertIn("[S1](<https://example.org/fixture-a>)", output)
        self.assertIn("2 draft claim(s)", output)
        self.assertEqual(len(refs), 2)

    def test_insufficient_diversity_fails_closed(self):
        with self.assertRaisesRegex(ResearchError, "distinct source"):
            render_report(REQ, fixture_draft(), {1: SOURCES[1]}, NOW)

    def test_concurrent_save_isolated(self):
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(5) as pool:
            paths = list(pool.map(lambda n: save_report(str(n), Path(tmp)), range(12)))
            self.assertEqual(len(set(paths)), 12)
            self.assertEqual([p.read_text() for p in paths], [str(n) for n in range(12)])
            self.assertTrue(all(p.name == "research_brief.md" for p in paths))


class CrewTests(unittest.TestCase):
    def test_one_agent_and_one_task_with_localized_search(self):
        crew, tool = build_crew(SETTINGS, REQ)
        self.assertEqual((len(crew.agents), len(crew.tasks)), (1, 1))
        self.assertEqual(type(crew.agents[0].llm).__name__, "GeminiCompletion")
        self.assertEqual(crew.tasks[0].output_pydantic, ReportDraft)
        self.assertFalse(crew.agents[0].allow_delegation)
        with patch("agents.requests.post", return_value=search_response()) as post:
            for i in range(MAX_SEARCHES + 2):
                data = json.loads(tool._run(f"charging data query {i}"))
            self.assertEqual(post.call_count, MAX_SEARCHES)
            self.assertEqual(post.call_args.args[0], "https://google.serper.dev/search")
            self.assertIn("Pakistan automotive", post.call_args.kwargs["json"]["q"])
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            self.assertEqual(set(tool.evidence), {1, 2})
            self.assertNotIn("fixture-serper-not-a-real-key", tool.model_dump_json())
            self.assertIn("budget", data["error"])

    def test_search_rate_error_is_secret_free(self):
        _, tool = build_crew(SETTINGS, REQ)
        failure = Mock(status_code=429)
        failure.raise_for_status.side_effect = requests.HTTPError("sensitive upstream details", response=failure)
        with patch("agents.requests.post", return_value=failure):
            msg = tool._run("vehicle industry figures")
            self.assertIn("rate limit", msg)
            self.assertNotIn("sensitive", msg)

    def test_real_kickoff_gemini_path_with_mocked_transports(self):
        from google.genai import types

        def provider(*args, **kwargs):
            # Actual SDK response types; give the agent a native tool call first.
            cfg = kwargs.get("config")
            calls = provider.count
            provider.count += 1
            if calls < 2 and cfg and cfg.tools:
                declarations = cfg.tools[0].function_declarations
                name = declarations[0].name
                part = types.Part.from_function_call(
                    name=name, args={"search_query": f"electric vehicles market evidence {calls}"}
                )
                return types.GenerateContentResponse(candidates=[types.Candidate(
                    content=types.Content(role="model", parts=[part]), finish_reason="STOP",
                )])
            else:
                part = types.Part.from_text(text=fixture_draft().model_dump_json())
            return types.GenerateContentResponse(candidates=[types.Candidate(
                content=types.Content(role="model", parts=[part]), finish_reason="STOP",
            )])

        provider.count = 0
        with tempfile.TemporaryDirectory() as tmp, \
             patch("google.genai.models.Models.generate_content", side_effect=provider), \
             patch("agents.requests.post", return_value=search_response()) as search, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            report = run_research(REQ, SETTINGS, output_root=Path(tmp))
            self.assertGreaterEqual(search.call_count, 1)
            self.assertEqual(report.path.read_text(), report.markdown)
            self.assertIn("24 public sites", report.markdown)
            self.assertEqual(report.path.name, "research_brief.md")


class InterfaceTests(unittest.TestCase):
    def test_streamlit_generated_download_history_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = assemble_report(REQ, fixture_draft(), SOURCES, Path(tmp))
            with patch("config.load_settings", return_value=SETTINGS), patch("crew.run_research", return_value=report) as run:
                at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
                self.assertFalse(at.exception)
                next(x for x in at.button if x.label == "Pakistan EV outlook").click().run()
                self.assertIn("Pakistan", at.text_area[0].value)
                next(x for x in at.button if x.label == "Generate research").click().run()
                self.assertFalse(at.exception)
                self.assertTrue(run.called)
                self.assertTrue(at.get("download_button"))
                self.assertTrue(any("24 public sites" in str(m.value) for m in at.markdown))
                at.radio[0].set_value("History").run()
                self.assertTrue(at.get("download_button"))
                next(x for x in at.button if x.label == "Clear history").click().run()
                self.assertTrue(any("No saved briefs" in str(x.value) for x in at.info))

    def test_streamlit_missing_keys_are_reported(self):
        with patch("config.load_settings", side_effect=ConfigurationError("Missing configuration: GEMINI_API_KEY, SERPER_API_KEY.")):
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
            at.text_area[0].set_value(REQ.topic).run()
            next(x for x in at.button if x.label == "Generate research").click().run()
            self.assertFalse(at.exception)
            self.assertTrue(any("Missing configuration" in str(x.value) for x in at.warning))

    def test_cli_prints_the_complete_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = assemble_report(REQ, fixture_draft(), SOURCES, Path(tmp))
            with patch.object(cli, "load_settings", return_value=SETTINGS), \
                 patch.object(cli, "run_research", return_value=report), \
                 contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = cli.main([REQ.topic, "--category", REQ.category, "--market", REQ.market])
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), report.markdown)


if __name__ == "__main__":
    unittest.main()
