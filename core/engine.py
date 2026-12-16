"""Unified general-purpose process mining & exercise analysis orchestrator."""

from __future__ import annotations

from typing import Any

from core.analyzer_11_7 import (
    DEFAULT_ACCEPTED,
    DEFAULT_CANCELLED,
    DEFAULT_REFUSED,
    analyze_11_7_a,
    analyze_11_7_b,
    analyze_11_7_c,
    analyze_11_7_d,
    analyze_11_7_e,
)
from core.analyzer_11_15_18 import (
    DEFAULT_FRAUD_ACTIVITY,
    DEFAULT_LIFECYCLE,
    DEFAULT_MIN_OCCURRENCES,
    analyze_11_15,
    analyze_11_18,
)
from core.analyzer_11_22 import (
    DEFAULT_FIRST_ACT,
    DEFAULT_SECOND_ACT,
    analyze_11_22,
)
from core.discovery import (
    ALL_ALGORITHMS,
    DEFAULT_SOUNDNESS_TIMEOUT_SEC,
    run_discovery_and_evaluation,
)
from core.loader import CancelCheck, LoadCancelledError, ProgressCallback
from core.models import AnalysisResult, DiscoveryModelResult, EventLogData, OverviewStats
from core.overview import compute_overview

QUESTION_ORDER: list[str] = [
    "11.7 A",
    "11.7 B",
    "11.7 C",
    "11.7 D",
    "11.7 E",
    "11.15",
    "11.18",
    "11.22",
]

QUESTION_META: dict[str, dict[str, str]] = {
    "11.7 A": {"group": "Exercise 11.7", "short": "Jumlah case"},
    "11.7 B": {"group": "Exercise 11.7", "short": "Rata-rata cycle time"},
    "11.7 C": {"group": "Exercise 11.7", "short": "Successful"},
    "11.7 D": {"group": "Exercise 11.7", "short": "Unsuccessful"},
    "11.7 E": {"group": "Exercise 11.7", "short": "Canceled"},
    "11.15": {"group": "Exercise 11.15", "short": "Fraud selesai ≥ 2×"},
    "11.18": {"group": "Exercise 11.18", "short": "Fraud ≥ 2× resource sama"},
    "11.22": {"group": "Exercise 11.22", "short": "O_Cancelled → O_Accepted"},
}


def get_default_parameters(code: str) -> dict[str, Any]:
    """Return canonical default parameters for each BPIC17 exercise."""
    if code == "11.7 C":
        return {"activity": DEFAULT_ACCEPTED}
    if code == "11.7 D":
        return {"activity": DEFAULT_REFUSED}
    if code == "11.7 E":
        return {"activity": DEFAULT_CANCELLED}
    if code in ("11.15", "11.18"):
        return {
            "activity": DEFAULT_FRAUD_ACTIVITY,
            "lifecycle": DEFAULT_LIFECYCLE,
            "min_occurrences": DEFAULT_MIN_OCCURRENCES,
        }
    if code == "11.22":
        return {
            "first_activity": DEFAULT_FIRST_ACT,
            "second_activity": DEFAULT_SECOND_ACT,
        }
    return {}


class AnalysisEngine:
    """Holds active EventLogData, general overview, discovery models, and exercise results."""

    def __init__(self) -> None:
        self.log: EventLogData | None = None
        self.overview: OverviewStats | None = None
        self.results: dict[str, AnalysisResult] = {}
        self.active_discovery: DiscoveryModelResult | None = None
        self.discovery_runs: dict[str, DiscoveryModelResult] = {}

    def set_log(
        self, log: EventLogData, precomputed_overview: OverviewStats | None = None
    ) -> OverviewStats:
        """Bind a newly loaded log, clear all prior exercise & discovery results, and compute overview."""
        self.log = log
        self.results.clear()
        self.active_discovery = None
        self.discovery_runs.clear()
        self.overview = (
            precomputed_overview if precomputed_overview is not None else compute_overview(log)
        )
        return self.overview

    def clear_log(self) -> None:
        """Unload active log and clear all derived results so stale data is never shown."""
        self.log = None
        self.overview = None
        self.results.clear()
        self.active_discovery = None
        self.discovery_runs.clear()

    def clear_results(self) -> None:
        """Reset all computed exercise results without unloading the XES file."""
        self.results.clear()

    def clear_active_discovery(self) -> None:
        """Clear active discovery model (e.g., before/after a failed discovery run)."""
        self.active_discovery = None

    def run_discovery(
        self,
        algorithm_key: str,
        noise_threshold: float = 0.0,
        subset_max_cases: int | None = None,
        soundness_timeout_sec: float = DEFAULT_SOUNDNESS_TIMEOUT_SEC,
        progress_cb: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
        filter_case_ids: set[str] | None = None,
    ) -> DiscoveryModelResult:
        """Run Process Discovery + Soundness + 4 Quality Metrics on the active log."""
        if self.log is None:
            raise RuntimeError("Belum ada event log yang dimuat.")

        # Clear active model first so a failure never leaves stale model appearing as new
        self.active_discovery = None
        res = run_discovery_and_evaluation(
            log=self.log,
            algorithm_key=algorithm_key,
            noise_threshold=noise_threshold,
            subset_max_cases=subset_max_cases,
            soundness_timeout_sec=soundness_timeout_sec,
            evaluate_metrics=True,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
            filter_case_ids=filter_case_ids,
        )
        self.active_discovery = res
        suffix = (
            f"filter{res.evaluated_cases}_{len(self.discovery_runs) + 1}"
            if filter_case_ids is not None
            else (f"sub{res.evaluated_cases}" if res.is_subset else "full")
        )
        run_id = f"{res.algorithm_key}_{suffix}"
        self.discovery_runs[run_id] = res
        return res

    def run_all_discoveries(
        self,
        noise_threshold: float = 0.0,
        subset_max_cases: int | None = None,
        soundness_timeout_sec: float = DEFAULT_SOUNDNESS_TIMEOUT_SEC,
        progress_cb: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
    ) -> dict[str, DiscoveryModelResult]:
        """Run Alpha Miner, Heuristics Miner, and Inductive Miner sequentially on identical log."""
        if self.log is None:
            raise RuntimeError("Belum ada event log yang dimuat.")

        out: dict[str, DiscoveryModelResult] = {}
        n_algos = len(ALL_ALGORITHMS)
        for idx, algo_key in enumerate(ALL_ALGORITHMS):
            if cancel_check and cancel_check():
                raise LoadCancelledError("Komparasi discovery dibatalkan oleh pengguna.")
            base_pct = int((idx / n_algos) * 100)
            span = int(100 / n_algos)

            def _sub_prog(pct: int, msg: str, b: int = base_pct, s: int = span) -> None:
                if progress_cb:
                    scaled = min(99, b + int((pct / 100.0) * s))
                    progress_cb(scaled, f"[{idx + 1}/{n_algos}] {msg}")

            nt = noise_threshold if algo_key == "inductive" else 0.0
            res = self.run_discovery(
                algorithm_key=algo_key,
                noise_threshold=nt,
                subset_max_cases=subset_max_cases,
                soundness_timeout_sec=soundness_timeout_sec,
                progress_cb=_sub_prog,
                cancel_check=cancel_check,
            )
            out[algo_key] = res

        if progress_cb:
            progress_cb(100, "Ketiga algoritma selesai dievaluasi.")
        return out

    def run_question(
        self,
        code: str,
        params: dict[str, Any] | None = None,
    ) -> AnalysisResult:
        """Run a single BPIC17 exercise analysis dynamically on the active log."""
        if self.log is None:
            raise RuntimeError("Belum ada event log yang dimuat.")

        p = params or {}
        if code == "11.7 A":
            res = analyze_11_7_a(self.log)
        elif code == "11.7 B":
            res = analyze_11_7_b(self.log)
        elif code == "11.7 C":
            res = analyze_11_7_c(self.log, activity=p.get("activity"))
        elif code == "11.7 D":
            res = analyze_11_7_d(self.log, activity=p.get("activity"))
        elif code == "11.7 E":
            res = analyze_11_7_e(self.log, activity=p.get("activity"))
        elif code == "11.15":
            res = analyze_11_15(
                self.log,
                activity=p.get("activity"),
                lifecycle=p.get("lifecycle", DEFAULT_LIFECYCLE),
                min_occurrences=p.get("min_occurrences", DEFAULT_MIN_OCCURRENCES),
            )
        elif code == "11.18":
            res = analyze_11_18(
                self.log,
                activity=p.get("activity"),
                lifecycle=p.get("lifecycle", DEFAULT_LIFECYCLE),
                min_occurrences=p.get("min_occurrences", DEFAULT_MIN_OCCURRENCES),
            )
        elif code == "11.22":
            res = analyze_11_22(
                self.log,
                first_activity=p.get("first_activity"),
                second_activity=p.get("second_activity"),
            )
        else:
            raise ValueError(f"Kode soal tidak dikenal: {code}")

        self.results[code] = res
        return res

    def run_all(
        self,
        progress_cb: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
    ) -> dict[str, AnalysisResult]:
        """Run all 8 mandatory BPIC17 questions sequentially with default parameters."""
        if self.log is None:
            raise RuntimeError("Belum ada event log yang dimuat.")

        total = len(QUESTION_ORDER)
        out: dict[str, AnalysisResult] = {}
        for idx, code in enumerate(QUESTION_ORDER):
            if cancel_check and cancel_check():
                raise LoadCancelledError("Analisis dibatalkan oleh pengguna.")
            if progress_cb:
                pct = int((idx / total) * 100)
                progress_cb(pct, f"Menghitung {code}…")
            out[code] = self.run_question(code)

        if progress_cb:
            progress_cb(100, "Seluruh analisis selesai.")
        return out
