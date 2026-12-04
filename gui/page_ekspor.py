"""F07 & F12: Halaman Ekspor — batch CSV export for Discovery Evaluations and Exercise Results."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.models import AnalysisResult, DiscoveryModelResult, EventLogData, format_int_id
from gui.style import COLORS, MONO_FONT_FAMILY, wrap_empty_state


class EksporPage(QWidget):
    """Halaman Ekspor: pilih jenis berkas CSV (Evaluasi Discovery Tahap 2 & Soal BPIC17 Tahap 1)."""

    export_requested = Signal(str, bool, bool, bool, bool)  # dir, summary, cases, evidence, discovery

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log: EventLogData | None = None
        self._results: dict[str, AnalysisResult] = {}
        self._discovery_runs: dict[str, DiscoveryModelResult] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        body = QWidget()
        body.setProperty("surface", "true")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        scroll.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(32, 28, 32, 28)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.empty_label = QLabel(
            "Jalankan Process Discovery di halaman Discovery atau analisis soal di halaman Soal BPIC17 terlebih dahulu."
        )
        self.empty_label.setProperty("role", "muted")
        self._empty_wrap = wrap_empty_state(self.empty_label)
        root.addWidget(self._empty_wrap)

        self.content = QWidget()
        self.content.setMaximumWidth(920)
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        root.addWidget(self.content)

        hdr_box = QVBoxLayout()
        hdr_box.setSpacing(4)
        title = QLabel("Ekspor Hasil (CSV Bermetadata)")
        title.setProperty("role", "pageTitle")
        hdr_box.addWidget(title)

        sub = QLabel(
            "Setiap berkas CSV menyertakan metadata event log, pemetaan atribut, parameter eksekusi, dan versi PM4Py."
        )
        sub.setProperty("role", "pageDesc")
        sub.setWordWrap(True)
        hdr_box.addWidget(sub)
        lay.addLayout(hdr_box)

        self.lbl_ready = QLabel("")
        self.lbl_ready.setProperty("role", "muted")
        lay.addWidget(self.lbl_ready)

        card = QFrame()
        card.setProperty("card", "true")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(16, 12, 16, 16)
        c_lay.setSpacing(12)

        self.chk_discovery = self._add_option_row(
            c_lay,
            "Evaluasi Process Discovery & Kualitas Model (Tahap 2)",
            "evaluasi_model_discovery.csv",
            True,
        )
        self.chk_summary = self._add_option_row(
            c_lay, "Ringkasan jawaban latihan BPIC17 (Tahap 1)", "jawaban_ringkas.csv", True
        )
        self.chk_cases = self._add_option_row(
            c_lay, "Daftar case per soal BPIC17", "case_<soal>.csv", True
        )
        self.chk_evidence = self._add_option_row(
            c_lay, "Event bukti per soal BPIC17", "bukti_<soal>.csv", False
        )

        dir_row = QHBoxLayout()
        dir_row.setSpacing(10)
        lbl_dir = QLabel("Folder tujuan")
        lbl_dir.setProperty("role", "muted")
        default_out = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hasil_ekspor"
        )
        self.txt_dir = QLineEdit(default_out)
        self.txt_dir.setStyleSheet(
            f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace;font-size:12px;"
        )
        self.btn_browse = QPushButton("Ubah…")
        self.btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse.clicked.connect(self._browse_dir)
        dir_row.addWidget(lbl_dir)
        dir_row.addWidget(self.txt_dir, stretch=1)
        dir_row.addWidget(self.btn_browse)
        c_lay.addLayout(dir_row)

        act_row = QHBoxLayout()
        self.btn_export = QPushButton("Ekspor CSV")
        self.btn_export.setProperty("primary", "true")
        self.btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export.clicked.connect(self._trigger_export)
        act_row.addWidget(self.btn_export)
        act_row.addStretch()
        c_lay.addLayout(act_row)

        lay.addWidget(card)

        self.lbl_feedback = QLabel("")
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.lbl_feedback.setVisible(False)
        lay.addWidget(self.lbl_feedback)

        lay.addStretch()
        self.content.setVisible(False)

    def _add_option_row(
        self, parent_lay: QVBoxLayout, label: str, filename_hint: str, checked: bool
    ) -> QCheckBox:
        row_w = QFrame()
        row_w.setObjectName("exportOptionRow")
        row_w.setStyleSheet(
            f"QFrame#exportOptionRow {{ border: none; border-bottom: 1px solid {COLORS['border']}; }}"
        )
        rl = QHBoxLayout(row_w)
        rl.setContentsMargins(0, 10, 0, 10)
        chk = QCheckBox(label)
        chk.setChecked(checked)
        hint = QLabel(filename_hint)
        hint.setStyleSheet(
            f"color: {COLORS['text_muted']}; "
            f"font-family:'{MONO_FONT_FAMILY}',Consolas,monospace; font-size:12px;"
        )
        rl.addWidget(chk)
        rl.addStretch()
        rl.addWidget(hint)
        parent_lay.addWidget(row_w)
        return chk

    def set_state(
        self,
        log: EventLogData | None,
        results: dict[str, AnalysisResult],
        discovery_runs: dict[str, DiscoveryModelResult] | None = None,
    ) -> None:
        self._log = log
        self._results = dict(results)
        self._discovery_runs = dict(discovery_runs) if discovery_runs else {}

        has_q = len(self._results) > 0
        has_d = len(self._discovery_runs) > 0
        has_any = log is not None and (has_q or has_d)

        self._empty_wrap.setVisible(not has_any)
        self.content.setVisible(has_any)

        self.chk_discovery.setEnabled(has_d)
        self.chk_discovery.setChecked(has_d)
        self.chk_summary.setEnabled(has_q)
        self.chk_summary.setChecked(has_q)
        self.chk_cases.setEnabled(has_q)
        self.chk_cases.setChecked(has_q)
        self.chk_evidence.setEnabled(has_q)

        if has_any and log is not None:
            parts = []
            if has_d:
                parts.append(f"{format_int_id(len(self._discovery_runs))} model discovery")
            if has_q:
                parts.append(f"{format_int_id(len(self._results))} soal BPIC17")
            self.lbl_ready.setText(f"Siap diekspor ({', '.join(parts)}) · {log.file_name}")

    def _set_feedback_role(self, role: str) -> None:
        self.lbl_feedback.setProperty("role", role)
        self.lbl_feedback.style().unpolish(self.lbl_feedback)
        self.lbl_feedback.style().polish(self.lbl_feedback)

    def show_export_result(self, files: list[str]) -> None:
        names = "\n".join(f"• {os.path.basename(p)}" for p in files)
        self._set_feedback_role("feedbackSuccess")
        self.lbl_feedback.setText(
            f"Berhasil menyimpan {len(files)} berkas CSV ke {self.txt_dir.text()}:\n{names}"
        )
        self.lbl_feedback.setVisible(True)

    def show_export_error(self, message: str) -> None:
        self._set_feedback_role("feedbackError")
        self.lbl_feedback.setText(f"Gagal mengekspor: {message}")
        self.lbl_feedback.setVisible(True)

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Pilih Folder Tujuan", self.txt_dir.text())
        if chosen:
            self.txt_dir.setText(chosen)

    def _trigger_export(self) -> None:
        do_disc = self.chk_discovery.isEnabled() and self.chk_discovery.isChecked()
        do_sum = self.chk_summary.isEnabled() and self.chk_summary.isChecked()
        do_cas = self.chk_cases.isEnabled() and self.chk_cases.isChecked()
        do_evi = self.chk_evidence.isEnabled() and self.chk_evidence.isChecked()

        if not (do_disc or do_sum or do_cas or do_evi):
            self.show_export_error("Pilih minimal satu jenis ekspor yang tersedia terlebih dahulu.")
            return
        self.lbl_feedback.setVisible(False)
        self.export_requested.emit(
            self.txt_dir.text().strip(),
            do_sum,
            do_cas,
            do_evi,
            do_disc,
        )
