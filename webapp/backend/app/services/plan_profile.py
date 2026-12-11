"""Plan-Profil (Alignment Sheet) PDF tarayici ve taslak kesit (section) uretici."""

from __future__ import annotations

import bisect
import copy
import importlib.util
import inspect
import logging
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, BinaryIO, Callable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from hidrostatik_test.services import scanned_profile_ocr, vector_profile_parser
from hidrostatik_test.services.profile_parsers import (
    STRUCTURED_PROFILE_EXTENSIONS,
    parse_structured_profile_file,
)
from hidrostatik_test.services.report_ocr import (
    SPREADSHEET_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    ReportOcrError,
    effective_max_file_size_bytes,
    extract_text,
    ocr_pdf_page_rotated,
)

from ..core.errors import AppError
from ..core.timeutil import as_float, utcnow
from ..models import HydroSession
from . import dossier as dossier_service
from . import projects as project_service
from . import scene as scene_service
from . import sessions as session_service

_DEFAULT_EXTRACT_TEXT = extract_text
logger = logging.getLogger("hydro.web.plan_profile")

# Chainage: "0+000", "12+345", "12+345,5"
_CHAINAGE_RE = re.compile(r"\b(\d{1,3})\s*\+\s*(\d{3}(?:[.,]\d+)?)\b")

# Açık kesit satırı: "K-01 ... 0+000 ... 12+000" veya "Kesit 1: KP 0+000 - KP 12+000"
_EXPLICIT_SECTION_RE = re.compile(
    r"(?:(?:kesit|section|paket|b[oö]l[uü]m)\s*[:#-]?\s*([A-Za-z0-9_-]{1,16})|\b(K-\d{1,3}|S-\d{1,3})\b)"
    r"[^\n\r]{0,60}?"
    r"(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)"
    r"\s*(?:--|–|—|-|→|to|ile|/)\s*(?:KP\s*)?"
    r"(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)",
    re.IGNORECASE,
)

# KP aralığı ("KP 0+000 - KP 12+000")
_KP_RANGE_RE = re.compile(
    r"(?:KP\s*)?(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)"
    r"\s*(?:--|–|—|-|→|to)\s*(?:KP\s*)?"
    r"(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)",
    re.IGNORECASE,
)

# Aynı satırda KP + Kot eşleşmesi:
# Ör: "KP 0+000   Kot: 215.4 m" veya "0+500   EL. 240,5" veya "0+000 | 210.0"
_STATION_ELEV_RE = re.compile(
    r"(?:(?:\bKP\s*)|(?<![\d.,+-]))(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)\b"
    r"(?:[^\n\r\d+-]{1,35}?(?:kot|el\.?|elev(?:ation)?|rak[ıi]m|zemin)\s*[:=]?\s*|\s{2,}|\s*[|;]\s*)"
    r"(-?\d{1,4}(?:[.,]\d+)?)(?![\d.,])(?!\s*\+\s*\d{3})\s*(?:m\b)?",
    re.IGNORECASE,
)

_OD_RE = re.compile(
    r"(?:(?:d[ıi][sş]\s*[cç]ap|outside\s*diameter|\bOD\b)\s*[:=]?\s*(\d{2,4}(?:[.,]\d+)?)\s*(?:mm)?"
    r"|\bDp\s*(?:\([^)]*\))?\s*[:=]\s*(?:\d{1,2}\s*(?:\"|″|'')?\s*\(?\s*)?(\d{2,4}(?:[.,]\d+)?)\s*mm)",
    re.IGNORECASE,
)
_PIPE_SPEC_INCH_RE = re.compile(
    r"(?:BORU\s*[ÖO]L[ÇC][ÜU]LER[İI]|[ÖO]L[ÇC][ÜU]LER[İI]|BORU\s*[ÇC]API|KARAK?TER[İI]ST[İI]K|(?<![A-ZÇĞİÖŞÜa-zçğıöşü])[ÇC]AP\s*[:=])\s*[:=]?\s*"
    r'(4|6|8|10|12|14|16|18|20|22|24|26|28|30|32|34|36|40|42|44|48)\s*(?:"|″|\'\'|\b(?:inch|in[çc])\b)',
    re.IGNORECASE,
)
_MAINLINE_INCH_RE = re.compile(
    r'(?:[Ø⌀]\s*(4|6|8|10|12|14|16|18|20|22|24|26|28|30|32|34|36|40|42|44|48)\s*(?:"|″|\'\'|\b(?:inch|in[çc])\b)'
    r'|\b(4|6|8|10|12|14|16|18|20|22|24|26|28|30|32|34|36|40|42|44|48)\s*(?:"|″|\'\')\s*'
    r"(?:GAS\s*PIPE(?:LINE)?|DO[ĞG]AL\s*GAZ|DGBH|BORU\s*HATTI|H[İI]ZAN|[İI]L[ÇC]ES[İI]))",
    re.IGNORECASE,
)
_INCH_OD_RE = re.compile(
    r"(?<![<>≤≥]\s)(?<![<>≤≥'′°]\s)(?<![<>≤≥'′°])\b(4|6|8|10|12|14|16|18|20|22|24|26|28|30|32|34|36|40|42|44|48)\s*(?:\"|″|''|\b(?:inch|in[çc])\b)(?!\s*[#.\-−^])",
    re.IGNORECASE,
)
_INCH_TO_MM: dict[str, float] = {
    "4": 114.3,
    "6": 168.3,
    "8": 219.1,
    "10": 273.1,
    "12": 323.9,
    "14": 355.6,
    "16": 406.4,
    "18": 457.2,
    "20": 508.0,
    "22": 558.8,
    "24": 609.6,
    "26": 660.4,
    "28": 711.2,
    "30": 762.0,
    "32": 812.8,
    "34": 863.6,
    "36": 914.4,
    "40": 1016.0,
    "42": 1066.8,
    "44": 1117.6,
    "48": 1219.2,
}
_WT_RE = re.compile(
    r"(?:et\s*kal[ıi]nl[ıi][gğ][ıi]|wall\s*thickness|\bWT\b)\s*[:=]?\s*(\d{1,2}(?:[.,]\d+)?)\s*(?:mm)?",
    re.IGNORECASE,
)
_WT_VALUE_FIRST_RE = re.compile(
    r"\b(\d{1,2}(?:[.,]\d{1,2})?)\s*mm\s*(?:et\s*kal[ıi]nl[ıi](?:[gğ][ıi]|k(?:l[ıi])?)|w\.t\.?)",
    re.IGNORECASE,
)
_DESIGN_P_RE = re.compile(
    r"(?:(?:dizayn\s*bas[ıi]nc[ıi]|tasar[ıi]m\s*bas[ıi]nc[ıi]|design\s*pressure|\bDP\b)\s*[:=]?\s*(\d{1,3}(?:[.,]\d+)?)\s*(?:bar)?"
    r"|p[iı][sş]letme\s*=\s*\d+(?:[.,]\d+)?\s*[x×]\s*(\d{1,3}(?:[.,]\d+)?)\s*bar)",
    re.IGNORECASE,
)
_GRADE_RE = re.compile(
    r"\b(X\s*(?:42|46|52|56|60|65|70|80)|L\s*(?:245|290|320|360|390|415|450|485|555))M?\b",
    re.IGNORECASE,
)

_TR_MOJIBAKE_TABLE = str.maketrans({"Ý": "İ", "Þ": "Ş", "Ð": "Ğ", "ý": "ı", "þ": "ş", "ð": "ğ"})


def _fix_turkish_mojibake(text: str | None) -> str | None:
    """Windows-1254 -> Latin-1 CAD metin kodlama bozulmalarini duzeltir."""
    if not text:
        return text
    return text.translate(_TR_MOJIBAKE_TABLE)


_GRADE_SMYS_MAP: dict[str, tuple[str, float]] = {
    "L245": ("API 5L PSL2 B / L245 - SMYS 245 MPa", 245.0),
    "X42": ("API 5L PSL2 X42 / L290 - SMYS 290 MPa", 290.0),
    "L290": ("API 5L PSL2 X42 / L290 - SMYS 290 MPa", 290.0),
    "X46": ("API 5L PSL2 X46 / L320 - SMYS 320 MPa", 320.0),
    "L320": ("API 5L PSL2 X46 / L320 - SMYS 320 MPa", 320.0),
    "X52": ("API 5L PSL2 X52 / L360 - SMYS 360 MPa", 360.0),
    "L360": ("API 5L PSL2 X52 / L360 - SMYS 360 MPa", 360.0),
    "X60": ("API 5L PSL2 X60 / L415 - SMYS 415 MPa", 415.0),
    "L415": ("API 5L PSL2 X60 / L415 - SMYS 415 MPa", 415.0),
    "X65": ("API 5L PSL2 X65 / L450 - SMYS 450 MPa", 450.0),
    "L450": ("API 5L PSL2 X65 / L450 - SMYS 450 MPa", 450.0),
    "X70": ("API 5L PSL2 X70 / L485 - SMYS 485 MPa", 485.0),
    "L485": ("API 5L PSL2 X70 / L485 - SMYS 485 MPa", 485.0),
    "X80": ("API 5L PSL2 X80 / L555 - SMYS 555 MPa", 555.0),
    "L555": ("API 5L PSL2 X80 / L555 - SMYS 555 MPa", 555.0),
}

_SINGLE_SECTION_TEXT_RE = re.compile(
    r"(?:(?:TEST[ \t]*)?(?:BOLUM(?:U)?|KESI[MT]|SECTION)[ \t]*(?:NO\.?|NUMARASI)?[ \t]*[:=#-]?[ \t]*([o0-9]{1,3}[a-z]?)\b"
    r"|\b([o0-9]{1,3}[a-z]?)[ \t]*\.[ \t]*(?:TEST[ \t]*)?(?:BOLUM(?:U)?|KESI[MT]|SECTION)\b"
    r"|\b(K-\d{1,3}|S-\d{1,3})\b)",
    re.IGNORECASE,
)
_SINGLE_SECTION_FILENAME_RE = re.compile(
    r"(?:(?:b[oö]l[uü]m|kes[iı][mt]|section)[_\s-]*0*([0-9]{1,3}[A-Za-z]?)(?=$|[^0-9A-Za-z])"
    r"|(?:^|[_\s-])(K-\d{1,3}|S-\d{1,3})(?=$|[_\s-]))",
    re.IGNORECASE,
)


def _normalize_single_section_token(
    num_tok: str | None,
    code_tok: str | None,
) -> str | None:
    if code_tok:
        upper = code_tok.upper()
        if upper.startswith("K-"):
            return dossier_service.normalize_section_no(upper) or upper
        return upper
    if num_tok:
        fixed_num = re.sub(r"[oO](?=\d)|(?<=\d)[oO]", "0", num_tok)
        return dossier_service.normalize_section_no(fixed_num)
    return None


def _extract_single_section_label(
    text: str,
    file_name: str | None = None,
) -> str | None:
    """Tek bölümlü paftadan (metin/antet veya dosya adı) bölüm etiketini çıkarır."""
    folded_text = dossier_service.fold_tr(text or "")
    text_labels: list[str] = []
    seen_text: set[str] = set()
    for match in _SINGLE_SECTION_TEXT_RE.finditer(folded_text):
        label = _normalize_single_section_token(match.group(1) or match.group(2), match.group(3))
        if label and label not in seen_text:
            seen_text.add(label)
            text_labels.append(label)
            if len(text_labels) > 1:
                return None
    if len(text_labels) == 1:
        return text_labels[0]

    if file_name:
        stem = Path(file_name).stem
        file_labels: list[str] = []
        seen_file: set[str] = set()
        for match in _SINGLE_SECTION_FILENAME_RE.finditer(stem):
            label = _normalize_single_section_token(match.group(1), match.group(2))
            if label and label not in seen_file:
                seen_file.add(label)
                file_labels.append(label)
                if len(file_labels) > 1:
                    return None
        if len(file_labels) == 1:
            return file_labels[0]
    return None


def parse_kp_meters(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if math.isfinite(raw) and raw >= 0 else None
    text = str(raw).strip()
    text = re.sub(r"^kp\s*[:=-]?\s*", "", text, flags=re.IGNORECASE).strip()
    if not text:
        return None
    m = re.match(r"^(\d+)\s*\+\s*(\d+(?:[.,]\d+)?)$", text)
    if m:
        km = float(m.group(1))
        meters = float(m.group(2).replace(",", "."))
        return km * 1000.0 + meters
    m_km = re.match(r"^(\d+(?:[.,]\d+)?)\s*km$", text, flags=re.IGNORECASE)
    if m_km:
        return float(m_km.group(1).replace(",", ".")) * 1000.0
    m_num = re.match(r"^(\d+(?:[.,]\d+)?)\s*m?$", text, flags=re.IGNORECASE)
    if m_num:
        return float(m_num.group(1).replace(",", "."))
    return None


def format_kp(meters: float | None) -> str:
    if meters is None or not math.isfinite(meters) or meters < 0:
        return ""
    rounded = round(float(meters), 1)
    km = int(rounded // 1000)
    rem = rounded - km * 1000
    whole = int(rem)
    frac = int(round((rem - whole) * 10))
    if frac > 0:
        return f"{km}+{whole:03d},{frac}"
    return f"{km}+{whole:03d}"


def _parse_float(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return float(raw.replace(",", "."))
    except ValueError:
        return None


def _interpolate_elevation(points: list[tuple[float, float]], station_m: float) -> float | None:
    if not points:
        return None
    if station_m <= points[0][0]:
        return round(points[0][1], 1)
    if station_m >= points[-1][0]:
        return round(points[-1][1], 1)
    for idx in range(len(points) - 1):
        s0, e0 = points[idx]
        s1, e1 = points[idx + 1]
        if s0 <= station_m <= s1:
            if abs(s1 - s0) < 1e-6:
                return round(e0, 1)
            ratio = (station_m - s0) / (s1 - s0)
            return round(e0 + ratio * (e1 - e0), 1)
    return round(points[-1][1], 1)


def _elevations_for_span(
    points: list[tuple[float, float]], start_m: float, end_m: float
) -> dict[str, float | None]:
    if not points:
        return {
            "start_elevation_m": None,
            "end_elevation_m": None,
            "highest_elevation_m": None,
            "lowest_elevation_m": None,
        }
    start_el = _interpolate_elevation(points, start_m)
    end_el = _interpolate_elevation(points, end_m)
    in_span = [el for st, el in points if start_m <= st <= end_m]
    candidates = [v for v in ([start_el, end_el] + in_span) if v is not None]
    if not candidates:
        return {
            "start_elevation_m": None,
            "end_elevation_m": None,
            "highest_elevation_m": None,
            "lowest_elevation_m": None,
        }
    return {
        "start_elevation_m": start_el,
        "end_elevation_m": end_el,
        "highest_elevation_m": round(max(candidates), 1),
        "lowest_elevation_m": round(min(candidates), 1),
    }


def _pick_dominant_inch_mm(tokens: list[str]) -> float | None:
    mms = [_INCH_TO_MM[tok] for tok in tokens if tok in _INCH_TO_MM]
    if not mms:
        return None
    counts = Counter(mms)
    return max(counts, key=lambda mm: (counts[mm], mm))


def _filter_elevation_outliers(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Medyan ve MAD esasiyla olcek/offset kaynakli sahte zemin kotlarini eler."""
    if len(points) < 5:
        return points
    elevs = sorted(el for _, el in points)
    med = statistics.median(elevs)
    mad = statistics.median(abs(el - med) for el in elevs)
    tol = max(250.0, min(600.0, 6.0 * max(mad, 15.0)))
    filtered = [(st, el) for st, el in points if abs(el - med) <= tol]
    if len(filtered) >= 3 and len(filtered) >= 0.6 * len(points):
        return filtered
    return points


def _filter_station_outliers(stations: list[float]) -> list[float]:
    """Baskin pafta KP kumesinden 1 km+ kopuk izole yabanci KP istasyonlarini eler."""
    if len(stations) < 10 or (stations[-1] - stations[0]) <= 4000.0:
        return stations
    clusters: list[list[float]] = [[stations[0]]]
    for st in stations[1:]:
        if st - clusters[-1][-1] > 1000.0:
            clusters.append([st])
        else:
            clusters[-1].append(st)
    if len(clusters) <= 1:
        return stations
    largest = max(clusters, key=len)
    if len(largest) < 0.85 * len(stations):
        return stations
    kept: list[float] = []
    for cl in clusters:
        if cl is largest or (len(cl) > 3 and len(cl) >= 0.05 * len(stations)):
            kept.extend(cl)
    return kept or stations


def _trim_neighbor_sheet_kp_overflow(
    sorted_stations: list[float],
    profile_points: list[tuple[float, float]],
) -> list[float]:
    """Standart ~4 km paftalarda kot profili disina tasan komsu pafta KP etiketlerini kirpar."""
    if len(profile_points) < 10 or len(sorted_stations) < 2:
        return sorted_stations
    elev_min = profile_points[0][0]
    elev_max = profile_points[-1][0]
    elev_span = elev_max - elev_min
    station_span = sorted_stations[-1] - sorted_stations[0]
    if (
        2500.0 <= elev_span <= 4250.0
        and station_span > 4200.0
        and (elev_min - sorted_stations[0] > 50.0 or sorted_stations[-1] - elev_max > 50.0)
    ):
        trimmed = [st for st in sorted_stations if elev_min - 25.0 <= st <= elev_max + 25.0]
        if len(trimmed) >= 2:
            return trimmed
    return sorted_stations


def _extract_pipe_meta(text: str) -> dict[str, Any]:
    """Metinden boru dış çapı, et kalınlığı, tasarım basıncı ve çelik kalitesini çıkarır."""
    no_typical_lines = [ln for ln in text.splitlines() if "typical drawing" not in ln.lower()]
    non_crossing_lines = [
        ln for ln in no_typical_lines if not re.search(r"\bmevcut\b", ln, re.IGNORECASE)
    ]
    non_ref_text = (
        "\n".join(non_crossing_lines) if non_crossing_lines else "\n".join(no_typical_lines)
    )
    od_match = _OD_RE.search(text)
    spec_inch_match = _PIPE_SPEC_INCH_RE.search(text) if not od_match else None
    mainline_tokens = (
        [m.group(1) or m.group(2) for m in _MAINLINE_INCH_RE.finditer(non_ref_text)]
        if not od_match and not spec_inch_match
        else []
    )
    inch_tokens = (
        [m.group(1) for m in _INCH_OD_RE.finditer(non_ref_text)]
        if not od_match and not spec_inch_match and not mainline_tokens
        else []
    )
    wt_match = _WT_RE.search(text)
    dp_match = _DESIGN_P_RE.search(text)

    if od_match:
        outside_diameter_mm = _parse_float(od_match.group(1) or od_match.group(2))
    elif spec_inch_match:
        outside_diameter_mm = _INCH_TO_MM.get(spec_inch_match.group(1))
    elif mainline_tokens:
        outside_diameter_mm = _pick_dominant_inch_mm(mainline_tokens)
    elif inch_tokens:
        outside_diameter_mm = _pick_dominant_inch_mm(inch_tokens)
    else:
        outside_diameter_mm = None

    wall_thickness_mm = _parse_float(wt_match.group(1)) if wt_match else None
    if wall_thickness_mm is None:
        preferred_wt: list[float] = []
        fallback_wt: list[float] = []
        for ln in text.splitlines():
            folded_ln = dossier_service.fold_tr(ln)
            for m_vf in _WT_VALUE_FIRST_RE.finditer(ln):
                val = _parse_float(m_vf.group(1))
                if val is None or not (3.0 <= val <= 25.4):
                    continue
                if any(tok in folded_ln for tok in ("hat borusu", "line pipe")):
                    preferred_wt.append(round(val, 2))
                elif (
                    "gecis" not in folded_ln
                    and "istayon" not in folded_ln
                    and "istasyon" not in folded_ln
                ):
                    fallback_wt.append(round(val, 2))
        if preferred_wt:
            wall_thickness_mm = Counter(preferred_wt).most_common(1)[0][0]
        elif fallback_wt:
            wall_thickness_mm = Counter(fallback_wt).most_common(1)[0][0]

    if wall_thickness_mm is None:
        folded = dossier_service.fold_tr(text or "")
        if any(tok in folded for tok in ("profil", "hidrostatik test", "section", "kesit")):
            wt_weights: dict[float, float] = defaultdict(float)
            lines = text.splitlines()
            for idx, ln in enumerate(lines):
                for m in re.finditer(r"\b(\d{1,2}[.,]\d{1,2})\s*mm\b", ln, re.IGNORECASE):
                    val = _parse_float(m.group(1))
                    if val is None or not (3.0 <= val <= 25.4):
                        continue
                    wt_key = round(val, 2)
                    weight = 100.0
                    # Aynı veya bitişik satırlarda bu kalınlığa ait metre uzunluğu varsa ağırlıklandır
                    window = " ".join(lines[idx : min(len(lines), idx + 3)])
                    len_m = re.search(r"(\d+(?:[.,]\d+)?)\s*m\b", window, re.IGNORECASE)
                    if len_m:
                        parsed_len = _parse_float(len_m.group(1))
                        if parsed_len and parsed_len > 0:
                            weight = parsed_len
                    wt_weights[wt_key] += weight
            if wt_weights:
                wall_thickness_mm = max(wt_weights.items(), key=lambda kv: kv[1])[0]

    # CAD antetlerinde eski şablondan kalan düşük inç etiketi (ör. "ÖLÇÜLERİ : 10''")
    # gerçek duvar kalınlığıyla (D/t < 25) çelişiyorsa ana hat inç çapını seç.
    if (
        spec_inch_match
        and outside_diameter_mm is not None
        and wall_thickness_mm is not None
        and wall_thickness_mm > 0
        and (outside_diameter_mm / wall_thickness_mm) < 25.0
    ):
        cand_tokens = [
            m.group(1) or m.group(2) for m in _MAINLINE_INCH_RE.finditer(non_ref_text)
        ] or [m.group(1) for m in _INCH_OD_RE.finditer(non_ref_text)]
        consistent_tokens = [
            tok
            for tok in cand_tokens
            if tok in _INCH_TO_MM and (_INCH_TO_MM[tok] / wall_thickness_mm) >= 25.0
        ]
        if override_mm := _pick_dominant_inch_mm(consistent_tokens):
            outside_diameter_mm = override_mm

    design_pressure_bar = _parse_float(dp_match.group(1) or dp_match.group(2)) if dp_match else None
    material_grade = ""
    smys_mpa: float | None = None
    grade_scores: dict[str, tuple[int, int, int]] = {}
    occ_idx = 0
    for ln in text.splitlines():
        folded_ln = dossier_service.fold_tr(ln)
        for m_gr in _GRADE_RE.finditer(ln):
            key = re.sub(r"\s+", "", m_gr.group(1)).upper()
            if key not in _GRADE_SMYS_MAP:
                continue
            prio = 2
            if any(tok in folded_ln for tok in ("ozel gecis", "istasyon", "istayon", "dere")):
                prio = 1
            elif any(tok in folded_ln for tok in ("api", "5l", "cap", "hat borusu", "grade")):
                prio = 3
            prev = grade_scores.get(key)
            if prev is None:
                grade_scores[key] = (prio, 1, -occ_idx)
            else:
                grade_scores[key] = (max(prev[0], prio), prev[1] + 1, prev[2])
            occ_idx += 1
    if grade_scores:
        best_key = max(grade_scores, key=lambda k: grade_scores[k])
        material_grade, smys_mpa = _GRADE_SMYS_MAP[best_key]

    return {
        "outside_diameter_mm": outside_diameter_mm,
        "wall_thickness_mm": wall_thickness_mm,
        "design_pressure_bar": design_pressure_bar,
        "material_grade": material_grade,
        "smys_mpa": smys_mpa,
    }


_ACT_CHAINAGE_RE = re.compile(r"(\d{1,3})\s*\+\s*(\d{3}(?:[.,]\d{1,2})?)")


def _extract_activity_profile_elevations(text: str) -> dict[str, float | None]:
    """BOTAŞ Test Aktivitesi Profili etiketlerinden (Hs, He, Hmax, Hmin) kotları çıkarır."""
    folded = dossier_service.fold_tr(text or "")

    def _find_elev(pattern: str) -> float | None:
        for m in re.finditer(pattern, folded):
            raw_num = m.group(1).replace("/", "7").replace(",", ".").rstrip(".")
            try:
                val = float(raw_num)
            except ValueError:
                continue
            if 0.0 <= val <= 5000.0:
                return round(val, 2)
        return None

    hs = _find_elev(r"\b[hi]s\s*[:=.]?\s*(\d{2,4}(?:[.,/][\d/]{0,2})?)")
    he = _find_elev(r"\b[hi]e\s*[:=.]?\s*(\d{2,4}(?:[.,/][\d/]{0,2})?)")
    hmax = _find_elev(r"\bh?max\s*[:=.]?\s*(\d{2,4}(?:[.,/][\d/]{0,2})?)")
    hmin = _find_elev(r"\bh?min\s*[:=.]?\s*(\d{2,4}(?:[.,/][\d/]{0,2})?)")

    for ref in (hs, he):
        if ref is None:
            continue
        if hmin is not None and hmin == float(int(hmin)) and int(hmin) == int(ref):
            hmin = ref
        if hmax is not None and hmax == float(int(hmax)) and int(hmax) == int(ref):
            hmax = ref

    endpoints = [v for v in (hs, he) if v is not None]
    if endpoints:
        if hmax is None:
            hmax = max(endpoints)
        else:
            hmax = max([hmax, *endpoints])
        if hmin is None:
            hmin = min(endpoints)
        else:
            hmin = min([hmin, *endpoints])

    return {
        "start_elevation_m": hs,
        "end_elevation_m": he,
        "highest_elevation_m": hmax,
        "lowest_elevation_m": hmin,
    }


def _extract_activity_profile_kp_span(text: str) -> tuple[float, float] | None:
    """BOTAŞ Aktivite Profilinden YM yerine gerçek EM (eğimli boru) KP aralığını çıkarır."""
    folded = dossier_service.fold_tr(text or "")
    has_activity_markers = any(tok in folded for tok in ("aktivite", "hmax", "hmin", "em:", "ym:"))
    if not has_activity_markers:
        return None

    def _parse_act_kp(raw: str) -> float | None:
        val = parse_kp_meters(raw)
        return round(val, 2) if val is not None else None

    ym_vals: list[float] = []
    for m in re.finditer(
        r"(?:(?<![a-z])(?:ym|tm|sm)|(?<=[\s:;,.|])[/']m)\s*[:=.]?\s*" + _ACT_CHAINAGE_RE.pattern,
        folded,
    ):
        val = _parse_act_kp(f"{m.group(1)}+{m.group(2)}")
        if val is not None:
            ym_vals.append(val)

    em_vals: list[float] = []
    for m in re.finditer(
        r"(?<![yt/'])\b(?:[vt]?em|m)\s*[:=.]?\s*" + _ACT_CHAINAGE_RE.pattern,
        folded,
    ):
        val = _parse_act_kp(f"{m.group(1)}+{m.group(2)}")
        if val is not None:
            em_vals.append(val)

    standalone_vals: list[float] = []
    for ln in folded.splitlines():
        if re.search(r"(?:(?<![a-z])(?:ym|tm|sm)|[/']m)\s*[:=.]", ln):
            continue
        for m in _ACT_CHAINAGE_RE.finditer(ln):
            val = _parse_act_kp(f"{m.group(1)}+{m.group(2)}")
            if val is not None:
                standalone_vals.append(val)

    em_banner = re.search(
        r"(?<![yt/'])\bem\s*[:=.]?\s*(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d{1,2})?)\s*"
        r"(?:&|--|–|—|-|to)\s*(?:em\s*[:=.]?\s*)?(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d{1,2})?)",
        folded,
    )
    if em_banner:
        bs = _parse_act_kp(em_banner.group(1))
        be = _parse_act_kp(em_banner.group(2))
        if bs is not None and be is not None and be > bs:
            return (bs, be)

    kp_banner = re.search(
        r"\bk[p]?\s*[:=.]?\s*(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d{1,2})?)\s*"
        r"(?:&|--|–|—|-|to)\s*(?:k[p]?\s*[:=.]?\s*)?(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d{1,2})?)",
        folded,
    )
    if kp_banner:
        bs = _parse_act_kp(kp_banner.group(1))
        be = _parse_act_kp(kp_banner.group(2))
        if bs is not None and be is not None and be > bs:
            # Antette önceki bölümün KP'si kopyalanıp unutulduysa ve tüm EM noktaları be sonrasında ise EM aralığını kullan
            if em_vals and min(em_vals) >= be - 0.5 and max(em_vals) > be + 10.0:
                s_em, e_em = min(em_vals), max(em_vals)
                if e_em > s_em:
                    return (s_em, e_em)
            # Antet başlangıcına veya bitişine YM yazıldıysa Eğik Mesafe (EM) KP değerlerini önceliklendir
            bs_is_ym = any(abs(bs - yv) <= 1.0 for yv in ym_vals)
            bs_is_em = any(abs(bs - ev) <= 1.0 for ev in em_vals)
            if bs_is_ym and not bs_is_em and em_vals:
                bs = min(em_vals)
            be_is_ym = any(abs(be - yv) <= 1.0 for yv in ym_vals)
            be_is_em = any(abs(be - ev) <= 1.0 for ev in em_vals)
            if be_is_ym and not be_is_em and em_vals:
                be = max(em_vals)
            if be > bs:
                return (bs, be)

    if len(em_vals) >= 2 and max(em_vals) > min(em_vals):
        return (min(em_vals), max(em_vals))

    cands = sorted(
        set(em_vals) | {v for v in standalone_vals if not any(abs(v - yv) <= 1.0 for yv in ym_vals)}
    )
    if len(cands) >= 2 and cands[-1] > cands[0]:
        return (cands[0], cands[-1])
    return None


def _synthesize_activity_profile_points(
    s_m: float,
    e_m: float,
    elevs: dict[str, float | None],
) -> list[tuple[float, float]]:
    """İstasyon noktası olmayan tek paftada Hs/He/Hmax/Hmin değerlerinden kot profili oluşturur."""
    hs = elevs.get("start_elevation_m")
    he = elevs.get("end_elevation_m")
    hmax = elevs.get("highest_elevation_m")
    hmin = elevs.get("lowest_elevation_m")
    if hs is None and he is None:
        return []
    if hs is None:
        hs = he
    if he is None:
        he = hs
    assert hs is not None and he is not None
    pts: dict[float, float] = {round(s_m, 2): round(hs, 2), round(e_m, 2): round(he, 2)}
    span = e_m - s_m
    if span > 10.0:
        if hmin is not None and hmin < min(hs, he) - 0.1:
            pts[round(s_m + span * 0.35, 2)] = round(hmin, 2)
        if hmax is not None and hmax > max(hs, he) + 0.1:
            t_pos = 0.68 if len(pts) > 2 else 0.5
            pts[round(s_m + span * t_pos, 2)] = round(hmax, 2)
    return sorted(pts.items(), key=lambda item: item[0])


def _apply_activity_elevations_to_single_draft(
    result: dict[str, Any],
    elevs: dict[str, float | None],
) -> None:
    drafts = result.get("draft_sections") or []
    if len(drafts) != 1:
        return
    d0 = drafts[0]
    for key in (
        "start_elevation_m",
        "end_elevation_m",
        "highest_elevation_m",
        "lowest_elevation_m",
    ):
        val = elevs.get(key)
        if val is not None:
            d0[key] = round(val, 2)


def _extract_procedure_section_tables(text: str) -> list[dict[str, Any]]:
    """Didim Revize tipi hidrostatik test prosedürü PDF tablolarından alt kesitleri ve kotları çıkarır."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return []

    banner_tokens: list[str] = []
    for ln in lines[:8]:
        if re.search(r"test\s*hesaplamalar", dossier_service.fold_tr(ln)):
            break
        found = re.findall(
            r"(?:SECTION|B[ÖO]L[ÜU]M|KES[İI][MT])?\s*\b(\d{1,3}\s*-\s*[A-Za-z])\b",
            ln,
            re.IGNORECASE,
        )
        if found:
            banner_tokens.extend(re.sub(r"\s+", "", tok).upper() for tok in found)

    rows_out: list[dict[str, Any]] = []
    for idx, ln in enumerate(lines):
        folded = dossier_service.fold_tr(ln)
        if not (
            "baslangic kp" in folded
            and "bitis kp" in folded
            and "baslangic kotu" in folded
            and "bitis kotu" in folded
        ):
            continue
        if idx + 1 >= len(lines):
            continue
        data_ln = lines[idx + 1]
        kp_matches = list(_CHAINAGE_RE.finditer(data_ln))
        if len(kp_matches) < 2:
            continue
        start_m = parse_kp_meters(f"{kp_matches[0].group(1)}+{kp_matches[0].group(2)}")
        end_m = parse_kp_meters(f"{kp_matches[1].group(1)}+{kp_matches[1].group(2)}")
        if start_m is None or end_m is None or end_m <= start_m:
            continue
        tail = data_ln[kp_matches[1].end() :]
        nums = [
            v
            for tok in re.findall(r"-?\d+(?:[.,]\d+)?", tail)
            if (v := _parse_float(tok)) is not None
        ]
        if len(nums) < 5:
            continue
        hs, he, hmax, hmin = nums[1], nums[2], nums[3], nums[4]

        sec_no: str | None = None
        if idx > 0:
            prev_line = lines[idx - 1]
            m_prev = re.search(
                r"\b(?:SECTION|B[ÖO]L[ÜU]M|KES[İI][MT])\s*[:#-]?\s*(\d{1,3}\s*-\s*[A-Za-z])\b",
                prev_line,
                re.IGNORECASE,
            )
            if m_prev:
                sec_no = dossier_service.normalize_section_no(f"BÖLÜM {m_prev.group(1)}")
        row_idx = len(rows_out)
        if not sec_no and row_idx < len(banner_tokens):
            sec_no = dossier_service.normalize_section_no(f"BÖLÜM {banner_tokens[row_idx]}")
        if not sec_no:
            sec_no = f"BÖLÜM {row_idx + 1}"

        # Header satırında "Max Kot (m) - 25+400 Min Kot(m) - 34+400" gibi KP ipuçlarını da al
        max_kp_m: float | None = None
        min_kp_m: float | None = None
        if m_max_kp := re.search(
            r"max\s*kot[^-\n]*-\s*(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)",
            folded,
        ):
            cand_m = parse_kp_meters(m_max_kp.group(1))
            if cand_m is not None and start_m <= cand_m <= end_m:
                max_kp_m = round(cand_m, 1)
        if m_min_kp := re.search(
            r"min\s*kot[^-\n]*-\s*(\d{1,3}\s*\+\s*\d{3}(?:[.,]\d+)?)",
            folded,
        ):
            cand_m = parse_kp_meters(m_min_kp.group(1))
            if cand_m is not None and start_m <= cand_m <= end_m:
                min_kp_m = round(cand_m, 1)

        rows_out.append(
            {
                "section_no": sec_no,
                "start_m": round(start_m, 1),
                "end_m": round(end_m, 1),
                "start_elevation_m": round(hs, 3),
                "end_elevation_m": round(he, 3),
                "highest_elevation_m": round(hmax, 3),
                "lowest_elevation_m": round(hmin, 3),
                "max_kp_m": max_kp_m,
                "min_kp_m": min_kp_m,
            }
        )
    return rows_out


def parse_plan_profile_text(
    text: str,
    *,
    max_section_length_m: float = 12_000.0,
    max_elevation_diff_m: float | None = None,
    file_name: str | None = None,
) -> dict[str, Any]:
    """Plan-profil metninden KP istasyonlarını, kotları ve taslak kesitleri üretir."""
    max_len = max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0))
    max_elev_diff = (
        float(max_elevation_diff_m)
        if max_elevation_diff_m is not None and max_elevation_diff_m > 0
        else None
    )

    # 1) Boru hattı üst verileri (varsa)
    pipe_meta = _extract_pipe_meta(text)
    outside_diameter_mm = pipe_meta["outside_diameter_mm"]
    wall_thickness_mm = pipe_meta["wall_thickness_mm"]
    design_pressure_bar = pipe_meta["design_pressure_bar"]
    material_grade = pipe_meta["material_grade"]
    smys_mpa = pipe_meta["smys_mpa"]

    # 2) İstasyon + Kot noktaları
    station_elev_map: dict[float, float] = {}
    for m in _STATION_ELEV_RE.finditer(text):
        kp_m = parse_kp_meters(m.group(1))
        elev = _parse_float(m.group(2))
        if kp_m is not None and elev is not None and -200.0 <= elev <= 5000.0:
            station_elev_map[round(kp_m, 1)] = elev

    profile_points = _filter_elevation_outliers(
        sorted(station_elev_map.items(), key=lambda item: item[0])
    )

    # 3) Tüm KP istasyonları
    all_stations: set[float] = {st for st, _ in profile_points}
    for m in _CHAINAGE_RE.finditer(text):
        kp_m = parse_kp_meters(f"{m.group(1)}+{m.group(2)}")
        if kp_m is not None:
            all_stations.add(round(kp_m, 1))

    if not profile_points:
        for st_m, kot in dossier_service.extract_elevasyon_table_rows(text):
            station_elev_map[st_m] = kot
            all_stations.add(st_m)
        profile_points = sorted(station_elev_map.items(), key=lambda item: item[0])

    sorted_stations = sorted(all_stations)

    # 4) Açıkça yazılmış kesitler var mı?
    proc_rows = _extract_procedure_section_tables(text)
    if not proc_rows and sorted_stations:
        filtered_stations = _filter_station_outliers(sorted_stations)
        if len(filtered_stations) != len(sorted_stations):
            sorted_stations = filtered_stations
            s_min, s_max = sorted_stations[0] - 0.5, sorted_stations[-1] + 0.5
            profile_points = [(st, el) for st, el in profile_points if s_min <= st <= s_max]
        sorted_stations = _trim_neighbor_sheet_kp_overflow(sorted_stations, profile_points)
    explicit_sections: list[tuple[str, float, float]] = []
    seen_spans: set[tuple[float, float]] = set()
    if proc_rows:
        # Prosedür tablosu varsa ham KP etiketlerini temizleyip tablonun gerçek kotlarını kullan
        station_elev_map = {}
        proc_pts: list[tuple[float, float]] = []
        for r in proc_rows:
            ps_m = float(r["start_m"])
            pe_m = float(r["end_m"])
            proc_pts.append((ps_m, float(r["start_elevation_m"])))
            proc_pts.append((pe_m, float(r["end_elevation_m"])))
            span_mid = round((ps_m + pe_m) / 2.0, 1)
            max_st = r["max_kp_m"] if r["max_kp_m"] is not None else span_mid
            min_st = r["min_kp_m"] if r["min_kp_m"] is not None else round((ps_m + pe_m) * 0.6, 1)
            if abs(max_st - ps_m) > 0.5 and abs(max_st - pe_m) > 0.5:
                proc_pts.append((float(max_st), float(r["highest_elevation_m"])))
            if (
                abs(min_st - ps_m) > 0.5
                and abs(min_st - pe_m) > 0.5
                and abs(min_st - float(max_st)) > 0.5
            ):
                proc_pts.append((float(min_st), float(r["lowest_elevation_m"])))
            station_elev_map.update({round(st, 1): el for st, el in proc_pts})
        profile_points = sorted(station_elev_map.items(), key=lambda item: item[0])
        for r in proc_rows:
            span = (float(r["start_m"]), float(r["end_m"]))
            if span not in seen_spans:
                seen_spans.add(span)
                explicit_sections.append((str(r["section_no"]), span[0], span[1]))
    else:
        for m in _EXPLICIT_SECTION_RE.finditer(text):
            raw_no = (m.group(1) or m.group(2) or "").strip()
            s_m = parse_kp_meters(m.group(3))
            e_m = parse_kp_meters(m.group(4))
            if s_m is not None and e_m is not None and e_m > s_m:
                span = (round(s_m, 1), round(e_m, 1))
                if span not in seen_spans:
                    seen_spans.add(span)
                    explicit_sections.append((raw_no, span[0], span[1]))

    # Eğer açık kesit etiketi yoksa ama birden fazla "KP X+XXX - Y+YYY" pafta/aralık satırı varsa
    if not explicit_sections:
        range_spans: list[tuple[float, float]] = []
        for m in _KP_RANGE_RE.finditer(text):
            s_m = parse_kp_meters(m.group(1))
            e_m = parse_kp_meters(m.group(2))
            if s_m is not None and e_m is not None and e_m > s_m:
                span = (round(s_m, 1), round(e_m, 1))
                if span not in seen_spans:
                    seen_spans.add(span)
                    range_spans.append(span)
        range_spans.sort(key=lambda item: item[0])
        # Yalnızca kesintisiz ardışık kesit aralıkları ise doğrudan kullan (yol/dere geçiş notlarını ele)
        if (
            len(range_spans) >= 2
            and all(250.0 <= (e - s) <= max_len * 1.05 for s, e in range_spans)
            and all(
                abs(range_spans[i + 1][0] - range_spans[i][1]) <= 1.0
                for i in range(len(range_spans) - 1)
            )
        ):
            for idx, (s_m, e_m) in enumerate(range_spans, start=1):
                explicit_sections.append((f"K-{idx:02d}", s_m, e_m))

    warnings: list[str] = []
    strategy = "explicit"

    # 5) Taslak kesit sınırlarının belirlenmesi
    spans: list[tuple[str, float, float]] = []
    if explicit_sections:
        explicit_sections.sort(key=lambda item: item[1])
        for idx, (raw_no, s_m, e_m) in enumerate(explicit_sections, start=1):
            # Tek bir açık kesit varsa yalnızca NGTL 5007 üst sınırı (20.000 m) aşıldığında böl
            if len(explicit_sections) == 1 and (e_m - s_m) > 20_000.0:
                strategy = "auto_split"
                break
            upper_no = raw_no.upper()
            if proc_rows or upper_no.startswith(("K-", "S-")):
                sec_no = raw_no
            else:
                sec_no = f"K-{idx:02d}"
            spans.append((sec_no, s_m, e_m))

    if not spans:
        activity_span = _extract_activity_profile_kp_span(text) if not explicit_sections else None
        single_lbl = (
            _extract_single_section_label(text, file_name) if not explicit_sections else None
        )
        if (
            single_lbl
            and activity_span is not None
            and (activity_span[1] - activity_span[0]) <= 20_000.0
        ):
            strategy = "explicit"
            s_act, e_act = activity_span
            spans = [(single_lbl, s_act, e_act)]
            sorted_stations = sorted(
                {st for st in sorted_stations if s_act - 0.5 <= st <= e_act + 0.5} | {s_act, e_act}
            )
        elif (
            single_lbl
            and len(sorted_stations) >= 2
            and (sorted_stations[-1] - sorted_stations[0]) <= 20_000.0
        ):
            strategy = "explicit"
            spans = [(single_lbl, sorted_stations[0], sorted_stations[-1])]
        else:
            strategy = "auto_split"
            spans, split_warnings = _auto_split_spans(
                sorted_stations=sorted_stations,
                profile_points=profile_points,
                max_len=max_len,
                max_elev_diff=max_elev_diff,
            )
            warnings.extend(split_warnings)

    act_elevs: dict[str, float | None] | None = None
    if len(spans) == 1 and len(profile_points) < 2:
        cand_elevs = _extract_activity_profile_elevations(text)
        if (
            cand_elevs.get("start_elevation_m") is not None
            or cand_elevs.get("end_elevation_m") is not None
        ):
            act_elevs = cand_elevs
            profile_points = _synthesize_activity_profile_points(
                spans[0][1], spans[0][2], cand_elevs
            )

    # 6) Taslak kesit nesnelerini ve ardışık KP süreklilik kontrolünü oluştur
    response = _assemble_scan_response(
        strategy=strategy,
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max_len,
        outside_diameter_mm=outside_diameter_mm,
        wall_thickness_mm=wall_thickness_mm,
        design_pressure_bar=design_pressure_bar,
        material_grade=str(material_grade or ""),
        smys_mpa=smys_mpa,
        warnings=warnings,
    )
    if act_elevs is not None:
        _apply_activity_elevations_to_single_draft(response, act_elevs)
    elif proc_rows:
        proc_by_no = {str(r["section_no"]): r for r in proc_rows}
        for draft in response.get("draft_sections") or []:
            matched = proc_by_no.get(str(draft.get("section_no") or ""))
            if not matched:
                continue
            for ek in (
                "start_elevation_m",
                "end_elevation_m",
                "highest_elevation_m",
                "lowest_elevation_m",
            ):
                draft[ek] = matched[ek]
    return response


def _auto_split_spans(
    *,
    sorted_stations: list[float],
    profile_points: list[tuple[float, float]],
    max_len: float,
    max_elev_diff: float | None,
) -> tuple[list[tuple[str, float, float]], list[str]]:
    """KP istasyon aralığını max_len ve opsiyonel kot farkı sınırına göre taslak kesitlere böler."""
    warnings: list[str] = []
    if len(sorted_stations) >= 2:
        min_kp = sorted_stations[0]
        max_kp = sorted_stations[-1]
    else:
        min_kp = 0.0
        max_kp = max_len
        warnings.append(
            "Dosya içinde standart KP (ör. 0+000) istasyonu bulunamadı; varsayılan taslak aralık üretildi."
        )

    spans: list[tuple[str, float, float]] = []
    cursor = min_kp
    sec_idx = 1
    while cursor < max_kp - 0.5:
        target_end = min(cursor + max_len, max_kp)

        # Kot farkı sınırı verilmişse ve bu aralıkta kot farkı sınırı aşıyorsa daha erken kes
        if max_elev_diff is not None and profile_points:
            in_window = [(st, el) for st, el in profile_points if cursor < st <= target_end]
            running_min = _interpolate_elevation(profile_points, cursor)
            running_max = running_min
            for st, el in in_window:
                running_min = el if running_min is None else min(running_min, el)
                running_max = el if running_max is None else max(running_max, el)
                if (
                    running_min is not None
                    and running_max is not None
                    and (running_max - running_min) > max_elev_diff
                    and (st - cursor) >= 1000.0
                ):
                    target_end = st
                    break

        # Kalan kuyruk çok kısaysa (< %15 max_len) ve toplam 20.000 m'yi aşmıyorsa birleştir
        remaining = max_kp - target_end
        if 0 < remaining < max_len * 0.15 and (max_kp - cursor) <= 20_000.0:
            target_end = max_kp

        spans.append((f"K-{sec_idx:02d}", round(cursor, 1), round(target_end, 1)))
        cursor = target_end
        sec_idx += 1
    return spans, warnings


_LANDMARK_NOISE_PHRASES: tuple[str, ...] = (
    "HIDROSTATIK TEST PROFIL",
    "PLAN PROFIL",
    "BOT-TYP-",
    "TMK-OGP-",
    "BORU HATLARI ILE",
    "MUTEAHHIT",
    "TASIMA A.S",
    "OLCULERI",
    "ZEMIN KOTU",
)


def _fold_ascii(text: str) -> str:
    return (
        text.replace("İ", "i")
        .replace("I", "i")
        .replace("ı", "i")
        .replace("Ş", "s")
        .replace("ş", "s")
        .replace("Ğ", "g")
        .replace("ğ", "g")
        .replace("Ü", "u")
        .replace("ü", "u")
        .replace("Ö", "o")
        .replace("ö", "o")
        .replace("Ç", "c")
        .replace("ç", "c")
        .lower()
    )


def _classify_landmark_text(text: str) -> str | None:
    cleaned = " ".join(text.split()).strip()
    if len(cleaned) < 3 or len(cleaned) > 120:
        return None
    if not any(ch.isalpha() for ch in cleaned):
        return None
    if _CHAINAGE_RE.fullmatch(cleaned) or _CAD_SECTION_LABEL_RE.match(cleaned):
        return None
    folded = _fold_ascii(cleaned)
    folded_upper = folded.upper()
    if any(phrase in folded_upper for phrase in _LANDMARK_NOISE_PHRASES):
        return None

    cls_hit = scanned_profile_ocr.classify_feature_text(cleaned)
    if cls_hit is not None:
        feat_kind = cls_hit[0]
        if feat_kind == "pig_station":
            return "pig"
        if feat_kind == "valve_station":
            return "valve"
        return feat_kind

    if any(tok in folded for tok in ("pig", "istasyon", "launcher", "receiver")):
        return "pig"
    if any(tok in folded for tok in ("kgm", "yol gecis")):
        return "highway" if "kgm" in folded else "road"
    if any(tok in folded for tok in ("vana", "bv-")):
        return "valve"
    return None


def _dedupe_landmarks(raw: list[tuple[float, str, str]]) -> list[tuple[float, str, str]]:
    ordered = sorted(raw, key=lambda item: (item[0], item[1], item[2]))
    kept: list[tuple[float, str, str]] = []
    for st_m, kind, label in ordered:
        folded_lbl = label.casefold()
        if any(
            abs(st_m - k_st) <= 150.0 and kind == k_kind and folded_lbl == k_lbl.casefold()
            for k_st, k_kind, k_lbl in kept
        ):
            continue
        kept.append((st_m, kind, label))
    return kept


def _interp_plan_coord(
    plan_track: Sequence[tuple[float, float, float]],
    target_kp: float,
) -> tuple[float, float] | None:
    if len(plan_track) < 2:
        return None
    if target_kp <= plan_track[0][0]:
        return (round(plan_track[0][1], 3), round(plan_track[0][2], 3))
    if target_kp >= plan_track[-1][0]:
        return (round(plan_track[-1][1], 3), round(plan_track[-1][2], 3))
    for i in range(1, len(plan_track)):
        k0, x0, z0 = plan_track[i - 1]
        k1, x1, z1 = plan_track[i]
        if target_kp <= k1:
            span = k1 - k0
            frac = (target_kp - k0) / span if span > 1e-6 else 0.0
            return (
                round(x0 + frac * (x1 - x0), 3),
                round(z0 + frac * (z1 - z0), 3),
            )
    return (round(plan_track[-1][1], 3), round(plan_track[-1][2], 3))


def _slice_section_profile_points(
    profile_points: list[tuple[float, float]],
    s_m: float,
    e_m: float,
    *,
    plan_track: Sequence[tuple[float, float, float]] | None = None,
) -> list[dict[str, float]]:
    if len(profile_points) < 2 or e_m <= s_m:
        return []
    length_m = round(e_m - s_m, 2)
    pts_map: dict[float, float] = {}
    start_el = _interpolate_elevation(profile_points, s_m)
    if start_el is not None:
        pts_map[0.0] = round(start_el, 2)
    for st, el in profile_points:
        if s_m < st < e_m:
            pts_map[round(st - s_m, 2)] = round(el, 2)
    end_el = _interpolate_elevation(profile_points, e_m)
    if end_el is not None:
        pts_map[length_m] = round(end_el, 2)

    ordered = sorted(pts_map.items(), key=lambda item: item[0])
    if len(ordered) > 120:
        min_idx = min(range(len(ordered)), key=lambda idx: ordered[idx][1])
        max_idx = max(range(len(ordered)), key=lambda idx: ordered[idx][1])
        keep: set[int] = {0, len(ordered) - 1, min_idx, max_idx}
        slots = 120 - len(keep)
        if slots > 0:
            step = (len(ordered) - 1) / float(slots + 1)
            for slot in range(1, slots + 1):
                keep.add(min(len(ordered) - 1, round(slot * step)))
        ordered = [ordered[idx] for idx in sorted(keep)][:120]
    out: list[dict[str, float]] = []
    for d, z in ordered:
        entry: dict[str, float] = {"station_m": d, "elevation_m": z}
        if plan_track:
            coords = _interp_plan_coord(plan_track, s_m + d)
            if coords is not None:
                entry["plan_x_m"] = coords[0]
                entry["plan_z_m"] = coords[1]
        out.append(entry)
    return out


def _slice_section_landmarks(
    landmarks: list[tuple[float, str, str]] | None,
    profile_points: list[tuple[float, float]],
    s_m: float,
    e_m: float,
    extras_map: dict[tuple[float, str, str], tuple[str, float | None]] | None = None,
) -> list[dict[str, Any]]:
    if not landmarks or e_m <= s_m:
        return []
    length_m = round(e_m - s_m, 2)
    result: list[dict[str, Any]] = []
    for st_m, kind, label in landmarks:
        if s_m - 25.0 <= st_m <= e_m + 25.0:
            rel_m = round(max(0.0, min(length_m, st_m - s_m)), 1)
            el = _interpolate_elevation(profile_points, st_m)
            prot, span_m = (
                extras_map.get((st_m, kind, label), ("", None)) if extras_map else ("", None)
            )
            if not prot:
                prot = scanned_profile_ocr.extract_protection_code(label)
            entry: dict[str, Any] = {
                "station_m": rel_m,
                "kp": format_kp(st_m),
                "kind": kind,
                "label": label,
                "elevation_m": el,
                "protection_type": prot,
            }
            if span_m is not None and span_m > 0.0:
                entry["span_m"] = round(span_m, 2)
            result.append(entry)
            if len(result) >= 24:
                break
    return result


def _slice_wt_segments(
    wt_segments: Sequence[dict[str, float]] | None,
    s_m: float,
    e_m: float,
) -> tuple[list[dict[str, float]], float | None]:
    if not wt_segments or e_m <= s_m:
        return ([], None)
    sliced: list[dict[str, float]] = []
    totals: dict[float, float] = defaultdict(float)
    for seg in wt_segments:
        seg_s = max(s_m, float(seg["start_kp_m"]))
        seg_e = min(e_m, float(seg["end_kp_m"]))
        wt_val = round(float(seg["wall_thickness_mm"]), 2)
        if seg_e > seg_s + 0.05 and wt_val > 0.0:
            sliced.append(
                {
                    "start_kp_m": round(seg_s, 2),
                    "end_kp_m": round(seg_e, 2),
                    "wall_thickness_mm": wt_val,
                }
            )
            totals[wt_val] += seg_e - seg_s
    if not sliced:
        return ([], None)
    sliced.sort(key=lambda item: item["start_kp_m"])
    dominant_wt = max(totals, key=lambda wt: (totals[wt], wt)) if totals else None
    return (sliced, dominant_wt)


def _assemble_scan_response(
    *,
    strategy: str,
    spans: list[tuple[str, float, float]],
    sorted_stations: list[float],
    profile_points: list[tuple[float, float]],
    max_len: float,
    outside_diameter_mm: float | None,
    wall_thickness_mm: float | None,
    design_pressure_bar: float | None,
    material_grade: str,
    smys_mpa: float | None,
    warnings: list[str],
    landmarks: list[tuple[float, str, str]] | None = None,
    landmark_extras: dict[tuple[float, str, str], tuple[str, float | None]] | None = None,
    wt_segments: Sequence[dict[str, float]] | None = None,
    plan_track: Sequence[tuple[float, float, float]] | None = None,
    horizontal_curves_count: int = 0,
) -> dict[str, Any]:
    """Taslak kesit listesini, ardışık KP süreklilik kontrolünü ve çıktı sözlüğünü kurar."""
    draft_sections: list[dict[str, Any]] = []
    continuity_issues: list[str] = []

    for idx, (sec_no, s_m, e_m) in enumerate(spans):
        elevs = _elevations_for_span(profile_points, s_m, e_m)
        start_kp_str = format_kp(s_m)
        end_kp_str = format_kp(e_m)
        length_m = round(e_m - s_m, 2)

        prev_end_kp: str | None = None
        continuity_ok = True
        continuity_note = "Başlangıç kesiti"
        if idx > 0:
            prev_s = draft_sections[idx - 1]
            prev_end_m = float(prev_s["end_m"])
            prev_end_kp = str(prev_s["end_kp"])
            delta_m = round(s_m - prev_end_m, 1)
            if abs(delta_m) <= 0.5:
                continuity_ok = True
                continuity_note = f"Önceki kesit ({prev_s['section_no']}) bitiş KP ({prev_end_kp}) ile tam eşleşiyor."
            else:
                continuity_ok = False
                kind = (
                    f"+{int(abs(delta_m))} m boşluk"
                    if delta_m > 0
                    else f"{int(abs(delta_m))} m bindirme"
                )
                continuity_note = (
                    f"{prev_s['section_no']} bitiş KP ({prev_end_kp}) ile "
                    f"{sec_no} başlangıç KP ({start_kp_str}) eşleşmiyor ({kind})."
                )
                continuity_issues.append(continuity_note)

        sliced_wt, dom_wt = _slice_wt_segments(wt_segments, s_m, e_m)
        sec_draft: dict[str, Any] = {
            "section_no": sec_no,
            "start_kp": start_kp_str,
            "end_kp": end_kp_str,
            "start_m": s_m,
            "end_m": e_m,
            "length_m": length_m,
            "description": f"Plan-Profil Taslak Kesit {sec_no} (KP {start_kp_str} – {end_kp_str})",
            "start_elevation_m": elevs["start_elevation_m"],
            "end_elevation_m": elevs["end_elevation_m"],
            "highest_elevation_m": elevs["highest_elevation_m"],
            "lowest_elevation_m": elevs["lowest_elevation_m"],
            "outside_diameter_mm": outside_diameter_mm,
            "wall_thickness_mm": dom_wt if dom_wt is not None else wall_thickness_mm,
            "design_pressure_bar": design_pressure_bar,
            "material_grade": material_grade,
            "smys_mpa": smys_mpa,
            "prev_end_kp": prev_end_kp,
            "continuity_ok": continuity_ok,
            "continuity_note": continuity_note,
            "profile_points": _slice_section_profile_points(
                profile_points, s_m, e_m, plan_track=plan_track
            ),
            "landmarks": _slice_section_landmarks(
                landmarks, profile_points, s_m, e_m, extras_map=landmark_extras
            ),
        }
        if sliced_wt:
            sec_draft["wt_segments"] = sliced_wt
        draft_sections.append(sec_draft)

    top_profile_points: list[dict[str, Any]] = []
    for st, el in profile_points[:500]:
        pt_row: dict[str, Any] = {"kp": format_kp(st), "station_m": st, "elevation_m": el}
        if plan_track:
            coords = _interp_plan_coord(plan_track, st)
            if coords is not None:
                pt_row["plan_x_m"] = coords[0]
                pt_row["plan_z_m"] = coords[1]
        top_profile_points.append(pt_row)

    top_wt_segments: list[dict[str, float]] = []
    for seg in wt_segments or []:
        try:
            s_k = round(float(seg["start_kp_m"]), 2)
            e_k = round(float(seg["end_kp_m"]), 2)
            wt_v = round(float(seg["wall_thickness_mm"]), 2)
        except (KeyError, TypeError, ValueError):
            continue
        if e_k > s_k + 0.05 and wt_v > 0.0:
            top_wt_segments.append({"start_kp_m": s_k, "end_kp_m": e_k, "wall_thickness_mm": wt_v})
    top_wt_segments.sort(key=lambda item: item["start_kp_m"])

    top_landmarks: list[dict[str, Any]] = []
    seen_top_lms: list[tuple[float, str, str]] = []
    for lm_kp, lm_kind, lm_label in landmarks or []:
        if any(abs(s - lm_kp) < 25.0 and k == lm_kind for s, k, _ in seen_top_lms):
            continue
        seen_top_lms.append((lm_kp, lm_kind, lm_label))
        extra = (landmark_extras or {}).get((lm_kp, lm_kind, lm_label), ("", None))
        el_v = _interpolate_elevation(profile_points, lm_kp)
        lm_item: dict[str, Any] = {
            "kp_m": round(lm_kp, 2),
            "kp": format_kp(lm_kp),
            "kind": lm_kind,
            "label": lm_label,
            "elevation_m": round(el_v, 2) if el_v is not None else None,
            "protection_type": extra[0] or "",
        }
        if extra[1] is not None and extra[1] > 0.0:
            lm_item["span_m"] = round(extra[1], 2)
        top_landmarks.append(lm_item)
    top_landmarks.sort(key=lambda item: float(item["kp_m"]))

    resp: dict[str, Any] = {
        "strategy": strategy,
        "station_count": len(sorted_stations),
        "elevation_point_count": len(profile_points),
        "min_kp": format_kp(sorted_stations[0]) if sorted_stations else "0+000",
        "max_kp": format_kp(sorted_stations[-1]) if sorted_stations else format_kp(max_len),
        "total_length_m": (
            round(sorted_stations[-1] - sorted_stations[0], 2)
            if len(sorted_stations) >= 2
            else round(sum(item["length_m"] for item in draft_sections), 2)
        ),
        "pipe_meta": {
            "outside_diameter_mm": outside_diameter_mm,
            "wall_thickness_mm": wall_thickness_mm,
            "design_pressure_bar": design_pressure_bar,
            "material_grade": material_grade,
            "smys_mpa": smys_mpa,
        },
        "profile_points": top_profile_points,
        "wt_segments": top_wt_segments,
        "landmarks": top_landmarks,
        "draft_sections": draft_sections,
        "continuity_ok": len(continuity_issues) == 0,
        "continuity_issues": continuity_issues,
        "warnings": warnings,
    }
    if horizontal_curves_count > 0:
        resp["horizontal_curves_count"] = horizontal_curves_count
    return resp


_CAD_SECTION_LABEL_RE = re.compile(
    r"^(?:TEST\s*)?(B[ÖO]L[ÜU]M[ÜU]?|KES[İI][MT]|SECTION)\s*[:#-]?\s*([A-Za-z0-9\-]+)$",
    re.IGNORECASE,
)


def _format_cad_section_label(prefix: str, code: str) -> str:
    upper_prefix = prefix.upper()
    upper_code = code.upper()
    if upper_prefix.startswith("KES"):
        return f"KESİM {upper_code}"
    if upper_code.startswith(("K-", "S-")):
        return upper_code
    return f"BÖLÜM {upper_code}"


def _filter_cad_vertical_spikes(
    points: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Vektör CAD grid çizgilerinden sızan tekil çerçeve/antet sıçrama noktalarını eler."""
    if len(points) < 3:
        return points
    cleaned: list[tuple[float, float]] = [points[0]]
    for idx in range(1, len(points) - 1):
        s_prev, e_prev = cleaned[-1]
        s_cur, e_cur = points[idx]
        s_next, e_next = points[idx + 1]
        dx = s_next - s_prev
        ratio = (s_cur - s_prev) / dx if dx > 1e-6 else 0.5
        e_interp = e_prev + (e_next - e_prev) * ratio
        neighbor_diff = abs(e_next - e_prev)
        if e_cur - max(e_prev, e_next) > 100.0 and e_cur - e_interp > max(
            120.0, neighbor_diff * 2.5
        ):
            continue
        cleaned.append((s_cur, e_cur))
    cleaned.append(points[-1])
    return cleaned


def _extract_cad_plan_profile_page(
    page: Any,
    reader: Any,
    *,
    pipe_meta: dict[str, Any],
    file_name: str | None = None,
    max_section_length_m: float = 12_000.0,
) -> dict[str, Any] | None:
    from pypdf.generic import ContentStream

    items: list[tuple[float, float, str]] = []

    def visitor(text: str, _cm: Any, tm: Any, _font_dict: Any, _font_size: Any) -> None:
        cleaned = text.replace("\xa0", " ").replace("\xad", "-").strip()
        if cleaned:
            items.append((float(tm[4]), float(tm[5]), cleaned))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return None

    # 1) KP ekseni etiketleri (1+000 .. 57+563)
    kp_ticks: list[tuple[float, float, float]] = []
    for x, y, text in items:
        m = re.fullmatch(r"(\d{1,4})\+(\d{3}(?:[.,]\d+)?)", text)
        if m:
            km_m = parse_kp_meters(f"{m.group(1)}+{m.group(2)}")
            if km_m is not None:
                kp_ticks.append((x, y, km_m))
    if len(kp_ticks) < 4:
        return None

    by_y: dict[int, list[tuple[float, float, float]]] = defaultdict(list)
    for x, y, km_m in kp_ticks:
        by_y[round(y / 50.0) * 50].append((x, y, km_m))
    kp_longest = max(by_y.values(), key=len)
    kp_band = sorted(kp_longest, key=lambda item: item[0])
    if len(kp_band) < 4:
        return None

    x0, y_axis, m0 = kp_band[0]
    x1, _, m1 = kp_band[-1]
    if abs(x1 - x0) < 1e-3 or m1 <= m0:
        return None

    has_zero = any(text == "0" and abs(y - y_axis) < 60.0 and x < x0 for x, y, text in items)
    min_kp_m = 0.0 if has_zero else m0
    max_kp_m = m1

    # 2) BÖLÜM / KESİM / SECTION etiketleri
    bolums: list[tuple[float, float, str]] = []
    for x, y, text in items:
        m = _CAD_SECTION_LABEL_RE.match(text)
        if m and y > y_axis + 200.0:
            bolums.append((x, y, _format_cad_section_label(m.group(1), m.group(2))))
    bolums.sort(key=lambda item: item[0])

    # 3) Kot ekseni (isteğe bağlı)
    elev_ticks: list[tuple[float, float, float]] = []
    for x, y, text in items:
        if re.fullmatch(r"\d{3,4}", text):
            val = int(text)
            if val % 100 == 0 and 100 <= val <= 4500:
                elev_ticks.append((x, y, float(val)))

    ey0: float | None = None
    el0: float = 0.0
    el1: float = 0.0
    scale_el_per_px: float | None = None
    max_elev_y = max((y for _, y, _ in elev_ticks), default=0.0)
    elev_x_counts: dict[int, list[float]] = defaultdict(list)
    for x, _y, _val in elev_ticks:
        elev_x_counts[round(x / 100.0) * 100].append(x)
    elev_axis_xs = [sum(xs) / len(xs) for xs in elev_x_counts.values() if len(xs) >= 5]
    if len(elev_ticks) >= 3:
        by_x: dict[int, list[tuple[float, float, float]]] = defaultdict(list)
        for ex_coord, ey_coord, eval_m in elev_ticks:
            by_x[round(ex_coord / 100.0) * 100].append((ex_coord, ey_coord, eval_m))
        elev_longest = max(by_x.values(), key=len)
        elev_band = sorted(elev_longest, key=lambda item: item[1])
        if len(elev_band) >= 3 and abs(elev_band[-1][1] - elev_band[0][1]) > 1e-3:
            ey0, el0 = elev_band[0][1], elev_band[0][2]
            ey1, el1 = elev_band[-1][1], elev_band[-1][2]
            scale_el_per_px = (el1 - el0) / (ey1 - ey0)

    # 4) Vektör içerik akışından dikey sınır, ızgara ve zemin profil çizgileri
    try:
        cs = ContentStream(page.get_contents(), reader)
    except Exception:
        return None

    try:
        page_height = abs(float(page.mediabox.height))
    except Exception:
        page_height = 2000.0
    min_vline_span = min(250.0, max(40.0, (page_height - 300.0) * 0.12))

    vlines: list[tuple[float, float, float]] = []
    cur_x: float | None = None
    cur_y: float | None = None
    for operands, operator in cs.operations:
        op = operator.decode("latin1") if isinstance(operator, bytes) else str(operator)
        if op == "m" and len(operands) == 2:
            cur_x, cur_y = float(operands[0]), float(operands[1])
        elif op == "l" and len(operands) == 2 and cur_x is not None and cur_y is not None:
            nx, ny = float(operands[0]), float(operands[1])
            if abs(nx - cur_x) < 2.0 and abs(ny - cur_y) > min_vline_span:
                vlines.append((cur_x, min(cur_y, ny), max(cur_y, ny)))
            cur_x, cur_y = nx, ny
        elif op in ("S", "s", "f", "F", "B", "b", "n"):
            cur_x, cur_y = None, None

    if not vlines:
        return None

    base_y = ey0 if ey0 is not None else y_axis + 50.0

    # Düzenli dikey CAD ızgara çizgilerinden KP kalibrasyonu (metin genişliği kaymasını önler)
    approx_m_per_px = (m1 - m0) / (x1 - x0)
    approx_km_px = 1000.0 / approx_m_per_px
    slope = approx_m_per_px
    intercept = m0 - slope * x0
    regular_grid_map: dict[float, float] = {}

    raw_grid_xs = sorted(
        x for x, y1, _y2 in vlines if abs(y1 - base_y) < 35.0 and x >= x0 - approx_km_px * 1.5
    )
    grid_xs: list[float] = []
    for gx in raw_grid_xs:
        if not grid_xs or abs(gx - grid_xs[-1]) > 2.0:
            grid_xs.append(gx)

    valid_diffs = [
        grid_xs[i + 1] - grid_xs[i]
        for i in range(len(grid_xs) - 1)
        if approx_km_px * 0.08 <= (grid_xs[i + 1] - grid_xs[i]) <= approx_km_px * 1.2
    ]
    if len(valid_diffs) >= 6:
        bins: dict[int, int] = defaultdict(int)
        for d in valid_diffs:
            bins[round(d / 5.0) * 5] += 1
        mode_bin, mode_count = max(bins.items(), key=lambda kv: kv[1])
        if mode_count >= 6:
            raw_step_px = statistics.median([d for d in valid_diffs if abs(d - mode_bin) <= 5.0])
            step_m = min(
                (100.0, 200.0, 250.0, 500.0, 1000.0),
                key=lambda c: abs(c - raw_step_px * approx_m_per_px),
            )
            if has_zero and abs(m0 - 1000.0) < 1.0:
                origin_cands = [
                    gx
                    for gx in grid_xs
                    if x0 - approx_km_px * 1.25 <= gx <= x0 - approx_km_px * 0.45
                ]
                origin_m_cand = 0.0
            else:
                origin_cands = [
                    gx
                    for gx in grid_xs
                    if x0 - approx_km_px * 0.15 <= gx <= x0 + approx_km_px * 0.40
                ]
                origin_m_cand = m0
            if origin_cands:
                origin_x = origin_cands[0]
                k_cands = [(origin_x, 0)]
                prev_gx, cur_k = origin_x, 0
                for gx in grid_xs:
                    if gx <= origin_x + raw_step_px * 0.5:
                        continue
                    dk = round((gx - prev_gx) / raw_step_px)
                    if (
                        1 <= dk <= 4
                        and abs((gx - prev_gx) - dk * raw_step_px) <= raw_step_px * 0.06
                    ):
                        cur_k += dk
                        prev_gx = gx
                        k_cands.append((gx, cur_k))
                if len(k_cands) >= 6:
                    reg_pairs = [(gx, origin_m_cand + k * step_m) for gx, k in k_cands]
                    regular_grid_map = dict(reg_pairs)
                    mx = sum(px for px, _ in reg_pairs) / len(reg_pairs)
                    mm = sum(pm for _, pm in reg_pairs) / len(reg_pairs)
                    denom = sum((px - mx) ** 2 for px, _ in reg_pairs)
                    if denom > 1e-6:
                        slope = sum((px - mx) * (pm - mm) for px, pm in reg_pairs) / denom
                        intercept = mm - slope * mx

    def x_to_m(x_val: float) -> float:
        if regular_grid_map:
            near = [gx for gx in regular_grid_map if abs(gx - x_val) <= 1.5]
            if near:
                return regular_grid_map[min(near, key=lambda gx: abs(gx - x_val))]
        return intercept + slope * x_val

    min_bolum_y = (
        min(item[1] for item in bolums)
        if bolums
        else ((max_elev_y + 200.0) if elev_ticks else (y_axis + 450.0))
    )
    # Bölüm sınır çizgileri: ara kot eksenlerini dışarıda bırakarak üst bölüm bandına uzanan dikeyler
    divider_y_thresh = max(min_bolum_y, max_elev_y + 200.0) if elev_ticks else min_bolum_y

    # Zemin kotu noktaları (eksen tabanından profil eğrisine uzanan dikey grid çizgileri)
    profile_map: dict[float, float] = {}
    if ey0 is not None and scale_el_per_px is not None:
        for x, y1, y2 in vlines:
            if abs(y1 - ey0) < 35.0 and y2 > base_y + 25.0 and y2 < divider_y_thresh:
                m_val = x_to_m(x)
                if min_kp_m - 100.0 <= m_val <= max_kp_m + 100.0:
                    el_val = el0 + (y2 - ey0) * scale_el_per_px
                    if el0 - 200.0 <= el_val <= el1 + 500.0:
                        st_clamped = round(max(min_kp_m, min(max_kp_m, m_val)), 1)
                        profile_map[st_clamped] = round(el_val, 1)
    profile_points = _filter_cad_vertical_spikes(
        sorted(profile_map.items(), key=lambda item: item[0])
    )

    raw_landmarks: list[tuple[float, str, str]] = []
    for x, y, text in items:
        if y <= y_axis + 80.0:
            continue
        kind = _classify_landmark_text(text)
        if kind is None:
            continue
        st_m = x_to_m(x)
        if min_kp_m - 150.0 <= st_m <= max_kp_m + 150.0:
            cleaned_label = " ".join(text.split()).strip()
            raw_landmarks.append(
                (round(max(min_kp_m, min(max_kp_m, st_m)), 1), kind, cleaned_label)
            )
    landmarks = _dedupe_landmarks(raw_landmarks)

    sorted_stations = sorted({*(item[2] for item in kp_band), min_kp_m, max_kp_m})
    max_len = max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0))
    strategy = "cad_profile"
    warnings: list[str] = []
    spans: list[tuple[str, float, float]] = []

    if len(bolums) >= 2:
        dividers = sorted(
            {
                round(x, 1)
                for x, y1, y2 in vlines
                if y1 <= base_y + 150.0
                and y2 >= divider_y_thresh
                and not (
                    any(abs(x - eax) < 80.0 for eax in elev_axis_xs) and y2 <= max_elev_y + 150.0
                )
            }
        )
        if len(dividers) < len(bolums) - 1:
            return None

        # Her BÖLÜM etiketini çevreleyen sol/sağ sınır çizgileriyle eşle
        for idx, (bx, _by, sec_label) in enumerate(bolums):
            left_divs = [dx for dx in dividers if dx < bx]
            right_divs = [dx for dx in dividers if dx > bx]
            sx = left_divs[-1] if left_divs else None
            ex = right_divs[0] if right_divs else None
            if idx == 0:
                s_m = min_kp_m
            elif sx is not None:
                s_m = round(max(min_kp_m, min(max_kp_m, x_to_m(sx))), 0)
            else:
                return None

            if idx == len(bolums) - 1:
                e_m = max_kp_m
            elif ex is not None:
                e_m = round(max(min_kp_m, min(max_kp_m, x_to_m(ex))), 0)
            else:
                return None

            if e_m <= s_m:
                return None
            spans.append((sec_label, s_m, e_m))
    elif len(bolums) == 1:
        spans = [(bolums[0][2], min_kp_m, max_kp_m)]
    else:
        if ey0 is None or scale_el_per_px is None or len(profile_points) < 4:
            return None
        page_text = "\n".join(t for _, _, t in items)
        single_lbl = _extract_single_section_label(page_text, file_name)
        if single_lbl and (max_kp_m - min_kp_m) <= 20_000.0:
            spans = [(single_lbl, min_kp_m, max_kp_m)]
        elif (max_kp_m - min_kp_m) <= max_len * 1.05:
            spans = [("K-01", min_kp_m, max_kp_m)]
        else:
            strategy = "auto_split"
            spans, warnings = _auto_split_spans(
                sorted_stations=sorted_stations,
                profile_points=profile_points,
                max_len=max_len,
                max_elev_diff=None,
            )

    return _assemble_scan_response(
        strategy=strategy,
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max_len,
        outside_diameter_mm=pipe_meta.get("outside_diameter_mm"),
        wall_thickness_mm=pipe_meta.get("wall_thickness_mm"),
        design_pressure_bar=pipe_meta.get("design_pressure_bar"),
        material_grade=str(pipe_meta.get("material_grade") or ""),
        smys_mpa=pipe_meta.get("smys_mpa"),
        warnings=warnings,
        landmarks=landmarks,
    )


def _extract_cad_plan_profile(
    pdf_path: str,
    *,
    pipe_meta: dict[str, Any],
    file_name: str | None = None,
    max_section_length_m: float = 12_000.0,
) -> dict[str, Any] | None:
    """CAD (vektör) plan-profil paftasından koordinat + dikey bölüm çizgileriyle kesitleri çıkarır."""
    try:
        import pypdf
    except Exception:
        return None

    try:
        reader = pypdf.PdfReader(pdf_path)
    except Exception:
        return None
    if not reader.pages:
        return None

    for page in reader.pages[:5]:
        extracted = _extract_cad_plan_profile_page(
            page,
            reader,
            pipe_meta=pipe_meta,
            file_name=file_name,
            max_section_length_m=max_section_length_m,
        )
        if extracted is not None:
            return extracted
    return None


def _extract_sideways_vector_bars(
    drawings: list[dict[str, Any]],
    *,
    page_width: float,
) -> list[tuple[float, float]]:
    """90 derece yan dönmüş CAD paftasındaki vektör kot çubuklarını (y_rel, uzunluk) olarak çıkarır."""
    vlines: list[tuple[float, float, float]] = []
    hlines: list[tuple[float, float, float]] = []
    for d in drawings:
        for it in d.get("items", []):
            if not it or it[0] != "l":
                continue
            p1, p2 = it[1], it[2]
            dx = abs(float(p2.x) - float(p1.x))
            dy = abs(float(p2.y) - float(p1.y))
            if dx < 1.5 and dy >= 80.0:
                vlines.append(
                    (
                        round((float(p1.x) + float(p2.x)) / 2.0, 2),
                        min(float(p1.y), float(p2.y)),
                        max(float(p1.y), float(p2.y)),
                    )
                )
            elif dy < 1.5 and dx >= 15.0:
                hlines.append(
                    (
                        round((float(p1.y) + float(p2.y)) / 2.0, 2),
                        min(float(p1.x), float(p2.x)),
                        max(float(p1.x), float(p2.x)),
                    )
                )
    if not vlines or not hlines:
        return []

    span_groups: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    for x, y1, y2 in vlines:
        if x > page_width * 0.65:
            continue
        key = (round(y1 / 15.0) * 15, round(y2 / 15.0) * 15)
        span_groups.setdefault(key, []).append((x, y1, y2))
    if not span_groups:
        return []

    best_group = max(
        span_groups.values(),
        key=lambda g: (len({round(v[0]) for v in g}), g[0][2] - g[0][1]),
    )
    if len({round(v[0]) for v in best_group}) < 2:
        return []

    base_x, y_start, y_end = max(best_group, key=lambda v: v[0])
    span_y = y_end - y_start
    if span_y < 80.0:
        return []

    by_y: dict[float, float] = {}
    for y, x1, x2 in hlines:
        if (
            y_start + 2.0 < y < y_end - 2.0
            and abs(x1 - base_x) <= 3.5
            and base_x + 15.0 < x2 < page_width - 25.0
        ):
            yk = round(y, 1)
            by_y[yk] = max(by_y.get(yk, 0.0), x2 - base_x)

    return [((y - y_start) / span_y, w) for y, w in sorted(by_y.items())]


def _sideways_text_score(text: str) -> int:
    folded = dossier_service.fold_tr(text or "")
    tokens = ("profil", "aktivite", "section", "bolum", "kesit", "hmax", "hmin", "kp:", "em:")
    return sum(1 for tok in tokens if tok in folded)


def _extract_sideways_cad_plan_profile(
    pdf_path: str,
    *,
    safe_name: str,
    max_section_length_m: float = 12_000.0,
    max_elevation_diff_m: float | None = None,
) -> dict[str, Any] | None:
    """Dikey (portre) sayfaya 90 derece yan basılmış vektörel CAD paftasını döndürüp OCR + vektörle okur."""
    drawings: list[Any] = []
    if importlib.util.find_spec("fitz") is not None:
        fitz = importlib.import_module("fitz")
        try:
            doc = fitz.open(pdf_path)
        except Exception:
            return None
        try:
            if len(doc) != 1:
                return None
            page = doc[0]
            rect = page.rect
            if rect.height <= rect.width * 1.1:
                return None
            embedded = (page.get_text("text") or "").strip()
            if len(embedded) >= 40:
                return None
            page_count = len(doc)
            page_width = float(rect.width)
            drawings = page.get_drawings()
            if not drawings:
                return None
        finally:
            doc.close()
    elif importlib.util.find_spec("pypdf") is not None:
        pypdf = importlib.import_module("pypdf")
        try:
            reader = pypdf.PdfReader(pdf_path)
            if len(reader.pages) != 1:
                return None
            page0 = reader.pages[0]
            page_width = float(page0.mediabox.width)
            page_height = float(page0.mediabox.height)
            if page_height <= page_width * 1.1:
                return None
            embedded = (page0.extract_text() or "").strip()
            if len(embedded) >= 40:
                return None
            contents = page0.get_contents()
            raw_stream = contents.get_data() if contents is not None else b""
            if len(re.findall(rb"\b(?:l|re|c)\b", raw_stream)) < 10:
                return None
            page_count = len(reader.pages)
        except Exception:
            return None
    else:
        return None

    rotate_deg = 270
    rotated_page = ocr_pdf_page_rotated(pdf_path, page_index=0, rotate_deg=270, zoom=3.2)
    if rotated_page is None or not rotated_page.text.strip():
        alt_page = ocr_pdf_page_rotated(pdf_path, page_index=0, rotate_deg=90, zoom=3.2)
        if alt_page is None or not alt_page.text.strip():
            return None
        rotated_page = alt_page
        rotate_deg = 90
    elif _sideways_text_score(rotated_page.text) < 2:
        alt_page = ocr_pdf_page_rotated(pdf_path, page_index=0, rotate_deg=90, zoom=3.2)
        if alt_page and _sideways_text_score(alt_page.text) > _sideways_text_score(
            rotated_page.text
        ):
            rotated_page = alt_page
            rotate_deg = 90

    parsed = parse_plan_profile_text(
        rotated_page.text,
        max_section_length_m=max_section_length_m,
        max_elevation_diff_m=max_elevation_diff_m,
        file_name=safe_name,
    )
    drafts = parsed.get("draft_sections") or []
    if not drafts:
        return None
    if (
        parsed.get("station_count", 0) < 2
        and len(drafts) == 1
        and drafts[0].get("start_m", 0) == 0
        and drafts[0].get("end_m", 0) == max_section_length_m
    ):
        return None

    if len(drafts) == 1:
        d0 = drafts[0]
        s_m = float(d0["start_m"])
        e_m = float(d0["end_m"])
        sec_no = str(d0["section_no"])
        elevs = _extract_activity_profile_elevations(rotated_page.text)
        hs = elevs.get("start_elevation_m")
        he = elevs.get("end_elevation_m")
        hmax = elevs.get("highest_elevation_m")
        hmin = elevs.get("lowest_elevation_m")
        bars = _extract_sideways_vector_bars(drawings, page_width=page_width)
        if (
            len(bars) >= 4
            and e_m > s_m
            and hmax is not None
            and hmin is not None
            and hmax > hmin + 0.5
        ):
            w_min = min(w for _, w in bars)
            w_max = max(w for _, w in bars)
            if w_max > w_min + 5.0:
                pt_map: dict[float, float] = {}
                for y_rel, w in bars:
                    t = y_rel if rotate_deg == 270 else (1.0 - y_rel)
                    st = round(s_m + t * (e_m - s_m), 1)
                    if st <= s_m + 1.0 or st >= e_m - 1.0:
                        continue
                    el = hmin + ((w - w_min) / (w_max - w_min)) * (hmax - hmin)
                    pt_map[st] = round(max(hmin, min(hmax, el)), 2)
                if hs is not None:
                    pt_map[round(s_m, 2)] = round(hs, 2)
                if he is not None:
                    pt_map[round(e_m, 2)] = round(he, 2)
                if len(pt_map) >= 4:
                    vec_points = sorted(pt_map.items(), key=lambda item: item[0])
                    pipe_meta = parsed.get("pipe_meta") or {}
                    sorted_stations = sorted({s_m, e_m} | {st for st, _ in vec_points})
                    parsed = _assemble_scan_response(
                        strategy="cad_profile",
                        spans=[(sec_no, s_m, e_m)],
                        sorted_stations=sorted_stations,
                        profile_points=vec_points,
                        max_len=max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0)),
                        outside_diameter_mm=pipe_meta.get("outside_diameter_mm"),
                        wall_thickness_mm=pipe_meta.get("wall_thickness_mm"),
                        design_pressure_bar=pipe_meta.get("design_pressure_bar"),
                        material_grade=str(pipe_meta.get("material_grade") or ""),
                        smys_mpa=pipe_meta.get("smys_mpa"),
                        warnings=[],
                    )
                    _apply_activity_elevations_to_single_draft(parsed, elevs)

    if parsed.get("elevation_point_count", 0) < 4:
        return None

    parsed["file_name"] = safe_name
    parsed["page_count"] = page_count
    parsed["extraction_method"] = "pdf-cad-rotated-ocr"
    parsed["detected_project_name"] = dossier_service.extract_project_name_from_text(
        rotated_page.text, max_lines=None
    )
    return parsed


_SUPPORTED_CAD_EXTENSIONS = {".dwg", ".dxf"}
_SUPPORTED_PLAN_PROFILE_EXTENSIONS = (
    (set(SUPPORTED_EXTENSIONS) - set(SPREADSHEET_EXTENSIONS))
    | _SUPPORTED_CAD_EXTENSIONS
    | set(STRUCTURED_PROFILE_EXTENSIONS)
)


_SKIP_SURVEY_CLOUD_LAYERS = frozenset(
    {
        "Y_KOT_NOKTASI",
        "NKOT",
        "N_TAKEOMETRI",
        "UCGEN_MODEL",
        "EGRI_1M",
        "EGRI_2M",
    }
)


def _emit_scan_progress(progress_callback: Callable[..., None] | None, **kwargs: Any) -> None:
    if progress_callback is None:
        return
    try:
        progress_callback(**kwargs)
    except Exception:
        pass


def _is_executable_file(path: Path) -> bool:
    if not path.is_file():
        return False
    if os.name == "nt":
        return True
    return os.access(str(path), os.X_OK)


def _find_dwg2dxf() -> str | None:
    """Paketlenmis veya sistemdeki LibreDWG dwg2dxf donusturucusunu bulur."""
    exe_names = ("dwg2dxf.exe", "dwg2dxf") if os.name == "nt" else ("dwg2dxf",)
    search_dirs: list[Path] = []

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = Path(meipass)
        search_dirs.extend([mp / "bin", mp])

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        search_dirs.extend([exe_dir / "_internal" / "bin", exe_dir / "bin", exe_dir])

    _parents = Path(__file__).resolve().parents
    if len(_parents) > 4:
        search_dirs.append(_parents[4] / "bundled_bin")

    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            search_dirs.append(Path(local_app) / "Programs" / "HYDRO Web" / "_internal" / "bin")

    for directory in search_dirs:
        for name in exe_names:
            cand = directory / name
            if _is_executable_file(cand):
                return str(cand)

    for name in exe_names:
        found = shutil.which(name)
        if found:
            return found

    extra_candidates: list[Path] = [
        Path(os.path.expanduser("~/.local/bin/dwg2dxf")),
        Path("/usr/local/bin/dwg2dxf"),
        Path("/opt/homebrew/bin/dwg2dxf"),
    ]
    if os.name == "nt":
        for pf_env in ("ProgramFiles", "ProgramFiles(x86)"):
            pf = os.environ.get(pf_env)
            if pf:
                extra_candidates.append(Path(pf) / "LibreDWG" / "dwg2dxf.exe")
        extra_candidates.append(Path("C:/LibreDWG/dwg2dxf.exe"))

    for cand in extra_candidates:
        if _is_executable_file(cand):
            return str(cand)
    return None


def _convert_dwg_to_dxf(
    dwg2dxf: str,
    dwg_path: str,
    work_dir: Path,
    *,
    minimal: bool = False,
    timeout_s: int = 180,
) -> Path:
    """Convert a DWG file to DXF inside an ASCII temp dir with LibreDWG tolerance."""
    in_dwg = work_dir / "input.dwg"
    if not in_dwg.exists():
        shutil.copy2(dwg_path, in_dwg)
    out_name = "output_min.dxf" if minimal else "output.dxf"
    out_dxf = work_dir / out_name
    if out_dxf.exists():
        try:
            out_dxf.unlink()
        except OSError:
            pass

    cmd = [dwg2dxf]
    if minimal:
        cmd.append("-m")
    cmd.extend(["-y", "-o", out_name, "input.dwg"])

    env = os.environ.copy()
    bin_dir = str(Path(dwg2dxf).resolve().parent)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    run_kwargs: dict[str, Any] = {
        "cwd": str(work_dir),
        "env": env,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout_s,
    }
    if os.name == "nt":
        run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        proc = subprocess.run(cmd, **run_kwargs)
    except subprocess.TimeoutExpired as exc:
        mode_lbl = " (--minimal)" if minimal else ""
        raise AppError(
            "dwg_convert_timeout",
            f"DWG donusturme{mode_lbl} islemi zaman asimina ugradi ({timeout_s}s).",
            status_code=504,
        ) from exc

    # LibreDWG routinely returns positive warning bitmasks even when a usable DXF was written.
    # Reject signal crashes (returncode < 0) or truncated DXFs missing a trailing EOF marker.
    if proc.returncode >= 0 and out_dxf.is_file() and out_dxf.stat().st_size > 0:
        has_eof = True
        if proc.returncode != 0:
            try:
                with out_dxf.open("rb") as fh:
                    fh.seek(max(0, out_dxf.stat().st_size - 512))
                    tail = fh.read()
                has_eof = b"EOF" in tail
            except OSError:
                has_eof = False
        if has_eof:
            if proc.returncode != 0:
                logger.warning(
                    "dwg2dxf exited rc=%s (minimal=%s) but produced valid %d-byte DXF",
                    proc.returncode,
                    minimal,
                    out_dxf.stat().st_size,
                )
            return out_dxf

    logger.warning(
        "dwg2dxf failed rc=%s minimal=%s stderr=%s stdout=%s",
        proc.returncode,
        minimal,
        (proc.stderr or "").strip()[:500],
        (proc.stdout or "").strip()[:500],
    )
    raise AppError(
        "dwg_convert_failed",
        "DWG dosyasi DXF bicimine donusturulemedi. Dosyayi kontrol edip tekrar deneyin.",
        status_code=422,
    )


def _sanitize_dxf_for_recovery(dxf_path: str) -> str | None:
    """LibreDWG cikisindaki handle=0 (code 5/105) ile bozuk SORTENTSTABLE/{BLKREFS kayitlarini temizler."""
    try:
        raw_dxf = Path(dxf_path).read_text(encoding="latin-1", errors="replace")
        lines = raw_dxf.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    except OSError:
        return None
    next_h = 0xFE00000
    changed = False
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        if i + 1 >= n:
            out.append(lines[i])
            break
        code = lines[i].strip()
        val = lines[i + 1].strip()
        if code == "0" and val == "SORTENTSTABLE":
            changed = True
            i += 2
            while i + 1 < n and lines[i].strip() != "0":
                i += 2
            continue
        if code == "102" and val == "{BLKREFS":
            changed = True
            i += 2
            while (
                i + 1 < n
                and lines[i].strip() != "0"
                and not (lines[i].strip() == "102" and lines[i + 1].strip() == "}")
            ):
                i += 2
            if i + 1 < n and lines[i].strip() == "102" and lines[i + 1].strip() == "}":
                i += 2
            continue
        if code in ("5", "105") and val == "0":
            out.append(lines[i])
            out.append(f"{next_h:X}")
            next_h += 1
            changed = True
            i += 2
            continue
        out.append(lines[i])
        out.append(lines[i + 1])
        i += 2
    if not changed:
        return None
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".dxf", encoding="latin-1", errors="replace", delete=False
    ) as tmp:
        tmp.write("\n".join(out) + "\n")
        return tmp.name


def _read_dxf_document(dxf_path: str, file_name: str | None = None):
    """DXF dosyasini once normal, basarisiz olursa ezdxf.recover ve yapisal temizlik ile acar."""
    import ezdxf
    from ezdxf import recover

    try:
        return ezdxf.readfile(dxf_path)
    except Exception as first_exc:
        try:
            doc, _auditor = recover.readfile(dxf_path)
            return doc
        except Exception as rec_exc:
            sanitized_path: str | None = None
            try:
                head_bytes = Path(dxf_path).read_bytes()[:4096]
                err_low = str(rec_exc).lower()
                looks_like_dxf = b"SECTION" in head_bytes or any(
                    tok in err_low for tok in ("handle", "sort")
                )
                if looks_like_dxf:
                    sanitized_path = _sanitize_dxf_for_recovery(dxf_path)
                    if sanitized_path:
                        try:
                            return ezdxf.readfile(sanitized_path)
                        except Exception:
                            doc, _auditor = recover.readfile(sanitized_path)
                            return doc
            except Exception as san_exc:
                logger.warning("DXF recover parse failed (%s): %s", file_name, san_exc)
            finally:
                if sanitized_path:
                    try:
                        os.unlink(sanitized_path)
                    except OSError:
                        pass
            logger.warning("DXF parse failed (%s): %s", file_name, first_exc)
            raise AppError(
                "cad_parse_error",
                "CAD dosyasi okunamadi. Gecerli bir DXF/DWG dosyasi yukleyin.",
                status_code=422,
            ) from first_exc


def _collect_layout_texts(layout) -> list[str]:
    """Bir DXF duzeninden (Model/PaperSpace) veya bloktan metin ve blok niteliklerini toplar."""
    texts: list[str] = []
    for entity in layout:
        etype = entity.dxftype()
        if etype == "TEXT":
            txt = str(entity.dxf.text or "").replace("\xa0", " ").strip()
            if txt:
                texts.append(txt)
        elif etype == "MTEXT":
            txt = str(getattr(entity, "plain_text")() or "").replace("\xa0", " ").strip()
            if txt:
                texts.append(txt)
        elif etype == "INSERT":
            for att in getattr(entity, "attribs", ()):
                txt = str(att.dxf.text or "").replace("\xa0", " ").strip()
                if txt:
                    texts.append(txt)
    return texts


def _extract_dxf_plan_profile(
    dxf_path: str,
    *,
    max_section_length_m: float,
    max_elevation_diff_m: float | None,
    file_name: str | None = None,
    profile_mode: str = "auto",
    progress_callback: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """DXF (veya dwg2dxf ile çevrilmiş DWG) paftasından KP, zemin kotu ve taslak kesitleri çıkarır."""
    try:
        import ezdxf  # noqa: F401
    except ModuleNotFoundError as exc:
        if exc.name == "ezdxf":
            raise AppError(
                "cad_dependency_missing",
                "CAD (.dxf/.dwg) dosyalarını okumak için 'ezdxf' paketi gerekli.",
                status_code=503,
            ) from exc
        logger.exception("ezdxf alt bagimliligi yuklenemedi (%s)", exc.name)
        raise AppError(
            "cad_dependency_import_error",
            f"CAD okuyucu alt bağımlılığı yüklenemedi ({exc.name}: {exc}).",
            status_code=503,
        ) from exc
    except ImportError as exc:
        logger.exception("ezdxf iceri aktarilirken hata olustu: %s", exc)
        raise AppError(
            "cad_dependency_import_error",
            f"CAD okuyucu (ezdxf/numpy) yüklenemedi: {exc}",
            status_code=503,
        ) from exc

    doc = _read_dxf_document(dxf_path, file_name=file_name)
    _emit_scan_progress(
        progress_callback,
        stage="dxf_parse",
        percent=60,
        detail="DXF varlıkları (KP / kot / bloklar) taranıyor...",
        engine="ezdxf",
    )

    msp = doc.modelspace()
    items: list[tuple[float, float, str, str]] = []
    dxf_vlines: list[tuple[float, float, float]] = []
    for entity in msp:
        etype = entity.dxftype()
        layer = str(getattr(entity.dxf, "layer", "") or "")
        if layer.strip().upper() in _SKIP_SURVEY_CLOUD_LAYERS:
            continue
        if etype == "TEXT":
            txt = str(entity.dxf.text or "").replace("\xa0", " ").strip()
            if txt:
                items.append((float(entity.dxf.insert.x), float(entity.dxf.insert.y), txt, layer))
        elif etype == "MTEXT":
            txt = str(getattr(entity, "plain_text")() or "").replace("\xa0", " ").strip()
            if txt:
                items.append((float(entity.dxf.insert.x), float(entity.dxf.insert.y), txt, layer))
        elif etype == "INSERT":
            for att in getattr(entity, "attribs", ()):
                txt = str(att.dxf.text or "").replace("\xa0", " ").strip()
                if txt:
                    items.append((float(att.dxf.insert.x), float(att.dxf.insert.y), txt, layer))
        elif etype == "LINE":
            x1, y1 = float(entity.dxf.start.x), float(entity.dxf.start.y)
            x2, y2 = float(entity.dxf.end.x), float(entity.dxf.end.y)
            if abs(x2 - x1) < 2.0 and abs(y2 - y1) > 20.0:
                dxf_vlines.append((0.5 * (x1 + x2), min(y1, y2), max(y1, y2)))
        elif etype == "LWPOLYLINE":
            try:
                pts = list(getattr(entity, "get_points")("xy"))
            except Exception:
                pts = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                fx1, fy1, fx2, fy2 = float(x1), float(y1), float(x2), float(y2)
                if abs(fx2 - fx1) < 2.0 and abs(fy2 - fy1) > 20.0:
                    dxf_vlines.append((0.5 * (fx1 + fx2), min(fy1, fy2), max(fy1, fy2)))

    paperspace_texts: list[str] = []
    for layout in getattr(doc, "layouts", ()):
        if str(getattr(layout, "name", "")).lower() == "model":
            continue
        paperspace_texts.extend(_collect_layout_texts(layout))

    block_texts: list[str] = []
    for blk in getattr(doc, "blocks", ()):
        if str(getattr(blk, "name", "")).startswith("*"):
            continue
        block_texts.extend(_collect_layout_texts(blk))

    _emit_scan_progress(
        progress_callback,
        stage="profile_parse",
        percent=78,
        detail="Profil noktaları ve kesit sınırları hesaplanıyor...",
    )

    msp_text = "\n".join(item[2] for item in items)
    ps_text = "\n".join(paperspace_texts)
    blk_text = "\n".join(block_texts)
    msp_and_blk_text = "\n".join(part for part in (msp_text, blk_text) if part)
    full_text = "\n".join(part for part in (ps_text, msp_text, blk_text) if part)
    max_len = max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0))
    max_elev_diff = (
        float(max_elevation_diff_m)
        if max_elevation_diff_m is not None and max_elevation_diff_m > 0
        else None
    )

    # 1) Boru hattı üst verileri (PaperSpace antet metinleri öncelikli, eksikler ModelSpace+Blok ile tamamlanır)
    msp_meta = _extract_pipe_meta(msp_and_blk_text)
    if ps_text.strip():
        ps_meta = _extract_pipe_meta(ps_text)
        pipe_meta = {
            key: (ps_meta[key] if ps_meta.get(key) not in (None, "") else msp_meta.get(key))
            for key in (
                "outside_diameter_mm",
                "wall_thickness_mm",
                "design_pressure_bar",
                "material_grade",
                "smys_mpa",
            )
        }
    else:
        pipe_meta = msp_meta
    outside_diameter_mm = pipe_meta["outside_diameter_mm"]
    wall_thickness_mm = pipe_meta["wall_thickness_mm"]
    design_pressure_bar = pipe_meta["design_pressure_bar"]
    material_grade = pipe_meta["material_grade"]
    smys_mpa = pipe_meta["smys_mpa"]

    if wall_thickness_mm is None:
        et_labels = [
            (x, y) for x, y, txt, _ in items if "et kalinligi" in dossier_service.fold_tr(txt)
        ]
        if et_labels:
            et_vals: list[float] = []
            for lx, ly in et_labels:
                for x, y, txt, _ in items:
                    if x > lx and abs(y - ly) <= 40.0:
                        m_wt = re.fullmatch(r"(\d{1,2}(?:[.,]\d{1,2}))", txt.strip())
                        if not m_wt:
                            continue
                        val = _parse_float(m_wt.group(1))
                        if val is not None and 3.0 <= val <= 35.0:
                            et_vals.append(round(val, 2))
            if et_vals:
                wall_thickness_mm = Counter(et_vals).most_common(1)[0][0]

    # 2) KP ekseni bandı (en yoğun yatay KP satırı)
    kp_candidates: list[tuple[float, float, float]] = []
    for x, y, txt, _ in items:
        m = re.fullmatch(r"(\d{1,3})\+(\d{3}(?:[.,]\d+)?)", txt.strip())
        if m:
            km_m = parse_kp_meters(f"{m.group(1)}+{m.group(2)}")
            if km_m is not None:
                kp_candidates.append((x, y, round(km_m, 2)))

    sorted_stations: list[float] = []
    profile_points: list[tuple[float, float]] = []
    kp_x_map: list[tuple[float, float]] = []
    kp_xs: list[float] = []
    kp_band_y: float | None = None
    dxf_landmarks: list[tuple[float, str, str]] = []

    def _nearest_kp_entry(x_val: float) -> tuple[float, float]:
        pos = bisect.bisect_left(kp_xs, x_val)
        if pos <= 0:
            return kp_x_map[0]
        if pos >= len(kp_x_map):
            return kp_x_map[-1]
        left = kp_x_map[pos - 1]
        right = kp_x_map[pos]
        return left if abs(x_val - left[0]) <= abs(right[0] - x_val) else right

    def _interp_dxf_kp(x_val: float) -> float:
        if x_val <= kp_x_map[0][0]:
            dx = kp_x_map[1][0] - kp_x_map[0][0]
            if abs(dx) > 1e-6:
                return (
                    kp_x_map[0][1]
                    + (x_val - kp_x_map[0][0]) * (kp_x_map[1][1] - kp_x_map[0][1]) / dx
                )
            return kp_x_map[0][1]
        if x_val >= kp_x_map[-1][0]:
            dx = kp_x_map[-1][0] - kp_x_map[-2][0]
            if abs(dx) > 1e-6:
                return (
                    kp_x_map[-1][1]
                    + (x_val - kp_x_map[-1][0]) * (kp_x_map[-1][1] - kp_x_map[-2][1]) / dx
                )
            return kp_x_map[-1][1]
        pos = bisect.bisect_right(kp_xs, x_val) - 1
        idx_k = max(0, min(len(kp_x_map) - 2, pos))
        kx0, km0 = kp_x_map[idx_k]
        kx1, km1 = kp_x_map[idx_k + 1]
        if abs(kx1 - kx0) > 1e-6:
            return km0 + (x_val - kx0) * (km1 - km0) / (kx1 - kx0)
        return km0

    if kp_candidates:
        by_y: dict[int, list[tuple[float, float, float]]] = defaultdict(list)
        for x, y, km_m in kp_candidates:
            by_y[round(y / 25.0) * 25].append((x, y, km_m))
        max_kp_band_len = max(len(b) for b in by_y.values())
        candidate_bands = [b for b in by_y.values() if len(b) >= 0.75 * max_kp_band_len]

        def _dxf_kp_band_score(band: list[tuple[float, float, float]]) -> tuple[int, int, int]:
            band_y = statistics.median([y for _, y, _ in band])
            label_bonus = 0
            for _ix, iy, itxt, _ in items:
                if abs(iy - band_y) > 45.0:
                    continue
                folded_lbl = dossier_service.fold_tr(itxt)
                if (
                    "egik" in folded_lbl or "boru boyu" in folded_lbl or "slope" in folded_lbl
                ) and "ara" not in folded_lbl:
                    label_bonus = max(label_bonus, 1000)
                elif "yatay" in folded_lbl and "ara" not in folded_lbl and label_bonus == 0:
                    label_bonus = -200
            grid_hits = sum(1 for _, _, km_m in band if abs(km_m % 20.0) < 0.05)
            return (label_bonus, grid_hits, len(band))

        kp_longest = max(candidate_bands, key=_dxf_kp_band_score)
        l_min_kp = min(km_m for _, _, km_m in kp_longest)
        l_max_kp = max(km_m for _, _, km_m in kp_longest)
        disjoint_bands = sum(
            1
            for b in by_y.values()
            if len(b) >= 4
            and (
                max(km_m for _, _, km_m in b) < l_min_kp - 100.0
                or min(km_m for _, _, km_m in b) > l_max_kp + 100.0
            )
        )
        if len(kp_longest) < 20 and len(kp_candidates) >= 25 and disjoint_bands >= 2:
            kp_band = sorted(kp_candidates, key=lambda entry: (entry[2], entry[0]))
        else:
            kp_band = sorted(kp_longest, key=lambda entry: entry[0])
        kp_x_map = sorted([(x, km_m) for x, _, km_m in kp_band], key=lambda entry: entry[0])
        kp_band_y = statistics.median([y for _, y, _ in kp_band])
        sorted_stations = sorted({km_m for _, km_m in kp_x_map})
        filtered_stations = _filter_station_outliers(sorted_stations)
        if len(filtered_stations) != len(sorted_stations) and filtered_stations:
            s_min, s_max = filtered_stations[0] - 0.5, filtered_stations[-1] + 0.5
            kp_x_map = [(x, km_m) for x, km_m in kp_x_map if s_min <= km_m <= s_max]
            kp_band = [(x, y, km_m) for x, y, km_m in kp_band if s_min <= km_m <= s_max]
            sorted_stations = filtered_stations
        kp_xs = [kx for kx, _ in kp_x_map]

        # 3) Boru kotu (oncelikli) / zemin kotu bandi: x koordinatlari KP bandiyla hizali sayisal kot satiri
        boru_y_hints = [
            y
            for x, y, txt, layer in items
            if txt.strip().upper()
            in {
                "BORU",
                "BORU KOTU",
                "BORU ÜST KOTU",
                "BORU UST KOTU",
                "BORU ALTI KOTU",
                "BORU TOP",
                "PIPE",
                "PIPE TOP",
                "PIPE ELEV",
            }
            and ("TABLO" in layer.upper() or x < kp_band[0][0])
        ]
        generic_elev_y_hints = [
            y
            for x, y, txt, layer in items
            if txt.strip().upper()
            in {"KOT", "KOT (M)", "ELEV", "ELEVATION", "ELEVATION (M)", "RAKIM"}
            and ("TABLO" in layer.upper() or x < kp_band[0][0])
        ]
        zemin_y_hints = [
            y
            for x, y, txt, layer in items
            if txt.strip().upper() in {"ZEMİN", "ZEMIN", "ZEMİN KOTU", "GROUND"}
            and ("TABLO" in layer.upper() or x < kp_band[0][0])
        ]
        preferred_y_hints = boru_y_hints or generic_elev_y_hints or zemin_y_hints
        excluded_y_hints = [
            y
            for _x, y, txt, _layer in items
            if any(
                bad in dossier_service.fold_tr(txt)
                for bad in (
                    "ara mesafe",
                    "toplam mesafe",
                    "yatay mesafe",
                    "egik mesafe",
                    "dusey mesafe",
                    "kazi sinifi",
                    "ozgul direnc",
                )
            )
        ]

        def _is_spacing_band(pts: list[tuple[float, float]]) -> bool:
            if len(pts) < 10:
                return False
            vals = [v for _, v in pts]
            small_cnt = sum(1 for v in vals if 0.5 <= v <= 25.0)
            twenty_cnt = sum(1 for v in vals if abs(v - 20.0) < 0.05)
            return small_cnt >= 0.8 * len(vals) and twenty_cnt >= 0.3 * len(vals)

        def _collect_elev_bands(x_tol: float) -> dict[int, list[tuple[float, float]]]:
            bands: dict[int, list[tuple[float, float]]] = defaultdict(list)
            if not kp_xs:
                return bands
            for x, y, txt, _ in items:
                m_el = re.fullmatch(r"(-?\d{2,4}(?:[.,]\d{1,3})?)", txt.strip())
                if not m_el:
                    continue
                val = _parse_float(m_el.group(1))
                if val is None or not (-200.0 <= val <= 5000.0):
                    continue
                nearest = _nearest_kp_entry(x)
                if abs(x - nearest[0]) <= x_tol:
                    bands[round(y / 20.0) * 20].append((x, val))
            return bands

        chosen_elev_band: list[tuple[float, float]] = []
        chosen_x_tol = 5.0
        use_interp_kp = False

        def _match_hint_row_band(hints: list[float]) -> list[tuple[float, float]]:
            if not (hints and len(kp_x_map) >= 2):
                return []
            kx_min = min(kx for kx, _ in kp_x_map)
            kx_max = max(kx for kx, _ in kp_x_map)
            row_bands: dict[int, list[tuple[float, float]]] = defaultdict(list)
            for x, y, txt, _ in items:
                if not (kx_min - 50.0 <= x <= kx_max + 50.0):
                    continue
                if not any(abs(y - hy) <= 45.0 for hy in hints):
                    continue
                m_el = re.fullmatch(r"(-?\d{2,4}(?:[.,]\d{1,3})?)", txt.strip())
                if not m_el:
                    continue
                val = _parse_float(m_el.group(1))
                if val is None or not (-200.0 <= val <= 5000.0):
                    continue
                yb = round(y / 20.0) * 20
                if any(abs(yb - ey) <= 30.0 for ey in excluded_y_hints):
                    continue
                row_bands[yb].append((x, val))
            valid_rows = [
                (yb, pts)
                for yb, pts in row_bands.items()
                if len(pts) >= 10 and not _is_spacing_band(pts)
            ]
            if not valid_rows:
                return []
            return max(valid_rows, key=lambda kv: len(kv[1]))[1]

        # Oncelik A: Boru kotu etiketi satiri (yoksa genel kot veya zemin kotu etiketi satiri)
        for hint_group in (boru_y_hints, generic_elev_y_hints, zemin_y_hints):
            matched_band = _match_hint_row_band(hint_group)
            if matched_band:
                chosen_elev_band = matched_band
                use_interp_kp = True
                break

        if not chosen_elev_band:
            elev_bands = _collect_elev_bands(chosen_x_tol)
            filtered_elev_bands = {
                yb: pts
                for yb, pts in elev_bands.items()
                if not any(abs(yb - ey) <= 30.0 for ey in excluded_y_hints)
                and not _is_spacing_band(pts)
            }
            if not any(len(pts) >= 10 for pts in filtered_elev_bands.values()):
                wide_bands = _collect_elev_bands(15.0)
                wide_filtered = {
                    yb: pts
                    for yb, pts in wide_bands.items()
                    if not any(abs(yb - ey) <= 30.0 for ey in excluded_y_hints)
                    and not _is_spacing_band(pts)
                }
                if any(len(pts) >= 10 for pts in wide_filtered.values()):
                    filtered_elev_bands = wide_filtered
                    chosen_x_tol = 15.0

            active_elev_bands = filtered_elev_bands or elev_bands
            if active_elev_bands:
                if preferred_y_hints:
                    valid_bands = [
                        (yb, pts) for yb, pts in active_elev_bands.items() if len(pts) >= 10
                    ]
                    if valid_bands:
                        closest_band = min(
                            valid_bands,
                            key=lambda kv: min(abs(kv[0] - zy) for zy in preferred_y_hints),
                        )
                        if min(abs(closest_band[0] - zy) for zy in preferred_y_hints) <= 60.0:
                            chosen_elev_band = closest_band[1]
                        else:
                            chosen_elev_band = max(valid_bands, key=lambda kv: len(kv[1]))[1]
                if not chosen_elev_band:
                    chosen_elev_band = max(active_elev_bands.values(), key=len)

        if chosen_elev_band and kp_xs:
            station_elev_map: dict[float, float] = {}
            for ex, el_val in chosen_elev_band:
                nearest_kp = _nearest_kp_entry(ex)
                if abs(nearest_kp[0] - ex) <= (15.0 if use_interp_kp else chosen_x_tol):
                    station_elev_map[round(nearest_kp[1], 1)] = round(el_val, 2)
                elif use_interp_kp:
                    st_m = _interp_dxf_kp(ex)
                    if sorted_stations[0] - 50.0 <= st_m <= sorted_stations[-1] + 50.0:
                        station_elev_map[
                            round(max(sorted_stations[0], min(sorted_stations[-1], st_m)), 1)
                        ] = round(el_val, 2)
            # Yogun KP ciziminde (50+ istasyon) salt 10 m eksen izgarasi (<6 nokta) gelmisse ele
            if (
                len(sorted_stations) >= 50
                and len(station_elev_map) < 6
                and station_elev_map
                and all(abs(el % 10.0) < 0.01 for el in station_elev_map.values())
            ):
                station_elev_map = {}
            profile_points = _filter_elevation_outliers(
                sorted(station_elev_map.items(), key=lambda entry: entry[0])
            )

    if len(kp_x_map) >= 2 and kp_band_y is not None:
        raw_dxf_landmarks: list[tuple[float, str, str]] = []
        min_kp_dxf = sorted_stations[0]
        max_kp_dxf = sorted_stations[-1]
        for x, y, txt, _ in items:
            if y <= kp_band_y + 10.0:
                continue
            kind = _classify_landmark_text(txt)
            if kind is None:
                continue
            st_m = _interp_dxf_kp(x)
            if min_kp_dxf - 150.0 <= st_m <= max_kp_dxf + 150.0:
                cleaned_label = " ".join(txt.split()).strip()
                raw_dxf_landmarks.append(
                    (round(max(min_kp_dxf, min(max_kp_dxf, st_m)), 1), kind, cleaned_label)
                )
        dxf_landmarks = _dedupe_landmarks(raw_dxf_landmarks)

    # Öncelik 1: CAD paftasında BÖLÜM / KESİM etiketleri + dikey sınır çizgileri
    strategy = "auto_split"
    spans: list[tuple[str, float, float]] = []
    warnings: list[str] = []

    if len(kp_x_map) >= 2 and kp_band_y is not None:
        bolums: list[tuple[float, float, str]] = []
        for x, y, txt, _ in items:
            if y > kp_band_y + 10.0:
                m_sec = _CAD_SECTION_LABEL_RE.match(txt)
                if m_sec:
                    bolums.append((x, y, _format_cad_section_label(m_sec.group(1), m_sec.group(2))))
        bolums.sort(key=lambda item: item[0])

        if len(bolums) >= 2 and dxf_vlines:
            min_bolum_y = min(item[1] for item in bolums)
            dividers = sorted(
                {
                    round(x, 1)
                    for x, y1, y2 in dxf_vlines
                    if y1 <= kp_band_y + 50.0 and y2 >= min_bolum_y - 20.0
                }
            )
            if len(dividers) >= len(bolums) - 1:
                min_kp_m = sorted_stations[0]
                max_kp_m = sorted_stations[-1]

                cad_spans: list[tuple[str, float, float]] = []
                valid_cad = True
                for idx_b, (bx, _by, sec_label) in enumerate(bolums):
                    left_divs = [dx for dx in dividers if dx < bx]
                    right_divs = [dx for dx in dividers if dx > bx]
                    cad_sx: float | None = left_divs[-1] if left_divs else None
                    cad_ex: float | None = right_divs[0] if right_divs else None
                    if idx_b == 0:
                        s_m = min_kp_m
                    elif cad_sx is not None:
                        s_m = round(max(min_kp_m, min(max_kp_m, _interp_dxf_kp(cad_sx))), 0)
                    else:
                        valid_cad = False
                        break

                    if idx_b == len(bolums) - 1:
                        e_m = max_kp_m
                    elif cad_ex is not None:
                        e_m = round(max(min_kp_m, min(max_kp_m, _interp_dxf_kp(cad_ex))), 0)
                    else:
                        valid_cad = False
                        break

                    if e_m <= s_m:
                        valid_cad = False
                        break
                    cad_spans.append((sec_label, s_m, e_m))

                if valid_cad and cad_spans:
                    strategy = "cad_profile"
                    spans = cad_spans
        elif (
            len(bolums) == 1
            and len(sorted_stations) >= 2
            and sorted_stations[-1] > sorted_stations[0]
        ):
            strategy = "cad_profile"
            spans = [(bolums[0][2], sorted_stations[0], sorted_stations[-1])]

    # Öncelik 2: Açık kesit metin aralıkları
    if not spans:
        text_check = parse_plan_profile_text(
            full_text,
            max_section_length_m=max_len,
            max_elevation_diff_m=max_elev_diff,
            file_name=file_name,
        )
        if text_check.get("strategy") == "explicit" and text_check.get("draft_sections"):
            strategy = "explicit"
            spans = [
                (str(sec["section_no"]), float(sec["start_m"]), float(sec["end_m"]))
                for sec in text_check["draft_sections"]
            ]

    if (
        not spans
        and len(sorted_stations) >= 2
        and (sorted_stations[-1] - sorted_stations[0]) <= 20_000.0
    ):
        single_lbl = _extract_single_section_label(full_text, file_name)
        if single_lbl:
            strategy = "explicit"
            spans = [(single_lbl, sorted_stations[0], sorted_stations[-1])]

    # Öncelik 3: Hidrostatik Test Profili modunda KP sınırlarıyla oynama; diğer modlarda otomatik bölme
    if not spans:
        if (profile_mode or "auto").strip().lower() == "hydrotest_section_profile" and len(
            sorted_stations
        ) >= 2:
            strategy = "explicit"
            fallback_lbl = Path(file_name).stem if file_name else "BÖLÜM 1"
            spans = [(fallback_lbl, sorted_stations[0], sorted_stations[-1])]
        else:
            strategy = "auto_split"
            spans, warnings = _auto_split_spans(
                sorted_stations=sorted_stations,
                profile_points=profile_points,
                max_len=max_len,
                max_elev_diff=max_elev_diff,
            )

    res = _assemble_scan_response(
        strategy=strategy,
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max_len,
        outside_diameter_mm=outside_diameter_mm,
        wall_thickness_mm=wall_thickness_mm,
        design_pressure_bar=design_pressure_bar,
        material_grade=str(material_grade or ""),
        smys_mpa=smys_mpa,
        warnings=warnings,
        landmarks=dxf_landmarks,
    )
    ps_proj = (
        dossier_service.extract_project_name_from_text(ps_text, max_lines=None)
        if ps_text.strip()
        else None
    )
    raw_proj = ps_proj or dossier_service.extract_project_name_from_text(full_text, max_lines=None)
    res["detected_project_name"] = _fix_turkish_mojibake(raw_proj)
    if not sorted_stations:
        unresolved_xrefs: list[str] = []
        for entity in msp:
            if entity.dxftype() != "INSERT":
                continue
            bname = str(getattr(entity.dxf, "name", "") or "")
            if not bname or bname.startswith("*"):
                continue
            try:
                has_children = any(True for _ in entity.virtual_entities())
            except Exception:
                has_children = False
            if not has_children and bname not in unresolved_xrefs:
                unresolved_xrefs.append(bname)
        if unresolved_xrefs:
            res["warnings"].append(
                f"Paftada harici XREF/blok eksik ({', '.join(unresolved_xrefs[:3])}); "
                "KP/kot verileri dis dosyada olabilir. Lutfen PDF paftasini yukleyin."
            )
    if not profile_points and "anahtar plan" in dossier_service.fold_tr(full_text):
        res["warnings"].append(
            "Pafta Anahtar Plan / İndeks paftası görünüyor; zemin profil kotları yer almıyor."
        )
    res["_classification_text"] = full_text
    return res


def _validate_plan_profile_magic_bytes(ext: str, data: bytes) -> None:
    """Validate uploaded file signature before invoking native/CAD/PDF parsers."""
    head = data[:8192]
    ok = False
    if ext == ".pdf":
        ok = b"%PDF-" in head[:1024]
    elif ext == ".dwg":
        ok = head[:6].startswith(b"AC10")
    elif ext == ".dxf":
        ok = b"SECTION" in head.upper() or head.startswith(b"AutoCAD Binary DXF")
    elif ext == ".png":
        ok = head.startswith(b"\x89PNG\r\n\x1a\n")
    elif ext in {".jpg", ".jpeg"}:
        ok = head.startswith(b"\xff\xd8\xff")
    elif ext in {".tif", ".tiff"}:
        ok = head.startswith((b"II*\x00", b"MM\x00*"))
    elif ext == ".bmp":
        ok = head.startswith(b"BM")
    elif ext == ".webp":
        ok = len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    elif ext in {".xlsx", ".xlsm", ".kmz"}:
        ok = head.startswith(b"PK\x03\x04")
    elif ext in {".kml", ".gpx", ".xml"}:
        stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
        ok = stripped.startswith(b"<")
    elif ext == ".geojson":
        stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
        ok = stripped.startswith(b"{")
    elif ext in {".csv", ".tsv", ".txt", ".ncn"}:
        ok = len(head) > 0 and b"\x00" not in head[:2048]
    if not ok:
        raise AppError(
            "invalid_file_signature",
            f"Dosya içeriği {ext} başlığı ile uyuşmuyor.",
            status_code=415,
        )


def _extract_pdf_text_fitz(pdf_path: str) -> list[str] | None:
    """Vektorel CAD PDF'lerinde sutun duzenini korumak icin PyMuPDF (fitz) metnini dondurur."""
    try:
        import fitz
    except ImportError:
        return None
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return None
    try:
        pages_text = [str(page.get_text("text") or "") for page in doc]
    finally:
        doc.close()
    if sum(len(chunk.strip()) for chunk in pages_text) < 40:
        return None
    return pages_text


_MISSING_DP_WARNING = "Paftada tasarım basıncı (DP) bulunamadı; kesit kaydı öncesi tasarım basıncını manuel olarak girin."


_PLAN_GEOLOGY_RE = re.compile(
    r"\b(?:JEOLOJIK\s+ETUT|JEOLOJI|KAZI\s+SINIFI|OZGUL\s+DIRENC|OZDIRENC|ZEMIN\s+SINIFI|FORMASYON)\b",
    re.IGNORECASE,
)
_PLAN_CURVE_RE = re.compile(
    r"\b(?:SOME|KURP\s+TABLOSU|SAPMA\s+ACISI|YATAY\s+KURP|YARICAP)\b",
    re.IGNORECASE,
)
_PLAN_ROW_RE = re.compile(
    r"\b(?:ISTIMLAK|KAMULASTIRMA|KATODIK\s+KORUMA|KORUMA\s+BANDI)\b",
    re.IGNORECASE,
)
_PLAN_FILENAME_RE = re.compile(
    r"(?:-PPL-|PLAN[\s_-]*PROFIL|\b\d{1,3}[_+]\d{1,4}\b|\b\d{4,5}-\d{4,5}\b)",
    re.IGNORECASE,
)
_HYDRO_TITLE_RE = re.compile(
    r"(?:HIDROSTATIK\s+TEST\s+(?:AKTIVITESI\s+)?PROFILI|HYDROSTATIC\s+TEST\s+(?:SECTION\s+)?PROFILE|TEST\s+SECTION\s+PROFILE|\bH\.?\s*TEST\b)",
    re.IGNORECASE,
)
_HYDRO_CALLOUT_ELEV_RE = re.compile(
    r"\b(Hs|He|Hmax|Hmin)\s*[:=]\s*[+-]?\d",
    re.IGNORECASE,
)
_HYDRO_EM_YM_RE = re.compile(r"\bEM\s*[:=]\s*\d+\+\d+", re.IGNORECASE)
_HYDRO_YM_RE = re.compile(r"\bYM\s*[:=]\s*\d+\+\d+", re.IGNORECASE)
_HYDRO_FILENAME_RE = re.compile(
    r"(?:HIDROSTATIK|HYDROTEST|H\.?\s*TEST|TEST[\s_-]*PROFIL|SECTION[\s_-]*\d+)",
    re.IGNORECASE,
)


def _score_sheet_kind(
    parsed: dict[str, Any],
    *,
    raw_text: str = "",
    file_name: str = "",
) -> dict[str, Any]:
    """Pafta içeriğinden Detaylı Plan-Profil vs Hidrostatik Test Profili skorlarını hesaplar."""
    combined_raw = "\n".join(
        chunk for chunk in (raw_text, str(parsed.get("_classification_text") or "")) if chunk
    )
    folded = dossier_service.fold_tr(combined_raw)
    fname_folded = dossier_service.fold_tr(file_name or str(parsed.get("file_name") or ""))
    method = str(parsed.get("extraction_method") or "")
    strategy = str(parsed.get("strategy") or "")
    drafts = parsed.get("draft_sections") or []

    plan_score = 0
    hydro_score = 0
    plan_signals: list[str] = []
    hydro_signals: list[str] = []

    if _PLAN_GEOLOGY_RE.search(folded):
        plan_score += 4
        plan_signals.append("geology_or_excavation_band")
    if _PLAN_CURVE_RE.search(folded) or bool(parsed.get("horizontal_curves")):
        plan_score += 3
        plan_signals.append("some_or_horizontal_curve")
    has_ground_band = "zemin kotu" in folded or "arazi kotu" in folded or "zemin" in folded
    has_dist_band = any(
        tok in folded for tok in ("ara mesafe", "boru ust kotu", "egik mesafe", "yatay mesafe")
    )
    if has_ground_band and has_dist_band:
        plan_score += 2
        plan_signals.append("multi_band_profile_table")
    if (
        "plan-profil" in folded
        or "plan profil" in folded
        or "plan ve profil" in folded
        or _PLAN_FILENAME_RE.search(fname_folded)
    ):
        plan_score += 2
        plan_signals.append("plan_profile_title_or_filename")
    if _PLAN_ROW_RE.search(folded):
        plan_score += 1
        plan_signals.append("corridor_or_cp_band")

    if method == "ocr-hydrotest-profile" or _HYDRO_TITLE_RE.search(folded):
        hydro_score += 5
        hydro_signals.append("hydrotest_profile_banner")
    callout_keys = {m.group(1).lower() for m in _HYDRO_CALLOUT_ELEV_RE.finditer(combined_raw)}
    if len(callout_keys) >= 2:
        hydro_score += 4
        hydro_signals.append("hs_he_hmax_hmin_callouts")
    if strategy == "cad_profile" or (strategy == "explicit" and len(drafts) >= 2):
        hydro_score += 4
        hydro_signals.append("explicit_multi_section_structure")
    if _HYDRO_EM_YM_RE.search(combined_raw) and _HYDRO_YM_RE.search(combined_raw):
        hydro_score += 3
        hydro_signals.append("em_ym_callout_pair")
    elif _HYDRO_FILENAME_RE.search(fname_folded):
        hydro_score += 3
        hydro_signals.append("hydrotest_filename")

    return {
        "plan_score": plan_score,
        "hydro_score": hydro_score,
        "plan_signals": plan_signals,
        "hydro_signals": hydro_signals,
    }


def _classify_sheet_kind(
    parsed: dict[str, Any],
    profile_mode: str = "auto",
    *,
    raw_text: str = "",
    file_name: str = "",
) -> tuple[str, str]:
    """Classify parsed plan-profile output into Mod 1 (master alignment) vs Mod 2 (hydrotest sections)."""
    norm_mode = (profile_mode or "auto").strip().lower()
    if norm_mode == "detailed_plan_profile":
        return ("detailed_plan_profile", "master_alignment_only")
    if norm_mode == "hydrotest_section_profile":
        return ("hydrotest_section_profile", "create_sections")

    scores = _score_sheet_kind(parsed, raw_text=raw_text, file_name=file_name)
    parsed["sheet_classification"] = scores
    plan_score = int(scores["plan_score"])
    hydro_score = int(scores["hydro_score"])
    method = str(parsed.get("extraction_method") or "")
    strategy = str(parsed.get("strategy") or "")
    drafts = parsed.get("draft_sections") or []

    if hydro_score >= 5 and hydro_score > plan_score:
        return ("hydrotest_section_profile", "create_sections")
    if plan_score >= 3 and plan_score >= hydro_score:
        return ("detailed_plan_profile", "master_alignment_only")
    if (
        method == "ocr-hydrotest-profile"
        or strategy == "cad_profile"
        or (strategy == "explicit" and len(drafts) >= 2)
    ):
        return ("hydrotest_section_profile", "create_sections")
    if strategy == "explicit" and plan_score < 4:
        return ("hydrotest_section_profile", "create_sections")
    # Belirsiz / tekil plan-profil fallback: güvenli varsayılan olarak sahte bölüm üretme
    return ("detailed_plan_profile", "master_alignment_only")


def _warn_missing_design_pressure(
    parsed: dict[str, Any],
    *,
    profile_mode: str = "auto",
    raw_text: str = "",
    file_name: str = "",
) -> dict[str, Any]:
    """Append missing-DP warning and attach Mod 1 / Mod 2 sheet classification metadata."""
    drafts = parsed.get("draft_sections") or []
    pipe_meta = parsed.get("pipe_meta") or {}
    sheet_kind, commit_mode = _classify_sheet_kind(
        parsed,
        profile_mode,
        raw_text=raw_text,
        file_name=file_name,
    )
    if "sheet_classification" not in parsed:
        parsed["sheet_classification"] = _score_sheet_kind(
            parsed, raw_text=raw_text, file_name=file_name
        )
    parsed.pop("_classification_text", None)

    if (
        (drafts or parsed.get("profile_points"))
        and pipe_meta.get("design_pressure_bar") is None
        and all(ds.get("design_pressure_bar") is None for ds in drafts)
    ):
        warnings = parsed.setdefault("warnings", [])
        if _MISSING_DP_WARNING not in warnings:
            warnings.append(_MISSING_DP_WARNING)

    if sheet_kind == "detailed_plan_profile":
        # Detaylı Plan-Profil paftalarında dosya başına sahte test bölümü üretilmez;
        # yalnız başlangıç–bitiş EM KP ve 2D/3D Ana Güzergâh (master alignment) korunur.
        parsed["draft_sections"] = []
        parsed["section_count"] = 0
    elif sheet_kind == "hydrotest_section_profile" and parsed.get("strategy") == "auto_split":
        # Hidrostatik Test Profili modunda otomatik 12 km bölmesi yapılmaz;
        # pafta tek bölümse kendi gerçek KP sınırları korunur.
        if len(drafts) > 1:
            first_d = drafts[0]
            last_d = drafts[-1]
            start_m = float(first_d.get("start_m") or 0.0)
            end_m = float(last_d.get("end_m") or start_m)
            all_pts = parsed.get("profile_points") or []
            elevs = [float(p["elevation_m"]) for p in all_pts if p.get("elevation_m") is not None]
            lbl = _extract_single_section_label(raw_text, file_name) or (
                Path(file_name).stem if file_name else "BÖLÜM 1"
            )
            merged_single = {
                **first_d,
                "section_no": lbl,
                "start_kp": str(first_d.get("start_kp") or format_kp(start_m)),
                "end_kp": str(last_d.get("end_kp") or format_kp(end_m)),
                "start_m": round(start_m, 2),
                "end_m": round(end_m, 2),
                "length_m": round(max(0.0, end_m - start_m), 2),
                "start_elevation_m": elevs[0] if elevs else first_d.get("start_elevation_m"),
                "end_elevation_m": elevs[-1] if elevs else last_d.get("end_elevation_m"),
                "highest_elevation_m": round(max(elevs), 1)
                if elevs
                else first_d.get("highest_elevation_m"),
                "lowest_elevation_m": round(min(elevs), 1)
                if elevs
                else first_d.get("lowest_elevation_m"),
                "description": f"Hidrostatik Test Bölümü {lbl} (KP {first_d.get('start_kp')} – {last_d.get('end_kp')})",
            }
            parsed["draft_sections"] = [merged_single]
            parsed["section_count"] = 1
            parsed["strategy"] = "explicit"

    parsed["detected_sheet_kind"] = sheet_kind
    parsed["recommended_commit_mode"] = commit_mode
    pm = parsed.get("pipe_meta") or {}
    parsed["pipe_meta_missing"] = [
        k
        for k in ("outside_diameter_mm", "wall_thickness_mm", "smys_mpa", "design_pressure_bar")
        if (val := pm.get(k)) is None or (isinstance(val, (int, float)) and val <= 0)
    ]
    return parsed


def stage_plan_profile_upload(
    *,
    file_name: str | None,
    stream: BinaryIO,
    max_bytes: int | None = None,
) -> tuple[str, str, str]:
    """Validate extension/size/magic bytes and spool an upload to a temporary file."""
    safe_name = os.path.basename(file_name or "plan_profile.pdf")
    ext = Path(safe_name).suffix.lower()
    if ext == ".dgn":
        raise AppError(
            "unsupported_format",
            "MicroStation (.dgn) paftaları doğrudan desteklenmiyor; lütfen paftayı PDF veya DWG/DXF olarak dışa aktarıp yükleyin.",
            status_code=415,
        )
    if ext not in _SUPPORTED_PLAN_PROFILE_EXTENSIONS:
        raise AppError(
            "unsupported_format",
            f"Desteklenmeyen dosya uzantısı: {ext or 'yok'}. PDF, DWG, DXF veya görsel yükleyin.",
            status_code=415,
        )

    env_limit = effective_max_file_size_bytes()
    limit = env_limit if max_bytes is None else min(max_bytes, env_limit)
    chunk_size = 1024 * 1024
    header_buf = bytearray()
    total_written = 0
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = stream.read(chunk_size)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > limit:
                    raise AppError(
                        "file_too_large",
                        "Dosya boyutu izin verilen sınırı aşıyor.",
                        status_code=413,
                    )
                if len(header_buf) < 8192:
                    need = 8192 - len(header_buf)
                    header_buf.extend(chunk[:need])
                tmp.write(chunk)

        if total_written == 0:
            raise AppError("empty_file", "Yüklenen dosya boş.", status_code=422)

        _validate_plan_profile_magic_bytes(ext, bytes(header_buf))
    except Exception:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise
    return safe_name, ext, tmp_path


_RASTER_SCAN_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def _dominant_wall_thickness_from_scanned(
    results: Sequence[scanned_profile_ocr.ScannedProfileResult],
) -> float | None:
    totals: dict[float, float] = defaultdict(float)
    for res in results:
        for seg in res.wt_segments:
            span = max(0.0, seg.end_kp_m - seg.start_kp_m)
            if span > 0.0:
                totals[round(seg.wall_thickness_mm, 2)] += span
    if not totals:
        return None
    return max(totals, key=lambda wt: (totals[wt], wt))


def _build_scanned_profile_response(
    results: Sequence[scanned_profile_ocr.ScannedProfileResult],
    *,
    max_section_length_m: float,
    max_elevation_diff_m: float | None,
    pipe_meta_fallback: dict[str, Any],
    file_name: str,
    fallback_text: str,
    extraction_method: str,
) -> dict[str, Any] | None:
    """scanned_profile_ocr sonuclarini API taslak kesit yanitina donusturur."""
    valid_results = [r for r in results if len(r.points) >= 2]
    if not valid_results:
        return None

    pt_map: dict[float, float] = {}
    all_stations_set: set[float] = set()
    landmarks: list[tuple[float, str, str]] = []
    landmark_extras: dict[tuple[float, str, str], tuple[str, float | None]] = {}
    warnings: list[str] = []
    text_dumps: list[str] = []

    all_wt_segments: list[dict[str, float]] = []
    for r in valid_results:
        for pt in r.points:
            kp_r = round(pt.kp_m, 1)
            eff_elev = pt.pipe_elev_m if pt.pipe_elev_m is not None else pt.ground_elev_m
            pt_map[kp_r] = round(eff_elev, 3)
            all_stations_set.add(kp_r)
        if r.start_kp_m is not None:
            all_stations_set.add(round(r.start_kp_m, 1))
        if r.end_kp_m is not None:
            all_stations_set.add(round(r.end_kp_m, 1))
        for seg in r.wt_segments:
            if seg.end_kp_m > seg.start_kp_m + 0.05 and seg.wall_thickness_mm > 0.0:
                all_wt_segments.append(
                    {
                        "start_kp_m": round(seg.start_kp_m, 2),
                        "end_kp_m": round(seg.end_kp_m, 2),
                        "wall_thickness_mm": round(seg.wall_thickness_mm, 2),
                    }
                )
        for feat in r.features:
            lbl = f"{feat.name} ({feat.protection_type})" if feat.protection_type else feat.name
            key = (round(feat.kp_start_m, 1), feat.feature_type, lbl)
            landmarks.append(key)
            span_val = abs(feat.kp_end_m - feat.kp_start_m)
            landmark_extras[key] = (
                feat.protection_type,
                round(span_val, 2) if span_val > 0.0 else None,
            )
        for w in r.warnings:
            if w not in warnings:
                warnings.append(w)
        if r.text_dump:
            text_dumps.append(r.text_dump)

    profile_points = sorted(pt_map.items(), key=lambda item: item[0])
    sorted_stations = sorted(all_stations_set)
    if len(profile_points) < 2 or len(sorted_stations) < 2:
        return None

    max_len = max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0))
    max_elev_diff = (
        float(max_elevation_diff_m)
        if max_elevation_diff_m is not None and max_elevation_diff_m > 0
        else None
    )

    spans: list[tuple[str, float, float]] = []
    strategy = "explicit"
    section_results = [
        r
        for r in valid_results
        if r.start_kp_m is not None
        and r.end_kp_m is not None
        and r.end_kp_m > r.start_kp_m + 5.0
        and (r.end_kp_m - r.start_kp_m) <= 20_000.0
    ]
    if extraction_method == "ocr-hydrotest-profile" or section_results:
        for idx, r in enumerate(valid_results, start=1):
            s_val = r.start_kp_m
            e_val = r.end_kp_m
            inferred = False
            if s_val is None or e_val is None or e_val <= s_val + 5.0 or (e_val - s_val) > 20_000.0:
                if len(r.points) >= 2 and r.points[-1].kp_m > r.points[0].kp_m + 5.0:
                    s_val = r.points[0].kp_m
                    e_val = r.points[-1].kp_m
                    inferred = True
            if s_val is None or e_val is None or e_val <= s_val + 5.0 or (e_val - s_val) > 20_000.0:
                continue
            sec_lbl = (
                dossier_service.normalize_section_no(r.section_name)
                if r.section_name
                else f"K-{idx:02d}"
            ) or f"K-{idx:02d}"
            spans.append((sec_lbl, round(s_val, 1), round(e_val, 1)))
            if inferred:
                inferred_msg = (
                    f"{sec_lbl}: Sayfada açık başlangıç/bitiş KP etiketi tam okunamadığı için "
                    f"profil noktalarından ({format_kp(s_val)} – {format_kp(e_val)}) çıkarıldı."
                )
                if inferred_msg not in warnings:
                    warnings.append(inferred_msg)
        spans.sort(key=lambda item: item[1])

    if not spans:
        combined_text = "\n".join(text_dumps) or fallback_text
        single_lbl = _extract_single_section_label(combined_text, file_name)
        if single_lbl and (sorted_stations[-1] - sorted_stations[0]) <= 20_000.0:
            spans = [(single_lbl, sorted_stations[0], sorted_stations[-1])]
        else:
            strategy = "auto_split"
            spans, split_warnings = _auto_split_spans(
                sorted_stations=sorted_stations,
                profile_points=profile_points,
                max_len=max_len,
                max_elev_diff=max_elev_diff,
            )
            warnings.extend(split_warnings)

    od_mm = pipe_meta_fallback.get("outside_diameter_mm") or next(
        (r.od_mm for r in valid_results if r.od_mm is not None), None
    )
    wt_mm = (
        pipe_meta_fallback.get("wall_thickness_mm")
        or _dominant_wall_thickness_from_scanned(valid_results)
        or next(
            (r.wall_thickness_mm for r in valid_results if r.wall_thickness_mm is not None),
            None,
        )
    )
    design_p = pipe_meta_fallback.get("design_pressure_bar") or next(
        (r.design_pressure_bar for r in valid_results if r.design_pressure_bar is not None), None
    )
    raw_grade = next((r.material_grade for r in valid_results if r.material_grade), None)
    grade_str = str(pipe_meta_fallback.get("material_grade") or "")
    smys_mpa = pipe_meta_fallback.get("smys_mpa")
    if (not grade_str or smys_mpa is None) and raw_grade:
        m_gr = _GRADE_RE.search(raw_grade)
        grade_key = re.sub(r"\s+", "", m_gr.group(1).upper()) if m_gr else ""
        if grade_key in _GRADE_SMYS_MAP:
            mapped_grade, mapped_smys = _GRADE_SMYS_MAP[grade_key]
            grade_str = grade_str or mapped_grade
            smys_mpa = smys_mpa or mapped_smys
        else:
            grade_str = grade_str or raw_grade
    if smys_mpa is None:
        smys_mpa = next((r.smys_mpa for r in valid_results if r.smys_mpa is not None), None)

    resp = _assemble_scan_response(
        strategy=strategy,
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max_len,
        outside_diameter_mm=od_mm,
        wall_thickness_mm=wt_mm,
        design_pressure_bar=design_p,
        material_grade=grade_str,
        smys_mpa=smys_mpa,
        warnings=warnings,
        landmarks=landmarks or None,
        landmark_extras=landmark_extras or None,
        wt_segments=all_wt_segments or None,
    )
    resp["extraction_method"] = extraction_method
    classification_text = "\n".join(text_dumps) or fallback_text
    if classification_text:
        resp["_classification_text"] = classification_text
    proj_name = dossier_service.extract_project_name_from_text(classification_text, max_lines=None)
    if proj_name:
        resp["detected_project_name"] = proj_name
    return resp


def _try_scanned_profile_fallback(
    tmp_path: str,
    ext: str,
    *,
    safe_name: str,
    text_parsed: dict[str, Any],
    full_text: str,
    max_section_length_m: float,
    max_elevation_diff_m: float | None,
    progress_callback: Callable[..., None] | None = None,
    pct_range: tuple[int, int] = (20, 90),
    deadline_monotonic: float | None = None,
) -> dict[str, Any] | None:
    """Vektor/metin cikaramadiginda grafik hidrostatik profil veya bant OCR dener."""
    pipe_meta_fb = dict(text_parsed.get("pipe_meta") or {})
    pct_lo, pct_hi = pct_range

    def _scaled_cb(**kwargs: Any) -> None:
        if progress_callback is None:
            return
        done = kwargs.get("pages_done")
        total = kwargs.get("pages_total")
        if isinstance(done, int) and isinstance(total, int) and total > 0:
            ratio = max(0.0, min(1.0, float(done) / float(total)))
            kwargs.setdefault("percent", int(pct_lo + (pct_hi - pct_lo) * ratio))
        _emit_scan_progress(progress_callback, **kwargs)

    try:
        if ext == ".pdf":
            hydro_results = scanned_profile_ocr.parse_hydrotest_section_profile_pdf(
                tmp_path,
                dpi=160,
                max_pages=25,
                progress_callback=_scaled_cb if progress_callback is not None else None,
                deadline_monotonic=deadline_monotonic,
            )
            built = _build_scanned_profile_response(
                hydro_results,
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
                pipe_meta_fallback=pipe_meta_fb,
                file_name=safe_name,
                fallback_text=full_text,
                extraction_method="ocr-hydrotest-profile",
            )
            if built is not None:
                _emit_scan_progress(
                    progress_callback,
                    stage="assemble",
                    percent=pct_hi,
                    detail="Hidrostatik profil kesitleri birleştirildi",
                )
                return built

            if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
                return None

            band_res = scanned_profile_ocr.parse_scanned_profile_band_pdf(
                tmp_path,
                max_pages=10,
                progress_callback=_scaled_cb if progress_callback is not None else None,
                deadline_monotonic=deadline_monotonic,
            )
            return _build_scanned_profile_response(
                [band_res],
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
                pipe_meta_fallback=pipe_meta_fb,
                file_name=safe_name,
                fallback_text=full_text,
                extraction_method="ocr-profile-band",
            )

        if ext in _RASTER_SCAN_EXTENSIONS:
            from PIL import Image, ImageOps

            _emit_scan_progress(
                progress_callback,
                stage="ocr_orient",
                percent=max(pct_lo, 25),
                detail="Görsel yönü tespit ediliyor...",
                pages_done=0,
                pages_total=1,
            )
            with Image.open(tmp_path) as raw_im:
                rgb_img = ImageOps.autocontrast(
                    ImageOps.exif_transpose(raw_im).convert("RGB"), cutoff=1
                )
            oriented, rot_deg, probe_toks, eng, _ = scanned_profile_ocr.auto_orient_scanned_page(
                rgb_img
            )
            _emit_scan_progress(
                progress_callback,
                stage="ocr_extract",
                percent=max(pct_lo, 50),
                detail="Profil OCR ile okunuyor...",
                pages_done=0,
                pages_total=1,
                engine=eng if eng != "none" else None,
                orientation_deg=rot_deg,
            )
            if scanned_profile_ocr.is_hydrotest_section_profile(probe_toks):
                res = scanned_profile_ocr.parse_hydrotest_section_profile_image(
                    oriented,
                    safe_name,
                    page_idx=0,
                    initial_tokens=probe_toks,
                    orientation_deg=rot_deg,
                )
                _emit_scan_progress(
                    progress_callback,
                    stage="profile_parse",
                    percent=pct_hi,
                    detail="Profil noktaları ayıklanıyor...",
                    pages_done=1,
                    pages_total=1,
                    engine=res.engine if res.engine != "none" else None,
                    orientation_deg=rot_deg,
                )
                return _build_scanned_profile_response(
                    [res],
                    max_section_length_m=max_section_length_m,
                    max_elevation_diff_m=max_elevation_diff_m,
                    pipe_meta_fallback=pipe_meta_fb,
                    file_name=safe_name,
                    fallback_text=full_text,
                    extraction_method="ocr-hydrotest-profile",
                )
            band_res = scanned_profile_ocr.parse_scanned_profile_band_image(
                oriented, safe_name, page_idx=0, orientation_deg=rot_deg
            )
            _emit_scan_progress(
                progress_callback,
                stage="profile_parse",
                percent=pct_hi,
                detail="Profil bandı ayrıştırıldı",
                pages_done=1,
                pages_total=1,
                engine=band_res.engine if band_res.engine != "none" else None,
                orientation_deg=rot_deg,
            )
            return _build_scanned_profile_response(
                [band_res],
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
                pipe_meta_fallback=pipe_meta_fb,
                file_name=safe_name,
                fallback_text=full_text,
                extraction_method="ocr-profile-band",
            )
    except Exception as exc:
        logger.warning(
            "Scanned profile OCR fallback failed for %s: %s",
            safe_name,
            exc,
            exc_info=True,
        )
    return None


def _parse_multipage_hydrotest_text_pages(
    page_texts: Sequence[str],
    *,
    base_parsed: dict[str, Any],
    max_section_length_m: float,
    file_name: str | None = None,
) -> dict[str, Any] | None:
    """Recover per-page hydrotest sections when multi-page OCR text was flattened."""
    if len(page_texts) < 2:
        return None

    spans: list[tuple[str, float, float]] = []
    per_page_wt: dict[tuple[str, float, float], float] = {}
    profile_points: list[tuple[float, float]] = []
    stations: set[float] = set()
    hydro_page_hits = 0

    for idx, raw_page in enumerate(page_texts, start=1):
        txt = raw_page or ""
        if not txt.strip():
            continue
        up = scanned_profile_ocr._ascii_upper(txt)
        is_hydro_page = bool(
            _HYDRO_TITLE_RE.search(up)
            or scanned_profile_ocr._SECTION_NUM_RE.search(up)
            or (_HYDRO_EM_YM_RE.search(txt) and _HYDRO_CALLOUT_ELEV_RE.search(txt))
        )
        if not is_hydro_page:
            continue
        hydro_page_hits += 1

        # 1) Section label
        sec_lbl: str | None = None
        sec_num = scanned_profile_ocr._extract_section_number(txt)
        if sec_num:
            sec_lbl = f"BÖLÜM {sec_num}"

        # 2) Start / End KP (prefer explicit EM: X & EM: Y range, then EM: KPs, then general KPs)
        s_val: float | None = None
        e_val: float | None = None
        m_range = scanned_profile_ocr._TITLE_EM_RANGE_RE.search(txt)
        if m_range:
            k1 = scanned_profile_ocr.parse_kp_to_m(m_range.group(1))
            k2 = scanned_profile_ocr.parse_kp_to_m(m_range.group(2))
            if k1 is not None and k2 is not None and abs(k2 - k1) >= 1.0:
                s_val, e_val = (min(k1, k2), max(k1, k2))

        if s_val is None or e_val is None:
            em_vals = [
                v
                for m in scanned_profile_ocr._EM_KP_RE.finditer(txt)
                if (v := scanned_profile_ocr._clean_kp_token(m.group(1))) is not None
            ]
            if len(em_vals) >= 2:
                lo, hi = min(em_vals), max(em_vals)
                if 1.0 <= (hi - lo) <= 20_000.0:
                    s_val, e_val = lo, hi

        if (s_val is None or e_val is None) and is_hydro_page:
            kp_vals = [
                v
                for m in scanned_profile_ocr.KP_PATTERN.finditer(txt)
                if (v := scanned_profile_ocr.parse_kp_to_m(m.group(0))) is not None
            ]
            if len(kp_vals) >= 2:
                lo, hi = min(kp_vals), max(kp_vals)
                if 1.0 <= (hi - lo) <= 20_000.0:
                    s_val, e_val = lo, hi

        if s_val is None or e_val is None or (e_val - s_val) > 20_000.0:
            continue

        final_lbl = (
            dossier_service.normalize_section_no(sec_lbl) if sec_lbl else f"BÖLÜM {idx}"
        ) or f"BÖLÜM {idx}"
        span_key = (final_lbl, round(s_val, 2), round(e_val, 2))
        spans.append(span_key)
        stations.add(span_key[1])
        stations.add(span_key[2])

        # 3) Extract Hs/He/Hmax/Hmin elevations for rough profile points
        elev_map: dict[str, float] = {}
        for m_el in scanned_profile_ocr._CALLOUT_ELEV_RE.finditer(txt):
            key = re.sub(r"\s+", "", m_el.group(1).lower())
            val = scanned_profile_ocr._parse_elev_value(m_el.group(2))
            if val is not None:
                elev_map[key] = val
        hs_val = next((v for k, v in elev_map.items() if "hs" in k), None)
        he_val = next((v for k, v in elev_map.items() if "he" in k), None)
        hmax_val = next((v for k, v in elev_map.items() if "hmax" in k), None)
        hmin_val = next((v for k, v in elev_map.items() if "hmin" in k), None)
        mid_kp = round(0.5 * (span_key[1] + span_key[2]), 2)
        if hs_val is not None:
            profile_points.append((span_key[1], hs_val))
        if hmax_val is not None:
            profile_points.append((mid_kp, hmax_val))
        if hmin_val is not None and hmin_val != hmax_val:
            profile_points.append(
                (round(span_key[1] + 0.6 * (span_key[2] - span_key[1]), 2), hmin_val)
            )
        if he_val is not None:
            profile_points.append((span_key[2], he_val))

        # 4) Extract page wall thickness (mm)
        wt_vals = [
            v
            for m_wt in scanned_profile_ocr._WT_MM_RE.finditer(txt)
            if (v := scanned_profile_ocr.parse_number(re.sub(r"\s+", "", m_wt.group(1))))
            is not None
            and 2.5 <= v <= 45.0
        ]
        if wt_vals:
            per_page_wt[span_key] = round(min(wt_vals), 2)

    if len(spans) < 2 or hydro_page_hits < 2:
        return None

    spans.sort(key=lambda item: item[1])
    profile_points.sort(key=lambda pt: pt[0])
    sorted_stations = sorted(stations)
    pipe_meta = dict(base_parsed.get("pipe_meta") or {})
    wt_fallback = pipe_meta.get("wall_thickness_mm") or (
        min(per_page_wt.values()) if per_page_wt else None
    )

    resp = _assemble_scan_response(
        strategy="explicit",
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max(500.0, float(max_section_length_m or 12_000.0)),
        outside_diameter_mm=pipe_meta.get("outside_diameter_mm"),
        wall_thickness_mm=wt_fallback,
        design_pressure_bar=pipe_meta.get("design_pressure_bar"),
        material_grade=str(pipe_meta.get("material_grade") or ""),
        smys_mpa=pipe_meta.get("smys_mpa"),
        warnings=[],
    )
    for ds, sp_key in zip(resp.get("draft_sections") or [], spans):
        if sp_key in per_page_wt:
            ds["wall_thickness_mm"] = per_page_wt[sp_key]
    if base_parsed.get("detected_project_name"):
        resp["detected_project_name"] = base_parsed["detected_project_name"]
    elif file_name:
        resp["detected_project_name"] = dossier_service.extract_project_name_from_text(
            "\n".join(page_texts), max_lines=None
        )
    return resp


def _build_vector_band_response(
    vec_res: vector_profile_parser.VectorProfileResult | None,
    *,
    text_parsed: dict[str, Any],
    full_text: str,
    max_section_length_m: float,
    max_elevation_diff_m: float | None,
    file_name: str,
) -> dict[str, Any] | None:
    """vector_profile_parser sonucunu API taslak kesit yanitina donusturur."""
    if vec_res is None or len(vec_res.points) < 5:
        return None

    pt_map: dict[float, float] = {}
    plan_track: list[tuple[float, float, float]] = []
    all_stations_set: set[float] = set()
    for pt in vec_res.points:
        kp_r = round(pt.kp_m, 2)
        eff_elev = pt.pipe_elev_m if pt.pipe_elev_m is not None else pt.ground_elev_m
        pt_map[kp_r] = round(eff_elev, 3)
        all_stations_set.add(kp_r)
        if pt.plan_x_m is not None and pt.plan_z_m is not None:
            plan_track.append((kp_r, round(pt.plan_x_m, 3), round(pt.plan_z_m, 3)))

    profile_points = sorted(pt_map.items(), key=lambda item: item[0])
    sorted_stations = sorted(all_stations_set)
    if len(profile_points) < 5 or len(sorted_stations) < 2:
        return None

    max_len = max(500.0, min(float(max_section_length_m or 12_000.0), 20_000.0))
    max_elev_diff = (
        float(max_elevation_diff_m)
        if max_elevation_diff_m is not None and max_elevation_diff_m > 0
        else None
    )

    warnings: list[str] = list(dict.fromkeys(vec_res.warnings))
    strategy = "explicit"
    spans: list[tuple[str, float, float]] = []
    if text_parsed.get("strategy") == "explicit" and text_parsed.get("draft_sections"):
        spans = [
            (str(sec["section_no"]), float(sec["start_m"]), float(sec["end_m"]))
            for sec in text_parsed["draft_sections"]
            if float(sec["end_m"]) > float(sec["start_m"]) + 1.0
        ]
    if not spans:
        combined_text = vec_res.full_text or full_text
        single_lbl = _extract_single_section_label(combined_text, file_name)
        if single_lbl and (sorted_stations[-1] - sorted_stations[0]) <= 20_000.0:
            spans = [(single_lbl, sorted_stations[0], sorted_stations[-1])]
        else:
            strategy = "auto_split"
            spans, split_warnings = _auto_split_spans(
                sorted_stations=sorted_stations,
                profile_points=profile_points,
                max_len=max_len,
                max_elev_diff=max_elev_diff,
            )
            warnings.extend(split_warnings)

    pipe_fb = dict(text_parsed.get("pipe_meta") or {})
    od_mm = vec_res.od_mm or pipe_fb.get("outside_diameter_mm")
    wt_mm = vec_res.wall_thickness_mm or pipe_fb.get("wall_thickness_mm")
    design_p = vec_res.design_pressure_bar or pipe_fb.get("design_pressure_bar")
    grade_str = str(pipe_fb.get("material_grade") or "")
    smys_mpa = pipe_fb.get("smys_mpa")
    if (not grade_str or smys_mpa is None) and vec_res.material_grade:
        m_gr = _GRADE_RE.search(vec_res.material_grade)
        grade_key = re.sub(r"\s+", "", m_gr.group(1).upper()) if m_gr else ""
        if grade_key in _GRADE_SMYS_MAP:
            mapped_grade, mapped_smys = _GRADE_SMYS_MAP[grade_key]
            grade_str = grade_str or mapped_grade
            smys_mpa = smys_mpa or mapped_smys
        else:
            grade_str = grade_str or vec_res.material_grade
    if smys_mpa is None:
        smys_mpa = vec_res.smys_mpa

    resp = _assemble_scan_response(
        strategy=strategy,
        spans=spans,
        sorted_stations=sorted_stations,
        profile_points=profile_points,
        max_len=max_len,
        outside_diameter_mm=od_mm,
        wall_thickness_mm=wt_mm,
        design_pressure_bar=design_p,
        material_grade=grade_str,
        smys_mpa=smys_mpa,
        warnings=list(dict.fromkeys(warnings)),
        wt_segments=vec_res.wt_segments or None,
        plan_track=plan_track or None,
        horizontal_curves_count=len(vec_res.horizontal_curves),
    )
    resp["extraction_method"] = "pdf-vector-band"
    proj_name = dossier_service.extract_project_name_from_text(
        vec_res.full_text or full_text, max_lines=None
    )
    if proj_name:
        resp["detected_project_name"] = proj_name
    elif text_parsed.get("detected_project_name"):
        resp["detected_project_name"] = text_parsed["detected_project_name"]
    return resp


def _pdf_has_embedded_text(pdf_path: str, *, max_pages: int = 3) -> bool:
    """Fast check (<50ms) for embedded PDF text layer even when PyMuPDF (fitz) is absent."""
    try:
        import pypdf

        reader = pypdf.PdfReader(pdf_path)
        total = 0
        for page in reader.pages[:max_pages]:
            total += len((page.extract_text() or "").strip())
            if total >= 40:
                return True
        return False
    except Exception:
        pass
    try:
        import importlib

        pdfium = importlib.import_module("pypdfium2")
        doc = pdfium.PdfDocument(pdf_path)
        try:
            total = 0
            for idx in range(min(len(doc), max_pages)):
                pg = doc[idx]
                try:
                    tp = pg.get_textpage()
                    try:
                        total += len((tp.get_text_range() or "").strip())
                    finally:
                        tp.close()
                finally:
                    pg.close()
                if total >= 40:
                    return True
            return False
        finally:
            doc.close()
    except Exception:
        return False


def _call_extract_text_with_hooks(
    tmp_path: str,
    *,
    progress_callback: Callable[..., None] | None,
    deadline_monotonic: float | None,
    pct_range: tuple[int, int] = (20, 55),
) -> list[Any]:
    """Call `extract_text`, passing progress_callback/deadline only when supported."""
    if extract_text is not _DEFAULT_EXTRACT_TEXT:
        try:
            sig = inspect.signature(extract_text)
        except (TypeError, ValueError):
            sig = None
        if sig is None:
            return extract_text(tmp_path)
        params = sig.parameters
        kw: dict[str, Any] = {}
        if "deadline_monotonic" in params and deadline_monotonic is not None:
            kw["deadline_monotonic"] = deadline_monotonic
        if kw:
            return extract_text(tmp_path, **kw)
        return extract_text(tmp_path)

    pct_lo, pct_hi = pct_range

    def _on_page(done: int, total: int) -> None:
        if total <= 0:
            return
        pct = int(pct_lo + (pct_hi - pct_lo) * min(1.0, max(0.0, done / float(total))))
        cur = min(done + 1, total) if done < total else total
        _emit_scan_progress(
            progress_callback,
            stage="ocr_extract",
            percent=pct,
            detail=f"Sayfa {cur} / {total} metin OCR okunuyor",
            pages_done=done,
            pages_total=total,
        )

    return extract_text(
        tmp_path,
        deadline_monotonic=deadline_monotonic,
        progress_callback=_on_page if progress_callback is not None else None,
    )


def scan_plan_profile_upload(
    *,
    file_name: str | None,
    stream: BinaryIO,
    max_section_length_m: float = 12_000.0,
    max_elevation_diff_m: float | None = None,
    language: str | None = None,
    profile_mode: str = "auto",
    max_bytes: int | None = None,
    progress_callback: Callable[..., None] | None = None,
    deadline_monotonic: float | None = None,
) -> dict[str, Any]:
    """Yüklenen Plan-Profil PDF/CAD/görsel dosyasını okur ve taslak kesitleri / ana güzergâhı üretir."""
    safe_name, ext, tmp_path = stage_plan_profile_upload(
        file_name=file_name,
        stream=stream,
        max_bytes=max_bytes,
    )
    return scan_plan_profile_staged_file(
        tmp_path=tmp_path,
        safe_name=safe_name,
        ext=ext,
        max_section_length_m=max_section_length_m,
        max_elevation_diff_m=max_elevation_diff_m,
        language=language,
        profile_mode=profile_mode,
        progress_callback=progress_callback,
        deadline_monotonic=deadline_monotonic,
        unlink_staged=True,
    )


def scan_plan_profile_staged_file(
    *,
    tmp_path: str,
    safe_name: str,
    ext: str,
    max_section_length_m: float = 12_000.0,
    max_elevation_diff_m: float | None = None,
    language: str | None = None,
    profile_mode: str = "auto",
    progress_callback: Callable[..., None] | None = None,
    deadline_monotonic: float | None = None,
    unlink_staged: bool = True,
) -> dict[str, Any]:
    """Önceden geçici diske alınmış Plan-Profil dosyasını çift kopyalama olmadan tarar."""
    safe_mode = (profile_mode or "auto").strip().lower()
    if safe_mode not in {"auto", "detailed_plan_profile", "hydrotest_section_profile"}:
        safe_mode = "auto"

    _emit_scan_progress(
        progress_callback,
        stage="prepare",
        percent=8,
        detail="Dosya doğrulandı",
    )

    if ext in STRUCTURED_PROFILE_EXTENSIONS:
        try:
            _emit_scan_progress(
                progress_callback,
                stage="structured_parse",
                percent=35,
                detail=f"Yapısal profil dosyası okunuyor ({ext})...",
                engine="profile_parsers",
            )
            parsed = parse_structured_profile_file(tmp_path, safe_name)
            parsed["page_count"] = 1
            parsed["extraction_method"] = parsed.get("engine", "structured_profile")
            parsed["detected_sheet_kind"] = "detailed_plan_profile"
            parsed["recommended_commit_mode"] = "master_alignment_only"
            _emit_scan_progress(
                progress_callback,
                stage="assemble",
                percent=95,
                detail="Ana güzergâh noktaları hazırlandı.",
            )
            return parsed
        finally:
            if unlink_staged:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    if ext in _SUPPORTED_CAD_EXTENSIONS:
        try:
            if ext == ".dwg":
                dwg2dxf = _find_dwg2dxf()
                if not dwg2dxf:
                    raise AppError(
                        "dwg_converter_missing",
                        "DWG dosyalarını okumak için LibreDWG (dwg2dxf) kurulu olmalıdır.",
                        status_code=503,
                    )
                dwg_size_mb = os.path.getsize(tmp_path) // (1024 * 1024)
                dwg_timeout = max(120, min(240, 120 + 2 * int(dwg_size_mb)))
                min_timeout = max(90, min(180, 90 + int(dwg_size_mb)))
                if deadline_monotonic is not None:
                    rem = max(30, int(deadline_monotonic - time.monotonic()))
                    dwg_timeout = min(dwg_timeout, rem)
                    min_timeout = min(min_timeout, max(30, rem // 2))
                with tempfile.TemporaryDirectory(prefix="hydro_dwg_") as work_dir_str:
                    work_dir = Path(work_dir_str)
                    try:
                        _emit_scan_progress(
                            progress_callback,
                            stage="dwg_convert",
                            percent=15,
                            detail="DWG → DXF dönüştürülüyor (LibreDWG)...",
                            engine="libredwg",
                        )
                        out_dxf = _convert_dwg_to_dxf(
                            dwg2dxf,
                            tmp_path,
                            work_dir,
                            minimal=False,
                            timeout_s=dwg_timeout,
                        )
                        _emit_scan_progress(
                            progress_callback,
                            stage="dxf_parse",
                            percent=50,
                            detail="DXF çizimi okunuyor (ezdxf)...",
                            engine="ezdxf",
                        )
                        parsed = _extract_dxf_plan_profile(
                            str(out_dxf),
                            max_section_length_m=max_section_length_m,
                            max_elevation_diff_m=max_elevation_diff_m,
                            file_name=safe_name,
                            profile_mode=safe_mode,
                            progress_callback=progress_callback,
                        )
                    except AppError as first_cad_err:
                        if first_cad_err.code not in {
                            "cad_parse_error",
                            "dwg_convert_failed",
                            "dwg_convert_timeout",
                        }:
                            raise
                        # Hydrostatik Test Section yaklaşımı: dönüşüm, timeout veya bozuk DXF için -m yedeği
                        _emit_scan_progress(
                            progress_callback,
                            stage="dwg_convert",
                            percent=45,
                            detail="DWG kurtarma modu (-m) deneniyor...",
                            engine="libredwg",
                        )
                        out_min = _convert_dwg_to_dxf(
                            dwg2dxf,
                            tmp_path,
                            work_dir,
                            minimal=True,
                            timeout_s=min_timeout,
                        )
                        _emit_scan_progress(
                            progress_callback,
                            stage="dxf_parse",
                            percent=55,
                            detail="Kurtarılan DXF çizimi okunuyor...",
                            engine="ezdxf",
                        )
                        parsed = _extract_dxf_plan_profile(
                            str(out_min),
                            max_section_length_m=max_section_length_m,
                            max_elevation_diff_m=max_elevation_diff_m,
                            file_name=safe_name,
                            profile_mode=safe_mode,
                            progress_callback=progress_callback,
                        )
                method = "dwg-libredwg-ezdxf"
            else:
                _emit_scan_progress(
                    progress_callback,
                    stage="dxf_parse",
                    percent=20,
                    detail="DXF çizimi okunuyor (ezdxf)...",
                    engine="ezdxf",
                )
                parsed = _extract_dxf_plan_profile(
                    tmp_path,
                    max_section_length_m=max_section_length_m,
                    max_elevation_diff_m=max_elevation_diff_m,
                    file_name=safe_name,
                    profile_mode=safe_mode,
                    progress_callback=progress_callback,
                )
                method = "dxf-ezdxf"

            _emit_scan_progress(
                progress_callback,
                stage="assemble",
                percent=92,
                detail="Taslak kesitler oluşturuluyor...",
            )
            parsed["file_name"] = safe_name
            parsed["page_count"] = 1
            parsed["extraction_method"] = method
            return _warn_missing_design_pressure(
                parsed,
                profile_mode=safe_mode,
                file_name=safe_name,
            )
        finally:
            if unlink_staged:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    cad_parsed: dict[str, Any] | None = None
    vector_parsed: dict[str, Any] | None = None
    scanned_parsed: dict[str, Any] | None = None
    sideways_parsed: dict[str, Any] | None = None
    raster_ocr_error: ReportOcrError | None = None
    tried_scanned_fallback = False
    eff_deadline = (
        deadline_monotonic if deadline_monotonic is not None else time.monotonic() + 240.0
    )
    try:
        if ext == ".pdf" and safe_mode != "hydrotest_section_profile":
            _emit_scan_progress(
                progress_callback,
                stage="vector_check",
                percent=14,
                detail="PDF vektör düzeni inceleniyor...",
            )
            sideways_parsed = _extract_sideways_cad_plan_profile(
                tmp_path,
                safe_name=safe_name,
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
            )
            if sideways_parsed is not None:
                return _warn_missing_design_pressure(
                    sideways_parsed,
                    profile_mode=safe_mode,
                    file_name=safe_name,
                )

        fitz_pages = (
            _extract_pdf_text_fitz(tmp_path)
            if ext == ".pdf" and extract_text is _DEFAULT_EXTRACT_TEXT
            else None
        )
        has_embedded_text = (
            True
            if fitz_pages is not None
            else (
                _pdf_has_embedded_text(tmp_path)
                if ext == ".pdf" and extract_text is _DEFAULT_EXTRACT_TEXT
                else False
            )
        )

        # Taranmış (metin katmansız) PDF: hem auto hem hydrotest_section_profile modunda
        # önce tek geçişli hızlı scanned_profile_ocr dene (gereksiz 200->300 DPI report_ocr geçişini atla).
        if ext == ".pdf" and not has_embedded_text and extract_text is _DEFAULT_EXTRACT_TEXT:
            tried_scanned_fallback = True
            forced_scanned = _try_scanned_profile_fallback(
                tmp_path,
                ext,
                safe_name=safe_name,
                text_parsed={},
                full_text="",
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
                progress_callback=progress_callback,
                pct_range=(15, 90),
                deadline_monotonic=eff_deadline,
            )
            if forced_scanned is not None:
                forced_scanned["file_name"] = safe_name
                if "page_count" not in forced_scanned:
                    forced_scanned["page_count"] = (
                        len(forced_scanned.get("draft_sections") or []) or 1
                    )
                _emit_scan_progress(
                    progress_callback,
                    stage="assemble",
                    percent=92,
                    detail="Taslak kesitler birleştiriliyor...",
                )
                return _warn_missing_design_pressure(
                    forced_scanned,
                    profile_mode=safe_mode,
                    file_name=safe_name,
                )

        if fitz_pages is not None:
            _emit_scan_progress(
                progress_callback,
                stage="text_extract",
                percent=25,
                detail="PDF metin katmanı okundu",
                engine="fitz",
            )
            pages = []
            page_count = len(fitz_pages)
            default_source = "text-layer"
            full_text = "\n".join(fitz_pages)
        else:
            try:
                pages = _call_extract_text_with_hooks(
                    tmp_path,
                    progress_callback=progress_callback,
                    deadline_monotonic=eff_deadline,
                    pct_range=(20, 55),
                )
            except ReportOcrError as exc:
                if ext in _RASTER_SCAN_EXTENSIONS and extract_text is _DEFAULT_EXTRACT_TEXT:
                    pages = []
                    raster_ocr_error = exc
                else:
                    raise AppError(exc.code, str(exc), status_code=422) from exc
            page_count = len(pages) if pages else (1 if ext in _RASTER_SCAN_EXTENSIONS else 0)
            default_source = pages[0].source if pages else "pdf-text-layer"
            full_text = "\n".join(page.text for page in pages)

        _emit_scan_progress(
            progress_callback,
            stage="profile_parse",
            percent=60,
            detail="KP ve kot verileri ayrıştırılıyor...",
        )
        text_parsed = parse_plan_profile_text(
            full_text,
            max_section_length_m=max_section_length_m,
            max_elevation_diff_m=max_elevation_diff_m,
            file_name=safe_name,
        )
        if fitz_pages is not None and text_parsed.get("elevation_point_count", 0) < 2:
            try:
                pypdf_pages = extract_text(tmp_path)
            except ReportOcrError:
                pypdf_pages = []
            if pypdf_pages:
                pypdf_text = "\n".join(page.text for page in pypdf_pages)
                pypdf_parsed = parse_plan_profile_text(
                    pypdf_text,
                    max_section_length_m=max_section_length_m,
                    max_elevation_diff_m=max_elevation_diff_m,
                    file_name=safe_name,
                )
                if pypdf_parsed.get("elevation_point_count", 0) > text_parsed.get(
                    "elevation_point_count", 0
                ):
                    fitz_meta = text_parsed.get("pipe_meta") or {}
                    pypdf_meta = pypdf_parsed.get("pipe_meta") or {}
                    merged_meta = {
                        k: (
                            fitz_meta[k]
                            if fitz_meta.get(k) not in (None, "")
                            else pypdf_meta.get(k)
                        )
                        for k in (
                            "outside_diameter_mm",
                            "wall_thickness_mm",
                            "design_pressure_bar",
                            "material_grade",
                            "smys_mpa",
                        )
                    }
                    pypdf_parsed["pipe_meta"] = merged_meta
                    for ds in pypdf_parsed.get("draft_sections") or []:
                        for k, v in merged_meta.items():
                            ds[k] = v
                    fitz_proj = dossier_service.extract_project_name_from_text(
                        full_text, max_lines=None
                    )
                    if fitz_proj:
                        pypdf_parsed["detected_project_name"] = fitz_proj
                    if (
                        text_parsed.get("strategy") == "auto_split"
                        and pypdf_parsed.get("strategy") == "explicit"
                        and len(pypdf_parsed.get("draft_sections") or []) == 1
                    ):
                        ds0 = pypdf_parsed["draft_sections"][0]
                        sec_no = str(ds0.get("section_no") or "").strip()
                        if sec_no and sec_no.lower() not in full_text.lower():
                            pypdf_parsed["strategy"] = "auto_split"
                            ds0["section_no"] = "K-01"
                            s_kp = str(ds0.get("start_kp") or "")
                            e_kp = str(ds0.get("end_kp") or "")
                            ds0["description"] = (
                                f"Plan-Profil Taslak Kesit K-01 (KP {s_kp} – {e_kp})"
                            )
                    text_parsed = pypdf_parsed
        if ext == ".pdf":
            cad_parsed = _extract_cad_plan_profile(
                tmp_path,
                pipe_meta=text_parsed.get("pipe_meta", {}),
                file_name=safe_name,
                max_section_length_m=max_section_length_m,
            )
        if ext == ".pdf" and cad_parsed is None and extract_text is _DEFAULT_EXTRACT_TEXT:
            vec_res = vector_profile_parser.parse_vector_profile_pdf(tmp_path, file_name=safe_name)
            if vec_res is not None and len(vec_res.points) >= 5:
                text_pt_count = int(text_parsed.get("elevation_point_count") or 0)
                if (
                    len(vec_res.points) > text_pt_count
                    or vec_res.wt_segments
                    or vec_res.horizontal_curves
                ):
                    vector_parsed = _build_vector_band_response(
                        vec_res,
                        text_parsed=text_parsed,
                        full_text=full_text,
                        max_section_length_m=max_section_length_m,
                        max_elevation_diff_m=max_elevation_diff_m,
                        file_name=safe_name,
                    )
        if (
            cad_parsed is None
            and vector_parsed is None
            and not tried_scanned_fallback
            and extract_text is _DEFAULT_EXTRACT_TEXT
            and (
                text_parsed.get("elevation_point_count", 0) < 2
                or raster_ocr_error is not None
                or (
                    safe_mode == "hydrotest_section_profile"
                    and text_parsed.get("strategy") not in {"cad_profile", "explicit"}
                )
            )
        ):
            scanned_parsed = _try_scanned_profile_fallback(
                tmp_path,
                ext,
                safe_name=safe_name,
                text_parsed=text_parsed,
                full_text=full_text,
                max_section_length_m=max_section_length_m,
                max_elevation_diff_m=max_elevation_diff_m,
                progress_callback=progress_callback,
                pct_range=(68, 92),
                deadline_monotonic=eff_deadline,
            )
        if scanned_parsed is None and raster_ocr_error is not None:
            raise AppError(
                raster_ocr_error.code, str(raster_ocr_error), status_code=422
            ) from raster_ocr_error
    finally:
        if unlink_staged:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    _emit_scan_progress(
        progress_callback,
        stage="assemble",
        percent=92,
        detail="Taslak kesitler birleştiriliyor...",
    )

    if cad_parsed is not None:
        parsed = cad_parsed
        extraction_method = "pdf-cad-vector"
    elif vector_parsed is not None:
        parsed = vector_parsed
        extraction_method = str(vector_parsed.get("extraction_method") or "pdf-vector-band")
    elif scanned_parsed is not None:
        parsed = scanned_parsed
        extraction_method = str(scanned_parsed.get("extraction_method") or "ocr-profile-band")
    else:
        page_texts = fitz_pages if fitz_pages is not None else [page.text for page in pages]
        per_page_hydro = (
            _parse_multipage_hydrotest_text_pages(
                page_texts,
                base_parsed=text_parsed,
                max_section_length_m=max_section_length_m,
                file_name=safe_name,
            )
            if safe_mode != "detailed_plan_profile"
            and len(page_texts) >= 2
            and text_parsed.get("strategy") != "explicit"
            else None
        )
        if per_page_hydro is not None:
            parsed = per_page_hydro
            extraction_method = f"{default_source}-multipage-hydrotest"
        else:
            parsed = text_parsed
            extraction_method = default_source
    parsed["file_name"] = safe_name
    parsed["page_count"] = page_count
    parsed["extraction_method"] = extraction_method
    if not parsed.get("detected_project_name"):
        parsed["detected_project_name"] = dossier_service.extract_project_name_from_text(
            full_text, max_lines=None
        )
    return _warn_missing_design_pressure(
        parsed,
        profile_mode=safe_mode,
        raw_text=full_text,
        file_name=safe_name,
    )


def _normalize_alignment_points(
    raw_points: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    pts: list[dict[str, Any]] = []
    for raw in raw_points or []:
        if not isinstance(raw, dict):
            continue
        kp_val = as_float(raw.get("kp_m") if raw.get("kp_m") is not None else raw.get("station_m"))
        el_val = as_float(raw.get("elevation_m"))
        if kp_val is None or el_val is None:
            continue
        entry: dict[str, Any] = {
            "kp_m": round(kp_val, 2),
            "elevation_m": round(el_val, 3),
        }
        px = as_float(raw.get("plan_x_m"))
        pz = as_float(raw.get("plan_z_m"))
        if px is not None and pz is not None and math.isfinite(px) and math.isfinite(pz):
            entry["plan_x_m"] = round(px, 3)
            entry["plan_z_m"] = round(pz, 3)
        pts.append(entry)
    pts.sort(key=lambda item: float(item["kp_m"]))
    dedup: list[dict[str, Any]] = []
    for item in pts:
        if not dedup or abs(float(item["kp_m"]) - float(dedup[-1]["kp_m"])) > 0.5:
            dedup.append(item)
        else:
            prev_has_plan = dedup[-1].get("plan_x_m") is not None
            cur_has_plan = item.get("plan_x_m") is not None
            if cur_has_plan or not prev_has_plan:
                dedup[-1] = item
    return dedup


def save_project_master_alignment(
    db: OrmSession,
    *,
    workspace_hash: str,
    project_id: str,
    alignment: dict[str, Any],
    commit: bool = True,
) -> dict[str, Any]:
    """Projenin Ana Güzergâh Referansını (kot, kurp, et kalınlığı, geçişler) kaydeder/birleştirir."""
    project = project_service.get_project(db, project_id, workspace_hash)
    defaults = copy.deepcopy(project.defaults) if isinstance(project.defaults, dict) else {}
    existing = defaults.get("master_alignment")
    if not isinstance(existing, dict):
        existing = {}

    merged_pts = _normalize_alignment_points(
        [*(existing.get("profile_points") or []), *(alignment.get("profile_points") or [])]
    )

    wt_by_key: dict[tuple[float, float], dict[str, float]] = {}
    for seg in [*(existing.get("wt_segments") or []), *(alignment.get("wt_segments") or [])]:
        if not isinstance(seg, dict):
            continue
        s_k = as_float(seg.get("start_kp_m"))
        e_k = as_float(seg.get("end_kp_m"))
        wt_v = as_float(seg.get("wall_thickness_mm"))
        if (
            s_k is not None
            and e_k is not None
            and wt_v is not None
            and e_k > s_k + 0.05
            and wt_v > 0
        ):
            key = (round(s_k, 2), round(e_k, 2))
            wt_by_key[key] = {
                "start_kp_m": key[0],
                "end_kp_m": key[1],
                "wall_thickness_mm": round(wt_v, 2),
            }
    merged_wt = sorted(wt_by_key.values(), key=lambda item: item["start_kp_m"])

    merged_lms: list[dict[str, Any]] = []
    for lm in [*(existing.get("landmarks") or []), *(alignment.get("landmarks") or [])]:
        if not isinstance(lm, dict):
            continue
        kp_v = as_float(lm.get("kp_m"))
        lbl = str(lm.get("label") or "").strip()
        if kp_v is None or not lbl:
            continue
        kind_v = str(lm.get("kind") or "crossing").strip() or "crossing"
        if any(
            abs(float(prev["kp_m"]) - kp_v) < 20.0 and prev["kind"] == kind_v for prev in merged_lms
        ):
            continue
        el_v = as_float(lm.get("elevation_m"))
        span_v = as_float(lm.get("span_m"))
        lm_row: dict[str, Any] = {
            "kp_m": round(kp_v, 2),
            "kp": str(lm.get("kp") or format_kp(kp_v)),
            "kind": kind_v,
            "label": lbl,
            "elevation_m": round(el_v, 2) if el_v is not None else None,
            "protection_type": str(lm.get("protection_type") or "").strip().upper(),
        }
        if span_v is not None and span_v > 0.0:
            lm_row["span_m"] = round(span_v, 2)
        merged_lms.append(lm_row)
    merged_lms.sort(key=lambda item: float(item["kp_m"]))

    min_kp_cands = [
        v
        for v in (
            as_float(existing.get("min_kp_m")),
            as_float(alignment.get("min_kp_m")),
            float(merged_pts[0]["kp_m"]) if merged_pts else None,
        )
        if v is not None
    ]
    max_kp_cands = [
        v
        for v in (
            as_float(existing.get("max_kp_m")),
            as_float(alignment.get("max_kp_m")),
            float(merged_pts[-1]["kp_m"]) if merged_pts else None,
        )
        if v is not None
    ]
    min_kp_m = round(min(min_kp_cands), 2) if min_kp_cands else None
    max_kp_m = round(max(max_kp_cands), 2) if max_kp_cands else None
    total_length_m = (
        round(max(0.0, max_kp_m - min_kp_m), 2)
        if min_kp_m is not None and max_kp_m is not None
        else 0.0
    )

    raw_ex_meta = existing.get("pipe_meta")
    ex_meta: dict[str, Any] = raw_ex_meta if isinstance(raw_ex_meta, dict) else {}
    raw_in_meta = alignment.get("pipe_meta")
    in_meta: dict[str, Any] = raw_in_meta if isinstance(raw_in_meta, dict) else {}
    merged_meta = {**ex_meta, **{k: v for k, v in in_meta.items() if v not in (None, "")}}

    src_files = list(
        dict.fromkeys(
            [
                *(str(s) for s in (existing.get("source_files") or []) if str(s).strip()),
                *(str(s) for s in (alignment.get("source_files") or []) if str(s).strip()),
            ]
        )
    )

    saved_alignment: dict[str, Any] = {
        "sheet_kind": str(
            alignment.get("sheet_kind") or existing.get("sheet_kind") or "detailed_plan_profile"
        ),
        "source_files": src_files,
        "min_kp_m": min_kp_m,
        "max_kp_m": max_kp_m,
        "total_length_m": total_length_m,
        "pipe_meta": merged_meta,
        "profile_points": merged_pts[:2000],
        "wt_segments": merged_wt[:256],
        "landmarks": merged_lms[:256],
        "updated_at": utcnow().isoformat(),
    }
    defaults["master_alignment"] = saved_alignment
    project.defaults = defaults
    if total_length_m > 0.0:
        project.pipeline_length_m = total_length_m
    project.updated_at = utcnow()
    db.add(project)
    if commit:
        db.commit()
        db.refresh(project)
    else:
        db.flush()

    return {
        "sheet_kind": saved_alignment["sheet_kind"],
        "source_files": src_files,
        "min_kp_m": min_kp_m,
        "max_kp_m": max_kp_m,
        "total_length_m": total_length_m,
        "point_count": len(saved_alignment["profile_points"]),
        "wt_segment_count": len(saved_alignment["wt_segments"]),
        "landmark_count": len(saved_alignment["landmarks"]),
        "has_plan_coords": sum(
            1 for pt in saved_alignment["profile_points"] if pt.get("plan_x_m") is not None
        )
        >= 2,
    }


def create_sections_from_drafts(
    db: OrmSession,
    *,
    workspace_hash: str,
    project_id: str,
    drafts: list[dict[str, Any]],
    master_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Onaylanan taslak kesitleri seçili proje altında veritabanına kaydeder veya günceller."""
    project = project_service.get_project(db, project_id, workspace_hash)
    existing_sessions = (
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
    existing_by_no: dict[str, HydroSession] = {}
    for sess in existing_sessions:
        raw_no = str(
            ((sess.inputs or {}).get("section_meta") or {}).get("section_no") or ""
        ).strip()
        norm_no = dossier_service.normalize_section_no(raw_no) or raw_no.upper()
        if norm_no and norm_no not in existing_by_no:
            existing_by_no[norm_no] = sess

    saved_sessions: list[HydroSession] = []
    updated_count = 0

    for idx, draft in enumerate(drafts, start=1):
        raw_sec_no = str(draft.get("section_no") or f"K-{idx:02d}").strip()
        sec_no = raw_sec_no
        start_m = parse_kp_meters(draft.get("start_kp"))
        end_m = parse_kp_meters(draft.get("end_kp"))
        start_kp = (
            format_kp(start_m) if start_m is not None else str(draft.get("start_kp") or "").strip()
        )
        end_kp = format_kp(end_m) if end_m is not None else str(draft.get("end_kp") or "").strip()

        if start_m is not None and end_m is not None and end_m <= start_m:
            db.rollback()
            raise AppError(
                "validation_error",
                f"{sec_no}: Bitiş KP ({end_kp}), başlangıç KP ({start_kp}) değerinden büyük olmalıdır.",
                status_code=422,
            )

        norm_sec_key = dossier_service.normalize_section_no(sec_no) or sec_no.upper()
        existing = existing_by_no.get(norm_sec_key)
        # Jenerik K-01/K-XX etiketi ayrık KP aralıklı ayrı bir paftadan geliyorsa önceki bölümü ezme
        if existing is not None and re.fullmatch(r"K-\d+", norm_sec_key):
            ex_meta = (existing.inputs or {}).get("section_meta") or {}
            ex_s = parse_kp_meters(ex_meta.get("start_kp"))
            ex_e = parse_kp_meters(ex_meta.get("end_kp"))
            if (ex_s is None or ex_e is None) and ex_meta.get("location"):
                loc_kps = [
                    parse_kp_meters(f"{m.group(1)}+{m.group(2)}")
                    for m in _CHAINAGE_RE.finditer(str(ex_meta.get("location")))
                ]
                loc_kps = [val for val in loc_kps if val is not None]
                if len(loc_kps) >= 2:
                    ex_s = ex_s if ex_s is not None else loc_kps[0]
                    ex_e = ex_e if ex_e is not None else loc_kps[1]
            if (
                start_m is not None
                and end_m is not None
                and ex_s is not None
                and ex_e is not None
                and (end_m <= ex_s + 1.0 or start_m >= ex_e - 1.0)
            ):
                existing = None
                seq = 1
                while f"K-{seq:02d}" in existing_by_no:
                    seq += 1
                sec_no = f"K-{seq:02d}"
                norm_sec_key = sec_no

        length_m = (
            round(end_m - start_m, 2)
            if start_m is not None and end_m is not None
            else _parse_float(str(draft.get("length_m") or "")) or 12_000.0
        )

        raw_desc = str(draft.get("description") or "").strip()
        if raw_desc and sec_no != raw_sec_no and raw_sec_no in raw_desc:
            raw_desc = raw_desc.replace(raw_sec_no, sec_no, 1)
        description = raw_desc or f"{project.name} · {sec_no}"
        location = (
            f"KP {start_kp} – {end_kp}" if start_kp and end_kp else str(draft.get("location") or "")
        )

        raw_pts: list[dict[str, float]] = []
        for pt in draft.get("profile_points") or []:
            if not isinstance(pt, dict):
                continue
            st_val = _parse_float(str(pt.get("station_m")))
            el_val = _parse_float(str(pt.get("elevation_m")))
            if st_val is None or el_val is None:
                continue
            pt_entry: dict[str, float] = {
                "station_m": round(max(0.0, min(length_m, st_val)), 2),
                "elevation_m": round(el_val, 2),
            }
            px_val = (
                _parse_float(str(pt.get("plan_x_m"))) if pt.get("plan_x_m") is not None else None
            )
            pz_val = (
                _parse_float(str(pt.get("plan_z_m"))) if pt.get("plan_z_m") is not None else None
            )
            if (
                px_val is not None
                and pz_val is not None
                and math.isfinite(px_val)
                and math.isfinite(pz_val)
            ):
                pt_entry["plan_x_m"] = round(px_val, 3)
                pt_entry["plan_z_m"] = round(pz_val, 3)
            raw_pts.append(pt_entry)
        raw_pts.sort(key=lambda item: item["station_m"])

        sec_od_mm = float(draft.get("outside_diameter_mm") or 406.4)
        sec_smys_mpa = float(draft.get("smys_mpa") or 450.0)
        sec_grade = str(draft.get("material_grade") or "").strip() or None
        built_segments: list[dict[str, Any]] = []
        sec_origin_kp = float(start_m) if start_m is not None else 0.0
        for wt_seg in draft.get("wt_segments") or []:
            if not isinstance(wt_seg, dict):
                continue
            ws_kp = _parse_float(str(wt_seg.get("start_kp_m")))
            we_kp = _parse_float(str(wt_seg.get("end_kp_m")))
            wt_val = _parse_float(str(wt_seg.get("wall_thickness_mm")))
            if ws_kp is None or we_kp is None or wt_val is None or wt_val <= 0.0:
                continue
            loc_start = round(max(0.0, ws_kp - sec_origin_kp), 2)
            loc_end = round(min(length_m, we_kp - sec_origin_kp), 2)
            seg_len_val = round(loc_end - loc_start, 2)
            if seg_len_val <= 0.05:
                continue
            seg_row: dict[str, Any] = {
                "outside_diameter_mm": round(sec_od_mm, 2),
                "wall_thickness_mm": round(wt_val, 2),
                "length_m": seg_len_val,
                "start_station_m": loc_start,
                "smys_mpa": sec_smys_mpa,
            }
            if sec_grade:
                seg_row["material_grade"] = sec_grade
            built_segments.append(seg_row)

        raw_lms: list[dict[str, Any]] = []
        for lm in draft.get("landmarks") or []:
            if not isinstance(lm, dict):
                continue
            st_val = _parse_float(str(lm.get("station_m")))
            label_val = str(lm.get("label") or "").strip()
            if st_val is None or not label_val:
                continue
            el_val = (
                _parse_float(str(lm.get("elevation_m")))
                if lm.get("elevation_m") is not None
                else None
            )
            raw_prot = str(lm.get("protection_type") or "").strip().upper()
            if not raw_prot:
                raw_prot = scanned_profile_ocr.extract_protection_code(label_val)
            raw_span = _parse_float(str(lm.get("span_m"))) if lm.get("span_m") is not None else None
            lm_entry: dict[str, Any] = {
                "station_m": round(max(0.0, min(length_m, st_val)), 1),
                "kp": str(lm.get("kp") or ""),
                "kind": str(lm.get("kind") or "crossing"),
                "label": label_val,
                "elevation_m": round(el_val, 1) if el_val is not None else None,
                "protection_type": raw_prot,
            }
            if raw_span is not None and raw_span > 0.0:
                lm_entry["span_m"] = round(raw_span, 2)
            raw_lms.append(lm_entry)

        raw_eq: list[dict[str, Any]] = []
        for eq_idx, eq in enumerate(draft.get("equipment") or [], start=1):
            if not isinstance(eq, dict):
                continue
            st_val = _parse_float(str(eq.get("station_m")))
            label_val = str(eq.get("label") or "").strip()
            if st_val is None or not label_val:
                continue
            el_val = (
                _parse_float(str(eq.get("elevation_m")))
                if eq.get("elevation_m") is not None
                else None
            )
            raw_eq.append(
                {
                    "id": str(eq.get("id") or f"eq-{sec_no}-{eq_idx}"),
                    "type": scene_service.normalize_equipment_type(
                        eq.get("type") or eq.get("kind")
                    ),
                    "label": label_val,
                    "station_m": round(max(0.0, min(length_m, st_val)), 1),
                    "elevation_m": round(el_val, 1) if el_val is not None else None,
                    "status": scene_service.normalize_equipment_status(eq.get("status")),
                }
            )

        inputs = session_service.default_inputs()
        inputs["section_meta"] = {
            "section_no": sec_no,
            "description": description,
            "location": location,
            "start_kp": start_kp,
            "end_kp": end_kp,
            "test_date": str(draft.get("test_date") or ""),
            "test_type": "Hidrostatik test",
            "notes": str(draft.get("notes") or "Plan-profil PDF taramasıyla oluşturuldu."),
        }
        inputs["geometry"] = {
            "outside_diameter_mm": draft.get("outside_diameter_mm") or 406.4,
            "wall_thickness_mm": draft.get("wall_thickness_mm") or 8.74,
            "length_m": length_m,
        }
        inputs["section_profile"] = {
            "highest_elevation_m": draft.get("highest_elevation_m"),
            "lowest_elevation_m": draft.get("lowest_elevation_m"),
            "start_elevation_m": draft.get("start_elevation_m"),
            "end_elevation_m": draft.get("end_elevation_m"),
            "design_pressure_bar": draft.get("design_pressure_bar"),
            "smys_mpa": draft.get("smys_mpa") or 450.0,
        }
        inputs["segments"] = built_segments
        inputs["profile_points"] = raw_pts
        inputs["landmarks"] = raw_lms
        inputs["equipment"] = raw_eq
        if draft.get("material_grade"):
            inputs["material_grade"] = str(draft["material_grade"])

        session_name = (
            f"{sec_no} · KP {start_kp}–{end_kp} · {project.code or project.name}"
            if start_kp and end_kp
            else f"{sec_no} · {project.code or project.name}"
        )

        if existing is not None:
            merged_inputs = copy.deepcopy(existing.inputs or session_service.default_inputs())
            ex_geom = merged_inputs.get("geometry") or {}
            ex_prof = merged_inputs.get("section_profile") or {}
            merged_inputs["section_meta"] = {
                **(merged_inputs.get("section_meta") or {}),
                **inputs["section_meta"],
            }
            new_geom = dict(inputs["geometry"])
            if draft.get("outside_diameter_mm") is None and ex_geom.get("outside_diameter_mm"):
                new_geom["outside_diameter_mm"] = ex_geom["outside_diameter_mm"]
            if draft.get("wall_thickness_mm") is None and ex_geom.get("wall_thickness_mm"):
                new_geom["wall_thickness_mm"] = ex_geom["wall_thickness_mm"]
            merged_inputs["geometry"] = {
                **ex_geom,
                **new_geom,
            }
            new_prof = dict(inputs["section_profile"])
            if draft.get("design_pressure_bar") is None and ex_prof.get("design_pressure_bar"):
                new_prof["design_pressure_bar"] = ex_prof["design_pressure_bar"]
            if draft.get("smys_mpa") is None and ex_prof.get("smys_mpa"):
                new_prof["smys_mpa"] = ex_prof["smys_mpa"]
            merged_inputs["section_profile"] = {
                **ex_prof,
                **new_prof,
            }
            existing_segments = list(merged_inputs.get("segments") or [])
            existing_seg_total = sum(
                float((seg or {}).get("length_m") or 0.0)
                for seg in existing_segments
                if isinstance(seg, dict)
            )
            if built_segments:
                merged_inputs["segments"] = built_segments
            elif len(existing_segments) > 1 and abs(existing_seg_total - float(length_m)) <= 1.0:
                merged_inputs["segments"] = existing_segments
            else:
                merged_inputs["segments"] = []
            merged_inputs["profile_points"] = raw_pts
            merged_inputs["landmarks"] = raw_lms
            if raw_eq:
                merged_inputs["equipment"] = raw_eq
            if inputs.get("material_grade"):
                merged_inputs["material_grade"] = inputs["material_grade"]
            existing.inputs = session_service.normalize_inputs(merged_inputs)
            existing.name = session_name
            existing.revision = int(existing.revision or 0) + 1
            existing.updated_at = utcnow()
            dossier_service.ensure_section_form_slots(db, existing, commit=False)
            db.flush()
            saved_sessions.append(existing)
            updated_count += 1
        else:
            created = session_service.create_session(
                db,
                workspace_hash=workspace_hash,
                name=session_name,
                project_id=project.id,
                inputs=inputs,
                commit=False,
            )
            existing_by_no[norm_sec_key] = created
            saved_sessions.append(created)

    if master_alignment:
        save_project_master_alignment(
            db,
            workspace_hash=workspace_hash,
            project_id=project_id,
            alignment=master_alignment,
            commit=False,
        )
    db.commit()
    created_items: list[dict[str, Any]] = []
    for sess in saved_sessions:
        db.refresh(sess)
        created_items.append(session_service.session_brief(sess))

    return {
        "project_id": project.id,
        "created_count": len(created_items),
        "updated_count": updated_count,
        "items": created_items,
    }
