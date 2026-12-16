"""F09-F12: Fluxicon Disco-styled Process Map, 3-Algorithm Comparison Table & Quality Inspector Dock."""

from __future__ import annotations

import os

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.discovery import (
    ALGO_ALPHA,
    ALGO_HEURISTICS,
    ALGO_INDUCTIVE,
    ALL_ALGORITHMS,
    DEFAULT_SOUNDNESS_TIMEOUT_SEC,
)
from core.models import DiscoveryModelResult, EventLogData, MetricValue, format_float_id, format_int_id
from core.petri_vis import build_petri_layout
from gui.petri_viewer import PetriNetViewer
from gui.style import COLORS, MONO_FONT_FAMILY, wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table


def _make_inspector_header(title_text: str) -> QFrame:
    hdr = QFrame()
    hdr.setObjectName("inspectorSectionHdr")
    hdr.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    lay = QHBoxLayout(hdr)
    lay.setContentsMargins(14, 6, 14, 6)
    lbl = QLabel(title_text.upper())
    lbl.setProperty("role", "inspectorHeading")
    lay.addWidget(lbl)
    return hdr


class DiscoveryPage(QWidget):
    """Fluxicon Disco 'Map' View: Left Petri Net / 3-Model Comparison Canvas + Right 392px Discovery & Metrics Dock."""

    run_discovery_requested = Signal(str, float, object, float)
    run_compare_all_requested = Signal(float, object, float)
    export_metrics_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._current_result: DiscoveryModelResult | None = None
        self._algo_results: dict[str, DiscoveryModelResult] = {}
        self._selected_algo: str = ALGO_ALPHA
        self._error_detail_text: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.empty_label = QLabel(
            "Belum ada berkas event log aktif.\n"
            "Klik tombol 'Open XES' di pojok kiri atas atau buka tab Dataset untuk memuat berkas .xes / .xes.gz."
        )
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        # ---- Main Full-Bleed Studio Split: Left Map Canvas | Right Disco Inspector Dock ----
        self.content = QWidget()
        split_lay = QHBoxLayout(self.content)
        split_lay.setContentsMargins(0, 0, 0, 0)
        split_lay.setSpacing(0)
        root.addWidget(self.content)

        # ================= LEFT AREA: VIEW SWITCHER + MAP CANVAS / COMPARISON TABLE =================
        left_area = QWidget()
        left_lay = QVBoxLayout(left_area)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)

        # Slim top sub-bar on Map Canvas: switch between Petri Net Diagram and 3-Algorithm Comparison Table
        self.canvas_bar = QFrame()
        self.canvas_bar.setObjectName("discoSubHeader")
        self.canvas_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.canvas_bar.setFixedHeight(36)
        cb_lay = QHBoxLayout(self.canvas_bar)
        cb_lay.setContentsMargins(12, 0, 12, 0)
        cb_lay.setSpacing(6)

        self.btn_view_petri = QPushButton("Petri Net")
        self.btn_view_petri.setProperty("discoSeg", "left")
        self.btn_view_petri.setCheckable(True)
        self.btn_view_petri.setChecked(True)
        self.btn_view_petri.setMinimumWidth(92)
        self.btn_view_petri.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_view_petri.clicked.connect(lambda: self._switch_canvas_mode("petri"))

        self.btn_view_compare = QPushButton("Tabel Komparasi (3 Algoritma)")
        self.btn_view_compare.setProperty("discoSeg", "right")
        self.btn_view_compare.setCheckable(True)
        self.btn_view_compare.setMinimumWidth(198)
        self.btn_view_compare.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_view_compare.clicked.connect(lambda: self._switch_canvas_mode("compare"))

        view_seg = QHBoxLayout()
        view_seg.setSpacing(0)
        view_seg.addWidget(self.btn_view_petri)
        view_seg.addWidget(self.btn_view_compare)
        cb_lay.addLayout(view_seg)

        cb_lay.addSpacing(12)
        lbl_cached = QLabel("Model Tersimpan:")
        lbl_cached.setProperty("role", "muted")
        cb_lay.addWidget(lbl_cached)

        self._cached_pills: dict[str, QPushButton] = {}
        for ak, albl in (
            (ALGO_ALPHA, "Alpha Miner"),
            (ALGO_HEURISTICS, "Heuristics Miner"),
            (ALGO_INDUCTIVE, "Inductive Miner"),
        ):
            pbtn = QPushButton(albl)
            pbtn.setProperty("discoPill", "true")
            pbtn.setCheckable(True)
            pbtn.setEnabled(False)
            pbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            pbtn.clicked.connect(lambda _c=False, k=ak: self._activate_cached_model(k))
            cb_lay.addWidget(pbtn)
            self._cached_pills[ak] = pbtn

        cb_lay.addStretch()
        left_lay.addWidget(self.canvas_bar)

        # Error banner (hidden unless discovery fails)
        self.error_box = QFrame()
        self.error_box.setStyleSheet(
            f"QFrame {{ background: #FFF5F6; border-bottom: 1px solid {COLORS['danger']}; }}"
        )
        err_lay = QVBoxLayout(self.error_box)
        err_lay.setContentsMargins(16, 10, 16, 10)
        err_lay.setSpacing(6)
        self.lbl_error = QLabel("")
        self.lbl_error.setProperty("role", "error")
        self.lbl_error.setWordWrap(True)
        err_lay.addWidget(self.lbl_error)

        self.btn_err_detail = QPushButton("Lihat detail teknis")
        self.btn_err_detail.setProperty("link", "true")
        self.btn_err_detail.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_err_detail.clicked.connect(self._toggle_err_detail)
        err_lay.addWidget(self.btn_err_detail, alignment=Qt.AlignmentFlag.AlignLeft)

        self.txt_err_detail = QTextEdit()
        self.txt_err_detail.setReadOnly(True)
        self.txt_err_detail.setMaximumHeight(110)
        self.txt_err_detail.setVisible(False)
        err_lay.addWidget(self.txt_err_detail)
        self.error_box.setVisible(False)
        left_lay.addWidget(self.error_box)

        self.left_stack = QStackedWidget()

        # Page 0: Ready-to-discover studio launcher card
        idle_canvas = QFrame()
        idle_canvas.setStyleSheet("QFrame { background-color: #EDF0F6; }")
        ic_lay = QVBoxLayout(idle_canvas)
        ic_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        launch_card = QFrame()
        launch_card.setProperty("emptyCard", "true")
        launch_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        launch_card.setFixedWidth(560)
        lc_lay = QVBoxLayout(launch_card)
        lc_lay.setContentsMargins(28, 24, 28, 24)
        lc_lay.setSpacing(12)

        lc_title = QLabel("Siap Menjalankan Process Discovery & Evaluasi Kualitas")
        lc_title.setProperty("role", "pageTitle")
        lc_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_idle_log = QLabel("")
        self.lbl_idle_log.setProperty("role", "muted")
        self.lbl_idle_log.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_idle_log.setWordWrap(True)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        self.btn_quick_alpha = QPushButton("▶ Alpha Miner")
        self.btn_quick_alpha.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_alpha.clicked.connect(self._quick_run_alpha)

        self.btn_quick_heur = QPushButton("▶ Heuristics Miner")
        self.btn_quick_heur.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_heur.clicked.connect(self._quick_run_heuristics)

        self.btn_quick_ind = QPushButton("▶ Inductive Miner")
        self.btn_quick_ind.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_ind.clicked.connect(self._quick_run_inductive)

        quick_row.addWidget(self.btn_quick_alpha)
        quick_row.addWidget(self.btn_quick_heur)
        quick_row.addWidget(self.btn_quick_ind)

        self.btn_quick_all = QPushButton("⚡ Jalankan && Bandingkan Ketiga Algoritma Sekaligus")
        self.btn_quick_all.setProperty("discoAccent", "true")
        self.btn_quick_all.setMinimumHeight(34)
        self.btn_quick_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_all.clicked.connect(self._emit_compare_all)

        lc_lay.addWidget(lc_title)
        lc_lay.addWidget(self.lbl_idle_log)
        lc_lay.addSpacing(4)
        lc_lay.addLayout(quick_row)
        lc_lay.addWidget(self.btn_quick_all)
        ic_lay.addWidget(launch_card)
        self.left_stack.addWidget(idle_canvas)  # index 0

        # Page 1: Interactive PetriNetViewer
        self.petri_viewer = PetriNetViewer(self)
        self.left_stack.addWidget(self.petri_viewer)  # index 1

        # Page 2: Side-by-side 3-Algorithm Comparison Table (Quality Evaluation + Structural Metrics)
        cmp_scroll = QScrollArea()
        cmp_scroll.setWidgetResizable(True)
        cmp_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cmp_scroll.setFrameShape(QFrame.Shape.NoFrame)
        cmp_page = QWidget()
        cmp_page.setProperty("surface", "true")
        cmp_page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cmp_lay = QVBoxLayout(cmp_page)
        cmp_lay.setContentsMargins(20, 16, 20, 20)
        cmp_lay.setSpacing(14)

        cmp_hdr_row = QHBoxLayout()
        cmp_title = QLabel("Tabel Perbandingan Evaluasi Kualitas & Struktur Petri Net")
        cmp_title.setProperty("role", "pageTitle")
        cmp_hdr_row.addWidget(cmp_title)
        cmp_hdr_row.addStretch()
        self.btn_cmp_run_all = QPushButton("⚡ Jalankan Ketiga Algoritma")
        self.btn_cmp_run_all.setProperty("primary", "true")
        self.btn_cmp_run_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cmp_run_all.clicked.connect(self._emit_compare_all)
        cmp_hdr_row.addWidget(self.btn_cmp_run_all)
        cmp_lay.addLayout(cmp_hdr_row)

        self.lbl_cmp_subtitle = QLabel("Menampilkan hasil evaluasi konsisten dengan metode bawaan PM4Py.")
        self.lbl_cmp_subtitle.setProperty("role", "pageDesc")
        self.lbl_cmp_subtitle.setWordWrap(True)
        cmp_lay.addWidget(self.lbl_cmp_subtitle)

        # Card A: Quality Evaluation Table (Exact Format: Parameter | Alpha Miner | Heuristics Miner | Inductive Miner)
        qual_card = QFrame()
        qual_card.setProperty("tableCard", "true")
        qual_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        qc_lay = QVBoxLayout(qual_card)
        qc_lay.setContentsMargins(0, 0, 0, 0)
        qc_lay.setSpacing(0)
        qc_lay.addWidget(_make_inspector_header("Evaluasi Kualitas Model (Soundness & 4 Dimensi PM4Py)"))
        self._cmp_qual_model = DataFrameTableModel(parent=self, float_decimals=4)
        self.tbl_cmp_qual = QTableView()
        self.tbl_cmp_qual.setModel(self._cmp_qual_model)
        self.tbl_cmp_qual.setMinimumHeight(188)
        self.tbl_cmp_qual.setMaximumHeight(215)
        self.tbl_cmp_qual.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        qc_lay.addWidget(self.tbl_cmp_qual)
        cmp_lay.addWidget(qual_card)

        # Card B: Structural Comparison Table (Place, Visible Transition, Silent Transition, Arc, Markings)
        struct_card = QFrame()
        struct_card.setProperty("tableCard", "true")
        struct_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sc2_lay = QVBoxLayout(struct_card)
        sc2_lay.setContentsMargins(0, 0, 0, 0)
        sc2_lay.setSpacing(0)
        sc2_lay.addWidget(_make_inspector_header("Perbandingan Struktur Petri Net & Marking"))
        self._cmp_struct_model = DataFrameTableModel(parent=self)
        self.tbl_cmp_struct = QTableView()
        self.tbl_cmp_struct.setModel(self._cmp_struct_model)
        self.tbl_cmp_struct.setMinimumHeight(255)
        self.tbl_cmp_struct.setMaximumHeight(280)
        self.tbl_cmp_struct.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        sc2_lay.addWidget(self.tbl_cmp_struct)
        cmp_lay.addWidget(struct_card)

        # Card C: Detailed Soundness & Comparative Summary Notes
        self.lbl_cmp_notes = QLabel(
            "Jalankan ketiga algoritma untuk melihat rincian status soundness dan perbandingan kualitas secara berdampingan."
        )
        self.lbl_cmp_notes.setProperty("role", "notesBox")
        self.lbl_cmp_notes.setWordWrap(True)
        self.lbl_cmp_notes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cmp_lay.addWidget(self.lbl_cmp_notes)
        cmp_lay.addStretch()

        cmp_scroll.setWidget(cmp_page)
        self.left_stack.addWidget(cmp_scroll)  # index 2

        left_lay.addWidget(self.left_stack, stretch=1)
        split_lay.addWidget(left_area, stretch=1)

        # ================= RIGHT AREA: FLUXICON DISCO INSPECTOR DOCK =================
        dock = QFrame()
        dock.setObjectName("discoInspector")
        dock.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        dock.setFixedWidth(416)
        dock_outer = QVBoxLayout(dock)
        dock_outer.setContentsMargins(0, 0, 0, 0)
        dock_outer.setSpacing(0)

        dock_scroll = QScrollArea()
        dock_scroll.setWidgetResizable(True)
        dock_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        dock_scroll.setFrameShape(QFrame.Shape.NoFrame)

        dock_body = QWidget()
        dock_body.setObjectName("discoDockBody")
        dock_body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        dock_body.setStyleSheet("QWidget#discoDockBody { background-color: #E2E2E2; }")
        d_lay = QVBoxLayout(dock_body)
        d_lay.setContentsMargins(0, 0, 0, 12)
        d_lay.setSpacing(0)

        # ---- SECTION 1: DISCOVERY CONTROLS ----
        d_lay.addWidget(_make_inspector_header("Process Discovery · PM4Py (F09)"))
        sec1 = QWidget()
        s1_lay = QVBoxLayout(sec1)
        s1_lay.setContentsMargins(14, 12, 14, 12)
        s1_lay.setSpacing(10)

        seg_track = QFrame()
        seg_track.setObjectName("segTrack")
        seg_track.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        seg_lay = QHBoxLayout(seg_track)
        seg_lay.setContentsMargins(2, 2, 2, 2)
        seg_lay.setSpacing(2)

        self.btn_alpha = QPushButton("Alpha")
        self.btn_alpha.setProperty("segment", "left")
        self.btn_alpha.setCheckable(True)
        self.btn_alpha.setChecked(True)
        self.btn_alpha.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_alpha.clicked.connect(lambda: self._select_algo(ALGO_ALPHA))

        self.btn_heuristics = QPushButton("Heuristics")
        self.btn_heuristics.setProperty("segment", "middle")
        self.btn_heuristics.setCheckable(True)
        self.btn_heuristics.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_heuristics.clicked.connect(lambda: self._select_algo(ALGO_HEURISTICS))

        self.btn_inductive = QPushButton("Inductive")
        self.btn_inductive.setProperty("segment", "right")
        self.btn_inductive.setCheckable(True)
        self.btn_inductive.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inductive.clicked.connect(lambda: self._select_algo(ALGO_INDUCTIVE))

        seg_lay.addWidget(self.btn_alpha)
        seg_lay.addWidget(self.btn_heuristics)
        seg_lay.addWidget(self.btn_inductive)
        s1_lay.addWidget(seg_track)

        # Disco-style Noise Threshold Slider + Spinbox
        noise_box = QFrame()
        noise_box.setProperty("card", "true")
        noise_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        nb_lay = QVBoxLayout(noise_box)
        nb_lay.setContentsMargins(10, 8, 10, 8)
        nb_lay.setSpacing(5)

        nt_top = QHBoxLayout()
        self.lbl_noise = QLabel("Noise Threshold (Inductive)")
        self.lbl_noise.setProperty("role", "muted")
        self.spn_noise = QDoubleSpinBox()
        self.spn_noise.setRange(0.0, 1.0)
        self.spn_noise.setSingleStep(0.05)
        self.spn_noise.setDecimals(2)
        self.spn_noise.setValue(0.00)
        self.spn_noise.setFixedWidth(74)
        self.spn_noise.valueChanged.connect(self._on_spin_noise_changed)
        nt_top.addWidget(self.lbl_noise, stretch=1)
        nt_top.addWidget(self.spn_noise)
        nb_lay.addLayout(nt_top)

        self.sld_noise = QSlider(Qt.Orientation.Horizontal)
        self.sld_noise.setRange(0, 100)
        self.sld_noise.setValue(0)
        self.sld_noise.valueChanged.connect(self._on_slider_noise_changed)
        nb_lay.addWidget(self.sld_noise)
        s1_lay.addWidget(noise_box)

        # Scope & Woflan timeout grid
        cfg_grid = QGridLayout()
        cfg_grid.setHorizontalSpacing(8)
        cfg_grid.setVerticalSpacing(6)

        lbl_sc = QLabel("Cakupan Data:")
        lbl_sc.setProperty("role", "muted")
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem("Seluruh Log (Default PM4Py)", "FULL")
        self.cmb_scope.addItem("Subset Case Identik", "SUBSET")
        self.cmb_scope.currentIndexChanged.connect(self._on_scope_changed)

        self.lbl_sub_n = QLabel("Jumlah Subset:")
        self.lbl_sub_n.setProperty("role", "muted")
        self.spn_subset_cases = QSpinBox()
        self.spn_subset_cases.setRange(5, 100000)
        self.spn_subset_cases.setValue(10)
        self.spn_subset_cases.setSuffix(" case")
        self.lbl_sub_n.setVisible(False)
        self.spn_subset_cases.setVisible(False)

        lbl_to = QLabel("Batas Woflan:")
        lbl_to.setProperty("role", "muted")
        self.spn_timeout = QSpinBox()
        self.spn_timeout.setRange(5, 180)
        self.spn_timeout.setValue(int(DEFAULT_SOUNDNESS_TIMEOUT_SEC))
        self.spn_timeout.setSuffix(" detik")

        cfg_grid.addWidget(lbl_sc, 0, 0)
        cfg_grid.addWidget(self.cmb_scope, 0, 1)
        cfg_grid.addWidget(self.lbl_sub_n, 1, 0)
        cfg_grid.addWidget(self.spn_subset_cases, 1, 1)
        cfg_grid.addWidget(lbl_to, 2, 0)
        cfg_grid.addWidget(self.spn_timeout, 2, 1)
        cfg_grid.setColumnStretch(1, 1)
        s1_lay.addLayout(cfg_grid)

        self.btn_run = QPushButton("▶  Jalankan Discovery && Evaluasi")
        self.btn_run.setProperty("discoAccent", "true")
        self.btn_run.setMinimumHeight(34)
        self.btn_run.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run.clicked.connect(self._emit_run)
        s1_lay.addWidget(self.btn_run)

        self.btn_run_all_algos = QPushButton("⚡ Bandingkan Ketiga Algoritma")
        self.btn_run_all_algos.setMinimumHeight(32)
        self.btn_run_all_algos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_all_algos.clicked.connect(self._emit_compare_all)
        s1_lay.addWidget(self.btn_run_all_algos)

        self.lbl_mode_badge = QLabel("")
        self.lbl_mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_mode_badge.setVisible(False)
        s1_lay.addWidget(self.lbl_mode_badge)
        d_lay.addWidget(sec1)

        # ---- SECTION 2: SOUNDNESS (F11) ----
        d_lay.addWidget(_make_inspector_header("Correctness · Soundness (F11)"))
        sec2 = QWidget()
        s2_lay = QVBoxLayout(sec2)
        s2_lay.setContentsMargins(14, 10, 14, 10)
        s2_lay.setSpacing(6)

        snd_card = QFrame()
        snd_card.setProperty("card", "true")
        snd_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sc_lay = QVBoxLayout(snd_card)
        sc_lay.setContentsMargins(12, 10, 12, 10)
        sc_lay.setSpacing(5)

        snd_top = QHBoxLayout()
        snd_lbl = QLabel("Status Woflan")
        snd_lbl.setProperty("role", "sectionTitle")
        self.lbl_snd_badge = QLabel("Belum dievaluasi")
        self.lbl_snd_badge.setProperty("role", "countPill")
        snd_top.addWidget(snd_lbl)
        snd_top.addStretch()
        snd_top.addWidget(self.lbl_snd_badge)
        sc_lay.addLayout(snd_top)

        self.lbl_snd_sub = QLabel("pm4py.check_soundness(net, im, fm)")
        self.lbl_snd_sub.setProperty("role", "muted")
        self.lbl_snd_sub.setWordWrap(True)
        sc_lay.addWidget(self.lbl_snd_sub)
        s2_lay.addWidget(snd_card)
        d_lay.addWidget(sec2)

        # ---- SECTION 3: 4 QUALITY DIMENSIONS GAUGES (F12) ----
        d_lay.addWidget(_make_inspector_header("Kualitas Model · 4 Dimensi (F12)"))
        sec3 = QWidget()
        s3_lay = QVBoxLayout(sec3)
        s3_lay.setContentsMargins(14, 10, 14, 10)
        s3_lay.setSpacing(8)

        self._metric_widgets: dict[str, tuple[QLabel, QProgressBar, QLabel]] = {}
        for m_key, m_title, gauge_color in (
            ("fitness", "Fitness (log_fitness)", "blue"),
            ("precision", "Precision", "orange"),
            ("generalization", "Generalization", "blue"),
            ("simplicity", "Simplicity", "orange"),
        ):
            m_card = QFrame()
            m_card.setProperty("card", "true")
            m_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            mc_lay = QVBoxLayout(m_card)
            mc_lay.setContentsMargins(11, 8, 11, 8)
            mc_lay.setSpacing(4)

            top_r = QHBoxLayout()
            tl = QLabel(m_title)
            tl.setProperty("role", "sectionTitle")
            vl = QLabel("—")
            vl.setStyleSheet("font-size: 16px; font-weight: 700;")
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            top_r.addWidget(tl)
            top_r.addStretch()
            top_r.addWidget(vl)
            mc_lay.addLayout(top_r)

            bar_g = QProgressBar()
            bar_g.setRange(0, 1000)
            bar_g.setValue(0)
            bar_g.setTextVisible(False)
            if gauge_color == "orange":
                bar_g.setProperty("metricGauge", "orange")
            mc_lay.addWidget(bar_g)

            sl = QLabel("Menunggu eksekusi…")
            sl.setProperty("role", "metaMuted")
            sl.setWordWrap(True)
            mc_lay.addWidget(sl)

            s3_lay.addWidget(m_card)
            self._metric_widgets[m_key] = (vl, bar_g, sl)

        d_lay.addWidget(sec3)

        # ---- SECTION 4: INTERPRETATION & EXECUTION PROTOCOL ----
        d_lay.addWidget(_make_inspector_header("Interpretasi & Protokol Eksekusi"))
        sec4 = QWidget()
        s4_lay = QVBoxLayout(sec4)
        s4_lay.setContentsMargins(14, 10, 14, 10)
        s4_lay.setSpacing(8)

        sub_seg = QFrame()
        sub_seg.setObjectName("segTrack")
        sub_seg.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ss_lay = QHBoxLayout(sub_seg)
        ss_lay.setContentsMargins(2, 2, 2, 2)
        ss_lay.setSpacing(2)

        self.btn_tab_interp = QPushButton("Interpretasi")
        self.btn_tab_interp.setProperty("segment", "left")
        self.btn_tab_interp.setCheckable(True)
        self.btn_tab_interp.setChecked(True)
        self.btn_tab_interp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_interp.clicked.connect(lambda: self._switch_detail_tab(0))

        self.btn_tab_proto = QPushButton("Protokol && Struktur")
        self.btn_tab_proto.setProperty("segment", "right")
        self.btn_tab_proto.setCheckable(True)
        self.btn_tab_proto.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tab_proto.clicked.connect(lambda: self._switch_detail_tab(1))

        ss_lay.addWidget(self.btn_tab_interp)
        ss_lay.addWidget(self.btn_tab_proto)
        s4_lay.addWidget(sub_seg)

        self.detail_stack = QStackedWidget()

        self.lbl_interp = QLabel("Jalankan algoritma untuk melihat interpretasi otomatis kelima dimensi evaluasi.")
        self.lbl_interp.setProperty("role", "notesBox")
        self.lbl_interp.setWordWrap(True)
        self.lbl_interp.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.lbl_interp.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail_stack.addWidget(self.lbl_interp)

        proto_box = QFrame()
        proto_box.setProperty("card", "true")
        proto_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        pb_lay = QVBoxLayout(proto_box)
        pb_lay.setContentsMargins(10, 10, 10, 10)
        pb_lay.setSpacing(6)

        meta_grid = QGridLayout()
        meta_grid.setHorizontalSpacing(10)
        meta_grid.setVerticalSpacing(4)
        self._exec_labels: dict[str, QLabel] = {}
        for r_idx, (k, cap) in enumerate(
            [
                ("algo", "Fungsi"),
                ("params", "Parameter"),
                ("structure", "Struktur Net"),
                ("markings", "Marking"),
                ("scope", "Evaluasi"),
                ("mapping", "Atribut"),
                ("disc_time", "T. Discovery"),
                ("eval_time", "T. Evaluasi"),
                ("pm4py_ver", "PM4Py"),
            ]
        ):
            kl = QLabel(cap)
            kl.setProperty("role", "muted")
            vl = QLabel("—")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            meta_grid.addWidget(kl, r_idx, 0, Qt.AlignmentFlag.AlignTop)
            meta_grid.addWidget(vl, r_idx, 1)
            self._exec_labels[k] = vl
        meta_grid.setColumnStretch(1, 1)
        pb_lay.addLayout(meta_grid)

        self.lbl_diag_box = QLabel("")
        self.lbl_diag_box.setProperty("role", "notesBox")
        self.lbl_diag_box.setWordWrap(True)
        self.lbl_diag_box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pb_lay.addWidget(self.lbl_diag_box)
        self.detail_stack.addWidget(proto_box)

        s4_lay.addWidget(self.detail_stack)

        self.btn_export_csv = QPushButton("Ekspor Hasil Evaluasi (CSV)")
        self.btn_export_csv.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_csv.setEnabled(False)
        self.btn_export_csv.clicked.connect(self._prompt_export_csv)
        s4_lay.addWidget(self.btn_export_csv)

        d_lay.addWidget(sec4)
        d_lay.addStretch()

        dock_scroll.setWidget(dock_body)
        dock_outer.addWidget(dock_scroll)
        split_lay.addWidget(dock)

        self._update_algo_controls()
        self._refresh_comparison_tables()
        self.content.setVisible(False)

    # ==================== VIEW & CONTROL HANDLERS ====================

    def _switch_canvas_mode(self, mode: str) -> None:
        is_compare = mode == "compare"
        self.btn_view_petri.setChecked(not is_compare)
        self.btn_view_compare.setChecked(is_compare)
        if is_compare:
            self._refresh_comparison_tables()
            self.left_stack.setCurrentIndex(2)
        else:
            self.left_stack.setCurrentIndex(1 if self._current_result is not None else 0)

    def _activate_cached_model(self, algo_key: str) -> None:
        self._select_algo(algo_key)
        cached = self._algo_results.get(algo_key)
        if cached is not None:
            self._render_single_result(cached, switch_to_petri=True)

    def _switch_detail_tab(self, idx: int) -> None:
        self.detail_stack.setCurrentIndex(idx)
        self.btn_tab_interp.setChecked(idx == 0)
        self.btn_tab_proto.setChecked(idx == 1)

    def _select_algo(self, algo_key: str) -> None:
        self._selected_algo = algo_key
        self.btn_alpha.setChecked(algo_key == ALGO_ALPHA)
        self.btn_heuristics.setChecked(algo_key == ALGO_HEURISTICS)
        self.btn_inductive.setChecked(algo_key == ALGO_INDUCTIVE)
        self._update_algo_controls()
        # If this algorithm was already discovered on the current log, preview it immediately
        if algo_key in self._algo_results and self.left_stack.currentIndex() == 1:
            self._render_single_result(self._algo_results[algo_key], switch_to_petri=False)

    def _update_algo_controls(self) -> None:
        is_ind = self._selected_algo == ALGO_INDUCTIVE
        self.lbl_noise.setEnabled(is_ind)
        self.spn_noise.setEnabled(is_ind)
        self.sld_noise.setEnabled(is_ind)

    def _on_slider_noise_changed(self, val: int) -> None:
        self.spn_noise.blockSignals(True)
        self.spn_noise.setValue(val / 100.0)
        self.spn_noise.blockSignals(False)

    def _on_spin_noise_changed(self, val: float) -> None:
        self.sld_noise.blockSignals(True)
        self.sld_noise.setValue(int(round(val * 100)))
        self.sld_noise.blockSignals(False)

    def _on_scope_changed(self) -> None:
        is_sub = self.cmb_scope.currentData() == "SUBSET"
        self.lbl_sub_n.setVisible(is_sub)
        self.spn_subset_cases.setVisible(is_sub)

    def _quick_run_alpha(self) -> None:
        self._select_algo(ALGO_ALPHA)
        self._emit_run()

    def _quick_run_heuristics(self) -> None:
        self._select_algo(ALGO_HEURISTICS)
        self._emit_run()

    def _quick_run_inductive(self) -> None:
        self._select_algo(ALGO_INDUCTIVE)
        self.spn_noise.setValue(0.00)
        self._emit_run()

    def set_busy(self, busy: bool) -> None:
        has_log = self._log is not None
        self.btn_run.setEnabled((not busy) and has_log)
        self.btn_run_all_algos.setEnabled((not busy) and has_log)
        self.btn_cmp_run_all.setEnabled((not busy) and has_log)
        self.btn_quick_alpha.setEnabled((not busy) and has_log)
        self.btn_quick_heur.setEnabled((not busy) and has_log)
        self.btn_quick_ind.setEnabled((not busy) and has_log)
        self.btn_quick_all.setEnabled((not busy) and has_log)
        self.btn_alpha.setEnabled(not busy)
        self.btn_heuristics.setEnabled(not busy)
        self.btn_inductive.setEnabled(not busy)
        for ak, pb in self._cached_pills.items():
            pb.setEnabled((not busy) and (ak in self._algo_results))
        is_ind = self._selected_algo == ALGO_INDUCTIVE
        self.spn_noise.setEnabled((not busy) and is_ind)
        self.sld_noise.setEnabled((not busy) and is_ind)
        self.cmb_scope.setEnabled(not busy)
        self.spn_subset_cases.setEnabled(not busy)
        self.spn_timeout.setEnabled(not busy)

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self._current_result = None
        self._algo_results.clear()
        self.clear_error()
        self.spn_subset_cases.setMaximum(max(5, log.total_cases))
        if log.total_cases < 10:
            self.spn_subset_cases.setValue(max(1, log.total_cases))
        self.lbl_idle_log.setText(
            f"Log aktif: {log.file_name} ({format_int_id(log.total_cases)} case · "
            f"{format_int_id(log.total_events)} event · {format_int_id(log.total_activities)} aktivitas).\n"
            f"Pilih salah satu algoritma atau jalankan ketiganya sekaligus (Alpha, Heuristics, Inductive)."
        )
        self.clear_active_result()
        self._refresh_comparison_tables()
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)
        self.set_busy(False)

    def clear_log(self) -> None:
        self._log = None
        self._algo_results.clear()
        self.clear_active_result()
        self.clear_error()
        self._refresh_comparison_tables()
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def clear_active_result(self) -> None:
        """Reset displayed Petri net & metrics so stale results never remain on screen."""
        self._current_result = None
        self.petri_viewer.clear_diagram()
        self.btn_view_petri.setChecked(True)
        self.btn_view_compare.setChecked(False)
        self.left_stack.setCurrentIndex(0)
        self.lbl_mode_badge.setVisible(False)
        self.lbl_snd_badge.setText("Belum dievaluasi")
        self._set_badge_role(self.lbl_snd_badge, "countPill")
        self.lbl_snd_sub.setText("pm4py.check_soundness(net, im, fm)")
        for ak, pb in self._cached_pills.items():
            pb.setChecked(False)
            pb.setEnabled(ak in self._algo_results)
        for _k, (vl, bar_g, sl) in self._metric_widgets.items():
            vl.setText("—")
            vl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLORS['text_muted']};")
            bar_g.setValue(0)
            sl.setText("Menunggu eksekusi…")

    def show_error(self, message: str, detail: str = "") -> None:
        self.clear_active_result()
        self.lbl_error.setText(f"Gagal menjalankan Process Discovery / Evaluasi: {message}")
        self._error_detail_text = detail.strip()
        self.txt_err_detail.setPlainText(self._error_detail_text)
        self.txt_err_detail.setVisible(False)
        self.btn_err_detail.setVisible(bool(self._error_detail_text))
        self.btn_err_detail.setText("Lihat detail teknis")
        self.error_box.setVisible(True)

    def clear_error(self) -> None:
        self.error_box.setVisible(False)

    def _toggle_err_detail(self) -> None:
        vis = not self.txt_err_detail.isVisible()
        self.txt_err_detail.setVisible(vis)
        self.btn_err_detail.setText("Sembunyikan detail teknis" if vis else "Lihat detail teknis")

    def _current_scope_args(self) -> tuple[float, int | None, float]:
        is_sub = self.cmb_scope.currentData() == "SUBSET"
        subset_n = int(self.spn_subset_cases.value()) if is_sub else None
        noise = float(self.spn_noise.value())
        snd_to = float(self.spn_timeout.value())
        return noise, subset_n, snd_to

    def _emit_run(self) -> None:
        if self._log is None:
            return
        self.clear_error()
        noise, subset_n, snd_to = self._current_scope_args()
        self.run_discovery_requested.emit(self._selected_algo, noise, subset_n, snd_to)

    def _emit_compare_all(self) -> None:
        if self._log is None:
            return
        self.clear_error()
        noise, subset_n, snd_to = self._current_scope_args()
        self.run_compare_all_requested.emit(noise, subset_n, snd_to)

    def _set_badge_role(self, lbl: QLabel, role: str) -> None:
        lbl.setProperty("role", role)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def set_discovery_result(self, res: DiscoveryModelResult, has_any_runs: bool = True) -> None:
        """Store discovered model, update comparison tables, and render its Petri net & inspector."""
        self._algo_results[res.algorithm_key] = res
        self.btn_export_csv.setEnabled(has_any_runs)
        self._refresh_comparison_tables()
        self._render_single_result(res, switch_to_petri=True)

    def set_compare_all_results(
        self, results: dict[str, DiscoveryModelResult], has_any_runs: bool = True
    ) -> None:
        """Store all 3 discovered models, render active inspector, and switch directly to Comparison Table."""
        self._algo_results.update(results)
        self.btn_export_csv.setEnabled(has_any_runs)
        preferred = results.get(ALGO_INDUCTIVE) or next(iter(results.values()), None)
        if preferred is not None:
            self._select_algo(preferred.algorithm_key)
            self._render_single_result(preferred, switch_to_petri=False)
        self._refresh_comparison_tables()
        self._switch_canvas_mode("compare")

    def _render_single_result(self, res: DiscoveryModelResult, switch_to_petri: bool = True) -> None:
        self._current_result = res
        self.clear_error()
        for ak, pb in self._cached_pills.items():
            pb.setEnabled(ak in self._algo_results)
            pb.setChecked(ak == res.algorithm_key)

        if switch_to_petri:
            self.btn_view_petri.setChecked(True)
            self.btn_view_compare.setChecked(False)
            self.left_stack.setCurrentIndex(1)

        if res.is_subset:
            self.lbl_mode_badge.setText(f"Mode: Subset Berbasis Case ({format_int_id(res.evaluated_cases)} case)")
            self._set_badge_role(self.lbl_mode_badge, "subsetBadge")
            self.lbl_mode_badge.setVisible(True)
        elif not res.is_baseline:
            self.lbl_mode_badge.setText("Mode: Eksplorasi Parameter")
            self._set_badge_role(self.lbl_mode_badge, "explorationBadge")
            self.lbl_mode_badge.setVisible(True)
        else:
            self.lbl_mode_badge.setText("Parameter Default PM4Py (Seluruh Log)")
            self._set_badge_role(self.lbl_mode_badge, "countPill")
            self.lbl_mode_badge.setVisible(True)

        # 1. Build & render textbook Petri net
        param_str = (
            ", ".join(f"{k}={v}" for k, v in res.parameters.items())
            if res.parameters
            else "default PM4Py"
        )
        diag_title = (
            f"{res.algorithm_label} ({param_str}) — {res.file_name} "
            f"[{format_int_id(res.evaluated_cases)} case, {format_int_id(res.evaluated_events)} event]"
        )
        mark_summary = (
            f"Initial Marking: {res.initial_marking_str}   ·   "
            f"Final Marking: {res.final_marking_str}"
        )
        layout = build_petri_layout(
            res.net,
            res.initial_marking,
            res.final_marking,
            title=diag_title,
            subtitle=mark_summary,
            activity_frequencies=res.activity_frequencies,
        )
        base_log = os.path.splitext(res.file_name)[0].replace(" ", "_").lower()
        slug = f"petri_{res.algorithm_key}_{base_log}"
        if res.is_subset:
            slug += f"_subset{res.evaluated_cases}"
        self.petri_viewer.lbl_heading.setText(f"Petri Net — {res.algorithm_label}")
        self.petri_viewer.set_petri_layout(layout, marking_summary=mark_summary, default_slug=slug)

        # 2. Soundness Card
        snd = res.soundness
        if snd is None:
            self.lbl_snd_badge.setText("N/A")
            self._set_badge_role(self.lbl_snd_badge, "statusNA")
            self.lbl_snd_sub.setText("Belum dievaluasi")
            diag_text = "Pemeriksaan soundness tidak dijalankan."
        else:
            self.lbl_snd_badge.setText(snd.status)
            if snd.status == "Sound":
                self._set_badge_role(self.lbl_snd_badge, "statusSound")
                self.lbl_snd_sub.setText(
                    f"Workflow net valid & bebas deadlock ({format_float_id(snd.elapsed_seconds, 2)} dtk)"
                )
            elif snd.status == "Not Sound":
                self._set_badge_role(self.lbl_snd_badge, "statusNotSound")
                short_reason = snd.diagnostics[-1] if snd.diagnostics else "Tidak memenuhi syarat soundness"
                self.lbl_snd_sub.setText(f"{short_reason} ({format_float_id(snd.elapsed_seconds, 2)} dtk)")
            else:
                self._set_badge_role(self.lbl_snd_badge, "statusNA")
                self.lbl_snd_sub.setText(snd.failure_reason or "Gagal dihitung")

            diag_parts = [f"pm4py.check_soundness → {snd.status}"]
            if snd.diagnostics:
                diag_parts.append("Diagnostik: " + " | ".join(snd.diagnostics))
            for ek, ev in snd.extra_info.items():
                diag_parts.append(f"{ek}: {ev}")
            if snd.failure_reason:
                diag_parts.append(f"Catatan N/A: {snd.failure_reason}")
            diag_text = "\n".join(diag_parts)

        self.lbl_diag_box.setText(diag_text)

        # 3. Four Quality Dimension Gauges
        metric_objs: dict[str, MetricValue | None] = {
            "fitness": res.fitness,
            "precision": res.precision,
            "generalization": res.generalization,
            "simplicity": res.simplicity,
        }
        for m_key, (vl, bar_g, sl) in self._metric_widgets.items():
            mv = metric_objs.get(m_key)
            if mv is None:
                vl.setText("N/A")
                vl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLORS['warning']};")
                bar_g.setValue(0)
                sl.setText("Tidak tersedia")
                continue

            vl.setText(mv.display)
            if mv.is_available and mv.value is not None:
                vl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLORS['text_primary']};")
                bar_g.setValue(max(0, min(1000, int(round(mv.value * 1000)))))
                if m_key == "fitness" and "percentage_of_fitting_traces" in mv.details:
                    pct_fit = mv.details["percentage_of_fitting_traces"]
                    avg_fit = mv.details.get("average_trace_fitness", mv.value)
                    sl.setText(
                        f"avg trace {format_float_id(avg_fit, 4)} · trace fit {format_float_id(pct_fit, 1)}% "
                        f"({format_float_id(mv.elapsed_seconds, 2)} dtk)"
                    )
                else:
                    sl.setText(
                        f"{mv.pm4py_call.split('(')[0]} ({format_float_id(mv.elapsed_seconds, 2)} dtk)"
                    )
            else:
                vl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLORS['warning']};")
                bar_g.setValue(0)
                sl.setText(f"N/A — {mv.failure_reason}")

        # 4. Protocol & Interpretation
        mono = f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace;font-size:11.5px;"
        self._exec_labels["algo"].setText(f"<span style='{mono}'>{res.pm4py_discovery_call}</span>")
        self._exec_labels["params"].setText(param_str)
        self._exec_labels["structure"].setText(
            f"{res.place_count} place · {res.visible_transition_count} visible · "
            f"{res.silent_transition_count} silent τ · {res.arc_count} arc"
        )
        self._exec_labels["markings"].setText(
            f"IM={res.initial_marking_str}, FM={res.final_marking_str}"
        )
        self._exec_labels["scope"].setText(
            f"{format_int_id(res.evaluated_cases)} case · {format_int_id(res.evaluated_events)} event · "
            f"{format_int_id(res.evaluated_activities)} akt."
        )
        self._exec_labels["mapping"].setText(
            f"{res.case_id_key}, {res.activity_key}, {res.timestamp_key}"
        )
        self._exec_labels["disc_time"].setText(f"{format_float_id(res.discovery_seconds, 4)} detik")
        self._exec_labels["eval_time"].setText(f"{format_float_id(res.evaluation_seconds, 2)} detik")
        self._exec_labels["pm4py_ver"].setText(res.pm4py_version)
        self.lbl_interp.setText(res.interpretation_text)

    # ==================== SIDE-BY-SIDE 3-ALGORITHM COMPARISON TABLES ====================

    def _refresh_comparison_tables(self) -> None:
        cols = [
            (ALGO_ALPHA, "Alpha Miner"),
            (ALGO_HEURISTICS, "Heuristics Miner"),
            (ALGO_INDUCTIVE, "Inductive Miner"),
        ]

        def _fmt_snd(r: DiscoveryModelResult | None) -> str:
            if r is None or r.soundness is None:
                return "— (Belum dijalankan)"
            s = r.soundness
            if s.status == "Sound":
                return "Sound (True)"
            if s.status == "Not Sound":
                return "Not Sound (False — lihat keterangan)"
            return "N/A (Gagal/Timeout — lihat keterangan)"

        def _fmt_mv(r: DiscoveryModelResult | None, attr: str) -> str:
            if r is None:
                return "—"
            mv: MetricValue | None = getattr(r, attr, None)
            if mv is None:
                return "N/A"
            if mv.is_available:
                return mv.display
            return f"N/A ({mv.failure_reason[:40]})" if mv.failure_reason else "N/A"

        # 1. Exact Soal C Quality Comparison Table
        qual_rows = []
        for param_label, fn in (
            ("Soundness", _fmt_snd),
            ("Fitness", lambda r: _fmt_mv(r, "fitness")),
            ("Precision", lambda r: _fmt_mv(r, "precision")),
            ("Generalization", lambda r: _fmt_mv(r, "generalization")),
            ("Simplicity", lambda r: _fmt_mv(r, "simplicity")),
        ):
            row: dict[str, str] = {"Parameter": param_label}
            for ak, col_title in cols:
                row[col_title] = fn(self._algo_results.get(ak))
            qual_rows.append(row)

        qual_df = pd.DataFrame(qual_rows)
        self._cmp_qual_model.set_dataframe(qual_df)
        configure_fast_table(self.tbl_cmp_qual, self._cmp_qual_model, row_height=29)
        hh_q = self.tbl_cmp_qual.horizontalHeader()
        hh_q.setStretchLastSection(False)
        hh_q.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tbl_cmp_qual.setColumnWidth(0, 155)
        for c_i in range(1, 4):
            hh_q.setSectionResizeMode(c_i, QHeaderView.ResizeMode.Stretch)

        # 2. Soal B Structural Comparison Table
        def _fmt_struct(r: DiscoveryModelResult | None, kind: str) -> str:
            if r is None:
                return "—"
            if kind == "places":
                return format_int_id(r.place_count)
            if kind == "vis":
                return format_int_id(r.visible_transition_count)
            if kind == "sil":
                return format_int_id(r.silent_transition_count)
            if kind == "tot_t":
                return format_int_id(r.transition_count)
            if kind == "arcs":
                return format_int_id(r.arc_count)
            if kind == "im":
                return r.initial_marking_str
            if kind == "fm":
                return r.final_marking_str
            if kind == "params":
                return (
                    ", ".join(f"{k}={v}" for k, v in r.parameters.items())
                    if r.parameters
                    else "default PM4Py"
                )
            return "—"

        struct_rows = []
        for s_label, s_key in (
            ("Jumlah Place", "places"),
            ("Visible Transition (Aktivitas)", "vis"),
            ("Silent Transition (τ)", "sil"),
            ("Total Transition", "tot_t"),
            ("Jumlah Arc", "arcs"),
            ("Initial Marking", "im"),
            ("Final Marking", "fm"),
            ("Parameter PM4Py", "params"),
        ):
            row = {"Komponen Petri Net": s_label}
            for ak, col_title in cols:
                row[col_title] = _fmt_struct(self._algo_results.get(ak), s_key)
            struct_rows.append(row)

        struct_df = pd.DataFrame(struct_rows)
        self._cmp_struct_model.set_dataframe(struct_df)
        configure_fast_table(self.tbl_cmp_struct, self._cmp_struct_model, row_height=27)
        hh_s = self.tbl_cmp_struct.horizontalHeader()
        hh_s.setStretchLastSection(False)
        hh_s.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tbl_cmp_struct.setColumnWidth(0, 195)
        for c_i in range(1, 4):
            hh_s.setSectionResizeMode(c_i, QHeaderView.ResizeMode.Stretch)

        # 3. Subtitle & Diagnostic Summary Notes
        if self._log is not None:
            self.lbl_cmp_subtitle.setText(
                f"Event Log Evaluasi: {self._log.file_name} ({format_int_id(self._log.total_cases)} case, "
                f"{format_int_id(self._log.total_events)} event, {format_int_id(self._log.total_activities)} aktivitas)  ·  "
                f"Model terhitung: {len(self._algo_results)}/3 algoritma"
            )

        note_lines: list[str] = []
        for ak in ALL_ALGORITHMS:
            r = self._algo_results.get(ak)
            if r is None:
                continue
            snd_txt = r.soundness.status if r.soundness else "N/A"
            diag_extra = ""
            if r.soundness and r.soundness.status == "Not Sound" and r.soundness.diagnostics:
                diag_extra = f" — Diagnostik Woflan: {r.soundness.diagnostics[-1]}"
            elif r.soundness and r.soundness.status == "Sound":
                diag_extra = " — Workflow net sound (bebas deadlock, proper completion, tanpa dead task)."
            elif r.soundness and r.soundness.failure_reason:
                diag_extra = f" — {r.soundness.failure_reason}"
            note_lines.append(f"• {r.algorithm_label}: Soundness = {snd_txt}{diag_extra}")

        self.lbl_cmp_notes.setText(
            "\n".join(note_lines)
            if note_lines
            else "Klik '⚡ Jalankan Ketiga Algoritma' untuk mengisi tabel perbandingan Alpha Miner, Heuristics Miner, dan Inductive Miner secara otomatis."
        )

    def _prompt_export_csv(self) -> None:
        if self._log is None:
            return
        base = os.path.splitext(self._log.file_name)[0].replace(" ", "_").lower()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Evaluasi Kualitas Model (CSV)",
            f"evaluasi_discovery_{base}.csv",
            "CSV Files (*.csv)",
        )
        if path:
            if not path.lower().endswith(".csv"):
                path += ".csv"
            self.export_metrics_requested.emit(path)
