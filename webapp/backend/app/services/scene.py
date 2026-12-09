"""3D scene model derived server-side from session inputs.

The scene never calculates engineering decisions; it only derives geometry,
stations, elevations and a hydrostatic pressure *visualisation* from domain
constants (density at 15 °C, gravity, SMYS limit formula via domain output).
"""

from __future__ import annotations

import math
from typing import Any, Callable

from hidrostatik_test.domain.pressure_profile import (
    GRAVITY_M_PER_S2,
    PRESSURE_CONVERSION_PASCAL_TO_BAR,
)
from hidrostatik_test.domain.water_properties import (
    WATER_DENSITY_DEFAULT_KG_PER_M3,
    calculate_water_density,
)
from hidrostatik_test.services.scanned_profile_ocr import extract_protection_code

from ..core.errors import AppError
from ..core.timeutil import as_float, as_positive_float, iso_z, utcnow
from ..domain_adapter import build_pipe_model, build_pipe_section

SCENE_SCHEMA_VERSION = 1
APPROXIMATE_PROFILE_WARNING = (
    "Kot profili start/highest/lowest/end noktalarindan yaklasik turetildi."
)
NO_ELEVATION_WARNING = "Kot bilgisi girilmedi; zemin 0 m kabul edildi."
NO_PRESSURE_WARNING = "Izlenen basinc girilmedi; basinc renkleri hesaplanmadi."
NEGATIVE_PRESSURE_WARNING = "Hidrostatik turetimde negatif basinc 0'a kirpildi."
PUMP_ASSUMPTION_WARNING = "Pompa konumu secilmedi; baslangic noktasi kabul edildi."
APPROXIMATE_EQUIPMENT_WARNING = "Ekipman konumlari varsayilan yerlesimle yaklasik gosteriliyor."

_EQUIPMENT_TYPE_ALIASES: dict[str, str] = {
    "valve": "valve",
    "mainline": "valve",
    "vent": "valve",
    "drain": "valve",
    "pump": "pump",
    "test-head": "test-head",
    "test_head": "test-head",
    "pig-launcher": "pig-launcher",
    "pig_launcher": "pig-launcher",
    "pig-receiver": "pig-receiver",
    "pig_receiver": "pig-receiver",
    "gauge": "gauge",
}
_VALID_SCENE_STATUSES = {"pending", "pass", "fail", "warning"}


def _append_section_landmarks(
    landmarks: list[dict[str, Any]],
    seen_landmarks: list[tuple[float, str, str]],
    *,
    raw_lms_val: Any,
    offset_m: float,
    sec_len: float,
    elevation_at: Callable[[float], float],
    start_kp_m: float | None = None,
    format_kp_fn: Callable[[float], str] | None = None,
) -> None:
    """Normalize and append crossing/landmark entries into the 3D scene list without duplicates."""
    raw_lms: list[Any] = raw_lms_val if isinstance(raw_lms_val, list) else []
    for lm in raw_lms:
        if not isinstance(lm, dict):
            continue
        lm_st = as_float(lm.get("station_m"))
        lm_lbl = str(lm.get("label") or "").strip()
        if lm_st is None or not lm_lbl:
            continue
        clamped_st = max(0.0, min(sec_len, lm_st))
        global_d = round(offset_m + clamped_st, 1)
        lm_kind = str(lm.get("kind") or "crossing").strip() or "crossing"
        if any(
            abs(global_d - kd) <= 50.0 and lm_kind == kk and lm_lbl.casefold() == kl.casefold()
            for kd, kk, kl in seen_landmarks
        ):
            continue
        seen_landmarks.append((global_d, lm_kind, lm_lbl))
        lm_el = as_float(lm.get("elevation_m"))
        if lm_el is None:
            lm_el = round(elevation_at(clamped_st), 1)
        kp_val = str(lm.get("kp") or "").strip()
        if not kp_val and start_kp_m is not None and format_kp_fn is not None:
            kp_val = format_kp_fn(start_kp_m + clamped_st)
        prot = str(lm.get("protection_type") or "").strip().upper()
        if not prot:
            prot = extract_protection_code(lm_lbl)
        span_m = as_float(lm.get("span_m"))
        entry: dict[str, Any] = {
            "id": f"lm-{len(landmarks) + 1}",
            "distance_m": global_d,
            "elevation_m": round(lm_el, 1),
            "kp": kp_val or None,
            "kind": lm_kind,
            "label": lm_lbl,
            "protection_type": prot,
        }
        if span_m is not None and span_m > 0.0:
            entry["span_m"] = round(span_m, 2)
        landmarks.append(entry)


def normalize_equipment_type(raw_type: Any) -> str:
    key = str(raw_type or "valve").strip().lower()
    return _EQUIPMENT_TYPE_ALIASES.get(key, "valve")


def normalize_equipment_status(raw_status: Any) -> str:
    val = str(raw_status or "pass").strip().lower()
    return val if val in _VALID_SCENE_STATUSES else "pass"


# Backwards-compatible internal aliases
_normalize_equipment_type = normalize_equipment_type
_normalize_equipment_status = normalize_equipment_status


def _density() -> float:
    try:
        return calculate_water_density(15.0, 1.0)
    except Exception:
        return WATER_DENSITY_DEFAULT_KG_PER_M3


def _elevation_interpolator(points: list[tuple[float, float]]) -> Callable[[float], float]:
    ordered = sorted(points)
    if not ordered:
        return lambda _station: 0.0
    if len(ordered) == 1:
        only = ordered[0][1]
        return lambda _station: only

    def interpolate(station: float) -> float:
        if station <= ordered[0][0]:
            return ordered[0][1]
        if station >= ordered[-1][0]:
            return ordered[-1][1]
        for (s0, e0), (s1, e1) in zip(ordered, ordered[1:]):
            if s0 <= station <= s1:
                if s1 == s0:
                    return e1
                ratio = (station - s0) / (s1 - s0)
                return e0 + (e1 - e0) * ratio
        return ordered[-1][1]

    return interpolate


def _sections(inputs: dict[str, Any]) -> list[Any]:
    from .sessions import _sections_from_inputs

    return _sections_from_inputs(inputs)


def _profile_from_inputs(
    inputs: dict[str, Any], total_length: float
) -> tuple[list[dict[str, float]], Callable[[float], float], list[str], bool]:
    warnings: list[str] = []
    raw_points = inputs.get("profile_points")
    if isinstance(raw_points, list) and raw_points:
        points: list[tuple[float, float]] = []
        for item in raw_points:
            if not isinstance(item, dict):
                continue
            station = as_float(item.get("station_m"))
            elevation = as_float(item.get("elevation_m"))
            if station is None or elevation is None:
                continue
            clamped_x = round(max(0.0, min(total_length, station)), 2)
            points.append((clamped_x, elevation))
        deduped: list[tuple[float, float]] = []
        for px, py in sorted(points, key=lambda pt: pt[0]):
            if not deduped or abs(px - deduped[-1][0]) > 0.5:
                deduped.append((px, py))
            else:
                deduped[-1] = (px, py)
        if len(deduped) >= 2:
            return (
                [{"station_m": s, "elevation_m": e} for s, e in deduped],
                _elevation_interpolator(deduped),
                warnings,
                False,
            )

    profile = inputs.get("section_profile") or {}
    highest = as_float(profile.get("highest_elevation_m"))
    lowest = as_float(profile.get("lowest_elevation_m"))
    start = as_float(profile.get("start_elevation_m"))
    end = as_float(profile.get("end_elevation_m"))

    if start is None:
        start = lowest if lowest is not None else 0.0
    if end is None:
        end = lowest if lowest is not None else 0.0
    if highest is None:
        highest = max(start, end)
    if lowest is None:
        lowest = min(start, end)

    if not any(
        value is not None
        for value in (
            as_float(profile.get("highest_elevation_m")),
            as_float(profile.get("lowest_elevation_m")),
            as_float(profile.get("start_elevation_m")),
            as_float(profile.get("end_elevation_m")),
        )
    ):
        warnings.append(NO_ELEVATION_WARNING)

    peak = highest
    if peak <= max(start, end):
        if lowest < min(start, end):
            peak = lowest
        else:
            peak = (start + end) / 2.0
    mid_station = total_length / 2.0
    points = [(0.0, start), (mid_station, peak), (total_length, end)]
    warnings.append(APPROXIMATE_PROFILE_WARNING)
    return (
        [{"station_m": s, "elevation_m": e} for s, e in points],
        _elevation_interpolator(points),
        warnings,
        True,
    )


def _pig_payload(inputs: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    field = inputs.get("field") or {}
    modes = inputs.get("modes") or {}
    distance = as_float(field.get("pig_distance_m"))
    travel = as_float(field.get("pig_travel_time_min"))
    speed = as_float(field.get("pig_speed_m_per_s"))
    mode = str(modes.get("pig_mode") or "Temizlik pigi")
    limit_status = "unknown"
    label = mode

    if speed is None and distance is not None and travel is not None:
        try:
            from hidrostatik_test.domain import evaluate_pig_speed

            from .calculations import resolve_pig_limit

            limit = resolve_pig_limit(mode)
            result = evaluate_pig_speed(distance, travel, limit)
            speed = result.speed_m_per_s
            travel = result.travel_time_min
            label = limit.label
            limit_status = (
                "info" if result.passed is None else ("ok" if result.passed else "exceeded")
            )
        except Exception:
            warnings.append("Pig hizi hesaplanamadi; mod ve mesafe/sureyi kontrol edin.")
    elif speed is not None and distance is not None and travel is not None:
        try:
            from .calculations import resolve_pig_limit

            limit = resolve_pig_limit(mode)
            label = limit.label
            if limit.max_speed_m_per_s is None:
                limit_status = "info"
            else:
                limit_status = "ok" if speed <= limit.max_speed_m_per_s else "exceeded"
        except Exception:
            pass

    return (
        {
            "station_m": distance or 0.0,
            "speed_m_per_s": speed,
            "travel_time_min": travel,
            "label": label,
            "limit_status": limit_status,
        },
        warnings,
    )


def _scaled_utilization(pressure: float | None, limit: float | None) -> float | None:
    if pressure is None or limit is None or limit <= 0:
        return None
    return pressure / limit


def _status(utilization: float | None, pressure: float | None) -> str:
    if pressure is None or utilization is None:
        return "unknown"
    if utilization >= 1.0:
        return "critical"
    if utilization >= 0.9:
        return "warning"
    return "ok"


def build_scene(inputs: dict[str, Any]) -> dict[str, Any]:
    sections = _sections(inputs or {})
    if not sections:
        raise AppError(
            "incomplete_geometry",
            "Sahne icin geometri girilmelidir.",
            status_code=422,
            details={
                "missing": [
                    "geometry.outside_diameter_mm",
                    "geometry.wall_thickness_mm",
                    "geometry.length_m",
                ]
            },
        )

    try:
        pipe = build_pipe_model(sections)
    except AppError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise AppError("domain_validation_error", str(exc), status_code=400) from exc

    warnings: list[str] = []
    stations: list[dict[str, Any]] = []
    station_cursor = 0.0
    for index, section in enumerate(sections, start=1):
        domain_section = build_pipe_section(section)
        length = float(domain_section.length_m)
        start_station = as_float(getattr(section, "start_station_m", None))
        if start_station is not None:
            station_cursor = start_station
        stations.append(
            {
                "index": index,
                "section": domain_section,
                "schema": section,
                "station_start_m": station_cursor,
                "station_end_m": station_cursor + length,
                "length_m": length,
            }
        )
        station_cursor += length

    total_length = station_cursor
    profile_points, elevation_at, profile_warnings, approximate = _profile_from_inputs(
        inputs or {}, total_length
    )
    warnings.extend(profile_warnings)
    warnings = list(dict.fromkeys(warnings))

    profile = inputs.get("section_profile") or {}
    default_smys = as_positive_float(profile.get("smys_mpa"))
    default_grade = str(inputs.get("material_grade") or "").strip() or None
    air = inputs.get("air") or {}
    pressure_inputs = inputs.get("pressure") or {}
    field_inputs = inputs.get("field") or {}
    monitored = as_float(profile.get("monitored_pressure_bar"))
    if monitored is None:
        monitored = as_float(field_inputs.get("monitored_pressure_bar"))
    if monitored is None:
        monitored = as_float(pressure_inputs.get("pressure_bar"))
    if monitored is None:
        monitored = as_float(air.get("pressure_bar"))

    pump_location = str(inputs.get("pump_location") or "").strip()
    side = "start"
    if not pump_location:
        warnings.append(PUMP_ASSUMPTION_WARNING)
    elif "Bitis" in pump_location:
        side = "end"
    elif "Baslangic" not in pump_location:
        warnings.append(PUMP_ASSUMPTION_WARNING)

    pump_station = 0.0 if side == "start" else total_length
    pump_elevation = elevation_at(pump_station)
    density = _density()
    negative_clipped = False

    def pressure_at(station: float) -> float | None:
        nonlocal negative_clipped
        if monitored is None:
            return None
        head_bar = (
            density
            * GRAVITY_M_PER_S2
            * (elevation_at(station) - pump_elevation)
            / PRESSURE_CONVERSION_PASCAL_TO_BAR
        )
        pressure = monitored - head_bar
        if pressure < 0:
            negative_clipped = True
            return 0.0
        return pressure

    if monitored is None:
        warnings.append(NO_PRESSURE_WARNING)

    segment_rows: list[dict[str, Any]] = []
    catalog = inputs.get("geometry_catalog") or {}
    for station in stations:
        section = station["section"]
        schema_section = station.get("schema")
        od = float(section.outside_diameter_mm)
        wt = float(section.wall_thickness_mm)
        seg_smys = section.smys_mpa if section.smys_mpa is not None else default_smys
        seg_grade = section.material_grade or (default_grade if section.smys_mpa is None else None)
        limit_smys = 20.0 * seg_smys * wt / od if seg_smys is not None and od > 0 else None
        pressure = pressure_at(station["station_start_m"])
        utilization = _scaled_utilization(pressure, limit_smys)
        nps_label = getattr(schema_section, "nps_label", None)
        schedule_label = getattr(schema_section, "schedule_label", None)
        if len(stations) == 1:
            nps_label = nps_label or (str(catalog.get("size_option") or "") or None)
            schedule_label = schedule_label or (str(catalog.get("schedule_option") or "") or None)
        segment_rows.append(
            {
                "id": f"seg-{station['index']}",
                "index": station["index"],
                "nps_label": nps_label,
                "schedule_label": schedule_label,
                "station_start_m": station["station_start_m"],
                "station_end_m": station["station_end_m"],
                "length_m": station["length_m"],
                "elevation_start_m": elevation_at(station["station_start_m"]),
                "elevation_end_m": elevation_at(station["station_end_m"]),
                "od_mm": od,
                "wt_mm": wt,
                "id_mm": od - 2.0 * wt,
                "grade": seg_grade,
                "smys_mpa": seg_smys,
                "pressure_at_100_smys_bar": limit_smys,
                "pressure_bar": pressure,
                "utilization": utilization,
                "status": _status(utilization, pressure),
                "internal_volume_m3": float(section.internal_volume_m3),
            }
        )

    # Equipment
    boundary_stations = sorted(
        {0.0, total_length}
        | {row["station_start_m"] for row in stations}
        | {row["station_end_m"] for row in stations}
    )
    valves: list[dict[str, Any]] = []
    pump = {
        "station_m": pump_station,
        "elevation_m": pump_elevation,
        "side": side,
        "monitored_pressure_bar": monitored,
    }
    test_head = {
        "station_m": min(total_length, pump_station + 1.0),
        "elevation_m": elevation_at(min(total_length, pump_station + 1.0)),
        "label": "Test basligi",
        "pressure_bar": monitored,
    }

    raw_equipment = inputs.get("equipment")
    has_custom_equipment = False
    custom_equipment: list[dict[str, Any]] = []
    if isinstance(raw_equipment, list) and raw_equipment:
        for index, item in enumerate(raw_equipment, start=1):
            if not isinstance(item, dict):
                continue
            raw_kind = str(item.get("type") or item.get("kind") or "mainline").strip().lower()
            norm_type = _normalize_equipment_type(raw_kind)
            station_value = as_float(item.get("station_m"))
            if station_value is None:
                station_value = as_float(item.get("distance_m"))
            if station_value is None:
                continue
            station_value = max(0.0, min(total_length, station_value))
            elevation = as_float(item.get("elevation_m"))
            if elevation is None:
                elevation = elevation_at(station_value)
            eq_id = str(item.get("id") or f"v-{index}")
            label_val = str(item.get("label") or "").strip()
            if not label_val:
                continue
            eq_status = normalize_equipment_status(item.get("status"))
            has_custom_equipment = True
            custom_equipment.append(
                {
                    "id": eq_id,
                    "type": norm_type,
                    "label": label_val,
                    "distance_m": round(station_value, 1),
                    "elevation_m": round(elevation, 1),
                    "status": eq_status,
                }
            )
            if raw_kind in {"valve", "mainline", "vent", "drain"}:
                valves.append(
                    {
                        "id": eq_id,
                        "station_m": station_value,
                        "elevation_m": elevation,
                        "kind": raw_kind,
                        "label": label_val,
                        "state": str(item.get("state") or "unknown"),
                    }
                )
            elif norm_type == "pump":
                pump.update(
                    {
                        "station_m": station_value,
                        "elevation_m": elevation,
                        "side": "start" if station_value <= total_length / 2 else "end",
                    }
                )
            elif norm_type == "test-head":
                test_head.update(
                    {
                        "station_m": station_value,
                        "elevation_m": elevation,
                        "label": str(item.get("label") or "Test basligi"),
                    }
                )

    if not has_custom_equipment:
        warnings.append(APPROXIMATE_EQUIPMENT_WARNING)

    if not valves:
        for index, station_value in enumerate(boundary_stations, start=1):
            if station_value == 0.0:
                label = "Baslangic vanasi"
            elif station_value == total_length:
                label = "Bitis vanasi"
            else:
                label = f"Segment siniri {station_value:.0f} m"
            valves.append(
                {
                    "id": f"v-{index}",
                    "station_m": station_value,
                    "elevation_m": elevation_at(station_value),
                    "kind": "mainline",
                    "label": label,
                    "state": "open",
                }
            )

    pig, pig_warnings = _pig_payload(inputs or {})
    warnings.extend(pig_warnings)
    if total_length > 0:
        pig["station_m"] = float(pig.get("station_m") or 0.0) % total_length

    sample_stations = sorted(set(boundary_stations) | {total_length})
    sampled_pressures = [
        value
        for value in (pressure_at(station) for station in sample_stations)
        if value is not None
    ]
    sampled_utilization = [
        row["utilization"] for row in segment_rows if row["utilization"] is not None
    ]
    if negative_clipped:
        warnings.append(NEGATIVE_PRESSURE_WARNING)

    elevations = [row["elevation_start_m"] for row in segment_rows] + [
        row["elevation_end_m"] for row in segment_rows
    ]
    if profile_points:
        elevations.extend(point["elevation_m"] for point in profile_points)

    warnings = list(dict.fromkeys(warnings))
    totals = {
        "total_length_m": float(
            pipe.total_length_m if hasattr(pipe, "total_length_m") else pipe.length_m
        ),
        "internal_volume_m3": float(pipe.internal_volume_m3),
        "internal_radius_mm": float(pipe.internal_radius_mm),
        "elasticity_term": float(pipe.elasticity_term),
    }

    from .plan_profile import format_kp, parse_kp_meters

    plan_points: list[list[float]] = []
    raw_plan_items: list[tuple[float, float, float]] = []
    for item in (inputs or {}).get("profile_points") or []:
        if not isinstance(item, dict):
            continue
        st = as_float(item.get("station_m"))
        px = as_float(item.get("plan_x_m"))
        pz = as_float(item.get("plan_z_m"))
        if (
            st is not None
            and px is not None
            and pz is not None
            and math.isfinite(px)
            and math.isfinite(pz)
        ):
            raw_plan_items.append(
                (round(max(0.0, min(total_length, st)), 2), round(px, 3), round(pz, 3))
            )
    if len(raw_plan_items) >= 2:
        dedup_plan: list[tuple[float, float, float]] = []
        for d, x, z in sorted(raw_plan_items, key=lambda pt: pt[0]):
            if not dedup_plan or abs(d - dedup_plan[-1][0]) > 0.5:
                dedup_plan.append((d, x, z))
            else:
                dedup_plan[-1] = (d, x, z)
        if len(dedup_plan) >= 2:
            plan_points = [[d, x, z] for d, x, z in dedup_plan]

    meta = inputs.get("section_meta") or {}
    start_kp_m = parse_kp_meters(meta.get("start_kp"))
    single_landmarks: list[dict[str, Any]] = []
    _append_section_landmarks(
        single_landmarks,
        [],
        raw_lms_val=inputs.get("landmarks"),
        offset_m=0.0,
        sec_len=total_length,
        elevation_at=elevation_at,
        start_kp_m=start_kp_m,
        format_kp_fn=format_kp,
    )

    return {
        "schema_version": SCENE_SCHEMA_VERSION,
        "units": {"length": "m", "elevation": "m", "pressure": "bar", "diameter": "mm"},
        "extent": {
            "station_start_m": 0.0,
            "station_end_m": total_length,
            "elevation_min_m": min(elevations) if elevations else 0.0,
            "elevation_max_m": max(elevations) if elevations else 0.0,
            "bounding_radius_m": max(total_length / 2.0, 1.0),
        },
        "profile": profile_points,
        "segments": segment_rows,
        "equipment": {
            "valves": valves,
            "pump": pump,
            "test_head": test_head,
            "pig": pig,
        },
        "custom_equipment": custom_equipment,
        "landmarks": single_landmarks,
        "start_kp_m": start_kp_m,
        "ranges": {
            "pressure_bar": {
                "min": min(sampled_pressures) if sampled_pressures else 0.0,
                "max": max(sampled_pressures) if sampled_pressures else 0.0,
            },
            "utilization": {
                "min": min(sampled_utilization) if sampled_utilization else 0.0,
                "max": max(sampled_utilization) if sampled_utilization else 0.0,
            },
        },
        "layers": [
            "ground",
            "pipe",
            "valves",
            "pump",
            "test_head",
            "pig",
            "elevation_profile",
            "pressure_colors",
            "labels",
        ],
        "warnings": warnings,
        "approximate_profile": approximate,
        "is_custom_equipment": has_custom_equipment,
        "profile_points": profile_points,
        "plan_points": plan_points,
        "totals": totals,
        "generated_at": iso_z(utcnow()),
        "vertical_exaggeration": 3.0,
    }


def _natural_section_sort_key(sec_no: str) -> tuple[int, str]:
    import re

    m = re.search(r"\d+", sec_no or "")
    return (int(m.group(0)) if m else 999999, (sec_no or "").upper())


def _thin_points(
    points: list[tuple[float, float]],
    max_points: int,
    *,
    required_xs: set[float] | None = None,
) -> list[tuple[float, float]]:
    """Şekil koruyan öncelikli Ramer-Douglas-Peucker nokta sadeleştirmesi.

    Başlangıç/bitiş, mutlak tepe/vadi ve istenen zorunlu istasyonları her zaman korur;
    kalan nokta bütçesini X-Y ölçeği normalize edilmiş dikey sapması en büyük kırılma
    noktalarına ayırır.
    """
    if len(points) <= max_points or max_points < 4:
        return points
    min_idx = min(range(len(points)), key=lambda idx: points[idx][1])
    max_idx = max(range(len(points)), key=lambda idx: points[idx][1])
    keep: set[int] = {0, len(points) - 1, min_idx, max_idx}
    if required_xs:
        for idx, (x, _y) in enumerate(points):
            if any(abs(x - rx) <= 1.0 for rx in required_xs):
                keep.add(idx)

    if len(keep) >= max_points:
        anchors = {0, len(points) - 1, min_idx, max_idx}
        extras = sorted(keep - anchors)
        budget = max(0, max_points - len(anchors))
        if len(extras) > budget and budget > 0:
            step = len(extras) / budget
            sampled_extras = {extras[min(len(extras) - 1, int(i * step))] for i in range(budget)}
        else:
            sampled_extras = set(extras[:budget])
        return [points[idx] for idx in sorted(anchors | sampled_extras)]

    x_span = max(1e-6, points[-1][0] - points[0][0])
    y_span = max(1e-6, points[max_idx][1] - points[min_idx][1])

    def _perp_dist(idx: int, i0: int, i1: int) -> float:
        x0, y0 = points[i0][0] / x_span, points[i0][1] / y_span
        x1, y1 = points[i1][0] / x_span, points[i1][1] / y_span
        px, py = points[idx][0] / x_span, points[idx][1] / y_span
        dx = x1 - x0
        dy = y1 - y0
        denom = (dx * dx + dy * dy) ** 0.5
        if denom <= 1e-12:
            return ((px - x0) ** 2 + (py - y0) ** 2) ** 0.5
        return abs(dy * px - dx * py + x1 * y0 - y1 * x0) / denom

    while len(keep) < max_points:
        sorted_keep = sorted(keep)
        best_idx: int | None = None
        best_dist = -1.0
        for i0, i1 in zip(sorted_keep, sorted_keep[1:]):
            if i1 - i0 <= 1:
                continue
            for idx in range(i0 + 1, i1):
                dist = _perp_dist(idx, i0, i1)
                if dist > best_dist:
                    best_dist = dist
                    best_idx = idx
        if best_idx is None or best_dist <= 1e-9:
            break
        keep.add(best_idx)

    return [points[idx] for idx in sorted(keep)][:max_points]


_GRADE_SMYS_MPA: dict[str, float] = {
    "A25": 172.0,
    "A": 207.0,
    "B": 241.0,
    "X42": 290.0,
    "X46": 317.0,
    "X52": 359.0,
    "X56": 386.0,
    "X60": 414.0,
    "X65": 448.0,
    "X70": 483.0,
    "X80": 552.0,
}


def _grade_to_smys(grade: str | None) -> float | None:
    if not grade:
        return None
    norm = grade.strip().upper().replace("API 5L ", "").replace("PSL2", "").strip()
    if norm in _GRADE_SMYS_MPA:
        return _GRADE_SMYS_MPA[norm]
    for key, val in _GRADE_SMYS_MPA.items():
        if key in norm:
            return val
    return None


def _build_master_alignment_scene(
    project: Any,
    master: dict[str, Any],
    format_kp: Callable[[float], str],
) -> dict[str, Any] | None:
    """Projede henüz kesit yoksa master_alignment referansından 2D/3D önizleme sahnesi üretir."""
    raw_pts = master.get("profile_points")
    if not isinstance(raw_pts, list) or len(raw_pts) < 2:
        return None

    global_pts: list[tuple[float, float]] = []
    global_plan: list[tuple[float, float, float]] = []
    for item in raw_pts:
        if not isinstance(item, dict):
            continue
        sm = as_float(item.get("kp_m"))
        if sm is None:
            sm = as_float(item.get("station_m"))
        el = as_float(item.get("elevation_m"))
        if sm is None or el is None or not (math.isfinite(sm) and math.isfinite(el)):
            continue
        global_pts.append((sm, el))
        px = as_float(item.get("plan_x_m"))
        pz = as_float(item.get("plan_z_m"))
        if px is not None and pz is not None and math.isfinite(px) and math.isfinite(pz):
            global_plan.append((sm, px, pz))

    if len(global_pts) < 2:
        return None

    global_pts.sort(key=lambda pt: pt[0])
    dedup_pts: list[tuple[float, float]] = []
    for sm, el in global_pts:
        if not dedup_pts or abs(sm - dedup_pts[-1][0]) > 0.5:
            dedup_pts.append((sm, round(el, 2)))
        else:
            dedup_pts[-1] = (sm, round(el, 2))
    if len(dedup_pts) < 2:
        return None

    origin_kp_m = dedup_pts[0][0]
    total_length_m = round(dedup_pts[-1][0] - origin_kp_m, 2)
    if total_length_m <= 0.0:
        return None

    rel_pts: list[tuple[float, float]] = [(round(sm - origin_kp_m, 2), el) for sm, el in dedup_pts]

    raw_pipe_meta = master.get("pipe_meta")
    pipe_meta: dict[str, Any] = raw_pipe_meta if isinstance(raw_pipe_meta, dict) else {}
    default_od = as_positive_float(pipe_meta.get("outside_diameter_mm")) or 1016.0
    default_wt = as_positive_float(pipe_meta.get("wall_thickness_mm"))
    default_pressure = as_positive_float(pipe_meta.get("design_pressure_bar"))
    default_grade = str(pipe_meta.get("material_grade") or "")
    default_smys = as_positive_float(pipe_meta.get("smys_mpa")) or _grade_to_smys(default_grade)
    limit_100_default = (
        round((20.0 * default_smys * default_wt) / default_od, 2)
        if default_smys and default_wt and default_od > 0
        else None
    )

    required_xs: set[float] = {0.0, total_length_m}
    raw_wt_in = master.get("wt_segments")
    raw_wt = raw_wt_in if isinstance(raw_wt_in, list) else []
    parsed_wt: list[tuple[float, float, float]] = []
    for seg in raw_wt:
        if not isinstance(seg, dict):
            continue
        s_m = as_float(seg.get("start_kp_m"))
        if s_m is None:
            s_m = as_float(seg.get("start_m"))
        e_m = as_float(seg.get("end_kp_m"))
        if e_m is None:
            e_m = as_float(seg.get("end_m"))
        wt_val = as_positive_float(seg.get("wall_thickness_mm"))
        if s_m is None or e_m is None or wt_val is None or e_m <= s_m + 0.5:
            continue
        rs = round(max(0.0, s_m - origin_kp_m), 2)
        re_ = round(min(total_length_m, e_m - origin_kp_m), 2)
        if re_ > rs + 0.5:
            parsed_wt.append((rs, re_, round(wt_val, 2)))
            required_xs.add(rs)
            required_xs.add(re_)

    thinned_profile = _thin_points(rel_pts, 450, required_xs=required_xs)
    elevation_at = _elevation_interpolator(thinned_profile or rel_pts)

    segments: list[dict[str, Any]] = []
    if parsed_wt:
        parsed_wt.sort(key=lambda it: it[0])
        for idx, (rs, re_, wt_val) in enumerate(parsed_wt, start=1):
            seg_limit = (
                round((20.0 * default_smys * wt_val) / default_od, 2)
                if default_smys and default_od > 0
                else None
            )
            segments.append(
                {
                    "id": f"master-seg-{idx}",
                    "session_id": None,
                    "section_id": "master-alignment",
                    "section_no": "Ana Güzergâh",
                    "label": f"Ana Güzergâh · KP {format_kp(origin_kp_m + rs)}–{format_kp(origin_kp_m + re_)}",
                    "status": "pending",
                    "start_m": rs,
                    "end_m": re_,
                    "start_elevation_m": round(elevation_at(rs), 2),
                    "end_elevation_m": round(elevation_at(re_), 2),
                    "outside_diameter_mm": default_od,
                    "wall_thickness_mm": wt_val,
                    "smys_mpa": default_smys,
                    "pressure_at_100_smys_bar": seg_limit,
                    "grade": default_grade,
                    "od_mm": default_od,
                    "wt_mm": wt_val,
                    "pressure_bar": default_pressure,
                    "material_grade": default_grade,
                }
            )
    else:
        segments.append(
            {
                "id": "master-seg-1",
                "session_id": None,
                "section_id": "master-alignment",
                "section_no": "Ana Güzergâh",
                "label": f"Ana Güzergâh · KP {format_kp(origin_kp_m)}–{format_kp(origin_kp_m + total_length_m)}",
                "status": "pending",
                "start_m": 0.0,
                "end_m": total_length_m,
                "start_elevation_m": round(elevation_at(0.0), 2),
                "end_elevation_m": round(elevation_at(total_length_m), 2),
                "outside_diameter_mm": default_od,
                "wall_thickness_mm": default_wt,
                "smys_mpa": default_smys,
                "pressure_at_100_smys_bar": limit_100_default,
                "grade": default_grade,
                "od_mm": default_od,
                "wt_mm": default_wt,
                "pressure_bar": default_pressure,
                "material_grade": default_grade,
            }
        )

    thinned_plan_points: list[list[float]] = []
    if len(global_plan) >= 2:
        global_plan.sort(key=lambda pt: pt[0])
        rel_plan = [
            (round(sm - origin_kp_m, 2), round(px, 3), round(pz, 3)) for sm, px, pz in global_plan
        ]
        if len(rel_plan) <= 450:
            thinned_plan_points = [[d, x, z] for d, x, z in rel_plan]
        else:
            step = (len(rel_plan) - 1) / 449.0
            idxs = sorted({0, len(rel_plan) - 1, *(int(round(i * step)) for i in range(450))})
            thinned_plan_points = [[rel_plan[i][0], rel_plan[i][1], rel_plan[i][2]] for i in idxs]

    landmarks: list[dict[str, Any]] = []
    raw_lms_in = master.get("landmarks")
    raw_lms = raw_lms_in if isinstance(raw_lms_in, list) else []
    for lm_idx, lm in enumerate(raw_lms, start=1):
        if not isinstance(lm, dict):
            continue
        lm_kp = as_float(lm.get("kp_m"))
        if lm_kp is None:
            lm_kp = as_float(lm.get("station_m"))
        if lm_kp is None:
            continue
        dist_m = round(lm_kp - origin_kp_m, 2)
        if dist_m < -5.0 or dist_m > total_length_m + 5.0:
            continue
        clamped_d = max(0.0, min(total_length_m, dist_m))
        lm_el = as_float(lm.get("elevation_m"))
        landmarks.append(
            {
                "id": str(lm.get("id") or f"master-lm-{lm_idx}"),
                "kind": str(lm.get("kind") or "point"),
                "label": str(lm.get("label") or ""),
                "distance_m": clamped_d,
                "elevation_m": round(lm_el if lm_el is not None else elevation_at(clamped_d), 2),
                "kp": str(lm.get("kp") or format_kp(origin_kp_m + clamped_d)),
                "protection_type": str(lm.get("protection_type") or ""),
                "span_m": as_float(lm.get("span_m")),
                "section_no": "Ana Güzergâh",
            }
        )

    equipment: list[dict[str, Any]] = []
    if len(thinned_profile) >= 3:
        max_pt = max(thinned_profile, key=lambda pt: pt[1])
        min_pt = min(thinned_profile, key=lambda pt: pt[1])
        if 40.0 < max_pt[0] < total_length_m - 40.0:
            equipment.append(
                {
                    "id": "eq-global-summit",
                    "type": "gauge",
                    "label": f"Zirve · {max_pt[1]:.1f} m (KP {format_kp(origin_kp_m + max_pt[0])})",
                    "distance_m": round(max_pt[0], 1),
                    "elevation_m": round(max_pt[1], 1),
                    "status": "warning",
                }
            )
        if 40.0 < min_pt[0] < total_length_m - 40.0 and abs(min_pt[0] - max_pt[0]) > 40.0:
            equipment.append(
                {
                    "id": "eq-global-lowpoint",
                    "type": "gauge",
                    "label": f"Maks. Statik Yük · {min_pt[1]:.1f} m (KP {format_kp(origin_kp_m + min_pt[0])})",
                    "distance_m": round(min_pt[0], 1),
                    "elevation_m": round(min_pt[1], 1),
                    "status": "pass",
                }
            )

    payload: dict[str, Any] = {
        "project_id": project.id,
        "project_name": project.name,
        "section_count": 0,
        "total_length_m": total_length_m,
        "continuity_ok": True,
        "segments": segments,
        "equipment": equipment,
        "profile_points": [[pt[0], pt[1]] for pt in thinned_profile],
        "plan_points": thinned_plan_points,
        "landmarks": landmarks,
        "start_kp_m": origin_kp_m,
        "is_survey_profile": True,
        "is_custom_equipment": False,
        "master_alignment_preview": True,
        "warnings": [
            "Ana güzergâh referansı yüklendi; test bölümleri veya test raporları eklendikçe kesit bazlı KP ve yükseklik kontrolü yapılacaktır."
        ],
        "sections": [],
    }
    if default_pressure is not None:
        payload["pressure_min_bar"] = default_pressure
        payload["pressure_max_bar"] = default_pressure
    return payload


def build_project_scene(
    db: Any,
    project_id: str,
    workspace_hash: str,
) -> dict[str, Any]:
    """Projedeki tüm test bölümlerini (ve ayrı pafta profillerini) tek birleşik 3D sahnede toplar."""
    import re

    from sqlalchemy import select

    from ..models import HydroSession
    from . import projects as project_service
    from .plan_profile import format_kp, parse_kp_meters

    project = project_service.get_project(db, project_id, workspace_hash)
    rows = (
        db.execute(
            select(HydroSession).where(
                HydroSession.project_id == project.id,
                HydroSession.workspace_id_hash == workspace_hash,
                HydroSession.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )

    if not rows:
        defaults = project.defaults if isinstance(project.defaults, dict) else {}
        master = defaults.get("master_alignment") if isinstance(defaults, dict) else None
        if isinstance(master, dict) and isinstance(master.get("profile_points"), list):
            preview = _build_master_alignment_scene(project, master, format_kp)
            if preview is not None:
                return preview
        return {
            "project_id": project.id,
            "project_name": project.name,
            "section_count": 0,
            "total_length_m": 0.0,
            "continuity_ok": True,
            "segments": [],
            "equipment": [],
            "profile_points": [],
            "landmarks": [],
            "start_kp_m": None,
            "is_survey_profile": False,
            "warnings": ["Projede henüz kayıtlı test bölümü bulunmuyor."],
            "sections": [],
        }

    records: list[dict[str, Any]] = []
    for idx, sess in enumerate(rows, start=1):
        inputs: dict[str, Any] = sess.inputs if isinstance(sess.inputs, dict) else {}
        raw_meta = inputs.get("section_meta")
        meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        raw_geom = inputs.get("geometry")
        geom: dict[str, Any] = raw_geom if isinstance(raw_geom, dict) else {}
        raw_sp = inputs.get("section_profile")
        sp: dict[str, Any] = raw_sp if isinstance(raw_sp, dict) else {}
        raw_segs_val = inputs.get("segments")
        raw_segs: list[Any] = raw_segs_val if isinstance(raw_segs_val, list) else []

        sec_no = (
            str(meta.get("section_no") or "").strip()
            or str(sess.name or "").split("·")[0].strip()
            or f"K-{idx:02d}"
        )
        start_kp_m = parse_kp_meters(meta.get("start_kp"))
        end_kp_m = parse_kp_meters(meta.get("end_kp"))
        loc_str = str(meta.get("location") or "")
        if (start_kp_m is None or end_kp_m is None) and loc_str:
            kp_tokens = re.findall(r"\d+\s*\+\s*\d+(?:[.,]\d+)?", loc_str)
            if len(kp_tokens) >= 2:
                if start_kp_m is None:
                    start_kp_m = parse_kp_meters(kp_tokens[0])
                if end_kp_m is None:
                    end_kp_m = parse_kp_meters(kp_tokens[1])

        od_mm = as_positive_float(geom.get("outside_diameter_mm"))
        wt_mm = as_positive_float(geom.get("wall_thickness_mm"))
        for item in raw_segs:
            if not isinstance(item, dict):
                continue
            if od_mm is None:
                od_mm = as_positive_float(item.get("outside_diameter_mm"))
            if wt_mm is None:
                wt_mm = as_positive_float(item.get("wall_thickness_mm"))
            if od_mm is not None and wt_mm is not None:
                break
        fallback_od = od_mm if od_mm is not None else 406.4
        fallback_wt = wt_mm if wt_mm is not None else 8.74

        seg_len_sum = 0.0
        raw_seg_items: list[dict[str, Any]] = []
        for item in raw_segs:
            if not isinstance(item, dict):
                continue
            s_od = as_positive_float(item.get("outside_diameter_mm")) or fallback_od
            s_wt = as_positive_float(item.get("wall_thickness_mm")) or fallback_wt
            l_val = as_positive_float(item.get("length_m"))
            if l_val is not None:
                seg_len_sum += l_val
                s_smys = as_positive_float(item.get("smys_mpa"))
                raw_grade = item.get("material_grade")
                s_grade = raw_grade.strip() or None if isinstance(raw_grade, str) else None
                raw_start = item.get("start_station_m")
                s_start = None if isinstance(raw_start, bool) else as_float(raw_start)
                raw_seg_items.append(
                    {
                        "od_mm": s_od,
                        "wt_mm": s_wt,
                        "length_m": l_val,
                        "start_station_m": s_start,
                        "smys_mpa": s_smys,
                        "material_grade": s_grade,
                    }
                )

        has_valid_kp = start_kp_m is not None and end_kp_m is not None and end_kp_m > start_kp_m
        geom_len = as_positive_float(geom.get("length_m"))
        if has_valid_kp:
            assert start_kp_m is not None and end_kp_m is not None
            sec_len = round(end_kp_m - start_kp_m, 2)
        elif geom_len is not None:
            sec_len = round(geom_len, 2)
        elif seg_len_sum > 0:
            sec_len = round(seg_len_sum, 2)
        else:
            sec_len = 1000.0

        seg_spans: list[dict[str, Any]] = []
        if raw_seg_items and seg_len_sum > 0:
            has_explicit_station = any(it["start_station_m"] is not None for it in raw_seg_items)
            scale = 1.0 if has_explicit_station else (sec_len / seg_len_sum)
            cursor_local = 0.0
            for item_idx, seg_it in enumerate(raw_seg_items):
                seg_start = (
                    max(0.0, min(sec_len, seg_it["start_station_m"]))
                    if seg_it["start_station_m"] is not None
                    else cursor_local
                )
                seg_end = (
                    sec_len
                    if (not has_explicit_station and item_idx == len(raw_seg_items) - 1)
                    else min(sec_len, seg_start + seg_it["length_m"] * scale)
                )
                if seg_end > seg_start:
                    seg_spans.append({**seg_it, "start_m": seg_start, "end_m": seg_end})
                cursor_local = seg_end

        records.append(
            {
                "session": sess,
                "inputs": inputs,
                "meta": meta,
                "sp": sp,
                "sec_no": sec_no,
                "has_valid_kp": has_valid_kp,
                "start_kp_m": start_kp_m if has_valid_kp else None,
                "end_kp_m": end_kp_m if has_valid_kp else None,
                "start_kp": format_kp(start_kp_m)
                if has_valid_kp
                else str(meta.get("start_kp") or ""),
                "end_kp": format_kp(end_kp_m) if has_valid_kp else str(meta.get("end_kp") or ""),
                "sec_len": sec_len,
                "od_mm": fallback_od,
                "wt_mm": fallback_wt,
                "seg_spans": seg_spans,
            }
        )

    def _order_key(rec: dict[str, Any]) -> tuple[Any, ...]:
        s_m = rec["start_kp_m"]
        e_m = rec["end_kp_m"]
        if rec["has_valid_kp"] and s_m is not None:
            return (0, float(s_m), float(e_m if e_m is not None else s_m), "")
        nat, norm = _natural_section_sort_key(rec["sec_no"])
        created = getattr(rec["session"], "created_at", None)
        return (1, float(nat), 0.0, f"{norm}-{created or ''}")

    records.sort(key=_order_key)

    origin_kp_m: float | None = records[0]["start_kp_m"]
    cursor_m = 0.0
    continuity_ok = True
    warnings: list[str] = []

    for idx, rec in enumerate(records):
        s_kp = rec["start_kp_m"]
        sec_no = rec["sec_no"]
        if (
            rec["has_valid_kp"]
            and origin_kp_m is not None
            and s_kp is not None
            and s_kp >= origin_kp_m - 0.5
        ):
            offset_m = round(max(0.0, s_kp - origin_kp_m), 2)
            if idx > 0:
                delta_m = round(offset_m - cursor_m, 1)
                prev_no = records[idx - 1]["sec_no"]
                if delta_m > 1.0:
                    continuity_ok = False
                    warnings.append(
                        f"{prev_no} ile {sec_no} arasında +{int(round(delta_m))} m KP boşluğu var."
                    )
                elif delta_m < -1.0:
                    continuity_ok = False
                    warnings.append(
                        f"{prev_no} ile {sec_no} arasında {int(round(abs(delta_m)))} m KP bindirmesi var."
                    )
        else:
            offset_m = round(cursor_m, 2)
            if idx > 0 or origin_kp_m is not None or not rec["has_valid_kp"]:
                continuity_ok = False
                if s_kp is None:
                    warnings.append(f"{sec_no} için tam KP aralığı eksik; sıraya eklendi.")
                else:
                    warnings.append(
                        f"{sec_no} başlangıç KP ({rec['start_kp']}) proje başlangıcından küçük olduğu için sıraya eklendi."
                    )
        end_offset_m = round(offset_m + rec["sec_len"], 2)
        rec["offset_m"] = offset_m
        rec["end_offset_m"] = end_offset_m
        cursor_m = max(cursor_m, end_offset_m)

    total_length_m = round(cursor_m, 2)
    density = _density()
    survey_section_count = 0
    equipment_section_count = 0
    global_profile_points: list[tuple[float, float]] = []
    global_plan_points: list[tuple[float, float, float]] = []
    prev_plan_end: tuple[float, float] | None = None
    boundary_xs: set[float] = set()
    segments: list[dict[str, Any]] = []
    equipment: list[dict[str, Any]] = []
    boundary_valves: list[dict[str, Any]] = []
    custom_equipment: list[dict[str, Any]] = []
    seen_equipment_ids: set[str] = set()
    landmarks: list[dict[str, Any]] = []
    seen_landmarks: list[tuple[float, str, str]] = []
    sections_summary: list[dict[str, Any]] = []
    prev_end_el: float = 0.0

    for idx, rec in enumerate(records):
        sess = rec["session"]
        inputs = rec["inputs"]
        sp = rec["sp"]
        sec_len = rec["sec_len"]
        offset_m = rec["offset_m"]
        end_offset_m = rec["end_offset_m"]
        boundary_xs.add(offset_m)
        boundary_xs.add(end_offset_m)

        # Yerel kot profili ve (varsa) yatay kurp plan koordinatları
        raw_pts = inputs.get("profile_points")
        local_pts: list[tuple[float, float]] = []
        local_plan_pts: list[tuple[float, float, float]] = []
        if isinstance(raw_pts, list) and raw_pts:
            parsed_pts: list[tuple[float, float]] = []
            parsed_plan: list[tuple[float, float, float]] = []
            for item in raw_pts:
                if not isinstance(item, dict):
                    continue
                sx = as_float(item.get("station_m"))
                sy = as_float(item.get("elevation_m"))
                if sx is None or sy is None:
                    continue
                clamped_x = round(max(0.0, min(sec_len, sx)), 2)
                parsed_pts.append((clamped_x, round(sy, 2)))
                px_val = as_float(item.get("plan_x_m"))
                pz_val = as_float(item.get("plan_z_m"))
                if (
                    px_val is not None
                    and pz_val is not None
                    and math.isfinite(px_val)
                    and math.isfinite(pz_val)
                ):
                    parsed_plan.append((clamped_x, round(px_val, 3), round(pz_val, 3)))
            parsed_pts.sort(key=lambda pt: pt[0])
            for px, py in parsed_pts:
                if not local_pts or abs(px - local_pts[-1][0]) > 0.5:
                    local_pts.append((px, py))
                else:
                    local_pts[-1] = (px, py)
            parsed_plan.sort(key=lambda pt: pt[0])
            for pst, px_m, pz_m in parsed_plan:
                if not local_plan_pts or abs(pst - local_plan_pts[-1][0]) > 0.5:
                    local_plan_pts.append((pst, px_m, pz_m))
                else:
                    local_plan_pts[-1] = (pst, px_m, pz_m)
        if len(local_plan_pts) >= 2:
            p0_x, p0_z = local_plan_pts[0][1], local_plan_pts[0][2]
            is_local_origin = abs(p0_x) < 1.0 and abs(p0_z) < 1.0
            shift_x = (
                (prev_plan_end[0] - p0_x)
                if (prev_plan_end is not None and is_local_origin)
                else 0.0
            )
            shift_z = (
                (prev_plan_end[1] - p0_z)
                if (prev_plan_end is not None and is_local_origin)
                else 0.0
            )
            for pst, px_m, pz_m in local_plan_pts:
                gd = round(offset_m + pst, 2)
                sx_m = round(px_m + shift_x, 3)
                sz_m = round(pz_m + shift_z, 3)
                if not global_plan_points or abs(gd - global_plan_points[-1][0]) > 0.5:
                    global_plan_points.append((gd, sx_m, sz_m))
                else:
                    global_plan_points[-1] = (gd, sx_m, sz_m)
            prev_plan_end = (global_plan_points[-1][1], global_plan_points[-1][2])
        elif prev_plan_end is not None:
            prev_plan_end = (prev_plan_end[0] + sec_len, prev_plan_end[1])
        has_local_survey = len(local_pts) >= 2
        if has_local_survey:
            survey_section_count += 1
            if local_pts[0][0] > 0.0:
                local_pts.insert(0, (0.0, local_pts[0][1]))
            if local_pts[-1][0] < sec_len:
                local_pts.append((sec_len, local_pts[-1][1]))
        else:
            lowest_el = as_float(sp.get("lowest_elevation_m"))
            highest_el = as_float(sp.get("highest_elevation_m"))
            start_el = as_float(sp.get("start_elevation_m"))
            end_el = as_float(sp.get("end_elevation_m"))
            if start_el is None:
                start_el = lowest_el if lowest_el is not None else prev_end_el
            if end_el is None:
                end_el = highest_el if highest_el is not None else start_el
            if highest_el is None:
                highest_el = max(start_el, end_el)
            if lowest_el is None:
                lowest_el = min(start_el, end_el)
            raw_approx = [
                (0.0, round(start_el, 2)),
                (round(sec_len * 0.33, 2), round(highest_el, 2)),
                (round(sec_len * 0.68, 2), round(lowest_el, 2)),
                (sec_len, round(end_el, 2)),
            ]
            local_pts = []
            for px, py in sorted(raw_approx, key=lambda pt: pt[0]):
                if not local_pts or abs(px - local_pts[-1][0]) > 0.5:
                    local_pts.append((px, py))
                else:
                    local_pts[-1] = (px, py)
            if len(local_pts) < 2:
                local_pts = [(0.0, round(start_el, 2)), (sec_len, round(end_el, 2))]

        prev_end_el = local_pts[-1][1]
        for px, py in local_pts:
            gx = round(offset_m + px, 2)
            if not global_profile_points or abs(gx - global_profile_points[-1][0]) > 0.5:
                global_profile_points.append((gx, round(py, 2)))
            else:
                global_profile_points[-1] = (gx, round(py, 2))

        local_interp = _elevation_interpolator(local_pts)

        # Basınç, SMYS ve durum değerlendirmesi
        raw_field = inputs.get("field")
        field_in: dict[str, Any] = raw_field if isinstance(raw_field, dict) else {}
        raw_pres = inputs.get("pressure")
        pres_in: dict[str, Any] = raw_pres if isinstance(raw_pres, dict) else {}
        raw_air = inputs.get("air")
        air_in: dict[str, Any] = raw_air if isinstance(raw_air, dict) else {}
        base_p = as_float(field_in.get("monitored_pressure_bar"))
        if base_p is None:
            base_p = as_float(sp.get("monitored_pressure_bar"))
        if base_p is None:
            base_p = as_float(pres_in.get("pressure_bar"))
        if base_p is None:
            base_p = as_float(air_in.get("pressure_bar"))

        rec_seg_spans: list[dict[str, Any]] = rec.get("seg_spans") or []
        span_smys_vals = [
            float(span["smys_mpa"]) for span in rec_seg_spans if span.get("smys_mpa") is not None
        ]
        default_smys = (
            as_positive_float(sp.get("smys_mpa"))
            or (
                min(span_smys_vals)
                if span_smys_vals and len(span_smys_vals) == len(rec_seg_spans)
                else None
            )
            or 450.0
        )
        default_grade = str(inputs.get("material_grade") or "").strip() or None

        pump_loc = str(inputs.get("pump_location") or "")
        pump_at_end = "Bitis" in pump_loc or "Bitiş" in pump_loc
        pump_local_el = local_interp(sec_len if pump_at_end else 0.0)

        rs = sess.result_summary if isinstance(sess.result_summary, dict) else {}
        air_stat = str((rs.get("air") or {}).get("status") or "").upper()
        pres_stat = str((rs.get("pressure") or {}).get("status") or "").upper()
        if air_stat == "BASARISIZ" or pres_stat == "BASARISIZ":
            base_status = "fail"
        elif air_stat == "BASARILI" or pres_stat == "BASARILI":
            base_status = "pass"
        else:
            base_status = "pending"

        target_pts = max(6, min(48, round(180.0 * sec_len / max(total_length_m, 1.0))))
        sub_pts = _thin_points(local_pts, target_pts)
        seg_boundaries = sorted(
            {
                round(bound, 2)
                for span in rec_seg_spans
                for bound in (span["start_m"], span["end_m"])
                if 0.0 < bound < sec_len
            }
        )
        required_bps = {0.0, round(sec_len, 2), *seg_boundaries}
        bps = sorted({0.0, round(sec_len, 2), *seg_boundaries, *(pt[0] for pt in sub_pts)})
        clean_bps: list[float] = []
        for bp in bps:
            is_req = any(abs(bp - r) <= 1e-6 for r in required_bps)
            if not clean_bps:
                clean_bps.append(bp)
                continue
            prev = clean_bps[-1]
            prev_req = any(abs(prev - r) <= 1e-6 for r in required_bps)
            if bp - prev >= 0.5:
                clean_bps.append(bp)
            elif is_req and not prev_req:
                clean_bps[-1] = bp
            elif is_req and prev_req and bp > prev + 1e-6:
                clean_bps.append(bp)
        if clean_bps and clean_bps[-1] < sec_len - 1e-6:
            clean_bps.append(round(sec_len, 2))

        sec_status_worst = base_status
        for sub_idx in range(len(clean_bps) - 1):
            a = clean_bps[sub_idx]
            b = clean_bps[sub_idx + 1]
            if b - a <= 1e-6:
                continue
            mid = 0.5 * (a + b)
            matched_span = next(
                (span for span in rec_seg_spans if span["start_m"] <= mid <= span["end_m"] + 1e-6),
                rec_seg_spans[-1] if rec_seg_spans else None,
            )
            sub_od = matched_span["od_mm"] if matched_span else rec["od_mm"]
            sub_wt = matched_span["wt_mm"] if matched_span else rec["wt_mm"]
            sub_custom_smys = matched_span["smys_mpa"] if matched_span else None
            sub_smys = sub_custom_smys if sub_custom_smys is not None else default_smys
            sub_grade = (
                matched_span["material_grade"]
                if matched_span and matched_span["material_grade"]
                else (None if sub_custom_smys is not None else default_grade)
            )
            sub_limit_smys = (20.0 * sub_smys * sub_wt) / sub_od if sub_od > 0 else 0.0

            z0 = round(local_interp(a), 2)
            z1 = round(local_interp(b), 2)
            z_mid = 0.5 * (z0 + z1)

            seg_pressure: float | None = None
            utilization: float | None = None
            seg_status = base_status
            if base_p is not None and base_p > 0:
                head_bar = (
                    density
                    * GRAVITY_M_PER_S2
                    * (z_mid - pump_local_el)
                    / PRESSURE_CONVERSION_PASCAL_TO_BAR
                )
                seg_pressure = max(0.0, round(base_p - head_bar, 2))
                if sub_limit_smys > 0:
                    utilization = round(seg_pressure / sub_limit_smys, 4)
                    if utilization > 1.0:
                        seg_status = "fail"
                    elif base_status == "fail":
                        seg_status = "fail"
                    elif utilization > 0.9:
                        seg_status = "warning"
                    elif base_status == "pass":
                        seg_status = "pass"
                    else:
                        seg_status = "pass"

            if seg_status == "fail":
                sec_status_worst = "fail"
            elif seg_status == "warning" and sec_status_worst != "fail":
                sec_status_worst = "warning"
            elif seg_status == "pass" and sec_status_worst == "pending":
                sec_status_worst = "pass"

            if rec["has_valid_kp"] and rec["start_kp_m"] is not None:
                lbl = (
                    f"{rec['sec_no']} · KP {format_kp(rec['start_kp_m'] + a)}"
                    f"–{format_kp(rec['start_kp_m'] + b)}"
                )
            else:
                lbl = f"{rec['sec_no']} · #{sub_idx + 1}"

            seg_row: dict[str, Any] = {
                "id": f"proj-seg-{idx + 1}-{sub_idx + 1}",
                "session_id": sess.id,
                "section_no": rec["sec_no"],
                "label": lbl,
                "start_m": round(offset_m + a, 2),
                "end_m": round(offset_m + b, 2),
                "start_elevation_m": z0,
                "end_elevation_m": z1,
                "outside_diameter_mm": round(sub_od, 2),
                "wall_thickness_mm": round(sub_wt, 2),
                "smys_mpa": sub_smys,
                "grade": sub_grade,
                "pressure_at_100_smys_bar": round(sub_limit_smys, 2)
                if sub_limit_smys > 0
                else None,
                "status": seg_status,
            }
            if seg_pressure is not None:
                seg_row["pressure_bar"] = seg_pressure
            if utilization is not None:
                seg_row["utilization"] = utilization
            segments.append(seg_row)

        # Bölüm sınırı ekipman vanası
        if idx > 0:
            prev_no = records[idx - 1]["sec_no"]
            kp_note = f" (KP {rec['start_kp']})" if rec["has_valid_kp"] and rec["start_kp"] else ""
            boundary_valves.append(
                {
                    "id": f"eq-boundary-{idx}",
                    "type": "valve",
                    "label": f"{prev_no} → {rec['sec_no']} Sınırı{kp_note}",
                    "distance_m": round(offset_m, 1),
                    "elevation_m": round(local_interp(0.0), 1),
                    "status": "pass",
                }
            )

        # Pafta saha geçiş noktaları (landmarks)
        _append_section_landmarks(
            landmarks,
            seen_landmarks,
            raw_lms_val=inputs.get("landmarks"),
            offset_m=offset_m,
            sec_len=sec_len,
            elevation_at=local_interp,
            start_kp_m=rec["start_kp_m"] if rec["has_valid_kp"] else None,
            format_kp_fn=format_kp,
        )

        raw_eq_val = inputs.get("equipment")
        raw_eq_items: list[Any] = raw_eq_val if isinstance(raw_eq_val, list) else []
        sec_has_equipment = False
        for eq_idx, eq_item in enumerate(raw_eq_items, start=1):
            if not isinstance(eq_item, dict):
                continue
            eq_st = as_float(eq_item.get("station_m"))
            if eq_st is None:
                eq_st = as_float(eq_item.get("distance_m"))
            eq_type = normalize_equipment_type(eq_item.get("type") or eq_item.get("kind"))
            eq_lbl = str(eq_item.get("label") or "").strip()
            if eq_st is None or not eq_lbl:
                continue
            clamped_st = max(0.0, min(sec_len, eq_st))
            eq_el = as_float(eq_item.get("elevation_m"))
            if eq_el is None:
                eq_el = round(local_interp(clamped_st), 1)
            raw_id = str(eq_item.get("id") or f"eq-{rec['sec_no']}-{eq_idx}").strip()
            if not raw_id:
                raw_id = f"eq-{rec['sec_no']}-{eq_idx}"
            eq_id = raw_id
            if eq_id in seen_equipment_ids:
                eq_id = f"{sess.id[:8]}-{raw_id}"
            suffix = 2
            while eq_id in seen_equipment_ids:
                eq_id = f"{sess.id[:8]}-{raw_id}-{suffix}"
                suffix += 1
            seen_equipment_ids.add(eq_id)
            sec_has_equipment = True
            custom_equipment.append(
                {
                    "id": eq_id,
                    "type": eq_type,
                    "label": eq_lbl,
                    "distance_m": round(offset_m + clamped_st, 1),
                    "elevation_m": round(eq_el, 1),
                    "status": normalize_equipment_status(eq_item.get("status")),
                }
            )
        if sec_has_equipment:
            equipment_section_count += 1

        local_elevs = [pt[1] for pt in local_pts] if local_pts else [round(local_interp(0.0), 2)]
        sections_summary.append(
            {
                "session_id": sess.id,
                "section_no": rec["sec_no"],
                "name": sess.name,
                "start_kp": rec["start_kp"],
                "end_kp": rec["end_kp"],
                "start_m": round(offset_m, 2),
                "end_m": round(end_offset_m, 2),
                "length_m": round(rec["sec_len"], 2),
                "od_mm": round(rec["od_mm"], 2),
                "wt_mm": round(rec["wt_mm"], 2),
                "start_elevation_m": round(local_interp(0.0), 2),
                "end_elevation_m": round(local_interp(sec_len), 2),
                "min_elevation_m": round(min(local_elevs), 2),
                "max_elevation_m": round(max(local_elevs), 2),
                "status": sec_status_worst,
            }
        )

    thinned_profile = _thin_points(global_profile_points, 450, required_xs=boundary_xs)
    global_interp = _elevation_interpolator(thinned_profile)

    all_survey_profile = bool(records) and survey_section_count == len(records)
    all_custom_equipment = bool(records) and equipment_section_count == len(records)

    if all_custom_equipment:
        equipment = sorted(custom_equipment, key=lambda item: float(item["distance_m"]))
    elif equipment_section_count > 0:
        merged_eq = list(custom_equipment)
        for bv in boundary_valves:
            bv_id = str(bv["id"])
            if bv_id in seen_equipment_ids:
                bv_id = f"boundary-{bv_id}"
            seen_equipment_ids.add(bv_id)
            merged_eq.append({**bv, "id": bv_id})
        equipment = sorted(merged_eq, key=lambda item: float(item["distance_m"]))
    else:
        equipment = list(boundary_valves)
        # Başlangıç / bitiş ve ekstremum kot göstergeleri
        start_el_g = round(global_interp(0.0), 1) if thinned_profile else 0.0
        end_el_g = round(global_interp(total_length_m), 1) if thinned_profile else 0.0
        equipment.insert(
            0,
            {
                "id": "eq-pump-start",
                "type": "pump",
                "label": "Hat Başlangıcı / Pompa",
                "distance_m": 0.0,
                "elevation_m": start_el_g,
                "status": "pass",
            },
        )
        equipment.insert(
            0,
            {
                "id": "eq-launcher-start",
                "type": "pig-launcher",
                "label": "Pig Başlatıcı",
                "distance_m": 0.0,
                "elevation_m": start_el_g,
                "status": "pass",
            },
        )
        equipment.append(
            {
                "id": "eq-receiver-end",
                "type": "pig-receiver",
                "label": "Hat Sonu / Pig Alıcı",
                "distance_m": round(total_length_m, 1),
                "elevation_m": end_el_g,
                "status": "pass",
            }
        )

        if len(thinned_profile) >= 3:
            max_pt = max(thinned_profile, key=lambda pt: pt[1])
            min_pt = min(thinned_profile, key=lambda pt: pt[1])
            if 40.0 < max_pt[0] < total_length_m - 40.0:
                kp_txt = (
                    f" (KP {format_kp(origin_kp_m + max_pt[0])})" if origin_kp_m is not None else ""
                )
                equipment.append(
                    {
                        "id": "eq-global-summit",
                        "type": "gauge",
                        "label": f"Zirve · {max_pt[1]:.1f} m{kp_txt}",
                        "distance_m": round(max_pt[0], 1),
                        "elevation_m": round(max_pt[1], 1),
                        "status": "warning",
                    }
                )
            if 40.0 < min_pt[0] < total_length_m - 40.0 and abs(min_pt[0] - max_pt[0]) > 40.0:
                kp_txt = (
                    f" (KP {format_kp(origin_kp_m + min_pt[0])})" if origin_kp_m is not None else ""
                )
                equipment.append(
                    {
                        "id": "eq-global-lowpoint",
                        "type": "gauge",
                        "label": f"Maks. Statik Yük · {min_pt[1]:.1f} m{kp_txt}",
                        "distance_m": round(min_pt[0], 1),
                        "elevation_m": round(min_pt[1], 1),
                        "status": "pass",
                    }
                )

    if records:
        if survey_section_count == 0:
            warnings.append(
                "Gerçek kot profili (profile_points) girilmedi; 3D sahne 4 noktadan yaklaşık türetildi."
            )
        elif survey_section_count < len(records):
            warnings.append(
                "Bazı test bölümlerinde gerçek kot profili (profile_points) yok; eksik kesitler 4 noktadan yaklaşık türetildi."
            )
        if equipment_section_count == 0:
            warnings.append(
                "Gerçek saha ekipmanı (equipment) girilmedi; ekipman konumları varsayılan yerleşimle gösteriliyor."
            )
        elif equipment_section_count < len(records):
            warnings.append(
                "Bazı test bölümlerinde özel saha ekipmanı (equipment) yok; yalnızca tanımlı bölümlerin ekipmanları ve sınır vanaları gösteriliyor."
            )

    pressures = [
        seg["pressure_bar"] for seg in segments if isinstance(seg.get("pressure_bar"), (int, float))
    ]
    thinned_plan_points: list[list[float]] = []
    if len(global_plan_points) >= 2:
        if len(global_plan_points) <= 450:
            thinned_plan_points = [[d, x, z] for d, x, z in global_plan_points]
        else:
            step = (len(global_plan_points) - 1) / 449.0
            idxs = sorted(
                {0, len(global_plan_points) - 1, *(int(round(i * step)) for i in range(450))}
            )
            thinned_plan_points = [
                [global_plan_points[i][0], global_plan_points[i][1], global_plan_points[i][2]]
                for i in idxs
            ]

    payload: dict[str, Any] = {
        "project_id": project.id,
        "project_name": project.name,
        "section_count": len(sections_summary),
        "total_length_m": total_length_m,
        "continuity_ok": continuity_ok,
        "segments": segments,
        "equipment": equipment,
        "profile_points": [[pt[0], pt[1]] for pt in thinned_profile],
        "plan_points": thinned_plan_points,
        "landmarks": landmarks,
        "start_kp_m": origin_kp_m,
        "is_survey_profile": all_survey_profile,
        "is_custom_equipment": all_custom_equipment,
        "warnings": list(dict.fromkeys(warnings)),
        "sections": sections_summary,
    }
    if pressures:
        payload["pressure_min_bar"] = min(pressures)
        payload["pressure_max_bar"] = max(pressures)
    defaults = project.defaults if isinstance(project.defaults, dict) else {}
    master = defaults.get("master_alignment") if isinstance(defaults, dict) else None
    if isinstance(master, dict) and isinstance(master.get("profile_points"), list):
        payload = _overlay_sections_on_master_alignment(payload, master, format_kp)
    return payload


def _overlay_sections_on_master_alignment(
    payload: dict[str, Any],
    master: dict[str, Any],
    format_kp: Callable[[float], str],
) -> dict[str, Any]:
    """Master alignment iskeleti üzerine kayıtlı test bölümlerini gerçek KP konumlarıyla işler."""
    raw_pts = master.get("profile_points")
    if not isinstance(raw_pts, list) or len(raw_pts) < 2:
        return payload

    global_pts: list[tuple[float, float]] = []
    global_plan: list[tuple[float, float, float]] = []
    for item in raw_pts:
        if not isinstance(item, dict):
            continue
        sm = as_float(item.get("kp_m"))
        if sm is None:
            sm = as_float(item.get("station_m"))
        el = as_float(item.get("elevation_m"))
        if sm is None or el is None or not (math.isfinite(sm) and math.isfinite(el)):
            continue
        global_pts.append((sm, el))
        px = as_float(item.get("plan_x_m"))
        pz = as_float(item.get("plan_z_m"))
        if px is not None and pz is not None and math.isfinite(px) and math.isfinite(pz):
            global_plan.append((sm, px, pz))

    if len(global_pts) < 2:
        return payload

    global_pts.sort(key=lambda pt: pt[0])
    dedup_pts: list[tuple[float, float]] = []
    for sm, el in global_pts:
        if not dedup_pts or abs(sm - dedup_pts[-1][0]) > 0.5:
            dedup_pts.append((sm, round(el, 2)))
        else:
            dedup_pts[-1] = (sm, round(el, 2))
    if len(dedup_pts) < 2:
        return payload

    master_min_kp = dedup_pts[0][0]
    master_max_kp = dedup_pts[-1][0]
    master_len = round(master_max_kp - master_min_kp, 2)
    if master_len <= 0.0:
        return payload

    sections = payload.get("sections") or []
    old_origin_kp = as_float(payload.get("start_kp_m"))
    if old_origin_kp is None:
        return payload

    from .plan_profile import parse_kp_meters

    kp_shift = old_origin_kp - master_min_kp
    sec_intervals: list[tuple[float, float]] = []
    out_of_bounds_msgs: list[str] = []
    for sec in sections:
        s_kp = as_float(sec.get("start_kp_m"))
        if s_kp is None:
            s_kp = parse_kp_meters(sec.get("start_kp"))
        e_kp = as_float(sec.get("end_kp_m"))
        if e_kp is None:
            e_kp = parse_kp_meters(sec.get("end_kp"))
        if s_kp is None:
            sm_off = as_float(sec.get("start_m"))
            if sm_off is not None:
                s_kp = old_origin_kp + sm_off
        if e_kp is None:
            em_off = as_float(sec.get("end_m"))
            if em_off is not None:
                e_kp = old_origin_kp + em_off
        if s_kp is not None and e_kp is not None and e_kp > s_kp:
            sec_intervals.append((s_kp, e_kp))
            if s_kp < master_min_kp - 5.0 or e_kp > master_max_kp + 5.0:
                sec_lbl = str(sec.get("section_no") or "Bölüm")
                out_of_bounds_msgs.append(
                    f"{sec_lbl} ({format_kp(s_kp)}–{format_kp(e_kp)}) Ana Güzergâh sınırları "
                    f"({format_kp(master_min_kp)}–{format_kp(master_max_kp)}) dışında."
                )

    if not sec_intervals:
        return payload

    # Kapsanan aralıkları birleştir (union)
    sec_intervals.sort(key=lambda it: it[0])
    merged_covered: list[tuple[float, float]] = []
    for s_kp, e_kp in sec_intervals:
        cs = max(master_min_kp, s_kp)
        ce = min(master_max_kp, e_kp)
        if ce <= cs:
            continue
        if not merged_covered or cs > merged_covered[-1][1] + 1.0:
            merged_covered.append((cs, ce))
        else:
            merged_covered[-1] = (merged_covered[-1][0], max(merged_covered[-1][1], ce))

    covered_len = round(sum(e - s for s, e in merged_covered), 2)
    coverage_pct = round(min(100.0, (covered_len / master_len) * 100.0), 1)

    uncovered_kps: list[tuple[float, float]] = []
    cursor = master_min_kp
    for cs, ce in merged_covered:
        if cs - cursor > 1.0:
            uncovered_kps.append((cursor, cs))
        cursor = max(cursor, ce)
    if master_max_kp - cursor > 1.0:
        uncovered_kps.append((cursor, master_max_kp))

    rel_pts = [(round(sm - master_min_kp, 2), el) for sm, el in dedup_pts]
    required_xs: set[float] = {0.0, master_len}
    for s_kp, e_kp in sec_intervals:
        if master_min_kp <= s_kp <= master_max_kp:
            required_xs.add(round(s_kp - master_min_kp, 2))
        if master_min_kp <= e_kp <= master_max_kp:
            required_xs.add(round(e_kp - master_min_kp, 2))

    thinned_profile = _thin_points(rel_pts, 450, required_xs=required_xs)
    elevation_at = _elevation_interpolator(thinned_profile or rel_pts)

    # Mevcut bölüm segmentlerini ve ekipmanlarını master_min_kp eksenine hizala
    shifted_segments: list[dict[str, Any]] = []
    for seg in payload.get("segments") or []:
        s_m = as_float(seg.get("start_m"))
        e_m = as_float(seg.get("end_m"))
        if s_m is None or e_m is None:
            continue
        ns = round(max(0.0, s_m + kp_shift), 2)
        ne = round(e_m + kp_shift, 2)
        if ne <= ns:
            continue
        shifted_segments.append(
            {
                **seg,
                "start_m": ns,
                "end_m": ne,
                "start_elevation_m": round(elevation_at(ns), 2),
                "end_elevation_m": round(elevation_at(ne), 2),
            }
        )

    raw_pipe_meta = master.get("pipe_meta")
    pipe_meta: dict[str, Any] = raw_pipe_meta if isinstance(raw_pipe_meta, dict) else {}
    default_od = as_positive_float(pipe_meta.get("outside_diameter_mm")) or 1016.0
    default_wt = as_positive_float(pipe_meta.get("wall_thickness_mm"))
    default_grade = str(pipe_meta.get("material_grade") or "")

    for idx_gap, (gs, ge) in enumerate(uncovered_kps, start=1):
        rs = round(gs - master_min_kp, 2)
        re_ = round(ge - master_min_kp, 2)
        shifted_segments.append(
            {
                "id": f"master-pending-{idx_gap}",
                "session_id": None,
                "section_id": "master-pending",
                "section_no": "Test Bekliyor",
                "label": f"Test Bekliyor · KP {format_kp(gs)}–{format_kp(ge)}",
                "status": "pending",
                "start_m": rs,
                "end_m": re_,
                "start_elevation_m": round(elevation_at(rs), 2),
                "end_elevation_m": round(elevation_at(re_), 2),
                "outside_diameter_mm": default_od,
                "wall_thickness_mm": default_wt,
                "grade": default_grade,
                "od_mm": default_od,
                "wt_mm": default_wt,
                "pressure_bar": None,
                "material_grade": default_grade,
            }
        )
    shifted_segments.sort(key=lambda seg: (float(seg["start_m"]), float(seg["end_m"])))

    for sec in sections:
        os_m = as_float(sec.get("start_m"))
        oe_m = as_float(sec.get("end_m"))
        if os_m is not None:
            sec["start_m"] = round(max(0.0, os_m + kp_shift), 2)
        if oe_m is not None:
            sec["end_m"] = round(max(0.0, oe_m + kp_shift), 2)

    shifted_equipment: list[dict[str, Any]] = []
    for eq in payload.get("equipment") or []:
        dm = as_float(eq.get("distance_m"))
        if dm is None:
            shifted_equipment.append(eq)
            continue
        ndm = round(max(0.0, dm + kp_shift), 1)
        shifted_equipment.append(
            {
                **eq,
                "distance_m": ndm,
                "elevation_m": round(elevation_at(ndm), 1),
            }
        )

    thinned_plan: list[list[float]] = []
    if len(global_plan) >= 2:
        global_plan.sort(key=lambda pt: pt[0])
        rel_plan = [
            (round(sm - master_min_kp, 2), round(px, 2), round(pz, 2)) for sm, px, pz in global_plan
        ]
        if len(rel_plan) <= 450:
            thinned_plan = [[d, x, z] for d, x, z in rel_plan]
        else:
            step = (len(rel_plan) - 1) / 449.0
            idxs = sorted({0, len(rel_plan) - 1, *(int(round(i * step)) for i in range(450))})
            thinned_plan = [[rel_plan[i][0], rel_plan[i][1], rel_plan[i][2]] for i in idxs]

    merged_landmarks: list[dict[str, Any]] = []
    seen_lm_keys: set[tuple[int, str]] = set()
    for lm in payload.get("landmarks") or []:
        dm = as_float(lm.get("distance_m"))
        if dm is None:
            continue
        ndm = round(max(0.0, dm + kp_shift), 1)
        key = (round(ndm), str(lm.get("label") or "").strip().lower())
        if key not in seen_lm_keys:
            seen_lm_keys.add(key)
            merged_landmarks.append(
                {**lm, "distance_m": ndm, "elevation_m": round(elevation_at(ndm), 1)}
            )
    raw_master_lms = master.get("landmarks")
    if isinstance(raw_master_lms, list):
        for lm in raw_master_lms:
            if not isinstance(lm, dict):
                continue
            kp_m = as_float(lm.get("kp_m"))
            if kp_m is None:
                kp_m = as_float(lm.get("station_m"))
            if kp_m is None or kp_m < master_min_kp - 1.0 or kp_m > master_max_kp + 1.0:
                continue
            ndm = round(max(0.0, kp_m - master_min_kp), 1)
            label = str(lm.get("label") or "").strip()
            key = (round(ndm), label.lower())
            if key in seen_lm_keys:
                continue
            seen_lm_keys.add(key)
            merged_landmarks.append(
                {
                    "id": f"master-lm-{len(merged_landmarks) + 1}",
                    "kind": str(lm.get("kind") or "crossing"),
                    "label": label or "Geçiş",
                    "distance_m": ndm,
                    "elevation_m": round(elevation_at(ndm), 1),
                    "kp": str(lm.get("kp") or format_kp(kp_m)),
                    "protection_type": str(lm.get("protection_type") or ""),
                    "span_m": as_float(lm.get("span_m")),
                }
            )
    merged_landmarks.sort(key=lambda item: float(item["distance_m"]))

    min_sec_kp = min(s for s, _ in sec_intervals)
    max_sec_kp = max(e for _, e in sec_intervals)
    start_kp_matched = abs(min_sec_kp - master_min_kp) <= 5.0
    end_kp_matched = abs(max_sec_kp - master_max_kp) <= 5.0

    warnings = list(payload.get("warnings") or [])
    warnings.extend(out_of_bounds_msgs)

    payload["start_kp_m"] = master_min_kp
    payload["total_length_m"] = master_len
    payload["segments"] = shifted_segments
    payload["equipment"] = shifted_equipment
    payload["profile_points"] = [[pt[0], pt[1]] for pt in thinned_profile]
    if thinned_plan:
        payload["plan_points"] = thinned_plan
    payload["landmarks"] = merged_landmarks
    payload["is_survey_profile"] = True
    payload["master_alignment_overlay"] = True
    payload["master_coverage"] = {
        "master_start_kp": format_kp(master_min_kp),
        "master_end_kp": format_kp(master_max_kp),
        "master_length_m": master_len,
        "covered_length_m": covered_len,
        "coverage_pct": coverage_pct,
        "uncovered_spans": [
            {
                "start_kp": format_kp(gs),
                "end_kp": format_kp(ge),
                "length_m": round(ge - gs, 2),
            }
            for gs, ge in uncovered_kps
        ],
        "start_kp_matched": start_kp_matched,
        "end_kp_matched": end_kp_matched,
        "complete": len(uncovered_kps) == 0 and start_kp_matched and end_kp_matched,
    }
    payload["warnings"] = list(dict.fromkeys(warnings))
    return payload


__all__ = [
    "APPROXIMATE_EQUIPMENT_WARNING",
    "APPROXIMATE_PROFILE_WARNING",
    "SCENE_SCHEMA_VERSION",
    "build_project_scene",
    "build_scene",
]
