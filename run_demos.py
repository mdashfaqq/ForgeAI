"""
ForgeAI Demo Runner
===================
Runs both showcase demos end-to-end in Fast Mode (no LLM required) and
prints a readable summary of every result.

Usage
-----
    python run_demos.py                   # run both demos
    python run_demos.py --demo hr         # HR Policy only
    python run_demos.py --demo spares     # Ship-Spares only
    python run_demos.py --mode full       # Full QA (requires LLM)
    python run_demos.py --interactive     # prompt clarifying questions
    python run_demos.py --output my_runs  # custom output root
"""

import argparse
import sys
import time
import traceback
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Make sure the project root is on the path regardless of where the script
# is invoked from.
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.forgeai_orchestrator import ForgeAIOrchestrator  # noqa: E402


# ---------------------------------------------------------------------------
# ANSI helpers (graceful fallback on terminals that don't support colour)
# ---------------------------------------------------------------------------
def _supports_colour() -> bool:
    import os
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty() and os.name != "nt" or (
        os.name == "nt" and "ANSICON" in os.environ
    )


_USE_COLOUR = _supports_colour()


def _c(code: str, text: str) -> str:
    if not _USE_COLOUR:
        return text
    reset = "\033[0m"
    return f"\033[{code}m{text}{reset}"


def green(t):   return _c("32", t)
def red(t):     return _c("31", t)
def yellow(t):  return _c("33", t)
def cyan(t):    return _c("36", t)
def bold(t):    return _c("1",  t)
def dim(t):     return _c("2",  t)


# ---------------------------------------------------------------------------
# Banner helpers
# ---------------------------------------------------------------------------
WIDTH = 72


def banner(title: str, char: str = "=") -> None:
    print(f"\n{char * WIDTH}")
    print(f"  {title}")
    print(f"{char * WIDTH}")


def section(title: str) -> None:
    print(f"\n{dim('-' * WIDTH)}")
    print(f"  {bold(title)}")
    print(dim("-" * WIDTH))


def tick(msg: str) -> None:
    print(f"  {green('✓')} {msg}")


def cross(msg: str) -> None:
    print(f"  {red('✗')} {msg}")


def info(msg: str) -> None:
    print(f"  {cyan('·')} {msg}")


# ---------------------------------------------------------------------------
# Demo catalogue
# ---------------------------------------------------------------------------
DEMOS = {
    "hr": {
        "label": "Demo 1 — HR Policy Assistant",
        "brief_file": "data/demo1/brief.txt",
        "docs_folder": "data/demo1/docs",
        "description": (
            "An assistant that answers HR policy questions "
            "(leave, benefits, work hours) for shore staff."
        ),
    },
    "spares": {
        "label": "Demo 2 — Ship-Spares Procurement",
        "brief_file": "data/demo2/brief.txt",
        "docs_folder": "data/demo2/docs",
        "description": (
            "An assistant that helps procurement officers look up spare "
            "parts, compare supplier prices, and calculate shipping costs."
        ),
    },
}


# ---------------------------------------------------------------------------
# Single demo runner
# ---------------------------------------------------------------------------
def run_demo(
    key: str,
    fast_mode: bool = True,
    interactive: bool = False,
    output_root: str = "demo_runs",
) -> bool:
    """
    Run one demo end-to-end and print a formatted result card.

    Returns True on success, False on failure.
    """
    cfg = DEMOS[key]
    brief_file  = PROJECT_ROOT / cfg["brief_file"]
    docs_folder = PROJECT_ROOT / cfg["docs_folder"]
    output_dir  = PROJECT_ROOT / output_root / key

    # ---- pre-flight checks ------------------------------------------------
    if not brief_file.exists():
        cross(f"Brief file not found: {brief_file}")
        return False
    if not docs_folder.is_dir():
        cross(f"Documents folder not found: {docs_folder}")
        return False

    banner(cfg["label"])
    info(cfg["description"])
    info(f"Brief    : {brief_file.relative_to(PROJECT_ROOT)}")
    info(f"Documents: {docs_folder.relative_to(PROJECT_ROOT)}")
    info(f"Mode     : {'Fast (deterministic)' if fast_mode else 'Full QA (LLM judging)'}")
    info(f"Output   : {output_dir.relative_to(PROJECT_ROOT)}")
    print()

    brief_text = brief_file.read_text(encoding="utf-8").strip()

    # Progress callback so the user sees live stage updates
    def on_progress(stage: str, pct: int) -> None:
        bar_len = 30
        filled  = int(bar_len * pct / 100)
        bar     = "█" * filled + "░" * (bar_len - filled)
        print(f"\r  [{bar}] {pct:3d}%  {stage:<40}", end="", flush=True)

    orchestrator = ForgeAIOrchestrator(artifacts_dir=str(output_dir))
    start = time.monotonic()

    try:
        report = orchestrator.run(
            brief_text=brief_text,
            document_folder=str(docs_folder),
            interactive=interactive,
            output_dir=str(output_dir / "run"),
            fast_mode=fast_mode,
            progress_callback=on_progress,
        )
    except Exception as exc:
        print()          # close the progress line
        cross(f"Demo failed: {exc}")
        traceback.print_exc()
        return False

    elapsed = time.monotonic() - start
    print()              # close the progress line

    # ---- result card -------------------------------------------------------
    sc = report.scorecard
    score_pct = f"{sc.overall_score:.0%}"
    passed_str = f"{sc.passed}/{sc.total_cases}"

    colour_score = (
        green if sc.overall_score >= 0.8
        else yellow if sc.overall_score >= 0.6
        else red
    )

    section("Results")
    print(f"  {'Agent':<18} {report.agent_definition.name}")
    print(f"  {'Score':<18} {colour_score(bold(score_pct))}")
    print(f"  {'Passed':<18} {passed_str}")
    print(f"  {'Confidence':<18} {report.confidence_level.upper()}")
    print(f"  {'Grounding rate':<18} {sc.grounding_rate:.0%}")
    print(f"  {'Refusal accuracy':<18} {sc.refusal_accuracy:.0%}")
    print(f"  {'Elapsed':<18} {elapsed:.1f}s")
    print(f"  {'Artifacts':<18} {output_dir.relative_to(PROJECT_ROOT)}")

    if report.recommendations:
        section("Recommendations")
        for i, rec in enumerate(report.recommendations, 1):
            print(f"  {i}. {rec}")

    if report.remaining_failures:
        section("Remaining Failures")
        failures = report.remaining_failures
        preview  = ", ".join(failures[:8])
        suffix   = f"  … and {len(failures) - 8} more" if len(failures) > 8 else ""
        print(f"  {red(preview)}{suffix}")

    if sc.overall_score >= 0.8:
        tick(f"{cfg['label']} passed ({score_pct})")
    else:
        cross(f"{cfg['label']} below threshold ({score_pct})")

    return True


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(
        prog="run_demos.py",
        description="Run ForgeAI showcase demos end-to-end.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python run_demos.py                   run both demos in Fast Mode
  python run_demos.py --demo hr         HR Policy demo only
  python run_demos.py --mode full       Full QA with LLM judging
  python run_demos.py --output my_runs  save artifacts to my_runs/
        """,
    )
    parser.add_argument(
        "--demo",
        choices=list(DEMOS.keys()),
        default=None,
        metavar=f"{{{','.join(DEMOS)}}}",
        help="which demo to run (default: both)",
    )
    parser.add_argument(
        "--mode",
        choices=["fast", "full"],
        default="fast",
        help="'fast' = deterministic (no LLM), 'full' = LLM judging (default: fast)",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="prompt clarifying questions during intake (full mode only)",
    )
    parser.add_argument(
        "--output",
        default="demo_runs",
        metavar="DIR",
        help="root directory for output artifacts (default: demo_runs)",
    )
    args = parser.parse_args()

    fast_mode   = args.mode == "fast"
    interactive = args.interactive and not fast_mode
    demos_to_run = [args.demo] if args.demo else list(DEMOS.keys())

    banner("ForgeAI — Demo Runner", char="═")
    info(f"Demos    : {', '.join(DEMOS[k]['label'] for k in demos_to_run)}")
    info(f"Mode     : {'Fast (deterministic — no LLM required)' if fast_mode else 'Full QA (LLM judging)'}")
    info(f"Output   : {args.output}/")

    results: dict[str, bool] = {}
    for key in demos_to_run:
        results[key] = run_demo(
            key,
            fast_mode=fast_mode,
            interactive=interactive,
            output_root=args.output,
        )

    # ---- final summary -----------------------------------------------------
    banner("Summary", char="═")
    all_passed = True
    for key, success in results.items():
        label = DEMOS[key]["label"]
        if success:
            tick(label)
        else:
            cross(label)
            all_passed = False

    if all_passed:
        print(f"\n{green(bold('All demos completed successfully.'))} 🚀\n")
        return 0
    else:
        print(f"\n{red(bold('One or more demos failed.'))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
