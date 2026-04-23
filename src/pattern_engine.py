"""
Stage 3 – Pattern Engine
Reads outputs/parsed_logs.csv and detects 8 structural/behavioral patterns.
Saves all findings to outputs/patterns_found.json.
"""

import json
import re
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT        = Path(__file__).resolve().parent.parent
INPUT_FILE  = ROOT / "outputs" / "parsed_logs.csv"
OUTPUT_FILE = ROOT / "outputs" / "patterns_found.json"


# ---------------------------------------------------------------------------
# Pattern detectors
# ---------------------------------------------------------------------------

def pattern_sequential_chain(df: pd.DataFrame) -> dict:
    """Count consecutive E50 → E18 → E20 sequences (non-overlapping)."""
    events = df["EventId"].tolist()
    target = ("E50", "E18", "E20")
    chain_count = 0
    i = 0
    while i <= len(events) - 3:
        if events[i] == target[0] and events[i+1] == target[1] and events[i+2] == target[2]:
            chain_count += 1
            i += 3
        else:
            i += 1

    total = len(events)
    pct = round(chain_count * 3 / total * 100, 2) if total else 0
    return {
        "pattern": "sequential_chain",
        "description": "Consecutive E50 -> E18 -> E20 triplets",
        "chain_count": chain_count,
        "rows_covered": chain_count * 3,
        "pct_of_total": pct,
        "e50_total": events.count("E50"),
        "e18_total": events.count("E18"),
        "e20_total": events.count("E20"),
    }


def pattern_session_volume(df: pd.DataFrame) -> dict:
    """Count total SESSION events and unique non-empty session IDs."""
    session_rows = df[df["event_class"] == "SESSION"]
    total_session = len(session_rows)
    unique_ids = df["session_id"].replace("", pd.NA).dropna().nunique()
    pct = round(total_session / len(df) * 100, 2) if len(df) else 0
    return {
        "pattern": "session_volume",
        "description": "Total SESSION-class events and distinct session identifiers",
        "total_session_events": total_session,
        "unique_session_ids": int(unique_ids),
        "pct_of_total": pct,
    }


def pattern_hresult_dominance(df: pd.DataFrame) -> dict:
    """Count each unique HRESULT and identify the dominant one."""
    hresult_rows = df[df["hresult"] != ""]
    counts = hresult_rows["hresult"].value_counts().to_dict()
    total_with_hresult = len(hresult_rows)
    dominant = max(counts, key=counts.get) if counts else None
    dominant_count = counts[dominant] if dominant else 0
    dominant_pct = round(dominant_count / total_with_hresult * 100, 2) if total_with_hresult else 0
    return {
        "pattern": "hresult_dominance",
        "description": "Distribution of HRESULT error codes; identifies the dominant code",
        "total_rows_with_hresult": total_with_hresult,
        "pct_of_total": round(total_with_hresult / len(df) * 100, 2),
        "unique_hresult_codes": len(counts),
        "dominant_hresult": dominant,
        "dominant_count": dominant_count,
        "dominant_pct_of_hresult_rows": dominant_pct,
        "all_hresult_counts": counts,
    }


def pattern_temporal_burst(df: pd.DataFrame) -> dict:
    """Find timestamps shared by multiple rows (same-second bursts)."""
    ts_counts = df["timestamp"].value_counts()
    burst_ts = ts_counts[ts_counts > 1]
    max_burst_ts = ts_counts.idxmax() if len(ts_counts) else None
    max_burst_count = int(ts_counts.max()) if len(ts_counts) else 0
    return {
        "pattern": "temporal_burst",
        "description": "Rows sharing the same second-level timestamp",
        "unique_timestamps": int(ts_counts.shape[0]),
        "burst_timestamps": int(burst_ts.shape[0]),
        "pct_burst_timestamps": round(burst_ts.shape[0] / ts_counts.shape[0] * 100, 2),
        "max_burst_count": max_burst_count,
        "max_burst_timestamp": str(max_burst_ts),
        "rows_in_any_burst": int(burst_ts.sum()),
        "pct_rows_in_burst": round(int(burst_ts.sum()) / len(df) * 100, 2),
    }


def pattern_component_skew(df: pd.DataFrame) -> dict:
    """Count CBS vs CSI rows and compute their ratio."""
    counts = df["Component"].value_counts().to_dict()
    cbs = counts.get("CBS", 0)
    csi = counts.get("CSI", 0)
    total = cbs + csi
    ratio = round(cbs / csi, 4) if csi else float("inf")
    return {
        "pattern": "component_skew",
        "description": "CBS vs CSI row distribution and ratio",
        "cbs_count": cbs,
        "csi_count": csi,
        "cbs_pct": round(cbs / total * 100, 2) if total else 0,
        "csi_pct": round(csi / total * 100, 2) if total else 0,
        "cbs_to_csi_ratio": ratio,
        "all_component_counts": counts,
    }


def pattern_kb_repetition(df: pd.DataFrame) -> dict:
    """Count total KB references vs unique KB package numbers."""
    kb_rows = df[df["kb_package"] != ""]
    total_refs = len(kb_rows)
    unique_kbs = kb_rows["kb_package"].nunique()
    kb_counts = kb_rows["kb_package"].value_counts().to_dict()
    avg_refs = round(total_refs / unique_kbs, 2) if unique_kbs else 0
    return {
        "pattern": "kb_package_repetition",
        "description": "Total KB references vs distinct KB numbers; average repetition",
        "total_kb_references": total_refs,
        "unique_kb_numbers": int(unique_kbs),
        "avg_refs_per_kb": avg_refs,
        "pct_rows_with_kb": round(total_refs / len(df) * 100, 2),
        "kb_counts": kb_counts,
    }


def pattern_reboot_transitions(df: pd.DataFrame) -> dict:
    """Find rows where Content contains 'Reboot' (case-insensitive)."""
    reboot_rows = df[df["Content"].str.contains(r"[Rr]eboot", na=False)]
    snippets = reboot_rows["Content"].str[:120].tolist()
    return {
        "pattern": "reboot_transitions",
        "description": "Rows where Content references a reboot event",
        "reboot_row_count": len(reboot_rows),
        "pct_of_total": round(len(reboot_rows) / len(df) * 100, 2),
        "line_ids": reboot_rows["LineId"].tolist(),
        "content_snippets": snippets,
    }


def pattern_template_complexity(df: pd.DataFrame) -> dict:
    """Descriptive statistics for param_count (<*> occurrences in EventTemplate)."""
    pc = df["param_count"]
    dist = pc.value_counts().sort_index().to_dict()
    return {
        "pattern": "template_complexity",
        "description": "Statistics on <*> parameter count per EventTemplate",
        "mean": round(float(pc.mean()), 4),
        "min": int(pc.min()),
        "max": int(pc.max()),
        "median": float(pc.median()),
        "std": round(float(pc.std()), 4),
        "pct_zero_params": round((pc == 0).sum() / len(df) * 100, 2),
        "pct_high_params": round((pc >= 5).sum() / len(df) * 100, 2),
        "distribution": {str(k): int(v) for k, v in dist.items()},
    }


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
DETECTORS = [
    pattern_sequential_chain,
    pattern_session_volume,
    pattern_hresult_dominance,
    pattern_temporal_burst,
    pattern_component_skew,
    pattern_kb_repetition,
    pattern_reboot_transitions,
    pattern_template_complexity,
]


def run_pattern_engine(
    input_path: Path = INPUT_FILE,
    output_path: Path = OUTPUT_FILE,
) -> dict:

    df = pd.read_csv(input_path)
    df["hresult"]    = df["hresult"].fillna("")
    df["kb_package"] = df["kb_package"].fillna("")
    df["session_id"] = df["session_id"].fillna("").astype(str)

    findings = {"total_rows": len(df), "patterns": []}

    print(f"Running pattern engine on {len(df):,} rows...\n")

    for detector in DETECTORS:
        result = detector(df)
        findings["patterns"].append(result)

        # --- per-pattern console summary ---
        name = result["pattern"]
        desc = result["description"]
        print(f"[{name}]")
        print(f"  {desc}")

        if name == "sequential_chain":
            print(f"  E50->E18->E20 chains found: {result['chain_count']}")
            print(f"  Rows covered             : {result['rows_covered']} ({result['pct_of_total']}%)")

        elif name == "session_volume":
            print(f"  Total SESSION events     : {result['total_session_events']} ({result['pct_of_total']}%)")
            print(f"  Unique session IDs       : {result['unique_session_ids']}")

        elif name == "hresult_dominance":
            print(f"  Rows with HRESULT        : {result['total_rows_with_hresult']} ({result['pct_of_total']}%)")
            print(f"  Dominant code            : {result['dominant_hresult']} "
                  f"({result['dominant_count']} occurrences, {result['dominant_pct_of_hresult_rows']}% of HRESULT rows)")
            print(f"  Unique HRESULT codes     : {result['unique_hresult_codes']}")

        elif name == "temporal_burst":
            print(f"  Burst timestamps (>1 row): {result['burst_timestamps']} / {result['unique_timestamps']} "
                  f"({result['pct_burst_timestamps']}%)")
            print(f"  Largest burst            : {result['max_burst_count']} rows at {result['max_burst_timestamp']}")
            print(f"  Rows inside any burst    : {result['rows_in_any_burst']} ({result['pct_rows_in_burst']}%)")

        elif name == "component_skew":
            print(f"  CBS : {result['cbs_count']} ({result['cbs_pct']}%)   "
                  f"CSI : {result['csi_count']} ({result['csi_pct']}%)")
            print(f"  CBS/CSI ratio            : {result['cbs_to_csi_ratio']}")

        elif name == "kb_package_repetition":
            print(f"  Total KB references      : {result['total_kb_references']} ({result['pct_rows_with_kb']}%)")
            print(f"  Unique KB numbers        : {result['unique_kb_numbers']}")
            print(f"  Avg references per KB    : {result['avg_refs_per_kb']}")

        elif name == "reboot_transitions":
            print(f"  Reboot rows found        : {result['reboot_row_count']} ({result['pct_of_total']}%)")
            print(f"  LineIds                  : {result['line_ids']}")

        elif name == "template_complexity":
            print(f"  param_count  mean={result['mean']}  min={result['min']}  max={result['max']}  "
                  f"median={result['median']}  std={result['std']}")
            print(f"  Zero-param templates     : {result['pct_zero_params']}%")
            print(f"  High-param (>=5) templates: {result['pct_high_params']}%")

        print()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(findings, f, indent=2, default=str)

    print(f"All findings saved to {output_path}")
    return findings


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    run_pattern_engine()
