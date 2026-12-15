"""F10: Standard Petri Net Layout (True-DAG Sugiyama + Dummy Routing + PAV Alignment), SVG & PNG Exporter."""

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
    """Routed piecewise cubic Bezier arc between a place and a transition."""

    source_id: str
    target_id: str
    weight: int
    is_back_edge: bool
    p0: Point2D
    c1: Point2D
    c2: Point2D
    p3: Point2D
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
        return "start"
    if low in ("end", "sink", "sink0", "p_end"):
        return "end"
    if len(raw_name) <= 6 and "{" not in raw_name and "(" not in raw_name:
        return raw_name
    if is_im and not is_fm:
        return f"start{idx}" if idx > 1 else "start"
    if is_fm and not is_im:
        return f"end{idx}" if idx > 1 else "end"
    return f"p{idx}"


def _disco_transition_colors(heat: float, is_isolated: bool) -> tuple[str, str, str, str]:
    """Return (fill_hex, stroke_hex, text_hex, accent_hex) for standard Petri net transitions.

    Uses crisp high-contrast dark text on clean white/soft-tinted standard Petri net boxes
    with a frequency accent stripe so the diagram stays unmistakably a standard Petri net.
    """
    if is_isolated:
        return ("#FEF2F2", "#DC2626", "#991B1B", "#DC2626")
    h = max(0.0, min(1.0, heat))
    if h >= 0.72:
        return ("#EFF6FF", "#1E3A8A", "#0F172A", "#1D4ED8")
    if h >= 0.42:
        return ("#F5F9FF", "#1E40AF", "#0F172A", "#2563EB")
    if h >= 0.18:
        return ("#FAFCFF", "#334155", "#0F172A", "#3B82F6")
    return ("#FFFFFF", "#334155", "#0F172A", "#93C5FD")


def _compute_arrowhead(
    tip: Point2D, ctrl: Point2D, length: float = 8.5, half_w: float = 3.8
) -> list[Point2D]:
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


def _cubic_point(seg: CubicSegment, t: float) -> Point2D:
    p0, c1, c2, p3 = seg
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * p3[1]
    return (x, y)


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
    """Build a true DAG with zero false back-edges and textbook redo-loop orientation.

    Returns:
        (dag_out, dag_in, reversed_original_edges, redo_loop_trans_ids)
    """
    conn_set = set(connected_ids)
    reversed_edges: set[tuple[str, str]] = set()
    redo_loop_trans: set[str] = set()

    # Pure Initial Marking places must always remain at Layer 0
    pure_im = {
        nid
        for nid in connected_ids
        if node_specs[nid]["initial_tokens"] > 0 and node_specs[nid]["final_tokens"] == 0
    }
    for u, v, _w in arc_list:
        if u in conn_set and v in pure_im:
            reversed_edges.add((u, v))

    # Build working adjacency excluding already-reversed IM edges and self-loops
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

        # Entry nodes of this SCC: nodes with incoming edges from outside the SCC or IM places
        entries = [
            n
            for n in comp
            if (n in pure_im)
            or any(p not in comp_set for p in work_in[n])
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

        # Weighted shortest forward distance from entries (visible transitions cost 1, silent cost 3)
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

        # Step A: Recognize textbook 1-in/1-out silent redo-loop transitions (p_from -> tau -> p_to)
        # Reversing BOTH (p_from, tau) and (tau, p_to) places tau neatly underneath the looped body
        # between p_to (left) and p_from (right), while rendering the real arcs right-to-left!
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
                # Verify forward path p_to -> ... -> p_from exists without using t
                if _is_reachable(p_to, p_from, comp_set, work_out, test_blocked):
                    reversed_edges.add((p_from, t))
                    reversed_edges.add((t, p_to))
                    blocked_for_check.add((p_from, t))
                    blocked_for_check.add((t, p_to))
                    redo_loop_trans.add(t)

        # Step B: Standard iterative DFS to break any remaining cycles cleanly
        # Prefer traversing visible transitions before silent transitions so main flows stay forward.
        state: dict[str, int] = {}  # 0/unseen, 1=visiting (on stack), 2=done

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

    # Build final DAG adjacency (reversed edges are flipped v -> u for layout)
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

    # Safety check: guarantee 100% acyclicity even on adversarial reversed edges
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
        # Drop one remaining cyclic DAG edge if any existed (e.g. bidirectional pair)
        stuck = [n for n in connected_ids if in_deg[n] > 0]
        broken = False
        for u in stuck:
            for v in list(dag_out[u]):
                if in_deg[v] > 0:
                    dag_out[u].remove(v)
                    dag_in[v].remove(u)
                    if (v, u) in reversed_edges:
                        pass
                    else:
                        reversed_edges.add((u, v))
                    broken = True
                    break
            if broken:
                break
        if not broken:
            break

    return dag_out, dag_in, reversed_edges, redo_loop_trans


def _assign_bipartite_layers(
    connected_ids: list[str],
    node_specs: dict[str, dict[str, Any]],
    dag_out: dict[str, list[str]],
    dag_in: dict[str, list[str]],
    redo_loop_trans: set[str],
) -> tuple[dict[str, int], int]:
    """Assign strictly bipartite (Place=even, Transition=odd) minimum-span layers."""
    if not connected_ids:
        return {}, 0

    # Check strict bipartiteness of DAG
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

    # Topological order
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

    # Initial longest-path assignment respecting IM=0 and bipartite parity
    layer: dict[str, int] = {}
    for n in topo:
        if n in im_ids:
            layer[n] = 0
        elif not dag_in[n]:
            if is_bipartite:
                if node_specs[n]["kind"] == "place":
                    layer[n] = 2 if im_ids else 0
                else:
                    layer[n] = 1
            else:
                layer[n] = 1 if im_ids else 0
        else:
            cand = max(layer[p] + 1 for p in dag_in[n])
            if is_bipartite and (cand % 2 != _parity(n)):
                cand += 1
            layer[n] = cand

    # Pin pure Final Marking sinks strictly to the rightmost layer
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

    # Parity-preserving minimum-span relaxation (pulls dangling sources right & centers skips/loops)
    step = 2 if is_bipartite else 1

    def _snap_parity(val: int, p: int, lo: int, hi: int) -> int:
        v = max(lo, min(hi, val))
        if is_bipartite and (v % 2 != p):
            if v + 1 <= hi:
                v += 1
            elif v - 1 >= lo:
                v -= 1
        return v

    # Identify 1-in/1-out silent transitions (skips & redo loops) to center symmetrically
    centered_silents = {
        n
        for n in connected_ids
        if node_specs[n]["kind"] == "silent"
        and len(dag_in[n]) == 1
        and len(dag_out[n]) == 1
        and (n in redo_loop_trans or True)
    }

    for _pass in range(12):
        changed = False
        # Reverse topological pass: pull nodes with stronger outgoing weight closer to children
        # (e.g. Release C/D/E pulled right next to p5; Admission NC/LacticAcid right next to end)
        for n in reversed(topo):
            if n in im_ids or n in fm_sink_ids:
                continue
            p_n = _parity(n)
            min_lo = (2 if (im_ids and p_n == 0) else (1 if (im_ids and p_n == 1) else p_n)) if is_bipartite else (1 if im_ids else 0)
            lo = max((layer[u] + 1 for u in dag_in[n]), default=min_lo)
            if is_bipartite and (lo % 2 != p_n):
                lo += 1
            hi = min((layer[v] - 1 for v in dag_out[n]), default=max_layer - (1 if fm_sink_ids else 0))
            if is_bipartite and (hi % 2 != p_n):
                hi -= 1
            if lo > hi:
                continue

            if n in centered_silents:
                pred_l = layer[dag_in[n][0]]
                succ_l = layer[dag_out[n][0]]
                target = _snap_parity((pred_l + succ_l) // 2, p_n, lo, hi)
            elif not dag_in[n] and dag_out[n]:
                # Source transition/place without IM edge: pull tight to its children!
                target = hi
            elif dag_in[n] and not dag_out[n]:
                # Dead-end transition/place: keep tight to its parents!
                target = lo
            else:
                w_in = sum(2 if node_specs[u]["kind"] == "transition" else 1 for u in dag_in[n])
                w_out = sum(2 if node_specs[v]["kind"] == "transition" else 1 for v in dag_out[n])
                if w_out > w_in:
                    target = hi
                elif w_in > w_out:
                    target = lo
                else:
                    # Prefer keeping node tight to its tightest neighbor (reduces long jumps)
                    span_lo = layer[n] - lo
                    span_hi = hi - layer[n]
                    target = hi if (len(dag_out[n]) >= len(dag_in[n]) and span_hi <= span_lo) else lo
                    target = _snap_parity(target, p_n, lo, hi)

            if target != layer[n]:
                layer[n] = target
                changed = True

        if not changed:
            break

    # Compact completely unused layer columns while preserving relative order
    used_layers = sorted(set(layer.values()))
    remap = {old_l: new_l for new_l, old_l in enumerate(used_layers)}
    for n in connected_ids:
        layer[n] = remap[layer[n]]
    return layer, max(remap.values(), default=0)


def _count_layer_pair_crossings(
    left_order: list[str],
    right_order: list[str],
    exp_out: dict[str, list[str]],
) -> int:
    """Exact edge crossing count between two adjacent layers using Fenwick/inversion count."""
    right_pos = {n: i for i, n in enumerate(right_order)}
    pairs: list[tuple[int, int]] = []
    for li, u in enumerate(left_order):
        targets = sorted(right_pos[v] for v in exp_out.get(u, []) if v in right_pos)
        for ri in targets:
            pairs.append((li, ri))
    # Count inversions in ri sequence (since li is non-decreasing and ties have ascending ri)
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
    """Return (crossings_if_a_before_b, crossings_if_b_before_a) for adjacent nodes a, b."""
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
    skip_trans: set[str],
) -> list[list[str]]:
    """Run multi-seed barycenter + exact adjacent-transposition crossing minimization."""
    num_layers = len(layers_init)
    if num_layers <= 1:
        return [list(col) for col in layers_init]

    # Precompute downstream merge signature for smart parallel-branch clustering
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
        # Nearest high-indegree join/merge node downstream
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
        # Skip transitions neatly on TOP (-1), main activities in MIDDLE (0), redo loops on BOTTOM (+1)
        if n in skip_trans:
            return -1
        if n in redo_loop_trans:
            return 1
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
                nbrs.sort(key=lambda v: (_merge_sig(v)[0], _merge_sig(v)[1], _role_bias(v), v))
            else:
                nbrs.sort(key=lambda v: (_role_bias(v), node_layer.get(v, 0), v))
            for v in nbrs:
                _visit(v)

        layer_seq = range(num_layers - 1, -1, -1) if reverse else range(num_layers)
        for l_idx in layer_seq:
            seeds = sorted(
                layers_init[l_idx],
                key=lambda n: (_role_bias(n), _merge_sig(n)[0], _merge_sig(n)[1], n),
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
                # Forward sweep
                for l_idx in range(1, num_layers):
                    prev_pos = {n: i for i, n in enumerate(work[l_idx - 1])}
                    cur_pos = {n: i for i, n in enumerate(work[l_idx])}

                    def _key_fwd(n: str, _pp=prev_pos, _cp=cur_pos) -> tuple[float, int, int]:
                        nbrs = [_pp[p] for p in exp_in.get(n, []) if p in _pp]
                        bary = sum(nbrs) / len(nbrs) if nbrs else float(_cp[n])
                        return (bary, _role_bias(n), _cp[n])

                    work[l_idx].sort(key=_key_fwd)
            else:
                # Backward sweep
                for l_idx in range(num_layers - 2, -1, -1):
                    next_pos = {n: i for i, n in enumerate(work[l_idx + 1])}
                    cur_pos = {n: i for i, n in enumerate(work[l_idx])}

                    def _key_bwd(n: str, _np=next_pos, _cp=cur_pos) -> tuple[float, int, int]:
                        nbrs = [_np[c] for c in exp_out.get(n, []) if c in _np]
                        bary = sum(nbrs) / len(nbrs) if nbrs else float(_cp[n])
                        return (bary, _role_bias(n), _cp[n])

                    work[l_idx].sort(key=_key_bwd)

            # Local adjacent-pair transposition pass (strictly reduces crossings)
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
                        if c_ba < c_ab or (c_ba == c_ab and _role_bias(b) < _role_bias(a) and prev_pos and next_pos):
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

    # Shift to standard isotonic regression via cumulative offsets s_i
    offsets = [0.0] * n
    for i in range(1, n):
        offsets[i] = offsets[i - 1] + min_seps[i - 1]

    shifted = [targets[i] - offsets[i] for i in range(n)]

    # Stack of blocks: [start_idx, end_idx, sum_w, sum_wz]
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


def _compute_vertical_coords(
    exp_layers: list[list[str]],
    exp_out: dict[str, list[str]],
    exp_in: dict[str, list[str]],
    item_heights: dict[str, float],
    is_dummy: dict[str, bool],
) -> dict[str, float]:
    """Assign non-overlapping vertical Y coordinates aligning horizontal paths via PAV relaxation."""
    num_layers = len(exp_layers)
    y_pos: dict[str, float] = {}

    def _sep(a: str, b: str) -> float:
        da = is_dummy.get(a, False)
        db = is_dummy.get(b, False)
        if da and db:
            gap = 15.0
        elif da or db:
            gap = 20.0
        else:
            gap = 28.0
        return item_heights[a] / 2.0 + item_heights[b] / 2.0 + gap

    # Initial centered packing per column
    for col in exp_layers:
        if not col:
            continue
        seps = [_sep(col[i], col[i + 1]) for i in range(len(col) - 1)]
        total_h = sum(seps)
        cur = -total_h / 2.0
        y_pos[col[0]] = cur
        for i, sep in enumerate(seps):
            cur += sep
            y_pos[col[i + 1]] = cur

    # Alternating PAV sweeps pull connected nodes & dummy rails into straight horizontal lines
    for sweep in range(18):
        if sweep % 2 == 0:
            l_range = range(1, num_layers)
            nbr_map = exp_in
        else:
            l_range = range(num_layers - 2, -1, -1)
            nbr_map = exp_out

        for l_idx in l_range:
            col = exp_layers[l_idx]
            if not col:
                continue
            targets: list[float] = []
            weights: list[float] = []
            for n in col:
                nbrs = [p for p in nbr_map.get(n, []) if p in y_pos]
                if nbrs:
                    # Dummy tracks & 1-to-1 links get higher alignment weight for razor-straight rails
                    t_sum = 0.0
                    w_sum = 0.0
                    for p in nbrs:
                        if is_dummy.get(n, False) and is_dummy.get(p, False):
                            ew = 6.0
                        elif len(nbrs) == 1:
                            ew = 3.0
                        else:
                            ew = 1.0
                        t_sum += ew * y_pos[p]
                        w_sum += ew
                    # Blend gently with current position on early sweeps to keep stability
                    targ = t_sum / w_sum
                    targets.append(targ)
                    weights.append(min(8.0, w_sum))
                else:
                    targets.append(y_pos[n])
                    weights.append(0.4)

            seps = [_sep(col[i], col[i + 1]) for i in range(len(col) - 1)]
            placed = _pav_place_column(targets, weights, seps)
            for n, ny in zip(col, placed):
                y_pos[n] = ny

    # Final centering pass using BOTH left and right neighbors simultaneously
    for _ in range(4):
        for l_idx in range(num_layers):
            col = exp_layers[l_idx]
            if not col:
                continue
            targets = []
            weights = []
            for n in col:
                nbrs = [p for p in (exp_in.get(n, []) + exp_out.get(n, [])) if p in y_pos]
                if nbrs:
                    t_sum = 0.0
                    w_sum = 0.0
                    for p in nbrs:
                        ew = 5.0 if (is_dummy.get(n, False) and is_dummy.get(p, False)) else 1.5
                        t_sum += ew * y_pos[p]
                        w_sum += ew
                    targets.append(t_sum / w_sum)
                    weights.append(w_sum)
                else:
                    targets.append(y_pos[n])
                    weights.append(0.5)
            seps = [_sep(col[i], col[i + 1]) for i in range(len(col) - 1)]
            placed = _pav_place_column(targets, weights, seps)
            for n, ny in zip(col, placed):
                y_pos[n] = ny

    return y_pos


def _port_on_side(
    node: PetriNodeLayout,
    side: str,  # "right" | "left" | "bottom" | "top"
    slot_idx: int,
    slot_count: int,
) -> Point2D:
    """Compute cleanly distributed anchor port along a circle or rectangle side."""
    frac = 0.0 if slot_count <= 1 else ((slot_idx / (slot_count - 1)) * 2.0 - 1.0)
    if node.kind == "place":
        r = node.width / 2.0
        max_deg = 74.0 if slot_count >= 6 else 56.0
        max_angle = math.radians(min(max_deg, 13.5 * max(1, slot_count - 1)))
        ang = frac * max_angle
        if side == "right":
            return (node.x + r * math.cos(ang), node.y + r * math.sin(ang))
        if side == "left":
            return (node.x - r * math.cos(ang), node.y + r * math.sin(ang))
        if side == "bottom":
            return (node.x + r * math.sin(ang), node.y + r * math.cos(ang))
        return (node.x + r * math.sin(ang), node.y - r * math.cos(ang))

    hw = node.width / 2.0
    hh = node.height / 2.0
    max_span = min(hh * 0.68, 6.0 * max(1, slot_count - 1))
    dy = frac * max_span
    if side == "right":
        return (node.x + hw, node.y + dy)
    if side == "left":
        return (node.x - hw, node.y + dy)
    max_x = min(hw * 0.55, 10.0 * max(1, slot_count - 1))
    dx = frac * max_x
    if side == "bottom":
        return (node.x + dx, node.y + hh)
    return (node.x + dx, node.y - hh)


def _describe_silent_role(
    nid: str,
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
    """Compute standard, collision-free Sugiyama left-to-right Petri net layout."""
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
        diameter = 42.0 if (init_tok > 0 or fin_tok > 0) else 40.0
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
            w = max(124.0, min(226.0, len(disp) * 7.5 + 38.0))
            h = 46.0 if freq_val is not None else 36.0
            kind = "transition"
            freq_txt = f"{freq_val:,}".replace(",", ".") + "x" if freq_val is not None else ""
            role_sum = f"Transition Aktivitas ({freq_txt})" if freq_txt else "Transition Aktivitas"
        else:
            disp = "τ"
            freq_val = None
            heat = 0.0
            freq_txt = ""
            w = 22.0
            h = 34.0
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

    # Identify skip transitions (1-in/1-out non-redo silent transitions)
    skip_trans = {
        nid
        for nid in connected_ids
        if node_specs[nid]["kind"] == "silent"
        and nid not in redo_loop_trans
        and len(adj_in[nid]) == 1
        and len(adj_out[nid]) == 1
    }

    # Phase 2: Strictly bipartite minimum-span layer assignment
    layer_map, max_layer = _assign_bipartite_layers(
        connected_ids, node_specs, dag_out, dag_in, redo_loop_trans
    )

    # Phase 3: Expand long edges with dummy routing nodes (prevents ANY edge-node collision)
    num_layers = (max_layer + 1) if connected_ids else 0
    exp_layers: list[list[str]] = [[] for _ in range(num_layers)]
    exp_out: dict[str, list[str]] = {}
    exp_in: dict[str, list[str]] = {}
    is_dummy: dict[str, bool] = {}
    item_heights: dict[str, float] = {}
    item_widths: dict[str, float] = {}

    for nid in connected_ids:
        exp_layers[layer_map[nid]].append(nid)
        exp_out[nid] = []
        exp_in[nid] = []
        is_dummy[nid] = False
        sp = node_specs[nid]
        # Start/End places carry a pill label underneath; internal places carry ID inside circle!
        extra_h = 20.0 if (sp["kind"] == "place" and (sp["initial_tokens"] > 0 or sp["final_tokens"] > 0)) else 0.0
        item_heights[nid] = sp["height"] + extra_h
        item_widths[nid] = sp["width"]

    # Map each real arc index -> ordered chain of nodes in DAG direction [du, d1, d2, ..., dv]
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
            # Guard in case a cyclic residual edge was flipped
            du, dv = dv, du
            lu, lv = lv, lu
            is_rev = True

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
                item_heights[did] = 6.0
                item_widths[did] = 4.0
                chain.append(did)
            chain.append(dv)

        arc_chains[e_idx] = chain
        for a, b in zip(chain, chain[1:]):
            exp_out[a].append(b)
            exp_in[b].append(a)

    # Phase 4: Crossing minimization (including dummy routing tracks!)
    ordered_layers = _minimize_crossings(
        exp_layers, exp_out, exp_in, node_specs, redo_loop_trans, skip_trans
    )

    # Phase 5: Compute horizontal X columns and PAV-aligned vertical Y coordinates
    margin_x = 60.0
    margin_top = 52.0
    margin_bottom = 54.0
    col_gap = 46.0 if len(ordered_layers) >= 10 else 58.0

    col_widths: list[float] = []
    for col in ordered_layers:
        real_w = [item_widths[n] for n in col if not is_dummy.get(n, False)]
        col_widths.append(max(real_w) if real_w else 24.0)

    col_x: list[float] = []
    cursor_x = margin_x
    for w in col_widths:
        col_x.append(cursor_x + w / 2.0)
        cursor_x += w + col_gap

    main_graph_w = max((cursor_x - col_gap + margin_x) if col_widths else 560.0, 560.0)

    y_raw = _compute_vertical_coords(ordered_layers, exp_out, exp_in, item_heights, is_dummy)

    # Normalize Y so the topmost edge of any node/dummy sits at margin_top
    if y_raw:
        min_top = min(y_raw[n] - item_heights[n] / 2.0 for n in y_raw)
        y_shift = margin_top - min_top
        y_pos = {n: y + y_shift for n, y in y_raw.items()}
        max_bot = max(y_pos[n] + item_heights[n] / 2.0 for n in y_pos)
    else:
        y_pos = {}
        max_bot = margin_top + 140.0

    # Map every node & dummy to its exact (x, y)
    coord_xy: dict[str, Point2D] = {}
    for l_idx, col in enumerate(ordered_layers):
        cx = col_x[l_idx]
        for n in col:
            coord_xy[n] = (cx, y_pos[n])

    # Build rich descriptive tooltips (listing exact connected predecessors & successors)
    def _short_ref(nid: str) -> str:
        sp = node_specs[nid]
        if sp["kind"] == "silent":
            return f"τ ({sp['name']})"
        return sp["display_label"]

    positioned_nodes: dict[str, PetriNodeLayout] = {}
    for nid in connected_ids:
        sp = node_specs[nid]
        nx, ny = coord_xy[nid]
        # Shift center slightly up if start/end place reserves 20px underneath for pill label
        if sp["kind"] == "place" and (sp["initial_tokens"] > 0 or sp["final_tokens"] > 0):
            ny -= 8.0
            coord_xy[nid] = (nx, ny)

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
                nid,
                len(adj_in[nid]),
                len(adj_out[nid]),
                nid in redo_loop_trans,
                nid in skip_trans,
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

    # Layout isolated nodes in a clean bottom strip (fully inside diagram bounds!)
    isolated_banner_y: float | None = None
    total_height = max_bot + margin_bottom

    if isolated_ids:
        isolated_banner_y = max_bot + 34.0
        iso_y = isolated_banner_y + 44.0
        iso_x = margin_x
        row_max_h = 46.0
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
                width=iso_w,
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
        total_height = iso_y + 52.0
        main_graph_w = max(main_graph_w, iso_x + margin_x)

    # Phase 6: Distributed port assignment & smooth multi-segment spline routing
    # Group edge endpoints by (node_id, side) so multi-arc nodes spread ports cleanly by neighbor Y
    port_groups: dict[tuple[str, str], list[tuple[float, int, bool]]] = {}
    edge_sides: dict[int, tuple[str, str, bool]] = {}  # e_idx -> (src_side, dst_side, is_back)

    for e_idx, (u, v, _w) in enumerate(arc_list):
        if u not in positioned_nodes or v not in positioned_nodes:
            continue
        if u == v:
            edge_sides[e_idx] = ("top", "top", True)
            continue
        nu = positioned_nodes[u]
        nv = positioned_nodes[v]
        is_back = (u, v) in reversed_edges or (nu.x > nv.x + 1.0)
        chain = arc_chains.get(e_idx, [u, v])
        # Actual travel sequence in true Petri net direction u -> v:
        travel = list(reversed(chain)) if (chain[0] != u) else list(chain)
        next_pt_y = coord_xy[travel[1]][1]
        prev_pt_y = coord_xy[travel[-2]][1]

        if not is_back:
            s_side, t_side = "right", "left"
        else:
            s_side, t_side = "left", "right"

        edge_sides[e_idx] = (s_side, t_side, is_back)
        port_groups.setdefault((u, s_side), []).append((next_pt_y, e_idx, True))
        port_groups.setdefault((v, t_side), []).append((prev_pt_y, e_idx, False))

    # Assign exact anchor coordinates sorted by partner Y so ports never cross at the node boundary!
    src_port: dict[int, Point2D] = {}
    dst_port: dict[int, Point2D] = {}
    for (nid, side), entries in port_groups.items():
        entries.sort(key=lambda item: (item[0], item[1]))
        node = positioned_nodes[nid]
        cnt = len(entries)
        for slot_i, (_py, e_idx, is_src) in enumerate(entries):
            pt = _port_on_side(node, side, slot_i, cnt)
            if is_src:
                src_port[e_idx] = pt
            else:
                dst_port[e_idx] = pt

    edges: list[PetriEdgeLayout] = []
    pair_set = {(u, v) for u, v, _ in arc_list}

    for e_idx, (u, v, w) in enumerate(arc_list):
        nu = positioned_nodes.get(u)
        nv = positioned_nodes.get(v)
        if nu is None or nv is None:
            continue

        src_desc = nu.display_label if nu.kind != "silent" else f"τ ({nu.role_summary})"
        dst_desc = nv.display_label if nv.kind != "silent" else f"τ ({nv.role_summary})"

        if u == v:
            # Clean self-loop above the node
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
                    segments=segs,
                    arrow_pts=arrow_pts,
                    label_pos=(mid_pt[0], mid_pt[1] - 6.0),
                    tooltip=f"[LOOP ARC] {src_desc} → {dst_desc} (bobot={w})",
                )
            )
            continue

        s_side, t_side, is_back = edge_sides[e_idx]
        chain = arc_chains.get(e_idx, [u, v])
        travel = list(reversed(chain)) if (chain[0] != u) else list(chain)

        waypoints: list[Point2D] = [src_port[e_idx]]
        for mid_id in travel[1:-1]:
            waypoints.append(coord_xy[mid_id])
        waypoints.append(dst_port[e_idx])

        # Gentle vertical bow only when direct bidirectional pair (u, v) and (v, u) share 2 waypoints
        bidirectional = (v, u) in pair_set and len(waypoints) == 2
        segs = []
        for i in range(len(waypoints) - 1):
            a = waypoints[i]
            b = waypoints[i + 1]
            dx = b[0] - a[0]
            handle = max(18.0, abs(dx) * 0.46)
            sign = 1.0 if dx >= 0 else -1.0
            bow = 0.0
            if bidirectional:
                bow = -18.0 if not is_back else 18.0
            c1 = (a[0] + sign * handle, a[1] + bow)
            c2 = (b[0] - sign * handle, b[1] + bow)
            segs.append((a, c1, c2, b))

        last_seg = segs[-1]
        near_pt = _cubic_point(last_seg, 0.86)
        arrow_pts = _compute_arrowhead(last_seg[3], near_pt)
        mid_seg = segs[len(segs) // 2]
        mid_pt = _cubic_point(mid_seg, 0.5)

        arc_kind = "LOOP / BACK-ARC" if is_back else "ARC"
        edges.append(
            PetriEdgeLayout(
                source_id=u,
                target_id=v,
                weight=w,
                is_back_edge=is_back,
                p0=segs[0][0],
                c1=segs[0][1],
                c2=last_seg[2],
                p3=last_seg[3],
                segments=segs,
                arrow_pts=arrow_pts,
                label_pos=(mid_pt[0], mid_pt[1] - 7.0),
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
    segs = e.segments if e.segments else [(e.p0, e.c1, e.c2, e.p3)]
    first = segs[0][0]
    chunks = [f"M {first[0]:.2f} {first[1]:.2f}"]
    for _a, c1, c2, b in segs:
        chunks.append(f"C {c1[0]:.2f} {c1[1]:.2f}, {c2[0]:.2f} {c2[1]:.2f}, {b[0]:.2f} {b[1]:.2f}")
    return " ".join(chunks)


def render_petri_svg(layout: PetriGraphLayout, include_header: bool = True) -> str:
    """Render a PetriGraphLayout into a standalone, textbook-grade vector SVG with embedded legend."""
    header_h = 84.0 if (include_header and (layout.title or layout.subtitle)) else 0.0
    total_w = max(layout.width, 760.0)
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
                f'<text x="28" y="26" font-size="14.5" font-weight="700" fill="#0F172A">'
                f"{html.escape(layout.title)}</text>"
            )
        if layout.subtitle:
            parts.append(
                f'<text x="28" y="44" font-size="11" fill="#475569">'
                f"{html.escape(layout.subtitle)}</text>"
            )

        # Embedded Standard Petri Net Legend Strip
        ly = 66.0
        parts.append(
            f'<rect x="24" y="52" width="{total_w - 48:.1f}" height="26" rx="4" '
            f'fill="#F8FAFC" stroke="#E2E8F0" stroke-width="1"/>'
        )
        lx = 38.0
        # 1. Place
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#FFFFFF" stroke="#334155" stroke-width="1.5"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#334155">Place (State)</text>')
        lx += 100.0
        # 2. Initial Marking
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#ECFDF5" stroke="#15803D" stroke-width="1.8"/>')
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="2.7" fill="#15803D"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#15803D" font-weight="600">Initial Marking</text>')
        lx += 116.0
        # 3. Final Marking
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="6.5" fill="#FFF7ED" stroke="#C2410C" stroke-width="1.8"/>')
        parts.append(f'<circle cx="{lx + 7:.1f}" cy="{ly - 1:.1f}" r="3.8" fill="none" stroke="#C2410C" stroke-width="1.1"/>')
        parts.append(f'<text x="{lx + 19:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#C2410C" font-weight="600">Final Marking</text>')
        lx += 110.0
        # 4. Transition (Activity)
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 7.5:.1f}" width="16" height="13" rx="1.5" fill="#FFFFFF" stroke="#1E3A8A" stroke-width="1.5"/>')
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 7.5:.1f}" width="3.5" height="13" rx="1" fill="#2563EB"/>')
        parts.append(f'<text x="{lx + 22:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#0F172A">Transition (Aktivitas)</text>')
        lx += 140.0
        # 5. Silent Transition
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 7.5:.1f}" width="10" height="13" rx="1.5" fill="#1E293B" stroke="#0F172A" stroke-width="1"/>')
        parts.append(f'<text x="{lx + 5:.1f}" y="{ly + 2.5:.1f}" font-size="9" font-weight="700" text-anchor="middle" fill="#FFFFFF">τ</text>')
        parts.append(f'<text x="{lx + 16:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#334155">Silent τ</text>')
        lx += 70.0
        # 6. Normal Arc
        parts.append(f'<line x1="{lx:.1f}" y1="{ly - 1:.1f}" x2="{lx + 16:.1f}" y2="{ly - 1:.1f}" stroke="#475569" stroke-width="1.6"/>')
        parts.append(f'<polygon points="{lx + 20:.1f},{ly - 1:.1f} {lx + 14:.1f},{ly - 4:.1f} {lx + 14:.1f},{ly + 2:.1f}" fill="#475569"/>')
        parts.append(f'<text x="{lx + 26:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#475569">Arc</text>')
        lx += 54.0
        # 7. Loop Arc
        parts.append(f'<line x1="{lx:.1f}" y1="{ly - 1:.1f}" x2="{lx + 16:.1f}" y2="{ly - 1:.1f}" stroke="#2563EB" stroke-width="1.6" stroke-dasharray="3.5,2.5"/>')
        parts.append(f'<polygon points="{lx + 20:.1f},{ly - 1:.1f} {lx + 14:.1f},{ly - 4:.1f} {lx + 14:.1f},{ly + 2:.1f}" fill="#2563EB"/>')
        parts.append(f'<text x="{lx + 26:.1f}" y="{ly + 2.5:.1f}" font-size="10.5" fill="#2563EB">Loop Arc</text>')

    parts.append(f'<g transform="translate(0, {header_h:.1f})">')

    # Isolated elements divider if present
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

    # 1. Edges underneath nodes
    for e in layout.edges:
        stroke = "#2563EB" if e.is_back_edge else "#475569"
        dash = ' stroke-dasharray="5,3.5"' if e.is_back_edge else ""
        path_d = _edge_svg_path(e)
        parts.append(
            f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="1.5" '
            f'stroke-linecap="round"{dash}/>'
        )
        if e.arrow_pts:
            pts_str = " ".join(f"{px:.2f},{py:.2f}" for px, py in e.arrow_pts)
            parts.append(f'<polygon points="{pts_str}" fill="{stroke}"/>')
        if e.weight > 1:
            parts.append(
                f'<rect x="{e.label_pos[0] - 9:.1f}" y="{e.label_pos[1] - 10:.1f}" width="18" height="14" '
                f'rx="3" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="0.8"/>'
            )
            parts.append(
                f'<text x="{e.label_pos[0]:.1f}" y="{e.label_pos[1] + 0.5:.1f}" font-size="10" '
                f'font-weight="700" text-anchor="middle" fill="#0F172A">{e.weight}</text>'
            )

    # 2. Nodes (Standard Petri Net notation)
    for n in layout.nodes:
        if n.kind == "place":
            r = n.width / 2.0
            if n.initial_tokens > 0:
                fill = "#ECFDF5"
                stroke = "#15803D"
                sw = "2.3"
            elif n.final_tokens > 0:
                fill = "#FFF7ED"
                stroke = "#C2410C"
                sw = "2.3"
            else:
                fill = "#FFFFFF"
                stroke = "#334155"
                sw = "1.8"

            parts.append(
                f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r:.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
            )

            if n.final_tokens > 0:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="{r - 4.8:.1f}" '
                    f'fill="none" stroke="{stroke}" stroke-width="1.4"/>'
                )

            if n.initial_tokens == 1:
                parts.append(
                    f'<circle cx="{n.x:.1f}" cy="{n.y:.1f}" r="5.8" fill="#15803D"/>'
                )
            elif n.initial_tokens > 1:
                parts.append(
                    f'<text x="{n.x:.1f}" y="{n.y + 4.5:.1f}" font-size="12" font-weight="700" '
                    f'text-anchor="middle" fill="#15803D">{n.initial_tokens}</text>'
                )

            if n.initial_tokens > 0 or n.final_tokens > 0:
                pill_txt = f"{n.display_label} ({n.sub_label})" if n.sub_label else n.display_label
                pw = max(56.0, len(pill_txt) * 6.5 + 12.0)
                py = n.y + r + 5.0
                pill_bg = "#DCFCE7" if n.initial_tokens > 0 else "#FFEDD5"
                pill_fg = "#166534" if n.initial_tokens > 0 else "#9A3412"
                pill_bd = "#86EFAC" if n.initial_tokens > 0 else "#FDBA74"
                parts.append(
                    f'<rect x="{n.x - pw / 2.0:.1f}" y="{py:.1f}" width="{pw:.1f}" height="16" '
                    f'rx="8" fill="{pill_bg}" stroke="{pill_bd}" stroke-width="0.9"/>'
                )
                parts.append(
                    f'<text class="mono" x="{n.x:.1f}" y="{py + 11.5:.1f}" font-size="9.5" '
                    f'font-weight="700" text-anchor="middle" fill="{pill_fg}">'
                    f"{html.escape(pill_txt)}</text>"
                )
            else:
                # Internal place ID centered cleanly INSIDE circle (never overwritten by arcs!)
                fs = "9.5" if len(n.display_label) >= 4 else "10.5"
                parts.append(
                    f'<text class="mono" x="{n.x:.1f}" y="{n.y + 3.8:.1f}" font-size="{fs}" '
                    f'font-weight="600" text-anchor="middle" fill="#334155">'
                    f"{html.escape(n.display_label)}</text>"
                )

        elif n.kind == "silent":
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            fill = "#1E3A8A" if n.is_redo_loop else "#1E293B"
            stroke = "#1D4ED8" if n.is_redo_loop else "#0F172A"
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
            )
            parts.append(
                f'<text x="{n.x:.1f}" y="{n.y + 4.2:.1f}" font-size="12" font-weight="700" '
                f'text-anchor="middle" fill="#FFFFFF">τ</text>'
            )

        else:
            rx = n.x - n.width / 2.0
            ry = n.y - n.height / 2.0
            fill, stroke, txt_col, accent_col = _disco_transition_colors(n.heat_ratio, n.is_isolated)
            dash_attr = ' stroke-dasharray="5,3"' if n.is_isolated else ""
            parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{n.width:.1f}" height="{n.height:.1f}" '
                f'rx="2.5" fill="{fill}" stroke="{stroke}" stroke-width="1.7"{dash_attr}/>'
            )
            # Crisp left accent stripe indicating relative log frequency (or crimson for isolated)
            parts.append(
                f'<rect x="{rx + 0.8:.1f}" y="{ry + 0.8:.1f}" width="4.5" height="{n.height - 1.6:.1f}" '
                f'rx="1" fill="{accent_col}"/>'
            )
            disp_txt = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
            cx_txt = n.x + 2.0
            if n.sub_label:
                parts.append(
                    f'<text x="{cx_txt:.1f}" y="{n.y - 2.5:.1f}" font-size="11.5" font-weight="700" '
                    f'text-anchor="middle" fill="{txt_col}">{html.escape(disp_txt)}</text>'
                )
                sub_txt = f"{n.sub_label} · Terisolasi" if n.is_isolated else n.sub_label
                sub_col = "#B91C1C" if n.is_isolated else "#475569"
                parts.append(
                    f'<text class="mono" x="{cx_txt:.1f}" y="{n.y + 13.0:.1f}" font-size="10" font-weight="600" '
                    f'text-anchor="middle" fill="{sub_col}">{html.escape(sub_txt)}</text>'
                )
            else:
                parts.append(
                    f'<text x="{cx_txt:.1f}" y="{n.y + 4.5:.1f}" font-size="11.5" font-weight="700" '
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
