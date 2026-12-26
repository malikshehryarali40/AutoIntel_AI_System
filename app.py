"""AutoIntel AI Streamlit dashboard."""
from __future__ import annotations

import tempfile
import time
import html
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from config import ConfigurationError, load_settings
from utils import CATEGORIES, MARKETS, MAX_TOPIC, SUGGESTED_TOPICS, ResearchError, ResearchRequest, ResearchReport

st.set_page_config(page_title="AutoIntel AI", page_icon="🚘", layout="wide", initial_sidebar_state="auto")
# Self-contained styles avoid a separate stylesheet deployment dependency.
STYLES = """
<style>
:root {--ai-bg:#f0f3f0;--ai-ink:#172c33;--ai-muted:#526a6f;--ai-line:#dbe4df;--ai-accent:#146c61}
.stApp,[data-testid="stAppViewContainer"] {background:var(--ai-bg);color:var(--ai-ink)}
[data-testid="stHeader"] {background:rgba(240,243,240,.97)}
.block-container,[data-testid="stMainBlockContainer"] {max-width:1360px;padding:4.8rem 2.35rem 4rem}
[data-testid="stSidebar"] {background:#f9fbf9;border-right:1px solid #d5e0db}
.stMarkdown p,.stMarkdown h1,.stMarkdown h2,.stMarkdown h3,.stMarkdown h4,.stMarkdown li,.stMarkdown ul,.stMarkdown ol {color:var(--ai-ink)}
[data-testid="stCaptionContainer"] p {color:var(--ai-muted)!important}
[data-testid="stWidgetLabel"] p {color:var(--ai-ink)!important;font-weight:650}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label {color:var(--ai-ink)}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {color:#536d71!important}
[data-testid="stTextArea"] textarea,[data-testid="stTextInput"] input {background:#fff!important;color:#172c33!important}
[data-testid="stTextArea"] textarea::placeholder {color:#6f8587!important}
[data-baseweb="select"] > div {background:#fff!important;color:#172c33!important;border-color:#b7cdc5!important}
[data-baseweb="select"] > div * {color:#172c33!important}
[data-baseweb="popover"] {background:white}
[data-baseweb="menu"] {background:white}
[data-baseweb="menu"] * {color:#172c33!important}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stVerticalBlockBorderWrapper"] > div {border-color:#cfded7;border-radius:16px;background:#fff}
.stButton button,.stDownloadButton button {border-radius:9px;background:white;color:#1e4347;border-color:#b8cfc4;font-weight:650;
transition:border-color .15s,background .15s}
.stButton button p,.stDownloadButton button p {color:inherit;font-weight:inherit}
.stButton button:hover,.stDownloadButton button:hover {background:#e3f0e8;border-color:#418b77;color:#145f55}
.stButton button[kind="primary"] {background:#146c61;border-color:#146c61;color:white}
.stButton button[kind="primary"]:hover {background:#0d5248;border-color:#0d5248;color:white}
.stButton button:disabled,.stDownloadButton button:disabled {color:#8ba2a0;background:#f3f5f3}
[data-testid="stMetricLabel"] p {color:#526a6f!important}
[data-testid="stMetricValue"] {color:#172c33!important}
.ai-brand {display:flex;gap:.8rem;align-items:center;margin:0 0 1.4rem}
.ai-logo {border-radius:10px;width:41px;height:41px;display:flex;align-items:center;justify-content:center;background:#153b42;
font-weight:900;color:white;letter-spacing:-.09em;font-size:1.1rem}
.ai-brand strong {display:block;color:#17373f;font-size:1.3rem;letter-spacing:-.045em}
.ai-brand small {display:block;color:#5a7579;font-size:.66rem;letter-spacing:.14em;text-transform:uppercase;font-weight:700}
.ai-sidebar-label {font-size:.7rem;color:#617b7d;font-weight:750;letter-spacing:.17em;text-transform:uppercase;margin:1rem 0 .6rem}
.ai-connect {background:#e8f3e8;border:1px solid #bdd8c4;border-radius:11px;padding:.85rem;font-size:.8rem;color:#28634f;margin:.9rem 0}
.ai-connect.off {background:#fff5e0;border-color:#e7d2a3;color:#8b642a}
.ai-connect strong {display:block;font-size:.85rem;color:inherit}
.ai-connect small {display:block;font-size:.75rem;margin-top:.2rem;color:inherit}
.ai-dot {display:inline-block;width:8px;height:8px;border-radius:50%;background:#3a946f;margin-right:.4rem}
.ai-connect.off .ai-dot {background:#cc922b}
.ai-top {display:flex;justify-content:space-between;align-items:center;font-size:.75rem;text-transform:uppercase;
letter-spacing:.17em;color:#567278;font-weight:750;margin:0 0 1.05rem}
.ai-top b {color:#146c61}
.ai-hero {position:relative;overflow:hidden;display:grid;grid-template-columns:1.65fr 1fr;align-items:center;
gap:1rem;background:linear-gradient(120deg,#12343c,#1e4e4e);border-radius:19px;color:white;
padding:2.1rem 2.2rem;margin-bottom:1rem;box-shadow:0 13px 35px rgba(23,60,65,.11)}
.ai-eyebrow {color:#b0d8b4;letter-spacing:.19em;text-transform:uppercase;font-size:.68rem;font-weight:800}
.ai-hero h1 {color:#fff!important;font-size:clamp(2.2rem,5vw,3.3rem);letter-spacing:-.053em;line-height:1.08;
padding:.6rem 0 .15rem;margin:0;font-weight:760}
.ai-hero h1 span {color:#b9e2b9}
.ai-hero p {margin:.5rem 0 1rem;max-width:43rem;color:#e4f1e9;line-height:1.5;font-size:1rem}
.ai-tags {display:flex;flex-wrap:wrap;gap:.48rem}
.ai-tags span {font-size:.62rem;color:#e6f3e7;border:1px solid #688782;border-radius:5px;padding:.36rem .55rem;
letter-spacing:.1em;font-weight:750;background:rgba(239,248,237,.06)}
.ai-map {position:relative;min-height:155px;display:flex;align-items:center;justify-content:center}
.ai-map .ring {width:145px;height:145px;border:1px solid #90b7a3;border-radius:50%;display:grid;place-items:center;position:relative}
.ai-map .ring::before {content:"";position:absolute;width:100%;height:100%;border:1px dashed #a7c5b5;border-radius:50%;transform:scale(.76)}
.ai-map .ring::after {content:"";position:absolute;width:100%;height:100%;border:1px solid #6d9b8d;border-radius:50%;transform:scale(1.16)}
.ai-map .code {font-size:1.05rem;color:#bddcc0;font-weight:800;letter-spacing:.1em;z-index:1;text-align:center}
.ai-map .code small {display:block;font-size:.58rem;letter-spacing:.13em;color:#e4f3e9;margin-top:.2rem}
.ai-map .cross {position:absolute;width:85%;height:1px;background:#729b90;opacity:.45}
.ai-map .cross.v {height:92%;width:1px}
.ai-map .corner {position:absolute;bottom:0;right:0;font-size:.57rem;color:#c1d3c8;letter-spacing:.15em;line-height:1.5}
.ai-sectionlabel {font-size:.69rem;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:#168070;margin:0 0 .25rem}
.ai-heading {font-size:1.6rem;color:#172c33;letter-spacing:-.035em;font-weight:780;margin:0 0 .3rem}
.ai-intro {color:#5b7072;font-size:.85rem;line-height:1.5;margin:0 0 1rem}
.ai-process {padding:.75rem 0;display:grid;gap:.75rem}
.ai-process-row {display:grid;grid-template-columns:28px 1fr;gap:.65rem;align-items:start}
.ai-process-row b {font-size:.89rem;color:#21464a}
.ai-process-row small {display:block;font-size:.76rem;color:#5f7778;line-height:1.4}
.ai-process-index {width:27px;height:27px;border-radius:7px;background:#e5f1e6;color:#187465;font-size:.7rem;
display:grid;place-items:center;font-weight:800}
.ai-metrics {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;margin:.15rem 0 1.35rem}
.ai-metric {background:white;border:1px solid #d9e5df;border-radius:11px;padding:.95rem 1.15rem;min-width:0}
.ai-metric small {font-size:.68rem;font-weight:750;color:#567278;letter-spacing:.075em;text-transform:uppercase;display:block}
.ai-metric b {font-size:1.45rem;display:block;color:#173d43;letter-spacing:-.035em;margin:.25rem 0 0;overflow-wrap:anywhere}
.ai-report-banner {background:#e7f2e9;border:1px solid #c1d9c6;border-radius:12px;padding:1rem 1.2rem;
display:flex;justify-content:space-between;align-items:center;gap:.7rem;flex-wrap:wrap}
.ai-report-banner strong {color:#1f6754;font-size:.9rem;font-weight:750}
.ai-report-banner small {color:#496c62;font-size:.76rem}
.ai-empty {background:#fff;border:1px dashed #b8cdc3;border-radius:16px;padding:1.8rem;text-align:center;color:#51756b}
.ai-empty strong {display:block;color:#264d48;font-size:1rem;margin-bottom:.3rem}
.ai-empty small {font-size:.85rem;color:#617c76}
.ai-brief {color:#146c61;font-weight:800;font-size:.72rem;letter-spacing:.14em;text-transform:uppercase}
.stMarkdown a {color:#126f64}
[data-testid="stAlert"] {border-radius:9px}
@media(max-width:850px) {
 .block-container,[data-testid="stMainBlockContainer"] {padding:4.8rem 1rem 3rem}
 .ai-hero {padding:1.5rem;grid-template-columns:1fr;margin-bottom:.8rem}
 .ai-hero h1 {font-size:2.25rem}
 .ai-map {display:none}
 .ai-metrics {grid-template-columns:repeat(3,minmax(0,1fr));gap:.4rem}
 .ai-metric {padding:.65rem}
 .ai-metric small {font-size:.57rem}
 .ai-metric b {font-size:1.05rem}
 .ai-top {font-size:.62rem;letter-spacing:.08em}
}
@media(prefers-reduced-motion:reduce) {.stButton button,.stDownloadButton button {transition:none}}
</style>
"""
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
    # Dynamic values are escaped in static project-owned markup. Model text stays safe Markdown.
    label = html.escape(report.request.market)
    sources = len(report.sources)
    st.html(f'<div class="ai-report-banner"><strong>RESEARCH BRIEF / COMPLETE</strong><small>{label} · {sources} cited sources · {report.created:%d %b %Y}</small></div>')
    with st.container(border=True):
        st.markdown(report.markdown, unsafe_allow_html=False)
        st.download_button(
            "Download Markdown report", report.markdown, file_name="research_brief.md",
            mime="text/markdown", key=f"download_{report.path.parent.name}", icon=":material/download:",
            type="primary", width="stretch",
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
            # Load the research engine only when a configured request is submitted.
            # Optional provider/runtime initialization must not block the UI startup.
            from crew import run_research
            report = run_research(request, settings, output_root=_output_root(), progress=progress)
        except ImportError:
            status.update(label="Research not completed", state="error", expanded=True)
            st.error("Research engine dependencies are unavailable. Check requirements.txt and the deployment environment.")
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
    st.html("""
    <section class="ai-hero">
      <div>
        <div class="ai-eyebrow">MARKET INTELLIGENCE / RESEARCH DESK</div>
        <h1>Drive decisions<br>with <span>better evidence.</span></h1>
        <p>Investigate vehicles, manufacturers and emerging markets in Pakistan and around the world with traceable search references.</p>
        <div class="ai-tags"><span>AUTOMOTIVE</span><span>SOURCE REFERENCES</span><span>MARKDOWN EXPORT</span></div>
      </div>
      <div class="ai-map" aria-hidden="true"><div class="cross"></div><div class="cross v"></div>
        <div class="ring"><div class="code">AUTO<br>INTEL<small>RESEARCH / AI</small></div></div>
        <div class="corner">MARKET SCOPE<br>PK / INTL.</div>
      </div>
    </section>
    """)


def _metrics() -> None:
    report = st.session_state["research_result"]
    history = st.session_state["research_history"]
    last_sources = len(report.sources) if report else (len(history[0].sources) if history else 0)
    # Real counts from this browser session only.
    st.html(f"""
    <div class="ai-metrics">
       <div class="ai-metric"><small>Session briefs</small><b>{len(history)}</b></div>
       <div class="ai-metric"><small>Last cited sources</small><b>{last_sources}</b></div>
       <div class="ai-metric"><small>Markets supported</small><b>{len(MARKETS)}</b></div>
    </div>
    """)


def _research_screen() -> None:
    _hero()
    _metrics()
    workspace, guide = st.columns([1.9, 1], gap="medium")
    with workspace:
        with st.container(border=True):
            st.html('<div class="ai-sectionlabel">01 / WORKSPACE</div><div class="ai-heading">Create a new brief</div><p class="ai-intro">Define the question, target category and market to focus your evidence search.</p>')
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
            st.html('<div class="ai-sectionlabel">02 / IDEAS</div><div class="ai-heading">Start with a topic</div><p class="ai-intro">Load a focused research question into your workspace.</p>')
            for i, label in enumerate(SUGGESTED_TOPICS):
                st.button(label, key=f"idea_{i}", width="stretch", on_click=_load_example, args=(label,))
        with st.container(border=True):
            st.html("""
            <div class="ai-sectionlabel">03 / METHOD</div><div class="ai-heading">Evidence workflow</div>
            <div class="ai-process">
              <div class="ai-process-row"><span class="ai-process-index">01</span><div><b>Search</b><small>Find relevant source titles and snippets.</small></div></div>
              <div class="ai-process-row"><span class="ai-process-index">02</span><div><b>Analyze</b><small>Generate a brief with references to retrieved sources.</small></div></div>
              <div class="ai-process-row"><span class="ai-process-index">03</span><div><b>Review</b><small>Open source links, verify claims and export your brief.</small></div></div>
            </div>
            """)
    report = st.session_state["research_result"]
    if report:
        st.divider()
        _result(report)
    else:
        st.html('<div class="ai-empty"><strong>No brief generated in this workspace yet.</strong><small>Submit a focused research question above. Your evidence-backed Markdown report will appear here.</small></div>')


def _history_screen() -> None:
    st.html('<div class="ai-sectionlabel">SESSION / ARCHIVE</div><div class="ai-heading">Research history</div>')
    st.caption("The latest 12 successful reports in this browser session. Download any report you want to keep.")
    history = st.session_state["research_history"]
    if not history:
        st.info("No saved briefs in this session. Generate a brief from the Research tab.")
        st.html('<div class="ai-empty"><strong>Your research library is empty.</strong><small>Generated reports are stored in this session only.</small></div>')
        return
    st.button("Clear history", on_click=_clear_history, icon=":material/delete:")
    selected = st.selectbox(
        "Select a brief", options=list(range(len(history))),
        format_func=lambda i: f"{history[i].created:%H:%M UTC} · {history[i].title}",
    )
    _result(history[selected])


def _about_screen() -> None:
    st.html('<div class="ai-sectionlabel">PRODUCT / METHODOLOGY</div><div class="ai-heading">About AutoIntel AI</div>')
    with st.container(border=True):
        st.subheader("A focused automotive research analyst")
        st.write("One CrewAI analyst, one task, and a bounded live search. The browser dashboard and CLI share the same research pipeline.")
        st.write("Evidence comes from Serper search titles and snippets. Citation checks reject references that were not returned during the current run, but do not independently verify a publisher’s claims.")
        st.write("Reports are kept in a temporary, session-specific folder on the server and are not a permanent archive.")
        st.caption("Built by Shehryar Ali.")


_initialize()
st.html(STYLES)
st.html('<div class="ai-top"><b>AUTOINTEL AI</b><span>RESEARCH DESK / AUTOMOTIVE INDUSTRY</span></div>')
with st.sidebar:
    st.html('<div class="ai-brand"><div class="ai-logo">AI</div><div><strong>AutoIntel</strong><small>Research workspace</small></div></div>')
    st.html('<div class="ai-sidebar-label">WORKSPACE</div>')
    page = st.radio("Navigation", ["Research", "History", "About"], key="navigation", label_visibility="collapsed")
    st.divider()
    st.html('<div class="ai-sidebar-label">PROVIDER STATUS</div>')
    try:
        _settings()
    except ConfigurationError:
        st.html('<div class="ai-connect off"><strong><span class="ai-dot"></span>Setup required</strong><small>Configure Gemini + Serper secrets.</small></div>')
    else:
        st.html('<div class="ai-connect"><strong><span class="ai-dot"></span>Configured</strong><small>Live access checked on each research run.</small></div>')
    st.caption("Reports are temporary and session-specific.")
    st.caption("CrewAI · Gemini · Serper")
    st.caption("Built by Shehryar Ali")

if page == "Research":
    _research_screen()
elif page == "History":
    _history_screen()
else:
    _about_screen()
