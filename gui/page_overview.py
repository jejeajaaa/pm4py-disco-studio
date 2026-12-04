"""F02 & F08: General-purpose Overview page — metrics, activities, variants, and case durations."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.models import OverviewStats, format_float_id, format_int_id
from gui.style import apply_card_shadow, wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table


class OverviewPage(QWidget):
    """Halaman Ringkasan (F02): metrik umum, frekuensi aktivitas, varian trace, dan durasi per case."""

    open_case_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stats: OverviewStats | None = None
        self._mode = "activity"

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 20)
        root.setSpacing(16)

        self.empty_label = QLabel("Belum ada event log. Buka berkas di halaman Data.")
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.content = QWidget()
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        root.addWidget(self.content)

        title = QLabel("Ringkasan Event Log")
        title.setProperty("role", "pageTitle")
        lay.addWidget(title)

        # 3x2 summary stat cards with subtle shadow
        cards_grid = QGridLayout()
        cards_grid.setHorizontalSpacing(16)
        cards_grid.setVerticalSpacing(16)
        self._metric_values: dict[str, QLabel] = {}
        metrics_spec = [
            ("cases", "Case"),
            ("events", "Event"),
            ("activities", "Aktivitas & Varian"),
            ("period", "Periode"),
            ("mean", "Rata-rata durasi"),
            ("median", "Median durasi"),
        ]
        for idx, (key, caption) in enumerate(metrics_spec):
            card = QFrame()
            card.setProperty("card", "true")
            card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            apply_card_shadow(card)
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(16, 14, 16, 14)
            c_lay.setSpacing(6)
            lbl = QLabel(caption)
            lbl.setProperty("role", "muted")
            val = QLabel("—")
            val.setProperty("role", "metricValue")
            c_lay.addWidget(lbl)
            c_lay.addWidget(val)
            cards_grid.addWidget(card, idx // 3, idx % 3)
            self._metric_values[key] = val
        for col_i in range(3):
            cards_grid.setColumnStretch(col_i, 1)
        lay.addLayout(cards_grid)

        # Controls row: 3-way segmented track + unit/precision + search
        ctrl = QHBoxLayout()
        ctrl.setSpacing(10)

        seg_track = QFrame()
        seg_track.setObjectName("segTrack")
        seg_track.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        seg_row = QHBoxLayout(seg_track)
        seg_row.setContentsMargins(2, 2, 2, 2)
        seg_row.setSpacing(2)

        self.btn_act = QPushButton("Aktivitas")
        self.btn_act.setProperty("segment", "left")
        self.btn_act.setCheckable(True)
        self.btn_act.setChecked(True)
        self.btn_act.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_act.clicked.connect(lambda: self._switch_mode("activity"))

        self.btn_var = QPushButton("Varian")
        self.btn_var.setProperty("segment", "middle")
        self.btn_var.setCheckable(True)
        self.btn_var.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_var.clicked.connect(lambda: self._switch_mode("variant"))

        self.btn_dur = QPushButton("Durasi per case")
        self.btn_dur.setProperty("segment", "right")
        self.btn_dur.setCheckable(True)
        self.btn_dur.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dur.clicked.connect(lambda: self._switch_mode("duration"))

        seg_row.addWidget(self.btn_act)
        seg_row.addWidget(self.btn_var)
        seg_row.addWidget(self.btn_dur)
        ctrl.addWidget(seg_track)

        self.lbl_unit = QLabel("Satuan")
        self.lbl_unit.setProperty("role", "muted")
        self.cmb_unit = QComboBox()
        self.cmb_unit.addItems(["Hari", "Jam", "Menit"])
        self.cmb_unit.currentIndexChanged.connect(self._refresh_table)

        self.lbl_prec = QLabel("Ketelitian")
        self.lbl_prec.setProperty("role", "muted")
        self.cmb_prec = QComboBox()
        self.cmb_prec.addItems(["1 desimal", "2 desimal", "3 desimal"])
        self.cmb_prec.setCurrentIndex(1)
        self.cmb_prec.currentIndexChanged.connect(self._refresh_table)

        ctrl.addSpacing(8)
        ctrl.addWidget(self.lbl_unit)
        ctrl.addWidget(self.cmb_unit)
        ctrl.addWidget(self.lbl_prec)
        ctrl.addWidget(self.cmb_prec)

        ctrl.addStretch()

        self.lbl_hint = QLabel("")
        self.lbl_hint.setProperty("role", "muted")
        ctrl.addWidget(self.lbl_hint)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Cari aktivitas, varian, atau case…")
        self.search_input.setFixedWidth(240)
        self.search_input.textChanged.connect(self._on_search)
        ctrl.addWidget(self.search_input)
        lay.addLayout(ctrl)

        self._model = DataFrameTableModel(parent=self)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self._apply_search)

        table_card = QFrame()
        table_card.setProperty("tableCard", "true")
        table_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tc_lay = QVBoxLayout(table_card)
        tc_lay.setContentsMargins(6, 6, 6, 6)

        self.table = QTableView()
        self.table.setModel(self._model)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        tc_lay.addWidget(self.table)
        lay.addWidget(table_card, stretch=1)

        self._update_unit_visibility()
        self.content.setVisible(False)

    def clear_log(self) -> None:
        self._stats = None
        self.content.setVisible(False)
        self._empty_wrap.setVisible(True)

    def set_overview(self, stats: OverviewStats) -> None:
        self._stats = stats
        self._empty_wrap.setVisible(False)
        self.content.setVisible(True)
        self._refresh_metrics()
        self._refresh_table()

    def _switch_mode(self, mode: str) -> None:
        self._mode = mode
        self.btn_act.setChecked(mode == "activity")
        self.btn_var.setChecked(mode == "variant")
        self.btn_dur.setChecked(mode == "duration")
        self._update_unit_visibility()
        self.search_input.clear()
        self._refresh_table()

    def _update_unit_visibility(self) -> None:
        show_dur = self._mode == "duration"
        self.lbl_unit.setVisible(show_dur)
        self.cmb_unit.setVisible(show_dur)
        self.lbl_prec.setVisible(show_dur)
        self.cmb_prec.setVisible(show_dur)
        self.lbl_hint.setText("Klik ganda baris untuk lihat trace" if show_dur else "")

    def _decimals(self) -> int:
        return self.cmb_prec.currentIndex() + 1

    def _unit_mode(self) -> str:
        idx = self.cmb_unit.currentIndex()
        if idx == 1:
            return "hours"
        if idx == 2:
            return "minutes"
        return "days"

    def _refresh_metrics(self) -> None:
        if self._stats is None:
            return
        s = self._stats
        dec = self._decimals()
        self._metric_values["cases"].setText(format_int_id(s.total_cases))
        self._metric_values["events"].setText(format_int_id(s.total_events))
        self._metric_values["activities"].setText(
            f"{format_int_id(s.total_activities)}  ·  {format_int_id(s.total_variants)} var"
        )
        if s.start_time is not None and s.end_time is not None:
            self._metric_values["period"].setText(
                f"{s.start_time.strftime('%d %b %Y')} – {s.end_time.strftime('%d %b %Y')}"
            )
        else:
            self._metric_values["period"].setText("—")

        u = self._unit_mode()
        if u == "hours":
            self._metric_values["mean"].setText(f"{format_float_id(s.mean_duration_hours, dec)} jam")
            self._metric_values["median"].setText(f"{format_float_id(s.median_duration_hours, dec)} jam")
        elif u == "minutes":
            self._metric_values["mean"].setText(f"{format_float_id(s.mean_duration_minutes, dec)} mnt")
            self._metric_values["median"].setText(f"{format_float_id(s.median_duration_minutes, dec)} mnt")
        else:
            self._metric_values["mean"].setText(f"{format_float_id(s.mean_duration_days, dec)} hari")
            self._metric_values["median"].setText(f"{format_float_id(s.median_duration_days, dec)} hari")

    def _refresh_table(self) -> None:
        if self._stats is None:
            return
        self._refresh_metrics()
        dec = self._decimals()
        self.table.setSortingEnabled(False)
        if self._mode == "activity":
            self._model.set_dataframe(self._stats.activity_df, float_decimals=2)
        elif self._mode == "variant":
            self._model.set_dataframe(self._stats.variant_df, float_decimals=2)
        else:
            cd = self._stats.case_durations_df
            u = self._unit_mode()
            if u == "hours":
                unit_col, dur_vals = "Durasi (jam)", cd["duration_hours"]
            elif u == "minutes":
                unit_col, dur_vals = "Durasi (menit)", cd["duration_minutes"]
            else:
                unit_col, dur_vals = "Durasi (hari)", cd["duration_days"]
            df = pd.DataFrame(
                {
                    "Case ID": cd["case_id"],
                    "Event": cd["event_count"].astype(int),
                    "Mulai": cd["start_time"],
                    "Selesai": cd["end_time"],
                    unit_col: dur_vals,
                    "Aktivitas Akhir": cd["last_activity"],
                }
            )
            self._model.set_dataframe(df, float_decimals=dec)

        configure_fast_table(self.table, self._model, row_height=34)
        self.table.setSortingEnabled(True)

    def _on_search(self, _text: str) -> None:
        self._search_timer.start()

    def _apply_search(self) -> None:
        cols = [0] if self._mode == "duration" else None
        self._model.set_search_text(self.search_input.text(), search_cols=cols)

    def _on_row_double_clicked(self, index) -> None:
        if self._mode != "duration" or not index.isValid():
            return
        case_id = str(self._model.get_cell_raw(index.row(), 0))
        self.open_case_requested.emit(case_id)
