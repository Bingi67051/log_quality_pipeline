"""
Stage 1 – Log Parser
Reads the raw structured CSV and enriches it with 9 derived columns.
"""

import re
import pandas as pd
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DATASET, DATASET_NAME

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
INPUT_FILE = ROOT /DATASET
OUTPUT_FILE = ROOT / "outputs" / "parsed_logs.csv"


# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------
RE_HRESULT  = re.compile(r'0x8[0-9A-Fa-f]+')
RE_KB       = re.compile(r'KB\d+', re.IGNORECASE)
RE_SESSION  = re.compile(r'[Ss]ession\s+([\w\-]+)')
RE_STAR     = re.compile(r'<\*>')


# ---------------------------------------------------------------------------
# Classification logic
# ---------------------------------------------------------------------------
_FAIL_KW    = re.compile(r'fail', re.IGNORECASE)
_WARN_KW    = re.compile(r'warning', re.IGNORECASE)
_SESSION_KW = re.compile(r'session', re.IGNORECASE)
_PKG_KW     = re.compile(r'KB\d+|package', re.IGNORECASE)
_INIT_KW    = re.compile(r'init|initializ|load', re.IGNORECASE)
_REBOOT_KW  = re.compile(r'reboot|restart|shutdown', re.IGNORECASE)


def _classify(content: str, has_failure: bool, has_warning: bool) -> str:
    if has_failure:
        return "FAILURE"
    if has_warning:
        return "WARNING"
    if _SESSION_KW.search(content):
        return "SESSION"
    if _PKG_KW.search(content):
        return "PACKAGE"
    if _REBOOT_KW.search(content):
        return "REBOOT"
    if _INIT_KW.search(content):
        return "INIT"
    return "INFO"


# ---------------------------------------------------------------------------
# Main enrichment function
# ---------------------------------------------------------------------------
def parse_logs(input_path: Path = INPUT_FILE,
               output_path: Path = OUTPUT_FILE) -> pd.DataFrame:

    print(f"Looking for file at: {input_path}")

    df = pd.read_csv(input_path)

    content = df["Content"].fillna("")
    template = df["EventTemplate"].fillna("")

    # 1. timestamp – combine Date + Time into a single datetime column
    df["timestamp"] = pd.to_datetime(
        df["Date"].astype(str) + " " + df["Time"].astype(str),
        errors="coerce"
    )

    # 2. hresult – first HRESULT code found (e.g. 0x80070002), else empty str
    df["hresult"] = content.apply(
        lambda c: m.group() if (m := RE_HRESULT.search(c)) else ""
    )

    # 3. kb_package – first KB number found (e.g. KB3145739), else empty str
    df["kb_package"] = content.apply(
        lambda c: m.group().upper() if (m := RE_KB.search(c)) else ""
    )

    # 4. session_id – first session identifier captured after "Session", else empty str
    df["session_id"] = content.apply(
        lambda c: m.group(1) if (m := RE_SESSION.search(c)) else ""
    )

    # 5. param_count – number of <*> tokens in the EventTemplate
    df["param_count"] = template.apply(lambda t: len(RE_STAR.findall(t)))

    # 6. has_failure – True if Content contains "Failed" or "FAIL" (case-insensitive)
    df["has_failure"] = content.str.contains(r'fail', case=False, na=False)

    # 7. has_warning – True if Content contains "Warning" (case-insensitive)
    df["has_warning"] = content.str.contains(r'warning', case=False, na=False)

    # 8. has_hresult – True if an HRESULT code was found
    df["has_hresult"] = df["hresult"] != ""

    # 9. event_class – high-level classification
    df["event_class"] = [
        _classify(c, f, w)
        for c, f, w in zip(content, df["has_failure"], df["has_warning"])
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)

    print(f"Shape : {df.shape}")
    print(f"Columns ({len(df.columns)}):")
    for col in df.columns:
        print(f"  {col}")

    return df


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parse_logs()
