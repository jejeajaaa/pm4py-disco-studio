"""F09-F12: Process Discovery (Alpha & Inductive Miner), Petri Net Visualization, Soundness & Quality Metrics."""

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
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.discovery import ALGO_ALPHA, ALGO_INDUCTIVE, DEFAULT_SOUNDNESS_TIMEOUT_SEC
from core.models import DiscoveryModelResult, EventLogData, MetricValue, format_float_id, format_int_id
from core.petri_vis import build_petri_layout
from gui.petri_viewer import PetriNetViewer
from gui.style import COLORS, MONO_FONT_FAMILY, apply_card_shadow, wrap_empty_state


class DiscoveryPage(QWidget):
    """Halaman Discovery & Evaluasi Model (F09–F12): Alpha Miner, Inductive Miner, Petri Net, Soundness, 4 Metrik."""

    run_discovery_requested = Signal(str, float, object, float)  # algo_key, noise_threshold, subset_max_cases, snd_timeout
    export_metrics_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._current_result: DiscoveryModelResult | None = None
        self._selected_algo: str = ALGO_ALPHA
        self._error_detail_text: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(12)

        self.empty_label = QLabel("Belum ada event log. Buka berkas XES (.xes / .xes.gz) di halaman Data terlebih dahulu.")
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.content = QWidget()
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        root.addWidget(self.content)

        # ---- Header row ----
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(10)
        hdr_left = QVBoxLayout()
        hdr_left.setSpacing(2)
        title = QLabel("Process Discovery & Evaluasi Kualitas Model")
        title.setProperty("role", "pageTitle")
        desc = QLabel(
            "Jalankan Alpha Miner atau Inductive Miner pada event log aktif, periksa Petri net & marking, "
            "serta ukur Soundness dan 4 dimensi kualitas model menggunakan PM4Py."
        )
        desc.setProperty("role", "pageDesc")
        desc.setWordWrap(True)
        hdr_left.addWidget(title)
        hdr_left.addWidget(desc)
        hdr_row.addLayout(hdr_left, stretch=1)

        self.lbl_mode_badge = QLabel("")
        self.lbl_mode_badge.setVisible(False)
        hdr_row.addWidget(self.lbl_mode_badge, alignment=Qt.AlignmentFlag.AlignTop)

        self.btn_export_csv = QPushButton("Ekspor Metrik CSV")
        self.btn_export_csv.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_csv.setEnabled(False)
        self.btn_export_csv.clicked.connect(self._prompt_export_csv)
        hdr_row.addWidget(self.btn_export_csv, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(hdr_row)

        # ---- Control Bar Card (2 clean rows so no button or input ever clips on laptop screens) ----
        ctrl_card = QFrame()
        ctrl_card.setProperty("card", "true")
        ctrl_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cc_outer = QVBoxLayout(ctrl_card)
        cc_outer.setContentsMargins(14, 10, 14, 10)
        cc_outer.setSpacing(8)

        row_top = QHBoxLayout()
        row_top.setSpacing(12)

        lbl_algo = QLabel("Algoritma")
        lbl_algo.setProperty("role", "muted")
        row_top.addWidget(lbl_algo)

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
        row_top.addWidget(seg_track)

        # Inductive noise_threshold parameter
        self.lbl_noise = QLabel("noise_threshold")
        self.lbl_noise.setProperty("role", "muted")
        self.spn_noise = QDoubleSpinBox()
        self.spn_noise.setRange(0.0, 1.0)
        self.spn_noise.setSingleStep(0.05)
        self.spn_noise.setDecimals(2)
        self.spn_noise.setValue(0.00)
        self.spn_noise.setFixedWidth(82)
        self.spn_noise.setToolTip(
            "Parameter noise_threshold untuk pm4py.discover_petri_net_inductive.\n"
            "Baseline wajib protokol eksperimen: 0.00."
        )
        row_top.addWidget(self.lbl_noise)
        row_top.addWidget(self.spn_noise)

        row_top.addStretch()

        self.btn_run = QPushButton("Jalankan Discovery && Evaluasi")
        self.btn_run.setProperty("primary", "true")
        self.btn_run.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run.clicked.connect(self._emit_run)
        row_top.addWidget(self.btn_run)
        cc_outer.addLayout(row_top)

        row_bot = QHBoxLayout()
        row_bot.setSpacing(12)

        # Scope selector (Full Log vs Case-Based Subset per Section 3 item 3)
        lbl_scope = QLabel("Cakupan evaluasi")
        lbl_scope.setProperty("role", "muted")
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem("Seluruh Event Log (Utama)", "FULL")
        self.cmb_scope.addItem("Subset Berbasis Case (Identik Antar-Algoritma)", "SUBSET")
        self.cmb_scope.currentIndexChanged.connect(self._on_scope_changed)

        self.spn_subset_cases = QSpinBox()
        self.spn_subset_cases.setRange(5, 100000)
        self.spn_subset_cases.setValue(10)
        self.spn_subset_cases.setSuffix(" case")
        self.spn_subset_cases.setFixedWidth(98)
        self.spn_subset_cases.setToolTip(
            "Jumlah case pertama (urutan deterministik identik pada kedua algoritma) "
            "bila menggunakan eksperimen pengganti berbasis subset case."
        )
        self.spn_subset_cases.setVisible(False)

        row_bot.addWidget(lbl_scope)
        row_bot.addWidget(self.cmb_scope)
        row_bot.addWidget(self.spn_subset_cases)
        row_bot.addSpacing(8)

        # Soundness Woflan timeout
        lbl_to = QLabel("Batas waktu Soundness (Woflan)")
        lbl_to.setProperty("role", "muted")
        self.spn_timeout = QSpinBox()
        self.spn_timeout.setRange(5, 180)
        self.spn_timeout.setValue(int(DEFAULT_SOUNDNESS_TIMEOUT_SEC))
        self.spn_timeout.setSuffix(" dtk")
        self.spn_timeout.setFixedWidth(84)
        self.spn_timeout.setToolTip(
            "Batas waktu maksimum pemeriksaan pm4py.check_soundness (Woflan).\n"
            "Jika terlampaui akibat state-space explosion pada model paralel besar, status ditampilkan N/A beserta penyebabnya."
        )
        row_bot.addWidget(lbl_to)
        row_bot.addWidget(self.spn_timeout)
        row_bot.addStretch()
        cc_outer.addLayout(row_bot)

        lay.addWidget(ctrl_card)

        # ---- Error Box (shown when discovery fails; prior results cleared) ----
        self.error_box = QWidget()
        err_lay = QVBoxLayout(self.error_box)
        err_lay.setContentsMargins(0, 0, 0, 0)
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
        self.txt_err_detail.setMaximumHeight(120)
        self.txt_err_detail.setVisible(False)
        err_lay.addWidget(self.txt_err_detail)
        self.error_box.setVisible(False)
        lay.addWidget(self.error_box)

        # ---- Not-yet-run placeholder ----
        self.lbl_idle = QLabel(
            "Pilih algoritma (Alpha Miner atau Inductive Miner) di atas, lalu klik "
            "'Jalankan Discovery & Evaluasi' untuk menghasilkan Petri net dan mengukur kualitas model."
        )
        self.lbl_idle.setProperty("role", "muted")
        self._idle_wrap = wrap_empty_state(self.lbl_idle)
        lay.addWidget(self._idle_wrap, stretch=1)

        # ---- Main Result Splitter (Top: Petri Net Viewer | Bottom: Metrics & Interpretation) ----
        self.result_splitter = QSplitter(Qt.Orientation.Vertical)
        self.petri_viewer = PetriNetViewer(self)
        self.petri_viewer.setMinimumHeight(250)
        self.result_splitter.addWidget(self.petri_viewer)

        bottom_scroll = QScrollArea()
        bottom_scroll.setWidgetResizable(True)
        bottom_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bottom_scroll.setFrameShape(QFrame.Shape.NoFrame)
        bottom_body = QWidget()
        bottom_body.setProperty("surface", "true")
        bottom_body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        b_lay = QVBoxLayout(bottom_body)
        b_lay.setContentsMargins(0, 8, 6, 4)
        b_lay.setSpacing(10)

        # 5 Metric Cards Grid (Soundness + Fitness + Precision + Generalization + Simplicity)
        metrics_grid = QGridLayout()
        metrics_grid.setHorizontalSpacing(10)
        metrics_grid.setVerticalSpacing(10)

        # Card 0: Soundness (F11)
        snd_card = QFrame()
        snd_card.setProperty("card", "true")
        snd_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        snd_card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        apply_card_shadow(snd_card)
        sc_lay = QVBoxLayout(snd_card)
        sc_lay.setContentsMargins(12, 10, 12, 10)
        sc_lay.setSpacing(4)
        snd_hdr = QLabel("Soundness")
        snd_hdr.setProperty("role", "muted")
        self.lbl_snd_badge = QLabel("—")
        self.lbl_snd_badge.setProperty("role", "statusNA")
        self.lbl_snd_sub = QLabel("")
        self.lbl_snd_sub.setProperty("role", "metaMuted")
        self.lbl_snd_sub.setWordWrap(True)
        sc_lay.addWidget(snd_hdr)
        sc_lay.addWidget(self.lbl_snd_badge, alignment=Qt.AlignmentFlag.AlignLeft)
        sc_lay.addWidget(self.lbl_snd_sub)
        sc_lay.addStretch()
        metrics_grid.addWidget(snd_card, 0, 0)

        # Cards 1..4: Fitness, Precision, Generalization, Simplicity (F12)
        self._metric_cards: dict[str, tuple[QLabel, QLabel]] = {}
        quality_specs = [
            ("fitness", "Fitness (log_fitness)"),
            ("precision", "Precision"),
            ("generalization", "Generalization"),
            ("simplicity", "Simplicity"),
        ]
        for idx, (m_key, m_title) in enumerate(quality_specs, start=1):
            m_card = QFrame()
            m_card.setProperty("card", "true")
            m_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            m_card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            apply_card_shadow(m_card)
            mc_lay = QVBoxLayout(m_card)
            mc_lay.setContentsMargins(12, 10, 12, 10)
            mc_lay.setSpacing(4)
            mh = QLabel(m_title)
            mh.setProperty("role", "muted")
            mv = QLabel("—")
            mv.setProperty("role", "metricValue")
            mv.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            ms = QLabel("")
            ms.setProperty("role", "metaMuted")
            ms.setWordWrap(True)
            mc_lay.addWidget(mh)
            mc_lay.addWidget(mv)
            mc_lay.addWidget(ms)
            mc_lay.addStretch()
            metrics_grid.addWidget(m_card, 0, idx)
            self._metric_cards[m_key] = (mv, ms)

        for col_i in range(5):
            metrics_grid.setColumnStretch(col_i, 1)
        b_lay.addLayout(metrics_grid)

        # Execution Protocol Metadata + Diagnostics & Interpretation side-by-side
        detail_row = QHBoxLayout()
        detail_row.setSpacing(12)

        meta_card = QFrame()
        meta_card.setProperty("card", "true")
        meta_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        meta_card.setMinimumWidth(330)
        meta_card.setMaximumWidth(440)
        mt_lay = QVBoxLayout(meta_card)
        mt_lay.setContentsMargins(14, 12, 14, 12)
        mt_lay.setSpacing(6)
        mt_hdr = QLabel("Protokol & Catatan Eksekusi")
        mt_hdr.setProperty("role", "sectionTitle")
        mt_lay.addWidget(mt_hdr)

        meta_grid = QGridLayout()
        meta_grid.setHorizontalSpacing(14)
        meta_grid.setVerticalSpacing(4)
        self._exec_labels: dict[str, QLabel] = {}
        for r_idx, (k, cap) in enumerate(
            [
                ("algo", "Algoritma & Fungsi"),
                ("params", "Parameter"),
                ("scope", "Data Dievaluasi"),
                ("mapping", "Pemetaan Atribut"),
                ("disc_time", "Waktu Discovery"),
                ("eval_time", "Waktu Evaluasi"),
                ("pm4py_ver", "Versi PM4Py"),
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
        mt_lay.addLayout(meta_grid)
        mt_lay.addStretch()
        detail_row.addWidget(meta_card)

        interp_card = QFrame()
        interp_card.setProperty("card", "true")
        interp_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ip_lay = QVBoxLayout(interp_card)
        ip_lay.setContentsMargins(14, 12, 14, 12)
        ip_lay.setSpacing(6)
        ip_hdr = QLabel("Diagnostik Soundness & Interpretasi Dimensi Kualitas")
        ip_hdr.setProperty("role", "sectionTitle")
        self.lbl_diag_box = QLabel("")
        self.lbl_diag_box.setProperty("role", "notesBox")
        self.lbl_diag_box.setWordWrap(True)
        self.lbl_diag_box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_interp = QLabel("")
        self.lbl_interp.setWordWrap(True)
        self.lbl_interp.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_interp.setStyleSheet("line-height: 1.35;")
        ip_lay.addWidget(ip_hdr)
        ip_lay.addWidget(self.lbl_diag_box)
        ip_lay.addWidget(self.lbl_interp)
        ip_lay.addStretch()
        detail_row.addWidget(interp_card, stretch=1)

        b_lay.addLayout(detail_row)
        bottom_scroll.setWidget(bottom_body)
        self.result_splitter.addWidget(bottom_scroll)
        self.result_splitter.setSizes([350, 270])
        self.result_splitter.setVisible(False)
        lay.addWidget(self.result_splitter, stretch=1)

        self._update_algo_controls()
        self.content.setVisible(False)

    def _select_algo(self, algo_key: str) -> None:
        self._selected_algo = algo_key
        self.btn_alpha.setChecked(algo_key == ALGO_ALPHA)
        self.btn_inductive.setChecked(algo_key == ALGO_INDUCTIVE)
        self._update_algo_controls()

    def _update_algo_controls(self) -> None:
        is_ind = self._selected_algo == ALGO_INDUCTIVE
        self.lbl_noise.setEnabled(is_ind)
        self.spn_noise.setEnabled(is_ind)

    def _on_scope_changed(self) -> None:
        is_sub = self.cmb_scope.currentData() == "SUBSET"
        self.spn_subset_cases.setVisible(is_sub)

    def set_busy(self, busy: bool) -> None:
        has_log = self._log is not None
        self.btn_run.setEnabled((not busy) and has_log)
        self.btn_alpha.setEnabled(not busy)
        self.btn_inductive.setEnabled(not busy)
        self.spn_noise.setEnabled((not busy) and self._selected_algo == ALGO_INDUCTIVE)
        self.cmb_scope.setEnabled(not busy)
        self.spn_subset_cases.setEnabled(not busy)
        self.spn_timeout.setEnabled(not busy)

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self._current_result = None
        self.clear_error()
        self.spn_subset_cases.setMaximum(max(5, log.total_cases))
        if log.total_cases < 15:
            self.spn_subset_cases.setValue(max(1, log.total_cases))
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
        """Clear displayed Petri net & metrics so prior results never persist after reset or failure."""
        self._current_result = None
        self.petri_viewer.clear_diagram()
        self.lbl_mode_badge.setVisible(False)
        self.result_splitter.setVisible(False)
        self._idle_wrap.setVisible(True)

    def set_export_enabled(self, has_any_runs: bool) -> None:
        self.btn_export_csv.setEnabled(has_any_runs)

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
        """Render discovered Petri net, soundness status, 4 quality metrics, and execution protocol."""
        self._current_result = res
        self.clear_error()
        self._idle_wrap.setVisible(False)
        self.result_splitter.setVisible(True)
        self.btn_export_csv.setEnabled(has_any_runs)

        # Header badge (Subset vs Baseline vs Exploration)
        if res.is_subset:
            self.lbl_mode_badge.setText(f"Subset Berbasis Case ({format_int_id(res.evaluated_cases)} case)")
            self._set_badge_role(self.lbl_mode_badge, "subsetBadge")
            self.lbl_mode_badge.setVisible(True)
        elif not res.is_baseline:
            self.lbl_mode_badge.setText("Parameter Eksplorasi")
            self._set_badge_role(self.lbl_mode_badge, "explorationBadge")
            self.lbl_mode_badge.setVisible(True)
        else:
            self.lbl_mode_badge.setText("Protokol Baseline (Full Log)")
            self._set_badge_role(self.lbl_mode_badge, "countPill")
            self.lbl_mode_badge.setVisible(True)

        # 1. Build & show Petri net diagram (F10)
        param_str = (
            ", ".join(f"{k}={v}" for k, v in res.parameters.items())
            if res.parameters
            else "pengaturan default"
        )
        diag_title = (
            f"{res.algorithm_label} ({param_str}) — {res.file_name} "
            f"[{format_int_id(res.evaluated_cases)} case, {format_int_id(res.evaluated_events)} event]"
        )
        mark_summary = (
            f"Initial Marking: {res.initial_marking_str}  ·  "
            f"Final Marking: {res.final_marking_str}"
        )
        layout = build_petri_layout(
            res.net,
            res.initial_marking,
            res.final_marking,
            title=diag_title,
            subtitle=mark_summary,
        )
        base_log = os.path.splitext(res.file_name)[0].replace(" ", "_").lower()
        slug = f"petri_{res.algorithm_key}_{base_log}"
        if res.is_subset:
            slug += f"_subset{res.evaluated_cases}"
        self.petri_viewer.lbl_heading.setText(f"Petri Net — {res.algorithm_label}")
        self.petri_viewer.set_petri_layout(layout, marking_summary=mark_summary, default_slug=slug)

        # 2. Soundness Card (F11)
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
                self.lbl_snd_sub.setText("Gagal / batas waktu Woflan terlampaui (lihat diagnostik)")

            diag_parts = [f"Fungsi: pm4py.check_soundness(net, im, fm) → Status: {snd.status}"]
            if snd.diagnostics:
                diag_parts.append("Diagnostik Woflan: " + " | ".join(snd.diagnostics))
            for ek, ev in snd.extra_info.items():
                diag_parts.append(f"{ek}: {ev}")
            if snd.failure_reason:
                diag_parts.append(f"Penyebab N/A: {snd.failure_reason}")
            diag_text = "\n".join(diag_parts)

        self.lbl_diag_box.setText(diag_text)

        # 3. Four Quality Dimension Cards (F12)
        metric_objs: dict[str, MetricValue | None] = {
            "fitness": res.fitness,
            "precision": res.precision,
            "generalization": res.generalization,
            "simplicity": res.simplicity,
        }
        for m_key, (val_lbl, sub_lbl) in self._metric_cards.items():
            mv = metric_objs.get(m_key)
            if mv is None:
                val_lbl.setText("N/A")
                val_lbl.setStyleSheet(f"color: {COLORS['warning']};")
                sub_lbl.setText("Tidak tersedia")
                continue

            val_lbl.setText(mv.display)
            if mv.is_available:
                val_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
                if m_key == "fitness" and "percentage_of_fitting_traces" in mv.details:
                    pct_fit = mv.details["percentage_of_fitting_traces"]
                    avg_fit = mv.details.get("average_trace_fitness", mv.value or 0.0)
                    sub_lbl.setText(
                        f"avg trace {format_float_id(avg_fit, 4)} · fit {format_float_id(pct_fit, 1)}% "
                        f"({format_float_id(mv.elapsed_seconds, 2)} dtk)"
                    )
                else:
                    sub_lbl.setText(
                        f"{mv.pm4py_call.split('(')[0]} ({format_float_id(mv.elapsed_seconds, 2)} dtk)"
                    )
                val_lbl.setToolTip(f"{mv.pm4py_call}\nNilai presisi penuh: {mv.value:.6f}")
            else:
                val_lbl.setStyleSheet(f"color: {COLORS['warning']};")
                sub_lbl.setText(f"Gagal: {mv.failure_reason}")
                val_lbl.setToolTip(mv.failure_reason)

        # 4. Execution Protocol Metadata (Section 3 item 4)
        mono = f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace;font-size:12px;"
        self._exec_labels["algo"].setText(
            f"<b>{res.algorithm_label}</b><br><span style='{mono};color:{COLORS['text_secondary']}'>"
            f"{res.pm4py_discovery_call}</span>"
        )
        self._exec_labels["params"].setText(param_str)
        self._exec_labels["scope"].setText(
            f"{format_int_id(res.evaluated_cases)} case · {format_int_id(res.evaluated_events)} event · "
            f"{format_int_id(res.evaluated_activities)} aktivitas"
            + (" (Subset Case)" if res.is_subset else " (Seluruh Log)")
        )
        self._exec_labels["mapping"].setText(
            f"case={res.case_id_key}, act={res.activity_key}, time={res.timestamp_key}"
        )
        self._exec_labels["disc_time"].setText(
            f"{format_float_id(res.discovery_seconds, 4)} detik (murni discovery, tanpa impor/render)"
        )
        self._exec_labels["eval_time"].setText(f"{format_float_id(res.evaluation_seconds, 2)} detik")
        self._exec_labels["pm4py_ver"].setText(res.pm4py_version)

        # 5. Interpretation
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
