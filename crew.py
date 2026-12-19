"""The shared one-agent, one-task research entry point."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import BoundedSemaphore

from config import ROOT, Settings  # Privacy defaults before external imports.
from crewai import Crew, Process

from agents import OUT_OF_SCOPE, build_agent
from tasks import build_task
from utils import ResearchError, ResearchReport, ResearchRequest, assemble_report, parse_output

_IN_FLIGHT = BoundedSemaphore(3)


def build_crew(settings: Settings, request: ResearchRequest):
    agent, search = build_agent(settings, request.market)
    task = build_task(agent, request)
    crew = Crew(
        agents=[agent], tasks=[task], process=Process.sequential,
        memory=False, cache=False, planning=False, verbose=False,
        share_crew=False, tracing=False,
    )
    return crew, search


def _provider_message(exc: Exception) -> str:
    # Classify common provider failures without displaying prompts or raw secrets.
    parts = []
    current = exc
    for _ in range(4):
        if current is None:
            break
        parts.append(f"{type(current).__name__} {str(current)[:1200]}".lower())
        current = current.__cause__ or current.__context__
    joined = " ".join(parts)
    if any(token in joined for token in ("429", "resource_exhausted", "rate limit", "quota")):
        return "Gemini quota or rate limit reached. Check AI Studio limits and try again later."
    if any(token in joined for token in ("401", "403", "permission_denied", "api_key_invalid", "api key not valid")):
        return "Gemini rejected access. Check GEMINI_API_KEY and the model permissions in AI Studio."
    if any(token in joined for token in ("404", "not_found", "model is not supported", "unknown model")):
        return "Gemini could not find this model. Set GEMINI_MODEL to a supported Gemini Flash text model."
    if any(token in joined for token in ("timeout", "timed out", "connection", "503", "unavailable")):
        return "Gemini was unavailable or timed out. Try again shortly."
    return "Research could not finish. Check Gemini and Serper configuration, then try a narrower topic."


def run_research(
    request: ResearchRequest, settings: Settings, *, output_root: Path = ROOT / "output",
    progress: Callable[[str], None] | None = None,
) -> ResearchReport:
    request = ResearchRequest.checked(request.topic, request.category, request.market)
    topic = request.topic
    if OUT_OF_SCOPE.search(topic):
        raise ResearchError("This tool is for public automotive market, policy and technology research only.")
    if not _IN_FLIGHT.acquire(blocking=False):
        raise ResearchError("The research service is busy. Wait for another run to finish, then retry.")
    try:
        if progress:
            progress("Searching public sources and drafting the brief…")
        try:
            crew, search = build_crew(settings, request)
            output = crew.kickoff(inputs={"topic": topic})
        except Exception as exc:
            raise ResearchError(_provider_message(exc)) from None
        if not search.evidence and search.failure:
            raise ResearchError(search.failure)
        draft = parse_output(output)
        if progress:
            progress("Checking citations, figures and report output…")
        return assemble_report(request, draft, search.evidence, output_root)
    finally:
        _IN_FLIGHT.release()
