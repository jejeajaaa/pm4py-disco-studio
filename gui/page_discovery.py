"""F09-F12: Fluxicon Disco-styled Process Map & Inspector Dock (Left Full Canvas + Right Control/Quality Panel)."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.discovery import ALGO_ALPHA, ALGO_INDUCTIVE, DEFAULT_SOUNDNESS_TIMEOUT_SEC
from core.models import DiscoveryModelResult, EventLogData, MetricValue, format_float_id, format_int_id
from core.petri_vis import build_petri_layout
from gui.petri_viewer import PetriNetViewer
from gui.style import COLORS, MONO_FONT_FAMILY, wrap_empty_state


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
    """Fluxicon Disco 'Map' View: Left full-bleed Petri net canvas + Right 390px Discovery & Metrics Inspector."""

    run_discovery_requested = Signal(str, float, object, float)
    export_metrics_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._current_result: DiscoveryModelResult | None = None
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

        # ================= LEFT AREA: MAP CANVAS =================
        left_area = QWidget()
        left_lay = QVBoxLayout(left_area)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)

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

        # Page 0: Ready-to-discover studio launcher card on dot-tinted backdrop
        idle_canvas = QFrame()
        idle_canvas.setStyleSheet("QFrame { background-color: #EDF0F6; }")
        ic_lay = QVBoxLayout(idle_canvas)
        ic_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        launch_card = QFrame()
        launch_card.setProperty("emptyCard", "true")
        launch_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        launch_card.setFixedWidth(490)
        lc_lay = QVBoxLayout(launch_card)
        lc_lay.setContentsMargins(28, 24, 28, 24)
        lc_lay.setSpacing(12)

        lc_title = QLabel("Siap Menjalankan Process Discovery")
        lc_title.setProperty("role", "pageTitle")
        lc_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_idle_log = QLabel("")
        self.lbl_idle_log.setProperty("role", "muted")
        self.lbl_idle_log.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_idle_log.setWordWrap(True)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(10)
        self.btn_quick_alpha = QPushButton("▶ Alpha Miner (Default)")
        self.btn_quick_alpha.setProperty("primary", "true")
        self.btn_quick_alpha.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_alpha.clicked.connect(self._quick_run_alpha)

        self.btn_quick_ind = QPushButton("▶ Inductive Miner (0.0)")
        self.btn_quick_ind.setProperty("discoAccent", "true")
        self.btn_quick_ind.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quick_ind.clicked.connect(self._quick_run_inductive)

        quick_row.addWidget(self.btn_quick_alpha)
        quick_row.addWidget(self.btn_quick_ind)

        lc_lay.addWidget(lc_title)
        lc_lay.addWidget(self.lbl_idle_log)
        lc_lay.addSpacing(4)
        lc_lay.addLayout(quick_row)
        ic_lay.addWidget(launch_card)
        self.left_stack.addWidget(idle_canvas)  # index 0

        # Page 1: Interactive PetriNetViewer
        self.petri_viewer = PetriNetViewer(self)
        self.left_stack.addWidget(self.petri_viewer)  # index 1

        left_lay.addWidget(self.left_stack, stretch=1)
        split_lay.addWidget(left_area, stretch=1)

        # ================= RIGHT AREA: FLUXICON DISCO INSPECTOR DOCK =================
        dock = QFrame()
        dock.setObjectName("discoInspector")
        dock.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        dock.setFixedWidth(392)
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

        self.btn_alpha = QPushButton("Alpha Miner")
        self.btn_alpha.setProperty("segment", "left")
        self.btn_alpha.setCheckable(True)
        self.btn_alpha.setChecked(True)
        self.btn_alpha.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_alpha.clicked.connect(lambda: self._select_algo(ALGO_ALPHA))

        self.btn_inductive = QPushButton("Inductive Miner")
        self.btn_inductive.setProperty("segment", "right")
        self.btn_inductive.setCheckable(True)
        self.btn_inductive.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inductive.clicked.connect(lambda: self._select_algo(ALGO_INDUCTIVE))

        seg_lay.addWidget(self.btn_alpha)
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
        self.cmb_scope.addItem("Seluruh Log (Utama)", "FULL")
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
        self.btn_run.setMinimumHeight(36)
        self.btn_run.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run.clicked.connect(self._emit_run)
        s1_lay.addWidget(self.btn_run)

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

        self.btn_tab_proto = QPushButton("Protokol & Diagnostik")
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
        self.content.setVisible(False)

    def _switch_detail_tab(self, idx: int) -> None:
        self.detail_stack.setCurrentIndex(idx)
        self.btn_tab_interp.setChecked(idx == 0)
        self.btn_tab_proto.setChecked(idx == 1)

    def _select_algo(self, algo_key: str) -> None:
        self._selected_algo = algo_key
        self.btn_alpha.setChecked(algo_key == ALGO_ALPHA)
        self.btn_inductive.setChecked(algo_key == ALGO_INDUCTIVE)
        self._update_algo_controls()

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

    def _quick_run_inductive(self) -> None:
        self._select_algo(ALGO_INDUCTIVE)
        self.spn_noise.setValue(0.00)
        self._emit_run()

    def set_busy(self, busy: bool) -> None:
        has_log = self._log is not None
        self.btn_run.setEnabled((not busy) and has_log)
        self.btn_quick_alpha.setEnabled((not busy) and has_log)
        self.btn_quick_ind.setEnabled((not busy) and has_log)
        self.btn_alpha.setEnabled(not busy)
        self.btn_inductive.setEnabled(not busy)
        is_ind = self._selected_algo == ALGO_INDUCTIVE
        self.spn_noise.setEnabled((not busy) and is_ind)
        self.sld_noise.setEnabled((not busy) and is_ind)
        self.cmb_scope.setEnabled(not busy)
        self.spn_subset_cases.setEnabled(not busy)
        self.spn_timeout.setEnabled(not busy)

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self._current_result = None
        self.clear_error()
        self.spn_subset_cases.setMaximum(max(5, log.total_cases))
        if log.total_cases < 10:
            self.spn_subset_cases.setValue(max(1, log.total_cases))
        self.lbl_idle_log.setText(
            f"Log aktif: {log.file_name} ({format_int_id(log.total_cases)} case · "
            f"{format_int_id(log.total_events)} event · {format_int_id(log.total_activities)} aktivitas).\n"
            f"Pilih algoritma untuk memvisualisasikan Petri net dan menghitung kualitas model."
        )
        self.clear_active_result()
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)
        self.set_busy(False)

    def clear_log(self) -> None:
        self._log = None
        self.clear_active_result()
        self.clear_error()
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def clear_active_result(self) -> None:
        """Reset displayed Petri net & metrics so stale results never remain on screen."""
        self._current_result = None
        self.petri_viewer.clear_diagram()
        self.left_stack.setCurrentIndex(0)
        self.lbl_mode_badge.setVisible(False)
        self.lbl_snd_badge.setText("Belum dievaluasi")
        self._set_badge_role(self.lbl_snd_badge, "countPill")
        self.lbl_snd_sub.setText("pm4py.check_soundness(net, im, fm)")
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

    def _emit_run(self) -> None:
        if self._log is None:
            return
        self.clear_error()
        is_sub = self.cmb_scope.currentData() == "SUBSET"
        subset_n = int(self.spn_subset_cases.value()) if is_sub else None
        noise = float(self.spn_noise.value())
        snd_to = float(self.spn_timeout.value())
        self.run_discovery_requested.emit(self._selected_algo, noise, subset_n, snd_to)

    def _set_badge_role(self, lbl: QLabel, role: str) -> None:
        lbl.setProperty("role", role)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def set_discovery_result(self, res: DiscoveryModelResult, has_any_runs: bool = True) -> None:
        """Render discovered Petri net on Left Canvas & populate Right Disco Inspector."""
        self._current_result = res
        self.clear_error()
        self.left_stack.setCurrentIndex(1)
        self.btn_export_csv.setEnabled(has_any_runs)

        if res.is_subset:
            self.lbl_mode_badge.setText(f"Mode: Subset Berbasis Case ({format_int_id(res.evaluated_cases)} case)")
            self._set_badge_role(self.lbl_mode_badge, "subsetBadge")
            self.lbl_mode_badge.setVisible(True)
        elif not res.is_baseline:
            self.lbl_mode_badge.setText("Mode: Eksplorasi Parameter")
            self._set_badge_role(self.lbl_mode_badge, "explorationBadge")
            self.lbl_mode_badge.setVisible(True)
        else:
            self.lbl_mode_badge.setText("Protokol Baseline (Seluruh Event Log)")
            self._set_badge_role(self.lbl_mode_badge, "countPill")
            self.lbl_mode_badge.setVisible(True)

        # 1. Build & render Disco heatmap Petri net
        param_str = (
            ", ".join(f"{k}={v}" for k, v in res.parameters.items())
            if res.parameters
            else "default"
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
