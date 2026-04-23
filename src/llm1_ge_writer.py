"""
Stage 0 – LLM-Driven GE Suite Writer
Profiles parsed_logs.csv, asks Claude to write a GX 1.0 validation suite,
saves the generated code to outputs/ge_suite_llm.py, executes it, and
reports how many expectations were written vs passed.
"""

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import anthropic
import pandas as pd
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT            = Path(__file__).resolve().parent.parent
PARSED_CSV      = ROOT / "outputs" / "parsed_logs.csv"
GE_SUITE_FILE   = ROOT / "outputs" / "ge_suite_llm.py"
RESULTS_FILE    = ROOT / "outputs" / "validation_results_llm.json"

MODEL = "claude-sonnet-4-6"

# ---------------------------------------------------------------------------
# Step 1 – Build a rich data profile
# ---------------------------------------------------------------------------
def build_profile(df: pd.DataFrame) -> str:
    lines = []

    lines.append(f"TOTAL ROWS : {len(df):,}")
    lines.append(f"TOTAL COLS : {len(df.columns)}")
    lines.append("")

    for col in df.columns:
        series = df[col]
        dtype  = str(series.dtype)
        nulls  = int(series.isna().sum())
        lines.append(f"── {col}  (dtype={dtype}, nulls={nulls})")

        # numeric
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            nn = series.dropna()
            if len(nn):
                lines.append(f"   min={nn.min()}, max={nn.max()}, "
                             f"mean={nn.mean():.3f}, std={nn.std():.3f}")
                q = nn.quantile([0.25, 0.5, 0.75])
                lines.append(f"   p25={q[0.25]:.1f}, p50={q[0.50]:.1f}, p75={q[0.75]:.1f}")

        # boolean
        elif pd.api.types.is_bool_dtype(series):
            vc = series.value_counts()
            pct_true = series.sum() / len(series) * 100
            lines.append(f"   True={int(series.sum())} ({pct_true:.1f}%), "
                         f"False={int((~series).sum())}")

        # categorical / string (low cardinality ≤ 20 unique values)
        elif series.dtype == object or str(series.dtype) == "string":
            nunique = series.nunique(dropna=True)
            lines.append(f"   unique values (non-null): {nunique}")
            non_null = series.dropna()
            if nunique <= 20:
                vc = non_null.value_counts()
                for val, cnt in vc.items():
                    lines.append(f"     '{val}': {cnt} ({cnt/len(df)*100:.1f}%)")
            else:
                # show top 8 + sample regex pattern
                top8 = non_null.value_counts().head(8)
                lines.append(f"   top 8 values:")
                for val, cnt in top8.items():
                    lines.append(f"     '{val}': {cnt}")
                # show 3 random samples
                samples = non_null.sample(min(3, len(non_null)),
                                          random_state=42).tolist()
                lines.append(f"   samples: {samples}")

        lines.append("")

    # 5 sample rows
    lines.append("── SAMPLE ROWS (5 rows, all columns)")
    lines.append(df.head(5).to_string(index=False))
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Step 2 – Ask Claude to write the GE suite
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = textwrap.dedent("""\
    You are a senior data quality engineer who specialises in Great Expectations (GX) 1.0.
    When given a data profile you write a complete, self-contained, executable Python script
    that runs a GX 1.0 validation suite using the pandas ephemeral context.

    STRICT RULES:
    - Return ONLY executable Python code. No markdown fences, no prose, no comments
      explaining what you are about to do.
    - The script must be runnable with `python outputs/ge_suite_llm.py` from the
      project root without any edits.
    - Use GX 1.0 fluent API:  gx.get_context(mode="ephemeral"), data_sources.add_pandas(),
      add_dataframe_asset(), add_batch_definition_whole_dataframe(), ctx.suites.add(),
      suite.add_expectation(), ctx.validation_definitions.add(), vd.run().
    - Read the CSV from:  outputs/parsed_logs.csv  (relative to project root).
    - Write the full JSON result to:  outputs/validation_results_llm.json
    - At the end print exactly two lines:
        EXPECTATIONS_WRITTEN: <N>
        EXPECTATIONS_PASSED:  <N>
    - Cover ALL of the following expectation categories:
        1. Null checks for every column
        2. Value-set checks for every categorical / boolean column
        3. Range checks for every numeric column
        4. Regex format checks for every column that clearly has a pattern
           (e.g. Date looks like YYYY-MM-DD, Time HH:MM:SS, EventId like E\\d+,
            hresult like 0x[0-9A-Fa-f]+, timestamp like YYYY-MM-DD HH:MM:SS)
        5. Uniqueness checks where appropriate
        6. Proportion / mean checks for boolean flag columns
        7. At least 2 business-logic conditional checks, for example:
           - If has_hresult is True then hresult column must not be empty for that row
           - If has_failure is True then event_class must be FAILURE for that row
           (implement these as custom pandas-based checks that create and record
            ExpectationValidationResult objects and add them to the results list manually)
    - For conditional / custom checks use gx.expectations.UnexpectedRowsExpectation
      if available, otherwise implement by computing the boolean mask and calling
      gx.core.ExpectationValidationResult directly.
    - The hresult and kb_package columns are empty strings (not NaN) when absent;
      treat non-empty string as "has a value".
    - session_id column is all-null; write an expect_column_values_to_be_null for it.
    - Import everything needed at the top of the script.
""")


def ask_claude(profile: str) -> str:
    client = anthropic.Anthropic()

    user_msg = (
        "Here is the data profile for outputs/parsed_logs.csv.\n\n"
        f"{profile}\n\n"
        "Write the complete GX 1.0 validation suite Python script as described."
    )

    print(f"Sending profile to {MODEL}...")
    with client.messages.stream(
        model=MODEL,
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        response = stream.get_final_message()

    code = next(b.text for b in response.content if b.type == "text")

    # Strip markdown fences if Claude wrapped the code anyway
    if code.strip().startswith("```"):
        lines = code.strip().splitlines()
        # drop first and last fence lines
        start = 1 if lines[0].startswith("```") else 0
        end   = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        code  = "\n".join(lines[start:end])

    return code.strip()


# ---------------------------------------------------------------------------
# Step 3 – Execute the generated script and parse output
# ---------------------------------------------------------------------------
def execute_suite(suite_path: Path) -> tuple[int, int]:
    """
    Runs the generated script as a subprocess from the project root.
    Parses the EXPECTATIONS_WRITTEN / EXPECTATIONS_PASSED lines from stdout.
    Returns (written, passed).
    """
    result = subprocess.run(
        [sys.executable, str(suite_path)],
        capture_output=True, text=True,
        cwd=str(ROOT),
    )

    output = result.stdout + result.stderr
    print("\n--- Generated suite output ---")
    # Print everything except GX progress bars
    for line in output.splitlines():
        if "Calculating Metrics" not in line:
            print(line)
    print("------------------------------")

    if result.returncode != 0:
        raise RuntimeError(
            f"Generated suite exited with code {result.returncode}.\n"
            f"stderr:\n{result.stderr[-2000:]}"
        )

    written = passed = 0
    for line in output.splitlines():
        if line.startswith("EXPECTATIONS_WRITTEN:"):
            written = int(line.split(":")[1].strip())
        elif line.startswith("EXPECTATIONS_PASSED:"):
            passed  = int(line.split(":")[1].strip())

    return written, passed


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def run_llm_ge_writer(
    parsed_path: Path = PARSED_CSV,
    suite_path:  Path = GE_SUITE_FILE,
    results_path: Path = RESULTS_FILE,
) -> tuple[int, int]:
    load_dotenv(ROOT / ".env")

    # 1. Profile
    print("Building data profile...")
    df      = pd.read_csv(parsed_path)
    profile = build_profile(df)
    print(f"  Profile built  ({len(profile):,} chars)")

    # 2. LLM call
    code = ask_claude(profile)
    suite_path.parent.mkdir(parents=True, exist_ok=True)
    suite_path.write_text(code, encoding="utf-8")
    print(f"\nGenerated suite saved to {suite_path}")

    line_count = code.count("\n") + 1
    exp_count  = code.count("add_expectation(")
    print(f"  ~{line_count} lines of code,  ~{exp_count} add_expectation() calls")

    # 3. Execute
    print("\nExecuting generated suite...")
    written, passed = execute_suite(suite_path)

    # 4. Summary
    failed = written - passed
    pct    = round(passed / written * 100, 1) if written else 0
    print(f"\n{'='*50}")
    print(f"  LLM wrote  : {written} expectations")
    print(f"  Passed     : {passed}  ({pct}%)")
    print(f"  Failed     : {failed}")
    print(f"  Results    : {results_path}")
    print(f"{'='*50}")

    return written, passed


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    run_llm_ge_writer()
