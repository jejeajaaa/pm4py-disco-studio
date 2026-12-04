"""Data models for the General-Purpose PM4Py Process Mining Desktop Application (Tahap 1 & Tahap 2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class AttributeMapping:
    """Column mapping from imported XES attributes to canonical PM4Py keys."""

    case_id_col: str = "case:concept:name"
    activity_col: str = "concept:name"
    timestamp_col: str = "time:timestamp"
    resource_col: str = "org:resource"


@dataclass
class ValidationInfo:
    """Validation results for an imported XES event log."""

    has_case_id: bool
    has_activity: bool
    has_timestamp: bool
    has_lifecycle: bool
    lifecycle_values: list[str] = field(default_factory=list)
    has_resource: bool = False
    resource_count: int = 0
    missing_resource_events: int = 0
    has_group: bool = False
    group_count: int = 0
    activity_count: int = 0
    all_attributes: list[tuple[str, str, int]] = field(default_factory=list)
    mapping: AttributeMapping = field(default_factory=AttributeMapping)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    bpic17_notes: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return self.has_case_id and self.has_activity and self.has_timestamp and not self.errors


@dataclass
class EventLogData:
    """Loaded and indexed event log ready for fast, consistent case-level analysis & discovery."""

    file_path: str
    file_name: str
    file_size_bytes: int
    load_seconds: float
    df: pd.DataFrame
    case_durations_df: pd.DataFrame
    case_slices: dict[str, tuple[int, int]]
    case_meta: dict[str, tuple[int, pd.Timestamp, pd.Timestamp, float]]
    total_cases: int
    total_events: int
    validation: ValidationInfo
    ordering_policy: str
    loaded_at: str
    total_activities: int = 0
    total_variants: int = 0

    def get_case_trace(self, case_id: str) -> pd.DataFrame:
        """Return ordered events for a single case in O(1) slice time (zero-copy view)."""
        bounds = self.case_slices.get(case_id)
        if bounds is None:
            return self.df.iloc[0:0]
        start, end = bounds
        return self.df.iloc[start:end]

    def get_case_subset_df(self, max_cases: int | None = None) -> tuple[pd.DataFrame, str, bool]:
        """Return an identically preprocessed, deterministically ordered DataFrame (full or case subset).

        Guarantees identical case selection, event order, and preprocessing across algorithms.
        """
        if max_cases is None or max_cases <= 0 or max_cases >= self.total_cases:
            label = f"Seluruh Event Log ({format_int_id(self.total_cases)} case, {format_int_id(self.total_events)} event)"
            return self.df, label, False

        n = int(max_cases)
        # Slice contiguously from deterministically ordered case_slices in O(1)
        ordered_cids = self.case_durations_df["case_id"].iloc[:n].tolist()
        if not ordered_cids:
            return self.df.iloc[0:0], "Subset kosong (0 case)", True
        last_cid = ordered_cids[-1]
        _, end_row = self.case_slices[str(last_cid)]
        sub_df = self.df.iloc[:end_row].copy()
        label = (
            f"Subset Berbasis Case: {format_int_id(n)} case pertama dari {format_int_id(self.total_cases)} "
            f"({format_int_id(len(sub_df))} event · identik untuk kedua algoritma)"
        )
        return sub_df, label, True


@dataclass
class OverviewStats:
    """Basic general-purpose event log statistics (F02 & F08)."""

    total_cases: int
    total_events: int
    total_activities: int
    total_variants: int
    start_time: pd.Timestamp | None
    end_time: pd.Timestamp | None
    mean_duration_days: float
    median_duration_days: float
    mean_duration_hours: float
    median_duration_hours: float
    mean_duration_minutes: float
    median_duration_minutes: float
    activity_df: pd.DataFrame
    variant_df: pd.DataFrame
    case_durations_df: pd.DataFrame
    resource_df: pd.DataFrame = field(default_factory=pd.DataFrame)


@dataclass
class AnalysisResult:
    """Unified output structure for every exercise analysis (11.7 A-E, 11.15, 11.18, 11.22)."""

    code: str
    group: str
    short_label: str
    title: str
    question_text: str
    primary_value_display: str
    primary_unit: str
    secondary_display: str
    metrics: dict[str, Any]
    rule_description: str
    denominator: int
    parameters: dict[str, Any]
    is_exploration: bool
    cases_df: pd.DataFrame
    trigger_indices: dict[str, set[int]]
    evidence_df: pd.DataFrame
    extra_notes: str = ""
    elapsed_seconds: float = 0.0


@dataclass
class SoundnessResult:
    """F11: Result of PM4Py soundness check (Woflan) on a discovered Petri net."""

    status: str  # "Sound", "Not Sound", or "N/A"
    is_sound: bool | None
    diagnostics: list[str] = field(default_factory=list)
    extra_info: dict[str, str] = field(default_factory=dict)
    failure_reason: str = ""
    elapsed_seconds: float = 0.0


@dataclass
class MetricValue:
    """F12: Single model quality dimension computed via PM4Py default functions."""

    key: str
    label: str
    pm4py_call: str
    value: float | None
    display: str
    details: dict[str, Any] = field(default_factory=dict)
    failure_reason: str = ""
    elapsed_seconds: float = 0.0

    @property
    def is_available(self) -> bool:
        return self.value is not None and not self.failure_reason


@dataclass
class DiscoveryModelResult:
    """F09-F12: Discovered Petri net + markings + soundness + 4 quality dimensions."""

    algorithm_key: str  # "alpha" | "inductive"
    algorithm_label: str
    pm4py_discovery_call: str
    parameters: dict[str, Any]
    is_baseline: bool
    is_subset: bool
    subset_label: str
    file_name: str
    file_path: str
    evaluated_cases: int
    evaluated_events: int
    evaluated_activities: int
    total_log_cases: int
    total_log_events: int
    case_id_key: str
    activity_key: str
    timestamp_key: str
    preprocessing_policy: str
    pm4py_version: str
    discovery_seconds: float
    net: Any
    initial_marking: Any
    final_marking: Any
    place_count: int
    transition_count: int
    visible_transition_count: int
    silent_transition_count: int
    arc_count: int
    initial_marking_str: str
    final_marking_str: str
    soundness: SoundnessResult | None = None
    fitness: MetricValue | None = None
    precision: MetricValue | None = None
    generalization: MetricValue | None = None
    simplicity: MetricValue | None = None
    evaluation_seconds: float = 0.0
    created_at: str = ""
    interpretation_text: str = ""
    activity_frequencies: dict[str, int] = field(default_factory=dict)


def format_int_id(value: int) -> str:
    """Format integer with Indonesian thousand separator (dot)."""
    return f"{int(value):,}".replace(",", ".")


def format_float_id(value: float, decimals: int = 1) -> str:
    """Format float with Indonesian thousand separator (dot) and decimal comma."""
    formatted = f"{float(value):,.{decimals}f}"
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")
