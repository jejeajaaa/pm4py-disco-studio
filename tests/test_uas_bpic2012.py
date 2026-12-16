"""Automated verification tests for Filtering (A.1-A.7), Sublog XES Export, Heuristics Miner & 3-Model Comparison."""

from __future__ import annotations

import os

import pandas as pd
import pytest

from core.discovery import ALGO_ALPHA, ALGO_HEURISTICS, ALGO_INDUCTIVE
from core.engine import AnalysisEngine
from core.filtering import (
    export_sublog_xes,
    filter_by_activity,
    filter_by_attribute,
    filter_by_case_activity,
    filter_by_lifecycle,
    filter_by_start_end_activities,
    filter_by_timeframe,
    filter_by_top_variants,
    query_cases_by_activity,
)
from core.loader import load_xes_file, prepare_log_data


def test_original_timezone_preserved_across_utc_boundary() -> None:
    """Case starting at 2011-11-01T00:15:00+01:00 (which is Oct 31 23:15 UTC) MUST be counted in November 2011."""
    df = pd.DataFrame(
        {
            "case:concept:name": ["C_OCT_END", "C_NOV_BOUNDARY", "C_NOV_BOUNDARY", "C_DEC_BOUNDARY"],
            "concept:name": ["A_SUBMITTED", "A_SUBMITTED", "A_APPROVED", "A_SUBMITTED"],
            "time:timestamp": [
                "2011-10-31T23:30:00+01:00",  # Oct 31 in +01:00
                "2011-11-01T00:15:00+01:00",  # Nov 1 in +01:00, but Oct 31 23:15 in UTC!
                "2011-12-01T00:20:00+01:00",  # Dec 1 in +01:00 (after Nov 2011!), Nov 30 23:20 in UTC!
                "2011-12-01T00:10:00+01:00",  # Dec 1 in +01:00, but Nov 30 23:10 in UTC!
            ],
            "lifecycle:transition": ["COMPLETE", "COMPLETE", "COMPLETE", "SCHEDULE"],
            "case:AMOUNT_REQ": ["5000", "15000", "15000", "25000"],
        }
    )
    log = prepare_log_data(df, "tz_boundary.xes", 0.01)

    res_orig = filter_by_timeframe(
        log,
        "2011-11-01 00:00:00",
        "2011-11-30 23:59:59",
        scope="case_start",
        use_original_timezone=True,
    )
    assert res_orig.case_count == 1
    assert res_orig.event_count == 2
    assert res_orig.cases_summary_df["Case ID"].tolist() == ["C_NOV_BOUNDARY"]
    assert res_orig.extra_diagnostics["after_end_case_count"] == 1
    assert res_orig.extra_diagnostics["after_end_case_ids"] == ["C_NOV_BOUNDARY"]


def test_all_seven_filters_and_xes_roundtrip_synthetic(tmp_path) -> None:
    """Verify all 7 filter types, disappeared activities, case queries, and XES sublog export."""
    df = pd.DataFrame(
        {
            "case:concept:name": ["101", "101", "101", "102", "102", "103", "103", "103"],
            "concept:name": [
                "A_SUBMITTED", "A_APPROVED", "O_ACCEPTED",
                "A_SUBMITTED", "A_DECLINED",
                "A_SUBMITTED", "A_APPROVED", "W_SchedOnly",
            ],
            "time:timestamp": [
                "2011-11-05T09:00:00+01:00", "2011-11-05T10:00:00+01:00", "2011-12-02T11:00:00+01:00",
                "2011-11-10T09:00:00+01:00", "2011-11-10T09:05:00+01:00",
                "2011-10-20T09:00:00+02:00", "2011-10-21T10:00:00+02:00", "2011-10-22T11:00:00+02:00",
            ],
            "lifecycle:transition": [
                "COMPLETE", "COMPLETE", "COMPLETE",
                "COMPLETE", "COMPLETE",
                "COMPLETE", "COMPLETE", "SCHEDULE",
            ],
            "case:AMOUNT_REQ": ["15000", "15000", "15000", "10000", "10000", "30000", "30000", "30000"],
        }
    )
    log = prepare_log_data(df, "mini.xes", 0.01)

    # 1. Activity filter A_ + export XES
    r1 = filter_by_activity(log, "prefix", "A_")
    assert r1.case_count == 3
    assert r1.event_count == 6
    assert r1.unique_activity_count == 3
    sub_xes = str(tmp_path / "sub_A.xes")
    export_sublog_xes(r1.filtered_log, sub_xes)
    reloaded = load_xes_file(sub_xes)
    assert reloaded.total_cases == 3
    assert reloaded.total_events == 6

    # 2. Lifecycle filter COMPLETE -> W_SchedOnly disappears
    r2 = filter_by_lifecycle(log, ["COMPLETE"])
    assert r2.disappeared_activities == ["W_SchedOnly"]

    # 3. Attribute filter AMOUNT_REQ in [10000, 20000]
    r3 = filter_by_attribute(log, "AMOUNT_REQ", "numeric_range", 10000, 20000)
    assert r3.case_count == 2
    q3 = query_cases_by_activity(r3, "A_APPROVED", must_contain=True)
    assert q3.matched_cases == 1
    assert abs(q3.percentage - 50.0) < 1e-6

    # 4. Case activity filter A_APPROVED -> check missing O_ACCEPTED
    r4 = filter_by_case_activity(log, ["A_APPROVED"], retain=True)
    assert r4.case_count == 2
    q4 = query_cases_by_activity(r4, "O_ACCEPTED", must_contain=False)
    assert q4.matched_cases == 1
    assert q4.case_ids == ["103"]

    # 5. Start & End activity filter on reloaded sublog
    r5 = filter_by_start_end_activities(reloaded, ["A_SUBMITTED"], ["A_DECLINED"])
    assert r5.case_count == 1

    # 7. Top-1 variant
    r7 = filter_by_top_variants(reloaded, top_k=1)
    assert r7.variant_count == 1
    assert r7.case_count == 2  # ('A_SUBMITTED', 'A_APPROVED') appears in 101 and 103


def test_heuristics_miner_and_three_algo_comparison_gui(tmp_path) -> None:
    """Verify Alpha, Heuristics, Inductive Miner comparison engine and GUI Filter + Discovery views."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from gui.main_window import MainWindow
    from tests.synthetic_log import write_synthetic_xes

    xes_p = str(tmp_path / "synth_cmp.xes")
    write_synthetic_xes(xes_p)
    log = load_xes_file(xes_p)

    eng = AnalysisEngine()
    eng.set_log(log)
    all_res = eng.run_all_discoveries(noise_threshold=0.0, soundness_timeout_sec=10.0)
    assert set(all_res.keys()) == {ALGO_ALPHA, ALGO_HEURISTICS, ALGO_INDUCTIVE}
    assert all_res[ALGO_HEURISTICS].algorithm_label == "Heuristics Miner"
    assert all_res[ALGO_HEURISTICS].place_count > 0
    assert all_res[ALGO_INDUCTIVE].soundness is not None
    assert all_res[ALGO_INDUCTIVE].soundness.status == "Sound"

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    ov = win.engine.set_log(log)
    win._on_load_finished((log, ov))

    # Exercise FilterPage
    win.switch_page(6)
    f_out = filter_by_activity(log, "prefix", "O_")
    win._on_filter_finished(f_out)
    assert win.page_filter._current_output is f_out

    # Exercise DiscoveryPage 3-model comparison view
    win.switch_page(2)
    win._on_compare_all_finished(all_res)
    assert win.page_discovery.left_stack.currentIndex() == 2
    assert win.page_discovery._cmp_qual_model.rowCount() == 5
    assert win.page_discovery._cmp_struct_model.rowCount() == 8
    win._activate_Check = win.page_discovery._activate_cached_model(ALGO_HEURISTICS)
    assert win.page_discovery.left_stack.currentIndex() == 1
    app.processEvents()
    win.close()


def test_bpic2012_exact_uas_numbers_if_present() -> None:
    """End-to-end regression check on actual BPI_Challenge_2012.xes when available on disk."""
    proj_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bpi_path = os.path.join(proj_dir, "BPI_Challenge_2012.xes")
    if not os.path.isfile(bpi_path):
        bpi_path = os.path.join(proj_dir, "BPI_Challenge_2012.xes.gz")
    if not os.path.isfile(bpi_path):
        pytest.skip("BPI_Challenge_2012.xes / .xes.gz tidak ditemukan")

    log = load_xes_file(bpi_path)
    assert (log.total_cases, log.total_events, log.total_activities, log.total_variants) == (
        13087, 262200, 24, 4366
    )

    r1 = filter_by_activity(log, "prefix", "A_")
    assert (r1.case_count, r1.event_count, r1.unique_activity_count, r1.variant_count) == (
        13087, 60849, 10, 17
    )
    assert query_cases_by_activity(r1, "A_CANCELLED", True).matched_cases == 2807

    # Also ensure clean BPIC2012_A.xes exists in project folder for quick testing
    bpic_a_out = os.path.join(proj_dir, "BPIC2012_A.xes")
    export_sublog_xes(r1.filtered_log, bpic_a_out)
    log_a = load_xes_file(bpic_a_out)
    assert (log_a.total_cases, log_a.total_events, log_a.total_activities, log_a.total_variants) == (
        13087, 60849, 10, 17
    )

    r2 = filter_by_lifecycle(log, ["COMPLETE"])
    assert (r2.case_count, r2.event_count, r2.unique_activity_count, r2.variant_count) == (
        13087, 164506, 23, 4336
    )
    assert r2.disappeared_activities == ["W_Wijzigen contractgegevens"]

    r3 = filter_by_attribute(log, "case:AMOUNT_REQ", "numeric_range", 10000, 20000)
    assert (r3.case_count, r3.event_count, r3.unique_activity_count, r3.variant_count) == (
        4370, 97740, 24, 1908
    )
    q3 = query_cases_by_activity(r3, "A_APPROVED", True)
    assert q3.matched_cases == 925

    r4 = filter_by_case_activity(log, ["A_APPROVED"], True)
    assert (r4.case_count, r4.event_count, r4.unique_activity_count, r4.variant_count) == (
        2246, 99925, 21, 2067
    )
    q4 = query_cases_by_activity(r4, "O_ACCEPTED", False)
    assert q4.matched_cases == 3
    assert q4.case_ids == ["177083", "180310", "198310"]

    r5 = filter_by_start_end_activities(log_a, ["A_SUBMITTED"], ["A_DECLINED"])
    assert (r5.case_count, r5.event_count, r5.unique_activity_count, r5.variant_count) == (
        7635, 26454, 6, 4
    )
    assert query_cases_by_activity(r5, "A_PREACCEPTED", True).matched_cases == 1916

    r6 = filter_by_timeframe(log, "2011-11-01 00:00:00", "2011-11-30 23:59:59", "case_start", True)
    assert (r6.case_count, r6.event_count, r6.unique_activity_count, r6.variant_count) == (
        2940, 54772, 24, 1037
    )
    assert r6.extra_diagnostics["after_end_case_count"] == 666

    r7 = filter_by_top_variants(log, 5)
    assert (r7.case_count, r7.event_count, r7.unique_activity_count, r7.variant_count) == (
        5941, 26897, 6, 5
    )
    assert query_cases_by_activity(r7, "A_DECLINED", True).matched_cases == 5941
