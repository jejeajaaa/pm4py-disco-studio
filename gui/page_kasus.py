"""F07: Authentic Fluxicon Disco Cases View (Variants | Cases | Glossy Timeline + Red Band + Graph/Table)."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.engine import QUESTION_META, QUESTION_ORDER
from core.models import AnalysisResult, EventLogData, format_float_id, format_int_id
from gui.disco_charts import DiscoBlackChartWidget, DiscoCaseFlowView
from gui.icons import make_mono_icon
from gui.style import COLORS, wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table, format_trace_for_display


class KasusPage(QWidget):
    """Fluxicon Disco 'Cases' View matching reference screenshots 1 & 7."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._results: dict[str, AnalysisResult] = {}
        self._current_case_id: str | None = None
        self._active_triggers: dict[str, set[int]] = {}
        self._variant_cases_map: dict[str, list[str]] = {}
        self._timeline_labels: list[str] = []
        self._timeline_counts: list[float] = []
        self._log_min_ts_ns: int = 0
        self._log_max_ts_ns: int = 1

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.empty_label = QLabel(
            "Belum ada berkas event log aktif.\nKlik ikon folder di pojok kiri atas untuk membuka berkas XES."
        )
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.content = QWidget()
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        root.addWidget(self.content)

        # ---- Top Slim Sub-Bar (Source Filter + Search Pill) ----
        top_bar = QFrame()
        top_bar.setObjectName("discoSubHeader")
        top_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        top_bar.setFixedHeight(36)
        bar = QHBoxLayout(top_bar)
        bar.setContentsMargins(12, 0, 12, 0)
        bar.setSpacing(10)

        lbl_src = QLabel("Source:")
        lbl_src.setProperty("role", "muted")
        self.cmb_source = QComboBox()
        self.cmb_source.setMinimumWidth(220)
        self.cmb_source.currentIndexChanged.connect(self._on_source_changed)

        self.lbl_count = QLabel("0 cases")
        self.lbl_count.setProperty("role", "countPill")

        self.chk_extra_attrs = QCheckBox("Tampilkan semua atribut XES (Table)")
        self.chk_extra_attrs.toggled.connect(self._reload_current_trace)

        self.search_input = QLineEdit()
        self.search_input.setProperty("discoSearch", "true")
        self.search_input.setPlaceholderText("search...")
        self.search_input.setFixedWidth(200)
        self.search_input.textChanged.connect(self._on_search)

        bar.addWidget(lbl_src)
        bar.addWidget(self.cmb_source)
        bar.addWidget(self.lbl_count)
        bar.addStretch()
        bar.addWidget(self.chk_extra_attrs)
        bar.addWidget(self.search_input)
        lay.addWidget(top_bar)

        # ---- 3-Column Disco Splitter: Variants | Cases | Case Detail (Timeline + Graph/Table) ----
        self.split = QSplitter(Qt.Orientation.Horizontal)

        # Column 1: Variants List
        self.variant_pane = QFrame()
        self.variant_pane.setStyleSheet("QFrame { background: #E6E6E6; border-right: 1px solid #B8B8B8; }")
        vp_lay = QVBoxLayout(self.variant_pane)
        vp_lay.setContentsMargins(0, 0, 0, 0)
        vp_lay.setSpacing(0)

        self.lbl_var_hdr = QLabel("Variants (0)")
        self.lbl_var_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_var_hdr.setFixedHeight(24)
        self.lbl_var_hdr.setStyleSheet(
            "background: #DCDCDC; color: #4A4A4A; font-size: 11px; font-weight: 600; "
            "border-bottom: 1px solid #B8B8B8;"
        )
        vp_lay.addWidget(self.lbl_var_hdr)

        self._variant_model = DataFrameTableModel(parent=self)
        self.variant_table = QTableView()
        self.variant_table.setModel(self._variant_model)
        self.variant_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.variant_table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.variant_table.selectionModel().currentRowChanged.connect(self._on_variant_selected)
        vp_lay.addWidget(self.variant_table, stretch=1)
        self.split.addWidget(self.variant_pane)

        # Column 2: Cases List
        case_pane = QFrame()
        case_pane.setStyleSheet("QFrame { background: #E6E6E6; border-right: 1px solid #B8B8B8; }")
        cp_lay = QVBoxLayout(case_pane)
        cp_lay.setContentsMargins(0, 0, 0, 0)
        cp_lay.setSpacing(0)

        self.lbl_cases_hdr = QLabel("Cases (0)")
        self.lbl_cases_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cases_hdr.setFixedHeight(24)
        self.lbl_cases_hdr.setStyleSheet(
            "background: #DCDCDC; color: #4A4A4A; font-size: 11px; font-weight: 600; "
            "border-bottom: 1px solid #B8B8B8;"
        )
        cp_lay.addWidget(self.lbl_cases_hdr)

        self._case_model = DataFrameTableModel(parent=self)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(130)
        self._search_timer.timeout.connect(self._apply_search)

        self.case_table = QTableView()
        self.case_table.setModel(self._case_model)
        self.case_table.setSortingEnabled(True)
        self.case_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.case_table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.case_table.selectionModel().currentRowChanged.connect(self._on_case_selected)
        cp_lay.addWidget(self.case_table, stretch=1)
        self.split.addWidget(case_pane)

        # Column 3: Right Case Inspector (Title + Black Timeline w/ Red Band + KPIs + Graph|Table)
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        # Case Header Banner (#F4F4F4)
        c_banner = QFrame()
        c_banner.setStyleSheet("QFrame { background: #F4F4F4; border-bottom: 1px solid #C6C6C6; }")
        c_banner.setFixedHeight(48)
        cb_lay = QHBoxLayout(c_banner)
        cb_lay.setContentsMargins(16, 0, 16, 0)
        cb_lay.setSpacing(10)

        ico_case = QLabel()
        ico_case.setPixmap(make_mono_icon("case", "#3A3A3A", 22).pixmap(22, 22))
        cb_lay.addWidget(ico_case)

        cb_txt = QVBoxLayout()
        cb_txt.setSpacing(1)
        self.lbl_case_id = QLabel("Pilih case")
        self.lbl_case_id.setProperty("role", "pageTitle")
        self.lbl_case_sub = QLabel("Case details")
        self.lbl_case_sub.setProperty("role", "metaMuted")
        cb_txt.addWidget(self.lbl_case_id)
        cb_txt.addWidget(self.lbl_case_sub)
        cb_lay.addLayout(cb_txt)
        cb_lay.addStretch()

        self.lbl_hl_legend = QLabel("● Event Pemicu Soal")
        self.lbl_hl_legend.setStyleSheet(
            f"background: {COLORS['trace_highlight']}; color: #222222; border: 1px solid #C69A1A; "
            "border-radius: 4px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
        )
        self.lbl_hl_legend.setVisible(False)
        cb_lay.addWidget(self.lbl_hl_legend)
        r_lay.addWidget(c_banner)

        # Timeline + Right KPI Strip (#EAEAEA)
        tl_strip = QFrame()
        tl_strip.setStyleSheet("QFrame { background: #EAEAEA; border-bottom: 1px solid #C4C4C4; }")
        tl_lay = QHBoxLayout(tl_strip)
        tl_lay.setContentsMargins(14, 10, 16, 10)
        tl_lay.setSpacing(16)

        self.timeline_chart = DiscoBlackChartWidget(self)
        self.timeline_chart.setMinimumHeight(130)
        self.timeline_chart.setMaximumHeight(152)
        tl_lay.addWidget(self.timeline_chart, stretch=1)

        kpi_box = QWidget()
        kpi_box.setFixedWidth(220)
        klay = QVBoxLayout(kpi_box)
        klay.setContentsMargins(0, 2, 0, 2)
        klay.setSpacing(4)
        self._case_kpis: dict[str, QLabel] = {}
        for k, cap in (
            ("events", "Events"),
            ("start", "Start"),
            ("end", "End"),
            ("duration", "Duration"),
        ):
            rf = QFrame()
            rf.setStyleSheet("QFrame { border-bottom: 1px solid #D2D2D2; background: transparent; }")
            rl = QHBoxLayout(rf)
            rl.setContentsMargins(0, 2, 0, 3)
            kl = QLabel(cap)
            kl.setProperty("role", "kpiKey")
            vl = QLabel("—")
            vl.setProperty("role", "kpiVal")
            vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rl.addWidget(kl)
            rl.addStretch()
            rl.addWidget(vl)
            klay.addWidget(rf)
            self._case_kpis[k] = vl
        klay.addStretch()
        tl_lay.addWidget(kpi_box)
        r_lay.addWidget(tl_strip)

        # Centered "Graph | Table" Toggle Bar (exact Screenshot 1 & 7!)
        gt_bar = QFrame()
        gt_bar.setStyleSheet("QFrame { background: #EAEAEA; border-bottom: 1px solid #C6C6C6; }")
        gt_lay = QHBoxLayout(gt_bar)
        gt_lay.setContentsMargins(0, 5, 0, 6)
        gt_lay.addStretch()

        self.btn_graph = QPushButton("Graph")
        self.btn_graph.setProperty("discoSeg", "left")
        self.btn_graph.setCheckable(True)
        self.btn_graph.setChecked(True)
        self.btn_graph.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_graph.clicked.connect(lambda: self._switch_trace_view(0))

        self.btn_table = QPushButton("Table")
        self.btn_table.setProperty("discoSeg", "right")
        self.btn_table.setCheckable(True)
        self.btn_table.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_table.clicked.connect(lambda: self._switch_trace_view(1))

        gt_lay.addWidget(self.btn_graph)
        gt_lay.addWidget(self.btn_table)
        gt_lay.addStretch()
        r_lay.addWidget(gt_bar)

        # Trace Stack: Page 0 = DiscoCaseFlowView (Graph) | Page 1 = QTableView (Table)
        self.trace_stack = QStackedWidget()
        self.flow_view = DiscoCaseFlowView(self)
        self.trace_stack.addWidget(self.flow_view)

        self._trace_model = DataFrameTableModel(parent=self)
        self.trace_table = QTableView()
        self.trace_table.setModel(self._trace_model)
        self.trace_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.trace_table.verticalHeader().setVisible(False)
        self.trace_table.verticalHeader().setDefaultSectionSize(26)
        self.trace_stack.addWidget(self.trace_table)
        r_lay.addWidget(self.trace_stack, stretch=1)

        self.split.addWidget(right)
        self.split.setSizes([235, 190, 860])
        lay.addWidget(self.split, stretch=1)

        self.content.setVisible(False)

    def _switch_trace_view(self, idx: int) -> None:
        self.trace_stack.setCurrentIndex(idx)
        self.btn_graph.setChecked(idx == 0)
        self.btn_table.setChecked(idx == 1)

    def _build_variants_and_timeline(self, log: EventLogData) -> pd.DataFrame:
        self._variant_cases_map.clear()
        act_arr = log.df["concept:name"].astype(str).to_numpy()
        seq_to_cids: dict[tuple[str, ...], list[str]] = defaultdict(list)
        for cid, (s, e) in log.case_slices.items():
            seq_to_cids[tuple(act_arr[s:e].tolist())].append(cid)

        sorted_groups = sorted(seq_to_cids.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        rows = [{"Variant": "Complete log", "Cases": log.total_cases, "%": 100.0}]
        self._variant_cases_map["Complete log"] = log.case_durations_df["case_id"].tolist()

        for rank, (_seq, cids) in enumerate(sorted_groups, start=1):
            v_key = f"Variant {rank}"
            self._variant_cases_map[v_key] = cids
            pct = (len(cids) / log.total_cases * 100.0) if log.total_cases > 0 else 0.0
            rows.append({"Variant": v_key, "Cases": len(cids), "%": round(pct, 2)})

        self.lbl_var_hdr.setText(f"Variants ({format_int_id(len(sorted_groups))})")

        # Precompute Active Cases Over Time curve for the glossy black chart
        cd = log.case_durations_df
        st_ns = cd["start_time"].astype("int64").to_numpy()
        en_ns = cd["end_time"].astype("int64").to_numpy()
        if len(st_ns) > 0:
            self._log_min_ts_ns = int(np.min(st_ns))
            self._log_max_ts_ns = max(self._log_min_ts_ns + 1, int(np.max(en_ns)))
            bins = 60
            grid = np.linspace(self._log_min_ts_ns, self._log_max_ts_ns, bins)
            counts = [float(np.sum((st_ns <= t) & (en_ns >= t))) for t in grid]
            labels = [pd.Timestamp(int(t), tz="UTC").strftime("%d.%m.%Y") for t in grid]
            self._timeline_labels = labels
            self._timeline_counts = counts
        else:
            self._timeline_labels = []
            self._timeline_counts = []

        return pd.DataFrame(rows)

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self._results.clear()
        self._current_case_id = None
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)

        v_df = self._build_variants_and_timeline(log)
        self._variant_model.set_dataframe(v_df, float_decimals=2)
        configure_fast_table(self.variant_table, self._variant_model, row_height=28)

        self._rebuild_source_dropdown()
        self._load_source("ALL")

    def clear_log(self) -> None:
        self._log = None
        self._results.clear()
        self._variant_cases_map.clear()
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def update_results(self, results: dict[str, AnalysisResult]) -> None:
        self._results = dict(results)
        prev_key = self.cmb_source.currentData()
        self._rebuild_source_dropdown(select_key=prev_key)

    def focus_case(self, source_key: str, case_id: str) -> None:
        if self._log is None:
            return
        idx = self.cmb_source.findData(source_key)
        if idx < 0:
            idx = 0
        self.cmb_source.blockSignals(True)
        self.cmb_source.setCurrentIndex(idx)
        self.cmb_source.blockSignals(False)
        self._load_source(self.cmb_source.currentData())

        self.search_input.blockSignals(True)
        self.search_input.setText(case_id)
        self.search_input.blockSignals(False)
        self._case_model.set_search_text(case_id, search_cols=[0])
        self._update_count_label()
        if self._case_model.rowCount() > 0:
            self.case_table.selectRow(0)
            self._on_case_selected(self._case_model.index(0, 0), None)

    def _rebuild_source_dropdown(self, select_key: str | None = None) -> None:
        self.cmb_source.blockSignals(True)
        self.cmb_source.clear()
        self.cmb_source.addItem("Complete log (All variants)", "ALL")
        for code in QUESTION_ORDER:
            if code in self._results:
                meta = QUESTION_META[code]
                cnt = len(self._results[code].cases_df)
                self.cmb_source.addItem(
                    f"BPIC17 {code} — {meta['short']} ({format_int_id(cnt)})", code
                )
        target_idx = 0
        if select_key:
            found = self.cmb_source.findData(select_key)
            if found >= 0:
                target_idx = found
        self.cmb_source.setCurrentIndex(target_idx)
        self.cmb_source.blockSignals(False)

    def _on_source_changed(self) -> None:
        key = self.cmb_source.currentData()
        if key:
            self._load_source(str(key))

    def _load_source(self, source_key: str) -> None:
        if self._log is None:
            return
        self.search_input.clear()
        is_all = source_key == "ALL" or source_key not in self._results
        self.variant_pane.setVisible(is_all)

        if is_all:
            if self._variant_model.rowCount() > 0:
                self.variant_table.blockSignals(True)
                self.variant_table.selectRow(0)
                self.variant_table.blockSignals(False)
            self._active_triggers = {}
            self._populate_cases_for_variant("Complete log")
        else:
            res = self._results[source_key]
            self._active_triggers = res.trigger_indices
            self._set_cases_dataframe(res.cases_df.copy())

    def _on_variant_selected(self, current, _previous) -> None:
        if self._log is None or not current.isValid():
            return
        if self.cmb_source.currentData() != "ALL":
            return
        v_key = str(self._variant_model.get_cell_raw(current.row(), 0))
        self._populate_cases_for_variant(v_key)

    def _populate_cases_for_variant(self, v_key: str) -> None:
        if self._log is None:
            return
        cd = self._log.case_durations_df
        if v_key == "Complete log" or v_key not in self._variant_cases_map:
            sub = cd
        else:
            allowed = set(self._variant_cases_map[v_key])
            sub = cd[cd["case_id"].isin(allowed)]

        df = pd.DataFrame(
            {
                "Case ID": sub["case_id"].tolist(),
                "Events": sub["event_count"].astype(int).tolist(),
            }
        )
        self._set_cases_dataframe(df)

    def _set_cases_dataframe(self, df: pd.DataFrame) -> None:
        self.case_table.setSortingEnabled(False)
        self._case_model.set_dataframe(df, float_decimals=2)
        configure_fast_table(self.case_table, self._case_model, row_height=28)
        self.case_table.setSortingEnabled(True)
        if self.search_input.text().strip():
            self._case_model.set_search_text(self.search_input.text(), search_cols=[0])
        self._update_count_label()

        if self._case_model.rowCount() > 0:
            self.case_table.selectRow(0)
            self._on_case_selected(self._case_model.index(0, 0), None)
        else:
            self._current_case_id = None
            self.lbl_case_id.setText("Tidak ada case")
            self.lbl_case_sub.setText("")
            self.flow_view.set_trace(pd.DataFrame())
            self._trace_model.set_dataframe(pd.DataFrame())

    def _on_search(self, _text: str) -> None:
        self._search_timer.start()

    def _apply_search(self) -> None:
        self._case_model.set_search_text(self.search_input.text(), search_cols=[0])
        self._update_count_label()
        if self._case_model.rowCount() > 0:
            self.case_table.selectRow(0)
            self._on_case_selected(self._case_model.index(0, 0), None)

    def _update_count_label(self) -> None:
        shown = self._case_model.rowCount()
        total = self._case_model.total_unfiltered_rows
        self.lbl_cases_hdr.setText(f"Cases ({format_int_id(shown)})")
        if shown == total:
            self.lbl_count.setText(f"{format_int_id(total)} cases")
        else:
            self.lbl_count.setText(f"{format_int_id(shown)} / {format_int_id(total)} cases")

    def _on_case_selected(self, current, _previous) -> None:
        if self._log is None or not current.isValid():
            return
        row = current.row()
        if row < 0 or row >= self._case_model.rowCount():
            return
        self._current_case_id = str(self._case_model.get_cell_raw(row, 0))
        self._reload_current_trace()

    def _reload_current_trace(self) -> None:
        if self._log is None or not self._current_case_id:
            return
        cid = self._current_case_id
        trace_df = self._log.get_case_trace(cid)
        disp_df = format_trace_for_display(
            trace_df, show_extra_attrs=self.chk_extra_attrs.isChecked()
        )
        hl_rows = self._active_triggers.get(cid, set())

        self.lbl_case_id.setText(cid)
        self.lbl_case_sub.setText(f"Case with {format_int_id(len(trace_df))} events")

        meta = self._log.case_meta.get(cid)
        band: tuple[float, float] | None = None
        if meta is not None:
            cnt, st_ts, en_ts, dur_d = meta
            self._case_kpis["events"].setText(format_int_id(cnt))
            self._case_kpis["start"].setText(st_ts.strftime("%d.%m.%Y %H:%M:%S"))
            self._case_kpis["end"].setText(en_ts.strftime("%d.%m.%Y %H:%M:%S"))
            if dur_d >= 1.0:
                days = int(dur_d)
                hrs = int(round((dur_d - days) * 24))
                self._case_kpis["duration"].setText(f"{days} days, {hrs} hours" if hrs > 0 else f"{days} days")
            else:
                hrs = dur_d * 24.0
                self._case_kpis["duration"].setText(f"{format_float_id(hrs, 1)} hours")

            span = max(1, self._log_max_ts_ns - self._log_min_ts_ns)
            b0 = (st_ts.value - self._log_min_ts_ns) / span
            b1 = (en_ts.value - self._log_min_ts_ns) / span
            band = (b0, b1)
        else:
            self._case_kpis["events"].setText(format_int_id(len(trace_df)))
            self._case_kpis["start"].setText("—")
            self._case_kpis["end"].setText("—")
            self._case_kpis["duration"].setText("—")

        self.timeline_chart.set_timeline_area(
            self._timeline_labels,
            self._timeline_counts,
            highlight_band=band,
        )

        self.lbl_hl_legend.setVisible(bool(hl_rows))
        self.flow_view.set_trace(trace_df, highlight_rows=hl_rows)
        self._trace_model.set_dataframe(disp_df, highlight_rows=hl_rows)
        configure_fast_table(self.trace_table, self._trace_model, row_height=26)
