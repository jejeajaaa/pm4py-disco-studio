"""F10: Deterministic Petri Net Sugiyama Layout, Vector SVG Generator, and PNG/SVG Exporter."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import html
import math
import os
import shutil
from typing import Any


@dataclass
class PetriNodeLayout:
    """Positioned place or transition in the 2D Petri net diagram."""

    node_id: str
    kind: str  # "place" | "transition" | "silent"
    name: str
    display_label: str
    sub_label: str
    x: float  # center x
    y: float  # center y
    width: float
    height: float
    layer: int
    initial_tokens: int = 0
    final_tokens: int = 0
    in_degree: int = 0
    out_degree: int = 0
    is_isolated: bool = False
    freq_count: int | None = None
    heat_ratio: float = 0.0
    tooltip: str = ""


@dataclass
class PetriEdgeLayout:
    """Routed cubic Bezier arc between a place and a transition."""

    source_id: str
    target_id: str
    weight: int
    is_back_edge: bool
    p0: tuple[float, float]
    c1: tuple[float, float]
    c2: tuple[float, float]
    p3: tuple[float, float]
    arrow_pts: list[tuple[float, float]] = field(default_factory=list)
    label_pos: tuple[float, float] = (0.0, 0.0)
    tooltip: str = ""


@dataclass
class PetriGraphLayout:
    """Complete positioned Petri net diagram ready for QGraphicsScene or SVG/PNG export."""

    width: float
    height: float
    nodes: list[PetriNodeLayout]
    edges: list[PetriEdgeLayout]
    isolated_banner_y: float | None = None
    title: str = ""
    subtitle: str = ""


def find_graphviz_dot() -> str | None:
    """Locate Graphviz dot executable on PATH or standard Windows install directories."""
    found = shutil.which("dot")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            r"C:\Program Files\Graphviz\bin\dot.exe",
            r"C:\Program Files (x86)\Graphviz\bin\dot.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Graphviz\bin\dot.exe"),
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
    return None


def _shorten_place_name(raw_name: str, idx: int, is_im: bool, is_fm: bool) -> str:
    low = raw_name.strip().lower()
    if low in ("start", "source", "source0", "p_start"):
        return "start"
    if low in ("end", "sink", "sink0", "p_end"):
        return "end"
    if len(raw_name) <= 10 and "{" not in raw_name and "(" not in raw_name:
        return raw_name
    if is_im and not is_fm:
        return f"start ({idx})" if idx > 1 else "start"
    if is_fm and not is_im:
        return f"end ({idx})" if idx > 1 else "end"
    return f"p{idx}"


def _circle_boundary(cx: float, cy: float, r: float, tx: float, ty: float) -> tuple[float, float]:
    dx = tx - cx
    dy = ty - cy
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return (cx + r, cy)
    return (cx + r * dx / dist, cy + r * dy / dist)


def _rect_boundary(
    cx: float, cy: float, w: float, h: float, tx: float, ty: float
) -> tuple[float, float]:
    dx = tx - cx
    dy = ty - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return (cx + w / 2.0, cy)
    hw = w / 2.0
    hh = h / 2.0
    scale_x = hw / abs(dx) if abs(dx) > 1e-6 else float("inf")
    scale_y = hh / abs(dy) if abs(dy) > 1e-6 else float("inf")
    s = min(scale_x, scale_y)
    return (cx + dx * s, cy + dy * s)


def _node_anchor(node: PetriNodeLayout, toward_x: float, toward_y: float) -> tuple[float, float]:
    if node.kind == "place":
        return _circle_boundary(node.x, node.y, node.width / 2.0, toward_x, toward_y)
    return _rect_boundary(node.x, node.y, node.width, node.height, toward_x, toward_y)


def _compute_arrowhead(
    tip: tuple[float, float], ctrl: tuple[float, float], length: float = 8.5, half_w: float = 4.2
) -> list[tuple[float, float]]:
    dx = tip[0] - ctrl[0]
    dy = tip[1] - ctrl[1]
    norm = math.hypot(dx, dy)
    if norm < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = dx / norm, dy / norm
    px, py = -uy, ux
    bx = tip[0] - ux * length
    by = tip[1] - uy * length
    return [
        tip,
        (bx + px * half_w, by + py * half_w),
        (bx - px * half_w, by - py * half_w),
    ]


def _disco_transition_colors(heat: float, is_isolated: bool) -> tuple[str, str, str, str]:
    """Return (fill_hex, stroke_hex, text_hex, subtext_hex) following Fluxicon Disco blue heatmap."""
    if is_isolated:
        return ("#FFF0F2", "#D62C43", "#7F1D1D", "#B91C1C")
    h = max(0.0, min(1.0, heat))
    if h >= 0.72:
        return ("#235A96", "#153E6B", "#FFFFFF", "#DCEAFB")
    if h >= 0.42:
        return ("#4A89C8", "#235A96", "#FFFFFF", "#EBF4FF")
    if h >= 0.18:
        return ("#BBD8F7", "#3B77B5", "#1A202C", "#2C5282")
    return ("#E6F0FC", "#5A8EC4", "#1A202C", "#4A5568")


def build_petri_layout(
    net: Any,
    im: Any,
    fm: Any,
    title: str = "",
    subtitle: str = "",
    activity_frequencies: dict[str, int] | None = None,
) -> PetriGraphLayout:
    """Compute clean Sugiyama left-to-right layout for any PM4Py Petri net and markings."""
    im_dict = dict(im) if im else {}
    fm_dict = dict(fm) if fm else {}
    freq_map = dict(activity_frequencies) if activity_frequencies else {}
    max_freq = max(freq_map.values(), default=0)

    # Deterministic ordering of places & transitions
    places_sorted = sorted(
        list(net.places),
        key=lambda p: (
            0 if int(im_dict.get(p, 0)) > 0 else (2 if int(fm_dict.get(p, 0)) > 0 else 1),
            str(getattr(p, "name", p)),
        ),
    )
    trans_sorted = sorted(
        list(net.transitions),
        key=lambda t: (
            0 if getattr(t, "label", None) is not None else 1,
            str(getattr(t, "label", "") or getattr(t, "name", t)),
        ),
    )

    obj_to_id: dict[Any, str] = {}
    node_specs: dict[str, dict[str, Any]] = {}

    for idx, p in enumerate(places_sorted, start=1):
        nid = f"P_{idx}"
        obj_to_id[p] = nid
        raw_name = str(getattr(p, "name", f"p{idx}"))
        init_tok = int(im_dict.get(p, 0))
        fin_tok = int(fm_dict.get(p, 0))
        short_lbl = _shorten_place_name(raw_name, idx, init_tok > 0, fin_tok > 0)
        mark_parts = []
        if init_tok > 0:
            mark_parts.append(f"Initial Marking ({init_tok} token)")
        if fin_tok > 0:
            mark_parts.append(f"Final Marking ({fin_tok} token)")
        mark_str = " · ".join(mark_parts) if mark_parts else "Place internal"
        tip = f"Place: {raw_name}\nKode tampilan: {short_lbl}\nStatus: {mark_str}"
        node_specs[nid] = {
            "kind": "place",
            "name": raw_name,
            "display_label": short_lbl,
            "sub_label": "IM" if init_tok > 0 else ("FM" if fin_tok > 0 else ""),
            "width": 44.0,
            "height": 44.0,
            "initial_tokens": init_tok,
            "final_tokens": fin_tok,
            "tooltip": tip,
        }

    for idx, t in enumerate(trans_sorted, start=1):
        nid = f"T_{idx}"
        obj_to_id[t] = nid
        raw_name = str(getattr(t, "name", f"t{idx}"))
        lbl = getattr(t, "label", None)
        if lbl is not None:
            disp = str(lbl)
            freq_val = int(freq_map[disp]) if disp in freq_map else None
            heat = (float(freq_val) / float(max_freq)) if (freq_val is not None and max_freq > 0) else 0.15
            w = max(118.0, min(236.0, len(disp) * 7.6 + 34.0))
            h = 46.0 if freq_val is not None else 38.0
            kind = "transition"
            freq_txt = f"{freq_val:,}".replace(",", ".") if freq_val is not None else ""
            tip_freq = f"\nFrekuensi di Log: {freq_txt} event" if freq_txt else ""
            tip = f"Transition (Aktivitas): {disp}{tip_freq}\nID Internal: {raw_name}"
        else:
            disp = "τ"
            freq_val = None
            heat = 0.0
            freq_txt = ""
            w = 20.0
            h = 36.0
            kind = "silent"
            tip = f"Silent Transition (τ / invisible)\nID Internal: {raw_name}"
        node_specs[nid] = {
            "kind": kind,
            "name": raw_name,
            "display_label": disp,
            "sub_label": freq_txt,
            "width": w,
            "height": h,
            "initial_tokens": 0,
            "final_tokens": 0,
            "freq_count": freq_val,
            "heat_ratio": heat,
            "tooltip": tip,
        }

    adj_out: dict[str, list[str]] = {nid: [] for nid in node_specs}
    adj_in: dict[str, list[str]] = {nid: [] for nid in node_specs}
    arc_list: list[tuple[str, str, int]] = []

    for arc in sorted(
        list(net.arcs),
        key=lambda a: (
            obj_to_id.get(a.source, ""),
            obj_to_id.get(a.target, ""),
        ),
    ):
        u = obj_to_id.get(arc.source)
        v = obj_to_id.get(arc.target)
        if u is None or v is None:
            continue
        w = int(getattr(arc, "weight", 1) or 1)
        adj_out[u].append(v)
        adj_in[v].append(u)
        arc_list.append((u, v, w))

    isolated_ids = [
        nid for nid in node_specs if len(adj_out[nid]) == 0 and len(adj_in[nid]) == 0
    ]
    connected_ids = [nid for nid in node_specs if nid not in set(isolated_ids)]

    # Step 1: BFS distance from initial marking places (and source nodes) to orient cycles cleanly
    dist_bfs: dict[str, int] = {}
    bfs_q: deque[str] = deque()

    im_ids = [nid for nid in connected_ids if node_specs[nid]["initial_tokens"] > 0]
    source_ids = [nid for nid in connected_ids if len(adj_in[nid]) == 0 and nid not in im_ids]

    for seed in im_ids + source_ids:
        dist_bfs[seed] = 0
        bfs_q.append(seed)

    while bfs_q:
        cur = bfs_q.popleft()
        for nxt in adj_out[cur]:
            if nxt not in dist_bfs:
                dist_bfs[nxt] = dist_bfs[cur] + 1
                bfs_q.append(nxt)

    # Any remaining unreached connected component (e.g. disconnected cycle)
    for nid in connected_ids:
        if nid not in dist_bfs:
            dist_bfs[nid] = 1
            bfs_q.append(nid)
            while bfs_q:
                cur = bfs_q.popleft()
                for nxt in adj_out[cur]:
                    if nxt not in dist_bfs:
                        dist_bfs[nxt] = dist_bfs[cur] + 1
                        bfs_q.append(nxt)

    # Step 2: Build DAG by classifying back-edges
    dag_out: dict[str, list[str]] = {nid: [] for nid in connected_ids}
    dag_in: dict[str, list[str]] = {nid: [] for nid in connected_ids}
    back_edges: set[tuple[str, str]] = set()

    # Topological tie-breaker order: initial-marking places ALWAYS first, final-marking sink places ALWAYS last
    def _rank_key(n: str) -> tuple[int, int, str]:
        sp = node_specs[n]
        if sp["initial_tokens"] > 0 and sp["final_tokens"] == 0:
            return (-1, 0, n)
        if sp["final_tokens"] > 0 and sp["initial_tokens"] == 0 and len(adj_out[n]) == 0:
            return (10**6, dist_bfs.get(n, 0), n)
        return (0, dist_bfs.get(n, 0), n)

    order_rank = {
        nid: idx for idx, nid in enumerate(sorted(connected_ids, key=_rank_key))
    }

    for u, v, _w in arc_list:
        if u not in order_rank or v not in order_rank:
            continue
        # Never allow an edge INTO an initial-marking start place to be forward
        if node_specs[v]["initial_tokens"] > 0 and node_specs[v]["final_tokens"] == 0:
            back_edges.add((u, v))
            continue
        # Every edge INTO a pure final-marking sink place is ALWAYS forward
        if node_specs[v]["final_tokens"] > 0 and node_specs[v]["initial_tokens"] == 0 and len(adj_out[v]) == 0:
            dag_out[u].append(v)
            dag_in[v].append(u)
            continue
        if order_rank[u] < order_rank[v]:
            dag_out[u].append(v)
            dag_in[v].append(u)
        else:
            back_edges.add((u, v))

    # Step 3: Longest-path layer assignment in DAG
    in_deg_work = {nid: len(dag_in[nid]) for nid in connected_ids}
    topo_q: deque[str] = deque([nid for nid in connected_ids if in_deg_work[nid] == 0])
    layer_map: dict[str, int] = {nid: 0 for nid in connected_ids}

    topo_order: list[str] = []
    while topo_q:
        u = topo_q.popleft()
        topo_order.append(u)
        for v in dag_out[u]:
            if layer_map[v] < layer_map[u] + 1:
                layer_map[v] = layer_map[u] + 1
            in_deg_work[v] -= 1
            if in_deg_work[v] == 0:
                topo_q.append(v)

    # Keep Layer 0 strictly dedicated to Initial Marking when IM exists
    if im_ids:
        for nid in connected_ids:
            if nid not in im_ids and layer_map[nid] == 0:
                # Shift non-initial source nodes to at least layer 1 (and propagate if needed)
                layer_map[nid] = 1
        for u in topo_order:
            for v in dag_out[u]:
                if layer_map[v] < layer_map[u] + 1:
                    layer_map[v] = layer_map[u] + 1
        for nid in connected_ids:
            if nid not in im_ids and len(dag_in[nid]) == 0 and dag_out[nid]:
                min_child_layer = min(layer_map[c] for c in dag_out[nid])
                layer_map[nid] = max(1, min_child_layer - 1)

    fm_sink_ids = [
        nid
        for nid in connected_ids
        if node_specs[nid]["final_tokens"] > 0 and len(dag_out[nid]) == 0
    ]

    # Tighten intermediate slack backwards so nodes don't drift unnecessarily far left
    for nid in reversed(topo_order):
        if nid in im_ids or nid in fm_sink_ids:
            continue
        if len(dag_in[nid]) > 0 and len(dag_out[nid]) > 0:
            min_succ = min(layer_map[c] for c in dag_out[nid])
            max_pred = max(layer_map[p] for p in dag_in[nid])
            target_l = (max_pred + min_succ) // 2
            if max_pred < target_l < min_succ:
                layer_map[nid] = target_l

    # Pin final-marking sink places strictly to the rightmost layer (to the right of ALL other nodes)
    other_max_layer = max(
        (layer_map[nid] for nid in connected_ids if nid not in fm_sink_ids),
        default=0,
    )
    if fm_sink_ids:
        final_col = other_max_layer + 1
        for f_id in fm_sink_ids:
            layer_map[f_id] = final_col
        max_layer = final_col
    else:
        max_layer = other_max_layer

    # Group connected nodes by layer
    layers: dict[int, list[str]] = {l: [] for l in range(max_layer + 1)}
    for nid in connected_ids:
        layers.setdefault(layer_map[nid], []).append(nid)

    # Remove empty layers and compact indices
    non_empty_layer_keys = [k for k in sorted(layers.keys()) if layers[k]]
    compact_layers: list[list[str]] = [layers[k] for k in non_empty_layer_keys]
    for new_idx, nids in enumerate(compact_layers):
        for nid in nids:
            layer_map[nid] = new_idx

    # Step 4: Barycenter crossing minimization (12 forward/backward sweeps)
    for nids in compact_layers:
        nids.sort(key=lambda n: (0 if node_specs[n]["kind"] != "silent" else 1, node_specs[n]["display_label"], n))

    for sweep in range(12):
        if sweep % 2 == 0:
            for l_idx in range(1, len(compact_layers)):
                prev_pos = {nid: i for i, nid in enumerate(compact_layers[l_idx - 1])}
                cur_pos = {nid: i for i, nid in enumerate(compact_layers[l_idx])}

                def _bary_fwd(nid: str, _pp=prev_pos, _cp=cur_pos) -> tuple[float, int, str]:
                    nbrs = [_pp[p] for p in (adj_in[nid] + adj_out[nid]) if p in _pp]
                    b = sum(nbrs) / len(nbrs) if nbrs else float(_cp[nid])
                    return (b, 0 if node_specs[nid]["kind"] != "silent" else 1, nid)

                compact_layers[l_idx].sort(key=_bary_fwd)
        else:
            for l_idx in range(len(compact_layers) - 2, -1, -1):
                next_pos = {nid: i for i, nid in enumerate(compact_layers[l_idx + 1])}
                cur_pos = {nid: i for i, nid in enumerate(compact_layers[l_idx])}

                def _bary_bwd(nid: str, _np=next_pos, _cp=cur_pos) -> tuple[float, int, str]:
                    nbrs = [_np[c] for c in (adj_out[nid] + adj_in[nid]) if c in _np]
                    b = sum(nbrs) / len(nbrs) if nbrs else float(_cp[nid])
                    return (b, 0 if node_specs[nid]["kind"] != "silent" else 1, nid)

                compact_layers[l_idx].sort(key=_bary_bwd)

    # Step 5: Compute X & Y coordinates
    margin_x = 56.0
    margin_top = 64.0
    margin_bottom = 56.0
    col_gap = 88.0
    row_gap = 34.0

    max_rows_in_any_layer = max((len(col) for col in compact_layers), default=1)
    # Compute column X centers based on actual widest node in each column
    col_widths = [
        max((node_specs[nid]["width"] for nid in col), default=44.0)
        for col in compact_layers
    ]
    col_x: list[float] = []
    cursor_x = margin_x
    for w in col_widths:
        cx = cursor_x + w / 2.0
        col_x.append(cx)
        cursor_x += w + col_gap

    main_graph_w = max(cursor_x - col_gap + margin_x, 520.0)
    tallest_col_px = 0.0
    for col in compact_layers:
        col_h = sum(node_specs[nid]["height"] for nid in col) + max(0, len(col) - 1) * row_gap
        # Account for place label space underneath places
        extra_lbl = sum(16.0 for nid in col if node_specs[nid]["kind"] == "place")
        tallest_col_px = max(tallest_col_px, col_h + extra_lbl)

    main_band_h = max(tallest_col_px, 180.0)
    center_y = margin_top + main_band_h / 2.0

    positioned_nodes: dict[str, PetriNodeLayout] = {}
    for l_idx, col in enumerate(compact_layers):
        cx = col_x[l_idx]
        item_heights = [
            node_specs[nid]["height"] + (16.0 if node_specs[nid]["kind"] == "place" else 0.0)
            for nid in col
        ]
        total_h = sum(item_heights) + max(0, len(col) - 1) * row_gap
        cur_y = center_y - total_h / 2.0
        for nid, slot_h in zip(col, item_heights):
            sp = node_specs[nid]
            ny = cur_y + sp["height"] / 2.0
            positioned_nodes[nid] = PetriNodeLayout(
                node_id=nid,
                kind=sp["kind"],
                name=sp["name"],
                display_label=sp["display_label"],
                sub_label=sp["sub_label"],
                x=cx,
                y=ny,
                width=sp["width"],
                height=sp["height"],
                layer=l_idx,
                initial_tokens=sp["initial_tokens"],
                final_tokens=sp["final_tokens"],
                in_degree=len(adj_in[nid]),
                out_degree=len(adj_out[nid]),
                is_isolated=False,
                freq_count=sp.get("freq_count"),
                heat_ratio=float(sp.get("heat_ratio", 0.0)),
                tooltip=sp["tooltip"] + f"\nArc masuk: {len(adj_in[nid])} · Arc keluar: {len(adj_out[nid])}",
            )
            cur_y += slot_h + row_gap

    # Layout isolated nodes (if any, e.g., Admission IC in Sepsis Alpha Miner) in a clean bottom strip
    isolated_banner_y: float | None = None
    total_height = margin_top + main_band_h + margin_bottom

    if isolated_ids:
        isolated_banner_y = margin_top + main_band_h + 36.0
        iso_y = isolated_banner_y + 44.0
        iso_x = margin_x
        row_max_h = 46.0
        for nid in isolated_ids:
            sp = node_specs[nid]
            if iso_x + sp["width"] > max(main_graph_w - margin_x, 760.0) and iso_x > margin_x:
                iso_x = margin_x
                iso_y += row_max_h + 26.0
            cx = iso_x + sp["width"] / 2.0
            positioned_nodes[nid] = PetriNodeLayout(
                node_id=nid,
                kind=sp["kind"],
                name=sp["name"],
                display_label=sp["display_label"],
                sub_label=sp["sub_label"],
                x=cx,
                y=iso_y,
                width=sp["width"],
                height=sp["height"],
                layer=-1,
                initial_tokens=sp["initial_tokens"],
                final_tokens=sp["final_tokens"],
                in_degree=0,
                out_degree=0,
                is_isolated=True,
                freq_count=sp.get("freq_count"),
                heat_ratio=float(sp.get("heat_ratio", 0.0)),
                tooltip=sp["tooltip"] + "\nStatus struktur: Terisolasi (0 arc masuk, 0 arc keluar)",
            )
            iso_x += sp["width"] + 24.0
        total_height = iso_y + 48.0
        main_graph_w = max(main_graph_w, iso_x + margin_x)

    # Step 6: Route cubic Bezier arcs cleanly
    edges: list[PetriEdgeLayout] = []
    pair_set = {(u, v) for u, v, _ in arc_list}
    back_idx = 0

    for u, v, w in arc_list:
        nu = positioned_nodes.get(u)
        nv = positioned_nodes.get(v)
        if nu is None or nv is None:
            continue

        is_back = (u, v) in back_edges or (nu.x >= nv.x - 10.0)
        bidirectional = (v, u) in pair_set

        if not is_back:
            span = nv.layer - nu.layer
            # Slight vertical offset if bidirectional or multi-layer jump
            y_bow = 0.0
            if bidirectional:
                y_bow = -22.0 if nu.node_id < nv.node_id else 22.0
            elif span >= 2 and abs(nu.y - nv.y) < 28.0:
                y_bow = -34.0 if (nu.y <= center_y) else 34.0

            aim_u = (nv.x, nv.y + y_bow)
            aim_v = (nu.x, nu.y + y_bow)
            p0 = _node_anchor(nu, aim_u[0], aim_u[1])
            p3 = _node_anchor(nv, aim_v[0], aim_v[1])
            dx = max(36.0, abs(p3[0] - p0[0]) * 0.42)
            c1 = (p0[0] + dx, p0[1] + y_bow)
            c2 = (p3[0] - dx, p3[1] + y_bow)
        else:
            back_idx += 1
            # Curve cleanly above or below depending on position relative to midline
            go_above = ((nu.y + nv.y) / 2.0) <= center_y
            arch = 54.0 + (back_idx % 4) * 14.0
            if not go_above:
                arch = -arch
            ctrl_y = (min(nu.y, nv.y) - abs(arch)) if go_above else (max(nu.y, nv.y) + abs(arch))
            p0 = _node_anchor(nu, nu.x, ctrl_y)
            p3 = _node_anchor(nv, nv.x, ctrl_y)
            c1 = (p0[0] + 18.0, ctrl_y)
            c2 = (p3[0] - 18.0, ctrl_y)

        # Sample tangent near p3 (t=0.92) for accurate arrowhead orientation
        t_near = 0.90
        mt = 1.0 - t_near
        near_pt = (
            mt**3 * p0[0] + 3 * mt**2 * t_near * c1[0] + 3 * mt * t_near**2 * c2[0] + t_near**3 * p3[0],
            mt**3 * p0[1] + 3 * mt**2 * t_near * c1[1] + 3 * mt * t_near**2 * c2[1] + t_near**3 * p3[1],
        )
        arrow_pts = _compute_arrowhead(p3, near_pt)

        mid_pt = (
            0.125 * p0[0] + 0.375 * c1[0] + 0.375 * c2[0] + 0.125 * p3[0],
            0.125 * p0[1] + 0.375 * c1[1] + 0.375 * c2[1] + 0.125 * p3[1] - 6.0,
        )
        src_desc = nu.display_label if nu.kind != "silent" else f"τ ({nu.name})"
        dst_desc = nv.display_label if nv.kind != "silent" else f"τ ({nv.name})"
        edges.append(
            PetriEdgeLayout(
                source_id=u,
                target_id=v,
                weight=w,
                is_back_edge=is_back,
                p0=p0,
                c1=c1,
                c2=c2,
                p3=p3,
                arrow_pts=arrow_pts,
                label_pos=mid_pt,
                tooltip=f"Arc: {src_desc} → {dst_desc} (bobot={w})",
            )
        )

    ordered_nodes = [positioned_nodes[nid] for nid in node_specs if nid in positioned_nodes]
    return PetriGraphLayout(
        width=round(main_graph_w, 1),
        height=round(total_height, 1),
        nodes=ordered_nodes,
        edges=edges,
        isolated_banner_y=isolated_banner_y,
        title=title,
        subtitle=subtitle,
    )


def render_petri_svg(layout: PetriGraphLayout, include_header: bool = True) -> str:
    """Render a PetriGraphLayout into a standalone, crisp vector SVG document."""
    header_offset = 54.0 if (include_header and (layout.title or layout.subtitle)) else 0.0
    total_w = max(layout.width, 480.0)
    total_h = layout.height + header_offset

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{total_h:.0f}" '
        f'viewBox="0 0 {total_w:.1f} {total_h:.1f}">',
        '<defs>'
        '<style>'
        'text { font-family: "Inter", "Segoe UI", Arial, sans-serif; }'
        '.mono { font-family: "Cascadia Mono", "Consolas", monospace; }'
        '</style>'
        '</defs>',
        f'<rect x="0" y="0" width="{total_w:.1f}" height="{total_h:.1f}" fill="#FFFFFF"/>',
    ]

    if header_offset > 0:
        if layout.title:
            parts.append(
                f'<text x="28" y="28" font-size="15" font-weight="600" fill="#121214">'
                f'{html.escape(layout.title)}</text>'
            )
        if layout.subtitle:
            parts.append(
                f'<text x="28" y="46" font-size="11.5" fill="#6E6E7A">'
                f'{html.escape(layout.subtitle)}</text>'
            )
        parts.append(
            f'<line x1="24" y1="{header_offset:.1f}" x2="{total_w - 24:.1f}" '
            f'y2="{header_offset:.1f}" stroke="#ECECF0" stroke-width="1"/>'
        )

    parts.append(f'<g transform="translate(0, {header_offset:.1f})">')

    # Isolated transitions divider if present
    if layout.isolated_banner_y is not None:
        by = layout.isolated_banner_y
        parts.append(
            f'<line x1="36" y1="{by:.1f}" x2="{total_w - 36:.1f}" y2="{by:.1f}" '
            f'stroke="#E1E1E7" stroke-width="1" stroke-dasharray="5,4"/>'
        )
        parts.append(
            f'<text x="40" y="{by - 7:.1f}" font-size="11" font-weight="500" fill="#E5384F">'
            f'Elemen terisolasi tanpa arc pada hasil discovery:</text>'
        )

    # Edges first (underneath nodes)
    for e in layout.edges:
        stroke = "#5B63D3" if e.is_back_edge else "#7A7A88"
        dash = ' stroke-dasharray="5,3"' if e.is_back_edge else ""
        path_d = (
            f"M {e.p0[0]:.2f} {e.p0[1]:.2f} "
            f"C {e.c1[0]:.2f} {e.c1[1]:.2f}, {e.c2[0]:.2f} {e.c2[1]:.2f}, {e.p3[0]:.2f} {e.p3[1]:.2f}"
        )
        parts.append(
            f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="1.45"{dash}/>'
        )
        if e.arrow_pts:
            pts_str = " ".join(f"{px:.2f},{py:.2f}" for px, py in e.arrow_pts)
            parts.append(f'<polygon points="{pts_str}" fill="{stroke}"/>')
        if e.weight > 1:
            parts.append(
                f'<text x="{e.label_pos[0]:.1f}" y="{e.label_pos[1]:.1f}" font-size="10.5" '
                f'font-weight="600" text-anchor="middle" fill="#121214">{e.weight}</text>'
            )

    # Nodes
    for n in layout.nodes:
        if n.kind == "place":
            r = n.width / 2.0
            if n.initial_tokens > 0:
                fill = "#ECFBF4"
                stroke = "#1FA971"
                sw = "2.0"
            elif n.final_tokens > 0:
                fill = "#FFF7EB"
                stroke = "#F07A1A"
                sw = "2.0"
            else:
                fill = "#FFFFFF"
                stroke = "#2B2B33"
                sw = "1.6"

            parts.append(
                f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r:.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
            )
            # Double concentric ring for final marking place
            if n.final_tokens > 0:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r - 4.5:.1f}" '
                    f'fill="none" stroke="{stroke}" stroke-width="1.3"/>'
                )
            # Solid token dot (or token count) for initial marking
            if n.initial_tokens == 1:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="5.2" fill="#121214"/>'
                )
            elif n.initial_tokens > 1:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + 4:.1f}" font-size="11" font-weight="700" '
                    f'text-anchor="middle" fill="#121214">{n.initial_tokens}</text>'
                )

            # Place label underneath circle
            lbl_color = "#1FA971" if n.initial_tokens > 0 else ("#D9650C" if n.final_tokens > 0 else "#6E6E7A")
            parts.append(
                f'<text class="mono" x="{n.x:.1f}" y="{n.y + r + 13.5:.1f}" font-size="10.5" '
                f'font-weight="500" text-anchor="middle" fill="{lbl_color}">'
                f'{html.escape(n.display_label)}</text>'
            )

        elif n.kind == "silent":
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'rx="3" fill="#232329" stroke="#121214" stroke-width="1.2"/>'
            )
            parts.append(
                f'<text x="{n.x:.1f}" y="{n.y + 4:.1f}" font-size="11.5" font-weight="600" '
                f'text-anchor="middle" fill="#FFFFFF">τ</text>'
            )

        else:
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            fill, stroke, txt_col, sub_col = _disco_transition_colors(n.heat_ratio, n.is_isolated)
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
            )
            disp_txt = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
            if n.sub_label:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y - 2.0:.1f}" font-size="11.5" font-weight="700" '
                    f'text-anchor="middle" fill="{txt_col}">{html.escape(disp_txt)}</text>'
                )
                parts.append(
                    f'<text class="mono" x="{n.x:.1f}" y="{n.y + 13.0:.1f}" font-size="10.5" font-weight="600" '
                    f'text-anchor="middle" fill="{sub_col}">{html.escape(n.sub_label)}</text>'
                )
            else:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + 4.5:.1f}" font-size="11.5" font-weight="700" '
                    f'text-anchor="middle" fill="{txt_col}">{html.escape(disp_txt)}</text>'
                )

    parts.append("</g></svg>")
    return "\n".join(parts)


def export_petri_image(
    layout: PetriGraphLayout,
    output_path: str,
    scale_png: float = 2.0,
) -> str:
    """Export Petri net diagram to SVG or high-DPI PNG without requiring external Graphviz."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    svg_str = render_petri_svg(layout, include_header=True)
    low = output_path.lower()

    if low.endswith(".svg"):
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(svg_str)
        return output_path

    if low.endswith(".png"):
        from PySide6.QtCore import QByteArray, QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer
        from PySide6.QtWidgets import QApplication

        # Ensure QApplication exists when called from headless CLI/tests
        _app = QApplication.instance()
        if _app is None:
            _app = QApplication([])

        renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
        default_sz = renderer.defaultSize()
        w_px = max(1, int(round(default_sz.width() * scale_png)))
        h_px = max(1, int(round(default_sz.height() * scale_png)))

        img = QImage(w_px, h_px, QImage.Format.Format_ARGB32)
        img.fill(QColor("#FFFFFF"))
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        renderer.render(painter, QRectF(0, 0, float(w_px), float(h_px)))
        painter.end()

        if not img.save(output_path, "PNG"):
            raise RuntimeError(f"Gagal menyimpan berkas PNG ke: {output_path}")
        return output_path

    raise ValueError("Format ekspor harus berekstensi .svg atau .png.")
