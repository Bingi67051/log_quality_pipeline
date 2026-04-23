"""
Stage 2 – Great Expectations Validator (GX 1.0 API)
Reads outputs/parsed_logs.csv, runs an expectation suite, and saves results.
"""

import json
from pathlib import Path

import pandas as pd
import great_expectations as gx
from great_expectations.expectations import (
    ExpectColumnValuesToNotBeNull,
    ExpectColumnValuesToBeUnique,
    ExpectColumnValuesToBeInSet,
    ExpectColumnValuesToMatchRegex,
    ExpectColumnValuesToBeBetween,
    ExpectColumnMeanToBeBetween,
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT        = Path(__file__).resolve().parent.parent
INPUT_FILE  = ROOT / "outputs" / "parsed_logs.csv"
OUTPUT_FILE = ROOT / "outputs" / "validation_results.json"


# ---------------------------------------------------------------------------
# Expectation definitions
# ---------------------------------------------------------------------------
EXPECTATIONS = [
    # --- Not-null checks ---
    ExpectColumnValuesToNotBeNull(column="LineId"),
    ExpectColumnValuesToNotBeNull(column="Date"),
    ExpectColumnValuesToNotBeNull(column="Time"),
    ExpectColumnValuesToNotBeNull(column="Component"),
    ExpectColumnValuesToNotBeNull(column="Content"),
    ExpectColumnValuesToNotBeNull(column="EventId"),

    # --- Uniqueness ---
    ExpectColumnValuesToBeUnique(column="LineId"),

    # --- Set membership ---
    ExpectColumnValuesToBeInSet(
        column="Level",
        value_set={"Info", "Warning", "Error", "Critical"},
    ),
    ExpectColumnValuesToBeInSet(
        column="Component",
        value_set={"CBS", "CSI"},
    ),
    ExpectColumnValuesToBeInSet(
        column="event_class",
        value_set={"FAILURE", "WARNING", "SESSION", "PACKAGE", "INIT", "REBOOT", "INFO"},
    ),

    # --- Regex ---
    ExpectColumnValuesToMatchRegex(column="EventId", regex=r"E\d+"),
    ExpectColumnValuesToMatchRegex(column="Date",    regex=r"\d{4}-\d{2}-\d{2}"),

    # --- Range checks ---
    ExpectColumnValuesToBeBetween(column="param_count", min_value=0,     max_value=20),
    ExpectColumnValuesToBeBetween(column="LineId",      min_value=1,     max_value=100_000),

    # --- Statistical check ---
    ExpectColumnMeanToBeBetween(column="has_failure", min_value=0.00, max_value=0.5),
]


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def run_validation(
    input_path: Path = INPUT_FILE,
    output_path: Path = OUTPUT_FILE,
) -> dict:

    df = pd.read_csv(input_path)

    # Cast boolean column to float so the mean expectation works correctly
    df["has_failure"] = df["has_failure"].astype(float)

    # -- GX ephemeral context (no filesystem project needed) --
    ctx = gx.get_context(mode="ephemeral")

    datasource  = ctx.data_sources.add_pandas("log_datasource")
    asset       = datasource.add_dataframe_asset("parsed_logs")
    batch_def   = asset.add_batch_definition_whole_dataframe("full_batch")

    suite = ctx.suites.add(gx.ExpectationSuite(name="log_quality_suite"))
    for exp in EXPECTATIONS:
        suite.add_expectation(exp)

    vd = ctx.validation_definitions.add(
        gx.ValidationDefinition(
            name="log_quality_validation",
            data=batch_def,
            suite=suite,
        )
    )

    result = vd.run(batch_parameters={"dataframe": df})

    # -- Serialize to JSON-safe dict --
    raw_candidate = (result.to_json_dict()
                     if hasattr(result, "to_json_dict")
                     else result.json())
    # to_json_dict() already returns a dict; .json() returns a string
    raw = raw_candidate if isinstance(raw_candidate, dict) else json.loads(raw_candidate)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(raw, f, indent=2, default=str)

    # -- Summary --
    stats      = raw.get("statistics", {})
    total      = stats.get("evaluated_expectations", len(EXPECTATIONS))
    passed     = stats.get("successful_expectations", 0)
    failed     = total - passed

    print(f"\nValidation complete — results saved to {output_path}")
    print(f"  Total expectations : {total}")
    print(f"  Passed             : {passed}")
    print(f"  Failed             : {failed}")

    if failed:
        print("\nFailed expectations:")
        for exp_result in raw.get("expectations", []):
            if not exp_result.get("success"):
                etype  = exp_result.get("expectation_type", "?")
                kwargs = exp_result.get("kwargs", {})
                col    = kwargs.get("column", "—")
                print(f"  ✗ {etype}  [column={col}]")

    return raw


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    run_validation()
