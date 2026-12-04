"""F02 & F08: Authentic Fluxicon Disco Statistics View (Sidebar + Glossy Black Charts + KPI List + Inline Bar Table)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.models import OverviewStats, format_float_id, format_int_id
from gui.disco_charts import DiscoBlackChartWidget
from gui.icons import make_mono_icon, make_nav_icon
from gui.style import wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table


class OverviewPage(QWidget):
    """Fluxicon Disco 'Statistics' View matching reference screenshots 2-5."""

    open_case_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stats: OverviewStats | None = None
        self._view = "overview"          # "overview" | "activity" | "resource" | "variant"
        self._chart_mode = "duration"    # "duration" | "events_per_case" | "over_time" | "variants"
        self._sub_tab = "primary"        # Overview: "cases"|"variants"; Activity: "all"|"first"|"last"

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
        main_h = QHBoxLayout(self.content)
        main_h.setContentsMargins(0, 0, 0, 0)
        main_h.setSpacing(0)
        root.addWidget(self.content)

        # ================= LEFT SIDEBAR: "Statistics views" =================
        sidebar = QFrame()
        sidebar.setObjectName("discoLeftSidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(210)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(0, 0, 0, 0)
        sb_lay.setSpacing(0)

        sb_hdr = QLabel("Statistics views")
        sb_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_hdr.setFixedHeight(26)
        sb_hdr.setStyleSheet(
            "background: #DCDCDC; color: #4A4A4A; font-size: 11px; font-weight: 600; "
            "border-bottom: 1px solid #BDBDBD;"
        )
        sb_lay.addWidget(sb_hdr)

        self._side_btns: dict[str, QPushButton] = {}
        side_specs = [
            ("overview", "Overview\nGlobal statistics", "overview"),
            ("activity", "Activity\nActivity classes", "activity"),
            ("resource", "Resource / Group\nOrganizational classes", "resource"),
            ("variant", "Variants\nProcess variants", "variant"),
        ]
        for key, txt, icon_key in side_specs:
            btn = QPushButton(f"  {txt}")
            btn.setProperty("discoListItem", "true")
            btn.setCheckable(True)
            btn.setIcon(make_nav_icon(icon_key, size=18, dark_bar=False))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=key: self._switch_view(k))
            sb_lay.addWidget(btn)
            self._side_btns[key] = btn
        self._side_btns["overview"].setChecked(True)
        sb_lay.addStretch()
        main_h.addWidget(sidebar)

        # ================= RIGHT MAIN WORKSPACE =================
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        # 1. Top Title Banner (#F5F5F5)
        banner = QFrame()
        banner.setStyleSheet("QFrame { background: #F4F4F4; border-bottom: 1px solid #C6C6C6; }")
        banner.setFixedHeight(52)
        bn_lay = QHBoxLayout(banner)
        bn_lay.setContentsMargins(18, 0, 18, 0)
        bn_lay.setSpacing(10)

        self.lbl_banner_icon = QLabel()
        self.lbl_banner_icon.setFixedSize(26, 26)
        bn_lay.addWidget(self.lbl_banner_icon)

        bn_text = QVBoxLayout()
        bn_text.setSpacing(1)
        self.lbl_view_title = QLabel("Overview")
        self.lbl_view_title.setProperty("role", "pageTitle")
        self.lbl_view_sub = QLabel("Global statistics")
        self.lbl_view_sub.setProperty("role", "metaMuted")
        bn_text.addWidget(self.lbl_view_title)
        bn_text.addWidget(self.lbl_view_sub)
        bn_lay.addLayout(bn_text)
        bn_lay.addStretch()

        self.lbl_unit = QLabel("Unit:")
        self.lbl_unit.setProperty("role", "muted")
        self.cmb_unit = QComboBox()
        self.cmb_unit.addItems(["Hari", "Jam", "Menit"])
        self.cmb_unit.setFixedWidth(82)
        self.cmb_unit.currentIndexChanged.connect(self._refresh_all)
        bn_lay.addWidget(self.lbl_unit)
        bn_lay.addWidget(self.cmb_unit)

        self.search_input = QLineEdit()
        self.search_input.setProperty("discoSearch", "true")
        self.search_input.setPlaceholderText("search...")
        self.search_input.setFixedWidth(190)
        self.search_input.textChanged.connect(self._on_search)
        bn_lay.addWidget(self.search_input)
        r_lay.addWidget(banner)

        # 2. Middle Chart + KPI Strip (#E8E8E8)
        chart_strip = QFrame()
        chart_strip.setStyleSheet("QFrame { background: #E9E9E9; border-bottom: 1px solid #C2C2C2; }")
        cs_lay = QHBoxLayout(chart_strip)
        cs_lay.setContentsMargins(14, 12, 16, 12)
        cs_lay.setSpacing(14)

        # Left chart mode pills (visible in Overview mode, matching Screenshot 2!)
        self.pill_col_widget = QWidget()
        self.pill_col_widget.setFixedWidth(134)
        pc_lay = QVBoxLayout(self.pill_col_widget)
        pc_lay.setContentsMargins(0, 2, 0, 2)
        pc_lay.setSpacing(6)
        self._chart_pills: dict[str, QPushButton] = {}
        for ck, clbl in (
            ("over_time", "Events over time"),
            ("variants", "Case variants"),
            ("events_per_case", "Events per case"),
            ("duration", "Case duration"),
        ):
            pbtn = QPushButton(clbl)
            pbtn.setProperty("discoPill", "true")
            pbtn.setCheckable(True)
            pbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            pbtn.clicked.connect(lambda _c=False, k=ck: self._switch_chart_mode(k))
            pc_lay.addWidget(pbtn)
            self._chart_pills[ck] = pbtn
        self._chart_pills["duration"].setChecked(True)
        pc_lay.addStretch()
        cs_lay.addWidget(self.pill_col_widget)

        # Center Glossy Black Chart
        self.chart = DiscoBlackChartWidget(self)
        cs_lay.addWidget(self.chart, stretch=1)

        # Right KPI Key-Value Column (exact Fluxicon Disco right-aligned summary list!)
        kpi_box = QWidget()
        kpi_box.setFixedWidth(235)
        kpi_lay = QVBoxLayout(kpi_box)
        kpi_lay.setContentsMargins(4, 2, 0, 2)
        kpi_lay.setSpacing(3)
        self._kpi_rows: list[tuple[QFrame, QLabel, QLabel]] = []
        for _ in range(7):
            row_f = QFrame()
            row_f.setStyleSheet("QFrame { border-bottom: 1px solid #D4D4D4; background: transparent; }")
            rl = QHBoxLayout(row_f)
            rl.setContentsMargins(0, 2, 0, 3)
            k_lbl = QLabel("")
            k_lbl.setProperty("role", "kpiKey")
            v_lbl = QLabel("")
            v_lbl.setProperty("role", "kpiVal")
            v_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rl.addWidget(k_lbl)
            rl.addStretch()
            rl.addWidget(v_lbl)
            kpi_lay.addWidget(row_f)
            self._kpi_rows.append((row_f, k_lbl, v_lbl))
        kpi_lay.addStretch()
        cs_lay.addWidget(kpi_box)
        r_lay.addWidget(chart_strip)

        # 3. Centered Sub-Tab Switcher Bar (Cases | Variants or All | First | Last)
        sub_bar = QFrame()
        sub_bar.setStyleSheet("QFrame { background: #EFEFEF; }")
        sb2_lay = QHBoxLayout(sub_bar)
        sb2_lay.setContentsMargins(14, 7, 14, 6)
        sb2_lay.addStretch()

        self.btn_sub_1 = QPushButton("Cases")
        self.btn_sub_1.setProperty("discoSeg", "left")
        self.btn_sub_1.setCheckable(True)
        self.btn_sub_1.setChecked(True)
        self.btn_sub_1.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sub_1.clicked.connect(lambda: self._switch_sub_tab(0))

        self.btn_sub_2 = QPushButton("Variants")
        self.btn_sub_2.setProperty("discoSeg", "middle")
        self.btn_sub_2.setCheckable(True)
        self.btn_sub_2.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sub_2.clicked.connect(lambda: self._switch_sub_tab(1))

        self.btn_sub_3 = QPushButton("Last in case")
        self.btn_sub_3.setProperty("discoSeg", "right")
        self.btn_sub_3.setCheckable(True)
        self.btn_sub_3.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sub_3.clicked.connect(lambda: self._switch_sub_tab(2))

        sb2_lay.addWidget(self.btn_sub_1)
        sb2_lay.addWidget(self.btn_sub_2)
        sb2_lay.addWidget(self.btn_sub_3)
        sb2_lay.addStretch()
        r_lay.addWidget(sub_bar)

        # 4. Full-Width Disco Data Table with Inline Blue Frequency Bars
        self._model = DataFrameTableModel(parent=self)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(130)
        self._search_timer.timeout.connect(self._apply_search)

        self.table = QTableView()
        self.table.setModel(self._model)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        r_lay.addWidget(self.table, stretch=1)

        main_h.addWidget(right, stretch=1)
        self.content.setVisible(False)
        self._sub_idx = 0

    def clear_log(self) -> None:
        self._stats = None
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def set_overview(self, stats: OverviewStats) -> None:
        self._stats = stats
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)
        has_res = stats.resource_df is not None and not stats.resource_df.empty
        self._side_btns["resource"].setEnabled(has_res)
        if self._view == "resource" and not has_res:
            self._view = "overview"
        self._switch_view(self._view)

    def _switch_view(self, view_key: str) -> None:
        self._view = view_key
        self._sub_idx = 0
        for k, b in self._side_btns.items():
            b.setChecked(k == view_key)
        self.search_input.clear()
        self._refresh_all()

    def _switch_chart_mode(self, chart_key: str) -> None:
        self._chart_mode = chart_key
        for k, b in self._chart_pills.items():
            b.setChecked(k == chart_key)
        self._render_chart()

    def _switch_sub_tab(self, idx: int) -> None:
        self._sub_idx = idx
        self.btn_sub_1.setChecked(idx == 0)
        self.btn_sub_2.setChecked(idx == 1)
        self.btn_sub_3.setChecked(idx == 2)
        self.search_input.clear()
        self._render_table()

    def _unit_mode(self) -> str:
        idx = self.cmb_unit.currentIndex()
        return "hours" if idx == 1 else ("minutes" if idx == 2 else "days")

    def _set_kpis(self, pairs: list[tuple[str, str]]) -> None:
        for i, (row_f, k_lbl, v_lbl) in enumerate(self._kpi_rows):
            if i < len(pairs):
                k_lbl.setText(pairs[i][0])
                v_lbl.setText(pairs[i][1])
                row_f.setVisible(True)
            else:
                row_f.setVisible(False)

    def _refresh_all(self) -> None:
        if self._stats is None:
            return
        s = self._stats

        titles = {
            "overview": ("Overview", "Global statistics", "overview"),
            "activity": ("Activity", "Activity event classes", "activity"),
            "resource": ("Resource / Group", "Organizational event classes", "resource"),
            "variant": ("Variants", "Distinct trace execution paths", "variant"),
        }
        t_main, t_sub, icon_k = titles[self._view]
        self.lbl_view_title.setText(t_main)
        self.lbl_view_sub.setText(t_sub)
        self.lbl_banner_icon.setPixmap(make_mono_icon(icon_k, "#383838", 22).pixmap(22, 22))

        self.pill_col_widget.setVisible(self._view == "overview")
        self.lbl_unit.setVisible(self._view == "overview")
        self.cmb_unit.setVisible(self._view == "overview")

        # Configure centered sub-tabs
        if self._view == "overview":
            self.btn_sub_1.setText(f"Cases ({format_int_id(s.total_cases)})")
            self.btn_sub_2.setText(f"Variants ({format_int_id(s.total_variants)})")
            self.btn_sub_1.setVisible(True)
            self.btn_sub_2.setVisible(True)
            self.btn_sub_2.setProperty("discoSeg", "right")
            self.btn_sub_3.setVisible(False)
        elif self._view == "activity":
            self.btn_sub_1.setText(f"All activities ({format_int_id(s.total_activities)})")
            self.btn_sub_2.setText("First in case")
            self.btn_sub_3.setText("Last in case")
            self.btn_sub_1.setVisible(True)
            self.btn_sub_2.setVisible(True)
            self.btn_sub_2.setProperty("discoSeg", "middle")
            self.btn_sub_3.setVisible(True)
        else:
            self.btn_sub_1.setVisible(False)
            self.btn_sub_2.setVisible(False)
            self.btn_sub_3.setVisible(False)

        for b in (self.btn_sub_1, self.btn_sub_2, self.btn_sub_3):
            b.style().unpolish(b)
            b.style().polish(b)
        self.btn_sub_1.setChecked(self._sub_idx == 0)
        self.btn_sub_2.setChecked(self._sub_idx == 1)
        self.btn_sub_3.setChecked(self._sub_idx == 2)

        self._render_kpis()
        self._render_chart()
        self._render_table()

    def _render_kpis(self) -> None:
        s = self._stats
        if s is None:
            return
        if self._view == "overview":
            u = self._unit_mode()
            if u == "hours":
                med_s = f"{format_float_id(s.median_duration_hours, 1)} h"
                mean_s = f"{format_float_id(s.mean_duration_hours, 1)} h"
            elif u == "minutes":
                med_s = f"{format_float_id(s.median_duration_minutes, 1)} m"
                mean_s = f"{format_float_id(s.mean_duration_minutes, 1)} m"
            else:
                med_s = f"{format_float_id(s.median_duration_days, 1)} d"
                mean_s = f"{format_float_id(s.mean_duration_days, 1)} d"
            st_s = s.start_time.strftime("%d.%m.%Y %H:%M") if s.start_time is not None else "—"
            en_s = s.end_time.strftime("%d.%m.%Y %H:%M") if s.end_time is not None else "—"
            self._set_kpis(
                [
                    ("Events", format_int_id(s.total_events)),
                    ("Cases", format_int_id(s.total_cases)),
                    ("Activities", format_int_id(s.total_activities)),
                    ("Median case duration", med_s),
                    ("Mean case duration", mean_s),
                    ("Start", st_s),
                    ("End", en_s),
                ]
            )
        elif self._view == "activity":
            vals = s.activity_df["Event"].to_numpy(dtype=np.float64) if not s.activity_df.empty else np.array([0.0])
            self._set_kpis(
                [
                    ("Activities", format_int_id(len(vals))),
                    ("Minimal frequency", format_int_id(int(np.min(vals)))),
                    ("Median frequency", format_int_id(int(np.median(vals)))),
                    ("Mean frequency", format_float_id(float(np.mean(vals)), 2)),
                    ("Maximal frequency", format_int_id(int(np.max(vals)))),
                    ("Frequency std. dev.", format_float_id(float(np.std(vals)), 2)),
                ]
            )
        elif self._view == "resource":
            vals = s.resource_df["Event"].to_numpy(dtype=np.float64) if not s.resource_df.empty else np.array([0.0])
            self._set_kpis(
                [
                    ("Resources / Groups", format_int_id(len(vals))),
                    ("Minimal frequency", format_int_id(int(np.min(vals)))),
                    ("Median frequency", format_int_id(int(np.median(vals)))),
                    ("Mean frequency", format_float_id(float(np.mean(vals)), 2)),
                    ("Maximal frequency", format_int_id(int(np.max(vals)))),
                    ("Frequency std. dev.", format_float_id(float(np.std(vals)), 2)),
                ]
            )
        else:
            vals = s.variant_df["Case"].to_numpy(dtype=np.float64) if not s.variant_df.empty else np.array([0.0])
            self._set_kpis(
                [
                    ("Total Variants", format_int_id(s.total_variants)),
                    ("Top Variant Cases", format_int_id(int(np.max(vals)))),
                    ("Median Variant Cases", format_int_id(int(np.median(vals)))),
                    ("Total Cases", format_int_id(s.total_cases)),
                    ("Total Events", format_int_id(s.total_events)),
                ]
            )

    def _render_chart(self) -> None:
        s = self._stats
        if s is None:
            return
        if self._view == "overview":
            cd = s.case_durations_df
            if self._chart_mode == "duration":
                vals = cd["duration_days"].to_numpy(dtype=np.float64)
                if len(vals) > 0:
                    hi = float(np.percentile(vals, 98)) if np.max(vals) > 0 else 1.0
                    hi = max(hi, 0.01)
                    counts, edges = np.histogram(np.clip(vals, 0, hi), bins=42)
                    labels = [f"{format_float_id(edges[i], 1)} – {format_float_id(edges[i+1], 1)} hari" for i in range(len(counts))]
                    self.chart.set_histogram(labels, counts.tolist(), x_label="Case duration (days)", y_label="Number of cases")
            elif self._chart_mode == "events_per_case":
                vals = cd["event_count"].to_numpy(dtype=np.float64)
                if len(vals) > 0:
                    vc = pd.Series(vals).value_counts().sort_index()
                    labels = [f"{int(k)} events" for k in vc.index[:45]]
                    self.chart.set_histogram(labels, vc.values[:45].tolist(), x_label="Events per case", y_label="Number of cases")
            elif self._chart_mode == "over_time":
                ts = cd["start_time"].dropna()
                if len(ts) > 0:
                    ts_ns = ts.astype("int64").to_numpy()
                    counts, edges = np.histogram(ts_ns, bins=40)
                    labels = [pd.Timestamp(int(edges[i]), tz="UTC").strftime("%d.%m.%Y") for i in range(len(counts))]
                    self.chart.set_timeline_area(labels, counts.tolist(), x_label="Case start timeline", y_label="Cases")
            else:
                sub = s.variant_df.head(35)
                self.chart.set_histogram(sub["Varian"].tolist(), sub["Case"].tolist(), x_label="Top case variants", y_label="Cases")
        elif self._view == "activity":
            sub = s.activity_df.head(30)
            self.chart.set_pareto(sub["Aktivitas"].tolist(), sub["Event"].tolist(), x_label="Activities", y_label="Frequency")
        elif self._view == "resource":
            if not s.resource_df.empty:
                name_col = s.resource_df.columns[0]
                sub = s.resource_df.head(30)
                self.chart.set_pareto(sub[name_col].tolist(), sub["Event"].tolist(), x_label="Resources / Groups", y_label="Frequency")
            else:
                self.chart.set_pareto([], [], x_label="Resources", y_label="Frequency")
        else:
            sub = s.variant_df.head(30)
            self.chart.set_pareto(sub["Varian"].tolist(), sub["Case"].tolist(), x_label="Top Variants", y_label="Cases")

    def _render_table(self) -> None:
        s = self._stats
        if s is None:
            return
        self.table.setSortingEnabled(False)
        if self._view == "overview":
            if self._sub_idx == 1:
                self._model.set_dataframe(s.variant_df, float_decimals=2)
            else:
                cd = s.case_durations_df
                u = self._unit_mode()
                if u == "hours":
                    unit_col, dur_vals = "Duration (jam)", cd["duration_hours"]
                elif u == "minutes":
                    unit_col, dur_vals = "Duration (menit)", cd["duration_minutes"]
                else:
                    unit_col, dur_vals = "Duration (hari)", cd["duration_days"]
                df = pd.DataFrame(
                    {
                        "Case ID": cd["case_id"],
                        "Events": cd["event_count"].astype(int),
                        "Started": cd["start_time"],
                        "Finished": cd["end_time"],
                        unit_col: dur_vals,
                        "End Activity": cd["last_activity"],
                    }
                )
                self._model.set_dataframe(df, float_decimals=2)
        elif self._view == "activity":
            if self._sub_idx == 1:
                vc = s.case_durations_df["first_activity"].value_counts()
                tot = max(1, s.total_cases)
                df = pd.DataFrame(
                    {
                        "First Activity": vc.index.tolist(),
                        "Cases": vc.values.astype(int).tolist(),
                        "Relative frequency (%)": [round(int(v) / tot * 100.0, 2) for v in vc.values],
                    }
                )
                self._model.set_dataframe(df, float_decimals=2)
            elif self._sub_idx == 2:
                vc = s.case_durations_df["last_activity"].value_counts()
                tot = max(1, s.total_cases)
                df = pd.DataFrame(
                    {
                        "Last Activity": vc.index.tolist(),
                        "Cases": vc.values.astype(int).tolist(),
                        "Relative frequency (%)": [round(int(v) / tot * 100.0, 2) for v in vc.values],
                    }
                )
                self._model.set_dataframe(df, float_decimals=2)
            else:
                self._model.set_dataframe(s.activity_df, float_decimals=2)
        elif self._view == "resource":
            self._model.set_dataframe(s.resource_df, float_decimals=2)
        else:
            self._model.set_dataframe(s.variant_df, float_decimals=2)

        configure_fast_table(self.table, self._model, row_height=26)
        self.table.setSortingEnabled(True)

    def _on_search(self, _text: str) -> None:
        self._search_timer.start()

    def _apply_search(self) -> None:
        self._model.set_search_text(self.search_input.text())

    def _on_row_double_clicked(self, index) -> None:
        if self._view == "overview" and self._sub_idx == 0 and index.isValid():
            case_id = str(self._model.get_cell_raw(index.row(), 0))
            self.open_case_requested.emit(case_id)
