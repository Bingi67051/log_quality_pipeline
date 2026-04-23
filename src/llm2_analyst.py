"""
Stage 4 – LLM Analyst
Sends pattern findings and validation results to Claude for deep analysis.
"""

import json
from pathlib import Path

import sys
import anthropic
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT             = Path(__file__).resolve().parent.parent
PATTERNS_FILE    = ROOT / "outputs" / "patterns_found.json"
VALIDATION_FILE  = ROOT / "outputs" / "validation_results.json"
OUTPUT_FILE      = ROOT / "outputs" / "analysis_report.txt"

MODEL = "claude-sonnet-4-6"

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """\
You are a senior Windows systems engineer with 20 years of experience diagnosing
Windows Update (CBS/CSI), servicing stack failures, and large-scale deployment issues.
You specialise in reading structured log analysis data and translating it into
actionable engineering insight.

When given log quality analysis data you always produce five sections:

1. ROOT CAUSE ANALYSIS
   Connect ALL patterns into a coherent narrative of what is happening on this system.
   Explain the underlying Windows mechanism responsible for each pattern.

2. CROSS-PATTERN CORRELATIONS
   Identify which patterns are symptoms of the same root cause.
   Explain the causal chain linking them.

3. SYSTEM HEALTH SCORE
   Give an overall health score out of 10 (10 = perfectly healthy).
   Justify the score with specific evidence from the data.

4. PRIORITISED FIX RECOMMENDATIONS
   List specific, actionable remediation steps ordered by priority (highest first).
   For each: state the problem it addresses, the exact fix, and the expected outcome.

5. FAILURE PREDICTION
   Describe in concrete terms what will happen if nothing is fixed —
   timeline, likely failure modes, and business impact.

Be specific, technical, and direct. Reference exact counts, percentages, and
event IDs from the data where relevant.\
"""

# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def run_analysis(
    patterns_path: Path  = PATTERNS_FILE,
    validation_path: Path = VALIDATION_FILE,
    output_path: Path    = OUTPUT_FILE,
) -> str:
    load_dotenv(ROOT / ".env")

    patterns   = json.loads(patterns_path.read_text(encoding="utf-8"))
    validation = json.loads(validation_path.read_text(encoding="utf-8"))

    user_message = f"""\
Below are two JSON files produced by an automated log quality pipeline analysing
2,000 Windows CBS/CSI servicing log entries.

=== FILE 1: patterns_found.json ===
{json.dumps(patterns, indent=2)}

=== FILE 2: validation_results.json (statistics block only) ===
{json.dumps(validation.get("statistics", validation), indent=2)}

Please provide your full analysis covering all five required sections.\
"""

    client = anthropic.Anthropic()

    print(f"Sending data to {MODEL} for analysis...\n")
    print("=" * 72)

    full_response = ""

    # Use a stdout writer that replaces unencodable chars so Unicode symbols
    # (arrows, bullets, etc.) don't crash the Windows cp1252 console.
    safe_out = open(
        sys.stdout.fileno(), mode="w",
        encoding=sys.stdout.encoding or "utf-8",
        errors="replace", closefd=False, buffering=1,
    )

    with client.messages.stream(
        model=MODEL,
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    ) as stream:
        for text in stream.text_stream:
            safe_out.write(text)
            safe_out.flush()
            full_response += text

    print("\n" + "=" * 72)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(full_response, encoding="utf-8")
    print(f"\nReport saved to {output_path}")

    return full_response


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    run_analysis()
