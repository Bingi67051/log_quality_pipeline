import great_expectations as gx
import pandas as pd
import json
import re
from great_expectations.core import ExpectationValidationResult

df = pd.read_csv("outputs/parsed_logs.csv")

for col in ["hresult", "kb_package"]:
    df[col] = df[col].fillna("")

ctx = gx.get_context(mode="ephemeral")

data_source = ctx.data_sources.add_pandas("pandas_source")
asset = data_source.add_dataframe_asset("log_asset")
batch_def = asset.add_batch_definition_whole_dataframe("whole_df")

suite = ctx.suites.add(gx.ExpectationSuite(name="log_suite"))

suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="LineId"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="Date"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="Time"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="Level"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="Component"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="Content"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="EventId"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="EventTemplate"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="timestamp"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="param_count"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="has_failure"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="has_warning"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="has_hresult"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="event_class"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeNull(column="session_id"))

suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="Level", value_set=["Info", "Warning", "Error", "Debug", "Critical", "Verbose"]))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="has_failure", value_set=[True, False]))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="has_warning", value_set=[True, False]))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="has_hresult", value_set=[True, False]))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="event_class", value_set=["INIT", "FAILURE", "WARNING", "INFO", "ERROR", "SUCCESS", "UNKNOWN"]))

suite.add_expectation(gx.expectations.ExpectColumnValuesToBeBetween(column="LineId", min_value=1, max_value=2000))
suite.add_expectation(gx.expectations.ExpectColumnValuesToBeBetween(column="param_count", min_value=0, max_value=13))
suite.add_expectation(gx.expectations.ExpectColumnMeanToBeBetween(column="param_count", min_value=1.0, max_value=2.5))
suite.add_expectation(gx.expectations.ExpectColumnMeanToBeBetween(column="LineId", min_value=900.0, max_value=1100.0))

suite.add_expectation(gx.expectations.ExpectColumnValuesToMatchRegex(column="Date", regex=r"^\d{4}-\d{2}-\d{2}$"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToMatchRegex(column="Time", regex=r"^\d{2}:\d{2}:\d{2}$"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToMatchRegex(column="EventId", regex=r"^E\d+$"))
suite.add_expectation(gx.expectations.ExpectColumnValuesToMatchRegex(column="timestamp", regex=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"))

suite.add_expectation(gx.expectations.ExpectColumnValuesToMatchRegex(
    column="hresult",
    regex=r"^$|^0x[0-9A-Fa-f]+$"
))

suite.add_expectation(gx.expectations.ExpectColumnValuesToBeUnique(column="LineId"))

suite.add_expectation(gx.expectations.ExpectColumnProportionOfUniqueValuesToBeBetween(
    column="EventId", min_value=0.001, max_value=1.0
))

suite.add_expectation(gx.expectations.ExpectColumnMeanToBeBetween(
    column="has_failure",
    min_value=0.08,
    max_value=0.18
))

suite.add_expectation(gx.expectations.ExpectColumnMeanToBeBetween(
    column="has_warning",
    min_value=0.09,
    max_value=0.20
))

suite.add_expectation(gx.expectations.ExpectColumnMeanToBeBetween(
    column="has_hresult",
    min_value=0.18,
    max_value=0.30
))

vd = ctx.validation_definitions.add(
    gx.ValidationDefinition(name="log_validation", data=batch_def, suite=suite)
)

batch_params = {"dataframe": df}
result = vd.run(batch_parameters=batch_params)

results_list = []
for r in result.results:
    results_list.append({
        "expectation_type": r.expectation_config.type if hasattr(r.expectation_config, "type") else str(r.expectation_config.expectation_type),
        "kwargs": r.expectation_config.kwargs if hasattr(r.expectation_config, "kwargs") else {},
        "success": r.success,
        "result": r.result
    })

df_bool = df.copy()
df_bool["has_hresult"] = df_bool["has_hresult"].astype(bool)
df_bool["has_failure"] = df_bool["has_failure"].astype(bool)

has_hresult_rows = df_bool[df_bool["has_hresult"] == True]
hresult_nonempty = has_hresult_rows["hresult"].apply(lambda x: isinstance(x, str) and len(x.strip()) > 0)
custom_check_1_success = bool(hresult_nonempty.all())
unexpected_count_1 = int((~hresult_nonempty).sum())
custom_result_1 = {
    "expectation_type": "custom_has_hresult_implies_hresult_nonempty",
    "kwargs": {"column": "hresult", "condition": "has_hresult == True implies hresult != ''"},
    "success": custom_check_1_success,
    "result": {
        "unexpected_count": unexpected_count_1,
        "evaluated_count": len(has_hresult_rows),
        "unexpected_percent": (unexpected_count_1 / len(has_hresult_rows) * 100) if len(has_hresult_rows) > 0 else 0.0
    }
}
results_list.append(custom_result_1)

has_failure_rows = df_bool[df_bool["has_failure"] == True]
failure_class_check = has_failure_rows["event_class"].apply(lambda x: x == "FAILURE")
custom_check_2_success = bool(failure_class_check.all())
unexpected_count_2 = int((~failure_class_check).sum())
custom_result_2 = {
    "expectation_type": "custom_has_failure_implies_event_class_FAILURE",
    "kwargs": {"column": "event_class", "condition": "has_failure == True implies event_class == 'FAILURE'"},
    "success": custom_check_2_success,
    "result": {
        "unexpected_count": unexpected_count_2,
        "evaluated_count": len(has_failure_rows),
        "unexpected_percent": (unexpected_count_2 / len(has_failure_rows) * 100) if len(has_failure_rows) > 0 else 0.0
    }
}
results_list.append(custom_result_2)

total_expectations = len(results_list)
total_passed = sum(1 for r in results_list if r["success"])

output = {
    "suite_name": "log_suite",
    "total_expectations": total_expectations,
    "total_passed": total_passed,
    "total_failed": total_expectations - total_passed,
    "results": results_list
}

with open("outputs/validation_results_llm.json", "w") as f:
    json.dump(output, f, indent=2, default=str)

print(f"EXPECTATIONS_WRITTEN: {total_expectations}")
print(f"EXPECTATIONS_PASSED:  {total_passed}")