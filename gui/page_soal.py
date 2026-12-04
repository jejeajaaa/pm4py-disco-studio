"""F03-F06: Halaman Soal ('Lembar Jawaban') — left 8-question sheet, right detail + evidence trace."""

from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.engine import QUESTION_META, QUESTION_ORDER, get_default_parameters
from core.models import AnalysisResult, EventLogData, format_float_id, format_int_id
from gui.style import COLORS, wrap_empty_state
from gui.table_models import DataFrameTableModel, configure_fast_table, format_trace_for_display


class QuestionListItem(QFrame):
    """Compact clickable card row in the left 'Lembar Jawaban' sheet."""

    clicked = Signal(str)

    def __init__(self, code: str, short_label: str, parent=None) -> None:
        super().__init__(parent)
        self.code = code
        self._selected = False
        self.setProperty("questionCard", "true")
        self.setProperty("selected", "false")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        prefix = code.replace("11.7 ", "") if code.startswith("11.7 ") else ""
        left_txt = f"{prefix}  {short_label}" if prefix else short_label
        self.lbl_name = QLabel(left_txt)
        self.lbl_val = QLabel("—")
        self.lbl_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_val.setProperty("role", "metaMuted")
        top.addWidget(self.lbl_name, stretch=1)
        top.addWidget(self.lbl_val)
        lay.addLayout(top)

        self.lbl_sub = QLabel("")
        self.lbl_sub.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.lbl_sub.setProperty("role", "muted")
        self.lbl_sub.setVisible(False)
        lay.addWidget(self.lbl_sub)

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_result(self, res: AnalysisResult | None) -> None:
        if res is None:
            self.lbl_val.setText("—")
            self.lbl_val.setStyleSheet(f"color: {COLORS['text_muted']}; font-weight: 400;")
            self.lbl_sub.setVisible(False)
            return

        val_text = res.primary_value_display
        if res.primary_unit == "hari":
            val_text = f"{val_text} hari"
        self.lbl_val.setText(val_text)
        self.lbl_val.setStyleSheet(f"color: {COLORS['text_primary']}; font-weight: 600;")

        sub = ""
        if "mean_cycle_time_days" in res.metrics and res.code in ("11.7 C", "11.7 D", "11.7 E"):
            sub = f"{format_float_id(res.metrics['mean_cycle_time_days'], 1)} hari"
        elif res.code == "11.22":
            sub = f"{format_float_id(res.metrics['percentage'], 2)}%"
        elif res.is_exploration:
            sub = "eksplorasi"

        if sub:
            self.lbl_sub.setText(sub)
            self.lbl_sub.setVisible(True)
        else:
            self.lbl_sub.setVisible(False)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.code)
        super().mousePressEvent(event)


class SoalPage(QWidget):
    """Halaman Soal (F03-F06): lembar jawaban + detail aturan + tabel case + trace bukti."""

    run_all_requested = Signal()
    run_single_requested = Signal(str, dict)
    reset_results_requested = Signal()
    export_single_requested = Signal(str, str)
    open_in_explorer_requested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._results: dict[str, AnalysisResult] = {}
        self._current_code = "11.7 A"
        self._current_case_id: str | None = None
        self._param_widgets: dict[str, QWidget] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.empty_label = QLabel("Belum ada log. Buka file di tab Data.")
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(self.splitter)

        # ---- LEFT PANE: Lembar Jawaban ----
        left_pane = QWidget()
        left_pane.setProperty("surface", "true")
        left_pane.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        left_pane.setMinimumWidth(290)
        left_pane.setMaximumWidth(400)
        left_lay = QVBoxLayout(left_pane)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)

        left_hdr = QWidget()
        lh_lay = QHBoxLayout(left_hdr)
        lh_lay.setContentsMargins(20, 20, 16, 12)
        lbl_sheet = QLabel("Lembar jawaban")
        lbl_sheet.setProperty("role", "sectionTitle")
        self.btn_run_all = QPushButton("Jalankan semua")
        self.btn_run_all.setProperty("primary", "true")
        self.btn_run_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_all.clicked.connect(self.run_all_requested.emit)
        lh_lay.addWidget(lbl_sheet)
        lh_lay.addStretch()
        lh_lay.addWidget(self.btn_run_all)
        left_lay.addWidget(left_hdr)

        list_scroll = QScrollArea()
        list_scroll.setObjectName("soalListScroll")
        list_scroll.setWidgetResizable(True)
        list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_inner = QWidget()
        list_inner.setObjectName("soalListInner")
        list_inner.setProperty("surface", "true")
        list_inner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        list_lay = QVBoxLayout(list_inner)
        list_lay.setContentsMargins(16, 0, 16, 16)
        list_lay.setSpacing(6)

        self._items: dict[str, QuestionListItem] = {}
        last_group = ""
        for code in QUESTION_ORDER:
            meta = QUESTION_META[code]
            if meta["group"] != last_group:
                last_group = meta["group"]
                g_lbl = QLabel(last_group)
                g_lbl.setProperty("role", "metaMuted")
                g_lbl.setStyleSheet(
                    f"color: {COLORS['text_muted']}; font-size: 12px; font-weight: 500; "
                    f"padding: 8px 4px 2px 4px;"
                )
                list_lay.addWidget(g_lbl)
            item = QuestionListItem(code, meta["short"])
            item.clicked.connect(self._select_question)
            list_lay.addWidget(item)
            self._items[code] = item
        list_lay.addStretch()
        list_scroll.setWidget(list_inner)
        left_lay.addWidget(list_scroll, stretch=1)

        left_footer = QWidget()
        left_footer.setObjectName("soalFooter")
        left_footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        left_footer.setStyleSheet(
            f"QWidget#soalFooter {{ border-top: 1px solid {COLORS['border']}; background: {COLORS['bg_shell']}; }}"
        )
        lf_lay = QHBoxLayout(left_footer)
        lf_lay.setContentsMargins(16, 8, 16, 8)
        lbl_legend = QLabel("— = belum dijalankan")
        lbl_legend.setProperty("role", "metaMuted")
        self.btn_reset = QPushButton("Reset hasil")
        self.btn_reset.setProperty("link", "true")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(self.reset_results_requested.emit)
        lf_lay.addWidget(lbl_legend)
        lf_lay.addStretch()
        lf_lay.addWidget(self.btn_reset)
        left_lay.addWidget(left_footer)

        self.splitter.addWidget(left_pane)

        # ---- RIGHT PANE: Detail Soal + Tabel Case + Trace ----
        right_pane = QWidget()
        right_pane.setProperty("surface", "true")
        right_pane.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        r_lay = QVBoxLayout(right_pane)
        r_lay.setContentsMargins(24, 16, 24, 12)
        r_lay.setSpacing(8)

        top_hdr = QHBoxLayout()
        top_hdr.setSpacing(10)
        self.lbl_title = QLabel("")
        self.lbl_title.setProperty("role", "pageTitle")
        self.lbl_title.setWordWrap(True)
        self.lbl_expl_badge = QLabel("Mode eksplorasi")
        self.lbl_expl_badge.setProperty("role", "explorationBadge")
        self.lbl_expl_badge.setVisible(False)
        top_hdr.addWidget(self.lbl_title, stretch=1)
        top_hdr.addWidget(self.lbl_expl_badge)
        self.btn_run_one = QPushButton("Jalankan soal ini")
        self.btn_run_one.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_one.clicked.connect(self._emit_run_single)
        self.btn_export_one = QPushButton("Ekspor CSV")
        self.btn_export_one.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_one.clicked.connect(self._export_current)
        top_hdr.addWidget(self.btn_run_one)
        top_hdr.addWidget(self.btn_export_one)
        r_lay.addLayout(top_hdr)

        self.lbl_question = QLabel("")
        self.lbl_question.setProperty("role", "pageDesc")
        self.lbl_question.setWordWrap(True)
        r_lay.addWidget(self.lbl_question)

        self.lbl_compat_notice = QLabel("")
        self.lbl_compat_notice.setProperty("role", "notesBox")
        self.lbl_compat_notice.setWordWrap(True)
        self.lbl_compat_notice.setVisible(False)
        r_lay.addWidget(self.lbl_compat_notice)

        self.lbl_not_run = QLabel("Belum dijalankan. Klik 'Jalankan soal ini' atau 'Jalankan semua'.")
        self.lbl_not_run.setProperty("role", "muted")
        self._not_run_wrap = wrap_empty_state(self.lbl_not_run)
        r_lay.addWidget(self._not_run_wrap)

        self.result_body = QWidget()
        rb_lay = QVBoxLayout(self.result_body)
        rb_lay.setContentsMargins(0, 0, 0, 0)
        rb_lay.setSpacing(8)

        # Answer & Rule cards side-by-side
        ans_rule = QHBoxLayout()
        ans_rule.setSpacing(12)

        ans_card = QFrame()
        ans_card.setProperty("card", "true")
        ans_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ans_card.setMinimumWidth(190)
        ans_card.setMaximumWidth(250)
        ans_col = QVBoxLayout(ans_card)
        ans_col.setContentsMargins(14, 10, 14, 10)
        ans_col.setSpacing(3)
        ans_hdr = QLabel("Jawaban")
        ans_hdr.setProperty("role", "sectionTitle")
        ans_val_row = QHBoxLayout()
        ans_val_row.setSpacing(6)
        self.lbl_answer_val = QLabel("—")
        self.lbl_answer_val.setProperty("role", "answerValue")
        self.lbl_answer_unit = QLabel("")
        self.lbl_answer_unit.setProperty("role", "muted")
        ans_val_row.addWidget(self.lbl_answer_val)
        ans_val_row.addWidget(self.lbl_answer_unit, alignment=Qt.AlignmentFlag.AlignBottom)
        ans_val_row.addStretch()
        self.lbl_answer_sub = QLabel("")
        self.lbl_answer_sub.setProperty("role", "muted")
        self.lbl_answer_sub.setWordWrap(True)
        ans_col.addWidget(ans_hdr)
        ans_col.addLayout(ans_val_row)
        ans_col.addWidget(self.lbl_answer_sub)
        ans_col.addStretch()
        ans_rule.addWidget(ans_card)

        rule_card = QFrame()
        rule_card.setProperty("card", "true")
        rule_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rule_col = QVBoxLayout(rule_card)
        rule_col.setContentsMargins(14, 10, 14, 10)
        rule_col.setSpacing(4)
        rule_hdr_row = QHBoxLayout()
        rule_hdr = QLabel("Aturan filter")
        rule_hdr.setProperty("role", "sectionTitle")
        self.btn_toggle_params = QPushButton("Ubah parameter")
        self.btn_toggle_params.setProperty("link", "true")
        self.btn_toggle_params.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_params.clicked.connect(self._toggle_params)
        rule_hdr_row.addWidget(rule_hdr)
        rule_hdr_row.addStretch()
        rule_hdr_row.addWidget(self.btn_toggle_params)
        self.lbl_rule = QLabel("")
        self.lbl_rule.setWordWrap(True)
        self.lbl_denom = QLabel("")
        self.lbl_denom.setProperty("role", "metaMuted")
        self.lbl_denom.setWordWrap(True)
        rule_col.addLayout(rule_hdr_row)
        rule_col.addWidget(self.lbl_rule)
        rule_col.addWidget(self.lbl_denom)
        ans_rule.addWidget(rule_card, stretch=1)
        rb_lay.addLayout(ans_rule)

        # Collapsible parameter editor
        self.param_panel = QFrame()
        self.param_panel.setObjectName("paramPanel")
        self.param_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.param_layout = QHBoxLayout(self.param_panel)
        self.param_layout.setContentsMargins(12, 8, 12, 8)
        self.param_layout.setSpacing(10)
        self.param_panel.setVisible(False)
        rb_lay.addWidget(self.param_panel)

        self.lbl_notes = QLabel("")
        self.lbl_notes.setProperty("role", "notesBox")
        self.lbl_notes.setWordWrap(True)
        self.lbl_notes.setVisible(False)
        rb_lay.addWidget(self.lbl_notes)

        # Vertical splitter: Case table (top) + Trace table (bottom)
        v_split = QSplitter(Qt.Orientation.Vertical)

        case_box = QWidget()
        cb_lay = QVBoxLayout(case_box)
        cb_lay.setContentsMargins(0, 2, 0, 8)
        cb_lay.setSpacing(8)

        case_hdr = QHBoxLayout()
        case_hdr.setSpacing(8)
        self.lbl_case_hdr = QLabel("Case terpilih")
        self.lbl_case_hdr.setProperty("role", "sectionTitle")
        self.case_search = QLineEdit()
        self.case_search.setPlaceholderText("Cari Case ID…")
        self.case_search.setFixedWidth(210)
        self.case_search.textChanged.connect(self._on_case_search)
        self.btn_open_explorer = QPushButton("Buka rincian di Kasus")
        self.btn_open_explorer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_explorer.setEnabled(False)
        self.btn_open_explorer.clicked.connect(self._open_selected_in_explorer)
        case_hdr.addWidget(self.lbl_case_hdr)
        case_hdr.addStretch()
        case_hdr.addWidget(self.case_search)
        case_hdr.addWidget(self.btn_open_explorer)
        cb_lay.addLayout(case_hdr)

        self._case_model = DataFrameTableModel(parent=self)
        self._case_search_timer = QTimer(self)
        self._case_search_timer.setSingleShot(True)
        self._case_search_timer.setInterval(150)
        self._case_search_timer.timeout.connect(self._apply_case_search)

        case_table_card = QFrame()
        case_table_card.setProperty("tableCard", "true")
        case_table_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ctc_lay = QVBoxLayout(case_table_card)
        ctc_lay.setContentsMargins(6, 6, 6, 6)

        self.case_table = QTableView()
        self.case_table.setModel(self._case_model)
        self.case_table.setSortingEnabled(True)
        self.case_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.case_table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.case_table.selectionModel().currentRowChanged.connect(self._on_case_selected)
        ctc_lay.addWidget(self.case_table)
        cb_lay.addWidget(case_table_card)
        v_split.addWidget(case_box)

        trace_box = QWidget()
        tb_lay = QVBoxLayout(trace_box)
        tb_lay.setContentsMargins(0, 8, 0, 0)
        tb_lay.setSpacing(8)

        trace_hdr = QHBoxLayout()
        self.lbl_trace_hdr = QLabel("Pilih case di atas untuk melihat trace")
        self.lbl_trace_hdr.setProperty("role", "sectionTitle")
        self.lbl_hl_legend = QWidget()
        hl_lay = QHBoxLayout(self.lbl_hl_legend)
        hl_lay.setContentsMargins(0, 0, 0, 0)
        hl_lay.setSpacing(6)
        swatch = QFrame()
        swatch.setFixedSize(13, 13)
        swatch.setStyleSheet(
            f"background:{COLORS['trace_highlight']};border:1px solid {COLORS['border_strong']};border-radius:3px;"
        )
        hl_txt = QLabel("event pemicu aturan")
        hl_txt.setProperty("role", "muted")
        hl_lay.addWidget(swatch)
        hl_lay.addWidget(hl_txt)
        self.lbl_hl_legend.setVisible(False)
        trace_hdr.addWidget(self.lbl_trace_hdr)
        trace_hdr.addStretch()
        trace_hdr.addWidget(self.lbl_hl_legend)
        tb_lay.addLayout(trace_hdr)

        trace_table_card = QFrame()
        trace_table_card.setProperty("tableCard", "true")
        trace_table_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ttc_lay = QVBoxLayout(trace_table_card)
        ttc_lay.setContentsMargins(6, 6, 6, 6)

        self._trace_model = DataFrameTableModel(parent=self)
        self.trace_table = QTableView()
        self.trace_table.setModel(self._trace_model)
        self.trace_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.trace_table.verticalHeader().setVisible(False)
        self.trace_table.verticalHeader().setDefaultSectionSize(34)
        ttc_lay.addWidget(self.trace_table)
        tb_lay.addWidget(trace_table_card)
        v_split.addWidget(trace_box)

        v_split.setSizes([240, 260])
        rb_lay.addWidget(v_split, stretch=1)
        r_lay.addWidget(self.result_body, stretch=1)

        self.splitter.addWidget(right_pane)
        self.splitter.setSizes([310, 720])
        self.splitter.setVisible(False)

        self._items[self._current_code].set_selected(True)

    def set_busy(self, busy: bool) -> None:
        self.btn_run_all.setEnabled(not busy and self._log is not None)
        self.btn_run_one.setEnabled(not busy and self._log is not None)
        self.btn_reset.setEnabled(not busy and bool(self._results))

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self._results.clear()
        for item in self._items.values():
            item.set_result(None)

        acts_low = {str(a).strip().lower() for a in log.df["concept:name"].unique().tolist()}
        is_bpic_like = "o_accepted" in acts_low or "w_assess potential fraud" in acts_low
        if not is_bpic_like:
            self.lbl_compat_notice.setText(
                f"Catatan: Berkas aktif ({log.file_name}) bukan BPI Challenge 2017. "
                "Soal 11.7 A & B berlaku umum untuk semua log, sedangkan parameter default 11.7 C–E, "
                "11.15, 11.18, dan 11.22 merujuk aktivitas BPIC17 (Anda tetap dapat mengubah parameter aktivitas)."
            )
            self.lbl_compat_notice.setVisible(True)
        else:
            self.lbl_compat_notice.setVisible(False)

        self._empty_wrap.setVisible(False)
        self.splitter.setVisible(True)
        self.set_busy(False)
        self._render_current()

    def clear_log(self) -> None:
        self._log = None
        self._results.clear()
        self.splitter.setVisible(False)
        self._empty_wrap.setVisible(True)

    def set_results(self, results: dict[str, AnalysisResult]) -> None:
        self._results = dict(results)
        for code, item in self._items.items():
            item.set_result(self._results.get(code))
        self.btn_reset.setEnabled(bool(self._results))
        self._render_current()

    def update_single_result(self, res: AnalysisResult) -> None:
        self._results[res.code] = res
        if res.code in self._items:
            self._items[res.code].set_result(res)
        self.btn_reset.setEnabled(True)
        if res.code == self._current_code:
            self._render_current()

    def _select_question(self, code: str) -> None:
        if code == self._current_code:
            return
        self._items[self._current_code].set_selected(False)
        self._current_code = code
        self._items[self._current_code].set_selected(True)
        self.param_panel.setVisible(False)
        self.case_search.clear()
        self._render_current()

    def _toggle_params(self) -> None:
        vis = not self.param_panel.isVisible()
        if vis:
            self._rebuild_param_editor()
        self.param_panel.setVisible(vis)

    def _rebuild_param_editor(self) -> None:
        while self.param_layout.count():
            child = self.param_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._param_widgets.clear()

        defaults = get_default_parameters(self._current_code)
        if not defaults or self._log is None:
            return

        current_res = self._results.get(self._current_code)
        active_params = current_res.parameters if current_res else defaults
        all_acts = sorted(self._log.df["concept:name"].unique().tolist())

        def make_act_combo(val: str) -> QComboBox:
            cb = QComboBox()
            cb.setEditable(True)
            cb.addItems(all_acts)
            idx = cb.findText(val, Qt.MatchFlag.MatchFixedString)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            else:
                cb.setCurrentText(val)
            cb.setMinimumWidth(180)
            return cb

        if "activity" in defaults:
            self.param_layout.addWidget(QLabel("Aktivitas:"))
            cb = make_act_combo(str(active_params.get("activity", defaults["activity"])))
            self.param_layout.addWidget(cb)
            self._param_widgets["activity"] = cb

        if "first_activity" in defaults:
            self.param_layout.addWidget(QLabel("Pertama:"))
            cb1 = make_act_combo(str(active_params.get("first_activity", defaults["first_activity"])))
            self.param_layout.addWidget(cb1)
            self._param_widgets["first_activity"] = cb1

            self.param_layout.addWidget(QLabel("Kemudian:"))
            cb2 = make_act_combo(str(active_params.get("second_activity", defaults["second_activity"])))
            self.param_layout.addWidget(cb2)
            self._param_widgets["second_activity"] = cb2

        if "lifecycle" in defaults:
            self.param_layout.addWidget(QLabel("Lifecycle:"))
            cb_lc = QComboBox()
            cb_lc.setEditable(True)
            lc_vals = self._log.validation.lifecycle_values or ["complete"]
            cb_lc.addItems(lc_vals)
            cb_lc.setCurrentText(str(active_params.get("lifecycle", defaults["lifecycle"])))
            cb_lc.setFixedWidth(110)
            self.param_layout.addWidget(cb_lc)
            self._param_widgets["lifecycle"] = cb_lc

        if "min_occurrences" in defaults:
            self.param_layout.addWidget(QLabel("Min:"))
            sp = QSpinBox()
            sp.setRange(1, 50)
            sp.setValue(int(active_params.get("min_occurrences", defaults["min_occurrences"])))
            sp.setFixedWidth(65)
            self.param_layout.addWidget(sp)
            self._param_widgets["min_occurrences"] = sp

        btn_apply = QPushButton("Terapkan")
        btn_apply.setProperty("primary", "true")
        btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply.clicked.connect(self._apply_custom_params)
        btn_def = QPushButton("Default soal")
        btn_def.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_def.clicked.connect(self._reset_default_params)
        self.param_layout.addWidget(btn_apply)
        self.param_layout.addWidget(btn_def)
        self.param_layout.addStretch()

    def _collect_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        for k, w in self._param_widgets.items():
            if isinstance(w, QComboBox):
                params[k] = w.currentText().strip()
            elif isinstance(w, QSpinBox):
                params[k] = int(w.value())
        return params

    def _apply_custom_params(self) -> None:
        self.run_single_requested.emit(self._current_code, self._collect_params())

    def _reset_default_params(self) -> None:
        self.param_panel.setVisible(False)
        self.run_single_requested.emit(self._current_code, {})

    def _emit_run_single(self) -> None:
        params = self._collect_params() if self.param_panel.isVisible() else {}
        self.run_single_requested.emit(self._current_code, params)

    def _render_current(self) -> None:
        res = self._results.get(self._current_code)
        meta = QUESTION_META[self._current_code]
        self._current_case_id = None
        self.btn_open_explorer.setEnabled(False)

        has_params = bool(get_default_parameters(self._current_code))
        self.btn_toggle_params.setVisible(has_params)

        if res is None:
            self.lbl_title.setText(f"{self._current_code} — {meta['short']}")
            self.lbl_question.setText("")
            self.lbl_expl_badge.setVisible(False)
            self.btn_run_one.setText("Jalankan soal ini")
            self.btn_export_one.setEnabled(False)
            self._not_run_wrap.setVisible(True)
            self.result_body.setVisible(False)
            return

        self._not_run_wrap.setVisible(False)
        self.result_body.setVisible(True)
        self.lbl_title.setText(res.title)
        self.lbl_question.setText(res.question_text)
        self.lbl_expl_badge.setVisible(res.is_exploration)
        self.btn_run_one.setText("Jalankan ulang")
        self.btn_export_one.setEnabled(True)

        self.lbl_answer_val.setText(res.primary_value_display)
        self.lbl_answer_unit.setText(res.primary_unit)
        self.lbl_answer_sub.setText(res.secondary_display)

        self.lbl_rule.setText(res.rule_description)
        param_txt = ""
        if res.parameters:
            param_txt = " · Parameter: " + ", ".join(f"{k}={v}" for k, v in res.parameters.items())
        self.lbl_denom.setText(
            f"Dari total {format_int_id(res.denominator)} case{param_txt} · "
            f"{format_float_id(res.elapsed_seconds, 2)} detik"
        )

        if res.extra_notes:
            self.lbl_notes.setText(res.extra_notes)
            self.lbl_notes.setVisible(True)
        else:
            self.lbl_notes.setVisible(False)

        self.lbl_case_hdr.setText(f"Case terpilih ({format_int_id(len(res.cases_df))})")
        self.case_table.setSortingEnabled(False)
        self._case_model.set_dataframe(res.cases_df, float_decimals=2)
        configure_fast_table(self.case_table, self._case_model, row_height=34)
        self.case_table.setSortingEnabled(True)

        self.lbl_hl_legend.setVisible(bool(res.trigger_indices))

        if len(res.cases_df) > 0:
            first_idx = self._case_model.index(0, 0)
            self.case_table.selectRow(0)
            self._on_case_selected(first_idx, None)
        else:
            self.lbl_trace_hdr.setText("Tidak ada case yang memenuhi kriteria filter.")
            self._trace_model.set_dataframe(pd.DataFrame())

    def _on_case_search(self, _text: str) -> None:
        self._case_search_timer.start()

    def _apply_case_search(self) -> None:
        self._case_model.set_search_text(self.case_search.text(), search_cols=[0])
        if self._case_model.rowCount() > 0:
            self.case_table.selectRow(0)
            self._on_case_selected(self._case_model.index(0, 0), None)

    def _on_case_selected(self, current, _previous) -> None:
        if self._log is None or not current.isValid():
            return
        res = self._results.get(self._current_code)
        if res is None:
            return
        row = current.row()
        if row < 0 or row >= self._case_model.rowCount():
            return
        case_id = str(self._case_model.get_cell_raw(row, 0))
        self._current_case_id = case_id
        self.btn_open_explorer.setEnabled(True)

        trace_df = self._log.get_case_trace(case_id)
        disp_df = format_trace_for_display(trace_df, show_extra_attrs=False)
        hl_rows = res.trigger_indices.get(case_id, set())

        self._trace_model.set_dataframe(disp_df, highlight_rows=hl_rows)
        configure_fast_table(self.trace_table, self._trace_model, row_height=34)

        meta = self._log.case_meta.get(case_id)
        dur_txt = f" · {format_float_id(meta[3], 2)} hari" if meta is not None else ""
        self.lbl_trace_hdr.setText(f"Trace: {case_id} ({format_int_id(len(trace_df))} event{dur_txt})")

    def _open_selected_in_explorer(self) -> None:
        if self._current_case_id:
            self.open_in_explorer_requested.emit(self._current_code, self._current_case_id)

    def _export_current(self) -> None:
        res = self._results.get(self._current_code)
        if res is None:
            return
        slug = res.code.lower().replace(" ", "_").replace(".", "_")
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"Simpan CSV — {res.code}",
            f"case_{slug}.csv",
            "CSV Files (*.csv)",
        )
        if path:
            self.export_single_requested.emit(self._current_code, path)
