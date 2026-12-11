"""Vector PDF profile band, wall-thickness, and horizontal SOME curve alignment parser."""

from __future__ import annotations

import importlib.util
import math
import re
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from .scanned_profile_ocr import (
    DESIGN_P_PATTERN,
    GRADE_PATTERN,
    KP_PATTERN,
    SMYS_PATTERN,
    ProfilePoint,
    extract_od_mm_from_text,
    infer_smys_from_grade,
    is_interdistance_or_depth_band,
    normalize_turkish_mojibake,
    parse_kp_to_m,
    parse_number,
    sanitize_profile_points,
)


@dataclass(frozen=True)
class HorizontalCurve:
    """Horizontal IP / SOME curve geometry extracted from a plan-profile sheet."""

    some_no: str
    kp_m: float
    to_kp_m: float | None = None
    tf_kp_m: float | None = None
    radius_m: float = 0.0
    angle_grad: float = 0.0
    tangent_m: float = 0.0
    arc_length_m: float = 0.0
    bisectrix_m: float = 0.0
    easting_m: float | None = None
    northing_m: float | None = None


@dataclass(frozen=True)
class VectorPoint3D:
    """Profile point with optional 3D horizontal plan coordinates (plan_x_m, plan_z_m)."""

    kp_m: float
    ground_elev_m: float
    pipe_elev_m: float | None = None
    plan_x_m: float | None = None
    plan_z_m: float | None = None
    confidence: float = 0.95


@dataclass
class VectorProfileResult:
    """Structured result from parsing vector PDF plan-profile bands and SOME tables."""

    points: list[VectorPoint3D] = field(default_factory=list)
    wt_segments: list[dict[str, float]] = field(default_factory=list)
    horizontal_curves: list[HorizontalCurve] = field(default_factory=list)
    od_mm: float | None = None
    wall_thickness_mm: float | None = None
    design_pressure_bar: float | None = None
    material_grade: str = ""
    smys_mpa: float | None = None
    confidence: float = 0.0
    full_text: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class _CurveNode:
    kp_center: float
    to_kp: float
    tf_kp: float
    pt_start: tuple[float, float]
    pt_end: tuple[float, float]
    center: tuple[float, float] | None
    radius: float
    start_angle: float
    sweep_angle: float


def _norm2(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        return (1.0, 0.0)
    return (dx / length, dy / length)


def build_utm_evaluator(
    curves: Sequence[HorizontalCurve],
    min_kp: float = 0.0,
    max_kp: float = 0.0,
) -> Callable[[float], tuple[float, float]] | None:
    """Map chainage kp_m to UTM (easting_m, northing_m) along tangents and circular arcs."""
    valid_curves = [c for c in curves if c.easting_m is not None and c.northing_m is not None]
    if len(valid_curves) < 2:
        return None

    sorted_curves = sorted(
        valid_curves,
        key=lambda c: c.to_kp_m if c.to_kp_m is not None else c.kp_m,
    )
    dedup: list[HorizontalCurve] = []
    for c in sorted_curves:
        if (
            not dedup
            or math.hypot(
                (c.easting_m or 0.0) - (dedup[-1].easting_m or 0.0),
                (c.northing_m or 0.0) - (dedup[-1].northing_m or 0.0),
            )
            > 1.0
        ):
            dedup.append(c)

    if len(dedup) < 2:
        return None

    nodes: list[_CurveNode] = []
    for i, c in enumerate(dedup):
        ex = float(c.easting_m or 0.0)
        ny = float(c.northing_m or 0.0)
        r = abs(float(c.radius_m or 0.0))
        t_len = abs(float(c.tangent_m or 0.0))

        to_kp = c.to_kp_m if c.to_kp_m is not None else c.kp_m
        tf_kp = c.tf_kp_m if c.tf_kp_m is not None else c.kp_m
        if i == 0 and c.to_kp_m is None and c.tf_kp_m is None and abs(c.kp_m) < 1e-6:
            to_kp = min_kp
            tf_kp = min_kp
        elif i == len(dedup) - 1 and c.to_kp_m is None and c.tf_kp_m is None and c.kp_m <= min_kp:
            to_kp = max(max_kp, (nodes[-1].tf_kp if nodes else min_kp) + 1.0)
            tf_kp = to_kp

        if 0 < i < len(dedup) - 1 and r > 1.0 and t_len > 0.05:
            p_prev = (float(dedup[i - 1].easting_m or 0.0), float(dedup[i - 1].northing_m or 0.0))
            p_next = (float(dedup[i + 1].easting_m or 0.0), float(dedup[i + 1].northing_m or 0.0))
            ux_in, uy_in = _norm2(ex - p_prev[0], ny - p_prev[1])
            ux_out, uy_out = _norm2(p_next[0] - ex, p_next[1] - ny)

            cross = ux_in * uy_out - uy_in * ux_out
            dot = max(-1.0, min(1.0, ux_in * ux_out + uy_in * uy_out))
            deflection = math.acos(dot)
            if abs(cross) > 1e-6 and deflection > 1e-4:
                s = 1.0 if cross > 0 else -1.0
                d_prev = math.hypot(ex - p_prev[0], ny - p_prev[1])
                d_next = math.hypot(p_next[0] - ex, p_next[1] - ny)
                eff_t = min(t_len, 0.48 * d_prev, 0.48 * d_next)
                eff_r = eff_t / max(math.tan(deflection * 0.5), 1e-6)
                pt_start = (ex - ux_in * eff_t, ny - uy_in * eff_t)
                pt_end = (ex + ux_out * eff_t, ny + uy_out * eff_t)
                cx = pt_start[0] + (-s * uy_in) * eff_r
                cy = pt_start[1] + (s * ux_in) * eff_r
                ang_start = math.atan2(pt_start[1] - cy, pt_start[0] - cx)
                sweep = s * deflection
                nodes.append(
                    _CurveNode(
                        kp_center=0.5 * (to_kp + tf_kp),
                        to_kp=min(to_kp, tf_kp),
                        tf_kp=max(to_kp, tf_kp),
                        pt_start=pt_start,
                        pt_end=pt_end,
                        center=(cx, cy),
                        radius=eff_r,
                        start_angle=ang_start,
                        sweep_angle=sweep,
                    )
                )
                continue

        nodes.append(
            _CurveNode(
                kp_center=0.5 * (to_kp + tf_kp),
                to_kp=min(to_kp, tf_kp),
                tf_kp=max(to_kp, tf_kp),
                pt_start=(ex, ny),
                pt_end=(ex, ny),
                center=None,
                radius=0.0,
                start_angle=0.0,
                sweep_angle=0.0,
            )
        )

    is_monotonic = all(
        nodes[idx].to_kp <= nodes[idx].tf_kp
        and (idx == 0 or nodes[idx - 1].to_kp <= nodes[idx].to_kp)
        for idx in range(len(nodes))
    )
    to_kps = [nd.to_kp for nd in nodes] if is_monotonic else []
    center_kps = [nd.kp_center for nd in nodes] if is_monotonic else []

    def _eval_node(nd: _CurveNode, kp: float) -> tuple[float, float]:
        if nd.center is not None and nd.tf_kp > nd.to_kp + 1e-4:
            frac = (kp - nd.to_kp) / (nd.tf_kp - nd.to_kp)
            ang = nd.start_angle + frac * nd.sweep_angle
            return (
                nd.center[0] + nd.radius * math.cos(ang),
                nd.center[1] + nd.radius * math.sin(ang),
            )
        if nd.tf_kp > nd.to_kp + 1e-4:
            frac = (kp - nd.to_kp) / (nd.tf_kp - nd.to_kp)
            return (
                nd.pt_start[0] + frac * (nd.pt_end[0] - nd.pt_start[0]),
                nd.pt_start[1] + frac * (nd.pt_end[1] - nd.pt_start[1]),
            )
        return nd.pt_start

    def eval_xy(kp: float) -> tuple[float, float]:
        if kp <= nodes[0].to_kp:
            ux, uy = _norm2(
                nodes[1].pt_start[0] - nodes[0].pt_end[0],
                nodes[1].pt_start[1] - nodes[0].pt_end[1],
            )
            dk = kp - nodes[0].to_kp
            return (nodes[0].pt_start[0] + ux * dk, nodes[0].pt_start[1] + uy * dk)

        if kp >= nodes[-1].tf_kp:
            ux, uy = _norm2(
                nodes[-1].pt_start[0] - nodes[-2].pt_end[0],
                nodes[-1].pt_start[1] - nodes[-2].pt_end[1],
            )
            dk = kp - nodes[-1].tf_kp
            return (nodes[-1].pt_end[0] + ux * dk, nodes[-1].pt_end[1] + uy * dk)

        if is_monotonic:
            pos = max(0, min(len(nodes) - 1, bisect_right(to_kps, kp) - 1))
            nd = nodes[pos]
            if nd.to_kp <= kp <= nd.tf_kp:
                return _eval_node(nd, kp)
            if pos + 1 < len(nodes):
                nxt = nodes[pos + 1]
                if nd.tf_kp <= kp <= nxt.to_kp:
                    span = max(nxt.to_kp - nd.tf_kp, 1e-6)
                    frac = (kp - nd.tf_kp) / span
                    return (
                        nd.pt_end[0] + frac * (nxt.pt_start[0] - nd.pt_end[0]),
                        nd.pt_end[1] + frac * (nxt.pt_start[1] - nd.pt_end[1]),
                    )
            c_pos = max(0, min(len(nodes) - 2, bisect_right(center_kps, kp) - 1))
            a_nd, b_nd = nodes[c_pos], nodes[c_pos + 1]
            if a_nd.kp_center <= kp <= b_nd.kp_center:
                span = max(b_nd.kp_center - a_nd.kp_center, 1e-6)
                frac = (kp - a_nd.kp_center) / span
                return (
                    a_nd.pt_end[0] + frac * (b_nd.pt_start[0] - a_nd.pt_end[0]),
                    a_nd.pt_end[1] + frac * (b_nd.pt_start[1] - a_nd.pt_end[1]),
                )

        for idx, nd in enumerate(nodes):
            if nd.to_kp <= kp <= nd.tf_kp:
                return _eval_node(nd, kp)
            if idx < len(nodes) - 1:
                nxt = nodes[idx + 1]
                if nd.tf_kp <= kp <= nxt.to_kp:
                    span = max(nxt.to_kp - nd.tf_kp, 1e-6)
                    frac = (kp - nd.tf_kp) / span
                    return (
                        nd.pt_end[0] + frac * (nxt.pt_start[0] - nd.pt_end[0]),
                        nd.pt_end[1] + frac * (nxt.pt_start[1] - nd.pt_end[1]),
                    )

        for idx in range(len(nodes) - 1):
            a_nd, b_nd = nodes[idx], nodes[idx + 1]
            if a_nd.kp_center <= kp <= b_nd.kp_center:
                span = max(b_nd.kp_center - a_nd.kp_center, 1e-6)
                frac = (kp - a_nd.kp_center) / span
                return (
                    a_nd.pt_end[0] + frac * (b_nd.pt_start[0] - a_nd.pt_end[0]),
                    a_nd.pt_end[1] + frac * (b_nd.pt_start[1] - a_nd.pt_end[1]),
                )

        return nodes[-1].pt_end

    return eval_xy


def _compute_deflection_plan_coords(
    ordered: Sequence[ProfilePoint],
    curves: Sequence[HorizontalCurve],
) -> list[tuple[float, float]] | None:
    """Dead-reckon (x, z) along chainage using SOME interior angles (grads; 200 grad = straight)."""
    spans: list[tuple[float, float, float]] = []
    for c in sorted(curves, key=lambda item: item.kp_m):
        if c.angle_grad <= 10.0 or c.angle_grad >= 390.0:
            continue
        delta = (200.0 - c.angle_grad) * math.pi / 200.0
        if abs(delta) < 1e-3:
            continue
        delta = max(-1.8, min(1.8, delta))
        if c.to_kp_m is not None and c.tf_kp_m is not None and c.tf_kp_m > c.to_kp_m + 0.5:
            s_kp, e_kp = c.to_kp_m, c.tf_kp_m
        elif c.arc_length_m > 1.0:
            half = 0.5 * c.arc_length_m
            s_kp, e_kp = c.kp_m - half, c.kp_m + half
        elif c.tangent_m > 1.0:
            s_kp, e_kp = c.kp_m - c.tangent_m, c.kp_m + c.tangent_m
        else:
            s_kp, e_kp = c.kp_m - 12.0, c.kp_m + 12.0
        spans.append((s_kp, max(s_kp + 1.0, e_kp), delta))

    if not spans:
        return None

    def _theta_at(kp: float) -> float:
        ang = 0.0
        for s_kp, e_kp, delta in spans:
            if kp <= s_kp:
                continue
            if kp >= e_kp:
                ang += delta
            else:
                ang += delta * ((kp - s_kp) / (e_kp - s_kp))
        return ang

    coords: list[tuple[float, float]] = [(0.0, 0.0)]
    x = 0.0
    z = 0.0
    prev_kp = ordered[0].kp_m
    prev_theta = _theta_at(prev_kp)
    for pt in ordered[1:]:
        ds = max(0.0, pt.kp_m - prev_kp)
        cur_theta = _theta_at(pt.kp_m)
        mid_theta = 0.5 * (prev_theta + cur_theta)
        x += ds * math.cos(mid_theta)
        z += ds * math.sin(mid_theta)
        coords.append((x, z))
        prev_kp = pt.kp_m
        prev_theta = cur_theta
    return coords


def compute_plan_coordinates(
    points: Sequence[ProfilePoint],
    curves: Sequence[HorizontalCurve],
) -> list[VectorPoint3D]:
    """Compute local 3D horizontal coordinates (plan_x_m, plan_z_m) from SOME curve entries."""
    if not points:
        return []
    ordered = sorted(points, key=lambda p: p.kp_m)
    eval_xy = build_utm_evaluator(curves, ordered[0].kp_m, ordered[-1].kp_m)
    raw_coords: list[tuple[float, float]] | None = None
    if eval_xy is not None:
        raw_coords = [eval_xy(p.kp_m) for p in ordered]
    else:
        raw_coords = _compute_deflection_plan_coords(ordered, curves)

    if raw_coords is None:
        return [
            VectorPoint3D(
                kp_m=p.kp_m,
                ground_elev_m=p.ground_elev_m,
                pipe_elev_m=p.pipe_elev_m,
                confidence=p.confidence,
            )
            for p in ordered
        ]

    origin_x, origin_z = raw_coords[0]
    return [
        VectorPoint3D(
            kp_m=p.kp_m,
            ground_elev_m=p.ground_elev_m,
            pipe_elev_m=p.pipe_elev_m,
            plan_x_m=round(rx - origin_x, 3),
            plan_z_m=round(rz - origin_z, 3),
            confidence=p.confidence,
        )
        for p, (rx, rz) in zip(ordered, raw_coords)
    ]


def _normalized_page_words(page: Any, fitz_mod: Any) -> list[tuple[Any, ...]]:
    raw = page.get_text("words") or []
    if not raw:
        return []
    rot = page.rotation % 360
    mat = page.rotation_matrix if rot != 0 else None
    out: list[tuple[Any, ...]] = []
    for w in raw:
        txt = normalize_turkish_mojibake(str(w[4]))
        if mat is not None:
            r = fitz_mod.Rect(w[:4]) * mat
            out.append((float(r.x0), float(r.y0), float(r.x1), float(r.y1), txt, w[5], w[6], w[7]))
        else:
            out.append((float(w[0]), float(w[1]), float(w[2]), float(w[3]), txt, w[5], w[6], w[7]))
    return out


def _words_to_visual_lines(
    words: Sequence[tuple[Any, ...]],
    tol_y: float = 4.5,
    max_x_gap: float | None = None,
) -> str:
    if not words:
        return ""
    rows: list[tuple[float, list[tuple[float, float, float, str]]]] = []
    for w in sorted(words, key=lambda it: (0.5 * (it[1] + it[3]), 0.5 * (it[0] + it[2]))):
        x0, x1 = float(w[0]), float(w[2])
        xc = 0.5 * (x0 + x1)
        yc = 0.5 * (float(w[1]) + float(w[3]))
        txt = str(w[4]).strip()
        if not txt:
            continue
        if not rows or abs(yc - rows[-1][0]) > tol_y:
            rows.append((yc, [(xc, x0, x1, txt)]))
        else:
            rows[-1][1].append((xc, x0, x1, txt))
            n = len(rows[-1][1])
            rows[-1] = (((rows[-1][0] * (n - 1)) + yc) / n, rows[-1][1])

    out_lines: list[str] = []
    for _, bucket in rows:
        ordered = sorted(bucket, key=lambda pair: pair[1])
        if max_x_gap is None:
            out_lines.append(" ".join(item[3] for item in ordered))
            continue
        cur_tokens: list[str] = [ordered[0][3]]
        prev_x1 = ordered[0][2]
        for _, x0, x1, txt in ordered[1:]:
            if (x0 - prev_x1) > max_x_gap:
                out_lines.append(" ".join(cur_tokens))
                cur_tokens = [txt]
            else:
                cur_tokens.append(txt)
            prev_x1 = max(prev_x1, x1)
        if cur_tokens:
            out_lines.append(" ".join(cur_tokens))
    return "\n".join(out_lines)


def _filename_kp_range(filename: str) -> tuple[float, float] | None:
    stem = Path(filename).stem
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*[-_]\s*(\d+(?:[.,]\d+)?)", stem)
    if not m:
        return None
    v0 = parse_number(m.group(1))
    v1 = parse_number(m.group(2))
    if v0 is not None and v1 is not None and v1 - v0 >= 200.0:
        return (v0, v1)
    return None


def _find_best_kp_band(
    words: Sequence[tuple[Any, ...]],
    filename: str,
) -> list[tuple[float, float, float]]:
    if len(words) < 12:
        return []

    kp_words: list[tuple[float, float, float]] = []
    for w in words:
        txt = str(w[4]).strip()
        if len(KP_PATTERN.findall(txt)) != 1:
            continue
        kp = parse_kp_to_m(txt)
        if kp is not None:
            kp_words.append(
                (0.5 * (float(w[0]) + float(w[2])), 0.5 * (float(w[1]) + float(w[3])), kp)
            )

    if len(kp_words) < 5:
        return []

    kp_rows: list[list[tuple[float, float, float]]] = []
    for item in sorted(kp_words, key=lambda t: t[1]):
        placed = False
        for row in kp_rows:
            if abs(item[1] - row[0][1]) <= 9.0:
                row.append(item)
                placed = True
                break
        if not placed:
            kp_rows.append([item])

    fn_range = _filename_kp_range(filename)
    best_clean: list[tuple[float, float, float]] = []
    best_rank: tuple[int, int] | None = None

    for row in kp_rows:
        if len(row) < 5:
            continue
        row_sorted = sorted(row, key=lambda t: t[0])
        kp_clean: list[tuple[float, float, float]] = [row_sorted[0]]
        for x, y, kp in row_sorted[1:]:
            if x > kp_clean[-1][0] + 1.0 and kp >= kp_clean[-1][2] - 5.0:
                kp_clean.append((x, y, kp))
        if len(kp_clean) < 5:
            continue

        row_y = sum(t[1] for t in kp_clean) / len(kp_clean)
        row_min_x = kp_clean[0][0]
        left_labels = [
            str(w[4]).strip().upper()
            for w in words
            if (0.5 * (float(w[0]) + float(w[2]))) < row_min_x + 25.0
            and abs((0.5 * (float(w[1]) + float(w[3]))) - row_y) <= 22.0
        ]
        lbl_txt = " ".join(left_labels)

        score = 0
        has_egik = (
            any(k in lbl_txt for k in ("EĞİK", "EGIK", "EÐIK", "SLOPE", "BORU BOYU"))
            and "ARA" not in lbl_txt
        )
        has_yatay = "YATAY" in lbl_txt and not has_egik
        if has_egik:
            score += 1000
        elif has_yatay:
            score -= 200
        if fn_range is not None:
            if (
                abs(kp_clean[0][2] - fn_range[0]) <= 200.0
                and abs(kp_clean[-1][2] - fn_range[1]) <= 250.0
            ):
                score += 200

        rank = (score, len(kp_clean))
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_clean = kp_clean

    return best_clean


def _extract_vector_text_bands_from_words(
    words: Sequence[tuple[Any, ...]],
    filename: str,
) -> list[ProfilePoint]:
    kp_clean = _find_best_kp_band(words, filename)
    if len(kp_clean) < 5:
        return []

    kp_row_y = sum(t[1] for t in kp_clean) / len(kp_clean)
    x_min_kp, x_max_kp = kp_clean[0][0], kp_clean[-1][0]
    dxs = sorted(kp_clean[i + 1][0] - kp_clean[i][0] for i in range(len(kp_clean) - 1))
    median_dx = dxs[len(dxs) // 2] if dxs else 30.0
    tol_x = max(12.0, min(40.0, median_dx * 0.45))

    num_items: list[tuple[float, float, float]] = []
    for w in words:
        txt = str(w[4]).strip()
        if not txt or "+" in txt or "L=" in txt.upper():
            continue
        xc = 0.5 * (float(w[0]) + float(w[2]))
        yc = 0.5 * (float(w[1]) + float(w[3]))
        if xc < x_min_kp - tol_x or xc > x_max_kp + tol_x:
            continue
        if abs(yc - kp_row_y) <= 9.0 or abs(yc - kp_row_y) > 400.0:
            continue
        val = parse_number(txt)
        if val is not None and -150.0 <= val <= 4200.0:
            num_items.append((xc, yc, val))

    if len(num_items) < 5:
        return []

    num_rows: list[list[tuple[float, float, float]]] = []
    for item in sorted(num_items, key=lambda t: t[1]):
        placed = False
        for row in num_rows:
            if abs(item[1] - row[0][1]) <= 4.5:
                row.append(item)
                placed = True
                break
        if not placed:
            num_rows.append([item])

    min_matches = max(5, int(len(kp_clean) * 0.55))
    elev_bands: list[tuple[float, float, int, list[tuple[float, float]]]] = []
    for row in num_rows:
        if len(row) < min_matches:
            continue
        vals = [t[2] for t in row]
        if is_interdistance_or_depth_band(vals):
            continue
        pts_xy = [(t[0], t[2]) for t in row]
        matched = sum(1 for xk, _, _ in kp_clean if any(abs(xe - xk) <= tol_x for xe, _ in pts_xy))
        if matched >= min_matches:
            row_y = sum(t[1] for t in row) / len(row)
            elev_bands.append((row_y, sorted(vals)[len(vals) // 2], matched, pts_xy))

    if not elev_bands:
        return []

    has_elevated = any(med > 40.0 for _, med, _, _ in elev_bands)
    if has_elevated:
        elev_bands = [
            b
            for b in elev_bands
            if not (min(v for _, v in b[3]) >= 0.0 and max(v for _, v in b[3]) <= 35.0)
        ]
    if not elev_bands:
        return []

    ground_pts: list[tuple[float, float]] = []
    pipe_pts: list[tuple[float, float]] = []
    if len(elev_bands) >= 2:
        elev_bands.sort(key=lambda b: b[1])
        best_pair = None
        for i in range(len(elev_bands)):
            for j in range(i + 1, len(elev_bands)):
                low_b, high_b = elev_bands[i], elev_bands[j]
                if abs(high_b[1] - low_b[1]) <= 25.0:
                    score = (high_b[2] + low_b[2], -abs(high_b[1] - low_b[1]))
                    if best_pair is None or score > best_pair[0]:
                        best_pair = (score, high_b[3], low_b[3])
        if best_pair is not None:
            ground_pts, pipe_pts = best_pair[1], best_pair[2]
        else:
            single_pts = max(elev_bands, key=lambda b: (b[2], b[1]))[3]
            ground_pts, pipe_pts = single_pts, single_pts
    else:
        ground_pts = elev_bands[0][3]
        pipe_pts = elev_bands[0][3]

    def match_val(pts_list: list[tuple[float, float]], target_x: float) -> float | None:
        if not pts_list:
            return None
        best = min(pts_list, key=lambda kv: abs(kv[0] - target_x))
        return best[1] if abs(best[0] - target_x) <= tol_x else None

    points: list[ProfilePoint] = []
    for xk, _, kp_m in kp_clean:
        g_val = match_val(ground_pts, xk)
        p_val = match_val(pipe_pts, xk)
        if g_val is None and p_val is None:
            continue
        eff_g = g_val if g_val is not None else p_val
        assert eff_g is not None
        points.append(
            ProfilePoint(
                kp_m=round(kp_m, 3),
                ground_elev_m=round(eff_g, 3),
                pipe_elev_m=round(p_val, 3) if p_val is not None else None,
                source_file=filename,
                confidence=0.95,
            )
        )
    return points if len(points) >= 5 else []


def _extract_wt_band_from_words(
    words: Sequence[tuple[Any, ...]],
    filename: str,
    min_kp: float,
    max_kp: float,
) -> list[dict[str, float]]:
    if not words or max_kp <= min_kp:
        return []
    kp_clean = _find_best_kp_band(words, filename)
    if len(kp_clean) < 2:
        return []
    x0_kp, _, kp0 = kp_clean[0]
    x1_kp, _, kp1 = kp_clean[-1]
    if abs(x1_kp - x0_kp) < 20.0:
        return []
    slope = (kp1 - kp0) / (x1_kp - x0_kp)

    def _x_to_kp(x: float) -> float:
        return max(min_kp, min(max_kp, kp0 + (x - x0_kp) * slope))

    anchors: list[tuple[float, float]] = []
    for w in words:
        t_up = str(w[4]).strip().upper()
        xc = 0.5 * (float(w[0]) + float(w[2]))
        yc = 0.5 * (float(w[1]) + float(w[3]))
        if xc <= x0_kp + 60.0 and (
            "KALINLIĞI" in t_up or "KALINLIGI" in t_up or "KALINLI" in t_up or "THICKNESS" in t_up
        ):
            anchors.append((xc, yc))

    if not anchors:
        return []

    raw_wt_pts: list[tuple[float, float]] = []
    for _ax, ay in anchors:
        row_items: list[tuple[float, float]] = []
        for w in words:
            txt = str(w[4]).strip()
            if not txt or "+" in txt:
                continue
            xc = 0.5 * (float(w[0]) + float(w[2]))
            yc = 0.5 * (float(w[1]) + float(w[3]))
            if abs(yc - ay) > 18.0:
                continue
            if xc < x0_kp - 40.0 or xc > x1_kp + 40.0:
                continue
            val = parse_number(txt)
            if val is not None and 3.0 <= val <= 45.0:
                row_items.append((_x_to_kp(xc), val))
        if len(row_items) > len(raw_wt_pts):
            raw_wt_pts = row_items

    if not raw_wt_pts:
        return []

    raw_wt_pts.sort(key=lambda item: item[0])
    collapsed: list[tuple[float, float]] = []
    for kp_w, wt in raw_wt_pts:
        if not collapsed or abs(collapsed[-1][1] - wt) > 0.05:
            collapsed.append((kp_w, wt))

    segments: list[dict[str, float]] = []
    if len(collapsed) == 1:
        segments.append(
            {
                "start_kp_m": round(min_kp, 2),
                "end_kp_m": round(max_kp, 2),
                "wall_thickness_mm": round(collapsed[0][1], 2),
            }
        )
    else:
        boundaries = [min_kp]
        for i in range(len(collapsed) - 1):
            boundaries.append(0.5 * (collapsed[i][0] + collapsed[i + 1][0]))
        boundaries.append(max_kp)
        for i, (_, wt) in enumerate(collapsed):
            s_k = round(boundaries[i], 2)
            e_k = round(boundaries[i + 1], 2)
            if e_k > s_k + 0.05:
                segments.append(
                    {
                        "start_kp_m": s_k,
                        "end_kp_m": e_k,
                        "wall_thickness_mm": round(wt, 2),
                    }
                )
    return segments


def _extract_some_table_from_words(
    words: Sequence[tuple[Any, ...]],
    min_kp: float,
    max_kp: float,
) -> list[HorizontalCurve]:
    if not words:
        return []
    rows: list[tuple[float, list[tuple[float, str]]]] = []
    for w in sorted(words, key=lambda it: (0.5 * (it[1] + it[3]), 0.5 * (it[0] + it[2]))):
        xc = 0.5 * (float(w[0]) + float(w[2]))
        yc = 0.5 * (float(w[1]) + float(w[3]))
        txt = str(w[4]).strip()
        if not txt:
            continue
        if not rows or abs(yc - rows[-1][0]) > 4.5:
            rows.append((yc, [(xc, txt)]))
        else:
            rows[-1][1].append((xc, txt))
    for _, items in rows:
        items.sort(key=lambda pair: pair[0])

    row_keys = {"A", "R", "T", "L", "D", "B", "TO", "TF", "Y", "X"}
    curves: list[HorizontalCurve] = []
    idx = 0
    while idx < len(rows):
        hdr_y, hdr_items = rows[idx]
        if len(hdr_items) < 2 or hdr_items[0][1].strip().upper() not in {"SOME", "IP"}:
            idx += 1
            continue
        cols = [(hx, htxt.strip()) for hx, htxt in hdr_items[1:]]
        cols.sort(key=lambda pair: pair[0])
        dx = (cols[1][0] - cols[0][0]) if len(cols) >= 2 else 80.0
        col_data: list[dict[str, str]] = [{} for _ in cols]
        sub_idx = idx + 1
        while sub_idx < len(rows) and sub_idx <= idx + 14:
            sub_y, r_items = rows[sub_idx]
            if abs(sub_y - hdr_y) > 260.0:
                break
            if not r_items:
                sub_idx += 1
                continue
            label = r_items[0][1].strip().upper()
            if label in {"SOME", "IP"}:
                break
            if label not in row_keys:
                sub_idx += 1
                continue
            for vx, vtxt in r_items[1:]:
                best_k = min(range(len(cols)), key=lambda k: abs(vx - cols[k][0]))
                if abs(vx - cols[best_k][0]) <= max(35.0, 0.7 * dx):
                    col_data[best_k][label] = vtxt.strip()
            sub_idx += 1

        for k, (_, some_no) in enumerate(cols):
            d = col_data[k]
            to_kp = parse_kp_to_m(d.get("TO", ""))
            tf_kp = parse_kp_to_m(d.get("TF", ""))
            easting = parse_number(d.get("Y", ""))
            northing = parse_number(d.get("X", ""))
            if (
                easting is not None
                and northing is not None
                and easting > 1_500_000.0
                and northing < 1_000_000.0
            ):
                easting, northing = northing, easting
            if easting is None and northing is None and to_kp is None and tf_kp is None:
                continue
            kp_m = (
                0.5 * (to_kp + tf_kp)
                if to_kp is not None and tf_kp is not None
                else (
                    to_kp
                    if to_kp is not None
                    else (tf_kp if tf_kp is not None else (min_kp if not curves else max_kp))
                )
            )
            curves.append(
                HorizontalCurve(
                    some_no=some_no,
                    kp_m=round(kp_m, 3),
                    to_kp_m=round(to_kp, 3) if to_kp is not None else None,
                    tf_kp_m=round(tf_kp, 3) if tf_kp is not None else None,
                    radius_m=parse_number(d.get("R", "")) or 0.0,
                    angle_grad=parse_number(d.get("A", "")) or 0.0,
                    tangent_m=parse_number(d.get("T", "")) or 0.0,
                    arc_length_m=parse_number(d.get("L") or d.get("D") or "") or 0.0,
                    bisectrix_m=parse_number(d.get("B", "")) or 0.0,
                    easting_m=easting,
                    northing_m=northing,
                )
            )
        idx = sub_idx
    return curves


def _extract_some_curves_from_text(text: str) -> list[HorizontalCurve]:
    curves: list[HorizontalCurve] = []
    some_re = re.compile(r"\b(?:SOME|S\.?\s*)(\d{1,4})\b", re.I)
    for line in text.splitlines():
        m_some = some_re.search(line)
        kp = parse_kp_to_m(line)
        if not m_some or kp is None:
            continue
        nums = [parse_number(tok) for tok in re.findall(r"\d{3,8}(?:[.,]\d+)?", line)]
        east = next((n for n in nums if n and 200_000.0 <= n <= 850_000.0), None)
        north = next((n for n in nums if n and 3_800_000.0 <= n <= 4_800_000.0), None)
        if east is not None and north is not None:
            curves.append(
                HorizontalCurve(
                    some_no=f"S.{m_some.group(1)}",
                    kp_m=round(kp, 2),
                    easting_m=east,
                    northing_m=north,
                )
            )
    return curves


def _pdfium_rect_to_topleft(
    rect: tuple[float, float, float, float],
    mediabox: tuple[float, float, float, float],
    rotation: int,
) -> tuple[float, float, float, float]:
    l_x, b_y, r_x, t_y = rect
    ml, mb, mr, mt = mediabox
    rot = rotation % 360
    if rot == 90:
        x0, y0, x1, y1 = b_y - mb, l_x - ml, t_y - mb, r_x - ml
    elif rot == 180:
        x0, y0, x1, y1 = mr - r_x, b_y - mb, mr - l_x, t_y - mb
    elif rot == 270:
        x0, y0, x1, y1 = mt - t_y, mr - r_x, mt - b_y, mr - l_x
    else:
        x0, y0, x1, y1 = l_x - ml, mt - t_y, r_x - ml, mt - b_y
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def _iter_vector_pdf_page_words(
    path: Path,
    *,
    max_pages: int,
) -> list[tuple[str, list[tuple[Any, ...]]]]:
    """Extract (page_text, normalized_words) from vector PDF via fitz or pypdfium2 fallback."""
    pages_out: list[tuple[str, list[tuple[Any, ...]]]] = []
    if importlib.util.find_spec("fitz") is not None:
        import fitz

        try:
            doc = fitz.open(str(path))
        except Exception:
            return []
        try:
            if doc.is_encrypted or len(doc) == 0:
                return []
            for page_idx in range(min(len(doc), max_pages)):
                page = doc[page_idx]
                txt = normalize_turkish_mojibake(page.get_text("text") or "")
                if len(txt.strip()) < 40:
                    continue
                words = _normalized_page_words(page, fitz)
                if not words:
                    continue
                page_txt = _words_to_visual_lines(words) if (page.rotation % 360) != 0 else txt
                pages_out.append((page_txt, words))
        finally:
            doc.close()
        return pages_out

    if importlib.util.find_spec("pypdfium2") is None:
        return []
    try:
        pdfium = importlib.import_module("pypdfium2")
    except Exception:
        return []

    try:
        pdf_doc = pdfium.PdfDocument(str(path))
    except Exception:
        return []

    try:
        for page_idx in range(min(len(pdf_doc), max_pages)):
            page = pdf_doc[page_idx]
            try:
                mb_raw = page.get_mediabox()
                mediabox = (
                    float(mb_raw[0]),
                    float(mb_raw[1]),
                    float(mb_raw[2]),
                    float(mb_raw[3]),
                )
                rot = int(page.get_rotation())
                tp = page.get_textpage()
                try:
                    n_chars = tp.count_chars()
                    raw_txt = normalize_turkish_mojibake(tp.get_text_range(0, n_chars) or "")
                    char_raw = tp.get_text_range(0, n_chars) if n_chars > 0 else ""
                    pdfium_words: list[tuple[Any, ...]] = []
                    cur_chars: list[str] = []
                    wx0 = wy0 = wx1 = wy1 = 0.0
                    prev_cx = prev_cy = 0.0
                    prev_h = 8.0

                    def _flush_word() -> None:
                        if not cur_chars:
                            return
                        w_txt = normalize_turkish_mojibake("".join(cur_chars)).strip()
                        cur_chars.clear()
                        if w_txt:
                            pdfium_words.append((wx0, wy0, wx1, wy1, w_txt, 0, 0, 0))

                    for c_idx in range(min(n_chars, len(char_raw))):
                        ch = char_raw[c_idx]
                        if ch.isspace():
                            _flush_word()
                            continue
                        cb = tp.get_charbox(c_idx)
                        cx0, cy0, cx1, cy1 = _pdfium_rect_to_topleft(
                            (float(cb[0]), float(cb[1]), float(cb[2]), float(cb[3])),
                            mediabox,
                            rot,
                        )
                        if cx1 - cx0 <= 0.01 and cy1 - cy0 <= 0.01:
                            continue
                        ccy = 0.5 * (cy0 + cy1)
                        ch_h = max(4.0, cy1 - cy0)
                        if not cur_chars:
                            cur_chars.append(ch)
                            wx0, wy0, wx1, wy1 = cx0, cy0, cx1, cy1
                            prev_cx, prev_cy, prev_h = cx1, ccy, ch_h
                        else:
                            gap = cx0 - prev_cx
                            if (
                                abs(ccy - prev_cy) > max(4.5, 0.7 * max(prev_h, ch_h))
                                or gap > max(3.5, 0.45 * max(prev_h, ch_h))
                                or gap < -max(8.0, 1.2 * max(prev_h, ch_h))
                            ):
                                _flush_word()
                                cur_chars.append(ch)
                                wx0, wy0, wx1, wy1 = cx0, cy0, cx1, cy1
                            else:
                                cur_chars.append(ch)
                                wx0 = min(wx0, cx0)
                                wy0 = min(wy0, cy0)
                                wx1 = max(wx1, cx1)
                                wy1 = max(wy1, cy1)
                            prev_cx, prev_cy, prev_h = cx1, ccy, ch_h
                    _flush_word()
                finally:
                    tp.close()
            finally:
                page.close()
            if not pdfium_words and len(raw_txt.strip()) < 40:
                continue
            if not pdfium_words:
                continue
            page_txt = _words_to_visual_lines(pdfium_words) if (rot % 360) != 0 else raw_txt
            pages_out.append((page_txt, pdfium_words))
    except Exception:
        return []
    finally:
        pdf_doc.close()
    return pages_out


def parse_vector_profile_pdf(
    pdf_path: str | Path,
    *,
    file_name: str | None = None,
    max_pages: int = 50,
) -> VectorProfileResult | None:
    """Extract X-aligned KP->elevation bands, WT segments, and SOME curves from vector PDFs."""
    path = Path(pdf_path)
    safe_name = file_name or path.name
    page_items = _iter_vector_pdf_page_words(path, max_pages=max_pages)
    if not page_items:
        return None

    text_parts: list[str] = []
    raw_points: list[ProfilePoint] = []
    warnings: list[str] = []
    all_curves: list[HorizontalCurve] = []
    wt_segments: list[dict[str, float]] = []

    for page_txt, words in page_items:
        text_parts.append(page_txt)
        band_pts = _extract_vector_text_bands_from_words(words, safe_name)
        if len(band_pts) >= 5:
            cleaned_pts, san_warns = sanitize_profile_points(band_pts, safe_name)
            if cleaned_pts:
                raw_points.extend(cleaned_pts)
                warnings.extend(san_warns)
                p_min = cleaned_pts[0].kp_m
                p_max = cleaned_pts[-1].kp_m
                wt_segments.extend(_extract_wt_band_from_words(words, safe_name, p_min, p_max))
                curves_page = _extract_some_table_from_words(words, p_min, p_max)
                if not curves_page:
                    curves_page = _extract_some_curves_from_text(page_txt)
                all_curves.extend(curves_page)

    if len(raw_points) < 5:
        return None

    # Deduplicate points by KP while keeping highest confidence
    raw_points.sort(key=lambda p: (p.kp_m, -p.confidence))
    dedup_pts: list[ProfilePoint] = []
    for pt in raw_points:
        if not dedup_pts or abs(pt.kp_m - dedup_pts[-1].kp_m) > 0.25:
            dedup_pts.append(pt)
        elif dedup_pts[-1].pipe_elev_m is None and pt.pipe_elev_m is not None:
            dedup_pts[-1] = pt

    points_3d = compute_plan_coordinates(dedup_pts, all_curves)
    full_text = "\n".join(text_parts)

    od_mm = extract_od_mm_from_text(full_text)
    smys_mpa = parse_number(m.group(1)) if (m := SMYS_PATTERN.search(full_text)) else None
    grade = m.group(1).upper() if (m := GRADE_PATTERN.search(full_text)) else ""
    if smys_mpa is None and grade:
        smys_mpa = infer_smys_from_grade(grade)
    design_p = parse_number(m.group(1)) if (m := DESIGN_P_PATTERN.search(full_text)) else None

    dom_wt: float | None = None
    if wt_segments:
        wt_totals: dict[float, float] = {}
        for seg in wt_segments:
            span = max(0.0, seg["end_kp_m"] - seg["start_kp_m"])
            wt = seg["wall_thickness_mm"]
            wt_totals[wt] = wt_totals.get(wt, 0.0) + span
        if wt_totals:
            dom_wt = max(wt_totals, key=lambda wt: (wt_totals[wt], wt))

    mean_conf = (
        round(sum(pt.confidence for pt in points_3d) / len(points_3d), 3) if points_3d else 0.0
    )

    return VectorProfileResult(
        points=points_3d,
        wt_segments=wt_segments,
        horizontal_curves=all_curves,
        od_mm=od_mm,
        wall_thickness_mm=dom_wt,
        design_pressure_bar=design_p,
        material_grade=grade,
        smys_mpa=smys_mpa,
        confidence=mean_conf,
        full_text=full_text,
        warnings=warnings,
    )
