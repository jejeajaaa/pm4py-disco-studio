"""F01 & F08: General-purpose XES event log import, attribute mapping, validation, and indexing."""

from __future__ import annotations

import gzip
import os
import re
import sys
import time
import warnings
from datetime import datetime
from typing import Callable

import numpy as np
import pandas as pd
import pm4py

from core.models import AttributeMapping, EventLogData, ValidationInfo

_XES_EVENT_TS_RE = re.compile(
    rb'key="time:timestamp"\s+value="[^"]*?(Z|[+-]\d{2}:?\d{2})"'
)
_STR_TZ_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})\s*$")


def _parse_tz_token_minutes(tok: str | bytes) -> int:
    s = tok.decode("ascii", "ignore").strip() if isinstance(tok, bytes) else tok.strip()
    if not s or s == "Z" or s == "z":
        return 0
    sign = -1 if s[0] == "-" else 1
    digits = s[1:].replace(":", "")
    if len(digits) >= 4 and digits[:4].isdigit():
        return sign * (int(digits[:2]) * 60 + int(digits[2:4]))
    return 0


def _extract_xes_tz_offsets_minutes(file_path: str, expected_events: int) -> np.ndarray | None:
    """Extract per-event timezone offset (in minutes from UTC) directly from raw XES / XES.GZ."""
    if expected_events <= 0 or not file_path or not os.path.isfile(file_path):
        return None
    offsets: list[int] = []
    opener = gzip.open if file_path.lower().endswith(".gz") else open
    try:
        in_event = False
        with opener(file_path, "rb") as fh:
            for line in fh:
                if not in_event:
                    if b"<event" in line:
                        in_event = True
                        if b"</event>" in line:
                            m = _XES_EVENT_TS_RE.search(line)
                            offsets.append(_parse_tz_token_minutes(m.group(1)) if m else 0)
                            in_event = False
                else:
                    if b'key="time:timestamp"' in line:
                        m = _XES_EVENT_TS_RE.search(line)
                        if m:
                            offsets.append(_parse_tz_token_minutes(m.group(1)))
                    if b"</event>" in line:
                        in_event = False
        if len(offsets) == expected_events:
            return np.asarray(offsets, dtype=np.int16)
    except Exception:
        return None
    return None


def _infer_series_tz_offsets_minutes(ts_col: pd.Series) -> np.ndarray:
    """Infer per-row timezone offsets in minutes from a timestamp Series prior to UTC conversion."""
    n = len(ts_col)
    if n == 0:
        return np.zeros(0, dtype=np.int16)
    if isinstance(ts_col.dtype, pd.DatetimeTZDtype):
        if str(ts_col.dt.tz) == "UTC":
            return np.zeros(n, dtype=np.int16)
        valid = ts_col.notna()
        out = np.zeros(n, dtype=np.int16)
        if bool(valid.any()):
            loc_naive = ts_col.loc[valid].dt.tz_localize(None)
            utc_naive = ts_col.loc[valid].dt.tz_convert("UTC").dt.tz_localize(None)
            mins = ((loc_naive - utc_naive).dt.total_seconds() // 60).to_numpy(dtype=np.int16)
            out[valid.to_numpy()] = mins
        return out

    # Object or string series (ISO strings or datetime objects)
    first_valid = ts_col.dropna().iloc[0] if ts_col.notna().any() else None
    if isinstance(first_valid, str):
        extracted = ts_col.astype(str).str.extract(_STR_TZ_RE, expand=False).fillna("Z")
        uniq = {val: _parse_tz_token_minutes(val) for val in extracted.unique()}
        return extracted.map(uniq).to_numpy(dtype=np.int16)
    if hasattr(first_valid, "utcoffset"):
        vals = [
            int(v.utcoffset().total_seconds() // 60)
            if (v is not None and not pd.isna(v) and getattr(v, "utcoffset", lambda: None)() is not None)
            else 0
            for v in ts_col.tolist()
        ]
        return np.asarray(vals, dtype=np.int16)
    return np.zeros(n, dtype=np.int16)

REQUIRED_COLUMNS = ("case:concept:name", "concept:name", "time:timestamp")
ORDERING_POLICY = (
    "Urutan trace deterministik: time:timestamp (UTC); tie-break posisi asli pada berkas XES."
)

ProgressCallback = Callable[[int, str], None]
CancelCheck = Callable[[], bool]


class EventLogLoadError(Exception):
    """Raised when an XES file cannot be read or fails required attribute validation."""


class LoadCancelledError(Exception):
    """Raised when the user cancels a running load or analysis operation."""


def _is_empty_resource(series: pd.Series) -> pd.Series:
    """Return boolean mask where resource is missing, NaN, or blank string."""
    if series.empty:
        return pd.Series(dtype=bool)
    is_na = series.isna()
    as_str = series.astype(str).str.strip().str.lower()
    is_blank = as_str.isin({"", "nan", "none", "null", "<na>"})
    return is_na | is_blank


def auto_detect_mapping(columns: list[str] | set[str]) -> AttributeMapping:
    """Auto-detect XES attribute mapping, preferring standard XES extensions."""
    cols = list(columns)
    col_set = set(cols)

    case_col = "case:concept:name"
    if case_col not in col_set:
        for cand in ("case_id", "case:id", "caseid", "case"):
            matched = next((c for c in cols if c.lower() == cand), None)
            if matched:
                case_col = matched
                break

    act_col = "concept:name"
    if act_col not in col_set:
        for cand in ("activity", "event", "task", "action"):
            matched = next((c for c in cols if c.lower() == cand), None)
            if matched:
                act_col = matched
                break

    ts_col = "time:timestamp"
    if ts_col not in col_set:
        for cand in ("timestamp", "time", "datetime", "date"):
            matched = next((c for c in cols if c.lower() == cand), None)
            if matched:
                ts_col = matched
                break

    res_col = "org:resource"
    if res_col not in col_set and "org:group" in col_set:
        res_col = "org:group"

    return AttributeMapping(
        case_id_col=case_col,
        activity_col=act_col,
        timestamp_col=ts_col,
        resource_col=res_col,
    )


def apply_attribute_mapping(
    df: pd.DataFrame, mapping: AttributeMapping | None = None
) -> tuple[pd.DataFrame, AttributeMapping]:
    """Ensure canonical PM4Py columns reflect the active AttributeMapping."""
    if df is None or df.empty:
        return df, mapping or AttributeMapping()

    eff = mapping if mapping is not None else auto_detect_mapping(list(df.columns))
    cols = set(df.columns)
    needs_copy = False
    for src, dst in (
        (eff.case_id_col, "case:concept:name"),
        (eff.activity_col, "concept:name"),
        (eff.timestamp_col, "time:timestamp"),
    ):
        if src != dst and src in cols:
            needs_copy = True
            break

    out_df = df.copy() if needs_copy else df
    if eff.case_id_col != "case:concept:name" and eff.case_id_col in cols:
        out_df["case:concept:name"] = out_df[eff.case_id_col]
    if eff.activity_col != "concept:name" and eff.activity_col in cols:
        out_df["concept:name"] = out_df[eff.activity_col]
    if eff.timestamp_col != "time:timestamp" and eff.timestamp_col in cols:
        out_df["time:timestamp"] = out_df[eff.timestamp_col]
    return out_df, eff


def validate_dataframe(
    df: pd.DataFrame, mapping: AttributeMapping | None = None
) -> ValidationInfo:
    """Inspect and validate required general-purpose XES attributes and optional extensions."""
    errors: list[str] = []
    warnings_list: list[str] = []
    bpic17_notes: list[str] = []
    eff_mapping = mapping or AttributeMapping()

    if df is None or not isinstance(df, pd.DataFrame) or len(df) == 0:
        errors.append("Berkas XES tidak berisi event (kosong).")
        return ValidationInfo(
            has_case_id=False,
            has_activity=False,
            has_timestamp=False,
            has_lifecycle=False,
            mapping=eff_mapping,
            errors=errors,
        )

    cols = set(df.columns)
    has_case_id = "case:concept:name" in cols
    has_activity = "concept:name" in cols
    has_timestamp = "time:timestamp" in cols

    if not has_case_id:
        errors.append(
            f"Atribut Case ID ('{eff_mapping.case_id_col}' / 'case:concept:name') tidak ditemukan."
        )
    if not has_activity:
        errors.append(
            f"Atribut Activity ('{eff_mapping.activity_col}' / 'concept:name') tidak ditemukan."
        )
    if not has_timestamp:
        errors.append(
            f"Atribut Timestamp ('{eff_mapping.timestamp_col}' / 'time:timestamp') tidak ditemukan."
        )

    activity_count = 0
    if has_activity:
        empty_act = df["concept:name"].isna() | (df["concept:name"].astype(str).str.strip() == "")
        if int(empty_act.sum()) == len(df):
            errors.append("Seluruh nilai aktivitas ('concept:name') kosong.")
        else:
            activity_count = int(df.loc[~empty_act, "concept:name"].astype(str).nunique())

    if has_case_id:
        empty_cid = df["case:concept:name"].isna() | (
            df["case:concept:name"].astype(str).str.strip() == ""
        )
        if int(empty_cid.sum()) == len(df):
            errors.append("Seluruh nilai Case ID ('case:concept:name') kosong.")

    has_lifecycle = "lifecycle:transition" in cols
    lifecycle_values: list[str] = []
    if has_lifecycle:
        lc_clean = df["lifecycle:transition"].dropna().astype(str).str.strip()
        lifecycle_values = sorted(v for v in lc_clean.unique().tolist() if v)
    else:
        bpic17_notes.append(
            "Atribut 'lifecycle:transition' tidak tersedia (opsional untuk discovery umum; "
            "dibutuhkan khusus pada Exercise BPIC17 11.15 & 11.18)."
        )

    has_resource = "org:resource" in cols
    resource_count = 0
    missing_resource_events = 0
    if has_resource:
        empty_mask = _is_empty_resource(df["org:resource"])
        missing_resource_events = int(empty_mask.sum())
        valid_res = df.loc[~empty_mask, "org:resource"].astype(str).str.strip()
        resource_count = int(valid_res.nunique())
    else:
        bpic17_notes.append(
            "Atribut 'org:resource' tidak tersedia (opsional untuk discovery umum; "
            "dibutuhkan khusus pada Exercise BPIC17 11.18)."
        )

    has_group = "org:group" in cols
    group_count = 0
    if has_group:
        empty_grp = _is_empty_resource(df["org:group"])
        valid_grp = df.loc[~empty_grp, "org:group"].astype(str).str.strip()
        group_count = int(valid_grp.nunique())

    all_attributes: list[tuple[str, str, int]] = []
    for col in df.columns:
        if str(col).startswith("_"):
            continue
        non_null = int(df[col].notna().sum())
        all_attributes.append((str(col), str(df[col].dtype), non_null))

    return ValidationInfo(
        has_case_id=has_case_id,
        has_activity=has_activity,
        has_timestamp=has_timestamp,
        has_lifecycle=has_lifecycle,
        lifecycle_values=lifecycle_values,
        has_resource=has_resource,
        resource_count=resource_count,
        missing_resource_events=missing_resource_events,
        has_group=has_group,
        group_count=group_count,
        activity_count=activity_count,
        all_attributes=all_attributes,
        mapping=eff_mapping,
        errors=errors,
        warnings=warnings_list,
        bpic17_notes=bpic17_notes,
    )


def prepare_log_data(
    df: pd.DataFrame,
    file_path: str,
    load_seconds: float,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    copy_df: bool = True,
    mapping: AttributeMapping | None = None,
) -> EventLogData:
    """Validate, stably sort, and build fast per-case indices for any XES event log DataFrame."""
    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses dibatalkan oleh pengguna.")

    if progress_cb:
        progress_cb(65, "Memvalidasi pemetaan atribut event log…")

    mapped_df, eff_mapping = apply_attribute_mapping(df, mapping)
    validation = validate_dataframe(mapped_df, mapping=eff_mapping)
    if not validation.is_valid:
        raise EventLogLoadError("\n".join(validation.errors))

    work_df = mapped_df.copy() if (copy_df and mapped_df is df) else mapped_df
    n_rows = len(work_df)
    work_df["_orig_idx"] = np.arange(n_rows, dtype=np.int64)

    # Normalize core columns only when needed
    if work_df["case:concept:name"].dtype != object and not pd.api.types.is_string_dtype(
        work_df["case:concept:name"].dtype
    ):
        work_df["case:concept:name"] = work_df["case:concept:name"].astype(str)
    if work_df["concept:name"].dtype != object and not pd.api.types.is_string_dtype(
        work_df["concept:name"].dtype
    ):
        work_df["concept:name"] = work_df["concept:name"].astype(str)

    if progress_cb:
        progress_cb(72, "Menyeragamkan timestamp (UTC) dan urutan event…")

    ts_col = work_df["time:timestamp"]
    if "_orig_tz_offset_min" not in work_df.columns or len(work_df["_orig_tz_offset_min"]) != n_rows:
        work_df["_orig_tz_offset_min"] = _infer_series_tz_offsets_minutes(ts_col)

    if isinstance(ts_col.dtype, pd.DatetimeTZDtype) and str(ts_col.dt.tz) == "UTC":
        ts = ts_col
    else:
        ts = pd.to_datetime(ts_col, utc=True, errors="coerce")

    invalid_ts = int(ts.isna().sum())
    if invalid_ts == n_rows:
        raise EventLogLoadError(
            "Semua nilai 'time:timestamp' tidak valid dan tidak dapat dibaca sebagai tanggal/waktu."
        )
    if invalid_ts > 0:
        validation.warnings.append(
            f"Ditemukan {invalid_ts} event dengan timestamp tidak valid; event tersebut diabaikan."
        )
        valid_mask = ts.notna()
        work_df = work_df.loc[valid_mask].reset_index(drop=True)
        ts = ts.loc[valid_mask].reset_index(drop=True)
        n_rows = len(work_df)

    # Always normalize timestamp unit to nanoseconds (datetime64[ns, UTC]) for PM4Py compatibility
    if hasattr(ts.dt, "as_unit"):
        ts = ts.dt.as_unit("ns")
    work_df["time:timestamp"] = ts

    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses dibatalkan oleh pengguna.")

    # Fast O(N) check: are cases already contiguous and timestamps non-decreasing within each case?
    case_ids_arr = work_df["case:concept:name"].to_numpy()
    ts_ns = ts.astype("int64").to_numpy()
    same_case = case_ids_arr[1:] == case_ids_arr[:-1]
    change_idx = np.flatnonzero(~same_case) + 1
    num_blocks = len(change_idx) + 1
    num_unique_cases = int(work_df["case:concept:name"].nunique())

    is_contiguous = num_blocks == num_unique_cases
    is_mono_within_case = bool(np.all(ts_ns[1:][same_case] >= ts_ns[:-1][same_case]))

    if not (is_contiguous and is_mono_within_case):
        first_case_pos = (
            work_df.groupby("case:concept:name", sort=False)["_orig_idx"].transform("min")
        )
        work_df["_case_order"] = first_case_pos
        work_df = work_df.sort_values(
            by=["_case_order", "case:concept:name", "time:timestamp", "_orig_idx"],
            kind="mergesort",
        ).reset_index(drop=True)
        work_df = work_df.drop(columns=["_case_order"])
        case_ids_arr = work_df["case:concept:name"].to_numpy()
        change_idx = np.flatnonzero(case_ids_arr[1:] != case_ids_arr[:-1]) + 1

    starts = np.concatenate(([0], change_idx))
    ends = np.concatenate((change_idx, [len(work_df)]))
    event_counts = (ends - starts).astype(np.int64)

    # Vectorized 0-based position of each event inside its case trace (O(N))
    work_df["_pos_in_case"] = np.arange(len(work_df), dtype=np.int64) - np.repeat(
        starts, event_counts
    )

    if progress_cb:
        progress_cb(85, "Menghitung indeks, varian, dan durasi per case…")

    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses dibatalkan oleh pengguna.")

    case_id_list = case_ids_arr[starts].tolist()
    case_slices: dict[str, tuple[int, int]] = {
        str(cid): (int(s), int(e)) for cid, s, e in zip(case_id_list, starts, ends)
    }

    # Vectorized per-case duration & endpoint summary (exact trace min/max timestamps)
    ts_series = work_df["time:timestamp"]
    act_arr = work_df["concept:name"].to_numpy()

    start_times = ts_series.iloc[starts].reset_index(drop=True)
    end_times = ts_series.iloc[ends - 1].reset_index(drop=True)
    duration_seconds = (end_times - start_times).dt.total_seconds().to_numpy(dtype=np.float64)
    first_activities = act_arr[starts]
    last_activities = act_arr[ends - 1]

    # Fast O(N) unique variant count from contiguous case slices
    act_codes, unique_acts = pd.factorize(act_arr, sort=False)
    total_activities = int(len(unique_acts))
    validation.activity_count = total_activities
    variant_hashes = {
        act_codes[s:e].tobytes() for s, e in zip(starts.tolist(), ends.tolist())
    }
    total_variants = len(variant_hashes)

    duration_days_arr = duration_seconds / 86400.0
    case_id_strs = [str(c) for c in case_id_list]
    case_durations_df = pd.DataFrame(
        {
            "case_id": case_id_strs,
            "event_count": event_counts,
            "start_time": start_times,
            "end_time": end_times,
            "duration_seconds": duration_seconds,
            "duration_days": duration_days_arr,
            "duration_hours": duration_seconds / 3600.0,
            "duration_minutes": duration_seconds / 60.0,
            "first_activity": first_activities,
            "last_activity": last_activities,
        }
    )

    case_meta: dict[str, tuple[int, pd.Timestamp, pd.Timestamp, float]] = {
        cid: (int(cnt), st, en, float(dd))
        for cid, cnt, st, en, dd in zip(
            case_id_strs, event_counts, start_times, end_times, duration_days_arr
        )
    }

    file_size = os.path.getsize(file_path) if (file_path and os.path.exists(file_path)) else 0
    file_name = os.path.basename(file_path) if file_path else "synthetic.xes"

    if progress_cb:
        progress_cb(100, "Event log siap dianalisis.")

    return EventLogData(
        file_path=file_path,
        file_name=file_name,
        file_size_bytes=file_size,
        load_seconds=load_seconds,
        df=work_df,
        case_durations_df=case_durations_df,
        case_slices=case_slices,
        case_meta=case_meta,
        total_cases=len(case_id_strs),
        total_events=len(work_df),
        validation=validation,
        ordering_policy=ORDERING_POLICY,
        loaded_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        total_activities=total_activities,
        total_variants=total_variants,
    )


def remap_loaded_log(log: EventLogData, mapping: AttributeMapping) -> EventLogData:
    """Re-apply custom attribute mapping onto an already loaded DataFrame without re-reading disk."""
    keep_cols = [
        c for c in log.df.columns if (not str(c).startswith("_")) or c == "_orig_tz_offset_min"
    ]
    clean_df = log.df[keep_cols].copy()
    if "_orig_idx" in log.df.columns:
        clean_df = clean_df.iloc[np.argsort(log.df["_orig_idx"].to_numpy())].reset_index(drop=True)
    return prepare_log_data(
        df=clean_df,
        file_path=log.file_path,
        load_seconds=log.load_seconds,
        copy_df=False,
        mapping=mapping,
    )


def load_xes_file(
    file_path: str,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    mapping: AttributeMapping | None = None,
) -> EventLogData:
    """Import an XES or XES.GZ file using PM4Py (r4pm-accelerated when available)."""
    if not file_path or not os.path.isfile(file_path):
        raise EventLogLoadError(f"Berkas tidak ditemukan: {file_path}")

    lower = file_path.lower()
    if not (lower.endswith(".xes") or lower.endswith(".xes.gz")):
        raise EventLogLoadError(
            "Format berkas tidak didukung. Pilih berkas berekstensi .xes atau .xes.gz."
        )

    if progress_cb:
        progress_cb(15, f"Membaca berkas XES dengan PM4Py ({os.path.basename(file_path)})…")

    # Ensure stdout/stderr are writable even if invoked under pythonw.exe without a console
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    t0 = time.perf_counter()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*r4pm.*", category=UserWarning)
        try:
            try:
                df = pm4py.read_xes(
                    file_path,
                    return_legacy_log_object=False,
                    show_progress_bar=False,
                )
            except TypeError:
                df = pm4py.read_xes(file_path, return_legacy_log_object=False)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            # Clean fallback attempt via pure-Python iterparse
            try:
                df = pm4py.read_xes(
                    file_path,
                    variant="iterparse",
                    return_legacy_log_object=False,
                    show_progress_bar=False,
                )
            except BaseException as exc2:
                if isinstance(exc2, (KeyboardInterrupt, SystemExit)):
                    raise
                raise EventLogLoadError(
                    f"Gagal membaca berkas XES (berkas mungkin rusak atau tidak sesuai standar XES).\nDetail: {exc2}"
                ) from exc2

    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses dibatalkan oleh pengguna.")

    eff_mapping = mapping if mapping is not None else auto_detect_mapping(list(df.columns))
    if eff_mapping.timestamp_col == "time:timestamp":
        xes_tz = _extract_xes_tz_offsets_minutes(file_path, len(df))
        if xes_tz is not None:
            df["_orig_tz_offset_min"] = xes_tz

    log_data = prepare_log_data(
        df=df,
        file_path=file_path,
        load_seconds=0.0,
        progress_cb=progress_cb,
        cancel_check=cancel_check,
        copy_df=False,
        mapping=eff_mapping,
    )
    log_data.load_seconds = time.perf_counter() - t0
    return log_data
