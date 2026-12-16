"""Interactive Event Log Filtering, Sublog XES Export, and Case Evidence Analysis Page (Disco Filter Studio)."""

from __future__ import annotations

import calendar
import os
from typing import Any

import pandas as pd
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.filtering import (
    FilterOutput,
    compute_original_wall_timestamps,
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
from core.loader import load_xes_file
from core.models import EventLogData, format_float_id, format_int_id
from gui.icons import make_nav_icon
from gui.style import COLORS, MONO_FONT_FAMILY, wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table


class FilterPage(QWidget):
    """Fluxicon Disco-styled Interactive Event Log Filtering & Sublog Export View."""

    run_filter_requested = Signal(object, str, dict)  # (source_log, filter_key, params)
    activate_sublog_requested = Signal(str)           # path to saved .xes to load as main active log

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._main_log: EventLogData | None = None
        self._override_source_log: EventLogData | None = None
        self._current_output: FilterOutput | None = None
        self._selected_filter: str = "activity"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.empty_label = QLabel(
            "Belum ada berkas event log aktif.\n"
            "Klik ikon folder di pojok kiri atas atau buka tab Dataset untuk memuat berkas .xes / .xes.gz."
        )
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.content = QWidget()
        main_h = QHBoxLayout(self.content)
        main_h.setContentsMargins(0, 0, 0, 0)
        main_h.setSpacing(0)
        root.addWidget(self.content)

        # ================= LEFT SIDEBAR: 7 DISCO FILTER TYPES =================
        sidebar = QFrame()
        sidebar.setObjectName("discoLeftSidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(226)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(0, 0, 0, 0)
        sb_lay.setSpacing(0)

        sb_hdr = QLabel("Event Log Filters")
        sb_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_hdr.setFixedHeight(26)
        sb_hdr.setStyleSheet(
            "background: #DCDCDC; color: #4A4A4A; font-size: 11px; font-weight: 600; "
            "border-bottom: 1px solid #BDBDBD;"
        )
        sb_lay.addWidget(sb_hdr)

        self._side_btns: dict[str, QPushButton] = {}
        filter_specs = [
            ("activity", "1. Activity Filter\nPrefix / pilihan aktivitas", "activity"),
            ("lifecycle", "2. Lifecycle Filter\nStatus lifecycle:transition", "ringkasan"),
            ("attribute", "3. Attribute Filter\nRentang nilai / kategori", "data"),
            ("case_activity", "4. Case Activity Filter\nCase mengandung aktivitas", "case"),
            ("start_end", "5. Start && End Activity\nTitik awal && akhir case", "discovery"),
            ("timeframe", "6. Timeframe Filter\nPeriode waktu && zona asli", "overview"),
            ("variant_top_k", "7. Variant Filter\nTop-K process variants", "variant"),
        ]
        for idx, (fkey, label_txt, icon_key) in enumerate(filter_specs):
            btn = QPushButton(f"  {label_txt}")
            btn.setProperty("discoListItem", "true")
            btn.setCheckable(True)
            btn.setIcon(make_nav_icon(icon_key, size=17, dark_bar=False))
            btn.setIconSize(QSize(17, 17))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=fkey, i=idx: self._switch_filter_mode(k, i))
            sb_lay.addWidget(btn)
            self._side_btns[fkey] = btn
        self._side_btns["activity"].setChecked(True)

        sb_note = QLabel(
            "Setiap filter dieksekusi secara independen terhadap log sumber yang dipilih di atas (tidak menimpa log asli)."
        )
        sb_note.setProperty("role", "metaMuted")
        sb_note.setWordWrap(True)
        sb_note.setContentsMargins(12, 12, 12, 12)
        sb_lay.addWidget(sb_note)
        sb_lay.addStretch()
        main_h.addWidget(sidebar)

        # ================= RIGHT WORKSPACE =================
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        # ---- 1. SOURCE LOG BAR + SAVE XES BAR ----
        src_bar = QFrame()
        src_bar.setObjectName("discoSubHeader")
        src_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        src_bar.setFixedHeight(40)
        sb_h = QHBoxLayout(src_bar)
        sb_h.setContentsMargins(14, 0, 14, 0)
        sb_h.setSpacing(8)

        lbl_src_cap = QLabel("Sumber Log Filter:")
        lbl_src_cap.setProperty("role", "sectionTitle")
        sb_h.addWidget(lbl_src_cap)

        self.cmb_source_log = QComboBox()
        self.cmb_source_log.setMinimumWidth(250)
        self.cmb_source_log.currentIndexChanged.connect(self._on_source_combo_changed)
        sb_h.addWidget(self.cmb_source_log)

        self.btn_pick_sublog = QPushButton("Pilih Sublog XES Lain…")
        self.btn_pick_sublog.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_sublog.setToolTip("Pilih berkas sublog (mis. BPIC2012_A.xes) sebagai sumber filter tanpa menimpa log utama")
        self.btn_pick_sublog.clicked.connect(self._browse_override_source_xes)
        sb_h.addWidget(self.btn_pick_sublog)

        self.lbl_src_stats = QLabel("")
        self.lbl_src_stats.setProperty("role", "countPill")
        sb_h.addWidget(self.lbl_src_stats)

        sb_h.addStretch()

        self.btn_reset_filter = QPushButton("Reset Hasil Filter")
        self.btn_reset_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_filter.clicked.connect(self.clear_filter_output)
        sb_h.addWidget(self.btn_reset_filter)

        self.btn_save_xes = QPushButton("Simpan Sublog ke XES (.xes)…")
        self.btn_save_xes.setProperty("primary", "true")
        self.btn_save_xes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_xes.setEnabled(False)
        self.btn_save_xes.clicked.connect(self._save_sublog_xes_dialog)
        sb_h.addWidget(self.btn_save_xes)

        r_lay.addWidget(src_bar)

        # ---- 2. FILTER CONFIGURATION CARD ----
        cfg_wrap = QFrame()
        cfg_wrap.setStyleSheet("QFrame { background: #EDEDED; border-bottom: 1px solid #BDBDBD; }")
        cw_lay = QHBoxLayout(cfg_wrap)
        cw_lay.setContentsMargins(14, 10, 14, 10)
        cw_lay.setSpacing(12)

        self.param_stack = QStackedWidget()
        self._build_param_pages()
        cw_lay.addWidget(self.param_stack, stretch=1)

        run_col = QVBoxLayout()
        run_col.setSpacing(6)
        self.btn_apply = QPushButton("▶  Terapkan Filter")
        self.btn_apply.setProperty("discoAccent", "true")
        self.btn_apply.setMinimumWidth(168)
        self.btn_apply.setMinimumHeight(36)
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.clicked.connect(self._emit_apply_filter)
        run_col.addWidget(self.btn_apply)

        self.lbl_elapsed = QLabel("Siap memfilter")
        self.lbl_elapsed.setProperty("role", "metaMuted")
        self.lbl_elapsed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        run_col.addWidget(self.lbl_elapsed)
        run_col.addStretch()
        cw_lay.addLayout(run_col)

        r_lay.addWidget(cfg_wrap)

        # ---- 3. OUTPUT KPI SUMMARY STRIP (Case, Event, Aktivitas Unik, Process Variant) ----
        kpi_strip = QFrame()
        kpi_strip.setStyleSheet("QFrame { background: #F7F8FA; border-bottom: 1px solid #C6C6C6; }")
        ks_lay = QVBoxLayout(kpi_strip)
        ks_lay.setContentsMargins(14, 8, 14, 8)
        ks_lay.setSpacing(6)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_cards: dict[str, tuple[QLabel, QLabel]] = {}
        for k_id, k_title in (
            ("cases", "JUMLAH CASE"),
            ("events", "JUMLAH EVENT"),
            ("activities", "AKTIVITAS UNIK"),
            ("variants", "PROCESS VARIANT"),
        ):
            card = QFrame()
            card.setProperty("card", "true")
            card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            card.setMinimumHeight(68)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 6, 12, 6)
            cl.setSpacing(2)
            t_lbl = QLabel(k_title)
            t_lbl.setProperty("role", "kpiKey")
            v_lbl = QLabel("—")
            v_lbl.setMinimumHeight(24)
            v_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1F1F1F; background: transparent;")
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            s_lbl = QLabel("Jalankan filter untuk melihat hasil")
            s_lbl.setProperty("role", "metaMuted")
            cl.addWidget(t_lbl)
            cl.addWidget(v_lbl)
            cl.addWidget(s_lbl)
            kpi_row.addWidget(card, stretch=1)
            self._kpi_cards[k_id] = (v_lbl, s_lbl)
        ks_lay.addLayout(kpi_row)

        self.lbl_rule_banner = QLabel("Belum ada filter aktif — pilih parameter di atas lalu klik 'Terapkan Filter'.")
        self.lbl_rule_banner.setProperty("role", "notesBox")
        self.lbl_rule_banner.setWordWrap(True)
        self.lbl_rule_banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ks_lay.addWidget(self.lbl_rule_banner)
        r_lay.addWidget(kpi_strip)

        # ---- 4. RESULT SUB-TABS & DATA TABLES ----
        sub_bar = QFrame()
        sub_bar.setStyleSheet("QFrame { background: #E4E4E4; border-bottom: 1px solid #B8B8B8; }")
        sub_bar.setFixedHeight(36)
        st_lay = QHBoxLayout(sub_bar)
        st_lay.setContentsMargins(14, 0, 14, 0)
        st_lay.setSpacing(0)

        self._res_tab_btns: list[QPushButton] = []
        tab_defs = [
            (0, "Data Event Log Hasil Filtering", "left"),
            (1, "Analisis Aktivitas && Bukti Case", "middle"),
            (2, "Daftar Case Terfilter", "middle"),
            (3, "Process Variants", "right"),
        ]
        for t_idx, t_title, pos in tab_defs:
            tb = QPushButton(t_title)
            tb.setProperty("discoSeg", pos)
            tb.setCheckable(True)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.clicked.connect(lambda _c=False, i=t_idx: self._switch_result_tab(i))
            st_lay.addWidget(tb)
            self._res_tab_btns.append(tb)
        self._res_tab_btns[0].setChecked(True)

        st_lay.addStretch()

        self.search_box = QLineEdit()
        self.search_box.setProperty("discoSearch", "true")
        self.search_box.setPlaceholderText("Cari pada tabel aktif…")
        self.search_box.setFixedWidth(215)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(120)
        self._search_timer.timeout.connect(self._apply_table_search)
        self.search_box.textChanged.connect(lambda _t: self._search_timer.start())
        st_lay.addWidget(self.search_box)

        r_lay.addWidget(sub_bar)

        self.result_stack = QStackedWidget()
        self._build_result_tabs()
        r_lay.addWidget(self.result_stack, stretch=1)

        main_h.addWidget(right, stretch=1)
        self.content.setVisible(False)

    # ==================== PARAMETER PAGES (1..7) ====================

    def _build_param_pages(self) -> None:
        # 1. Activity Filter
        p1 = QWidget()
        g1 = QGridLayout(p1)
        g1.setContentsMargins(4, 2, 4, 2)
        g1.setHorizontalSpacing(10)
        g1.setVerticalSpacing(6)

        self.cmb_act_mode = QComboBox()
        self.cmb_act_mode.addItem("Awalan / Prefix (startswith)", "prefix")
        self.cmb_act_mode.addItem("Akhiran / Suffix (endswith)", "suffix")
        self.cmb_act_mode.addItem("Mengandung teks (contains)", "contains")
        self.cmb_act_mode.addItem("Pilih daftar aktivitas manual", "exact_list")
        self.cmb_act_mode.currentIndexChanged.connect(self._on_act_mode_changed)

        self.txt_act_pattern = QLineEdit("A_")
        self.txt_act_pattern.setPlaceholderText("Contoh: A_ atau O_ atau W_")
        self.list_act_manual = QListWidget()
        self.list_act_manual.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self.list_act_manual.setMaximumHeight(68)
        self.list_act_manual.setVisible(False)

        g1.addWidget(QLabel("Mode Filter Aktivitas (Level Event):"), 0, 0)
        g1.addWidget(self.cmb_act_mode, 0, 1)
        self.lbl_act_val = QLabel("Teks / Prefix:")
        g1.addWidget(self.lbl_act_val, 0, 2)
        g1.addWidget(self.txt_act_pattern, 0, 3)
        g1.addWidget(self.list_act_manual, 1, 0, 1, 4)
        g1.setColumnStretch(3, 1)
        self.param_stack.addWidget(p1)

        # 2. Lifecycle Filter
        p2 = QWidget()
        g2 = QHBoxLayout(p2)
        g2.setContentsMargins(4, 2, 4, 2)
        g2.setSpacing(10)
        g2.addWidget(QLabel("Nilai lifecycle:transition:"))
        self.cmb_lifecycle = QComboBox()
        self.cmb_lifecycle.setMinimumWidth(180)
        g2.addWidget(self.cmb_lifecycle)
        self.cmb_lc_retain = QComboBox()
        self.cmb_lc_retain.addItem("Pertahankan hanya event ini (retain=True)", True)
        self.cmb_lc_retain.addItem("Kecualikan event ini (retain=False)", False)
        g2.addWidget(self.cmb_lc_retain)
        g2.addStretch()
        self.param_stack.addWidget(p2)

        # 3. Attribute Filter (Case / Event)
        p3 = QWidget()
        g3 = QGridLayout(p3)
        g3.setContentsMargins(4, 2, 4, 2)
        g3.setHorizontalSpacing(10)
        g3.setVerticalSpacing(6)

        self.cmb_attr_col = QComboBox()
        self.cmb_attr_col.setMinimumWidth(180)
        self.cmb_attr_mode = QComboBox()
        self.cmb_attr_mode.addItem("Rentang Numerik Inklusif (Min ≤ nilai ≤ Maks)", "numeric_range")
        self.cmb_attr_mode.addItem("Pencocokan Nilai Teks / Kategori", "text_match")
        self.cmb_attr_mode.currentIndexChanged.connect(self._on_attr_mode_changed)

        self.spn_attr_min = QDoubleSpinBox()
        self.spn_attr_min.setRange(-1e12, 1e12)
        self.spn_attr_min.setDecimals(2)
        self.spn_attr_min.setValue(10000.0)
        self.spn_attr_min.setMinimumWidth(120)

        self.spn_attr_max = QDoubleSpinBox()
        self.spn_attr_max.setRange(-1e12, 1e12)
        self.spn_attr_max.setDecimals(2)
        self.spn_attr_max.setValue(20000.0)
        self.spn_attr_max.setMinimumWidth(120)

        self.txt_attr_vals = QLineEdit()
        self.txt_attr_vals.setPlaceholderText("Nilai dipisahkan koma…")
        self.txt_attr_vals.setVisible(False)

        g3.addWidget(QLabel("Atribut:"), 0, 0)
        g3.addWidget(self.cmb_attr_col, 0, 1)
        g3.addWidget(QLabel("Jenis Filter:"), 0, 2)
        g3.addWidget(self.cmb_attr_mode, 0, 3)
        self.lbl_min_cap = QLabel("Batas Minimum (Inklusif):")
        self.lbl_max_cap = QLabel("Batas Maksimum (Inklusif):")
        g3.addWidget(self.lbl_min_cap, 1, 0)
        g3.addWidget(self.spn_attr_min, 1, 1)
        g3.addWidget(self.lbl_max_cap, 1, 2)
        g3.addWidget(self.spn_attr_max, 1, 3)
        g3.addWidget(self.txt_attr_vals, 1, 1, 1, 3)
        g3.setColumnStretch(3, 1)
        self.param_stack.addWidget(p3)

        # 4. Case Activity Filter
        p4 = QWidget()
        g4 = QHBoxLayout(p4)
        g4.setContentsMargins(4, 2, 4, 2)
        g4.setSpacing(10)
        g4.addWidget(QLabel("Aktivitas Target pada Case:"))
        self.cmb_case_act = QComboBox()
        self.cmb_case_act.setMinimumWidth(220)
        g4.addWidget(self.cmb_case_act)
        self.cmb_case_act_retain = QComboBox()
        self.cmb_case_act_retain.addItem("Pertahankan case yang MENGANDUNG aktivitas ini (semua event utuh)", True)
        self.cmb_case_act_retain.addItem("Pertahankan case yang TIDAK mengandung aktivitas ini", False)
        g4.addWidget(self.cmb_case_act_retain)
        g4.addStretch()
        self.param_stack.addWidget(p4)

        # 5. Start & End Activity Filter
        p5 = QWidget()
        g5 = QHBoxLayout(p5)
        g5.setContentsMargins(4, 2, 4, 2)
        g5.setSpacing(10)
        g5.addWidget(QLabel("Start Activity (Awal Case):"))
        self.cmb_start_act = QComboBox()
        self.cmb_start_act.setMinimumWidth(200)
        g5.addWidget(self.cmb_start_act)
        g5.addWidget(QLabel("End Activity (Akhir Case):"))
        self.cmb_end_act = QComboBox()
        self.cmb_end_act.setMinimumWidth(200)
        g5.addWidget(self.cmb_end_act)
        g5.addStretch()
        self.param_stack.addWidget(p5)

        # 6. Timeframe Filter
        p6 = QWidget()
        g6 = QGridLayout(p6)
        g6.setContentsMargins(4, 2, 4, 2)
        g6.setHorizontalSpacing(10)
        g6.setVerticalSpacing(6)

        self.cmb_time_scope = QComboBox()
        self.cmb_time_scope.addItem(
            "Case dimulai pada periode ini (event pertama, pertahankan semua event)",
            "case_start",
        )
        self.cmb_time_scope.addItem("Seluruh event case berada di dalam periode ini", "case_contained")
        self.cmb_time_scope.addItem("Hanya event di dalam periode ini (level event)", "events")

        self.cmb_time_tz = QComboBox()
        self.cmb_time_tz.addItem("Zona Waktu Asli Berkas XES", True)
        self.cmb_time_tz.addItem("UTC (Coordinated Universal Time)", False)

        self.cmb_quick_month = QComboBox()
        self.cmb_quick_month.setMinimumWidth(150)
        self.cmb_quick_month.currentIndexChanged.connect(self._on_quick_month_picked)

        self.txt_time_start = QLineEdit("2011-11-01 00:00:00")
        self.txt_time_end = QLineEdit("2011-11-30 23:59:59")

        g6.addWidget(QLabel("Mode Cakupan:"), 0, 0)
        g6.addWidget(self.cmb_time_scope, 0, 1, 1, 3)
        g6.addWidget(QLabel("Zona Waktu:"), 0, 4)
        g6.addWidget(self.cmb_time_tz, 0, 5)

        g6.addWidget(QLabel("Pilih Bulan Cepat:"), 1, 0)
        g6.addWidget(self.cmb_quick_month, 1, 1)
        g6.addWidget(QLabel("Mulai:"), 1, 2)
        g6.addWidget(self.txt_time_start, 1, 3)
        g6.addWidget(QLabel("Sampai:"), 1, 4)
        g6.addWidget(self.txt_time_end, 1, 5)
        g6.setColumnStretch(3, 1)
        g6.setColumnStretch(5, 1)
        self.param_stack.addWidget(p6)

        # 7. Top-K Process Variant Filter
        p7 = QWidget()
        g7 = QHBoxLayout(p7)
        g7.setContentsMargins(4, 2, 4, 2)
        g7.setSpacing(10)
        g7.addWidget(QLabel("Ambil Top-K Process Variant dengan Frekuensi Tertinggi:"))
        self.spn_top_k = QSpinBox()
        self.spn_top_k.setRange(1, 50000)
        self.spn_top_k.setValue(5)
        self.spn_top_k.setSuffix(" process variant teratas")
        self.spn_top_k.setMinimumWidth(190)
        g7.addWidget(self.spn_top_k)
        g7.addStretch()
        self.param_stack.addWidget(p7)

    # ==================== RESULT TABS (4 VIEWS) ====================

    def _build_result_tabs(self) -> None:
        # Tab 0: Full Filtered Event Log Table
        self._event_model = DataFrameTableModel(parent=self)
        self.tbl_events = QTableView()
        self.tbl_events.setModel(self._event_model)
        self.tbl_events.setSortingEnabled(True)
        self.tbl_events.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.result_stack.addWidget(self.tbl_events)

        # Tab 1: Activity Breakdown + Disappeared Activities + Dynamic Case Evidence Inspector
        tab_ev = QWidget()
        ev_lay = QVBoxLayout(tab_ev)
        ev_lay.setContentsMargins(12, 10, 12, 10)
        ev_lay.setSpacing(10)

        # Top split: Left = Dynamic Case Activity / Timeframe Query Inspector | Right = Activity Summary & Disappeared Activities
        ev_split = QSplitter(Qt.Orientation.Horizontal)

        # Left Inspector Card: Dynamic Case Evidence Query
        q_card = QFrame()
        q_card.setProperty("card", "true")
        q_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ql = QVBoxLayout(q_card)
        ql.setContentsMargins(12, 10, 12, 10)
        ql.setSpacing(8)

        q_hdr = QLabel("Inspektor Bukti Analisis Case pada Hasil Filtering")
        q_hdr.setProperty("role", "sectionTitle")
        ql.addWidget(q_hdr)

        q_bar = QHBoxLayout()
        q_bar.setSpacing(6)
        self.cmb_query_mode = QComboBox()
        self.cmb_query_mode.addItem("Case MENGANDUNG aktivitas:", "contain")
        self.cmb_query_mode.addItem("Case TIDAK mengandung aktivitas:", "not_contain")
        self.cmb_query_mode.addItem("Case dengan event SETELAH batas periode filter", "after_time")
        self.cmb_query_mode.currentIndexChanged.connect(self._refresh_evidence_query)

        self.cmb_query_act = QComboBox()
        self.cmb_query_act.setMinimumWidth(170)
        self.cmb_query_act.currentIndexChanged.connect(self._refresh_evidence_query)

        q_bar.addWidget(self.cmb_query_mode)
        q_bar.addWidget(self.cmb_query_act, stretch=1)
        ql.addLayout(q_bar)

        self.lbl_query_answer = QLabel("Jalankan filter terlebih dahulu untuk memeriksa bukti analisis.")
        self.lbl_query_answer.setStyleSheet(
            f"background: #EDF4FC; border: 1px solid {COLORS['disco_blue']}; "
            "border-radius: 4px; padding: 8px 10px; font-size: 12.5px; font-weight: 600; color: #1B365D;"
        )
        self.lbl_query_answer.setWordWrap(True)
        self.lbl_query_answer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ql.addWidget(self.lbl_query_answer)

        self.txt_query_cids = QLineEdit()
        self.txt_query_cids.setReadOnly(True)
        self.txt_query_cids.setPlaceholderText("Daftar Case ID bukti akan tampil di sini (dapat disalin)…")
        self.txt_query_cids.setStyleSheet(
            f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace; font-size:11.5px; background:#FAFAFA;"
        )
        ql.addWidget(self.txt_query_cids)

        self._query_cases_model = DataFrameTableModel(parent=self)
        self.tbl_query_cases = QTableView()
        self.tbl_query_cases.setModel(self._query_cases_model)
        self.tbl_query_cases.setSortingEnabled(True)
        self.tbl_query_cases.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        ql.addWidget(self.tbl_query_cases, stretch=1)
        ev_split.addWidget(q_card)

        # Right Card: Disappeared Activities Banner + Filtered Activity Distribution Table
        act_card = QFrame()
        act_card.setProperty("card", "true")
        act_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        al = QVBoxLayout(act_card)
        al.setContentsMargins(12, 10, 12, 10)
        al.setSpacing(8)

        a_hdr = QLabel("Distribusi Aktivitas & Aktivitas yang Tidak Lagi Muncul")
        a_hdr.setProperty("role", "sectionTitle")
        al.addWidget(a_hdr)

        self.lbl_disappeared = QLabel("Belum ada data perbandingan aktivitas.")
        self.lbl_disappeared.setProperty("role", "notesBox")
        self.lbl_disappeared.setWordWrap(True)
        self.lbl_disappeared.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        al.addWidget(self.lbl_disappeared)

        self._disappeared_model = DataFrameTableModel(parent=self)
        self.tbl_disappeared = QTableView()
        self.tbl_disappeared.setModel(self._disappeared_model)
        self.tbl_disappeared.setMaximumHeight(105)
        self.tbl_disappeared.setVisible(False)
        al.addWidget(self.tbl_disappeared)

        self._act_sum_model = DataFrameTableModel(parent=self)
        self.tbl_act_sum = QTableView()
        self.tbl_act_sum.setModel(self._act_sum_model)
        self.tbl_act_sum.setSortingEnabled(True)
        self.tbl_act_sum.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        al.addWidget(self.tbl_act_sum, stretch=1)
        ev_split.addWidget(act_card)
        ev_split.setSizes([520, 520])

        ev_lay.addWidget(ev_split, stretch=1)
        self.result_stack.addWidget(tab_ev)

        # Tab 2: Filtered Cases Table
        self._cases_model = DataFrameTableModel(parent=self)
        self.tbl_cases = QTableView()
        self.tbl_cases.setModel(self._cases_model)
        self.tbl_cases.setSortingEnabled(True)
        self.tbl_cases.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.result_stack.addWidget(self.tbl_cases)

        # Tab 3: Filtered Process Variants Table
        self._variants_model = DataFrameTableModel(parent=self)
        self.tbl_variants = QTableView()
        self.tbl_variants.setModel(self._variants_model)
        self.tbl_variants.setSortingEnabled(True)
        self.tbl_variants.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.result_stack.addWidget(self.tbl_variants)

    # ==================== SOURCE LOG & WIDGET SYNC ====================

    def _active_source_log(self) -> EventLogData | None:
        if self.cmb_source_log.currentData() == "OVERRIDE" and self._override_source_log is not None:
            return self._override_source_log
        return self._main_log

    def set_log(self, log: EventLogData) -> None:
        self._main_log = log
        self._override_source_log = None
        self._rebuild_source_combo()
        self._populate_controls_from_source(log)
        self.clear_filter_output()
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)

    def clear_log(self) -> None:
        self._main_log = None
        self._override_source_log = None
        self.clear_filter_output()
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def set_busy(self, busy: bool) -> None:
        has_src = self._active_source_log() is not None
        self.btn_apply.setEnabled((not busy) and has_src)
        self.btn_pick_sublog.setEnabled(not busy)
        self.cmb_source_log.setEnabled(not busy)
        self.btn_save_xes.setEnabled(
            (not busy)
            and self._current_output is not None
            and self._current_output.filtered_log is not None
        )

    def _rebuild_source_combo(self) -> None:
        self.cmb_source_log.blockSignals(True)
        self.cmb_source_log.clear()
        if self._main_log is not None:
            self.cmb_source_log.addItem(
                f"Event Log Utama: {self._main_log.file_name}",
                "MAIN",
            )
        if self._override_source_log is not None:
            self.cmb_source_log.addItem(
                f"Sublog XES: {self._override_source_log.file_name}",
                "OVERRIDE",
            )
            self.cmb_source_log.setCurrentIndex(1)
        self.cmb_source_log.blockSignals(False)
        self._update_source_pill()

    def _update_source_pill(self) -> None:
        src = self._active_source_log()
        if src is None:
            self.lbl_src_stats.setText("")
            return
        self.lbl_src_stats.setText(
            f"{format_int_id(src.total_cases)} case · {format_int_id(src.total_events)} event · "
            f"{format_int_id(src.total_activities)} akt. · {format_int_id(src.total_variants)} varian"
        )

    def _on_source_combo_changed(self) -> None:
        src = self._active_source_log()
        self._update_source_pill()
        if src is not None:
            self._populate_controls_from_source(src)
            self.clear_filter_output()

    def _browse_override_source_xes(self) -> None:
        base_dir = (
            os.path.dirname(self._main_log.file_path)
            if (self._main_log and self._main_log.file_path)
            else os.getcwd()
        )
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih Sublog XES untuk Sumber Filter (mis. BPIC2012_A.xes)",
            base_dir,
            "XES Event Log (*.xes *.xes.gz)",
        )
        if not path:
            return
        try:
            sub = load_xes_file(path)
            self._override_source_log = sub
            self._rebuild_source_combo()
            self._populate_controls_from_source(sub)
            self.clear_filter_output()
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Memuat Sublog XES", str(exc))

    def _populate_controls_from_source(self, log: EventLogData) -> None:
        df = log.df
        acts = sorted(df["concept:name"].astype(str).unique().tolist())

        # Manual activity list
        self.list_act_manual.clear()
        for a in acts:
            item = QListWidgetItem(a)
            self.list_act_manual.addItem(item)

        # Lifecycle dropdown
        self.cmb_lifecycle.clear()
        if "lifecycle:transition" in df.columns:
            lcs = sorted(df["lifecycle:transition"].dropna().astype(str).unique().tolist())
            for lc in lcs:
                self.cmb_lifecycle.addItem(lc, lc)
            idx_comp = self.cmb_lifecycle.findData("COMPLETE")
            if idx_comp >= 0:
                self.cmb_lifecycle.setCurrentIndex(idx_comp)
        else:
            self.cmb_lifecycle.addItem("(Tidak tersedia)", "")

        # Attribute columns (prioritize domain attributes like case:AMOUNT_REQ)
        self.cmb_attr_col.clear()
        core_skip = {"case:concept:name", "concept:name", "time:timestamp"}
        attr_cols = [c for c in df.columns if not str(c).startswith("_") and c not in core_skip]
        for c in attr_cols:
            disp = f"{c} (Case Attribute)" if str(c).startswith("case:") else str(c)
            self.cmb_attr_col.addItem(disp, str(c))
        for i in range(self.cmb_attr_col.count()):
            if "amount_req" in str(self.cmb_attr_col.itemData(i)).lower():
                self.cmb_attr_col.setCurrentIndex(i)
                break

        # Case activity dropdown
        self.cmb_case_act.clear()
        for a in acts:
            self.cmb_case_act.addItem(a, a)
        idx_app = self.cmb_case_act.findData("A_APPROVED")
        if idx_app >= 0:
            self.cmb_case_act.setCurrentIndex(idx_app)

        # Start & End activity dropdowns (populate with actual observed start/end counts)
        cd = log.case_durations_df
        start_vc = cd["first_activity"].astype(str).value_counts().to_dict()
        end_vc = cd["last_activity"].astype(str).value_counts().to_dict()

        self.cmb_start_act.clear()
        self.cmb_start_act.addItem("(Semua Start Activity)", "")
        for a, cnt in sorted(start_vc.items(), key=lambda x: (-x[1], x[0])):
            self.cmb_start_act.addItem(f"{a} ({format_int_id(int(cnt))} case)", a)
        idx_sub = self.cmb_start_act.findData("A_SUBMITTED")
        if idx_sub >= 0:
            self.cmb_start_act.setCurrentIndex(idx_sub)

        self.cmb_end_act.clear()
        self.cmb_end_act.addItem("(Semua End Activity)", "")
        for a, cnt in sorted(end_vc.items(), key=lambda x: (-x[1], x[0])):
            self.cmb_end_act.addItem(f"{a} ({format_int_id(int(cnt))} case)", a)
        idx_dec = self.cmb_end_act.findData("A_DECLINED")
        if idx_dec >= 0:
            self.cmb_end_act.setCurrentIndex(idx_dec)

        # Quick month picker from original wall-clock timestamps
        self.cmb_quick_month.blockSignals(True)
        self.cmb_quick_month.clear()
        self.cmb_quick_month.addItem("(Input tanggal manual)", "")
        wall_ts = compute_original_wall_timestamps(df)
        if not wall_ts.empty:
            ym_periods = wall_ts.dt.to_period("M").unique()
            ym_sorted = sorted(str(p) for p in ym_periods if str(p) != "NaT")
            month_names_id = {
                1: "Januari", 2: "Februari", 3: "Maret", 4: "April",
                5: "Mei", 6: "Juni", 7: "Juli", 8: "Agustus",
                9: "September", 10: "Oktober", 11: "November", 12: "Desember",
            }
            for ym in ym_sorted:
                y_str, m_str = ym.split("-")
                y_i, m_i = int(y_str), int(m_str)
                self.cmb_quick_month.addItem(f"{month_names_id.get(m_i, m_str)} {y_i}", ym)
            idx_nov11 = self.cmb_quick_month.findData("2011-11")
            if idx_nov11 >= 0:
                self.cmb_quick_month.setCurrentIndex(idx_nov11)
                self.txt_time_start.setText("2011-11-01 00:00:00")
                self.txt_time_end.setText("2011-11-30 23:59:59")
            elif ym_sorted:
                first_ym = ym_sorted[0]
                y_i, m_i = map(int, first_ym.split("-"))
                last_d = calendar.monthrange(y_i, m_i)[1]
                self.txt_time_start.setText(f"{y_i:04d}-{m_i:02d}-01 00:00:00")
                self.txt_time_end.setText(f"{y_i:04d}-{m_i:02d}-{last_d:02d} 23:59:59")
        self.cmb_quick_month.blockSignals(False)

        # Evidence query activity dropdown (includes all activities from source log)
        self.cmb_query_act.blockSignals(True)
        self.cmb_query_act.clear()
        for a in acts:
            self.cmb_query_act.addItem(a, a)
        self.cmb_query_act.blockSignals(False)

        self.spn_top_k.setMaximum(max(1, log.total_variants))

    # ==================== UI HANDLERS ====================

    def _switch_filter_mode(self, fkey: str, stack_idx: int) -> None:
        self._selected_filter = fkey
        self.param_stack.setCurrentIndex(stack_idx)
        for k, b in self._side_btns.items():
            b.setChecked(k == fkey)

    def _switch_result_tab(self, idx: int) -> None:
        self.result_stack.setCurrentIndex(idx)
        for i, b in enumerate(self._res_tab_btns):
            b.setChecked(i == idx)
        self.search_box.setVisible(idx in (0, 2, 3))
        self._apply_table_search()

    def _on_act_mode_changed(self) -> None:
        is_manual = self.cmb_act_mode.currentData() == "exact_list"
        self.lbl_act_val.setVisible(not is_manual)
        self.txt_act_pattern.setVisible(not is_manual)
        self.list_act_manual.setVisible(is_manual)

    def _on_attr_mode_changed(self) -> None:
        is_num = self.cmb_attr_mode.currentData() == "numeric_range"
        self.lbl_min_cap.setVisible(is_num)
        self.lbl_max_cap.setVisible(is_num)
        self.spn_attr_min.setVisible(is_num)
        self.spn_attr_max.setVisible(is_num)
        self.txt_attr_vals.setVisible(not is_num)

    def _on_quick_month_picked(self) -> None:
        ym = str(self.cmb_quick_month.currentData() or "")
        if not ym or "-" not in ym:
            return
        y_i, m_i = map(int, ym.split("-"))
        last_day = calendar.monthrange(y_i, m_i)[1]
        self.txt_time_start.setText(f"{y_i:04d}-{m_i:02d}-01 00:00:00")
        self.txt_time_end.setText(f"{y_i:04d}-{m_i:02d}-{last_day:02d} 23:59:59")

    def _apply_table_search(self) -> None:
        q = self.search_box.text()
        idx = self.result_stack.currentIndex()
        if idx == 0:
            self._event_model.set_search_text(q)
        elif idx == 2:
            self._cases_model.set_search_text(q)
        elif idx == 3:
            self._variants_model.set_search_text(q)

    def _emit_apply_filter(self) -> None:
        src = self._active_source_log()
        if src is None:
            return

        fk = self._selected_filter
        params: dict[str, Any] = {}
        if fk == "activity":
            mode = str(self.cmb_act_mode.currentData())
            sel_acts = [it.text() for it in self.list_act_manual.selectedItems()]
            params = {
                "match_mode": mode,
                "pattern": self.txt_act_pattern.text(),
                "selected_activities": sel_acts,
                "retain": True,
            }
        elif fk == "lifecycle":
            lc_val = str(self.cmb_lifecycle.currentData() or "")
            if not lc_val:
                QMessageBox.warning(self, "Lifecycle Tidak Tersedia", "Log ini tidak memiliki atribut lifecycle:transition.")
                return
            params = {
                "lifecycles": [lc_val],
                "retain": bool(self.cmb_lc_retain.currentData()),
            }
        elif fk == "attribute":
            col = str(self.cmb_attr_col.currentData() or "")
            if not col:
                QMessageBox.warning(self, "Atribut Kosong", "Tidak ada atribut tambahan pada event log ini.")
                return
            params = {
                "attribute_name": col,
                "mode": str(self.cmb_attr_mode.currentData()),
                "min_value": float(self.spn_attr_min.value()),
                "max_value": float(self.spn_attr_max.value()),
                "text_query": self.txt_attr_vals.text(),
                "level": "case" if col.startswith("case:") else "event",
            }
        elif fk == "case_activity":
            act = str(self.cmb_case_act.currentData() or "")
            params = {
                "activities": [act] if act else [],
                "retain": bool(self.cmb_case_act_retain.currentData()),
            }
        elif fk == "start_end":
            st_a = str(self.cmb_start_act.currentData() or "")
            en_a = str(self.cmb_end_act.currentData() or "")
            if not st_a and not en_a:
                QMessageBox.warning(self, "Pilih Aktivitas", "Pilih minimal Start Activity atau End Activity.")
                return
            params = {
                "start_activities": [st_a] if st_a else None,
                "end_activities": [en_a] if en_a else None,
            }
        elif fk == "timeframe":
            params = {
                "start_dt_str": self.txt_time_start.text(),
                "end_dt_str": self.txt_time_end.text(),
                "scope": str(self.cmb_time_scope.currentData()),
                "use_original_timezone": bool(self.cmb_time_tz.currentData()),
            }
        elif fk == "variant_top_k":
            params = {"top_k": int(self.spn_top_k.value())}

        self.run_filter_requested.emit(src, fk, params)

    # ==================== POPULATE FILTER RESULTS ====================

    def clear_filter_output(self) -> None:
        self._current_output = None
        self.btn_save_xes.setEnabled(False)
        self.lbl_elapsed.setText("Siap memfilter")
        for _k, (v_lbl, s_lbl) in self._kpi_cards.items():
            v_lbl.setText("—")
            s_lbl.setText("Jalankan filter untuk melihat hasil")
        self.lbl_rule_banner.setText("Belum ada filter aktif — pilih parameter di atas lalu klik 'Terapkan Filter'.")
        self._event_model.set_dataframe(pd.DataFrame())
        self._act_sum_model.set_dataframe(pd.DataFrame())
        self._disappeared_model.set_dataframe(pd.DataFrame())
        self.tbl_disappeared.setVisible(False)
        self._cases_model.set_dataframe(pd.DataFrame())
        self._variants_model.set_dataframe(pd.DataFrame())
        self._query_cases_model.set_dataframe(pd.DataFrame())
        self.lbl_disappeared.setText("Belum ada data perbandingan aktivitas.")
        self.lbl_query_answer.setText("Jalankan filter terlebih dahulu untuk memeriksa bukti analisis.")
        self.txt_query_cids.clear()

    def set_filter_output(self, out: FilterOutput) -> None:
        self._current_output = out
        self.btn_save_xes.setEnabled(out.filtered_log is not None and out.event_count > 0)
        self.lbl_elapsed.setText(f"Selesai dalam {format_float_id(out.elapsed_seconds, 2)} dtk")

        pct_c = (out.case_count / out.source_case_count * 100.0) if out.source_case_count > 0 else 0.0
        pct_e = (out.event_count / out.source_event_count * 100.0) if out.source_event_count > 0 else 0.0

        self._kpi_cards["cases"][0].setText(format_int_id(out.case_count))
        self._kpi_cards["cases"][1].setText(
            f"{format_float_id(pct_c, 2)}% dari {format_int_id(out.source_case_count)} case ({out.source_file_name})"
        )

        self._kpi_cards["events"][0].setText(format_int_id(out.event_count))
        self._kpi_cards["events"][1].setText(
            f"{format_float_id(pct_e, 2)}% dari {format_int_id(out.source_event_count)} event"
        )

        self._kpi_cards["activities"][0].setText(format_int_id(out.unique_activity_count))
        self._kpi_cards["activities"][1].setText(
            f"Dari {format_int_id(out.source_activity_count)} aktivitas ({len(out.disappeared_activities)} tidak muncul)"
        )

        self._kpi_cards["variants"][0].setText(format_int_id(out.variant_count))
        self._kpi_cards["variants"][1].setText(
            f"Dari {format_int_id(out.source_variant_count)} process variant awal"
        )

        self.lbl_rule_banner.setText(
            f"[{out.filter_title}] Sumber: {out.source_file_name}  ·  {out.rule_summary}\n"
            f"Operasi PM4Py: {out.pm4py_call}"
        )

        self._res_tab_btns[0].setText(f"Data Event Log ({format_int_id(out.event_count)})")
        self._res_tab_btns[1].setText("Analisis Aktivitas && Bukti Case")
        self._res_tab_btns[2].setText(f"Daftar Case ({format_int_id(out.case_count)})")
        self._res_tab_btns[3].setText(f"Process Variants ({format_int_id(out.variant_count)})")

        self._event_model.set_dataframe(out.event_table_df)
        configure_fast_table(self.tbl_events, self._event_model)

        self._act_sum_model.set_dataframe(out.activity_summary_df)
        configure_fast_table(self.tbl_act_sum, self._act_sum_model)

        self._cases_model.set_dataframe(out.cases_summary_df)
        configure_fast_table(self.tbl_cases, self._cases_model)

        self._variants_model.set_dataframe(out.variants_summary_df)
        configure_fast_table(self.tbl_variants, self._variants_model)

        # Disappeared activities summary
        if out.disappeared_activities:
            names_str = ", ".join(out.disappeared_activities)
            self.lbl_disappeared.setText(
                f"Aktivitas yang TIDAK lagi muncul setelah filtering ({len(out.disappeared_activities)} aktivitas): "
                f"{names_str}"
            )
            self._disappeared_model.set_dataframe(out.disappeared_activity_details)
            configure_fast_table(self.tbl_disappeared, self._disappeared_model)
            self.tbl_disappeared.setVisible(True)
        else:
            self.lbl_disappeared.setText(
                f"Seluruh {out.source_activity_count} aktivitas dari log sumber masih muncul pada hasil filtering."
            )
            self.tbl_disappeared.setVisible(False)

        # Smart default selection for the Dynamic Evidence Inspector (still 100% user-changeable!)
        self.cmb_query_mode.blockSignals(True)
        self.cmb_query_act.blockSignals(True)
        if out.filter_key == "timeframe" and "after_end_case_count" in out.extra_diagnostics:
            self.cmb_query_mode.setCurrentIndex(2)  # "after_time"
        elif out.filter_key == "case_activity":
            self.cmb_query_mode.setCurrentIndex(1)  # "not_contain"
            idx_oa = self.cmb_query_act.findData("O_ACCEPTED")
            if idx_oa >= 0:
                self.cmb_query_act.setCurrentIndex(idx_oa)
        else:
            self.cmb_query_mode.setCurrentIndex(0)  # "contain"
            preferred = {
                "activity": "A_CANCELLED",
                "attribute": "A_APPROVED",
                "start_end": "A_PREACCEPTED",
                "variant_top_k": "A_DECLINED",
            }.get(out.filter_key, "")
            if preferred:
                idx_p = self.cmb_query_act.findData(preferred)
                if idx_p >= 0:
                    self.cmb_query_act.setCurrentIndex(idx_p)
        self.cmb_query_mode.blockSignals(False)
        self.cmb_query_act.blockSignals(False)
        self._refresh_evidence_query()

    def _refresh_evidence_query(self) -> None:
        out = self._current_output
        q_mode = str(self.cmb_query_mode.currentData() or "contain")
        self.cmb_query_act.setEnabled(q_mode != "after_time")

        if out is None or out.filtered_log is None:
            self.lbl_query_answer.setText("Jalankan filter terlebih dahulu untuk memeriksa bukti analisis.")
            self.txt_query_cids.clear()
            self._query_cases_model.set_dataframe(pd.DataFrame())
            return

        if q_mode == "after_time":
            diag = out.extra_diagnostics
            if "after_end_case_count" not in diag:
                self.lbl_query_answer.setText(
                    "Mode bukti 'Event setelah batas periode' tersedia ketika menjalankan Timeframe Filter."
                )
                self.txt_query_cids.clear()
                self._query_cases_model.set_dataframe(pd.DataFrame())
                return
            cnt = int(diag["after_end_case_count"])
            tot = out.case_count
            pct = (cnt / tot * 100.0) if tot > 0 else 0.0
            cids = list(diag.get("after_end_case_ids", []))
            cdf = diag.get("after_end_cases_df", pd.DataFrame())
            self.lbl_query_answer.setText(
                f"Dari {format_int_id(tot)} case hasil Timeframe Filter, terdapat "
                f"{format_int_id(cnt)} case ({format_float_id(pct, 2)}%) yang memiliki event "
                f"SETELAH {diag.get('t_end_str', '')} ({diag.get('tz_label', '')})."
            )
            preview_ids = ", ".join(cids[:40]) + (f" … (+{len(cids) - 40} lainnya)" if len(cids) > 40 else "")
            self.txt_query_cids.setText(preview_ids if cids else "(Tidak ada case)")
            self._query_cases_model.set_dataframe(cdf)
            configure_fast_table(self.tbl_query_cases, self._query_cases_model)
            return

        act = str(self.cmb_query_act.currentData() or "")
        must_contain = q_mode == "contain"
        q_res = query_cases_by_activity(out, act, must_contain=must_contain)
        verb = "MENGANDUNG" if must_contain else "TIDAK mengandung"
        self.lbl_query_answer.setText(
            f"Case yang {verb} '{act}': {format_int_id(q_res.matched_cases)} dari "
            f"{format_int_id(q_res.total_cases)} case ({format_float_id(q_res.percentage, 2)}% / "
            f"{format_float_id(q_res.percentage, 4)}%)  ·  Total event '{act}': {format_int_id(q_res.activity_event_count)}"
        )
        if q_res.case_ids:
            if len(q_res.case_ids) <= 50:
                self.txt_query_cids.setText("Case ID: " + ", ".join(q_res.case_ids))
            else:
                self.txt_query_cids.setText(
                    "Contoh Case ID: "
                    + ", ".join(q_res.case_ids[:30])
                    + f" … (+{len(q_res.case_ids) - 30} case lainnya)"
                )
        else:
            self.txt_query_cids.setText("(0 case)")

        self._query_cases_model.set_dataframe(q_res.cases_df)
        configure_fast_table(self.tbl_query_cases, self._query_cases_model)

    # ==================== SAVE SUBLOG TO XES ====================

    def _save_sublog_xes_dialog(self) -> None:
        if self._current_output is None or self._current_output.filtered_log is None:
            return
        src = self._active_source_log()
        base_dir = (
            os.path.dirname(src.file_path)
            if (src and src.file_path and os.path.exists(os.path.dirname(src.file_path)))
            else os.getcwd()
        )
        default_name = "BPIC2012_A.xes" if self._current_output.filter_key == "activity" else "filtered_sublog.xes"
        default_path = os.path.join(base_dir, default_name)

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Sublog Hasil Filtering ke XES",
            default_path,
            "XES Event Log (*.xes);;Compressed XES (*.xes.gz)",
        )
        if not path:
            return
        try:
            saved_path = export_sublog_xes(self._current_output.filtered_log, path)
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("Sublog XES Berhasil Disimpan")
            msg.setText(
                f"Sublog hasil filtering ({format_int_id(self._current_output.case_count)} case, "
                f"{format_int_id(self._current_output.event_count)} event) berhasil disimpan ke:\n{saved_path}"
            )
            btn_keep = msg.addButton("OK (Pertahankan Log Asli)", QMessageBox.ButtonRole.AcceptRole)
            btn_load_main = msg.addButton(
                "Muat sebagai Event Log Utama", QMessageBox.ButtonRole.ActionRole
            )
            msg.setDefaultButton(btn_keep)
            msg.exec()
            if msg.clickedButton() == btn_load_main:
                self.activate_sublog_requested.emit(saved_path)
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Menyimpan Sublog XES", str(exc))


def execute_filter_task(source_log: EventLogData, filter_key: str, params: dict[str, Any]) -> FilterOutput:
    """Worker-friendly dispatcher for executing any of the 7 general-purpose filters."""
    if filter_key == "activity":
        return filter_by_activity(
            source_log,
            match_mode=params.get("match_mode", "prefix"),
            pattern=params.get("pattern", "A_"),
            selected_activities=params.get("selected_activities"),
            retain=bool(params.get("retain", True)),
        )
    if filter_key == "lifecycle":
        return filter_by_lifecycle(
            source_log,
            lifecycles=params.get("lifecycles", ["COMPLETE"]),
            retain=bool(params.get("retain", True)),
        )
    if filter_key == "attribute":
        return filter_by_attribute(
            source_log,
            attribute_name=params.get("attribute_name", "case:AMOUNT_REQ"),
            mode=params.get("mode", "numeric_range"),
            min_value=float(params.get("min_value", 10000.0)),
            max_value=float(params.get("max_value", 20000.0)),
            text_query=str(params.get("text_query", "")),
            level=str(params.get("level", "case")),
        )
    if filter_key == "case_activity":
        return filter_by_case_activity(
            source_log,
            activities=params.get("activities", ["A_APPROVED"]),
            retain=bool(params.get("retain", True)),
        )
    if filter_key == "start_end":
        return filter_by_start_end_activities(
            source_log,
            start_activities=params.get("start_activities"),
            end_activities=params.get("end_activities"),
        )
    if filter_key == "timeframe":
        return filter_by_timeframe(
            source_log,
            start_dt_str=str(params.get("start_dt_str", "2011-11-01 00:00:00")),
            end_dt_str=str(params.get("end_dt_str", "2011-11-30 23:59:59")),
            scope=str(params.get("scope", "case_start")),
            use_original_timezone=bool(params.get("use_original_timezone", True)),
        )
    if filter_key == "variant_top_k":
        return filter_by_top_variants(
            source_log,
            top_k=int(params.get("top_k", 5)),
        )
    raise ValueError(f"Jenis filter tidak dikenal: {filter_key}")
