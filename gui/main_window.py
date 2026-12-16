"""Main desktop window implementing authentic Fluxicon Disco 4.2.x Brushed-Silver Top Bar & Gray Footer."""

from __future__ import annotations

import os

import pm4py
from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.engine import AnalysisEngine
from core.exporter import (
    export_batch,
    export_discovery_metrics_csv,
    export_single_question_csv,
)
from core.loader import load_xes_file, remap_loaded_log
from core.models import (
    AnalysisResult,
    AttributeMapping,
    DiscoveryModelResult,
    EventLogData,
    OverviewStats,
    format_int_id,
)
from core.overview import compute_overview
from gui.dialog_about import APP_VERSION, AboutDialog
from gui.icons import make_mono_icon, make_nav_icon
from gui.page_data import DataPage
from gui.page_discovery import DiscoveryPage
from gui.page_ekspor import EksporPage
from gui.page_filter import FilterPage, execute_filter_task
from gui.page_kasus import KasusPage
from gui.page_overview import OverviewPage
from gui.page_soal import SoalPage
from gui.workers import FunctionWorker


class MainWindow(QMainWindow):
    """Unified Fluxicon Disco-styled Process Mining Desktop Window (Tahap 1 & Tahap 2)."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Disco · PM4Py Process Mining Studio — Tahap 1 & Tahap 2")
        self.resize(1340, 820)
        self.setMinimumSize(1080, 680)

        self.engine = AnalysisEngine()
        self.thread_pool = QThreadPool.globalInstance()
        self._active_worker: FunctionWorker | None = None

        central = QWidget()
        central.setObjectName("centralRoot")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(central)

        outer_lay = QVBoxLayout(central)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(0)

        # ---- 1. AUTHENTIC FLUXICON DISCO BRUSHED-SILVER TOP HEADER BAR ----
        header = QFrame()
        header.setObjectName("discoHeader")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setFixedHeight(48)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(12, 0, 16, 0)
        h_lay.setSpacing(8)

        self.btn_open = QPushButton("")
        self.btn_open.setProperty("chromeIconBtn", "true")
        self.btn_open.setIcon(make_mono_icon("open_folder", "#4A4A4A", 20))
        self.btn_open.setIconSize(QSize(20, 20))
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.setToolTip("Open / Import Event Log XES (Ctrl+O)")
        h_lay.addWidget(self.btn_open)

        self.lbl_dataset_pill = QLabel("No dataset loaded")
        self.lbl_dataset_pill.setObjectName("discoDatasetPill")
        self.lbl_dataset_pill.setMinimumWidth(190)
        self.lbl_dataset_pill.setMaximumWidth(280)
        h_lay.addWidget(self.lbl_dataset_pill)

        h_lay.addSpacing(18)

        # Center Flush Connected Disco View Tabs (Map | Statistics | Cases | Filter | Dataset | BPIC17)
        # Note: Stack indices remain: 0=Dataset, 1=Statistics, 2=Map, 3=Cases, 4=BPIC17, 5=Export, 6=Filter
        self._nav_buttons: dict[int, QPushButton] = {}
        tab_order = [
            (2, "Map"),
            (1, "Statistics"),
            (3, "Cases"),
            (6, "Filter"),
            (0, "Dataset"),
            (4, "BPIC17"),
        ]
        tabs_row = QHBoxLayout()
        tabs_row.setContentsMargins(0, 12, 0, 0)
        tabs_row.setSpacing(0)
        for page_idx, label in tab_order:
            btn = QPushButton(label)
            btn.setProperty("discoTab", "true")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=page_idx: self.switch_page(i))
            tabs_row.addWidget(btn)
            self._nav_buttons[page_idx] = btn
        h_lay.addLayout(tabs_row)

        h_lay.addStretch()

        self.btn_about = QPushButton("")
        self.btn_about.setProperty("chromeIconBtn", "true")
        self.btn_about.setIcon(make_mono_icon("tentang", "#525252", 18))
        self.btn_about.setIconSize(QSize(18, 18))
        self.btn_about.setToolTip("Tentang & Versi PM4Py")
        self.btn_about.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_about.clicked.connect(self._show_about)
        h_lay.addWidget(self.btn_about)

        brand = QLabel("Disco · PM4Py")
        brand.setObjectName("discoBrand")
        h_lay.addWidget(brand)

        outer_lay.addWidget(header)

        # ---- 2. MAIN WORKSPACE STACK ----
        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")
        self.page_data = DataPage()
        self.page_overview = OverviewPage()
        self.page_discovery = DiscoveryPage()
        self.page_kasus = KasusPage()
        self.page_soal = SoalPage()
        self.page_ekspor = EksporPage()
        self.page_filter = FilterPage()

        self.stack.addWidget(self.page_data)       # 0: Dataset (F01 & F08)
        self.stack.addWidget(self.page_overview)   # 1: Statistics (F02)
        self.stack.addWidget(self.page_discovery)  # 2: Map / Discovery (F09–F12)
        self.stack.addWidget(self.page_kasus)      # 3: Cases (F07)
        self.stack.addWidget(self.page_soal)       # 4: BPIC17 (F03–F06)
        self.stack.addWidget(self.page_ekspor)     # 5: Export (F07 & F12)
        self.stack.addWidget(self.page_filter)     # 6: Filter & Sublog Export
        outer_lay.addWidget(self.stack, stretch=1)

        # ---- 3. FLUXICON DISCO BOTTOM GRAY ACTION BAR ----
        bottom_bar = QFrame()
        bottom_bar.setObjectName("discoBottomBar")
        bottom_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bottom_bar.setFixedHeight(42)
        bb_lay = QHBoxLayout(bottom_bar)
        bb_lay.setContentsMargins(14, 0, 14, 0)
        bb_lay.setSpacing(6)

        self.btn_foot_open = QPushButton(" Open XES")
        self.btn_foot_open.setProperty("footerBtn", "true")
        self.btn_foot_open.setIcon(make_nav_icon("open_folder", 15, dark_bar=True))
        self.btn_foot_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_foot_open.clicked.connect(self.page_data._open_file_dialog)
        bb_lay.addWidget(self.btn_foot_open)

        self.btn_foot_filter = QPushButton(" Filter")
        self.btn_foot_filter.setProperty("footerBtn", "true")
        self.btn_foot_filter.setIcon(make_nav_icon("filter", 15, dark_bar=True))
        self.btn_foot_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_foot_filter.clicked.connect(lambda: self.switch_page(6))
        bb_lay.addWidget(self.btn_foot_filter)

        self.btn_foot_map = QPushButton(" Discovery")
        self.btn_foot_map.setProperty("footerBtn", "true")
        self.btn_foot_map.setIcon(make_nav_icon("discovery", 15, dark_bar=True))
        self.btn_foot_map.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_foot_map.clicked.connect(lambda: self.switch_page(2))
        bb_lay.addWidget(self.btn_foot_map)

        bb_lay.addStretch()

        self.lbl_status = QLabel("Siap")
        self.lbl_status.setStyleSheet("color: #EAEAEA; font-size: 11.5px; background: transparent;")
        bb_lay.addWidget(self.lbl_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(150)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        bb_lay.addWidget(self.progress_bar)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setProperty("footerBtn", "true")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self._cancel_active_task)
        bb_lay.addWidget(self.btn_cancel)

        bb_lay.addStretch()

        self.btn_foot_reset = QPushButton(" Reset")
        self.btn_foot_reset.setProperty("footerBtn", "true")
        self.btn_foot_reset.setIcon(make_nav_icon("reset", 15, dark_bar=True))
        self.btn_foot_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_foot_reset.clicked.connect(self._reset_results)
        bb_lay.addWidget(self.btn_foot_reset)

        self.btn_foot_export = QPushButton(" Export")
        self.btn_foot_export.setProperty("footerBtn", "true")
        self.btn_foot_export.setIcon(make_nav_icon("ekspor", 15, dark_bar=True))
        self.btn_foot_export.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_foot_export.clicked.connect(lambda: self.switch_page(5))
        bb_lay.addWidget(self.btn_foot_export)
        outer_lay.addWidget(bottom_bar)

        # ---- 4. THIN SILVER VERSION STRIP (matching "Version 4.2.6" in screenshots!) ----
        ver_strip = QFrame()
        ver_strip.setObjectName("discoVersionStrip")
        ver_strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ver_strip.setFixedHeight(22)
        vs_lay = QHBoxLayout(ver_strip)
        vs_lay.setContentsMargins(14, 0, 14, 0)
        self.lbl_file_info = QLabel("Belum ada berkas dimuat")
        vs_lay.addWidget(self.lbl_file_info)
        vs_lay.addStretch()
        ver_lbl = QLabel(
            f"Version {APP_VERSION}  ·  PM4Py {getattr(pm4py, '__version__', 'unknown')}"
        )
        vs_lay.addWidget(ver_lbl)
        outer_lay.addWidget(ver_strip)

        # ---- Wire signals ----
        self.btn_open.clicked.connect(self.page_data._open_file_dialog)
        self.page_data.file_selected.connect(self._start_load_file)
        self.page_data.remap_requested.connect(self._start_remap_log)
        self.page_overview.open_case_requested.connect(self._open_case_from_overview)

        self.page_discovery.run_discovery_requested.connect(self._start_discovery)
        self.page_discovery.run_compare_all_requested.connect(self._start_compare_all_discoveries)
        self.page_discovery.export_metrics_requested.connect(self._export_discovery_csv)
        self.page_discovery.petri_viewer.export_completed.connect(
            lambda p: self.lbl_status.setText(f"Petri net disimpan: {os.path.basename(p)}")
        )

        self.page_filter.run_filter_requested.connect(self._start_run_filter)
        self.page_filter.activate_sublog_requested.connect(self._start_load_file)

        self.page_soal.run_all_requested.connect(self._start_run_all)
        self.page_soal.run_single_requested.connect(self._start_run_single)
        self.page_soal.reset_results_requested.connect(self._reset_results)
        self.page_soal.export_single_requested.connect(self._export_single_question)
        self.page_soal.open_in_explorer_requested.connect(self._open_case_from_soal)

        self.page_ekspor.export_requested.connect(self._export_batch)

        # ---- Keyboard shortcuts ----
        QShortcut(QKeySequence("Ctrl+O"), self, self.page_data._open_file_dialog)
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: self.switch_page(6))
        QShortcut(QKeySequence("Ctrl+D"), self, lambda: self.switch_page(2))
        QShortcut(QKeySequence("Ctrl+R"), self, self._shortcut_run_all)
        QShortcut(QKeySequence("Ctrl+E"), self, lambda: self.switch_page(5))
        for idx in range(7):
            QShortcut(QKeySequence(f"Ctrl+{idx + 1}"), self, lambda i=idx: self.switch_page(i))

        self.switch_page(0)

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for page_idx, btn in self._nav_buttons.items():
            btn.setChecked(page_idx == index)

    def _set_busy(self, busy: bool, message: str = "Siap", indeterminate: bool = False) -> None:
        self.btn_open.setEnabled(not busy)
        self.btn_foot_open.setEnabled(not busy)
        self.page_data.set_busy(busy)
        self.page_discovery.set_busy(busy)
        self.page_filter.set_busy(busy)
        self.page_soal.set_busy(busy)
        self.lbl_status.setText(message)
        self.progress_bar.setVisible(busy)
        self.btn_cancel.setVisible(busy)
        if busy:
            if indeterminate:
                self.progress_bar.setRange(0, 0)
            else:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(0)
        else:
            self._active_worker = None

    def _cancel_active_task(self) -> None:
        if self._active_worker is not None:
            self._active_worker.cancel()
            self.lbl_status.setText("Membatalkan…")
            self.btn_cancel.setEnabled(False)

    def _on_progress(self, pct: int, msg: str) -> None:
        self.lbl_status.setText(msg)
        if pct <= 0:
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(min(100, pct))

    def _sync_export_state(self) -> None:
        self.page_ekspor.set_state(
            self.engine.log,
            self.engine.results,
            self.engine.discovery_runs,
        )

    def _clear_all_pages_on_failure(self) -> None:
        self.engine.clear_log()
        self.page_overview.clear_log()
        self.page_discovery.clear_log()
        self.page_filter.clear_log()
        self.page_kasus.clear_log()
        self.page_soal.clear_log()
        self._sync_export_state()
        self.lbl_dataset_pill.setText("No dataset loaded")
        self.lbl_file_info.setText("Belum ada berkas dimuat")

    # ---- Loading & Remapping XES (F01 & F08) ----
    def _load_and_prepare(self, file_path: str, progress_cb=None, cancel_check=None):
        log = load_xes_file(file_path, progress_cb=progress_cb, cancel_check=cancel_check)
        if progress_cb:
            progress_cb(94, "Menghitung statistik event log…")
        overview = compute_overview(log)
        if progress_cb:
            progress_cb(100, "Event log siap.")
        return (log, overview)

    def _start_load_file(self, file_path: str) -> None:
        if self._active_worker is not None:
            return
        self.page_data.clear_error()
        self.btn_cancel.setEnabled(True)
        self._set_busy(True, f"Membaca {os.path.basename(file_path)}…", indeterminate=True)

        worker = FunctionWorker(self._load_and_prepare, file_path, pass_progress=True)
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_load_finished)
        worker.signals.error.connect(self._on_load_error)
        worker.signals.cancelled.connect(self._on_task_cancelled)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _remap_and_prepare(self, mapping: AttributeMapping):
        if self.engine.log is None:
            raise RuntimeError("Belum ada log yang dimuat.")
        remapped = remap_loaded_log(self.engine.log, mapping)
        overview = compute_overview(remapped)
        return (remapped, overview)

    def _start_remap_log(self, mapping: AttributeMapping) -> None:
        if self.engine.log is None or self._active_worker is not None:
            return
        self.page_data.clear_error()
        self.btn_cancel.setEnabled(False)
        self._set_busy(True, "Menerapkan pemetaan atribut…", indeterminate=True)

        worker = FunctionWorker(self._remap_and_prepare, mapping, pass_progress=False)
        worker.signals.finished.connect(self._on_load_finished)
        worker.signals.error.connect(self._on_remap_error)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _on_load_finished(self, payload: tuple[EventLogData, OverviewStats] | EventLogData) -> None:
        if isinstance(payload, tuple):
            log, overview = payload
            overview = self.engine.set_log(log, precomputed_overview=overview)
        else:
            log = payload
            overview = self.engine.set_log(log)

        self.page_data.set_log(log)
        self.page_overview.set_overview(overview)
        self.page_discovery.set_log(log)
        self.page_filter.set_log(log)
        self.page_kasus.set_log(log)
        self.page_soal.set_log(log)
        self._sync_export_state()

        self.lbl_dataset_pill.setText(log.file_name)
        self.lbl_file_info.setText(
            f"{log.file_name}  ·  {format_int_id(log.total_cases)} cases  ·  "
            f"{format_int_id(log.total_events)} events  ·  "
            f"{format_int_id(log.total_activities)} activities"
        )
        self._set_busy(False, f"Loaded in {log.load_seconds:.2f}s")

    def _on_load_error(self, message: str, detail: str) -> None:
        self._clear_all_pages_on_failure()
        self.page_data.show_error(message, detail)
        self._set_busy(False, "Gagal memuat berkas")

    def _on_remap_error(self, message: str, _detail: str) -> None:
        self._set_busy(False, "Pemetaan atribut gagal")
        QMessageBox.warning(self, "Pemetaan Atribut Tidak Valid", message)

    def _on_task_cancelled(self) -> None:
        self.btn_cancel.setEnabled(True)
        self._set_busy(False, "Operasi dibatalkan")

    # ---- Event Log Filtering & Sublog Export ----
    def _start_run_filter(self, source_log: EventLogData, filter_key: str, params: dict) -> None:
        if source_log is None or self._active_worker is not None:
            return
        self.btn_cancel.setEnabled(False)
        self._set_busy(True, f"Menerapkan filter ({filter_key})…", indeterminate=True)

        worker = FunctionWorker(execute_filter_task, source_log, filter_key, params, pass_progress=False)
        worker.signals.finished.connect(self._on_filter_finished)
        worker.signals.error.connect(self._on_filter_error)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _on_filter_finished(self, out) -> None:
        self.page_filter.set_filter_output(out)
        self._set_busy(
            False,
            f"Filter selesai ({format_int_id(out.case_count)} case, {format_int_id(out.event_count)} event) · {out.elapsed_seconds:.2f}s",
        )

    def _on_filter_error(self, message: str, _detail: str) -> None:
        self._set_busy(False, "Filtering gagal")
        QMessageBox.warning(self, "Filtering Tidak Dapat Dijalankan", message)

    # ---- Process Discovery & Model Quality Evaluation (F09–F12) ----
    def _start_discovery(
        self,
        algo_key: str,
        noise_threshold: float,
        subset_max_cases: int | None,
        soundness_timeout: float,
    ) -> None:
        if self.engine.log is None or self._active_worker is not None:
            return
        self.page_discovery.clear_active_result()
        self.btn_cancel.setEnabled(True)
        algo_names = {
            "alpha": "Alpha Miner",
            "heuristics": "Heuristics Miner",
            "inductive": "Inductive Miner",
        }
        algo_name = algo_names.get(algo_key, algo_key)
        self._set_busy(True, f"Running {algo_name}…", indeterminate=False)

        worker = FunctionWorker(
            self.engine.run_discovery,
            algo_key,
            noise_threshold,
            subset_max_cases,
            soundness_timeout,
            pass_progress=True,
        )
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_discovery_finished)
        worker.signals.error.connect(self._on_discovery_error)
        worker.signals.cancelled.connect(self._on_task_cancelled)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _start_compare_all_discoveries(
        self,
        noise_threshold: float,
        subset_max_cases: int | None,
        soundness_timeout: float,
    ) -> None:
        if self.engine.log is None or self._active_worker is not None:
            return
        self.btn_cancel.setEnabled(True)
        self._set_busy(
            True,
            "Menjalankan Alpha, Heuristics, dan Inductive Miner…",
            indeterminate=False,
        )
        worker = FunctionWorker(
            self.engine.run_all_discoveries,
            noise_threshold,
            subset_max_cases,
            soundness_timeout,
            pass_progress=True,
        )
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_compare_all_finished)
        worker.signals.error.connect(self._on_discovery_error)
        worker.signals.cancelled.connect(self._on_task_cancelled)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _on_compare_all_finished(self, results: dict[str, DiscoveryModelResult]) -> None:
        has_runs = len(self.engine.discovery_runs) > 0
        self.page_discovery.set_compare_all_results(results, has_any_runs=has_runs)
        self._sync_export_state()
        total_t = sum(r.discovery_seconds + r.evaluation_seconds for r in results.values())
        self._set_busy(
            False,
            f"Komparasi 3 algoritma selesai · total {total_t:.2f}s",
        )

    def _on_discovery_finished(self, res: DiscoveryModelResult) -> None:
        has_runs = len(self.engine.discovery_runs) > 0
        self.page_discovery.set_discovery_result(res, has_any_runs=has_runs)
        self._sync_export_state()
        total_t = res.discovery_seconds + res.evaluation_seconds
        self._set_busy(
            False,
            f"{res.algorithm_label} selesai · discovery {res.discovery_seconds:.3f}s · total {total_t:.2f}s",
        )

    def _on_discovery_error(self, message: str, detail: str) -> None:
        self.engine.clear_active_discovery()
        self.page_discovery.show_error(message, detail)
        self._set_busy(False, "Process discovery gagal")

    def _export_discovery_csv(self, out_path: str) -> None:
        if self.engine.log is None or not self.engine.discovery_runs:
            return
        try:
            saved = export_discovery_metrics_csv(
                out_path, self.engine.log, self.engine.discovery_runs
            )
            self.lbl_status.setText(f"Evaluasi discovery disimpan: {os.path.basename(saved)}")
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Ekspor CSV Discovery", str(exc))

    # ---- Running BPIC17 Exercises (F03–F06) ----
    def _shortcut_run_all(self) -> None:
        if self.engine.log is not None:
            self.switch_page(4)
            self._start_run_all()

    def _start_run_all(self) -> None:
        if self.engine.log is None or self._active_worker is not None:
            return
        self.btn_cancel.setEnabled(True)
        self._set_busy(True, "Menghitung seluruh soal BPIC17…", indeterminate=False)

        worker = FunctionWorker(self.engine.run_all, pass_progress=True)
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_run_all_finished)
        worker.signals.error.connect(self._on_analysis_error)
        worker.signals.cancelled.connect(self._on_task_cancelled)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _on_run_all_finished(self, results: dict[str, AnalysisResult]) -> None:
        self.page_soal.set_results(results)
        self.page_kasus.update_results(results)
        self._sync_export_state()
        total_sec = sum(r.elapsed_seconds for r in results.values())
        self._set_busy(False, f"Seluruh 8 soal selesai · {total_sec:.2f}s")

    def _start_run_single(self, code: str, params: dict) -> None:
        if self.engine.log is None or self._active_worker is not None:
            return
        self.btn_cancel.setEnabled(True)
        self._set_busy(True, f"Menghitung {code}…", indeterminate=True)

        worker = FunctionWorker(self.engine.run_question, code, params, pass_progress=False)
        worker.signals.finished.connect(self._on_run_single_finished)
        worker.signals.error.connect(self._on_analysis_error)
        worker.signals.cancelled.connect(self._on_task_cancelled)
        self._active_worker = worker
        self.thread_pool.start(worker)

    def _on_run_single_finished(self, res: AnalysisResult) -> None:
        self.page_soal.update_single_result(res)
        self.page_kasus.update_results(self.engine.results)
        self._sync_export_state()
        self._set_busy(False, f"{res.code} selesai · {res.elapsed_seconds:.2f}s")

    def _on_analysis_error(self, message: str, _detail: str) -> None:
        self._set_busy(False, "Analisis gagal")
        QMessageBox.critical(self, "Kesalahan Analisis", message)

    def _reset_results(self) -> None:
        self.engine.clear_results()
        self.page_soal.set_results({})
        self.page_kasus.update_results({})
        self._sync_export_state()
        self.lbl_status.setText("Hasil latihan BPIC17 direset")

    # ---- Navigation helpers ----
    def _open_case_from_overview(self, case_id: str) -> None:
        self.switch_page(3)
        self.page_kasus.focus_case("ALL", case_id)

    def _open_case_from_soal(self, source_code: str, case_id: str) -> None:
        self.switch_page(3)
        self.page_kasus.focus_case(source_code, case_id)

    # ---- Exporting ----
    def _export_single_question(self, code: str, path: str) -> None:
        if self.engine.log is None or code not in self.engine.results:
            return
        try:
            written = export_single_question_csv(
                path, self.engine.log, self.engine.results[code], include_evidence=True
            )
            self.lbl_status.setText(
                f"Ekspor {code} selesai ({len(written)} berkas CSV disimpan)"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Ekspor CSV", str(exc))

    def _export_batch(
        self,
        out_dir: str,
        do_summary: bool,
        do_cases: bool,
        do_evidence: bool,
        do_discovery: bool,
    ) -> None:
        if self.engine.log is None:
            return
        try:
            written = export_batch(
                output_dir=out_dir,
                log=self.engine.log,
                results=self.engine.results,
                export_summary=do_summary,
                export_cases=do_cases,
                export_evidence=do_evidence,
                discovery_runs=self.engine.discovery_runs,
                export_discovery=do_discovery,
            )
            self.page_ekspor.show_export_result(written)
            self.lbl_status.setText(f"{len(written)} berkas CSV diekspor ke {out_dir}")
        except Exception as exc:
            self.page_ekspor.show_export_error(str(exc))

    def _show_about(self) -> None:
        dlg = AboutDialog(parent=self)
        dlg.exec()
