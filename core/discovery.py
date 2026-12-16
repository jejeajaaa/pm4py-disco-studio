"""F09, F11, F12: Process Discovery (Alpha, Heuristics & Inductive Miner), Soundness, and 4 Quality Metrics."""

from __future__ import annotations

import json
import math
import os
import pickle
import subprocess
import sys
import tempfile
import time
import warnings
from datetime import datetime
from typing import Any

import pandas as pd
import pm4py

from core.loader import CancelCheck, LoadCancelledError, ProgressCallback
from core.models import (
    DiscoveryModelResult,
    EventLogData,
    MetricValue,
    SoundnessResult,
    format_float_id,
    format_int_id,
)
from core.soundness_worker import parse_soundness_output

ALGO_ALPHA = "alpha"
ALGO_HEURISTICS = "heuristics"
ALGO_INDUCTIVE = "inductive"
ALL_ALGORITHMS = (ALGO_ALPHA, ALGO_HEURISTICS, ALGO_INDUCTIVE)
DEFAULT_SOUNDNESS_TIMEOUT_SEC = 25.0


def format_marking(marking: Any) -> str:
    """Format a PM4Py Marking dictionary into a concise, readable string."""
    if not marking:
        return "(kosong)"
    items = []
    for place, tokens in sorted(marking.items(), key=lambda kv: str(getattr(kv[0], "name", kv[0]))):
        p_name = str(getattr(place, "name", place))
        items.append(f"{p_name}:{int(tokens)}")
    return "[" + ", ".join(items) + "]"


def _is_valid_number(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        f = float(val)
        return not (math.isnan(f) or math.isinf(f))
    except (TypeError, ValueError):
        return False


def check_soundness_safe(
    net: Any,
    im: Any,
    fm: Any,
    timeout_sec: float = DEFAULT_SOUNDNESS_TIMEOUT_SEC,
    cancel_check: CancelCheck | None = None,
) -> SoundnessResult:
    """Run pm4py.check_soundness(net, im, fm) safely with tuple parsing, timeout, and cancel support."""
    if cancel_check and cancel_check():
        raise LoadCancelledError("Pemeriksaan soundness dibatalkan oleh pengguna.")

    # When timeout_sec <= 0, run in-process directly (useful for tiny unit tests if desired)
    if timeout_sec <= 0:
        t0 = time.perf_counter()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                raw = pm4py.check_soundness(net, im, fm)
            parsed = parse_soundness_output(raw, time.perf_counter() - t0)
            return SoundnessResult(**parsed)
        except Exception as exc:
            return SoundnessResult(
                status="N/A",
                is_sound=None,
                failure_reason=f"{type(exc).__name__}: {exc}",
                elapsed_seconds=time.perf_counter() - t0,
            )

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp_dir = tempfile.mkdtemp(prefix="pm4py_snd_")
    in_pkl = os.path.join(tmp_dir, "net.pkl")
    out_json = os.path.join(tmp_dir, "result.json")

    try:
        with open(in_pkl, "wb") as f:
            pickle.dump((net, im, fm), f, protocol=pickle.HIGHEST_PROTOCOL)

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        env = os.environ.copy()
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = project_root + (os.pathsep + existing_pp if existing_pp else "")

        t0 = time.perf_counter()
        proc = subprocess.Popen(
            [sys.executable, "-m", "core.soundness_worker", in_pkl, out_json],
            cwd=project_root,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=creationflags,
        )

        while proc.poll() is None:
            if cancel_check and cancel_check():
                proc.kill()
                proc.wait()
                raise LoadCancelledError("Pemeriksaan soundness dibatalkan oleh pengguna.")
            elapsed = time.perf_counter() - t0
            if elapsed > timeout_sec:
                proc.kill()
                proc.wait()
                return SoundnessResult(
                    status="N/A",
                    is_sound=None,
                    diagnostics=[],
                    extra_info={},
                    failure_reason=(
                        f"Pemeriksaan pm4py.check_soundness (Woflan) melampaui batas waktu "
                        f"{format_float_id(timeout_sec, 0)} detik akibat state-space explosion pada "
                        f"reachability graph Petri net paralel ({len(net.places)} place, "
                        f"{len(net.transitions)} transition)."
                    ),
                    elapsed_seconds=elapsed,
                )
            time.sleep(0.12)

        total_elapsed = time.perf_counter() - t0
        if os.path.isfile(out_json):
            with open(out_json, encoding="utf-8") as f:
                data = json.load(f)
            return SoundnessResult(
                status=str(data.get("status", "N/A")),
                is_sound=data.get("is_sound"),
                diagnostics=list(data.get("diagnostics", [])),
                extra_info=dict(data.get("extra_info", {})),
                failure_reason=str(data.get("failure_reason", "")),
                elapsed_seconds=float(data.get("elapsed_seconds", total_elapsed)),
            )

        stderr_txt = ""
        if proc.stderr:
            stderr_txt = proc.stderr.read().decode("utf-8", errors="replace").strip()[-300:]
        return SoundnessResult(
            status="N/A",
            is_sound=None,
            failure_reason=f"Proses Woflan berhenti tanpa hasil (kode {proc.returncode}). {stderr_txt}".strip(),
            elapsed_seconds=total_elapsed,
        )
    finally:
        for p in (in_pkl, out_json):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass


def evaluate_quality_metrics(
    eval_df: pd.DataFrame,
    net: Any,
    im: Any,
    fm: Any,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> tuple[MetricValue, MetricValue, MetricValue, MetricValue]:
    """Compute Fitness, Precision, Generalization, and Simplicity via PM4Py default functions.

    Never substitutes 0 when a metric fails; failed metrics return value=None, display='N/A',
    along with the explicit failure reason.
    """
    # 1. Fitness (pm4py.fitness_token_based_replay -> log_fitness)
    if cancel_check and cancel_check():
        raise LoadCancelledError("Evaluasi metrik dibatalkan oleh pengguna.")
    if progress_cb:
        progress_cb(45, "Menghitung Fitness (pm4py.fitness_token_based_replay)…")

    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit_res = pm4py.fitness_token_based_replay(eval_df, net, im, fm)
        dt = time.perf_counter() - t0
        log_fit = fit_res.get("log_fitness") if isinstance(fit_res, dict) else fit_res
        if _is_valid_number(log_fit):
            fv = float(log_fit)
            details = {}
            if isinstance(fit_res, dict):
                for k in ("log_fitness", "average_trace_fitness", "percentage_of_fitting_traces", "perc_fit_traces"):
                    if k in fit_res and _is_valid_number(fit_res[k]):
                        details[k] = float(fit_res[k])
            fitness_mv = MetricValue(
                key="fitness",
                label="Fitness (log_fitness)",
                pm4py_call="pm4py.fitness_token_based_replay(log, net, im, fm)['log_fitness']",
                value=fv,
                display=format_float_id(fv, 4),
                details=details,
                elapsed_seconds=dt,
            )
        else:
            fitness_mv = MetricValue(
                key="fitness",
                label="Fitness (log_fitness)",
                pm4py_call="pm4py.fitness_token_based_replay(log, net, im, fm)['log_fitness']",
                value=None,
                display="N/A",
                failure_reason=f"Nilai log_fitness tidak valid: {fit_res}",
                elapsed_seconds=dt,
            )
    except Exception as exc:
        fitness_mv = MetricValue(
            key="fitness",
            label="Fitness (log_fitness)",
            pm4py_call="pm4py.fitness_token_based_replay(log, net, im, fm)['log_fitness']",
            value=None,
            display="N/A",
            failure_reason=f"{type(exc).__name__}: {exc}",
            elapsed_seconds=time.perf_counter() - t0,
        )

    # 2. Precision (pm4py.precision_token_based_replay)
    if cancel_check and cancel_check():
        raise LoadCancelledError("Evaluasi metrik dibatalkan oleh pengguna.")
    if progress_cb:
        progress_cb(62, "Menghitung Precision (pm4py.precision_token_based_replay)…")

    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            prec_val = pm4py.precision_token_based_replay(eval_df, net, im, fm)
        dt = time.perf_counter() - t0
        if _is_valid_number(prec_val):
            pv = float(prec_val)
            precision_mv = MetricValue(
                key="precision",
                label="Precision",
                pm4py_call="pm4py.precision_token_based_replay(log, net, im, fm)",
                value=pv,
                display=format_float_id(pv, 4),
                elapsed_seconds=dt,
            )
        else:
            precision_mv = MetricValue(
                key="precision",
                label="Precision",
                pm4py_call="pm4py.precision_token_based_replay(log, net, im, fm)",
                value=None,
                display="N/A",
                failure_reason=f"Nilai precision tidak valid: {prec_val}",
                elapsed_seconds=dt,
            )
    except Exception as exc:
        precision_mv = MetricValue(
            key="precision",
            label="Precision",
            pm4py_call="pm4py.precision_token_based_replay(log, net, im, fm)",
            value=None,
            display="N/A",
            failure_reason=f"{type(exc).__name__}: {exc}",
            elapsed_seconds=time.perf_counter() - t0,
        )

    # 3. Generalization (pm4py.generalization_tbr)
    if cancel_check and cancel_check():
        raise LoadCancelledError("Evaluasi metrik dibatalkan oleh pengguna.")
    if progress_cb:
        progress_cb(82, "Menghitung Generalization (pm4py.generalization_tbr)…")

    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            gen_val = pm4py.generalization_tbr(eval_df, net, im, fm)
        dt = time.perf_counter() - t0
        if _is_valid_number(gen_val):
            gv = float(gen_val)
            generalization_mv = MetricValue(
                key="generalization",
                label="Generalization",
                pm4py_call="pm4py.generalization_tbr(log, net, im, fm)",
                value=gv,
                display=format_float_id(gv, 4),
                elapsed_seconds=dt,
            )
        else:
            generalization_mv = MetricValue(
                key="generalization",
                label="Generalization",
                pm4py_call="pm4py.generalization_tbr(log, net, im, fm)",
                value=None,
                display="N/A",
                failure_reason=f"Nilai generalization tidak valid: {gen_val}",
                elapsed_seconds=dt,
            )
    except Exception as exc:
        generalization_mv = MetricValue(
            key="generalization",
            label="Generalization",
            pm4py_call="pm4py.generalization_tbr(log, net, im, fm)",
            value=None,
            display="N/A",
            failure_reason=f"{type(exc).__name__}: {exc}",
            elapsed_seconds=time.perf_counter() - t0,
        )

    # 4. Simplicity (pm4py.simplicity_petri_net)
    if cancel_check and cancel_check():
        raise LoadCancelledError("Evaluasi metrik dibatalkan oleh pengguna.")
    if progress_cb:
        progress_cb(94, "Menghitung Simplicity (pm4py.simplicity_petri_net)…")

    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            simp_val = pm4py.simplicity_petri_net(net, im, fm)
        dt = time.perf_counter() - t0
        if _is_valid_number(simp_val):
            sv = float(simp_val)
            simplicity_mv = MetricValue(
                key="simplicity",
                label="Simplicity",
                pm4py_call="pm4py.simplicity_petri_net(net, im, fm)",
                value=sv,
                display=format_float_id(sv, 4),
                elapsed_seconds=dt,
            )
        else:
            simplicity_mv = MetricValue(
                key="simplicity",
                label="Simplicity",
                pm4py_call="pm4py.simplicity_petri_net(net, im, fm)",
                value=None,
                display="N/A",
                failure_reason=f"Nilai simplicity tidak valid: {simp_val}",
                elapsed_seconds=dt,
            )
    except Exception as exc:
        simplicity_mv = MetricValue(
            key="simplicity",
            label="Simplicity",
            pm4py_call="pm4py.simplicity_petri_net(net, im, fm)",
            value=None,
            display="N/A",
            failure_reason=f"{type(exc).__name__}: {exc}",
            elapsed_seconds=time.perf_counter() - t0,
        )

    return fitness_mv, precision_mv, generalization_mv, simplicity_mv


def build_model_interpretation(res: DiscoveryModelResult) -> str:
    """Generate dynamic, data-driven interpretation of Soundness & 4 quality dimensions."""
    lines: list[str] = []

    # 1. Structure & Soundness
    snd = res.soundness
    if snd is not None:
        if snd.status == "Sound":
            lines.append(
                f"• Correctness (Soundness = Sound): Petri net ({res.place_count} place, "
                f"{res.visible_transition_count} transisi berlabel, {res.silent_transition_count} transisi "
                f"silent τ, {res.arc_count} arc) memenuhi properti workflow net yang sound—setiap eksekusi dari "
                f"initial marking {res.initial_marking_str} selalu memiliki opsi mencapai final marking "
                f"{res.final_marking_str} secara bersih tanpa deadlock maupun sisa token, serta tidak ada "
                f"transisi mati (dead task)."
            )
        elif snd.status == "Not Sound":
            diag_str = "; ".join(snd.diagnostics) if snd.diagnostics else "struktur melanggar syarat workflow net / liveness"
            lines.append(
                f"• Correctness (Soundness = Not Sound): Model gagal pemeriksaan Woflan ({diag_str}). "
                f"Pada {res.algorithm_label}, relasi footprint langsung atas log kompleks/berulang atau "
                f"loop pendek dapat menghasilkan transisi tanpa jalur terhubung penuh dari start ke end, "
                f"deadlock, atau token tertinggal sebelum final marking tercapai."
            )
        else:
            lines.append(
                f"• Correctness (Soundness = N/A): {snd.failure_reason} "
                f"(Sesuai protokol PM4Py, kegagalan perhitungan dilaporkan sebagai N/A, bukan diganti nilai palsu)."
            )

    # 2. Fitness
    if res.fitness and res.fitness.is_available and res.fitness.value is not None:
        fv = res.fitness.value
        fit_pct = res.fitness.details.get("percentage_of_fitting_traces")
        fit_pct_txt = f" ({format_float_id(fit_pct, 1)}% trace cocok 100%)" if fit_pct is not None else ""
        if fv >= 0.95:
            qual = "sangat tinggi / mampu memutar ulang (replay) hampir seluruh perilaku di event log"
        elif fv >= 0.70:
            qual = "cukup baik dalam mereproduksi sebagian besar urutan event pada log"
        else:
            qual = "rendah karena banyak event pada log memerlukan penyisipan token hilang (missing/remaining tokens) saat replay"
        lines.append(f"• Fitness ({res.fitness.display}{fit_pct_txt}): Kemampuan replay model {qual}.")
    elif res.fitness:
        lines.append(f"• Fitness (N/A): Gagal dihitung — {res.fitness.failure_reason}")

    # 3. Precision
    if res.precision and res.precision.is_available and res.precision.value is not None:
        pv = res.precision.value
        if pv >= 0.80:
            qual = "ketat/spesifik (sedikit perilaku ekstra di luar yang teramati pada log)"
        elif pv >= 0.45:
            qual = "moderat (mengizinkan sejumlah kombinasi urutan tambahan di luar observasi log)"
        else:
            qual = (
                "rendah / indikasi underfitting (banyak percabangan paralel atau skip silent τ sehingga "
                "model mengizinkan jauh lebih banyak kombinasi perilaku daripada yang benar-benar tercatat di log)"
            )
        lines.append(f"• Precision ({res.precision.display}): Tingkat ketepatan perilaku model {qual}.")
    elif res.precision:
        lines.append(f"• Precision (N/A): Gagal dihitung — {res.precision.failure_reason}")

    # 4. Generalization
    if res.generalization and res.generalization.is_available and res.generalization.value is not None:
        gv = res.generalization.value
        if gv >= 0.80:
            qual = "tinggi (elemen-elemen model dikunjungi berulang kali oleh banyak event saat replay sehingga tidak sekadar menghafal trace tunggal)"
        elif gv >= 0.50:
            qual = "sedang (sebagian jalur cukup sering dilalui, namun terdapat cabang yang jarang teramati)"
        else:
            qual = "rendah / indikasi overfitting terhadap frekuensi kunjungan elemen model"
        lines.append(f"• Generalization ({res.generalization.display}): Kemampuan generalisasi model {qual}.")
    elif res.generalization:
        lines.append(f"• Generalization (N/A): Gagal dihitung — {res.generalization.failure_reason}")

    # 5. Simplicity
    if res.simplicity and res.simplicity.is_available and res.simplicity.value is not None:
        sv = res.simplicity.value
        if sv >= 0.70:
            qual = "sederhana (rata-rata derajat busur/arc per node rendah)"
        elif sv >= 0.50:
            qual = "cukup padat (terdapat sejumlah place/transisi dengan banyak arc masuk/keluar)"
        else:
            qual = "kompleks / spaghetti-like (derajat konektivitas arc antar-node tinggi)"
        lines.append(
            f"• Simplicity ({res.simplicity.display}): Berdasarkan inverse arc degree ({res.place_count} place, "
            f"{res.transition_count} transisi, {res.arc_count} arc), struktur graf tergolong {qual}."
        )
    elif res.simplicity:
        lines.append(f"• Simplicity (N/A): Gagal dihitung — {res.simplicity.failure_reason}")

    return "\n".join(lines)


def run_discovery_and_evaluation(
    log: EventLogData,
    algorithm_key: str,
    noise_threshold: float = 0.0,
    subset_max_cases: int | None = None,
    soundness_timeout_sec: float = DEFAULT_SOUNDNESS_TIMEOUT_SEC,
    evaluate_metrics: bool = True,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    filter_case_ids: set[str] | None = None,
) -> DiscoveryModelResult:
    """Run Process Discovery (F09) + Soundness (F11) + 4 Quality Metrics (F12) on consistent log."""
    if log is None or log.df.empty:
        raise ValueError("Event log belum dimuat atau kosong.")

    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses discovery dibatalkan oleh pengguna.")

    if filter_case_ids is None:
        eval_df, subset_label, is_subset = log.get_case_subset_df(subset_max_cases)
    else:
        selected_ids = {str(case_id) for case_id in filter_case_ids}
        ordered_ids = [
            str(case_id)
            for case_id in log.case_durations_df["case_id"].tolist()
            if str(case_id) in selected_ids
        ]
        if subset_max_cases is not None and subset_max_cases > 0:
            ordered_ids = ordered_ids[: int(subset_max_cases)]
        selected_ids = set(ordered_ids)
        eval_df = log.df.loc[
            log.df["case:concept:name"].astype(str).isin(selected_ids)
        ].copy()
        is_subset = True
        subset_label = (
            f"Filter Case: {format_int_id(len(selected_ids))} dari {format_int_id(log.total_cases)} case"
            " (kondisi sama untuk kedua algoritma)"
        )
        if subset_max_cases is not None and subset_max_cases > 0:
            subset_label += f" · batas {format_int_id(subset_max_cases)} case"
    if eval_df.empty:
        raise ValueError("Data event log yang dievaluasi kosong.")

    eval_cases = int(eval_df["case:concept:name"].nunique()) if is_subset else int(log.total_cases)
    eval_events = int(len(eval_df))
    eval_acts = int(eval_df["concept:name"].nunique())

    algo = algorithm_key.strip().lower()
    if algo == ALGO_ALPHA:
        algo_label = "Alpha Miner"
        params: dict[str, Any] = {}
        is_baseline = True
        disc_call = "pm4py.discover_petri_net_alpha(log)"
        if progress_cb:
            progress_cb(12, f"Menjalankan Alpha Miner pada {format_int_id(eval_cases)} case…")

        t_disc0 = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            net, im, fm = pm4py.discover_petri_net_alpha(
                eval_df,
                activity_key="concept:name",
                timestamp_key="time:timestamp",
                case_id_key="case:concept:name",
            )
        discovery_seconds = time.perf_counter() - t_disc0

    elif algo == ALGO_HEURISTICS:
        algo_label = "Heuristics Miner"
        params = {}
        is_baseline = True
        disc_call = "pm4py.discover_petri_net_heuristics(log)"
        if progress_cb:
            progress_cb(
                12,
                f"Menjalankan Heuristics Miner (default PM4Py) pada {format_int_id(eval_cases)} case…",
            )

        t_disc0 = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            net, im, fm = pm4py.discover_petri_net_heuristics(
                eval_df,
                activity_key="concept:name",
                timestamp_key="time:timestamp",
                case_id_key="case:concept:name",
            )
        discovery_seconds = time.perf_counter() - t_disc0

    elif algo == ALGO_INDUCTIVE:
        nt = round(max(0.0, min(1.0, float(noise_threshold))), 4)
        algo_label = "Inductive Miner"
        params = {"noise_threshold": nt}
        is_baseline = abs(nt - 0.0) < 1e-9
        disc_call = f"pm4py.discover_petri_net_inductive(log, noise_threshold={nt})"
        if progress_cb:
            progress_cb(
                12,
                f"Menjalankan Inductive Miner (noise_threshold={nt}) pada {format_int_id(eval_cases)} case…",
            )

        t_disc0 = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            net, im, fm = pm4py.discover_petri_net_inductive(
                eval_df,
                noise_threshold=nt,
                activity_key="concept:name",
                timestamp_key="time:timestamp",
                case_id_key="case:concept:name",
            )
        discovery_seconds = time.perf_counter() - t_disc0
    else:
        raise ValueError(f"Algoritma discovery tidak dikenal: {algorithm_key}")

    if cancel_check and cancel_check():
        raise LoadCancelledError("Proses discovery dibatalkan oleh pengguna.")

    vis_trans = sum(1 for t in net.transitions if getattr(t, "label", None) is not None)
    sil_trans = len(net.transitions) - vis_trans
    mapping = log.validation.mapping
    act_freqs = {
        str(k): int(v)
        for k, v in eval_df["concept:name"].value_counts(sort=False).to_dict().items()
    }

    result = DiscoveryModelResult(
        algorithm_key=algo,
        algorithm_label=algo_label,
        pm4py_discovery_call=disc_call,
        parameters=params,
        is_baseline=is_baseline,
        is_subset=is_subset,
        subset_label=subset_label,
        file_name=log.file_name,
        file_path=log.file_path,
        evaluated_cases=eval_cases,
        evaluated_events=eval_events,
        evaluated_activities=eval_acts,
        total_log_cases=log.total_cases,
        total_log_events=log.total_events,
        case_id_key=mapping.case_id_col,
        activity_key=mapping.activity_col,
        timestamp_key=mapping.timestamp_col,
        preprocessing_policy=log.ordering_policy,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
        discovery_seconds=discovery_seconds,
        net=net,
        initial_marking=im,
        final_marking=fm,
        place_count=len(net.places),
        transition_count=len(net.transitions),
        visible_transition_count=vis_trans,
        silent_transition_count=sil_trans,
        arc_count=len(net.arcs),
        initial_marking_str=format_marking(im),
        final_marking_str=format_marking(fm),
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        activity_frequencies=act_freqs,
    )

    if evaluate_metrics:
        t_eval0 = time.perf_counter()
        if progress_cb:
            progress_cb(26, "Memeriksa Correctness / Soundness (pm4py.check_soundness)…")
        result.soundness = check_soundness_safe(
            net,
            im,
            fm,
            timeout_sec=soundness_timeout_sec,
            cancel_check=cancel_check,
        )
        fit, prec, gen, simp = evaluate_quality_metrics(
            eval_df,
            net,
            im,
            fm,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )
        result.fitness = fit
        result.precision = prec
        result.generalization = gen
        result.simplicity = simp
        result.evaluation_seconds = time.perf_counter() - t_eval0
        result.interpretation_text = build_model_interpretation(result)

    if progress_cb:
        progress_cb(100, f"{algo_label} selesai dievaluasi.")

    return result
