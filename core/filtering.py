"""General-purpose PM4Py event log filtering, XES sublog export, and analytical evidence queries."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import os
import time
import warnings
from typing import Any

import numpy as np
import pandas as pd
import pm4py

from core.loader import prepare_log_data
from core.models import EventLogData, format_float_id, format_int_id


@dataclass
class FilterOutput:
    """Complete result of applying a general-purpose filter onto an EventLogData."""

    source_file_name: str
    filter_key: str
    filter_title: str
    rule_summary: str
    pm4py_call: str
    filtered_log: EventLogData | None
    case_count: int
    event_count: int
    unique_activity_count: int
    variant_count: int
    source_case_count: int
    source_event_count: int
    source_activity_count: int
    source_variant_count: int
    disappeared_activities: list[str]
    disappeared_activity_details: pd.DataFrame
    activity_summary_df: pd.DataFrame
    event_table_df: pd.DataFrame
    cases_summary_df: pd.DataFrame
    variants_summary_df: pd.DataFrame
    extra_diagnostics: dict[str, Any] = field(default_factory=dict)
    elapsed_seconds: float = 0.0


@dataclass
class CaseActivityQueryResult:
    """Dynamic analytical query result on a filtered sublog (contains / does not contain activity)."""

    activity: str
    must_contain: bool
    matched_cases: int
    total_cases: int
    percentage: float
    activity_event_count: int
    case_ids: list[str]
    cases_df: pd.DataFrame


def _natural_case_sort_key(cid: str) -> tuple[int, int | str]:
    s = str(cid).strip()
    if s.isdigit():
        return (0, int(s))
    return (1, s)


def compute_original_wall_timestamps(df: pd.DataFrame) -> pd.Series:
    """Return naive wall-clock timestamps in each event's original XES timezone."""
    utc_naive = df["time:timestamp"].dt.tz_localize(None)
    if "_orig_tz_offset_min" in df.columns:
        offsets = pd.to_timedelta(df["_orig_tz_offset_min"].to_numpy(dtype=np.int64), unit="m")
        return utc_naive + offsets
    return utc_naive


def format_original_timestamp_strings(df: pd.DataFrame) -> np.ndarray:
    """Format timestamps as 'YYYY-MM-DD HH:MM:SS±HH:MM' in each event's original XES timezone."""
    if df.empty:
        return np.array([], dtype=object)
    wall = compute_original_wall_timestamps(df)
    dt_txt = wall.dt.strftime("%Y-%m-%d %H:%M:%S")
    if "_orig_tz_offset_min" not in df.columns:
        return (dt_txt + "+00:00").to_numpy(dtype=object)

    off_arr = df["_orig_tz_offset_min"].to_numpy(dtype=np.int64)
    uniq_offs = np.unique(off_arr)
    if len(uniq_offs) == 1:
        m = int(uniq_offs[0])
        sign = "+" if m >= 0 else "-"
        am = abs(m)
        suf = f"{sign}{am // 60:02d}:{am % 60:02d}"
        return (dt_txt + suf).to_numpy(dtype=object)

    off_map: dict[int, str] = {}
    for m_val in uniq_offs:
        m = int(m_val)
        sign = "+" if m >= 0 else "-"
        am = abs(m)
        off_map[m] = f"{sign}{am // 60:02d}:{am % 60:02d}"
    suf_ser = pd.Series(off_arr, index=df.index).map(off_map)
    return (dt_txt + suf_ser).to_numpy(dtype=object)


def _preserve_deterministic_order(source_log: EventLogData, filtered_df: pd.DataFrame) -> pd.DataFrame:
    """Keep exact original event ordering from source_log.df after PM4Py filtering."""
    if filtered_df is None or filtered_df.empty:
        return source_log.df.iloc[0:0].copy()
    if "_orig_idx" in filtered_df.columns and "_orig_idx" in source_log.df.columns:
        # source_log.df is already deterministically ordered; align by row order in source_log.df
        keep_orig = set(filtered_df["_orig_idx"].to_numpy(dtype=np.int64).tolist())
        mask = source_log.df["_orig_idx"].isin(keep_orig)
        return source_log.df.loc[mask].reset_index(drop=True)
    return filtered_df.reset_index(drop=True)


def _build_disappeared_details(source_log: EventLogData, disappeared: list[str]) -> pd.DataFrame:
    if not disappeared:
        return pd.DataFrame(columns=["Aktivitas Hilang", "Event di Log Asli", "Case di Log Asli", "Distribusi Lifecycle di Log Asli"])
    sdf = source_log.df
    has_lc = "lifecycle:transition" in sdf.columns
    rows = []
    for act in disappeared:
        sub = sdf.loc[sdf["concept:name"] == act]
        ev_cnt = int(len(sub))
        c_cnt = int(sub["case:concept:name"].nunique())
        if has_lc and ev_cnt > 0:
            vc = sub["lifecycle:transition"].fillna("(kosong)").astype(str).value_counts()
            lc_txt = ", ".join(f"{k}: {format_int_id(int(v))}" for k, v in vc.items())
        else:
            lc_txt = "-"
        rows.append(
            {
                "Aktivitas Hilang": act,
                "Event di Log Asli": ev_cnt,
                "Case di Log Asli": c_cnt,
                "Distribusi Lifecycle di Log Asli": lc_txt,
            }
        )
    return pd.DataFrame(rows)


def _build_filter_output(
    source_log: EventLogData,
    sub_df: pd.DataFrame,
    filter_key: str,
    filter_title: str,
    rule_summary: str,
    pm4py_call: str,
    t0: float,
    extra_diagnostics: dict[str, Any] | None = None,
) -> FilterOutput:
    ordered_df = _preserve_deterministic_order(source_log, sub_df)
    src_acts = set(source_log.df["concept:name"].astype(str).unique().tolist())

    if ordered_df.empty:
        disappeared = sorted(src_acts)
        return FilterOutput(
            source_file_name=source_log.file_name,
            filter_key=filter_key,
            filter_title=filter_title,
            rule_summary=rule_summary,
            pm4py_call=pm4py_call,
            filtered_log=None,
            case_count=0,
            event_count=0,
            unique_activity_count=0,
            variant_count=0,
            source_case_count=source_log.total_cases,
            source_event_count=source_log.total_events,
            source_activity_count=source_log.total_activities,
            source_variant_count=source_log.total_variants,
            disappeared_activities=disappeared,
            disappeared_activity_details=_build_disappeared_details(source_log, disappeared),
            activity_summary_df=pd.DataFrame(
                columns=["Aktivitas", "Event", "Case Mengandung", "% Case", "Case Tidak Mengandung"]
            ),
            event_table_df=pd.DataFrame(
                columns=["#", "Case ID", "Aktivitas", "Timestamp (Zona Asli)", "Lifecycle", "Resource"]
            ),
            cases_summary_df=pd.DataFrame(
                columns=["Case ID", "Event", "Aktivitas Awal", "Aktivitas Akhir", "Mulai (Zona Asli)", "Selesai (Zona Asli)", "Durasi (Hari)"]
            ),
            variants_summary_df=pd.DataFrame(
                columns=["Varian", "Case", "% Case", "Panjang Trace", "Alur Aktivitas"]
            ),
            extra_diagnostics=extra_diagnostics or {},
            elapsed_seconds=time.perf_counter() - t0,
        )

    keep_cols = [
        c for c in ordered_df.columns if (not str(c).startswith("_")) or c == "_orig_tz_offset_min"
    ]
    sub_log = prepare_log_data(
        df=ordered_df[keep_cols].copy(),
        file_path=source_log.file_path,
        load_seconds=0.0,
        copy_df=False,
        mapping=source_log.validation.mapping,
    )

    # Verify variant count with PM4Py get_variants equivalence (concept:name sequence per case)
    fdf = sub_log.df
    rem_acts = set(fdf["concept:name"].astype(str).unique().tolist())
    disappeared = sorted(src_acts - rem_acts)
    disappeared_df = _build_disappeared_details(source_log, disappeared)

    # 1. Activity summary table
    ev_counts = fdf["concept:name"].value_counts()
    case_counts = fdf.groupby("concept:name", sort=False)["case:concept:name"].nunique().to_dict()
    total_c = sub_log.total_cases
    act_rows = []
    for act, ev_c in ev_counts.items():
        c_in = int(case_counts.get(act, 0))
        c_out = total_c - c_in
        pct_in = (c_in / total_c * 100.0) if total_c > 0 else 0.0
        act_rows.append(
            {
                "Aktivitas": str(act),
                "Event": int(ev_c),
                "Case Mengandung": c_in,
                "% Case": round(pct_in, 2),
                "Case Tidak Mengandung": c_out,
            }
        )
    activity_summary_df = pd.DataFrame(act_rows)

    # 2. Event log data table (full filtered event log data for GUI inspection)
    orig_ts_strs = format_original_timestamp_strings(fdf)
    ev_data: dict[str, Any] = {
        "#": np.arange(1, len(fdf) + 1, dtype=np.int64),
        "Case ID": fdf["case:concept:name"].to_numpy(copy=False),
        "Aktivitas": fdf["concept:name"].to_numpy(copy=False),
        "Timestamp (Zona Asli)": orig_ts_strs,
        "Timestamp (UTC)": fdf["time:timestamp"],
    }
    if "lifecycle:transition" in fdf.columns:
        ev_data["Lifecycle"] = fdf["lifecycle:transition"].fillna("").to_numpy(copy=False)
    if "org:resource" in fdf.columns:
        ev_data["Resource"] = fdf["org:resource"].fillna("").to_numpy(copy=False)
    elif "org:group" in fdf.columns:
        ev_data["Group"] = fdf["org:group"].fillna("").to_numpy(copy=False)

    # Include up to 4 additional domain attributes (such as case:AMOUNT_REQ) directly in the table
    skip_cols = {
        "case:concept:name",
        "concept:name",
        "time:timestamp",
        "lifecycle:transition",
        "org:resource",
        "org:group",
    }
    extra_cols = [c for c in fdf.columns if c not in skip_cols and not str(c).startswith("_")]
    for ec in extra_cols[:4]:
        ser = fdf[ec]
        if isinstance(ser.dtype, pd.DatetimeTZDtype) or pd.api.types.is_datetime64_any_dtype(ser.dtype):
            ev_data[str(ec)] = ser
        else:
            ev_data[str(ec)] = ser.fillna("").astype(str).to_numpy(copy=False)
    event_table_df = pd.DataFrame(ev_data)

    # 3. Cases summary table (with original timezone start & end strings)
    starts_idx = np.array([sub_log.case_slices[cid][0] for cid in sub_log.case_durations_df["case_id"]], dtype=np.int64)
    ends_idx = np.array([sub_log.case_slices[cid][1] - 1 for cid in sub_log.case_durations_df["case_id"]], dtype=np.int64)
    cd = sub_log.case_durations_df
    cases_data: dict[str, Any] = {
        "Case ID": cd["case_id"].to_numpy(copy=False),
        "Event": cd["event_count"].to_numpy(copy=False),
        "Aktivitas Awal": cd["first_activity"].to_numpy(copy=False),
        "Aktivitas Akhir": cd["last_activity"].to_numpy(copy=False),
        "Mulai (Zona Asli)": orig_ts_strs[starts_idx],
        "Selesai (Zona Asli)": orig_ts_strs[ends_idx],
        "Durasi (Hari)": np.round(cd["duration_days"].to_numpy(dtype=np.float64), 2),
    }
    if "case:AMOUNT_REQ" in fdf.columns:
        cases_data["AMOUNT_REQ"] = fdf["case:AMOUNT_REQ"].iloc[starts_idx].to_numpy(copy=False)
    cases_summary_df = pd.DataFrame(cases_data)

    # 4. Variants summary table
    act_arr = fdf["concept:name"].astype(str).to_numpy()
    var_counter: Counter[tuple[str, ...]] = Counter()
    for _cid, (s, e) in sub_log.case_slices.items():
        var_counter[tuple(act_arr[s:e].tolist())] += 1

    var_rows = []
    for rank, (trace_t, cnt) in enumerate(var_counter.most_common(200), start=1):
        pct = (cnt / total_c * 100.0) if total_c > 0 else 0.0
        flow = " → ".join(trace_t[:10])
        if len(trace_t) > 10:
            flow += f" → … (+{len(trace_t) - 10} event)"
        var_rows.append(
            {
                "Varian": f"V{rank}",
                "Case": int(cnt),
                "% Case": round(pct, 2),
                "Panjang Trace": len(trace_t),
                "Alur Aktivitas": flow,
            }
        )
    variants_summary_df = pd.DataFrame(var_rows)

    return FilterOutput(
        source_file_name=source_log.file_name,
        filter_key=filter_key,
        filter_title=filter_title,
        rule_summary=rule_summary,
        pm4py_call=pm4py_call,
        filtered_log=sub_log,
        case_count=sub_log.total_cases,
        event_count=sub_log.total_events,
        unique_activity_count=sub_log.total_activities,
        variant_count=len(var_counter),
        source_case_count=source_log.total_cases,
        source_event_count=source_log.total_events,
        source_activity_count=source_log.total_activities,
        source_variant_count=source_log.total_variants,
        disappeared_activities=disappeared,
        disappeared_activity_details=disappeared_df,
        activity_summary_df=activity_summary_df,
        event_table_df=event_table_df,
        cases_summary_df=cases_summary_df,
        variants_summary_df=variants_summary_df,
        extra_diagnostics=extra_diagnostics or {},
        elapsed_seconds=time.perf_counter() - t0,
    )


# ==================== 7 GENERAL-PURPOSE FILTERING FUNCTIONS ====================


def filter_by_activity(
    log: EventLogData,
    match_mode: str = "prefix",
    pattern: str = "A_",
    selected_activities: list[str] | None = None,
    retain: bool = True,
) -> FilterOutput:
    """1. Activity filtering (event-level): prefix, suffix, contains, or explicit selection."""
    t0 = time.perf_counter()
    all_acts = sorted(log.df["concept:name"].astype(str).unique().tolist())
    pat = pattern.strip()

    if match_mode == "prefix":
        matched = [a for a in all_acts if a.startswith(pat)]
        rule = f"Pertahankan hanya event dengan aktivitas berawalan '{pat}' ({len(matched)} aktivitas cocok)"
    elif match_mode == "suffix":
        matched = [a for a in all_acts if a.endswith(pat)]
        rule = f"Pertahankan hanya event dengan aktivitas berakhiran '{pat}' ({len(matched)} aktivitas cocok)"
    elif match_mode == "contains":
        low_p = pat.lower()
        matched = [a for a in all_acts if low_p in a.lower()]
        rule = f"Pertahankan hanya event dengan aktivitas mengandung '{pat}' ({len(matched)} aktivitas cocok)"
    else:
        matched = [a for a in (selected_activities or []) if a in set(all_acts)]
        rule = f"Pilih {len(matched)} aktivitas secara eksplisit (level event, retain={retain})"

    if not retain and match_mode != "exact_list":
        rule = f"Kecualikan event dengan aktivitas ({match_mode}='{pat}')"

    pm4py_call = (
        f"pm4py.filter_event_attribute_values(log, 'concept:name', {matched}, "
        f"level='event', retain={retain})"
    )
    if not matched and retain:
        sub_df = log.df.iloc[0:0].copy()
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sub_df = pm4py.filter_event_attribute_values(
                log.df,
                "concept:name",
                matched,
                level="event",
                retain=retain,
                case_id_key="case:concept:name",
            )
    return _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="activity",
        filter_title="Activity Filtering (Level Event)",
        rule_summary=rule,
        pm4py_call=pm4py_call,
        t0=t0,
    )


def filter_by_lifecycle(
    log: EventLogData,
    lifecycles: list[str],
    retain: bool = True,
) -> FilterOutput:
    """2. Lifecycle filtering (event-level): filter by lifecycle:transition values."""
    t0 = time.perf_counter()
    if "lifecycle:transition" not in log.df.columns:
        raise ValueError("Event log aktif tidak memiliki atribut 'lifecycle:transition'.")
    chosen = [str(v).strip() for v in lifecycles if str(v).strip()]
    if not chosen:
        raise ValueError("Pilih minimal satu nilai lifecycle:transition.")

    action_txt = "hanya" if retain else "kecuali"
    rule = f"Tampilkan {action_txt} event dengan lifecycle:transition ∈ {chosen}"
    pm4py_call = (
        f"pm4py.filter_event_attribute_values(log, 'lifecycle:transition', {chosen}, "
        f"level='event', retain={retain})"
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sub_df = pm4py.filter_event_attribute_values(
            log.df,
            "lifecycle:transition",
            chosen,
            level="event",
            retain=retain,
            case_id_key="case:concept:name",
        )
    return _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="lifecycle",
        filter_title="Lifecycle Transition Filtering",
        rule_summary=rule,
        pm4py_call=pm4py_call,
        t0=t0,
    )


def resolve_attribute_column(df: pd.DataFrame, attr_name: str) -> str:
    """Resolve user/XES attribute name (e.g. 'AMOUNT_REQ' -> 'case:AMOUNT_REQ')."""
    cols = list(df.columns)
    if attr_name in cols:
        return attr_name
    prefixed = f"case:{attr_name}"
    if prefixed in cols:
        return prefixed
    low = attr_name.strip().lower()
    for c in cols:
        if c.lower() == low or c.lower() == f"case:{low}":
            return c
    raise ValueError(f"Atribut '{attr_name}' tidak ditemukan pada event log.")


def filter_by_attribute(
    log: EventLogData,
    attribute_name: str,
    mode: str = "numeric_range",
    min_value: float = 10000.0,
    max_value: float = 20000.0,
    text_query: str = "",
    level: str = "case",
) -> FilterOutput:
    """3. Case / Event attribute filtering (inclusive numeric range or text match)."""
    t0 = time.perf_counter()
    col = resolve_attribute_column(log.df, attribute_name)
    is_case_level = level == "case" or col.startswith("case:")

    if mode == "numeric_range":
        lo = float(min_value)
        hi = float(max_value)
        if lo > hi:
            lo, hi = hi, lo
        num_ser = pd.to_numeric(log.df[col], errors="coerce")
        row_mask = (num_ser >= lo) & (num_ser <= hi)
        if is_case_level:
            matched_cids = set(log.df.loc[row_mask, "case:concept:name"].unique().tolist())
            sub_df = log.df.loc[log.df["case:concept:name"].isin(matched_cids)].copy()
            lvl_txt = "seluruh case (mempertahankan semua event)"
        else:
            sub_df = log.df.loc[row_mask].copy()
            lvl_txt = "event"
        lo_disp = format_int_id(int(lo)) if lo.is_integer() else format_float_id(lo, 2)
        hi_disp = format_int_id(int(hi)) if hi.is_integer() else format_float_id(hi, 2)
        rule = f"Tampilkan {lvl_txt} dengan {col} antara {lo_disp} dan {hi_disp} (inklusif)"
        pm4py_call = (
            f"Filter atribut numerik inklusif ({lo} <= pd.to_numeric(log['{col}']) <= {hi}, level='{'case' if is_case_level else 'event'}')"
        )
    else:
        q = text_query.strip()
        if not q:
            raise ValueError("Masukkan nilai teks atribut yang ingin difilter.")
        vals = [v.strip() for v in q.split(",") if v.strip()]
        pm_level = "case" if is_case_level else "event"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sub_df = pm4py.filter_event_attribute_values(
                log.df,
                col,
                vals,
                level=pm_level,
                retain=True,
                case_id_key="case:concept:name",
            )
        rule = f"Tampilkan {pm_level} dengan {col} ∈ {vals}"
        pm4py_call = f"pm4py.filter_event_attribute_values(log, '{col}', {vals}, level='{pm_level}', retain=True)"

    return _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="attribute",
        filter_title="Case / Event Attribute Filtering",
        rule_summary=rule,
        pm4py_call=pm4py_call,
        t0=t0,
    )


def filter_by_case_activity(
    log: EventLogData,
    activities: list[str],
    retain: bool = True,
) -> FilterOutput:
    """4. Case activity filtering: retain/exclude cases containing target activity while keeping all events."""
    t0 = time.perf_counter()
    chosen = [str(a).strip() for a in activities if str(a).strip()]
    if not chosen:
        raise ValueError("Pilih minimal satu aktivitas.")

    verb = "mengandung" if retain else "TIDAK mengandung"
    rule = (
        f"Tampilkan seluruh case yang {verb} aktivitas {chosen} "
        f"dengan mempertahankan semua event pada case tersebut"
    )
    pm4py_call = (
        f"pm4py.filter_event_attribute_values(log, 'concept:name', {chosen}, "
        f"level='case', retain={retain})"
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sub_df = pm4py.filter_event_attribute_values(
            log.df,
            "concept:name",
            chosen,
            level="case",
            retain=retain,
            case_id_key="case:concept:name",
        )
    return _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="case_activity",
        filter_title="Case Activity Filtering (Mempertahankan Seluruh Event)",
        rule_summary=rule,
        pm4py_call=pm4py_call,
        t0=t0,
    )


def filter_by_start_end_activities(
    log: EventLogData,
    start_activities: list[str] | None = None,
    end_activities: list[str] | None = None,
) -> FilterOutput:
    """5. Start and end activity filtering using PM4Py start/end activity filters."""
    t0 = time.perf_counter()
    starts = [str(a).strip() for a in (start_activities or []) if str(a).strip()]
    ends = [str(a).strip() for a in (end_activities or []) if str(a).strip()]
    if not starts and not ends:
        raise ValueError("Pilih minimal Start Activity atau End Activity.")

    work = log.df
    calls = []
    parts = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if starts:
            work = pm4py.filter_start_activities(
                work,
                starts,
                retain=True,
                activity_key="concept:name",
                timestamp_key="time:timestamp",
                case_id_key="case:concept:name",
            )
            calls.append(f"pm4py.filter_start_activities(log, {starts}, retain=True)")
            parts.append(f"dimulai dengan {starts}")
        if ends and not work.empty:
            work = pm4py.filter_end_activities(
                work,
                ends,
                retain=True,
                activity_key="concept:name",
                timestamp_key="time:timestamp",
                case_id_key="case:concept:name",
            )
            calls.append(f"pm4py.filter_end_activities(log, {ends}, retain=True)")
            parts.append(f"diakhiri dengan {ends}")
        elif ends:
            calls.append(f"pm4py.filter_end_activities(log, {ends}, retain=True)")
            parts.append(f"diakhiri dengan {ends}")

    rule = f"Tampilkan case pada {log.file_name} yang " + " dan ".join(parts)
    return _build_filter_output(
        source_log=log,
        sub_df=work,
        filter_key="start_end",
        filter_title="Start & End Activity Filtering",
        rule_summary=rule,
        pm4py_call=" → ".join(calls),
        t0=t0,
    )


def _parse_wall_bound(dt_str: str, is_end: bool) -> pd.Timestamp:
    s = dt_str.strip()
    ts = pd.Timestamp(s)
    if ts.tzinfo is not None:
        ts = ts.tz_localize(None)
    if is_end:
        # If user specified date only ('2011-11-30'), expand to end of day;
        # if specified up to whole second ('2011-11-30 23:59:59'), include fractional seconds (.999999999)
        if len(s) <= 10:
            ts = ts.replace(hour=23, minute=59, second=59, microsecond=999999, nanosecond=999)
        elif "." not in s and ts.microsecond == 0 and ts.nanosecond == 0:
            ts = ts + pd.Timedelta(seconds=1) - pd.Timedelta(nanoseconds=1)
    return ts


def filter_by_timeframe(
    log: EventLogData,
    start_dt_str: str,
    end_dt_str: str,
    scope: str = "case_start",
    use_original_timezone: bool = True,
) -> FilterOutput:
    """6. Time filtering (supporting exact original XES timezone or UTC)."""
    t0 = time.perf_counter()
    t_start = _parse_wall_bound(start_dt_str, is_end=False)
    t_end = _parse_wall_bound(end_dt_str, is_end=True)
    if t_start > t_end:
        t_start, t_end = t_end, t_start

    df = log.df
    if use_original_timezone:
        wall_ts = compute_original_wall_timestamps(df)
        tz_label = "Zona Waktu Asli Berkas XES"
    else:
        wall_ts = df["time:timestamp"].dt.tz_localize(None)
        tz_label = "UTC"

    starts_idx = np.array(
        [log.case_slices[cid][0] for cid in log.case_durations_df["case_id"]],
        dtype=np.int64,
    )
    ends_idx = np.array(
        [log.case_slices[cid][1] - 1 for cid in log.case_durations_df["case_id"]],
        dtype=np.int64,
    )
    cids_arr = log.case_durations_df["case_id"].to_numpy()

    if scope == "case_start":
        first_wall = wall_ts.iloc[starts_idx].to_numpy()
        keep_case_mask = (first_wall >= t_start.to_datetime64()) & (first_wall <= t_end.to_datetime64())
        selected_cids = set(cids_arr[keep_case_mask].tolist())
        sub_df = df.loc[df["case:concept:name"].isin(selected_cids)].copy()
        scope_desc = (
            f"Tampilkan seluruh case yang dimulai antara {t_start.strftime('%Y-%m-%d %H:%M:%S')} s.d. "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')} ({tz_label}) berdasarkan event pertama, "
            f"mempertahankan semua event pada case tersebut"
        )
        pm4py_call = (
            f"Time Filter (case_start ∈ [{t_start.strftime('%Y-%m-%d %H:%M:%S')}, "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')}], tz='{tz_label}', retain_all_events=True)"
        )
    elif scope == "case_contained":
        first_wall = wall_ts.iloc[starts_idx].to_numpy()
        last_wall = wall_ts.iloc[ends_idx].to_numpy()
        keep_case_mask = (first_wall >= t_start.to_datetime64()) & (last_wall <= t_end.to_datetime64())
        selected_cids = set(cids_arr[keep_case_mask].tolist())
        sub_df = df.loc[df["case:concept:name"].isin(selected_cids)].copy()
        scope_desc = (
            f"Tampilkan case yang seluruh event-nya berada dalam [{t_start.strftime('%Y-%m-%d %H:%M:%S')}, "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')}] ({tz_label})"
        )
        pm4py_call = (
            f"pm4py.filter_time_range (mode='traces_contained', [{t_start.strftime('%Y-%m-%d %H:%M:%S')}, "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')}], tz='{tz_label}')"
        )
    else:
        ev_mask = (wall_ts >= t_start) & (wall_ts <= t_end)
        sub_df = df.loc[ev_mask].copy()
        scope_desc = (
            f"Tampilkan hanya event dalam [{t_start.strftime('%Y-%m-%d %H:%M:%S')}, "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')}] ({tz_label})"
        )
        pm4py_call = (
            f"pm4py.filter_time_range (mode='events', [{t_start.strftime('%Y-%m-%d %H:%M:%S')}, "
            f"{t_end.strftime('%Y-%m-%d %H:%M:%S')}], tz='{tz_label}')"
        )

    out = _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="timeframe",
        filter_title="Timeframe Filtering",
        rule_summary=scope_desc,
        pm4py_call=pm4py_call,
        t0=t0,
    )

    # Compute exact diagnostic: which cases in the filtered output have events AFTER t_end?
    if out.filtered_log is not None and not out.filtered_log.df.empty:
        f_df = out.filtered_log.df
        f_wall = (
            compute_original_wall_timestamps(f_df)
            if use_original_timezone
            else f_df["time:timestamp"].dt.tz_localize(None)
        )
        after_mask = f_wall > t_end
        after_cids = sorted(
            f_df.loc[after_mask, "case:concept:name"].astype(str).unique().tolist(),
            key=_natural_case_sort_key,
        )
        after_set = set(after_cids)
        after_cases_df = out.cases_summary_df.loc[
            out.cases_summary_df["Case ID"].astype(str).isin(after_set)
        ].reset_index(drop=True)
    else:
        after_cids = []
        after_cases_df = pd.DataFrame()

    out.extra_diagnostics = {
        "t_start_str": t_start.strftime("%Y-%m-%d %H:%M:%S"),
        "t_end_str": t_end.strftime("%Y-%m-%d %H:%M:%S"),
        "tz_label": tz_label,
        "after_end_case_count": len(after_cids),
        "after_end_case_ids": after_cids,
        "after_end_cases_df": after_cases_df,
    }
    return out


def filter_by_top_variants(
    log: EventLogData,
    top_k: int = 5,
) -> FilterOutput:
    """7. Variant filtering: keep cases belonging to top-K most frequent process variants."""
    t0 = time.perf_counter()
    k = max(1, int(top_k))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sub_df = pm4py.filter_variants_top_k(
            log.df,
            k=k,
            activity_key="concept:name",
            timestamp_key="time:timestamp",
            case_id_key="case:concept:name",
        )
    rule = f"Tampilkan seluruh case yang termasuk dalam Top-{k} process variant dengan frekuensi tertinggi"
    pm4py_call = f"pm4py.filter_variants_top_k(log, k={k})"
    return _build_filter_output(
        source_log=log,
        sub_df=sub_df,
        filter_key="variant_top_k",
        filter_title=f"Variant Filtering (Top-{k} Process Variants)",
        rule_summary=rule,
        pm4py_call=pm4py_call,
        t0=t0,
    )


# ==================== DYNAMIC EVIDENCE QUERY & XES EXPORT ====================


def query_cases_by_activity(
    filter_out: FilterOutput,
    activity: str,
    must_contain: bool = True,
) -> CaseActivityQueryResult:
    """Dynamically check how many cases in a filtered sublog contain (or do NOT contain) an activity."""
    act = str(activity).strip()
    flog = filter_out.filtered_log
    if flog is None or flog.df.empty or flog.total_cases == 0:
        return CaseActivityQueryResult(
            activity=act,
            must_contain=must_contain,
            matched_cases=0,
            total_cases=0,
            percentage=0.0,
            activity_event_count=0,
            case_ids=[],
            cases_df=pd.DataFrame(),
        )

    fdf = flog.df
    ev_mask = fdf["concept:name"] == act
    ev_cnt = int(ev_mask.sum())
    cids_with = set(fdf.loc[ev_mask, "case:concept:name"].astype(str).unique().tolist())
    all_cids = set(flog.case_durations_df["case_id"].astype(str).tolist())

    target_set = cids_with if must_contain else (all_cids - cids_with)
    sorted_ids = sorted(target_set, key=_natural_case_sort_key)
    pct = (len(sorted_ids) / flog.total_cases * 100.0) if flog.total_cases > 0 else 0.0
    sub_cases_df = filter_out.cases_summary_df.loc[
        filter_out.cases_summary_df["Case ID"].astype(str).isin(target_set)
    ].reset_index(drop=True)

    return CaseActivityQueryResult(
        activity=act,
        must_contain=must_contain,
        matched_cases=len(sorted_ids),
        total_cases=flog.total_cases,
        percentage=pct,
        activity_event_count=ev_cnt,
        case_ids=sorted_ids,
        cases_df=sub_cases_df,
    )


def export_sublog_xes(filtered_log: EventLogData, output_path: str) -> str:
    """Export a filtered EventLogData to standard XES (.xes / .xes.gz) via pm4py.write_xes."""
    if filtered_log is None or filtered_log.df.empty:
        raise ValueError("Sublog hasil filtering kosong dan tidak dapat disimpan sebagai XES.")
    if not output_path:
        raise ValueError("Path tujuan penyimpanan XES belum dipilih.")

    out_abs = os.path.abspath(output_path)
    low = out_abs.lower()
    if not (low.endswith(".xes") or low.endswith(".xes.gz")):
        out_abs += ".xes"

    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    clean_cols = [c for c in filtered_log.df.columns if not str(c).startswith("_")]
    export_df = filtered_log.df[clean_cols].copy()

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pm4py.write_xes(
            export_df,
            out_abs,
            case_id_key="case:concept:name",
        )
    return out_abs
