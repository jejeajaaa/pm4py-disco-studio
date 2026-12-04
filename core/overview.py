"""F02 & F08: General-purpose event log overview, activity frequencies, variants, and durations."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd
import pm4py

from core.models import EventLogData, OverviewStats, format_int_id


def compute_overview(log: EventLogData) -> OverviewStats:
    """Compute general-purpose overview metrics, activity frequencies, top variants, and durations."""
    df = log.df
    cd = log.case_durations_df

    # Use PM4Py to extract activity frequencies (event level) and case durations
    act_freq_dict: dict[str, int] = pm4py.get_event_attribute_values(df, "concept:name")
    try:
        pm4py_durations_sec = pm4py.get_all_case_durations(df)
    except Exception:
        pm4py_durations_sec = cd["duration_seconds"].tolist()

    if len(pm4py_durations_sec) > 0:
        arr = np.asarray(pm4py_durations_sec, dtype=np.float64)
        mean_sec = float(np.mean(arr))
        median_sec = float(np.median(arr))
    else:
        mean_sec = 0.0
        median_sec = 0.0

    # Per-activity unique case counts
    act_case_counts = (
        df.groupby("concept:name", sort=False)["case:concept:name"].nunique().to_dict()
    )

    # Optional lifecycle summary per activity
    has_lc = log.validation.has_lifecycle
    lc_breakdown: dict[str, str] = {}
    if has_lc:
        lc_counts = (
            df.assign(_lc=df["lifecycle:transition"].fillna("(kosong)").astype(str).str.strip())
            .groupby(["concept:name", "_lc"], sort=False)
            .size()
        )
        temp: dict[str, list[str]] = {}
        for (act, lc_val), cnt in lc_counts.items():
            temp.setdefault(str(act), []).append(f"{lc_val}: {format_int_id(int(cnt))}")
        lc_breakdown = {k: ", ".join(v) for k, v in temp.items()}

    rows = []
    for act, ev_cnt in sorted(act_freq_dict.items(), key=lambda x: (-x[1], x[0])):
        case_cnt = int(act_case_counts.get(act, 0))
        pct_cases = (case_cnt / log.total_cases * 100.0) if log.total_cases > 0 else 0.0
        row = {
            "Aktivitas": str(act),
            "Event": int(ev_cnt),
            "Case": case_cnt,
            "% Case": round(pct_cases, 2),
        }
        if has_lc:
            row["Lifecycle"] = lc_breakdown.get(str(act), "-")
        rows.append(row)

    activity_df = pd.DataFrame(rows)

    # Compute trace variants summary (general-purpose insight across any XES log)
    act_arr = df["concept:name"].astype(str).to_numpy()
    variant_counter: Counter[tuple[str, ...]] = Counter()
    for _cid, (s, e) in log.case_slices.items():
        variant_counter[tuple(act_arr[s:e].tolist())] += 1

    total_variants = len(variant_counter)
    var_rows = []
    for rank, (trace_tuple, cnt) in enumerate(variant_counter.most_common(200), start=1):
        pct = (cnt / log.total_cases * 100.0) if log.total_cases > 0 else 0.0
        preview = " → ".join(trace_tuple[:8])
        if len(trace_tuple) > 8:
            preview += f" → … (+{len(trace_tuple) - 8} event)"
        var_rows.append(
            {
                "Varian": f"V{rank}",
                "Case": int(cnt),
                "% Case": round(pct, 2),
                "Panjang Trace": len(trace_tuple),
                "Alur Aktivitas": preview,
            }
        )
    variant_df = pd.DataFrame(var_rows)

    start_time = df["time:timestamp"].min() if len(df) > 0 else None
    end_time = df["time:timestamp"].max() if len(df) > 0 else None

    # Resource / Organizational Group statistics (Disco Resources tab)
    res_col = None
    if "org:resource" in df.columns:
        res_col = "org:resource"
    elif "org:group" in df.columns:
        res_col = "org:group"

    res_rows = []
    if res_col is not None and len(df) > 0:
        clean_r = df[res_col].fillna("(kosong)").astype(str).str.strip()
        clean_r = clean_r.replace({"": "(kosong)", "nan": "(kosong)", "None": "(kosong)"})
        r_ev_counts = clean_r.value_counts()
        r_case_counts = df.assign(_r=clean_r).groupby("_r", sort=False)["case:concept:name"].nunique().to_dict()
        col_title = "Resource (org:resource)" if res_col == "org:resource" else "Departemen / Grup (org:group)"
        for r_val, ev_c in r_ev_counts.items():
            c_cnt = int(r_case_counts.get(r_val, 0))
            pct_ev = (int(ev_c) / log.total_events * 100.0) if log.total_events > 0 else 0.0
            res_rows.append(
                {
                    col_title: str(r_val),
                    "Event": int(ev_c),
                    "% Event": round(pct_ev, 2),
                    "Case Terlibat": c_cnt,
                }
            )
    resource_df = pd.DataFrame(res_rows)

    return OverviewStats(
        total_cases=log.total_cases,
        total_events=log.total_events,
        total_activities=len(act_freq_dict),
        total_variants=total_variants,
        start_time=start_time,
        end_time=end_time,
        mean_duration_days=mean_sec / 86400.0,
        median_duration_days=median_sec / 86400.0,
        mean_duration_hours=mean_sec / 3600.0,
        median_duration_hours=median_sec / 3600.0,
        mean_duration_minutes=mean_sec / 60.0,
        median_duration_minutes=median_sec / 60.0,
        activity_df=activity_df,
        variant_df=variant_df,
        case_durations_df=cd.copy(),
        resource_df=resource_df,
    )
