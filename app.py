"""AutoIntel AI Streamlit dashboard."""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from config import ROOT, ConfigurationError, load_settings
from crew import run_research
from utils import CATEGORIES, MARKETS, MAX_TOPIC, SUGGESTED_TOPICS, ResearchError, ResearchRequest, ResearchReport

st.set_page_config(page_title="AutoIntel AI", page_icon="🚘", layout="wide", initial_sidebar_state="auto")
SESSION_HISTORY = 12
MIN_SECONDS_BETWEEN_RUNS = 12


def _initialize() -> None:
    for key, value in (
        ("research_topic", ""), ("research_category", CATEGORIES[0]), ("research_market", MARKETS[0]),
        ("research_history", []), ("research_result", None), ("last_attempt", None),
        ("navigation", "Research"),
    ):
        st.session_state.setdefault(key, value)


def _load_example(label: str) -> None:
    topic, category, market = SUGGESTED_TOPICS[label]
    st.session_state.update(research_topic=topic, research_category=category, research_market=market)


def _clear_form() -> None:
    st.session_state.update(research_topic="", research_category=CATEGORIES[0], research_market=MARKETS[0], research_result=None)


def _clear_history() -> None:
    st.session_state.update(research_history=[], research_result=None)
    # A session owns its private directory; no shared or other user files are removed.
    folder = st.session_state.get("session_files")
    if folder:
        folder.cleanup()
        del st.session_state["session_files"]


def _output_root() -> Path:
    if "session_files" not in st.session_state:
        st.session_state["session_files"] = tempfile.TemporaryDirectory(prefix="autointel-session-")
    return Path(st.session_state["session_files"].name)


def _settings():
    try:
        secrets = st.secrets.to_dict()
    except StreamlitSecretNotFoundError:
        secrets = {}
    return load_settings(secrets)


def _result(report: ResearchReport) -> None:
    st.markdown(report.markdown, unsafe_allow_html=False)
    st.download_button(
        "Download Markdown report", report.markdown, file_name="research_brief.md",
        mime="text/markdown", key=f"download_{report.path.parent.name}", icon=":material/download:",
    )


def _remember(report: ResearchReport) -> None:
    history = st.session_state["research_history"]
    history.insert(0, report)
    if len(history) > SESSION_HISTORY:
        evicted = history.pop()
        try:
            evicted.path.unlink(missing_ok=True)
            evicted.path.parent.rmdir()
        except OSError:
            pass
    st.session_state["research_result"] = report


def _run() -> None:
    try:
        request = ResearchRequest.checked(
            st.session_state["research_topic"], st.session_state["research_category"],
            st.session_state["research_market"],
        )
        settings = _settings()
        last = st.session_state["last_attempt"]
        if last is not None and time.monotonic() - last < MIN_SECONDS_BETWEEN_RUNS:
            raise ResearchError("Wait a few seconds before running another research question.")
        st.session_state["last_attempt"] = time.monotonic()
        st.session_state["research_result"] = None
    except (ConfigurationError, ResearchError) as exc:
        st.warning(str(exc))
        return

    with st.status("Preparing automotive research…", expanded=True) as status:
        def progress(stage: str) -> None:
            status.update(label=stage)

        try:
            report = run_research(request, settings, output_root=_output_root(), progress=progress)
        except ResearchError as exc:
            status.update(label="Research not completed", state="error", expanded=True)
            st.error(str(exc))
        except OSError:
            status.update(label="Research not completed", state="error", expanded=True)
            st.error("The workspace could not save this report. Retry or contact the app operator.")
        else:
            _remember(report)
            status.update(label="Brief ready", state="complete", expanded=False)


def _hero() -> None:
    st.markdown(
        """
        <section class="ai-hero">
          <div class="ai-eyebrow">AUTOMOTIVE RESEARCH DESK</div>
          <h1>AutoIntel <span>AI</span></h1>
          <p>Research vehicles, manufacturers, and markets in Pakistan and around the world.</p>
          <div class="ai-pill-row">
            <span>LIVE SOURCE SEARCH</span><span>TRACEABLE CITATIONS</span><span>MARKDOWN EXPORT</span>
          </div>
        </section>
        """,
        unsafe_allow_html=True,  # Static, project-owned markup only.
    )


def _research_screen() -> None:
    _hero()
    workspace, guide = st.columns([2.15, 1], gap="large")
    with workspace:
        st.header("New brief")
        st.caption("A specific market, comparison and time period usually produce the best results.")
        st.text_area(
            "Research question", key="research_topic", max_chars=MAX_TOPIC, height=112,
            placeholder="Example: How is Pakistan’s public charging network changing?",
        )
        a, b = st.columns(2)
        a.selectbox("Category", CATEGORIES, key="research_category")
        b.selectbox("Geographic market", MARKETS, key="research_market")
        a, b = st.columns([1.35, 1])
        go = a.button("Generate research", type="primary", width="stretch", icon=":material/search:")
        b.button("Clear research", width="stretch", on_click=_clear_form, icon=":material/close:")
        st.caption("Your topic is sent to Gemini and search queries to Serper. Use public information only.")
        if go:
            _run()
    with guide:
        with st.container(border=True):
            st.subheader("Start with a topic")
            for i, label in enumerate(SUGGESTED_TOPICS):
                st.button(label, key=f"idea_{i}", width="stretch", on_click=_load_example, args=(label,))
        with st.container(border=True):
            st.subheader("Read the evidence")
            st.write("Open the sources to check facts and projections. The assistant works from search snippets, not full articles.")
    report = st.session_state["research_result"]
    if report:
        st.divider()
        _result(report)


def _history_screen() -> None:
    st.title("Research history")
    st.caption("The latest 12 successful reports in this browser session. Download any report you want to keep.")
    history = st.session_state["research_history"]
    if not history:
        st.info("No saved briefs in this session. Generate a brief from the Research tab.")
        return
    st.button("Clear history", on_click=_clear_history, icon=":material/delete:")
    selected = st.selectbox(
        "Select a brief", options=list(range(len(history))),
        format_func=lambda i: f"{history[i].created:%H:%M UTC} · {history[i].title}",
    )
    _result(history[selected])


def _about_screen() -> None:
    st.title("About AutoIntel AI")
    st.write("One CrewAI analyst, one task, and a bounded live search. The browser dashboard and CLI share the same research pipeline.")
    st.write("Evidence comes from Serper search titles and snippets. Citation checks reject references that were not returned during the current run, but do not independently verify a publisher’s claims.")
    st.write("Reports are kept in a temporary, session-specific folder on the server and are not a permanent archive.")
    st.caption("Built by Shehryar Ali.")


_initialize()
# GitHub uploads may place the stylesheet at the repository root.
# If neither layout has readable CSS, use Streamlit defaults instead of crashing.
for stylesheet in (ROOT / "assets" / "styles.css", ROOT / "styles.css"):
    try:
        css = stylesheet.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        continue
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    break
with st.sidebar:
    st.markdown("### AUTOINTEL AI")
    st.caption("Pakistan & international markets")
    page = st.radio("Navigation", ["Research", "History", "About"], key="navigation", label_visibility="collapsed")
    st.divider()
    st.caption("Research assistant · Gemini + Serper")

if page == "Research":
    _research_screen()
elif page == "History":
    _history_screen()
else:
    _about_screen()

