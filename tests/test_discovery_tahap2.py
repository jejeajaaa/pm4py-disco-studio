"""Automated test suite for Tahap 2 (F08-F12): General-Purpose XES, Discovery, Petri Net, Soundness & Metrics."""

from __future__ import annotations

import os
from unittest.mock import patch

import pandas as pd
import pm4py
import pytest

from core.discovery import (
    ALGO_ALPHA,
    ALGO_INDUCTIVE,
    check_soundness_safe,
    evaluate_quality_metrics,
    run_discovery_and_evaluation,
)
from core.engine import AnalysisEngine
from core.exporter import export_discovery_metrics_csv
from core.loader import load_xes_file, prepare_log_data, remap_loaded_log
from core.models import AttributeMapping
from core.petri_vis import build_petri_layout, export_petri_image
from core.soundness_worker import parse_soundness_output
from tests.synthetic_log import write_synthetic_xes


@pytest.fixture(scope="module")
def synth_log(tmp_path_factory: pytest.TempPathFactory):
    d = tmp_path_factory.mktemp("tahap2_xes")
    p = os.path.join(str(d), "synth.xes")
    write_synthetic_xes(p)
    return load_xes_file(p)


def test_f08_custom_attribute_mapping_and_remap() -> None:
    """General-purpose XES loader supports non-standard column names via AttributeMapping."""
    raw_df = pd.DataFrame(
        {
            "patient_id": ["P1", "P1", "P2", "P2"],
            "clinical_step": ["Triage", "Lab", "Triage", "Discharge"],
            "recorded_at": [
                "2026-05-01T08:00:00Z",
                "2026-05-01T08:30:00Z",
                "2026-05-01T09:00:00Z",
                "2026-05-01T10:15:00Z",
            ],
            "org:group": ["ER", "LAB", "ER", "WARD"],
        }
    )
    mapping = AttributeMapping(
        case_id_col="patient_id",
        activity_col="clinical_step",
        timestamp_col="recorded_at",
        resource_col="org:group",
    )
    log = prepare_log_data(raw_df, "custom_hospital.xes", 0.05, mapping=mapping)
    assert log.total_cases == 2
    assert log.total_events == 4
    assert log.total_activities == 3
    assert log.total_variants == 2
    assert log.validation.has_group
    assert log.validation.group_count == 3
    assert log.validation.warnings == []  # No BPIC17-hardcoded warnings on general logs!

    remapped = remap_loaded_log(log, mapping)
    assert remapped.total_cases == 2
    assert remapped.total_activities == 3


def test_f09_subset_consistency_across_alpha_and_inductive(synth_log) -> None:
    """Case-based subset produces identical case & event counts and order for both algorithms."""
    sub_a, lbl_a, is_sub_a = synth_log.get_case_subset_df(5)
    sub_i, lbl_i, is_sub_i = synth_log.get_case_subset_df(5)
    assert is_sub_a and is_sub_i
    assert lbl_a == lbl_i
    assert sub_a["case:concept:name"].tolist() == sub_i["case:concept:name"].tolist()
    assert sub_a["concept:name"].tolist() == sub_i["concept:name"].tolist()

    res_alpha = run_discovery_and_evaluation(synth_log, ALGO_ALPHA, subset_max_cases=5, soundness_timeout_sec=10.0)
    res_ind = run_discovery_and_evaluation(
        synth_log, ALGO_INDUCTIVE, noise_threshold=0.0, subset_max_cases=5, soundness_timeout_sec=10.0
    )
    assert res_alpha.evaluated_cases == 5
    assert res_ind.evaluated_cases == 5
    assert res_alpha.evaluated_events == res_ind.evaluated_events
    assert res_alpha.discovery_seconds >= 0.0
    assert res_ind.discovery_seconds >= 0.0
    assert res_ind.soundness is not None and res_ind.soundness.status == "Sound"


def test_f10_petri_net_layout_and_svg_png_export(synth_log, tmp_path) -> None:
    """Petri net layout generates clean bipartite, collision-free SVG/PNG with embedded standard legend."""
    net, im, fm = pm4py.discover_petri_net_inductive(synth_log.df, noise_threshold=0.0)
    layout = build_petri_layout(net, im, fm, title="Test Inductive Net")
    assert len(layout.nodes) == len(net.places) + len(net.transitions)
    assert len(layout.edges) == len(net.arcs)

    # Strict bipartite parity check: Places and Transitions never occupy the same layer
    connected_nodes = [n for n in layout.nodes if not n.is_isolated]
    place_layers = {n.layer for n in connected_nodes if n.kind == "place"}
    trans_layers = {n.layer for n in connected_nodes if n.kind != "place"}
    assert place_layers.isdisjoint(trans_layers)

    # Every routed edge has at least one smooth cubic segment and valid arrowhead
    for edge in layout.edges:
        assert len(edge.segments) >= 1
        assert len(edge.arrow_pts) == 3

    # Non-overlapping bounding boxes within every column
    by_layer: dict[int, list] = {}
    for n in connected_nodes:
        by_layer.setdefault(n.layer, []).append(n)
    for col_nodes in by_layer.values():
        col_nodes.sort(key=lambda nd: nd.y)
        for a, b in zip(col_nodes, col_nodes[1:]):
            min_dist = a.height / 2.0 + b.height / 2.0
            assert (b.y - a.y) >= min_dist - 0.5

    svg_path = export_petri_image(layout, str(tmp_path / "model.svg"))
    png_path = export_petri_image(layout, str(tmp_path / "model.png"))
    assert os.path.isfile(svg_path) and os.path.getsize(svg_path) > 500
    assert os.path.isfile(png_path) and os.path.getsize(png_path) > 1000
    with open(svg_path, encoding="utf-8") as f:
        svg_txt = f.read()
    for legend_token in ("Place (State)", "Initial Marking", "Final Marking", "Transition (Aktivitas)"):
        assert legend_token in svg_txt


def test_f10_acyclic_petri_net_has_zero_false_back_edges() -> None:
    """Acyclic Petri nets (like Sepsis Alpha Miner) must produce zero bogus back-edges."""
    sepsis_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Sepsis Cases - Event Log.xes.gz")
    if not os.path.isfile(sepsis_path):
        pytest.skip("Sepsis XES tidak tersedia di direktori proyek")
    sepsis_log = load_xes_file(sepsis_path)
    net_a, im_a, fm_a = pm4py.discover_petri_net_alpha(sepsis_log.df)
    lay_a = build_petri_layout(net_a, im_a, fm_a, title="Sepsis Alpha")
    assert sum(1 for e in lay_a.edges if e.is_back_edge) == 0
    assert any(n.is_isolated and n.display_label == "Admission IC" for n in lay_a.nodes)

    net_i, im_i, fm_i = pm4py.discover_petri_net_inductive(sepsis_log.df, noise_threshold=0.0)
    lay_i = build_petri_layout(net_i, im_i, fm_i, title="Sepsis Inductive")
    assert len(lay_i.nodes) == len(net_i.places) + len(net_i.transitions)
    assert len(lay_i.edges) == len(net_i.arcs)
    # Exactly 6 redo loops in Sepsis Inductive baseline -> 12 back-arcs (2 per redo tau)
    assert sum(1 for e in lay_i.edges if e.is_back_edge) == 12
    assert sum(1 for n in lay_i.nodes if n.is_redo_loop) == 6


def test_f11_soundness_tuple_false_is_never_truthy() -> None:
    """Critical PDF technical note: (False, diagnostics) tuple must yield 'Not Sound', never True."""
    fake_tuple = (False, {"diagnostic_messages": ["Input is ok.", "Petri Net is a not a worflow net."]})
    parsed = parse_soundness_output(fake_tuple, 0.012)
    assert parsed["is_sound"] is False
    assert parsed["status"] == "Not Sound"
    assert "Petri Net is a not a worflow net." in parsed["diagnostics"]

    true_tuple = (True, {"diagnostic_messages": ["All tasks are live."]})
    parsed_ok = parse_soundness_output(true_tuple, 0.020)
    assert parsed_ok["is_sound"] is True
    assert parsed_ok["status"] == "Sound"


def test_f11_soundness_timeout_returns_na_with_reason(synth_log) -> None:
    """When Woflan exceeds timeout or errors, Soundness returns 'N/A' + reason, never 0 or True."""
    net, im, fm = pm4py.discover_petri_net_alpha(synth_log.df)
    # Force immediate timeout with tiny 0.001s limit on subprocess
    snd = check_soundness_safe(net, im, fm, timeout_sec=0.001)
    assert snd.status == "N/A"
    assert snd.is_sound is None
    assert "batas waktu" in snd.failure_reason.lower()


def test_f12_failed_metric_displays_na_never_zero(synth_log) -> None:
    """PDF Section 5: Failed metric must return N/A and cause, never substituted with 0."""
    net, im, fm = pm4py.discover_petri_net_inductive(synth_log.df, noise_threshold=0.0)
    with patch("pm4py.precision_token_based_replay", side_effect=RuntimeError("Simulasi gagal replay")):
        fit, prec, gen, simp = evaluate_quality_metrics(synth_log.df, net, im, fm)

    assert fit.is_available and fit.value is not None and fit.value > 0.9
    assert not prec.is_available
    assert prec.value is None
    assert prec.display == "N/A"
    assert "Simulasi gagal replay" in prec.failure_reason
    assert gen.is_available and gen.value is not None
    assert simp.is_available and simp.value is not None


def test_engine_and_discovery_csv_export(synth_log, tmp_path) -> None:
    """Engine stores discovery runs cleanly, clears on reset, and exports metadata CSV."""
    eng = AnalysisEngine()
    eng.set_log(synth_log)
    res = eng.run_discovery(ALGO_INDUCTIVE, noise_threshold=0.0, soundness_timeout_sec=15.0)
    assert eng.active_discovery is res
    assert res.fitness is not None and res.fitness.is_available

    csv_out = os.path.join(str(tmp_path), "eval_discovery.csv")
    export_discovery_metrics_csv(csv_out, synth_log, eng.discovery_runs)
    assert os.path.isfile(csv_out)
    with open(csv_out, encoding="utf-8-sig") as f:
        content = f.read()
    assert "Inductive Miner" in content
    assert "Versi PM4Py" in content

    eng.clear_log()
    assert eng.log is None
    assert eng.active_discovery is None
    assert len(eng.discovery_runs) == 0


def test_gui_offscreen_smoke(synth_log) -> None:
    """Headless GUI verification: MainWindow & all 6 pages instantiate and render without errors."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    overview = win.engine.set_log(synth_log)
    win._on_load_finished((synth_log, overview))
    res = win.engine.run_discovery(ALGO_ALPHA, soundness_timeout_sec=10.0)
    win._on_discovery_finished(res)
    viewer = win.page_discovery.petri_viewer
    assert not viewer.legend_bar.isHidden()
    assert viewer.btn_legend.isChecked()
    if viewer._layout_data and viewer._layout_data.nodes:
        first_nid = viewer._layout_data.nodes[0].node_id
        viewer._on_node_clicked(first_nid)
        assert viewer._selected_nid == first_nid
        assert not viewer.btn_clear_hl.isHidden()
        viewer.clear_highlight()
        assert viewer._selected_nid is None
        assert viewer.btn_clear_hl.isHidden()
    for page_idx in range(6):
        win.switch_page(page_idx)
        app.processEvents()
    # Verify error clearing removes prior log state
    win._on_load_error("Berkas korup simulasi", "detail")
    assert win.engine.log is None
    win.close()
