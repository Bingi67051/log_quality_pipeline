"""
Log Quality Analysis Pipeline
==============================
Orchestrates all 5 stages end-to-end:
  Stage 1 - Parse          : src/parser.py          -> outputs/parsed_logs.csv
  Stage 2 - Validate (GE)  : src/ge_validator.py    -> outputs/validation_results.json
  Stage 3 - LLM GE Writer  : src/llm1_ge_writer.py  -> outputs/ge_suite_llm.py
                                                        outputs/validation_results_llm.json
  Stage 4 - Pattern engine : src/pattern_engine.py  -> outputs/patterns_found.json
  Stage 5 - LLM Analysis   : src/llm2_analyst.py    -> outputs/analysis_report.txt
  Stage 6 - HTML Report    : src/visualizer.py       -> outputs/pipeline_report.html
"""

import sys
import time
import traceback
from pathlib import Path

# ---------------------------------------------------------------------------
# Make src/ importable without package boilerplate
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from parser          import parse_logs
from ge_validator    import run_validation
from llm1_ge_writer  import run_llm_ge_writer
from pattern_engine  import run_pattern_engine
from llm2_analyst    import run_analysis
from visualizer      import run_visualizer

# ---------------------------------------------------------------------------
# Output files produced by each stage
# ---------------------------------------------------------------------------
OUTPUTS = {
    1: ROOT / "outputs" / "parsed_logs.csv",
    2: ROOT / "outputs" / "validation_results.json",
    3: ROOT / "outputs" / "ge_suite_llm.py",
    4: ROOT / "outputs" / "patterns_found.json",
    5: ROOT / "outputs" / "analysis_report.txt",
    6: ROOT / "outputs" / "pipeline_report.html",
}

DIVIDER = "=" * 72


def _header(stage: int, name: str) -> None:
    print(f"\n{DIVIDER}")
    print(f"  STAGE {stage} — {name}")
    print(DIVIDER)


def _done(stage: int, elapsed: float) -> None:
    out  = OUTPUTS[stage]
    size = f"{out.stat().st_size / 1024:.1f} KB" if out.exists() else "—"
    print(f"\n[Stage {stage}] Complete  ({elapsed:.1f}s)  ->  {out.name}  ({size})")


def _fail(stage: int, exc: Exception) -> None:
    print(f"\n[Stage {stage}] FAILED")
    print(DIVIDER)
    traceback.print_exc()
    print(DIVIDER)
    print("Pipeline stopped.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Pipeline stages
# ---------------------------------------------------------------------------
def stage1_parse() -> float:
    _header(1, "Parse raw logs")
    t0 = time.perf_counter()
    try:
        parse_logs()
    except Exception as exc:
        _fail(1, exc)
    elapsed = time.perf_counter() - t0
    _done(1, elapsed)
    return elapsed


def stage2_validate() -> float:
    _header(2, "Great Expectations validation")
    t0 = time.perf_counter()
    try:
        run_validation()
    except Exception as exc:
        _fail(2, exc)
    elapsed = time.perf_counter() - t0
    _done(2, elapsed)
    return elapsed


def stage3_llm_ge() -> float:
    _header(3, "LLM GE suite writer (Claude)")
    t0 = time.perf_counter()
    try:
        run_llm_ge_writer()
    except Exception as exc:
        _fail(3, exc)
    elapsed = time.perf_counter() - t0
    _done(3, elapsed)
    return elapsed


def stage4_patterns() -> float:
    _header(4, "Pattern engine")
    t0 = time.perf_counter()
    try:
        run_pattern_engine()
    except Exception as exc:
        _fail(4, exc)
    elapsed = time.perf_counter() - t0
    _done(4, elapsed)
    return elapsed


def stage5_analyse() -> float:
    _header(5, "LLM analysis (Claude)")
    t0 = time.perf_counter()
    try:
        run_analysis()
    except Exception as exc:
        _fail(5, exc)
    elapsed = time.perf_counter() - t0
    _done(5, elapsed)
    return elapsed


def stage6_visualize() -> float:
    _header(6, "HTML report (charts + stats)")
    t0 = time.perf_counter()
    try:
        run_visualizer()
    except Exception as exc:
        _fail(6, exc)
    elapsed = time.perf_counter() - t0
    _done(6, elapsed)
    return elapsed


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
def _summary(timings: dict[int, float], total: float) -> None:
    print(f"\n{DIVIDER}")
    print("  PIPELINE COMPLETE — SUMMARY")
    print(DIVIDER)
    stage_names = {
        1: "Parse",
        2: "Validate (GE)",
        3: "LLM GE Writer",
        4: "Patterns",
        5: "LLM Analysis",
        6: "HTML Report",
    }
    for stage, elapsed in timings.items():
        out  = OUTPUTS[stage]
        size = f"{out.stat().st_size / 1024:.1f} KB" if out.exists() else "missing"
        print(f"  Stage {stage} ({stage_names[stage]:<14})  {elapsed:6.1f}s  "
              f"  {out.relative_to(ROOT)}  ({size})")
    print(DIVIDER)
    print(f"  Total time: {total:.1f}s")
    print(DIVIDER)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    print(DIVIDER)
    print("  LOG QUALITY ANALYSIS PIPELINE")
    print(DIVIDER)

    pipeline_start = time.perf_counter()

    timings = {
        1: stage1_parse(),
        2: stage2_validate(),
        3: stage3_llm_ge(),
        4: stage4_patterns(),
        5: stage5_analyse(),
        6: stage6_visualize(),
    }

    _summary(timings, time.perf_counter() - pipeline_start)


if __name__ == "__main__":
    main()
