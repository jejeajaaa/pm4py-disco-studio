"""F07 & F12: CSV export for exercise answers, case evidence, and discovery model evaluations."""

from __future__ import annotations

import csv
import os
import sys
from datetime import datetime

import pandas as pd
import pm4py

from core.engine import QUESTION_ORDER
from core.models import AnalysisResult, DiscoveryModelResult, EventLogData


def _safe_slug(code: str) -> str:
    return code.lower().replace(" ", "_").replace(".", "_")


def _write_csv_with_metadata(
    file_path: str,
    metadata_lines: list[tuple[str, str]],
    df: pd.DataFrame,
    summary_section: list[tuple[str, str]] | None = None,
    table_heading: str | None = None,
) -> None:
    """Write a UTF-8 BOM CSV with metadata, optional structured answer summary, and data table."""
    os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
    with open(file_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        for key, val in metadata_lines:
            writer.writerow([f"# {key}", str(val)])
        writer.writerow([])

        if summary_section:
            writer.writerow(["RINGKASAN JAWABAN", ""])
            writer.writerow(["Metrik", "Nilai"])
            for label, value in summary_section:
                writer.writerow([label, value])
            writer.writerow([])

        if table_heading:
            writer.writerow([table_heading])

        if df is not None and not df.empty:
            writer.writerow(list(df.columns))
            for row in df.itertuples(index=False, name=None):
                writer.writerow(list(row))
        elif df is not None:
            writer.writerow(list(df.columns))


def _common_metadata(log: EventLogData) -> list[tuple[str, str]]:
    mapping = log.validation.mapping
    return [
        ("File Log", log.file_name),
        ("Path File", log.file_path),
        ("Waktu Ekspor", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("Total Case pada Log", str(log.total_cases)),
        ("Total Event pada Log", str(log.total_events)),
        ("Total Aktivitas pada Log", str(log.total_activities)),
        (
            "Pemetaan Atribut",
            f"case={mapping.case_id_col}, activity={mapping.activity_col}, timestamp={mapping.timestamp_col}",
        ),
        ("Aturan Urutan Event", log.ordering_policy),
        ("Versi Python", sys.version.split()[0]),
        ("Versi PM4Py", getattr(pm4py, "__version__", "unknown")),
        ("Versi Pandas", pd.__version__),
    ]


def _question_summary_rows(result: AnalysisResult) -> list[tuple[str, str]]:
    """Build structured answer rows (case count, cycle time, percentage, rule) for per-question CSV."""
    m = result.metrics
    rows: list[tuple[str, str]] = [
        ("Kode Soal", result.code),
        ("Judul", result.title),
        ("Mode", "Eksplorasi" if result.is_exploration else "Soal Wajib"),
        ("Jawaban Utama", f"{result.primary_value_display} {result.primary_unit}"),
        ("Ringkasan", result.secondary_display),
    ]
    if "case_count" in m:
        rows.append(("Jumlah Case Terpilih", str(m["case_count"])))
    rows.append(("Total Case pada Log", str(result.denominator)))
    if "mean_cycle_time_days" in m:
        rows.append(("Rata-rata Cycle Time (hari)", f"{m['mean_cycle_time_days']:.4f}"))
    if "median_cycle_time_days" in m:
        rows.append(("Median Cycle Time (hari)", f"{m['median_cycle_time_days']:.4f}"))
    if "mean_cycle_time_hours" in m:
        rows.append(("Rata-rata Cycle Time (jam)", f"{m['mean_cycle_time_hours']:.4f}"))
    if "percentage" in m:
        rows.append(("Persentase (%)", f"{m['percentage']:.4f}"))
    rows.append(("Aturan Filter", result.rule_description))
    if result.parameters:
        param_str = ", ".join(f"{k}={v}" for k, v in result.parameters.items())
        rows.append(("Parameter", param_str))
    if result.extra_notes:
        rows.append(("Catatan", result.extra_notes))
    return rows


def export_summary_csv(
    output_dir: str,
    log: EventLogData,
    results: dict[str, AnalysisResult],
) -> str:
    """Export summary table of all executed exercises to jawaban_ringkas.csv."""
    rows = []
    for code in QUESTION_ORDER:
        res = results.get(code)
        if res is None:
            continue
        m = res.metrics
        rows.append(
            {
                "Kode": res.code,
                "Kelompok": res.group,
                "Pertanyaan": res.question_text,
                "Mode": "Eksplorasi" if res.is_exploration else "Soal Wajib",
                "Nilai Utama": res.primary_value_display,
                "Satuan": res.primary_unit,
                "Keterangan": res.secondary_display,
                "Jumlah Case": m.get("case_count", ""),
                "Rata-rata Cycle Time (hari)": (
                    f"{m['mean_cycle_time_days']:.4f}"
                    if "mean_cycle_time_days" in m
                    else ""
                ),
                "Persentase (%)": (
                    f"{m['percentage']:.4f}" if "percentage" in m else ""
                ),
                "Total Case pada Log": res.denominator,
                "Aturan Filter": res.rule_description,
                "Catatan Tambahan": res.extra_notes,
            }
        )

    summary_df = pd.DataFrame(rows)
    out_path = os.path.join(output_dir, "jawaban_ringkas.csv")
    _write_csv_with_metadata(out_path, _common_metadata(log), summary_df)
    return out_path


def export_single_question_csv(
    output_path: str,
    log: EventLogData,
    result: AnalysisResult,
    include_evidence: bool = False,
) -> list[str]:
    """Export structured answer summary + case list (and optionally evidence) for a single exercise."""
    meta = _common_metadata(log)
    summary_rows = _question_summary_rows(result)

    _write_csv_with_metadata(
        output_path,
        meta,
        result.cases_df,
        summary_section=summary_rows,
        table_heading="DAFTAR CASE TERPILIH",
    )
    written = [output_path]

    if include_evidence and not result.evidence_df.empty:
        base, ext = os.path.splitext(output_path)
        ev_path = f"{base}_bukti{ext or '.csv'}"
        _write_csv_with_metadata(
            ev_path,
            meta,
            result.evidence_df,
            summary_section=summary_rows,
            table_heading="EVENT BUKTI",
        )
        written.append(ev_path)

    return written


def export_discovery_metrics_csv(
    output_path: str,
    log: EventLogData,
    discovery_runs: dict[str, DiscoveryModelResult] | list[DiscoveryModelResult],
) -> str:
    """Export Process Discovery & Model Quality Evaluation results (Tahap 2) to CSV."""
    items = (
        list(discovery_runs.values())
        if isinstance(discovery_runs, dict)
        else list(discovery_runs)
    )
    rows = []
    for r in items:
        param_str = (
            ", ".join(f"{k}={v}" for k, v in r.parameters.items())
            if r.parameters
            else "default"
        )
        snd_status = r.soundness.status if r.soundness else "N/A"
        snd_diag = ""
        if r.soundness:
            if r.soundness.failure_reason:
                snd_diag = r.soundness.failure_reason
            elif r.soundness.diagnostics:
                snd_diag = "; ".join(r.soundness.diagnostics)

        def _fmt_metric(mv) -> str:
            if mv is None:
                return "N/A"
            if mv.is_available and mv.value is not None:
                return f"{mv.value:.6f}"
            return f"N/A ({mv.failure_reason})" if mv.failure_reason else "N/A"

        rows.append(
            {
                "Algoritma": r.algorithm_label,
                "Fungsi PM4Py": r.pm4py_discovery_call,
                "Parameter": param_str,
                "Cakupan Data": r.subset_label,
                "Case Dievaluasi": r.evaluated_cases,
                "Event Dievaluasi": r.evaluated_events,
                "Aktivitas Unik": r.evaluated_activities,
                "Waktu Discovery (detik)": f"{r.discovery_seconds:.4f}",
                "Waktu Evaluasi (detik)": f"{r.evaluation_seconds:.4f}",
                "Jumlah Place": r.place_count,
                "Jumlah Transisi": r.transition_count,
                "Transisi Berlabel": r.visible_transition_count,
                "Transisi Silent (tau)": r.silent_transition_count,
                "Jumlah Arc": r.arc_count,
                "Initial Marking": r.initial_marking_str,
                "Final Marking": r.final_marking_str,
                "Soundness": snd_status,
                "Diagnostik Soundness": snd_diag,
                "Fitness (log_fitness)": _fmt_metric(r.fitness),
                "Precision": _fmt_metric(r.precision),
                "Generalization": _fmt_metric(r.generalization),
                "Simplicity": _fmt_metric(r.simplicity),
                "Versi PM4Py": r.pm4py_version,
                "Waktu Eksekusi": r.created_at,
            }
        )

    df = pd.DataFrame(rows)
    _write_csv_with_metadata(
        output_path,
        _common_metadata(log),
        df,
        table_heading="HASIL PROCESS DISCOVERY DAN EVALUASI KUALITAS MODEL",
    )
    return output_path


def export_batch(
    output_dir: str,
    log: EventLogData,
    results: dict[str, AnalysisResult],
    export_summary: bool = True,
    export_cases: bool = True,
    export_evidence: bool = False,
    discovery_runs: dict[str, DiscoveryModelResult] | None = None,
    export_discovery: bool = False,
) -> list[str]:
    """Export selected CSV artifacts into output_dir and return list of created paths."""
    os.makedirs(output_dir, exist_ok=True)
    written: list[str] = []

    if export_summary and results:
        written.append(export_summary_csv(output_dir, log, results))

    for code in QUESTION_ORDER:
        res = results.get(code)
        if res is None:
            continue
        slug = _safe_slug(code)
        if export_cases:
            p = os.path.join(output_dir, f"case_{slug}.csv")
            written.extend(export_single_question_csv(p, log, res, include_evidence=False))
        if export_evidence and not res.evidence_df.empty:
            p_ev = os.path.join(output_dir, f"bukti_{slug}.csv")
            _write_csv_with_metadata(
                p_ev,
                _common_metadata(log),
                res.evidence_df,
                summary_section=_question_summary_rows(res),
                table_heading="EVENT BUKTI",
            )
            written.append(p_ev)

    if export_discovery and discovery_runs:
        p_disc = os.path.join(output_dir, "evaluasi_model_discovery.csv")
        written.append(export_discovery_metrics_csv(p_disc, log, discovery_runs))

    return written
