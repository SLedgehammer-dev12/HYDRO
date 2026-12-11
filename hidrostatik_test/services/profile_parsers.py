"""Multi-format pipeline alignment profile parsers (Table / KML / KMZ / GIS / LandXML).

Adapted from Hydrostatik Test Section (`section_engine/parsers/{table_parser,kml_parser,gis_parser}.py`)
for HYDRO's profile creation pipeline (`hidrostatik_test/services/`).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
from defusedxml import ElementTree as DefusedET

from hidrostatik_test.domain.hydraulic_audit import format_kp

STRUCTURED_PROFILE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".xlsx",
        ".xlsm",
        ".csv",
        ".tsv",
        ".txt",
        ".ncn",
        ".kml",
        ".kmz",
        ".geojson",
        ".gpx",
        ".xml",
    }
)

_KP_RE = re.compile(r"^\s*(-?\d+)\s*\+\s*(\d+(?:[.,]\d+)?)\s*$")
_NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def parse_kp_value(raw: Any) -> float | None:
    """Parse KP string ('12+345,50' or '12+345.5') or numeric meters/km."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) else None
    text = str(raw).strip()
    if not text:
        return None
    m = _KP_RE.match(text)
    if m:
        km = int(m.group(1))
        rem = float(m.group(2).replace(",", "."))
        return (-1.0 if km < 0 else 1.0) * (abs(km) * 1000.0 + rem)
    cleaned = text.replace(" ", "")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        val = float(cleaned)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def _parse_float(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) else None
    text = str(raw).strip()
    if not text:
        return None
    m = _NUM_RE.search(text)
    if not m:
        return None
    s = m.group(0).replace(",", ".")
    try:
        val = float(s)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _detect_columns(headers: list[str]) -> dict[str, int]:
    """Identify KP, ground elevation, pipe elevation, WT, class, and feature columns."""
    norm = [h.strip().lower() for h in headers]
    cols: dict[str, int] = {}
    kp_candidates: list[tuple[int, int]] = []  # (priority, idx)
    for idx, h in enumerate(norm):
        if not h:
            continue
        if any(k in h for k in ("eğik", "egik", "inclined")) or re.search(r"\bem\b", h):
            kp_candidates.append((1, idx))
        elif any(k in h for k in ("kp", "km", "mesafe", "station", "chainage", "distance")):
            prio = 3 if (any(y in h for y in ("yatay", "horiz")) or re.search(r"\bym\b", h)) else 2
            kp_candidates.append((prio, idx))
        elif any(k in h for k in ("boru", "pipe", "invert")) and any(
            z in h for z in ("kot", "elev", "z", "alt")
        ):
            cols.setdefault("pipe_elev", idx)
        elif any(k in h for k in ("zemin", "ground", "kot", "elev", "rakım", "rakim", "alt", "z")):
            cols.setdefault("ground_elev", idx)
        elif any(k in h for k in ("et kal", "wt", "wall", "thickness", "kalınlık", "kalinlik")):
            cols.setdefault("wt", idx)
        elif any(k in h for k in ("sınıf", "sinif", "class")):
            cols.setdefault("location_class", idx)
        elif any(
            k in h
            for k in ("geçiş", "gecis", "feature", "engel", "crossing", "açıklama", "aciklama")
        ):
            cols.setdefault("feature", idx)
    if kp_candidates:
        kp_candidates.sort(key=lambda pair: pair[0])
        cols["kp"] = kp_candidates[0][1]
    return cols


def _rows_to_profile(rows: list[list[Any]], file_name: str) -> dict[str, Any]:
    warnings: list[str] = []
    if not rows:
        return {
            "profile_points": [],
            "wt_segments": [],
            "landmarks": [],
            "class_zones": [],
            "warnings": ["Tablo boş."],
        }

    header_idx = -1
    cols: dict[str, int] = {}
    for idx, row in enumerate(rows[:15]):
        headers = [str(c or "") for c in row]
        detected = _detect_columns(headers)
        if "kp" in detected and ("ground_elev" in detected or "pipe_elev" in detected):
            header_idx = idx
            cols = detected
            break

    data_rows = rows[header_idx + 1 :] if header_idx >= 0 else rows
    if "kp" not in cols:
        cols = {"kp": 0, "ground_elev": 1}
        warnings.append(
            "Başlık satırı otomatik bulunamadı; 1. sütun KP, 2. sütun Kot olarak okundu."
        )

    # Check if numeric KP column looks like kilometers (e.g., max < 100 and monotonic)
    raw_kps: list[tuple[float, list[Any]]] = []
    has_plus_kp = False
    for row in data_rows:
        if len(row) <= max(cols.values()):
            continue
        raw_kp = row[cols["kp"]]
        if isinstance(raw_kp, str) and "+" in raw_kp:
            has_plus_kp = True
        kp = parse_kp_value(raw_kp)
        if kp is None:
            continue
        raw_kps.append((kp, row))

    if not raw_kps:
        return {
            "profile_points": [],
            "wt_segments": [],
            "landmarks": [],
            "class_zones": [],
            "warnings": ["Geçerli KP-Kot satırı bulunamadı."],
        }

    kp_span = max(k for k, _ in raw_kps) - min(k for k, _ in raw_kps)
    km_scale = 1000.0 if (not has_plus_kp and 0 < kp_span < 120.0 and len(raw_kps) >= 5) else 1.0
    if km_scale == 1000.0:
        warnings.append("KP sütunu kilometre (km) olarak algılandı ve metreye çevrildi.")

    points: list[dict[str, Any]] = []
    wt_rows: list[tuple[float, float]] = []
    cls_rows: list[tuple[float, int]] = []
    landmarks: list[dict[str, Any]] = []

    for kp_raw, row in raw_kps:
        kp_m = round(kp_raw * km_scale, 3)
        g_el = _parse_float(row[cols["ground_elev"]]) if "ground_elev" in cols else None
        p_el = _parse_float(row[cols["pipe_elev"]]) if "pipe_elev" in cols else None
        elev = p_el if p_el is not None else g_el
        if elev is None:
            continue
        eff_pipe = p_el if p_el is not None else (g_el if "pipe_elev" not in cols else None)
        points.append(
            {
                "kp_m": kp_m,
                "elevation_m": round(elev, 3),
                "ground_elev_m": round(g_el if g_el is not None else elev, 3),
                "pipe_elev_m": round(eff_pipe, 3) if eff_pipe is not None else None,
                "source_file": file_name,
            }
        )
        if "wt" in cols and cols["wt"] < len(row):
            wt_val = _parse_float(row[cols["wt"]])
            if wt_val is not None and 1.0 <= wt_val <= 100.0:
                wt_rows.append((kp_m, round(wt_val, 3)))
        if "location_class" in cols and cols["location_class"] < len(row):
            cls_val = _parse_float(row[cols["location_class"]])
            if cls_val is not None and 1 <= int(round(cls_val)) <= 4:
                cls_rows.append((kp_m, int(round(cls_val))))
        if "feature" in cols and cols["feature"] < len(row):
            feat_txt = str(row[cols["feature"]] or "").strip()
            if feat_txt:
                landmarks.append(
                    {
                        "kp_m": kp_m,
                        "kind": "special_crossing",
                        "label": feat_txt[:120],
                        "elevation_m": round(elev, 3),
                    }
                )

    points.sort(key=lambda p: p["kp_m"])
    dedup_pts: list[dict[str, Any]] = []
    for pt in points:
        if dedup_pts and abs(pt["kp_m"] - dedup_pts[-1]["kp_m"]) <= 0.5:
            if abs(pt["elevation_m"] - dedup_pts[-1]["elevation_m"]) > 5.0:
                warnings.append(
                    f"KP {pt['kp_m']:.1f} m civarında >5 m kot / datum uyuşmazlığı tespit edildi."
                )
            continue
        dedup_pts.append(pt)

    wt_segments: list[dict[str, Any]] = []
    if wt_rows:
        wt_rows.sort(key=lambda pair: pair[0])
        cur_start, cur_wt = wt_rows[0]
        prev_kp = cur_start
        for kp_m, wt_val in wt_rows[1:]:
            if abs(wt_val - cur_wt) > 0.05:
                if prev_kp > cur_start:
                    wt_segments.append(
                        {"start_kp_m": cur_start, "end_kp_m": kp_m, "wall_thickness_mm": cur_wt}
                    )
                cur_start, cur_wt = kp_m, wt_val
            prev_kp = kp_m
        if prev_kp > cur_start:
            wt_segments.append(
                {"start_kp_m": cur_start, "end_kp_m": prev_kp, "wall_thickness_mm": cur_wt}
            )

    class_zones: list[dict[str, Any]] = []
    if cls_rows:
        cls_rows.sort(key=lambda pair: pair[0])
        cur_start, cur_cls = cls_rows[0]
        prev_kp = cur_start
        for kp_m, cls_val in cls_rows[1:]:
            if cls_val != cur_cls:
                if prev_kp > cur_start:
                    class_zones.append(
                        {"start_kp_m": cur_start, "end_kp_m": kp_m, "location_class": cur_cls}
                    )
                cur_start, cur_cls = kp_m, cls_val
            prev_kp = kp_m
        if prev_kp > cur_start:
            class_zones.append(
                {"start_kp_m": cur_start, "end_kp_m": prev_kp, "location_class": cur_cls}
            )

    return {
        "profile_points": dedup_pts,
        "wt_segments": wt_segments,
        "class_zones": class_zones,
        "landmarks": landmarks,
        "warnings": warnings,
    }


def _parse_table_file(path: Path, safe_name: str) -> dict[str, Any]:
    ext = path.suffix.lower()
    rows: list[list[Any]] = []
    if ext in {".xlsx", ".xlsm"}:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                sheet_rows = [
                    list(r) for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)
                ]
                if len(sheet_rows) > len(rows):
                    rows = sheet_rows
        finally:
            wb.close()
    else:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
        sample = raw[:4096]
        delim = "\t" if "\t" in sample else (";" if sample.count(";") > sample.count(",") else ",")
        if ext == ".ncn":
            for line in raw.splitlines():
                parts = line.strip().split()
                if len(parts) >= 3:
                    # NCN: point_id easting northing elev
                    rows.append(parts)
        else:
            reader = csv.reader(io.StringIO(raw), delimiter=delim)
            rows = [r for r in reader if any(cell.strip() for cell in r)]
    return _rows_to_profile(rows, safe_name)


def _coords_to_profile(coords: list[tuple[float, float, float]], safe_name: str) -> dict[str, Any]:
    """Convert (lon, lat, elev) sequence into KP-elevation + local planar (plan_x_m, plan_z_m)."""
    if len(coords) < 2:
        return {
            "profile_points": [],
            "wt_segments": [],
            "class_zones": [],
            "landmarks": [],
            "warnings": ["Yetersiz koordinat noktası."],
        }
    lat0, lon0 = coords[0][1], coords[0][0]
    cos_lat0 = math.cos(math.radians(lat0))
    cum_kp = 0.0
    points: list[dict[str, Any]] = []
    for idx, (lon, lat, elev) in enumerate(coords):
        if idx > 0:
            p_lon, p_lat, _ = coords[idx - 1]
            cum_kp += _haversine_m(p_lat, p_lon, lat, lon)
        plan_x = (lon - lon0) * 111_320.0 * cos_lat0
        plan_z = (lat - lat0) * 110_540.0
        points.append(
            {
                "kp_m": round(cum_kp, 3),
                "elevation_m": round(float(elev), 3),
                "ground_elev_m": round(float(elev), 3),
                "pipe_elev_m": round(float(elev), 3),
                "plan_x_m": round(plan_x, 2),
                "plan_z_m": round(plan_z, 2),
                "source_file": safe_name,
            }
        )
    return {
        "profile_points": points,
        "wt_segments": [],
        "class_zones": [],
        "landmarks": [],
        "warnings": [],
    }


def _parse_kml_bytes(kml_bytes: bytes, safe_name: str) -> dict[str, Any]:
    root = DefusedET.fromstring(kml_bytes)
    coords: list[tuple[float, float, float]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "coordinates" and elem.text:
            for token in elem.text.strip().split():
                parts = token.split(",")
                if len(parts) >= 2:
                    lon = float(parts[0])
                    lat = float(parts[1])
                    elev = float(parts[2]) if len(parts) >= 3 and parts[2] else 0.0
                    coords.append((lon, lat, elev))
    return _coords_to_profile(coords, safe_name)


def _parse_kml_or_kmz(path: Path, safe_name: str) -> dict[str, Any]:
    if path.suffix.lower() == ".kmz":
        with zipfile.ZipFile(path, "r") as zf:
            kml_names = [n for n in zf.namelist() if n.lower().endswith(".kml")]
            if not kml_names:
                return {
                    "profile_points": [],
                    "wt_segments": [],
                    "class_zones": [],
                    "landmarks": [],
                    "warnings": ["KMZ içinde KML bulunamadı."],
                }
            return _parse_kml_bytes(zf.read(kml_names[0]), safe_name)
    return _parse_kml_bytes(path.read_bytes(), safe_name)


def _parse_geojson(path: Path, safe_name: str) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    coords: list[tuple[float, float, float]] = []

    def _collect(geom: dict[str, Any] | None) -> None:
        if not isinstance(geom, dict):
            return
        gtype = geom.get("type")
        c = geom.get("coordinates") or []
        if gtype == "LineString":
            for pt in c:
                if len(pt) >= 2:
                    coords.append(
                        (float(pt[0]), float(pt[1]), float(pt[2]) if len(pt) >= 3 else 0.0)
                    )
        elif gtype == "MultiLineString":
            for line in c:
                for pt in line:
                    if len(pt) >= 2:
                        coords.append(
                            (float(pt[0]), float(pt[1]), float(pt[2]) if len(pt) >= 3 else 0.0)
                        )

    if data.get("type") == "FeatureCollection":
        for feat in data.get("features") or []:
            _collect(feat.get("geometry"))
    elif data.get("type") == "Feature":
        _collect(data.get("geometry"))
    else:
        _collect(data)
    return _coords_to_profile(coords, safe_name)


def _parse_gpx_or_landxml(path: Path, safe_name: str) -> dict[str, Any]:
    root = DefusedET.fromstring(path.read_bytes())
    root_tag = root.tag.split("}")[-1].lower()
    if root_tag == "gpx":
        coords: list[tuple[float, float, float]] = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            if tag in {"trkpt", "rtept"}:
                lat = _parse_float(elem.attrib.get("lat"))
                lon = _parse_float(elem.attrib.get("lon"))
                if lat is None or lon is None:
                    continue
                elev = 0.0
                for child in elem:
                    if child.tag.split("}")[-1].lower() == "ele" and child.text:
                        elev = _parse_float(child.text) or 0.0
                        break
                coords.append((lon, lat, elev))
        return _coords_to_profile(coords, safe_name)

    # LandXML PVI / ParaCurve / CircCurve
    points: list[dict[str, Any]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in {"pvi", "paracurve", "circcurve"} and elem.text:
            parts = elem.text.strip().split()
            if len(parts) >= 2:
                kp = _parse_float(parts[0])
                el = _parse_float(parts[1])
                if kp is not None and el is not None:
                    points.append(
                        {
                            "kp_m": round(kp, 3),
                            "elevation_m": round(el, 3),
                            "ground_elev_m": round(el, 3),
                            "pipe_elev_m": round(el, 3),
                            "source_file": safe_name,
                        }
                    )
    points.sort(key=lambda p: p["kp_m"])
    return {
        "profile_points": points,
        "wt_segments": [],
        "class_zones": [],
        "landmarks": [],
        "warnings": [],
    }


def parse_structured_profile_file(file_path: str | Path, safe_name: str) -> dict[str, Any]:
    """Parse Excel/CSV/TXT/NCN/KML/KMZ/GeoJSON/GPX/LandXML into HYDRO plan-profile scan response."""
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext in {".xlsx", ".xlsm", ".csv", ".tsv", ".txt", ".ncn"}:
        parsed = _parse_table_file(path, safe_name)
    elif ext in {".kml", ".kmz"}:
        parsed = _parse_kml_or_kmz(path, safe_name)
    elif ext == ".geojson":
        parsed = _parse_geojson(path, safe_name)
    elif ext in {".gpx", ".xml"}:
        parsed = _parse_gpx_or_landxml(path, safe_name)
    else:
        raise ValueError(f"Desteklenmeyen profil dosya uzantısı: {ext}")

    pts = parsed.get("profile_points") or []
    for p in pts:
        kp_val = float(p.get("kp_m", 0.0))
        p["kp"] = format_kp(kp_val)
        p["station_m"] = round(kp_val, 3)
    min_kp = pts[0]["kp_m"] if pts else 0.0
    max_kp = pts[-1]["kp_m"] if pts else 0.0
    total_len = round(max(max_kp - min_kp, 0.0), 2)
    wt_segs = parsed.get("wt_segments") or []
    pipe_meta = {
        "outside_diameter_mm": None,
        "wall_thickness_mm": wt_segs[0]["wall_thickness_mm"] if wt_segs else None,
        "design_pressure_bar": None,
        "material_grade": "",
        "smys_mpa": None,
    }
    pipe_meta_missing = [
        key
        for key in ("outside_diameter_mm", "wall_thickness_mm", "smys_mpa", "design_pressure_bar")
        if not pipe_meta.get(key)
    ]

    return {
        "file_name": safe_name,
        "engine": f"structured_profile_{ext.lstrip('.')}",
        "strategy": "cad_profile",
        "detected_project_name": Path(safe_name).stem,
        "sheet_kind": "detailed_plan_profile",
        "recommended_commit_mode": "master_alignment_only",
        "min_kp": format_kp(min_kp),
        "max_kp": format_kp(max_kp),
        "min_kp_m": round(min_kp, 3),
        "max_kp_m": round(max_kp, 3),
        "total_length_m": total_len,
        "station_count": len(pts),
        "elevation_point_count": len(pts),
        "section_count": 0,
        "draft_sections": [],
        "profile_points": pts,
        "wt_segments": wt_segs,
        "class_zones": parsed.get("class_zones") or [],
        "landmarks": parsed.get("landmarks") or [],
        "pipe_meta": pipe_meta,
        "pipe_meta_missing": pipe_meta_missing,
        "continuity_ok": True,
        "continuity_issues": [],
        "warnings": parsed.get("warnings") or [],
    }
