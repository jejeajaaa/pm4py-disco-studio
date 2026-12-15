"""F10: Classic Textbook Petri Net Layout (Flat-Backbone Alignment + Straight/Orthogonal Routing), SVG & PNG Exporter."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import heapq
import html
import math
import os
import shutil
from typing import Any


Point2D = tuple[float, float]
CubicSegment = tuple[Point2D, Point2D, Point2D, Point2D]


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
    is_redo_loop: bool = False
    role_summary: str = ""
    freq_count: int | None = None
    heat_ratio: float = 0.0
    tooltip: str = ""


@dataclass
class PetriEdgeLayout:
    """Routed straight-line or crisp orthogonal polyline arc between a place and a transition."""

    source_id: str
    target_id: str
    weight: int
    is_back_edge: bool
    p0: Point2D
    c1: Point2D
    c2: Point2D
    p3: Point2D
    polyline: list[Point2D] = field(default_factory=list)
    segments: list[CubicSegment] = field(default_factory=list)
    arrow_pts: list[Point2D] = field(default_factory=list)
    label_pos: Point2D = (0.0, 0.0)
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
        return "Start"
    if low in ("end", "sink", "sink0", "p_end"):
        return "End"
    if len(raw_name) <= 6 and "{" not in raw_name and "(" not in raw_name:
        return raw_name
    if is_im and not is_fm:
        return f"Start {idx}" if idx > 1 else "Start"
    if is_fm and not is_im:
        return f"End {idx}" if idx > 1 else "End"
    return f"p{idx}"


def _disco_transition_colors(heat: float, is_isolated: bool) -> tuple[str, str, str, str]:
    """Return (fill_hex, stroke_hex, text_hex, subtext_hex) following classic textbook Petri net B&W style."""
    if is_isolated:
        return ("#FFF5F5", "#B91C1C", "#991B1B", "#B91C1C")
    return ("#FFFFFF", "#000000", "#000000", "#4B5563")


def _compute_arrowhead(
    tip: Point2D, tail: Point2D, length: float = 9.0, half_w: float = 3.5
) -> list[Point2D]:
    """Compute crisp textbook triangular arrowhead aligned exactly to the arrival vector."""
    dx = tip[0] - tail[0]
    dy = tip[1] - tail[1]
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


def _cubic_point(seg: CubicSegment, t: float) -> Point2D:
    p0, c1, c2, p3 = seg
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * p3[1]
    return (x, y)


def _prune_collinear(pts: list[Point2D], eps: float = 0.6) -> list[Point2D]:
    """Remove duplicate or collinear intermediate waypoints."""
    if len(pts) <= 2:
        return list(pts)
    dedup = [pts[0]]
    for pt in pts[1:]:
        if math.hypot(pt[0] - dedup[-1][0], pt[1] - dedup[-1][1]) >= 0.5:
            dedup.append(pt)
    if len(dedup) <= 2:
        return dedup
    out = [dedup[0]]
    for i in range(1, len(dedup) - 1):
        ax, ay = out[-1]
        bx, by = dedup[i]
        cx, cy = dedup[i + 1]
        base = math.hypot(cx - ax, cy - ay)
        if base > 1e-3:
            cross = abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax))
            if (cross / base) <= eps:
                continue
        out.append(dedup[i])
    out.append(dedup[-1])
    return out


def _segment_intersects_rect(
    p0: Point2D, p1: Point2D, rx0: float, ry0: float, rx1: float, ry1: float
) -> bool:
    """Liang-Barsky exact segment-AABB intersection test."""
    x0, y0 = p0
    dx = p1[0] - x0
    dy = p1[1] - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - rx0),
        (dx, rx1 - x0),
        (-dy, y0 - ry0),
        (dy, ry1 - y0),
    ):
        if abs(p) < 1e-9:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _line_of_sight_clear(
    p0: Point2D,
    p1: Point2D,
    src_id: str,
    dst_id: str,
    positioned_nodes: dict[str, PetriNodeLayout],
    pad: float = 12.0,
) -> bool:
    """Return True iff the direct straight line p0->p1 clears every other real node by >= pad."""
    min_x = min(p0[0], p1[0]) - pad
    max_x = max(p0[0], p1[0]) + pad
    min_y = min(p0[1], p1[1]) - pad
    max_y = max(p0[1], p1[1]) + pad
    for nid, n in positioned_nodes.items():
        if nid == src_id or nid == dst_id or n.is_isolated:
            continue
        hw = n.width / 2.0 + pad
        hh = n.height / 2.0 + pad
        extra_bot = 26.0 if (n.kind == "place" and (n.initial_tokens > 0 or n.final_tokens > 0)) else 0.0
        rx0, rx1 = n.x - hw, n.x + hw
        ry0, ry1 = n.y - hh, n.y + hh + extra_bot
        if rx1 < min_x or rx0 > max_x or ry1 < min_y or ry0 > max_y:
            continue
        if _segment_intersects_rect(p0, p1, rx0, ry0, rx1, ry1):
            return False
    return True


def _tarjan_sccs(nodes: list[str], adj_out: dict[str, list[str]]) -> list[list[str]]:
    """Deterministic iterative Tarjan Strongly Connected Components."""
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []

    for start in nodes:
        if start in indices:
            continue
        call_stack: list[tuple[str, int]] = [(start, 0)]
        indices[start] = lowlink[start] = index_counter
        index_counter += 1
        stack.append(start)
        on_stack.add(start)

        while call_stack:
            v, ni = call_stack[-1]
            nbrs = adj_out.get(v, [])
            if ni < len(nbrs):
                call_stack[-1] = (v, ni + 1)
                w = nbrs[ni]
                if w not in indices:
                    indices[w] = lowlink[w] = index_counter
                    index_counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, 0))
                elif w in on_stack:
                    if indices[w] < lowlink[v]:
                        lowlink[v] = indices[w]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
                if lowlink[v] == indices[v]:
                    comp: list[str] = []
                    while True:
                        w = stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == v:
                            break
                    sccs.append(comp)
    return sccs


def _is_reachable(
    start: str,
    target: str,
    allowed: set[str],
    adj_out: dict[str, list[str]],
    blocked_edges: set[tuple[str, str]],
) -> bool:
    if start == target:
        return True
    seen = {start}
    q = deque([start])
    while q:
        u = q.popleft()
        for v in adj_out.get(u, []):
            if v not in allowed or (u, v) in blocked_edges:
                continue
            if v == target:
                return True
            if v not in seen:
                seen.add(v)
                q.append(v)
    return False


def _remove_cycles_petri(
    connected_ids: list[str],
    node_specs: dict[str, dict[str, Any]],
    adj_out: dict[str, list[str]],
    adj_in: dict[str, list[str]],
    arc_list: list[tuple[str, str, int]],
) -> tuple[dict[str, list[str]], dict[str, list[str]], set[tuple[str, str]], set[str]]:
    """Build a true DAG with zero false back-edges and textbook redo-loop orientation."""
    conn_set = set(connected_ids)
    reversed_edges: set[tuple[str, str]] = set()
    redo_loop_trans: set[str] = set()

    pure_im = {
        nid
        for nid in connected_ids
        if node_specs[nid]["initial_tokens"] > 0 and node_specs[nid]["final_tokens"] == 0
    }
    for u, v, _w in arc_list:
        if u in conn_set and v in pure_im:
            reversed_edges.add((u, v))

    work_out: dict[str, list[str]] = {n: [] for n in connected_ids}
    work_in: dict[str, list[str]] = {n: [] for n in connected_ids}
    for u, v, _w in arc_list:
        if u not in conn_set or v not in conn_set:
            continue
        if u == v:
            reversed_edges.add((u, v))
            continue
        if (u, v) in reversed_edges:
            continue
        work_out[u].append(v)
        work_in[v].append(u)

    sccs = _tarjan_sccs(connected_ids, work_out)

    for comp in sccs:
        if len(comp) <= 1:
            continue
        comp_set = set(comp)

        entries = [
            n
            for n in comp
            if (n in pure_im) or any(p not in comp_set for p in work_in[n])
        ]
        if not entries:
            entries = sorted(
                comp,
                key=lambda n: (
                    0 if node_specs[n]["kind"] == "place" else 1,
                    len(work_in[n]),
                    n,
                ),
            )[:1]

        dist_fwd: dict[str, int] = {}
        pq: list[tuple[int, str]] = []
        for e in entries:
            dist_fwd[e] = 0
            heapq.heappush(pq, (0, e))

        while pq:
            d, u = heapq.heappop(pq)
            if d > dist_fwd.get(u, 10**9):
                continue
            for v in work_out[u]:
                if v not in comp_set:
                    continue
                step = 3 if node_specs[v]["kind"] == "silent" else 1
                nd = d + step
                if nd < dist_fwd.get(v, 10**9):
                    dist_fwd[v] = nd
                    heapq.heappush(pq, (nd, v))

        blocked_for_check: set[tuple[str, str]] = set()
        candidates = [
            n
            for n in sorted(comp)
            if node_specs[n]["kind"] == "silent"
            and len(work_in[n]) == 1
            and len(work_out[n]) == 1
        ]
        for t in candidates:
            p_from = work_in[t][0]
            p_to = work_out[t][0]
            if p_from == p_to or p_from not in comp_set or p_to not in comp_set:
                continue
            if dist_fwd.get(p_from, 10**9) > dist_fwd.get(p_to, 10**9):
                test_blocked = blocked_for_check | {(p_from, t), (t, p_to)}
                if _is_reachable(p_to, p_from, comp_set, work_out, test_blocked):
                    reversed_edges.add((p_from, t))
                    reversed_edges.add((t, p_to))
                    blocked_for_check.add((p_from, t))
                    blocked_for_check.add((t, p_to))
                    redo_loop_trans.add(t)

        state: dict[str, int] = {}

        def _nbr_priority(nid: str) -> tuple[int, int, str]:
            k = node_specs[nid]["kind"]
            return (0 if k == "transition" else (1 if k == "place" else 2), dist_fwd.get(nid, 10**9), nid)

        seeds = sorted(entries, key=_nbr_priority) + sorted(comp_set - set(entries), key=_nbr_priority)
        for seed in seeds:
            if state.get(seed, 0) != 0:
                continue
            dfs_stack: list[tuple[str, list[str], int]] = []
            state[seed] = 1
            nbrs0 = sorted(
                [v for v in work_out[seed] if v in comp_set and (seed, v) not in reversed_edges],
                key=_nbr_priority,
            )
            dfs_stack.append((seed, nbrs0, 0))
            while dfs_stack:
                u, nbrs, idx = dfs_stack[-1]
                if idx < len(nbrs):
                    dfs_stack[-1] = (u, nbrs, idx + 1)
                    v = nbrs[idx]
                    st_v = state.get(v, 0)
                    if st_v == 1:
                        reversed_edges.add((u, v))
                    elif st_v == 0:
                        state[v] = 1
                        vnbrs = sorted(
                            [w for w in work_out[v] if w in comp_set and (v, w) not in reversed_edges],
                            key=_nbr_priority,
                        )
                        dfs_stack.append((v, vnbrs, 0))
                else:
                    state[u] = 2
                    dfs_stack.pop()

    dag_out: dict[str, list[str]] = {n: [] for n in connected_ids}
    dag_in: dict[str, list[str]] = {n: [] for n in connected_ids}
    seen_dag: set[tuple[str, str]] = set()

    for u, v, _w in arc_list:
        if u not in conn_set or v not in conn_set or u == v:
            continue
        if (u, v) in reversed_edges:
            du, dv = v, u
        else:
            du, dv = u, v
        if (du, dv) not in seen_dag:
            seen_dag.add((du, dv))
            dag_out[du].append(dv)
            dag_in[dv].append(du)

    while True:
        in_deg = {n: len(dag_in[n]) for n in connected_ids}
        q = deque([n for n in connected_ids if in_deg[n] == 0])
        visited_n = 0
        while q:
            u = q.popleft()
            visited_n += 1
            for v in dag_out[u]:
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    q.append(v)
        if visited_n == len(connected_ids):
            break
        stuck = [n for n in connected_ids if in_deg[n] > 0]
        broken = False
        for u in stuck:
            for v in list(dag_out[u]):
                if in_deg[v] > 0:
                    dag_out[u].remove(v)
                    dag_in[v].remove(u)
                    if (v, u) not in reversed_edges:
                        reversed_edges.add((u, v))
                    broken = True
                    break
            if broken:
                break
        if not broken:
            break

    return dag_out, dag_in, reversed_edges, redo_loop_trans


def _identify_bypass_skips(
    connected_ids: list[str],
    node_specs: dict[str, dict[str, Any]],
    dag_out: dict[str, list[str]],
    dag_in: dict[str, list[str]],
    redo_loop_trans: set[str],
) -> set[str]:
    """Identify true silent skip/bypass transitions (1-in/1-out silent tau bypassing a parallel path)."""
    bypass_skips: set[str] = set()
    conn_set = set(connected_ids)
    for nid in connected_ids:
        if (
            node_specs[nid]["kind"] == "silent"
            and nid not in redo_loop_trans
            and len(dag_in[nid]) == 1
            and len(dag_out[nid]) == 1
        ):
            p_in = dag_in[nid][0]
            p_out = dag_out[nid][0]
            # True bypass iff p_out is ALSO reachable from p_in via another path (e.g. the activity!)
            if _is_reachable(p_in, p_out, conn_set, dag_out, {(p_in, nid), (nid, p_out)}):
                bypass_skips.add(nid)
    return bypass_skips


def _assign_bipartite_layers(
    connected_ids: list[str],
    node_specs: dict[str, dict[str, Any]],
    dag_out: dict[str, list[str]],
    dag_in: dict[str, list[str]],
    redo_loop_trans: set[str],
    bypass_skips: set[str],
) -> tuple[dict[str, int], int, set[str]]:
    """Assign strictly bipartite (Place=even, Transition=odd) minimum-span layers."""
    if not connected_ids:
        return {}, 0, set()

    is_bipartite = all(
        (node_specs[u]["kind"] == "place") != (node_specs[v]["kind"] == "place")
        for u in connected_ids
        for v in dag_out[u]
    )

    im_ids = {
        n
        for n in connected_ids
        if node_specs[n]["initial_tokens"] > 0 and node_specs[n]["final_tokens"] == 0
    }
    fm_sink_ids = {
        n
        for n in connected_ids
        if node_specs[n]["final_tokens"] > 0 and len(dag_out[n]) == 0
    }

    # Direct Start -> T -> End shortcuts (connected ONLY to IM and FM)
    direct_im_fm = {
        n
        for n in connected_ids
        if len(dag_in[n]) == 1
        and dag_in[n][0] in im_ids
        and len(dag_out[n]) == 1
        and dag_out[n][0] in fm_sink_ids
    }

    in_deg = {n: len(dag_in[n]) for n in connected_ids}
    q = deque(sorted([n for n in connected_ids if in_deg[n] == 0]))
    topo: list[str] = []
    while q:
        u = q.popleft()
        topo.append(u)
        for v in dag_out[u]:
            in_deg[v] -= 1
            if in_deg[v] == 0:
                q.append(v)

    def _parity(n: str) -> int:
        return 0 if node_specs[n]["kind"] == "place" else 1

    layer: dict[str, int] = {}
    for n in topo:
        if n in im_ids:
            layer[n] = 0
        elif not dag_in[n]:
            if is_bipartite:
                layer[n] = (2 if im_ids else 0) if node_specs[n]["kind"] == "place" else 1
            else:
                layer[n] = 1 if im_ids else 0
        else:
            cand = max(layer[p] + 1 for p in dag_in[n])
            if is_bipartite and (cand % 2 != _parity(n)):
                cand += 1
            layer[n] = cand

    non_fm = [n for n in connected_ids if n not in fm_sink_ids]
    max_other = max((layer[n] for n in non_fm), default=0)
    if fm_sink_ids:
        final_col = max_other + 1
        if is_bipartite and (final_col % 2 != 0):
            final_col += 1
        for f in fm_sink_ids:
            layer[f] = final_col
        max_layer = final_col
    else:
        max_layer = max_other

    def _snap_parity(val: int, p: int, lo: int, hi: int) -> int:
        v = max(lo, min(hi, val))
        if is_bipartite and (v % 2 != p):
            if v + 1 <= hi:
                v += 1
            elif v - 1 >= lo:
                v -= 1
        return v

    centered_nodes = redo_loop_trans | bypass_skips | direct_im_fm

    for _pass in range(12):
        changed = False
        for n in reversed(topo):
            if n in im_ids or n in fm_sink_ids:
                continue
            p_n = _parity(n)
            min_lo = (
                (2 if (im_ids and p_n == 0) else (1 if (im_ids and p_n == 1) else p_n))
                if is_bipartite
                else (1 if im_ids else 0)
            )
            lo = max((layer[u] + 1 for u in dag_in[n]), default=min_lo)
            if is_bipartite and (lo % 2 != p_n):
                lo += 1
            hi = min((layer[v] - 1 for v in dag_out[n]), default=max_layer - (1 if fm_sink_ids else 0))
            if is_bipartite and (hi % 2 != p_n):
                hi -= 1
            if lo > hi:
                continue

            if n in centered_nodes and len(dag_in[n]) == 1 and len(dag_out[n]) == 1:
                pred_l = layer[dag_in[n][0]]
                succ_l = layer[dag_out[n][0]]
                target = _snap_parity((pred_l + succ_l) // 2, p_n, lo, hi)
            elif not dag_in[n] and dag_out[n]:
                target = hi
            elif dag_in[n] and not dag_out[n]:
                target = lo
            else:
                w_in = sum(2 if node_specs[u]["kind"] == "transition" else 1 for u in dag_in[n])
                w_out = sum(2 if node_specs[v]["kind"] == "transition" else 1 for v in dag_out[n])
                if w_out > w_in:
                    target = hi
                elif w_in > w_out:
                    target = lo
                else:
                    span_lo = layer[n] - lo
                    span_hi = hi - layer[n]
                    target = hi if (len(dag_out[n]) >= len(dag_in[n]) and span_hi <= span_lo) else lo
                    target = _snap_parity(target, p_n, lo, hi)

            if target != layer[n]:
                layer[n] = target
                changed = True

        if not changed:
            break

    used_layers = sorted(set(layer.values()))
    remap = {old_l: new_l for new_l, old_l in enumerate(used_layers)}
    for n in connected_ids:
        layer[n] = remap[layer[n]]
    return layer, max(remap.values(), default=0), direct_im_fm


def _count_layer_pair_crossings(
    left_order: list[str],
    right_order: list[str],
    exp_out: dict[str, list[str]],
) -> int:
    right_pos = {n: i for i, n in enumerate(right_order)}
    pairs: list[tuple[int, int]] = []
    for li, u in enumerate(left_order):
        targets = sorted(right_pos[v] for v in exp_out.get(u, []) if v in right_pos)
        for ri in targets:
            pairs.append((li, ri))
    crossings = 0
    m = len(pairs)
    for i in range(m):
        ri = pairs[i][1]
        for j in range(i + 1, m):
            if pairs[j][0] > pairs[i][0] and pairs[j][1] < ri:
                crossings += 1
    return crossings


def _total_crossings(layers: list[list[str]], exp_out: dict[str, list[str]]) -> int:
    return sum(
        _count_layer_pair_crossings(layers[i], layers[i + 1], exp_out)
        for i in range(len(layers) - 1)
    )


def _pair_crossings_between(
    a: str,
    b: str,
    neighbor_pos: dict[str, int],
    adj: dict[str, list[str]],
) -> tuple[int, int]:
    pa = [neighbor_pos[x] for x in adj.get(a, []) if x in neighbor_pos]
    pb = [neighbor_pos[x] for x in adj.get(b, []) if x in neighbor_pos]
    c_ab = 0
    c_ba = 0
    for xa in pa:
        for xb in pb:
            if xa > xb:
                c_ab += 1
            elif xb > xa:
                c_ba += 1
    return c_ab, c_ba


def _minimize_crossings(
    layers_init: list[list[str]],
    exp_out: dict[str, list[str]],
    exp_in: dict[str, list[str]],
    node_specs: dict[str, dict[str, Any]],
    redo_loop_trans: set[str],
    bypass_skips: set[str],
    direct_im_fm: set[str],
) -> list[list[str]]:
    """Run multi-seed barycenter + exact adjacent-transposition crossing minimization."""
    num_layers = len(layers_init)
    if num_layers <= 1:
        return [list(col) for col in layers_init]

    node_layer: dict[str, int] = {}
    for l_idx, col in enumerate(layers_init):
        for n in col:
            node_layer[n] = l_idx

    memo_merge: dict[str, tuple[int, str, int]] = {}

    def _merge_sig(n: str) -> tuple[int, str, int]:
        if n in memo_merge:
            return memo_merge[n]
        outs = exp_out.get(n, [])
        if not outs:
            res = (node_layer.get(n, 0), n, node_layer.get(n, 0))
            memo_merge[n] = res
            return res
        best_join_l = 10**9
        best_join_id = "~"
        max_l = node_layer.get(n, 0)
        for v in outs:
            if len(exp_in.get(v, [])) >= 2 and v in node_specs:
                vl = node_layer.get(v, 0)
                if (vl, v) < (best_join_l, best_join_id):
                    best_join_l, best_join_id = vl, v
            sub_jl, sub_jid, sub_max = _merge_sig(v)
            if (sub_jl, sub_jid) < (best_join_l, best_join_id):
                best_join_l, best_join_id = sub_jl, sub_jid
            if sub_max > max_l:
                max_l = sub_max
        res = (best_join_l, best_join_id, max_l)
        memo_merge[n] = res
        return res

    def _role_bias(n: str) -> int:
        if n in bypass_skips:
            return -1
        if n in redo_loop_trans:
            return 1
        if n in direct_im_fm:
            return 2
        return 0

    def _build_dfs_seed(reverse: bool) -> list[list[str]]:
        visited: set[str] = set()
        order_layers: list[list[str]] = [[] for _ in range(num_layers)]
        adj = exp_in if reverse else exp_out

        def _visit(u: str) -> None:
            if u in visited:
                return
            visited.add(u)
            order_layers[node_layer[u]].append(u)
            nbrs = list(adj.get(u, []))
            if not reverse:
                nbrs.sort(key=lambda v: (_role_bias(v) == 2, _merge_sig(v)[0], _merge_sig(v)[1], _role_bias(v), v))
            else:
                nbrs.sort(key=lambda v: (_role_bias(v) == 2, _role_bias(v), node_layer.get(v, 0), v))
            for v in nbrs:
                _visit(v)

        layer_seq = range(num_layers - 1, -1, -1) if reverse else range(num_layers)
        for l_idx in layer_seq:
            seeds = sorted(
                layers_init[l_idx],
                key=lambda n: (_role_bias(n) == 2, _role_bias(n), _merge_sig(n)[0], _merge_sig(n)[1], n),
            )
            for s in seeds:
                _visit(s)
        return order_layers

    candidates = [
        _build_dfs_seed(reverse=False),
        _build_dfs_seed(reverse=True),
    ]

    best_global_layers = [list(col) for col in candidates[0]]
    best_global_cross = _total_crossings(best_global_layers, exp_out)

    for seed_layers in candidates:
        work = [list(col) for col in seed_layers]
        c_cur = _total_crossings(work, exp_out)
        if c_cur < best_global_cross:
            best_global_cross = c_cur
            best_global_layers = [list(col) for col in work]

        for sweep in range(24):
            if sweep % 2 == 0:
                for l_idx in range(1, num_layers):
                    prev_pos = {n: i for i, n in enumerate(work[l_idx - 1])}
                    cur_pos = {n: i for i, n in enumerate(work[l_idx])}

                    def _key_fwd(n: str, _pp=prev_pos, _cp=cur_pos) -> tuple[float, int, int]:
                        nbrs = [_pp[p] for p in exp_in.get(n, []) if p in _pp]
                        bary = sum(nbrs) / len(nbrs) if nbrs else float(_cp[n])
                        return (bary, _role_bias(n), _cp[n])

                    work[l_idx].sort(key=_key_fwd)
            else:
                for l_idx in range(num_layers - 2, -1, -1):
                    next_pos = {n: i for i, n in enumerate(work[l_idx + 1])}
                    cur_pos = {n: i for i, n in enumerate(work[l_idx])}

                    def _key_bwd(n: str, _np=next_pos, _cp=cur_pos) -> tuple[float, int, int]:
                        nbrs = [_np[c] for c in exp_out.get(n, []) if c in _np]
                        bary = sum(nbrs) / len(nbrs) if nbrs else float(_cp[n])
                        return (bary, _role_bias(n), _cp[n])

                    work[l_idx].sort(key=_key_bwd)

            improved = True
            t_iters = 0
            while improved and t_iters < 6:
                improved = False
                t_iters += 1
                for l_idx in range(num_layers):
                    col = work[l_idx]
                    if len(col) < 2:
                        continue
                    prev_pos = {n: i for i, n in enumerate(work[l_idx - 1])} if l_idx > 0 else {}
                    next_pos = {n: i for i, n in enumerate(work[l_idx + 1])} if l_idx + 1 < num_layers else {}
                    for i in range(len(col) - 1):
                        a, b = col[i], col[i + 1]
                        c_ab = 0
                        c_ba = 0
                        if prev_pos:
                            x1, x2 = _pair_crossings_between(a, b, prev_pos, exp_in)
                            c_ab += x1
                            c_ba += x2
                        if next_pos:
                            x1, x2 = _pair_crossings_between(a, b, next_pos, exp_out)
                            c_ab += x1
                            c_ba += x2
                        if c_ba < c_ab:
                            col[i], col[i + 1] = b, a
                            improved = True

            c_now = _total_crossings(work, exp_out)
            if c_now < best_global_cross:
                best_global_cross = c_now
                best_global_layers = [list(col) for col in work]
                if best_global_cross == 0:
                    return best_global_layers

    return best_global_layers


def _pav_place_column(
    targets: list[float],
    weights: list[float],
    min_seps: list[float],
) -> list[float]:
    """Exact O(n) Pool Adjacent Violators minimizing sum w_i*(y_i - t_i)^2 s.t. y_{i+1}-y_i >= min_seps[i]."""
    n = len(targets)
    if n == 0:
        return []
    if n == 1:
        return [targets[0]]

    offsets = [0.0] * n
    for i in range(1, n):
        offsets[i] = offsets[i - 1] + min_seps[i - 1]

    shifted = [targets[i] - offsets[i] for i in range(n)]

    blocks: list[list[float]] = []
    for i in range(n):
        w = max(0.05, weights[i])
        blocks.append([float(i), float(i), w, w * shifted[i]])
        while len(blocks) >= 2:
            b1 = blocks[-2]
            b2 = blocks[-1]
            if (b1[3] / b1[2]) > (b2[3] / b2[2]):
                b1[1] = b2[1]
                b1[2] += b2[2]
                b1[3] += b2[3]
                blocks.pop()
            else:
                break

    res = [0.0] * n
    for b in blocks:
        s_i, e_i = int(b[0]), int(b[1])
        val = b[3] / b[2]
        for i in range(s_i, e_i + 1):
            res[i] = val + offsets[i]
    return res


def _pair_sep(a: str, b: str, item_heights: dict[str, float], is_dummy: dict[str, bool]) -> float:
    da = is_dummy.get(a, False)
    db = is_dummy.get(b, False)
    if da and db:
        gap = 14.0
    elif da or db:
        gap = 18.0
    else:
        gap = 26.0
    return item_heights[a] / 2.0 + item_heights[b] / 2.0 + gap


def _compute_vertical_coords(
    exp_layers: list[list[str]],
    exp_out: dict[str, list[str]],
    exp_in: dict[str, list[str]],
    item_heights: dict[str, float],
    is_dummy: dict[str, bool],
    arc_chains: dict[int, list[str]],
    subordinate_nodes: set[str],
    node_specs: dict[str, dict[str, Any]],
) -> dict[str, float]:
    """Assign Y coordinates with FLAT HORIZONTAL BACKBONE locking and ruler-straight bypass rails."""
    num_layers = len(exp_layers)
    y_pos: dict[str, float] = {}

    for col in exp_layers:
        if not col:
            continue
        seps = [_pair_sep(col[i], col[i + 1], item_heights, is_dummy) for i in range(len(col) - 1)]
        total_h = sum(seps)
        cur = -total_h / 2.0
        y_pos[col[0]] = cur
        for i, sep in enumerate(seps):
            cur += sep
            y_pos[col[i + 1]] = cur

    # Asymmetric edge-pull weight with STRICT 1-to-1 RIGID HORIZONTAL BEAM locking:
    # - A link (u, v) gets rigid lock weight (30.0) ONLY when BOTH u (main_out==1) and v (main_in==1)
    #   form a 1-to-1 sequential chain! Multi-input joins (e.g. tauJoin) and multi-output splits (e.g. tau_1)
    #   exert light pull (0.6) so they NEVER bend a sequential lane into a diagonal staircase!
    # - Subordinate detour nodes (redo-loop tau, skip bypass tau) exert near-zero pull (0.04) on main nodes
    #   while still hugging tightly (4.0) to their own host places.
    main_out_deg: dict[str, int] = {}
    main_in_deg: dict[str, int] = {}
    for col in exp_layers:
        for nid in col:
            main_out_deg[nid] = sum(1 for c in exp_out.get(nid, []) if c not in subordinate_nodes)
            main_in_deg[nid] = sum(1 for p in exp_in.get(nid, []) if p not in subordinate_nodes)

    def _pull_weight(node: str, nbr: str, nbr_is_pred: bool) -> float:
        n_dum = is_dummy.get(node, False)
        p_dum = is_dummy.get(nbr, False)
        n_sub = node in subordinate_nodes
        p_sub = nbr in subordinate_nodes

        if n_dum and p_dum:
            return 18.0
        if n_dum and not p_dum:
            # Dummy rail leaving a 1-exit node locks flat to its source; entering a multi-join is light
            if nbr_is_pred:
                return 16.0 if (not p_sub and len(exp_out.get(nbr, [])) <= 2) else 1.5
            return 1.0 if len(exp_in.get(nbr, [])) >= 2 else 12.0
        if not n_dum and p_dum:
            return 0.25 if not n_sub else 4.0
        if not n_sub and p_sub:
            return 0.04
        if n_sub and not p_sub:
            return 4.0
        # Both are real main-flow nodes:
        u_id, v_id = (nbr, node) if nbr_is_pred else (node, nbr)
        u_single = main_out_deg.get(u_id, 0) <= 1
        v_single = main_in_deg.get(v_id, 0) <= 1
        if u_single and v_single:
            return 32.0  # Rigid 1-to-1 horizontal beam!
        # Multi-split or multi-join node centers symmetrically on its branches,
        # while the branches themselves stay flat rather than tilting toward the split/join!
        if nbr_is_pred and not u_single and v_single:
            return 0.6  # Branch node should not be bent by multi-output split
        if not nbr_is_pred and u_single and not v_single:
            return 0.6  # Branch node should not be bent by multi-input join
        return 4.0  # Split/join node itself centers cleanly across its branches

    for sweep in range(30):
        if sweep % 2 == 0:
            l_range = range(1, num_layers)
            nbr_map = exp_in
            is_pred = True
        else:
            l_range = range(num_layers - 2, -1, -1)
            nbr_map = exp_out
            is_pred = False

        for l_idx in l_range:
            col = exp_layers[l_idx]
            if not col:
                continue
            targets: list[float] = []
            weights: list[float] = []
            for n in col:
                nbrs = [p for p in nbr_map.get(n, []) if p in y_pos]
                if nbrs:
                    t_sum = 0.0
                    w_sum = 0.0
                    for p in nbrs:
                        ew = _pull_weight(n, p, is_pred)
                        t_sum += ew * y_pos[p]
                        w_sum += ew
                    targets.append(t_sum / w_sum)
                    weights.append(min(36.0, w_sum))
                else:
                    targets.append(y_pos[n])
                    weights.append(0.3)

            seps = [_pair_sep(col[i], col[i + 1], item_heights, is_dummy) for i in range(len(col) - 1)]
            placed = _pav_place_column(targets, weights, seps)
            for n, ny in zip(col, placed):
                y_pos[n] = ny

    # Final two-sided balanced alignment pass (locks 1-to-1 beams dead-flat & centers forks/joins)
    for _ in range(10):
        for l_idx in range(num_layers):
            col = exp_layers[l_idx]
            if not col:
                continue
            targets = []
            weights = []
            for n in col:
                in_nbrs = [p for p in exp_in.get(n, []) if p in y_pos]
                out_nbrs = [p for p in exp_out.get(n, []) if p in y_pos]
                t_sum = 0.0
                w_sum = 0.0
                for p in in_nbrs:
                    ew = _pull_weight(n, p, True)
                    t_sum += ew * y_pos[p]
                    w_sum += ew
                for p in out_nbrs:
                    ew = _pull_weight(n, p, False)
                    t_sum += ew * y_pos[p]
                    w_sum += ew
                if w_sum > 0:
                    targets.append(t_sum / w_sum)
                    weights.append(min(36.0, w_sum))
                else:
                    targets.append(y_pos[n])
                    weights.append(0.4)
            seps = [_pair_sep(col[i], col[i + 1], item_heights, is_dummy) for i in range(len(col) - 1)]
            placed = _pav_place_column(targets, weights, seps)
            for n, ny in zip(col, placed):
                y_pos[n] = ny

    # Phase 4B: Rigid 1-to-1 chain flat-horizontal snapping!
    # Snaps maximal sequential main-flow chains (e.g. ER Triage -> ... -> Admission IC -> p_42,
    # Leucocytes lane, CRP lane, etc.) onto ONE exact flat horizontal Y whenever collision-free!
    loc_in_col: dict[str, tuple[int, int]] = {}
    for l_idx, col in enumerate(exp_layers):
        for pos_i, nid in enumerate(col):
            loc_in_col[nid] = (l_idx, pos_i)

    def _corridor_bounds(nid: str) -> tuple[float, float]:
        l_idx, pos_i = loc_in_col[nid]
        col = exp_layers[l_idx]
        lo = -1e9
        hi = 1e9
        if pos_i > 0:
            prev_n = col[pos_i - 1]
            lo = y_pos[prev_n] + _pair_sep(prev_n, nid, item_heights, is_dummy)
        if pos_i + 1 < len(col):
            next_n = col[pos_i + 1]
            hi = y_pos[next_n] - _pair_sep(nid, next_n, item_heights, is_dummy)
        return lo, hi

    # Build maximal 1-to-1 main-flow chains of real non-subordinate nodes
    rigid_next: dict[str, str] = {}
    rigid_prev: dict[str, str] = {}
    for col in exp_layers:
        for u in col:
            if is_dummy.get(u, False) or u in subordinate_nodes:
                continue
            if main_out_deg.get(u, 0) != 1:
                continue
            main_children = [c for c in exp_out.get(u, []) if c not in subordinate_nodes]
            if len(main_children) == 1:
                v = main_children[0]
                if not is_dummy.get(v, False) and main_in_deg.get(v, 0) == 1:
                    rigid_next[u] = v
                    rigid_prev[v] = u

    rigid_chains: list[list[str]] = []
    for u in rigid_next:
        if u not in rigid_prev:
            ch = [u]
            cur = u
            while cur in rigid_next:
                cur = rigid_next[cur]
                ch.append(cur)
            if len(ch) >= 2:
                rigid_chains.append(ch)

    long_chains = [ch for ch in arc_chains.values() if len(ch) >= 3]
    for _beam_pass in range(6):
        # 1. Straighten multi-column bypass dummy rails first (opens clear ceiling/floor corridors!)
        for ch in long_chains:
            dummies = ch[1:-1]
            u_id, v_id = ch[0], ch[-1]
            u_y, v_y = y_pos[u_id], y_pos[v_id]
            bounds = [_corridor_bounds(d) for d in dummies]
            c_lo = max(b[0] for b in bounds)
            c_hi = min(b[1] for b in bounds)
            if c_lo <= c_hi:
                if c_lo <= u_y <= c_hi:
                    y_flat = u_y
                elif c_lo <= v_y <= c_hi:
                    y_flat = v_y
                else:
                    pref = u_y if len(exp_out.get(u_id, [])) <= len(exp_in.get(v_id, [])) else v_y
                    y_flat = max(c_lo, min(c_hi, pref))
                for d in dummies:
                    y_pos[d] = y_flat
            else:
                for idx_d, d in enumerate(dummies):
                    prev_y = y_pos[ch[idx_d]]
                    next_y = y_pos[ch[idx_d + 2]]
                    lo, hi = _corridor_bounds(d)
                    if lo <= hi:
                        y_pos[d] = max(lo, min(hi, 0.5 * (prev_y + next_y)))

        # 2. Snap rigid 1-to-1 main-flow chains onto ONE exact flat horizontal beam!
        for ch in rigid_chains:
            bounds = [_corridor_bounds(n) for n in ch]
            c_lo = max(b[0] for b in bounds)
            c_hi = min(b[1] for b in bounds)
            if c_lo <= c_hi:
                y_flat = max(c_lo, min(c_hi, y_pos[ch[0]]))
                for n in ch:
                    y_pos[n] = y_flat
            else:
                cur_target = y_pos[ch[0]]
                for n in ch[1:]:
                    lo, hi = _corridor_bounds(n)
                    if lo <= hi:
                        y_pos[n] = max(lo, min(hi, cur_target))
                        cur_target = y_pos[n]

        # 3. Re-hug subordinate skip/redo tau tightly to their newly flattened host places!
        for sub_n in subordinate_nodes:
            if is_dummy.get(sub_n, False) or sub_n not in loc_in_col:
                continue
            nbrs = [p for p in (exp_in.get(sub_n, []) + exp_out.get(sub_n, [])) if p in y_pos and not is_dummy.get(p, False)]
            if nbrs:
                lo, hi = _corridor_bounds(sub_n)
                if lo <= hi:
                    avg_y = sum(y_pos[p] for p in nbrs) / len(nbrs)
                    y_pos[sub_n] = max(lo, min(hi, avg_y))

    return y_pos


def _radial_or_spread_ports(
    node: PetriNodeLayout,
    side: str,  # "right" | "left"
    entries: list[tuple[float, float, int, bool]],  # (partner_x, partner_y, e_idx, is_src)
) -> dict[tuple[int, bool], Point2D]:
    """Compute exact textbook radial circle ports or crisp rectangular edge ports."""
    out: dict[tuple[int, bool], Point2D] = {}
    cnt = len(entries)
    if cnt == 0:
        return out

    ordered = sorted(entries, key=lambda item: (item[1], item[2]))

    if node.kind == "place":
        r = node.width / 2.0
        if cnt <= 4:
            raw_angles: list[float] = []
            for px, py, _e_idx, _is_src in ordered:
                dx = px - node.x
                dy = py - node.y
                if side == "right":
                    ang = math.atan2(dy, max(12.0, dx))
                else:
                    ang = math.atan2(dy, max(12.0, -dx))
                ang = max(-math.radians(72.0), min(math.radians(58.0 if (node.initial_tokens > 0 or node.final_tokens > 0) else 72.0), ang))
                raw_angles.append(ang)

            min_sep = math.radians(13.0)
            adj = list(raw_angles)
            max_bot_rad = math.radians(58.0 if (node.initial_tokens > 0 or node.final_tokens > 0) else 74.0)
            for _ in range(4):
                for i in range(len(adj) - 1):
                    if adj[i + 1] - adj[i] < min_sep:
                        mid = 0.5 * (adj[i] + adj[i + 1])
                        adj[i] = max(-math.radians(74.0), mid - min_sep / 2.0)
                        adj[i + 1] = min(max_bot_rad, mid + min_sep / 2.0)

            for ang, (_px, _py, e_idx, is_src) in zip(adj, ordered):
                if side == "right":
                    pt = (node.x + r * math.cos(ang), node.y + r * math.sin(ang))
                else:
                    pt = (node.x - r * math.cos(ang), node.y + r * math.sin(ang))
                out[(e_idx, is_src)] = pt
        else:
            has_label_below = node.initial_tokens > 0 or node.final_tokens > 0
            top_ang = -math.radians(min(74.0, 11.5 * (cnt - 1)))
            bot_ang = math.radians(min(54.0 if has_label_below else 74.0, 11.5 * (cnt - 1)))
            for i, (_px, _py, e_idx, is_src) in enumerate(ordered):
                t = i / (cnt - 1)
                ang = top_ang + t * (bot_ang - top_ang)
                if side == "right":
                    pt = (node.x + r * math.cos(ang), node.y + r * math.sin(ang))
                else:
                    pt = (node.x - r * math.cos(ang), node.y + r * math.sin(ang))
                out[(e_idx, is_src)] = pt
        return out

    hw = node.width / 2.0
    hh = node.height / 2.0
    max_span = min(hh * 0.72, 7.5 * max(1, cnt - 1))
    x_edge = (node.x + hw) if side == "right" else (node.x - hw)
    for i, (_px, _py, e_idx, is_src) in enumerate(ordered):
        frac = 0.0 if cnt <= 1 else ((i / (cnt - 1)) * 2.0 - 1.0)
        out[(e_idx, is_src)] = (x_edge, node.y + frac * max_span)
    return out


def _describe_silent_role(
    in_deg: int,
    out_deg: int,
    is_redo: bool,
    is_skip: bool,
) -> str:
    if is_redo:
        return "Redo-Loop (Pengulangan)"
    if in_deg == 1 and out_deg > 1:
        return f"AND-Split (Paralel {out_deg} cabang)"
    if in_deg > 1 and out_deg == 1:
        return f"AND-Join (Gabung {in_deg} cabang)"
    if is_skip:
        return "Skip / Bypass (Opsional)"
    return "Kontrol Alur (τ)"


def build_petri_layout(
    net: Any,
    im: Any,
    fm: Any,
    title: str = "",
    subtitle: str = "",
    activity_frequencies: dict[str, int] | None = None,
) -> PetriGraphLayout:
    """Compute classic textbook Petri net layout with flat horizontal chains & straight/orthogonal arrows."""
    im_dict = dict(im) if im else {}
    fm_dict = dict(fm) if fm else {}
    freq_map = dict(activity_frequencies) if activity_frequencies else {}
    max_freq = max(freq_map.values(), default=0)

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
        mark_str = " · ".join(mark_parts) if mark_parts else "Place internal (kondisi/state)"
        if init_tok > 0 and fin_tok > 0:
            sub_lbl = f"IM:{init_tok} · FM:{fin_tok}"
        elif init_tok > 0:
            sub_lbl = f"IM:{init_tok}"
        elif fin_tok > 0:
            sub_lbl = f"FM:{fin_tok}"
        else:
            sub_lbl = ""
        diameter = 46.0 if (init_tok > 0 or fin_tok > 0) else 42.0
        node_specs[nid] = {
            "kind": "place",
            "name": raw_name,
            "display_label": short_lbl,
            "sub_label": sub_lbl,
            "width": diameter,
            "height": diameter,
            "initial_tokens": init_tok,
            "final_tokens": fin_tok,
            "role_summary": mark_str,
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
            if len(disp) <= 3 and freq_val is None:
                w = 54.0
                h = 46.0
            else:
                w = max(116.0, min(232.0, len(disp) * 7.8 + 34.0))
                h = 48.0 if freq_val is not None else 42.0
            kind = "transition"
            freq_txt = f"{freq_val:,}".replace(",", ".") + "x" if freq_val is not None else ""
            role_sum = f"Transition Aktivitas ({freq_txt})" if freq_txt else "Transition Aktivitas"
        else:
            disp = "τ"
            freq_val = None
            heat = 0.0
            freq_txt = ""
            w = 22.0
            h = 38.0
            kind = "silent"
            role_sum = "Silent Transition (τ)"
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
            "role_summary": role_sum,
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

    # Phase 1: True cycle removal + textbook redo-loop orientation
    dag_out, dag_in, reversed_edges, redo_loop_trans = _remove_cycles_petri(
        connected_ids, node_specs, adj_out, adj_in, arc_list
    )

    # Identify true bypass skip silent transitions (distinct from main-flow init/exit tau!)
    bypass_skips = _identify_bypass_skips(
        connected_ids, node_specs, dag_out, dag_in, redo_loop_trans
    )

    # Phase 2: Strictly bipartite minimum-span layer assignment
    layer_map, max_layer, direct_im_fm = _assign_bipartite_layers(
        connected_ids, node_specs, dag_out, dag_in, redo_loop_trans, bypass_skips
    )

    # Phase 3: Expand multi-column edges with dummy routing tracks
    num_layers = (max_layer + 1) if connected_ids else 0
    exp_layers: list[list[str]] = [[] for _ in range(num_layers)]
    exp_out: dict[str, list[str]] = {}
    exp_in: dict[str, list[str]] = {}
    is_dummy: dict[str, bool] = {}
    item_heights: dict[str, float] = {}
    item_widths: dict[str, float] = {}
    subordinate_nodes: set[str] = set(redo_loop_trans) | set(bypass_skips)

    for nid in connected_ids:
        exp_layers[layer_map[nid]].append(nid)
        exp_out[nid] = []
        exp_in[nid] = []
        is_dummy[nid] = False
        sp = node_specs[nid]
        item_heights[nid] = sp["height"]
        item_widths[nid] = sp["width"]

    arc_chains: dict[int, list[str]] = {}
    conn_set = set(connected_ids)

    for e_idx, (u, v, _w) in enumerate(arc_list):
        if u not in conn_set or v not in conn_set or u == v:
            continue
        is_rev = (u, v) in reversed_edges
        du, dv = (v, u) if is_rev else (u, v)
        lu = layer_map[du]
        lv = layer_map[dv]
        if lu > lv:
            du, dv = dv, du
            lu, lv = lv, lu
            is_rev = True

        edge_is_sub = (du in subordinate_nodes) or (dv in subordinate_nodes)
        if lv - lu <= 1:
            chain = [du, dv]
        else:
            chain = [du]
            for mid_l in range(lu + 1, lv):
                did = f"__D_{e_idx}_{mid_l}"
                exp_layers[mid_l].append(did)
                exp_out[did] = []
                exp_in[did] = []
                is_dummy[did] = True
                if edge_is_sub:
                    subordinate_nodes.add(did)
                item_heights[did] = 6.0
                item_widths[did] = 4.0
                chain.append(did)
            chain.append(dv)

        arc_chains[e_idx] = chain
        for a, b in zip(chain, chain[1:]):
            exp_out[a].append(b)
            exp_in[b].append(a)

    # Phase 4: Crossing minimization
    ordered_layers = _minimize_crossings(
        exp_layers, exp_out, exp_in, node_specs, redo_loop_trans, bypass_skips, direct_im_fm
    )

    # Phase 5: Vertical Y coordinates (Flat-Backbone PAV + Flat Rail Locking)
    margin_x = 58.0
    margin_top = 48.0
    margin_bottom = 52.0

    y_raw = _compute_vertical_coords(
        ordered_layers,
        exp_out,
        exp_in,
        item_heights,
        is_dummy,
        arc_chains,
        subordinate_nodes,
        node_specs,
    )

    if y_raw:
        min_top = min(y_raw[n] - item_heights[n] / 2.0 for n in y_raw)
        y_shift = margin_top - min_top
        y_pos = {n: y + y_shift for n, y in y_raw.items()}
        max_bot = max(
            y_pos[n]
            + item_heights[n] / 2.0
            + (
                28.0
                if (
                    n in node_specs
                    and node_specs[n]["kind"] == "place"
                    and (node_specs[n]["initial_tokens"] > 0 or node_specs[n]["final_tokens"] > 0)
                )
                else 0.0
            )
            for n in y_pos
        )
    else:
        y_pos = {}
        max_bot = margin_top + 140.0

    # Dynamic gutter width per column gap so staggered orthogonal risers have plenty of room!
    base_gap = 46.0 if len(ordered_layers) >= 10 else 54.0
    gutter_riser_count: dict[int, int] = {}
    for e_idx, ch in arc_chains.items():
        if len(ch) < 3:
            continue
        du, dv = ch[0], ch[-1]
        lu, lv = layer_map[du], layer_map[dv]
        if abs(y_pos[du] - y_pos[ch[1]]) > 2.5:
            gutter_riser_count[lu] = gutter_riser_count.get(lu, 0) + 1
        if abs(y_pos[ch[-2]] - y_pos[dv]) > 2.5:
            gutter_riser_count[lv - 1] = gutter_riser_count.get(lv - 1, 0) + 1

    col_widths: list[float] = []
    for col in ordered_layers:
        real_w = [item_widths[n] for n in col if not is_dummy.get(n, False)]
        col_widths.append(max(real_w) if real_w else 22.0)

    col_x: list[float] = []
    col_right_edge: list[float] = []
    col_left_edge: list[float] = []
    cursor_x = margin_x
    for l_idx, w in enumerate(col_widths):
        col_left_edge.append(cursor_x)
        col_x.append(cursor_x + w / 2.0)
        col_right_edge.append(cursor_x + w)
        if l_idx + 1 < len(col_widths):
            risers = gutter_riser_count.get(l_idx, 0)
            g_gap = max(base_gap, 24.0 + risers * 8.5)
            cursor_x += w + g_gap
        else:
            cursor_x += w

    main_graph_w = max((cursor_x + margin_x) if col_widths else 520.0, 520.0)

    coord_xy: dict[str, Point2D] = {}
    for l_idx, col in enumerate(ordered_layers):
        cx = col_x[l_idx]
        for n in col:
            coord_xy[n] = (cx, y_pos[n])

    def _short_ref(nid: str) -> str:
        sp = node_specs[nid]
        if sp["kind"] == "silent":
            return f"τ ({sp['name']})"
        return sp["display_label"]

    positioned_nodes: dict[str, PetriNodeLayout] = {}
    for nid in connected_ids:
        sp = node_specs[nid]
        nx, ny = coord_xy[nid]

        in_refs = [_short_ref(p) for p in adj_in[nid]]
        out_refs = [_short_ref(c) for c in adj_out[nid]]
        in_txt = ", ".join(in_refs[:6]) + (f" (+{len(in_refs) - 6} lagi)" if len(in_refs) > 6 else "")
        out_txt = ", ".join(out_refs[:6]) + (f" (+{len(out_refs) - 6} lagi)" if len(out_refs) > 6 else "")

        if sp["kind"] == "place":
            role_sum = sp["role_summary"]
            tip = (
                f"[PLACE] {sp['display_label']}\n"
                f"Jenis: {role_sum}\n"
                f"Nama XES/PM4Py: {sp['name']}\n"
                f"Masuk ({len(in_refs)}): {in_txt or '—'}\n"
                f"Keluar ({len(out_refs)}): {out_txt or '—'}"
            )
        elif sp["kind"] == "silent":
            role_sum = _describe_silent_role(
                len(adj_in[nid]),
                len(adj_out[nid]),
                nid in redo_loop_trans,
                nid in bypass_skips,
            )
            tip = (
                f"[SILENT TRANSITION τ] {role_sum}\n"
                f"ID Internal: {sp['name']}\n"
                f"Masuk ({len(in_refs)}): {in_txt or '—'}\n"
                f"Keluar ({len(out_refs)}): {out_txt or '—'}"
            )
        else:
            role_sum = sp["role_summary"]
            freq_line = f"Frekuensi di Log: {sp['sub_label']} event\n" if sp["sub_label"] else ""
            tip = (
                f"[TRANSITION / AKTIVITAS] {sp['display_label']}\n"
                f"{freq_line}"
                f"Masuk ({len(in_refs)}): {in_txt or '—'}\n"
                f"Keluar ({len(out_refs)}): {out_txt or '—'}"
            )

        positioned_nodes[nid] = PetriNodeLayout(
            node_id=nid,
            kind=sp["kind"],
            name=sp["name"],
            display_label=sp["display_label"],
            sub_label=sp["sub_label"],
            x=nx,
            y=ny,
            width=sp["width"],
            height=sp["height"],
            layer=layer_map[nid],
            initial_tokens=sp["initial_tokens"],
            final_tokens=sp["final_tokens"],
            in_degree=len(adj_in[nid]),
            out_degree=len(adj_out[nid]),
            is_isolated=False,
            is_redo_loop=(nid in redo_loop_trans),
            role_summary=role_sum,
            freq_count=sp.get("freq_count"),
            heat_ratio=float(sp.get("heat_ratio", 0.0)),
            tooltip=tip,
        )

    isolated_banner_y: float | None = None
    total_height = max_bot + margin_bottom

    if isolated_ids:
        isolated_banner_y = max_bot + 34.0
        iso_y = isolated_banner_y + 44.0
        iso_x = margin_x
        row_max_h = 48.0
        wrap_limit = max(main_graph_w - margin_x, 760.0)
        for nid in isolated_ids:
            sp = node_specs[nid]
            iso_w = sp["width"]
            if sp["kind"] == "transition" and sp["sub_label"]:
                sub_iso_txt = f"{sp['sub_label']} · Terisolasi"
                iso_w = max(iso_w, len(sub_iso_txt) * 7.2 + 30.0)
            if iso_x + iso_w > wrap_limit and iso_x > margin_x:
                iso_x = margin_x
                iso_y += row_max_h + 24.0
            cx = iso_x + iso_w / 2.0
            kind_cap = "PLACE" if sp["kind"] == "place" else ("SILENT TRANSITION τ" if sp["kind"] == "silent" else "TRANSITION / AKTIVITAS")
            freq_line = f"Frekuensi di Log: {sp['sub_label']} event\n" if sp["sub_label"] else ""
            tip = (
                f"[{kind_cap}] {sp['display_label']}\n"
                f"{freq_line}"
                f"Status: TERISOLASI (0 arc masuk, 0 arc keluar — tidak terhubung pada hasil discovery)"
            )
            positioned_nodes[nid] = PetriNodeLayout(
                node_id=nid,
                kind=sp["kind"],
                name=sp["name"],
                display_label=sp["display_label"],
                sub_label=sp["sub_label"],
                x=cx,
                y=iso_y,
                width=sp["width"] if iso_w == sp["width"] else iso_w,
                height=sp["height"],
                layer=-1,
                initial_tokens=sp["initial_tokens"],
                final_tokens=sp["final_tokens"],
                in_degree=0,
                out_degree=0,
                is_isolated=True,
                is_redo_loop=False,
                role_summary="Elemen terisolasi (0 arc)",
                freq_count=sp.get("freq_count"),
                heat_ratio=float(sp.get("heat_ratio", 0.0)),
                tooltip=tip,
            )
            iso_x += iso_w + 22.0
        total_height = iso_y + 54.0
        main_graph_w = max(main_graph_w, iso_x + margin_x)

    # Phase 6: Ports & Two-Mode Zero-Crookedness Edge Routing
    # Mode A: 100% razor-straight line for adjacent edges & clear line-of-sight shortcuts
    # Mode B: Crisp 90-degree orthogonal horizontal-vertical rails with staggered gutter risers!
    port_groups: dict[tuple[str, str], list[tuple[float, float, int, bool]]] = {}
    edge_meta: dict[int, tuple[str, str, bool, list[str]]] = {}

    for e_idx, (u, v, _w) in enumerate(arc_list):
        if u not in positioned_nodes or v not in positioned_nodes or u == v:
            continue
        nu = positioned_nodes[u]
        nv = positioned_nodes[v]
        is_back = (u, v) in reversed_edges or (nu.x > nv.x + 1.0)
        chain = arc_chains.get(e_idx, [u, v])
        travel = list(reversed(chain)) if (chain[0] != u) else list(chain)
        next_pt = coord_xy[travel[1]]
        prev_pt = coord_xy[travel[-2]]

        s_side, t_side = ("right", "left") if not is_back else ("left", "right")
        edge_meta[e_idx] = (s_side, t_side, is_back, travel)
        port_groups.setdefault((u, s_side), []).append((next_pt[0], next_pt[1], e_idx, True))
        port_groups.setdefault((v, t_side), []).append((prev_pt[0], prev_pt[1], e_idx, False))

    src_port: dict[int, Point2D] = {}
    dst_port: dict[int, Point2D] = {}
    for (nid, side), entries in port_groups.items():
        node = positioned_nodes[nid]
        resolved = _radial_or_spread_ports(node, side, entries)
        for (e_idx, is_src), pt in resolved.items():
            if is_src:
                src_port[e_idx] = pt
            else:
                dst_port[e_idx] = pt

    # Pre-plan orthogonal vertical risers in every gutter so NO two vertical segments ever overlap!
    # A gutter g sits between column g and column g+1: [col_right_edge[g], col_left_edge[g+1]]
    gutter_slots_req: dict[int, list[tuple[float, int, str]]] = {}  # gutter -> [(sort_key, e_idx, tag)]
    direct_straight_edges: set[int] = set()
    pair_set = {(u, v) for u, v, _ in arc_list}

    for e_idx, (u, v, _w) in enumerate(arc_list):
        if e_idx not in edge_meta:
            continue
        _ss, _ts, is_back, travel = edge_meta[e_idx]
        p_s = src_port[e_idx]
        p_t = dst_port[e_idx]

        # 1-hop adjacent column edge -> ALWAYS pure straight line!
        if len(travel) == 2:
            direct_straight_edges.add(e_idx)
            continue

        # Dead-flat horizontal line-of-sight -> pure straight horizontal line;
        # all other multi-column bypasses use consistent crisp 90-degree orthogonal bus rails!
        if abs(p_s[1] - p_t[1]) <= 2.5 and _line_of_sight_clear(p_s, p_t, u, v, positioned_nodes, pad=11.0):
            direct_straight_edges.add(e_idx)
            continue

        # Otherwise crisp 90-degree orthogonal routing: register vertical riser slots in gutters
        # For each consecutive pair along travel where Y changes, assign a staggered X in that gutter
        ys = [p_s[1]] + [coord_xy[mid][1] for mid in travel[1:-1]] + [p_t[1]]
        ls = [layer_map[u]] + [
            int(mid.split("_")[-1]) if mid.startswith("__D_") else layer_map[mid]
            for mid in travel[1:-1]
        ] + [layer_map[v]]
        for seg_i in range(len(ys) - 1):
            if abs(ys[seg_i] - ys[seg_i + 1]) > 1.5:
                g_idx = min(ls[seg_i], ls[seg_i + 1])
                # Sort risers so outer long jumps sit neatly without crossing inner risers
                sort_k = (abs(ys[seg_i] - ys[seg_i + 1]), min(ys[seg_i], ys[seg_i + 1]))
                gutter_slots_req.setdefault(g_idx, []).append((sort_k[0], e_idx, f"{seg_i}"))

    # Allocate exact X coordinates in each gutter
    riser_x: dict[tuple[int, str], float] = {}
    for g_idx, reqs in gutter_slots_req.items():
        if g_idx < 0 or g_idx + 1 >= len(col_left_edge):
            continue
        gx0 = col_right_edge[g_idx] + 10.0
        gx1 = col_left_edge[g_idx + 1] - 10.0
        if gx1 <= gx0:
            mid = 0.5 * (col_right_edge[g_idx] + col_left_edge[g_idx + 1])
            for _sk, e_idx, tag in reqs:
                riser_x[(e_idx, tag)] = mid
        else:
            reqs.sort(key=lambda item: (item[0], item[1], item[2]))
            cnt = len(reqs)
            for idx_r, (_sk, e_idx, tag) in enumerate(reqs):
                frac = 0.5 if cnt == 1 else (idx_r / (cnt - 1))
                riser_x[(e_idx, tag)] = gx0 + frac * (gx1 - gx0)

    edges: list[PetriEdgeLayout] = []

    for e_idx, (u, v, w) in enumerate(arc_list):
        nu = positioned_nodes.get(u)
        nv = positioned_nodes.get(v)
        if nu is None or nv is None:
            continue

        src_desc = nu.display_label if nu.kind != "silent" else f"τ ({nu.role_summary})"
        dst_desc = nv.display_label if nv.kind != "silent" else f"τ ({nv.role_summary})"

        if u == v:
            r_y = nu.height / 2.0
            p0 = (nu.x + 8.0, nu.y - r_y)
            p3 = (nu.x - 8.0, nu.y - r_y)
            c1 = (nu.x + 28.0, nu.y - r_y - 34.0)
            c2 = (nu.x - 28.0, nu.y - r_y - 34.0)
            segs: list[CubicSegment] = [(p0, c1, c2, p3)]
            near_pt = _cubic_point(segs[-1], 0.88)
            arrow_pts = _compute_arrowhead(p3, near_pt)
            mid_pt = _cubic_point(segs[0], 0.5)
            edges.append(
                PetriEdgeLayout(
                    source_id=u,
                    target_id=v,
                    weight=w,
                    is_back_edge=True,
                    p0=p0,
                    c1=c1,
                    c2=c2,
                    p3=p3,
                    polyline=[],
                    segments=segs,
                    arrow_pts=arrow_pts,
                    label_pos=(mid_pt[0], mid_pt[1] - 6.0),
                    tooltip=f"[LOOP ARC] {src_desc} → {dst_desc} (bobot={w})",
                )
            )
            continue

        _ss, _ts, is_back, travel = edge_meta[e_idx]
        p_s = src_port[e_idx]
        p_t = dst_port[e_idx]

        if e_idx in direct_straight_edges:
            bidirectional = (v, u) in pair_set and len(travel) == 2
            if bidirectional:
                bow = -16.0 if not is_back else 16.0
                mid_wp = (0.5 * (p_s[0] + p_t[0]), 0.5 * (p_s[1] + p_t[1]) + bow)
                clean_pts = [p_s, mid_wp, p_t]
            else:
                clean_pts = [p_s, p_t]
        else:
            # Crisp 90-degree orthogonal polyline (strictly horizontal & vertical segments!)
            ys = [p_s[1]] + [coord_xy[mid][1] for mid in travel[1:-1]] + [p_t[1]]
            ls = [layer_map[u]] + [
                int(mid.split("_")[-1]) if mid.startswith("__D_") else layer_map[mid]
                for mid in travel[1:-1]
            ] + [layer_map[v]]

            # Ensure horizontal arrival directly into circular place boundary at exact y = p_t[1]
            ortho_pts: list[Point2D] = [p_s]
            cur_y = p_s[1]
            for seg_i in range(len(ys) - 1):
                nxt_y = ys[seg_i + 1]
                if abs(nxt_y - cur_y) > 1.5:
                    g_idx = min(ls[seg_i], ls[seg_i + 1])
                    gx = riser_x.get(
                        (e_idx, f"{seg_i}"),
                        0.5 * (col_right_edge[g_idx] + col_left_edge[min(g_idx + 1, len(col_left_edge) - 1)]),
                    )
                    ortho_pts.append((gx, cur_y))
                    ortho_pts.append((gx, nxt_y))
                    cur_y = nxt_y
            ortho_pts.append(p_t)
            clean_pts = _prune_collinear(ortho_pts, eps=0.5)

        segs = []
        for a, b in zip(clean_pts, clean_pts[1:]):
            c1 = (a[0] + (b[0] - a[0]) / 3.0, a[1] + (b[1] - a[1]) / 3.0)
            c2 = (a[0] + 2.0 * (b[0] - a[0]) / 3.0, a[1] + 2.0 * (b[1] - a[1]) / 3.0)
            segs.append((a, c1, c2, b))

        arrow_pts = _compute_arrowhead(clean_pts[-1], clean_pts[-2])
        mid_i = len(clean_pts) // 2
        ma, mb = clean_pts[mid_i - 1], clean_pts[mid_i]
        mid_pt = (0.5 * (ma[0] + mb[0]), 0.5 * (ma[1] + mb[1]) - 7.0)

        arc_kind = "LOOP / BACK-ARC" if is_back else "ARC"
        edges.append(
            PetriEdgeLayout(
                source_id=u,
                target_id=v,
                weight=w,
                is_back_edge=is_back,
                p0=clean_pts[0],
                c1=segs[0][1],
                c2=segs[-1][2],
                p3=clean_pts[-1],
                polyline=clean_pts,
                segments=segs,
                arrow_pts=arrow_pts,
                label_pos=mid_pt,
                tooltip=f"[{arc_kind}] {src_desc} → {dst_desc} (bobot={w})",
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


def _edge_svg_path(e: PetriEdgeLayout) -> str:
    """Render razor-straight lines and crisp 90-degree orthogonal paths with tiny 5px rounded corners."""
    pts = e.polyline
    if pts and len(pts) >= 2:
        if len(pts) == 2:
            return f"M {pts[0][0]:.2f} {pts[0][1]:.2f} L {pts[1][0]:.2f} {pts[1][1]:.2f}"
        chunks = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
        for i in range(1, len(pts) - 1):
            p_prev = pts[i - 1]
            p_cur = pts[i]
            p_next = pts[i + 1]
            d1 = math.hypot(p_cur[0] - p_prev[0], p_cur[1] - p_prev[1])
            d2 = math.hypot(p_next[0] - p_cur[0], p_next[1] - p_cur[1])
            r = min(5.5, 0.35 * d1, 0.35 * d2)
            if r < 1.2:
                chunks.append(f"L {p_cur[0]:.2f} {p_cur[1]:.2f}")
            else:
                q1x = p_cur[0] - r * (p_cur[0] - p_prev[0]) / d1
                q1y = p_cur[1] - r * (p_cur[1] - p_prev[1]) / d1
                q2x = p_cur[0] + r * (p_next[0] - p_cur[0]) / d2
                q2y = p_cur[1] + r * (p_next[1] - p_cur[1]) / d2
                chunks.append(f"L {q1x:.2f} {q1y:.2f} Q {p_cur[0]:.2f} {p_cur[1]:.2f}, {q2x:.2f} {q2y:.2f}")
        chunks.append(f"L {pts[-1][0]:.2f} {pts[-1][1]:.2f}")
        return " ".join(chunks)

    segs = e.segments if e.segments else [(e.p0, e.c1, e.c2, e.p3)]
    first = segs[0][0]
    chunks = [f"M {first[0]:.2f} {first[1]:.2f}"]
    for _a, c1, c2, b in segs:
        chunks.append(f"C {c1[0]:.2f} {c1[1]:.2f}, {c2[0]:.2f} {c2[1]:.2f}, {b[0]:.2f} {b[1]:.2f}")
    return " ".join(chunks)


def render_petri_svg(layout: PetriGraphLayout, include_header: bool = True) -> str:
    """Render a PetriGraphLayout into a standalone, classic B&W textbook vector SVG with embedded legend."""
    header_h = 84.0 if (include_header and (layout.title or layout.subtitle)) else 0.0
    total_w = max(layout.width, 740.0)
    total_h = layout.height + header_h

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{total_h:.0f}" '
        f'viewBox="0 0 {total_w:.1f} {total_h:.1f}">',
        "<defs>"
        "<style>"
        'text { font-family: "Segoe UI", "Inter", Arial, sans-serif; }'
        '.mono { font-family: "Cascadia Mono", "Consolas", monospace; }'
        "</style>"
        "</defs>",
        f'<rect x="0" y="0" width="{total_w:.1f}" height="{total_h:.1f}" fill="#FFFFFF"/>',
    ]

    if header_h > 0:
        if layout.title:
            parts.append(
                f'<text x="28" y="26" font-size="14.5" font-weight="700" fill="#000000">'
                f"{html.escape(layout.title)}</text>"
            )
        if layout.subtitle:
            parts.append(
                f'<text x="28" y="44" font-size="11" fill="#4B5563">'
                f"{html.escape(layout.subtitle)}</text>"
            )

        ly = 66.0
        parts.append(
            f'<rect x="24" y="52" width="{total_w - 48:.1f}" height="26" rx="3" '
            f'fill="#FAFAFA" stroke="#D4D4D8" stroke-width="1"/>'
        )
        lx = 38.0
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#FFFFFF" stroke="#000000" stroke-width="1.8"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#111111">Place (State)</text>')
        lx += 98.0
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#FFFFFF" stroke="#000000" stroke-width="1.9"/>')
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="2.7" fill="#000000"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" font-weight="600" fill="#000000">Initial Marking</text>')
        lx += 112.0
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#FFFFFF" stroke="#000000" stroke-width="1.9"/>')
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="3.8" fill="none" stroke="#000000" stroke-width="1.1"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" font-weight="600" fill="#000000">Final Marking</text>')
        lx += 108.0
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 7.5:.1f}" width="16" height="13" fill="#FFFFFF" stroke="#000000" stroke-width="2.0"/>')
        parts.append(f'<text x="{lx + 22:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#000000">Transition (Aktivitas)</text>')
        lx += 138.0
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 7.5:.1f}" width="10" height="13" fill="#000000" stroke="#000000" stroke-width="1"/>')
        parts.append(f'<text x="{lx + 5:.1f}" y="{ly + 2.5:.1f}" font-size="9" font-weight="700" text-anchor="middle" fill="#FFFFFF">τ</text>')
        parts.append(f'<text x="{lx + 16:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#111111">Silent τ</text>')
        lx += 68.0
        parts.append(f'<line x1="{lx:.1f}" y1="{ly - 1:.1f}" x2="{lx + 16:.1f}" y2="{ly - 1:.1f}" stroke="#111111" stroke-width="1.5"/>')
        parts.append(f'<polygon points="{lx + 20:.1f},{ly - 1:.1f} {lx + 14:.1f},{ly - 3.8:.1f} {lx + 14:.1f},{ly + 1.8:.1f}" fill="#111111"/>')
        parts.append(f'<text x="{lx + 25:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#111111">Arc</text>')
        lx += 52.0
        parts.append(f'<line x1="{lx:.1f}" y1="{ly - 1:.1f}" x2="{lx + 16:.1f}" y2="{ly - 1:.1f}" stroke="#334155" stroke-width="1.5" stroke-dasharray="3.5,2.5"/>')
        parts.append(f'<polygon points="{lx + 20:.1f},{ly - 1:.1f} {lx + 14:.1f},{ly - 3.8:.1f} {lx + 14:.1f},{ly + 1.8:.1f}" fill="#334155"/>')
        parts.append(f'<text x="{lx + 25:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#334155">Loop Arc</text>')

    parts.append(f'<g transform="translate(0, {header_h:.1f})">')

    if layout.isolated_banner_y is not None:
        by = layout.isolated_banner_y
        parts.append(
            f'<line x1="36" y1="{by:.1f}" x2="{total_w - 36:.1f}" y2="{by:.1f}" '
            f'stroke="#FCA5A5" stroke-width="1.2" stroke-dasharray="5,4"/>'
        )
        parts.append(
            f'<text x="40" y="{by - 8:.1f}" font-size="11" font-weight="600" fill="#B91C1C">'
            f"Elemen Terisolasi (0 arc masuk &amp; 0 arc keluar — penyebab struktur Not Sound):</text>"
        )

    # 1. Crisp Straight-Line / Orthogonal Arcs underneath nodes
    for e in layout.edges:
        stroke = "#334155" if e.is_back_edge else "#111111"
        dash = ' stroke-dasharray="5,3.5"' if e.is_back_edge else ""
        path_d = _edge_svg_path(e)
        parts.append(
            f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round"{dash}/>'
        )
        if e.arrow_pts:
            pts_str = " ".join(f"{px:.2f},{py:.2f}" for px, py in e.arrow_pts)
            parts.append(f'<polygon points="{pts_str}" fill="{stroke}"/>')
        if e.weight > 1:
            parts.append(
                f'<rect x="{e.label_pos[0] - 9:.1f}" y="{e.label_pos[1] - 10:.1f}" width="18" height="14" '
                f'fill="#FFFFFF" stroke="#000000" stroke-width="0.9"/>'
            )
            parts.append(
                f'<text x="{e.label_pos[0]:.1f}" y="{e.label_pos[1] + 0.5:.1f}" font-size="10" '
                f'font-weight="700" text-anchor="middle" fill="#000000">{e.weight}</text>'
            )

    # 2. Classic Textbook B&W Petri Net Nodes
    for n in layout.nodes:
        if n.kind == "place":
            r = n.width / 2.0
            sw = "2.5" if (n.initial_tokens > 0 or n.final_tokens > 0) else "2.2"
            parts.append(
                f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r:.1f}" '
                f'fill="#FFFFFF" stroke="#000000" stroke-width="{sw}"/>'
            )

            if n.final_tokens > 0:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r - 5.2:.1f}" '
                    f'fill="none" stroke="#000000" stroke-width="1.5"/>'
                )

            if n.initial_tokens == 1:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="6.0" fill="#000000"/>'
                )
            elif n.initial_tokens > 1:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + 4.5:.1f}" font-size="12.5" font-weight="700" '
                    f'text-anchor="middle" fill="#000000">{n.initial_tokens}</text>'
                )

            if n.initial_tokens > 0 or n.final_tokens > 0:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + r + 15.0:.1f}" font-size="12" '
                    f'font-weight="700" text-anchor="middle" fill="#000000">'
                    f"{html.escape(n.display_label)}</text>"
                )
                if n.sub_label:
                    parts.append(
                        f'<text class="mono" x="{n.x:.1f}" y="{n.y + r + 26.5:.1f}" font-size="9" '
                        f'font-weight="600" text-anchor="middle" fill="#4B5563">'
                        f"({html.escape(n.sub_label)})</text>"
                    )
            else:
                fs = "9.5" if len(n.display_label) >= 4 else "10.5"
                parts.append(
                    f'<text class="mono" x="{n.x:.1f}" y="{n.y + 3.8:.1f}" font-size="{fs}" '
                    f'font-weight="600" text-anchor="middle" fill="#1F2937">'
                    f"{html.escape(n.display_label)}</text>"
                )

        elif n.kind == "silent":
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'fill="#000000" stroke="#000000" stroke-width="1.2"/>'
            )
            parts.append(
                f'<text x="{n.x:.1f}" y="{n.y + 4.5:.1f}" font-size="12.5" font-weight="700" '
                f'text-anchor="middle" fill="#FFFFFF">τ</text>'
            )

        else:
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            fill, stroke, txt_col, sub_col = _disco_transition_colors(n.heat_ratio, n.is_isolated)
            dash_attr = ' stroke-dasharray="5,3"' if n.is_isolated else ""
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="2.5"{dash_attr}/>'
            )
            disp_txt = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
            if n.sub_label:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y - 2.0:.1f}" font-size="12" font-weight="700" '
                    f'text-anchor="middle" fill="{txt_col}">{html.escape(disp_txt)}</text>'
                )
                sub_txt = f"{n.sub_label} · Terisolasi" if n.is_isolated else n.sub_label
                parts.append(
                    f'<text class="mono" x="{n.x:.1f}" y="{n.y + 13.5:.1f}" font-size="9.5" font-weight="600" '
                    f'text-anchor="middle" fill="{sub_col}">{html.escape(sub_txt)}</text>'
                )
            else:
                fs = "16" if len(disp_txt) <= 3 else "12.5"
                dy = 6.0 if len(disp_txt) <= 3 else 4.5
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + dy:.1f}" font-size="{fs}" font-weight="700" '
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
