"""F01 & F08: Fluxicon Disco 2-Column Dataset & Attribute Mapping Studio Page."""

from __future__ import annotations

import os

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.models import AttributeMapping, EventLogData, format_float_id, format_int_id
from gui.style import COLORS, MONO_FONT_FAMILY
from gui.table_models import DataFrameTableModel, configure_fast_table


def _format_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{format_float_id(num_bytes / (1024 * 1024), 2)} MB"
    if num_bytes >= 1024:
        return f"{format_float_id(num_bytes / 1024, 1)} KB"
    return f"{num_bytes} B"


class DataPage(QWidget):
    """Fluxicon Disco 'Dataset' View: Full-width Import Bar + 2-Column Metadata/Mapping & Live XES Schema Table."""

    file_selected = Signal(str)
    remap_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._log: EventLogData | None = None
        self._error_detail_text = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # ---- Top Import & Quick Dataset Bar ----
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        self.drop_zone.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        dz_lay = QHBoxLayout(self.drop_zone)
        dz_lay.setContentsMargins(16, 12, 16, 12)
        dz_lay.setSpacing(10)

        self.btn_choose = QPushButton("Pilih Berkas XES (.xes / .xes.gz)…")
        self.btn_choose.setProperty("discoAccent", "true")
        self.btn_choose.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_choose.clicked.connect(self._open_file_dialog)
        dz_lay.addWidget(self.btn_choose)

        self.btn_bpi2012 = QPushButton("Muat BPI Challenge 2012")
        self.btn_bpi2012.setProperty("primary", "true")
        self.btn_bpi2012.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bpi2012.clicked.connect(self._load_bpi2012_shortcut)
        dz_lay.addWidget(self.btn_bpi2012)

        self.btn_sepsis = QPushButton("Muat Sepsis Cases (Tahap 2)")
        self.btn_sepsis.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sepsis.clicked.connect(self._load_sepsis_shortcut)
        dz_lay.addWidget(self.btn_sepsis)

        self.btn_synthetic = QPushButton("Muat Log Sintetis Uji")
        self.btn_synthetic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_synthetic.clicked.connect(self._load_synthetic)
        dz_lay.addWidget(self.btn_synthetic)

        dz_hint = QLabel("atau tarik & lepas (drag-and-drop) berkas XES ke jendela ini")
        dz_hint.setProperty("role", "muted")
        dz_lay.addWidget(dz_hint)
        dz_lay.addStretch()
        root.addWidget(self.drop_zone)

        self.btn_bpi2012.setVisible(self._find_bpi2012_path() is not None)
        self.btn_sepsis.setVisible(self._find_sepsis_path() is not None)

        # ---- Error Box ----
        self.error_box = QWidget()
        err_lay = QVBoxLayout(self.error_box)
        err_lay.setContentsMargins(0, 0, 0, 0)
        err_lay.setSpacing(6)
        self.lbl_error = QLabel()
        self.lbl_error.setProperty("role", "error")
        self.lbl_error.setWordWrap(True)
        err_lay.addWidget(self.lbl_error)

        self.btn_toggle_detail = QPushButton("Lihat detail teknis")
        self.btn_toggle_detail.setProperty("link", "true")
        self.btn_toggle_detail.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_detail.clicked.connect(self._toggle_error_detail)
        err_lay.addWidget(self.btn_toggle_detail, alignment=Qt.AlignmentFlag.AlignLeft)

        self.txt_error_detail = QTextEdit()
        self.txt_error_detail.setReadOnly(True)
        self.txt_error_detail.setMaximumHeight(130)
        self.txt_error_detail.setVisible(False)
        err_lay.addWidget(self.txt_error_detail)
        self.error_box.setVisible(False)
        root.addWidget(self.error_box)

        # ---- Empty Welcome Card when no log loaded ----
        self.empty_card = QFrame()
        self.empty_card.setProperty("emptyCard", "true")
        self.empty_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ec_lay = QVBoxLayout(self.empty_card)
        ec_lay.setContentsMargins(28, 26, 28, 26)
        ec_lay.setSpacing(8)
        ec_title = QLabel("Selamat Datang di PM4Py Process Mining Studio")
        ec_title.setProperty("role", "pageTitle")
        ec_desc = QLabel(
            "Pilih berkas event log standar XES (.xes atau .xes.gz) menggunakan tombol di atas. "
            "Aplikasi akan memetakan Case ID, Activity, dan Timestamp secara otomatis, lalu membuka "
            "fitur Process Discovery (Map), Statistics, Cases, dan Latihan BPIC17."
        )
        ec_desc.setProperty("role", "pageDesc")
        ec_desc.setWordWrap(True)
        ec_lay.addWidget(ec_title)
        ec_lay.addWidget(ec_desc)
        root.addWidget(self.empty_card)

        # ---- 2-Column Studio Inspector (Left: Metadata & Column Mapping | Right: Full XES Attribute Table) ----
        self.info_splitter = QSplitter(Qt.Orientation.Horizontal)

        left_col = QWidget()
        lc_lay = QVBoxLayout(left_col)
        lc_lay.setContentsMargins(0, 0, 6, 0)
        lc_lay.setSpacing(12)

        # Card 1: File & Log Summary
        meta_card = QFrame()
        meta_card.setProperty("card", "true")
        meta_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        mc_lay = QVBoxLayout(meta_card)
        mc_lay.setContentsMargins(16, 14, 16, 14)
        mc_lay.setSpacing(8)

        mc_hdr = QLabel("Ringkasan Berkas & Event Log")
        mc_hdr.setProperty("role", "sectionTitle")
        mc_lay.addWidget(mc_hdr)

        meta_grid = QGridLayout()
        meta_grid.setHorizontalSpacing(18)
        meta_grid.setVerticalSpacing(6)
        meta_grid.setColumnMinimumWidth(0, 135)

        self._meta_labels: dict[str, QLabel] = {}
        for row_idx, (key, caption) in enumerate(
            [
                ("file", "Berkas Aktif"),
                ("path", "Lokasi Path"),
                ("load_time", "Waktu Impor"),
                ("cases", "Jumlah Case"),
                ("events", "Jumlah Event"),
                ("activities", "Jumlah Aktivitas"),
                ("variants", "Jumlah Varian"),
            ]
        ):
            k_lbl = QLabel(caption)
            k_lbl.setProperty("role", "muted")
            v_lbl = QLabel("—")
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v_lbl.setWordWrap(True)
            meta_grid.addWidget(k_lbl, row_idx, 0, Qt.AlignmentFlag.AlignTop)
            meta_grid.addWidget(v_lbl, row_idx, 1)
            self._meta_labels[key] = v_lbl
        meta_grid.setColumnStretch(1, 1)
        mc_lay.addLayout(meta_grid)
        lc_lay.addWidget(meta_card)

        # Card 2: Attribute Mapping & Validation
        val_card = QFrame()
        val_card.setProperty("card", "true")
        val_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        vc_lay = QVBoxLayout(val_card)
        vc_lay.setContentsMargins(16, 14, 16, 14)
        vc_lay.setSpacing(10)

        req_hdr_row = QHBoxLayout()
        req_hdr = QLabel("Pemetaan Atribut Utama (F08)")
        req_hdr.setProperty("role", "sectionTitle")
        self.btn_toggle_map = QPushButton("Ubah Pemetaan Kolom")
        self.btn_toggle_map.setProperty("link", "true")
        self.btn_toggle_map.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_map.clicked.connect(self._toggle_remap_panel)
        req_hdr_row.addWidget(req_hdr)
        req_hdr_row.addStretch()
        req_hdr_row.addWidget(self.btn_toggle_map)
        vc_lay.addLayout(req_hdr_row)

        self.remap_panel = QFrame()
        self.remap_panel.setObjectName("paramPanel")
        self.remap_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rp_lay = QGridLayout(self.remap_panel)
        rp_lay.setContentsMargins(10, 8, 10, 8)
        rp_lay.setHorizontalSpacing(10)
        rp_lay.setVerticalSpacing(6)

        self.cmb_map_case = QComboBox()
        self.cmb_map_act = QComboBox()
        self.cmb_map_ts = QComboBox()
        rp_lay.addWidget(QLabel("Case ID:"), 0, 0)
        rp_lay.addWidget(self.cmb_map_case, 0, 1)
        rp_lay.addWidget(QLabel("Activity:"), 1, 0)
        rp_lay.addWidget(self.cmb_map_act, 1, 1)
        rp_lay.addWidget(QLabel("Timestamp:"), 2, 0)
        rp_lay.addWidget(self.cmb_map_ts, 2, 1)

        btn_apply_map = QPushButton("Terapkan Pemetaan")
        btn_apply_map.setProperty("primary", "true")
        btn_apply_map.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply_map.clicked.connect(self._apply_remap)
        rp_lay.addWidget(btn_apply_map, 3, 1, alignment=Qt.AlignmentFlag.AlignRight)
        self.remap_panel.setVisible(False)
        vc_lay.addWidget(self.remap_panel)

        self._req_attr_labels: list[QLabel] = []
        for _ in range(3):
            rl = QLabel()
            rl.setTextFormat(Qt.TextFormat.RichText)
            vc_lay.addWidget(rl)
            self._req_attr_labels.append(rl)

        div_mid = QFrame()
        div_mid.setProperty("divider", "h")
        vc_lay.addWidget(div_mid)

        opt_hdr = QLabel("Atribut Konteks & Organisasi")
        opt_hdr.setProperty("role", "sectionTitle")
        vc_lay.addWidget(opt_hdr)

        self._opt_attr_labels: list[QLabel] = []
        for _ in range(3):
            ol = QLabel()
            ol.setWordWrap(True)
            ol.setTextFormat(Qt.TextFormat.RichText)
            vc_lay.addWidget(ol)
            self._opt_attr_labels.append(ol)

        self.lbl_warnings = QLabel()
        self.lbl_warnings.setProperty("role", "warning")
        self.lbl_warnings.setWordWrap(True)
        self.lbl_warnings.setVisible(False)
        vc_lay.addWidget(self.lbl_warnings)

        self.lbl_ordering = QLabel()
        self.lbl_ordering.setProperty("role", "metaMuted")
        self.lbl_ordering.setWordWrap(True)
        vc_lay.addWidget(self.lbl_ordering)
        vc_lay.addStretch()

        lc_lay.addWidget(val_card, stretch=1)
        self.info_splitter.addWidget(left_col)

        # Right Column: Live XES Schema & Fill-Rate Table (zero wasted space!)
        right_card = QFrame()
        right_card.setProperty("tableCard", "true")
        right_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rc_lay = QVBoxLayout(right_card)
        rc_lay.setContentsMargins(0, 0, 0, 0)
        rc_lay.setSpacing(0)

        rc_hdr = QFrame()
        rc_hdr.setObjectName("inspectorSectionHdr")
        rc_hdr.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rch_lay = QHBoxLayout(rc_hdr)
        rch_lay.setContentsMargins(12, 7, 12, 7)
        self.lbl_schema_hdr = QLabel("SKEMA ATRIBUT XES")
        self.lbl_schema_hdr.setProperty("role", "inspectorHeading")
        rch_lay.addWidget(self.lbl_schema_hdr)
        rc_lay.addWidget(rc_hdr)

        self._attr_model = DataFrameTableModel(parent=self)
        self.attr_table = QTableView()
        self.attr_table.setModel(self._attr_model)
        self.attr_table.setSortingEnabled(True)
        self.attr_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        rc_lay.addWidget(self.attr_table, stretch=1)

        self.info_splitter.addWidget(right_card)
        self.info_splitter.setSizes([500, 560])
        self.info_splitter.setVisible(False)
        root.addWidget(self.info_splitter, stretch=1)
        root.addStretch()

    def _find_bpi2012_path(self) -> str | None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for fname in (
            "BPI_Challenge_2012.xes",
            "BPI Challenge 2012.xes",
            "BPI_Challenge_2012.xes.gz",
            "BPI Challenge 2012.xes.gz",
        ):
            p = os.path.join(base_dir, fname)
            if os.path.isfile(p):
                return p
        return None

    def _find_sepsis_path(self) -> str | None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for fname in ("Sepsis Cases - Event Log.xes", "Sepsis Cases - Event Log.xes.gz"):
            p = os.path.join(base_dir, fname)
            if os.path.isfile(p):
                return p
        return None

    def set_busy(self, busy: bool) -> None:
        self.btn_choose.setEnabled(not busy)
        self.btn_bpi2012.setEnabled(not busy)
        self.btn_sepsis.setEnabled(not busy)
        self.btn_synthetic.setEnabled(not busy)
        self.btn_toggle_map.setEnabled(not busy)

    def clear_log(self) -> None:
        self._log = None
        self.remap_panel.setVisible(False)
        self.info_splitter.setVisible(False)
        self.empty_card.setVisible(True)

    def show_error(self, message: str, detail: str = "") -> None:
        self.clear_log()
        self.lbl_error.setText(f"Gagal memuat berkas event log: {message}")
        self._error_detail_text = detail.strip()
        self.txt_error_detail.setPlainText(self._error_detail_text)
        self.txt_error_detail.setVisible(False)
        self.btn_toggle_detail.setVisible(bool(self._error_detail_text))
        self.btn_toggle_detail.setText("Lihat detail teknis")
        self.error_box.setVisible(True)

    def clear_error(self) -> None:
        self.error_box.setVisible(False)

    def _toggle_error_detail(self) -> None:
        vis = not self.txt_error_detail.isVisible()
        self.txt_error_detail.setVisible(vis)
        self.btn_toggle_detail.setText("Sembunyikan detail teknis" if vis else "Lihat detail teknis")

    def _toggle_remap_panel(self) -> None:
        if self._log is None:
            return
        vis = not self.remap_panel.isVisible()
        if vis:
            cols = [name for name, _dt, _nn in self._log.validation.all_attributes]
            m = self._log.validation.mapping
            for cmb, cur in (
                (self.cmb_map_case, m.case_id_col),
                (self.cmb_map_act, m.activity_col),
                (self.cmb_map_ts, m.timestamp_col),
            ):
                cmb.clear()
                cmb.addItems(cols)
                idx = cmb.findText(cur)
                if idx >= 0:
                    cmb.setCurrentIndex(idx)
        self.remap_panel.setVisible(vis)

    def _apply_remap(self) -> None:
        if self._log is None:
            return
        new_map = AttributeMapping(
            case_id_col=self.cmb_map_case.currentText().strip(),
            activity_col=self.cmb_map_act.currentText().strip(),
            timestamp_col=self.cmb_map_ts.currentText().strip(),
            resource_col=self._log.validation.mapping.resource_col,
        )
        self.remap_panel.setVisible(False)
        self.remap_requested.emit(new_map)

    def set_log(self, log: EventLogData) -> None:
        self._log = log
        self.clear_error()
        self.empty_card.setVisible(False)
        self.remap_panel.setVisible(False)

        self._meta_labels["file"].setText(
            f"<b>{log.file_name}</b> &nbsp;<span style='color:{COLORS['text_secondary']}'>"
            f"({_format_size(log.file_size_bytes)})</span>"
        )
        self._meta_labels["path"].setText(log.file_path)
        self._meta_labels["load_time"].setText(f"{format_float_id(log.load_seconds, 2)} detik")
        self._meta_labels["cases"].setText(format_int_id(log.total_cases))
        self._meta_labels["events"].setText(format_int_id(log.total_events))
        self._meta_labels["activities"].setText(format_int_id(log.total_activities))
        self._meta_labels["variants"].setText(format_int_id(log.total_variants))

        v = log.validation
        m = v.mapping
        ok_mark = f"<span style='color:{COLORS['success']};font-weight:700'>✓</span>"
        no_mark = f"<span style='color:{COLORS['danger']};font-weight:700'>✕</span>"
        info_mark = f"<span style='color:{COLORS['text_muted']};font-weight:700'>•</span>"
        mono = f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace;font-size:12px;"
        sec = f"color:{COLORS['text_secondary']};font-size:12px;"

        def _fmt_mapped(label_role: str, src_col: str, canonical: str, ok: bool) -> str:
            arrow = f" → {canonical}" if src_col != canonical else ""
            return (
                f"{ok_mark if ok else no_mark}&nbsp; <b>{label_role}:</b> "
                f"<span style='{mono}'>{src_col}{arrow}</span>"
            )

        req_lines = [
            _fmt_mapped("Case ID", m.case_id_col, "case:concept:name", v.has_case_id),
            _fmt_mapped("Activity", m.activity_col, "concept:name", v.has_activity),
            _fmt_mapped("Timestamp", m.timestamp_col, "time:timestamp", v.has_timestamp),
        ]
        for lbl, html_txt in zip(self._req_attr_labels, req_lines):
            lbl.setText(html_txt)

        if v.has_lifecycle:
            lc_str = ", ".join(v.lifecycle_values) if v.lifecycle_values else "(kosong)"
            lc_line = (
                f"{ok_mark}&nbsp; <span style='{mono}'>lifecycle:transition</span> "
                f"<span style='{sec}'>— {lc_str}</span>"
            )
        else:
            lc_line = (
                f"{info_mark}&nbsp; <span style='{mono}'>lifecycle:transition</span> "
                f"<span style='{sec}'>— tidak tersedia</span>"
            )

        if v.has_resource:
            res_extra = f"{format_int_id(v.resource_count)} resource unik"
            if v.missing_resource_events > 0:
                res_extra += f" ({format_int_id(v.missing_resource_events)} kosong)"
            res_line = (
                f"{ok_mark}&nbsp; <span style='{mono}'>org:resource</span> "
                f"<span style='{sec}'>— {res_extra}</span>"
            )
        else:
            res_line = (
                f"{info_mark}&nbsp; <span style='{mono}'>org:resource</span> "
                f"<span style='{sec}'>— tidak tersedia</span>"
            )

        if v.has_group:
            grp_line = (
                f"{ok_mark}&nbsp; <span style='{mono}'>org:group</span> "
                f"<span style='{sec}'>— {format_int_id(v.group_count)} grup/departemen unik</span>"
            )
        else:
            grp_line = (
                f"{info_mark}&nbsp; <span style='{mono}'>org:group</span> "
                f"<span style='{sec}'>— tidak tersedia</span>"
            )

        self._opt_attr_labels[0].setText(lc_line)
        self._opt_attr_labels[1].setText(res_line)
        self._opt_attr_labels[2].setText(grp_line)

        if v.warnings:
            self.lbl_warnings.setText("\n".join(v.warnings))
            self.lbl_warnings.setVisible(True)
        else:
            self.lbl_warnings.setVisible(False)

        self.lbl_ordering.setText(log.ordering_policy)

        # Populate live XES attribute schema table on right column
        attr_rows = []
        tot_ev = max(1, log.total_events)
        for col_name, dt_str, non_null in v.all_attributes:
            fill_pct = round(non_null / tot_ev * 100.0, 1)
            attr_rows.append(
                {
                    "Atribut XES": col_name,
                    "Tipe": dt_str,
                    "Event Terisi": int(non_null),
                    "% Terisi": fill_pct,
                }
            )
        attr_df = pd.DataFrame(attr_rows)
        self.lbl_schema_hdr.setText(f"SKEMA ATRIBUT XES ({len(attr_rows)} KOLOM)")
        self.attr_table.setSortingEnabled(False)
        self._attr_model.set_dataframe(attr_df, float_decimals=1)
        configure_fast_table(self.attr_table, self._attr_model, row_height=31)
        self.attr_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.attr_table.setSortingEnabled(True)

        self.info_splitter.setVisible(True)

    def _open_file_dialog(self) -> None:
        proj_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        start_dir = os.path.dirname(self._log.file_path) if self._log else proj_root
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih Event Log XES",
            start_dir,
            "Event Log XES (*.xes *.xes.gz);;Semua File (*.*)",
        )
        if path:
            self.file_selected.emit(path)

    def _load_bpi2012_shortcut(self) -> None:
        p = self._find_bpi2012_path()
        if p:
            self.file_selected.emit(p)

    def _load_sepsis_shortcut(self) -> None:
        p = self._find_sepsis_path()
        if p:
            self.file_selected.emit(p)

    def _load_synthetic(self) -> None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        synth_path = os.path.join(base_dir, "tests", "synthetic_edge_cases.xes")
        if not os.path.isfile(synth_path):
            from tests.synthetic_log import write_synthetic_xes

            write_synthetic_xes(synth_path)
        self.file_selected.emit(synth_path)

    def _set_drop_active(self, active: bool) -> None:
        self.drop_zone.setProperty("dragActive", "true" if active else "false")
        self.drop_zone.style().unpolish(self.drop_zone)
        self.drop_zone.style().polish(self.drop_zone)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                low = url.toLocalFile().lower()
                if low.endswith(".xes") or low.endswith(".xes.gz"):
                    self._set_drop_active(True)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_drop_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_drop_active(False)
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            low = path.lower()
            if low.endswith(".xes") or low.endswith(".xes.gz"):
                self.file_selected.emit(path)
                return
