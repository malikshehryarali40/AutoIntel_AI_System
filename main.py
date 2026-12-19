"""Console entry point for the same one-agent AutoIntel pipeline."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from config import ROOT, ConfigurationError, load_settings
from crew import run_research
from utils import CATEGORIES, MARKETS, ResearchError, ResearchRequest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AutoIntel AI • evidence-based automotive briefs")
    parser.add_argument("topic", nargs="?", help="Automotive research question")
    parser.add_argument("--category", choices=CATEGORIES, default=CATEGORIES[0])
    parser.add_argument("--market", choices=MARKETS, default=MARKETS[0])
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output")
    args = parser.parse_args(argv)
    try:
        topic = args.topic or input("Automotive research topic: ")
        request = ResearchRequest.checked(topic, args.category, args.market)
        report = run_research(
            request, load_settings(), output_root=args.output_dir,
            progress=lambda stage: print(stage, file=sys.stderr),
        )
    except (ResearchError, ConfigurationError) as exc:
        print(f"AutoIntel AI: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("Research canceled.", file=sys.stderr)
        return 130
    print(report.markdown, end="")
    print(f"Saved: {report.path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
