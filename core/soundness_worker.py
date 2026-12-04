"""Isolated subprocess entrypoint for PM4Py Woflan check_soundness.

Runs pm4py.check_soundness(net, im, fm) in a child Python process so that
state-space explosion on large concurrent Petri nets can be cleanly timed out
or cancelled by the user without freezing the desktop GUI or leaking threads.
"""

from __future__ import annotations

import json
import pickle
import sys
import time
import warnings
from typing import Any


def parse_soundness_output(raw_result: Any, elapsed: float) -> dict[str, Any]:
    """Normalize PM4Py check_soundness return value (bool or (bool, dict) tuple)."""
    if isinstance(raw_result, tuple):
        if len(raw_result) == 0:
            return {
                "status": "N/A",
                "is_sound": None,
                "diagnostics": [],
                "extra_info": {},
                "failure_reason": "pm4py.check_soundness mengembalikan tuple kosong.",
                "elapsed_seconds": elapsed,
            }
        is_sound = bool(raw_result[0])
        diag_dict = raw_result[1] if (len(raw_result) > 1 and isinstance(raw_result[1], dict)) else {}
    elif isinstance(raw_result, bool):
        is_sound = raw_result
        diag_dict = {}
    else:
        return {
            "status": "N/A",
            "is_sound": None,
            "diagnostics": [],
            "extra_info": {},
            "failure_reason": f"Tipe keluaran check_soundness tidak dikenali: {type(raw_result).__name__}",
            "elapsed_seconds": elapsed,
        }

    messages: list[str] = []
    extra_info: dict[str, str] = {}

    for raw_key, val in diag_dict.items():
        key_name = str(getattr(raw_key, "value", raw_key))
        if key_name == "diagnostic_messages" and isinstance(val, (list, tuple)):
            for m in val:
                txt = str(m).strip()
                if txt and txt not in messages:
                    messages.append(txt)
        elif key_name in (
            "dead_tasks",
            "uncovered_places_s_component",
            "uncovered_places_uniform",
            "unbounded_places",
            "locking_scenarios",
            "not_well_handled_pairs",
        ):
            if val:
                if isinstance(val, (list, tuple, set)):
                    items = [str(x) for x in list(val)[:10]]
                    suffix = f" (+{len(val) - 10} lainnya)" if len(val) > 10 else ""
                    extra_info[key_name] = ", ".join(items) + suffix
                else:
                    extra_info[key_name] = str(val)[:240]

    return {
        "status": "Sound" if is_sound else "Not Sound",
        "is_sound": is_sound,
        "diagnostics": messages,
        "extra_info": extra_info,
        "failure_reason": "",
        "elapsed_seconds": elapsed,
    }


def main() -> int:
    if len(sys.argv) < 3:
        return 2
    in_pkl = sys.argv[1]
    out_json = sys.argv[2]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import pm4py

        try:
            with open(in_pkl, "rb") as f:
                net, im, fm = pickle.load(f)
            t0 = time.perf_counter()
            raw = pm4py.check_soundness(net, im, fm)
            elapsed = time.perf_counter() - t0
            payload = parse_soundness_output(raw, elapsed)
        except Exception as exc:
            payload = {
                "status": "N/A",
                "is_sound": None,
                "diagnostics": [],
                "extra_info": {},
                "failure_reason": f"{type(exc).__name__}: {exc}",
                "elapsed_seconds": 0.0,
            }

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
