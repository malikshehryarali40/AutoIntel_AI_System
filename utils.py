"""Evidence records, output validation, safe Markdown rendering and file output."""
from __future__ import annotations

import ipaddress
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, StrictInt

CATEGORIES = (
    "General automotive", "Passenger cars", "Motorcycles", "Electric vehicles",
    "Hybrids", "Commercial vehicles", "Manufacturers", "Market trends", "Emerging technology",
)
MARKETS = ("Pakistan", "Global", "South Asia", "China", "Europe", "North America", "Middle East")
SUGGESTED_TOPICS = {
    "Pakistan EV outlook": ("How are EV adoption and charging infrastructure developing in Pakistan?", "Electric vehicles", "Pakistan"),
    "Hybrid market": ("What is driving hybrid passenger vehicle demand, and what constraints do manufacturers face?", "Hybrids", "Global"),
    "Motorcycle industry": ("How are local production, sales and electric models shaping Pakistan’s motorcycle market?", "Motorcycles", "Pakistan"),
    "Commercial fleets": ("What are the practical barriers to electrifying commercial delivery fleets?", "Commercial vehicles", "Europe"),
}
MAX_TOPIC = 400


class ResearchError(Exception):
    """Safe error message suitable for a user interface."""


@dataclass(frozen=True, slots=True)
class ResearchRequest:
    topic: str
    category: str
    market: str

    @classmethod
    def checked(cls, topic: str, category: str, market: str) -> ResearchRequest:
        topic = " ".join(topic.split())
        if not 8 <= len(topic) <= MAX_TOPIC or not any(c.isalpha() for c in topic):
            raise ResearchError(f"Enter a descriptive automotive research question (8–{MAX_TOPIC} characters).")
        if category not in CATEGORIES or market not in MARKETS:
            raise ResearchError("Select a valid automotive category and market.")
        return cls(topic, category, market)


@dataclass(frozen=True, slots=True)
class Source:
    source_id: int
    title: str
    url: str
    snippet: str
    host: str


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=12, max_length=430)
    kind: Literal["fact", "estimate", "analysis"]
    source_ids: list[StrictInt] = Field(min_length=1, max_length=4)


class ReportDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["ok", "insufficient_evidence", "out_of_scope"]
    title: str = Field(min_length=4, max_length=125)
    overview: list[Claim] = Field(max_length=3)
    findings: list[Claim] = Field(max_length=6)
    facts: list[Claim] = Field(max_length=6)
    trends: list[Claim] = Field(max_length=5)
    challenges: list[Claim] = Field(max_length=5)
    opportunities: list[Claim] = Field(max_length=5)
    conclusion: list[Claim] = Field(max_length=3)


@dataclass(frozen=True, slots=True)
class ResearchReport:
    request: ResearchRequest
    title: str
    markdown: str
    sources: tuple[Source, ...]
    path: Path
    created: datetime


def clean_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c for c in value if c.isprintable() or c.isspace()).split())[:limit]


def safe_source_url(value: object) -> tuple[str, str] | None:
    """Select public HTTP(S) URLs without ever connecting to their hosts."""
    if not isinstance(value, str) or not 8 <= len(value) <= 1500:
        return None
    if any(c.isspace() or not c.isprintable() for c in value) or "\\" in value:
        return None
    try:
        p = urlsplit(value)
        host = (p.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        if p.scheme not in {"https", "http"} or p.username or p.password or p.port not in {None, 80, 443}:
            return None
        if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host):
            return None
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", host.rsplit(".", 1)[-1]):
            return None
        if host.endswith((".local", ".localhost", ".internal", ".test", ".invalid", ".example")):
            return None
        try:
            ipaddress.ip_address(host)
            return None
        except ValueError:
            pass
        query = quote(p.query, safe="%=&?/:,+-._~;@")
        path = quote(p.path or "/", safe="%/:,+-._~;=@")
        scheme = p.scheme.lower()
        return urlunsplit((scheme, host, path, query, "")), host.removeprefix("www.")
    except (ValueError, UnicodeError):
        return None


MARKDOWN_META = re.compile(r"([\\`*_{}\[\]()#+!|~<>])")
INLINE_LINK = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
NUMBER = re.compile(r"(?<!\w)[+-]?\d[\d,]*(?:\.\d+)?\s*%?")


def safe_text(text: str) -> str:
    text = INLINE_LINK.sub("(see source references)", clean_text(text, 1200))
    # Entities, not raw tags, remain text in Markdown viewers.
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return MARKDOWN_META.sub(r"\\\1", text)


def _numeric_tokens(text: str) -> set[str]:
    return {m.group(0).replace(",", "").replace(" ", "").lstrip("+") for m in NUMBER.finditer(text)}


def parse_output(output: object) -> ReportDraft:
    structured = getattr(output, "pydantic", None)
    if isinstance(structured, ReportDraft):
        return structured
    raw = getattr(output, "raw", "")
    if not isinstance(raw, str) or len(raw) > 60_000:
        raise ResearchError("The model did not return a usable report. Try a narrower automotive question.")
    raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.IGNORECASE)
    try:
        return ReportDraft.model_validate_json(raw)
    except ValueError as exc:
        raise ResearchError("The model returned an invalid report. Try a narrower topic or a different Gemini Flash model.") from exc


def render_report(
    request: ResearchRequest, draft: ReportDraft, sources: Mapping[int, Source], now: datetime
) -> tuple[str, tuple[Source, ...]]:
    if draft.status != "ok":
        raise ResearchError(
            "AutoIntel AI only covers public automotive market, policy and technology research."
            if draft.status == "out_of_scope" else
            "Not enough relevant source evidence was found. Try a narrower question, geography or time period."
        )
    used: dict[int, Source] = {}
    sections: list[str] = []
    skipped = 0
    counts: dict[str, int] = {}
    for label, claims in (
        ("Executive overview", draft.overview), ("Key findings", draft.findings),
        ("Facts and statistics", draft.facts), ("Industry trends and insights", draft.trends),
        ("Challenges", draft.challenges), ("Opportunities", draft.opportunities),
        ("Conclusion", draft.conclusion),
    ):
        lines = []
        for claim in claims:
            refs = list(dict.fromkeys(claim.source_ids))
            if not refs or any(n not in sources for n in refs):
                skipped += 1
                continue
            numbers = _numeric_tokens(claim.text)
            evidence_numbers = set().union(*(_numeric_tokens(sources[n].title + " " + sources[n].snippet) for n in refs))
            if numbers - evidence_numbers:
                skipped += 1
                continue
            for n in refs:
                used[n] = sources[n]
            anchors = " ".join(f"[S{n}](<{sources[n].url}>)" for n in refs)
            display = {"fact": "Reported", "estimate": "Estimate / projection", "analysis": "Analysis"}[claim.kind]
            lines.append(f"- **{display}:** {safe_text(claim.text)} {anchors}")
        counts[label] = len(lines)
        fallback = "The retrieved evidence did not support a specific statement for this section."
        sections.append(f"## {label}\n\n" + ("\n".join(lines) if lines else fallback))
    if not counts["Executive overview"] or not counts["Key findings"] or not counts["Conclusion"] or len({s.host for s in used.values()}) < 2:
        raise ResearchError("The draft did not have enough usable evidence or distinct source sites. Try a narrower topic.")
    refs = tuple(used[n] for n in sorted(used))
    source_lines = [f"- **S{s.source_id} · {safe_text(s.host)}**: [{safe_text(s.title)}](<{s.url}>)" for s in refs]
    scope = (
        f"**Topic:** {safe_text(request.topic)}  \n"
        f"**Category:** {safe_text(request.category)} · **Market:** {safe_text(request.market)}  \n"
        f"**Generated:** {now:%Y-%m-%d %H:%M} UTC"
    )
    method = (
        "## Evidence notes\n\n"
        "Based on live search titles and snippets, not full-page review. Open the original sources "
        "to verify dates, scope, figures and methodology. Multiple sites do not guarantee independent corroboration."
    )
    if skipped:
        method += f" {skipped} draft claim(s) were omitted because references or figures could not be matched."
    body = [f"# {safe_text(draft.title)}", scope, *sections, "## Sources\n\n" + "\n".join(source_lines), method]
    return "\n\n".join(body) + "\n", refs


def save_report(content: str, output_root: Path) -> Path:
    """Each run creates a private unique directory; sessions do not share filenames."""
    output_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="run-", dir=output_root))
    try:
        (folder / "research_brief.tmp").write_text(content, encoding="utf-8")
        final = folder / "research_brief.md"
        (folder / "research_brief.tmp").replace(final)
        return final
    except OSError:
        (folder / "research_brief.tmp").unlink(missing_ok=True)
        folder.rmdir()
        raise


def assemble_report(request: ResearchRequest, draft: ReportDraft, sources: Mapping[int, Source], output_root: Path) -> ResearchReport:
    now = datetime.now(timezone.utc)
    markdown, references = render_report(request, draft, sources, now)
    try:
        path = save_report(markdown, output_root)
    except OSError as exc:
        raise ResearchError("The report was generated but could not be saved. Check the output directory permissions.") from exc
    return ResearchReport(request, draft.title, markdown, references, path, now)
