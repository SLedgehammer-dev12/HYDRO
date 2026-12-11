"""Taranmis plan-profil paftalari ve grafiksel hidrostatik test profilleri icin token tabanli OCR hatti."""

from __future__ import annotations

import io
import math
import re
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator, Literal, Sequence

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

FeatureKind = Literal[
    "river",
    "wet_stream",
    "dry_stream",
    "hdd",
    "road",
    "highway",
    "railway",
    "power_line",
    "telecom",
    "foreign_pipe",
    "valve_station",
    "pig_station",
    "crossing",
]

MAX_OCR_IMAGE_PIXELS = 64_000_000
MAX_TIFF_FRAMES = 100

KP_PATTERN = re.compile(r"(?<!\d)(-?\d{1,3})\s*\+\s*(\d{1,3}(?:[.,]\d+)?)")
WT_PATTERN = re.compile(
    r"(?i)(?:wt|w\.t\.|s\.t\.|et\s*kal[ıi]nl[ıi][ğg][ıi]|wall\s*thickness)?\s*[:=]?\s*"
    r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*mm\b"
)
LABELED_WT_PATTERN = re.compile(
    r"(?i)(?:(?:wt|w\.t\.|s\.t\.|et\s*kal[ıi]nl[ıi][ğg\u00b7]?[ıi]|kal[ıi]nl[ıi][ğg\u00b7]?[ıi]|"
    r"wall\s*thickness)|(?<![a-zA-Z])t)\s*[:=]?\s*(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*mm\b"
)
OD_PATTERN = re.compile(
    r"(?i)(?:od|d[ıi][şs]\s*[çc]ap|pipe\s*diameter|dp(?:\s*\([^)]+\))?)\s*[:=]?\s*"
    r"(?:\d+\s*[\"”]\s*\()?\s*(\d{2,4}(?:[.,]\d{1,2})?)\s*mm"
)
SMYS_PATTERN = re.compile(r"(?i)smys\s*[:=]?\s*(\d{3}(?:[.,]\d+)?)\s*mpa")
GRADE_PATTERN = re.compile(
    r"(?i)\b("
    r"API[\s\-]*5L\s*(?:PSL\s*[12]\s*)?(?:GR\.?\s*B|GRADE\s*B|B(?=\b)|L\s*\d{3}[A-Z]?|X\s*\d{2}[A-Z]?)"
    r"|API[\s\-]+X\s*\d{2}[A-Z]?"
    r"|X(?:42|46|52|56|60|65|70|80)[A-Z]?"
    r"|L(?:245|290|320|360|390|415|450|485|555)[A-Z]?"
    r")\b"
)
DESIGN_P_PATTERN = re.compile(
    r"(?i)(?:\b(?:dizayn|tasar[ıi]m|design|[ıi][şs]letme|operating)\s*(?:bas[ıi]nc[ıi]|pressure|p)"
    r"|(?:maop|mop|dp))\s*[:=]?\s*(\d{1,3}(?:[.,]\d+)?)\s*bar(?:g)?\b"
)
CLASS_PATTERN = re.compile(
    r"(?i)(?:\bclass|\b(?:lokasyon|b[öo]lge|hat|tasar[ıi]m|location)\s*s[ıi]n[ıi]f[ıi]?)\s*[:=\-]?\s*"
    r"([1-4])(?:\s*[&,/]\s*([1-4]))?\b"
)

INCH_TO_MM: dict[int, float] = {
    4: 114.3,
    6: 168.3,
    8: 219.1,
    10: 273.1,
    12: 323.9,
    14: 355.6,
    16: 406.4,
    18: 457.2,
    20: 508.0,
    22: 558.8,
    24: 609.6,
    26: 660.4,
    28: 711.2,
    30: 762.0,
    32: 812.8,
    34: 863.6,
    36: 914.4,
    38: 965.2,
    40: 1016.0,
    42: 1066.8,
    44: 1117.6,
    46: 1168.4,
    48: 1219.2,
    52: 1320.8,
    56: 1422.4,
}

API_5L_GRADE_SMYS_MPA: dict[str, float] = {
    "B": 245.0,
    "L245": 245.0,
    "X42": 290.0,
    "L290": 290.0,
    "X46": 320.0,
    "L320": 320.0,
    "X52": 360.0,
    "L360": 360.0,
    "X56": 390.0,
    "L390": 390.0,
    "X60": 415.0,
    "L415": 415.0,
    "X65": 450.0,
    "L450": 450.0,
    "X70": 485.0,
    "L485": 485.0,
    "X80": 555.0,
    "L555": 555.0,
}

_OD_INCH_SYMBOL_RE = re.compile(r'(?i)(?:Ø|∅)\s*(\d{1,2})\s*(?:"|”|\'\'|″|inch\b|inç\b)')
_OD_CAP_INCH_RE = re.compile(
    r"(?i)(?:d[ıi][şs]\s*[çc]ap|boru\s*[çc]ap[ıi]|[çc]ap|cap|od)\s*[:=]?\s*"
    r'(\d{1,2})\s*(?:"|”|\'\'|″|inch\b|inç\b)'
)
_OD_PIPELINE_INCH_RE = re.compile(
    r'(?i)(\d{1,2})\s*(?:"|”|\'\'|″|inch\b|inç\b)\s*'
    r"(?:[A-Za-zÇĞİÖŞÜçğıöşü0-9._-]+\s+){0,3}"
    r"(?:gas\s+pipeline|pipeline|do[ğg]al\s*gaz|boru\s*hatt[ıi]|dgbh|api\s*5l|api\s*x)"
)

_MOJIBAKE_TRANS = str.maketrans(
    {
        "Ý": "İ",
        "ý": "ı",
        "Þ": "Ş",
        "þ": "ş",
        "Ð": "Ğ",
        "ð": "ğ",
    }
)

_DOMAIN_KEYWORDS = (
    "HIDROSTATIK",
    "HYDROSTATIC",
    "PROFIL",
    "SECTION",
    "HMAX",
    "HMIN",
    "BOTAS",
    "KILOMETRE",
    "BORU",
    "DWG",
    "PLAN",
    "ARAZI",
    "ZEMIN",
    "ET KALIN",
)

_CALLOUT_ELEV_RE = re.compile(
    r"(?i)\b(H(?:s|e|max|min)(?:\s*[/]?\s*H(?:s|e|max|min))?)\s*[:;.=]*\s*([0-9][0-9.,‚ ]{1,11})"
)
_EM_KP_RE = re.compile(r"(?i)\bEM\s*[:;.]?\s*(-?\d{1,3}\s*[+/I|]\s*\d{1,3}(?:[.,]\d+)?)")
_YM_KP_RE = re.compile(r"(?i)\bYM\s*[:;.]?\s*(-?\d{1,3}\s*[+/I|]\s*\d{1,3}(?:[.,]\d+)?)")
_TITLE_EM_RANGE_RE = re.compile(
    r"(?i)EM\s*[:;.]?\s*(-?\d{1,3}\s*\+\s*\d{1,3}[.,]\d+)\s*[&\-–]\s*EM\s*[:;.]?\s*"
    r"(-?\d{1,3}\s*\+\s*\d{1,3}[.,]\d+)"
)
_SECTION_NUM_RE = re.compile(
    r"(?i)(?:\bSECTION\s*[-:#]?\s*(\d+)\b|\b(\d+)\s*\.\s*B[ÖO]L[ÜU]M\b|\bB[ÖO]L[ÜU]M\s*[-:#]?\s*(\d+)\b)"
)
_SCALAR_WT_RE = re.compile(
    r"(?i)(?:et\s*kal[ıi]nl[ıi][ğg][ıi]\s*[:=]?\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*mm\b|"
    r"\b(\d{1,2}(?:[.,]\d{1,2})?)\s*mm\s*(?:boru\s*)?et\s*kal[ıi]nl[ıi][ğg][ıi])"
)
_WT_MM_RE = re.compile(r"(?i)(\d{1,2}\s*[.,]\s*\d{1,2})\s*mm\b")
_LEN_M_RE = re.compile(r"(?i)(\d{1,4}\s*[.,]\s*\d{1,2})\s*m\b")
_LEN_SPACE_M_RE = re.compile(r"(?i)\b(\d{1,4})\s+(\d{2})\s*m\b")
_INLINE_PROTECTION_RE = re.compile(r"\b(CCW|LCW|CS|HDD|CASING)\b", re.IGNORECASE)

_STAMP_NOISE_RE = re.compile(
    r"(?i)(?:H[İI]ZAN|DO[ĞG]AL\s*GAZ|YAPIM\s*[İI][ŞS][İI]|H[İI]DROSTAT[İI]K|AKT[İI]V[İI]TES[İI]"
    r"|SETYOL|BOTA[ŞS]|DWG\s*BORU|PROF[İI]L[İI]|ORGAN[İI]ZE\s*SANAY|SAN\.?\s*TES"
    r"|YAP[Iİ]\s*DENET|MUSTAFA|YAZICI|T[İI]CARET\s*S[İI]C[İI]L|BATMAN|HERK[İI]|SECTION)"
)

_RAPID_OCR_ENGINE: Any = None
_RAPID_OCR_LOCK = threading.Lock()
_NATIVE_PDF_LOCK = threading.Lock()


@dataclass
class OcrToken:
    """Normalized top-left pixel-space OCR token."""

    text: str
    confidence: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return 0.5 * (self.x0 + self.x1)

    @property
    def cy(self) -> float:
        return 0.5 * (self.y0 + self.y1)


@dataclass
class ProfilePoint:
    """Extracted (station, ground/pipe elevation) profile sample."""

    kp_m: float
    ground_elev_m: float
    pipe_elev_m: float | None = None
    source_file: str = ""
    confidence: float = 1.0


@dataclass
class ProfileWallSegment:
    """Pipe wall-thickness span extracted from bottom WT dimension strip."""

    start_kp_m: float
    end_kp_m: float
    wall_thickness_mm: float
    confidence: float = 1.0


@dataclass
class ProfileCrossing:
    """Classified pipeline crossing or landmark extracted from OCR callouts."""

    kp_start_m: float
    kp_end_m: float
    feature_type: str
    name: str
    protection_type: str = ""
    confidence: float = 0.9


@dataclass
class ScannedProfileResult:
    """Complete result produced by scanned band or graphical hydrotest profile OCR."""

    filename: str
    parser_mode: str
    section_name: str = ""
    points: list[ProfilePoint] = field(default_factory=list)
    wt_segments: list[ProfileWallSegment] = field(default_factory=list)
    features: list[ProfileCrossing] = field(default_factory=list)
    start_kp_m: float | None = None
    end_kp_m: float | None = None
    od_mm: float | None = None
    smys_mpa: float | None = None
    material_grade: str | None = None
    design_pressure_bar: float | None = None
    default_location_class: int | None = None
    orientation_deg: int = 0
    engine: str = "none"
    confidence: float = 0.0
    text_dump: str = ""
    warnings: list[str] = field(default_factory=list)
    wall_thickness_mm: float | None = None


@dataclass
class _CalloutBlock:
    cx: float
    cy: float
    label: str = ""
    elev_m: float | None = None
    em_kp_m: float | None = None
    ym_kp_m: float | None = None
    feature_texts: list[str] = field(default_factory=list)


_CYRILLIC_HOMOGLYPH_TRANS = str.maketrans(
    {
        "Н": "H",
        "н": "h",
        "е": "e",
        "Е": "E",
        "а": "a",
        "А": "A",
        "о": "o",
        "О": "O",
        "р": "p",
        "Р": "P",
        "с": "c",
        "С": "C",
        "\u201a": ",",
    }
)


def _normalize_ocr_profile_text(text: str) -> str:
    """Normalize Cyrillic OCR homoglyphs, low-9 commas, and stray box brackets."""
    cleaned = text.translate(_MOJIBAKE_TRANS).translate(_CYRILLIC_HOMOGLYPH_TRANS)
    cleaned = re.sub(r"[|\[\]]", " ", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _extract_section_number(text: str) -> str | None:
    m_sec = _SECTION_NUM_RE.search(_normalize_ocr_profile_text(text))
    if not m_sec:
        return None
    return next((g for g in m_sec.groups() if g), None)


def _extract_scalar_wall_thickness_mm(text_dump: str) -> float | None:
    norm = _normalize_ocr_profile_text(text_dump)
    for m in _SCALAR_WT_RE.finditer(norm):
        raw = next((g for g in m.groups() if g), None)
        if not raw:
            continue
        val = parse_number(raw)
        if val is not None and 2.0 <= val <= 40.0:
            return round(val, 2)
    return None


def _ascii_upper(text: str) -> str:
    return (
        text.replace("İ", "I")
        .replace("ı", "i")
        .replace("Ş", "S")
        .replace("ş", "s")
        .replace("Ğ", "G")
        .replace("ğ", "g")
        .replace("Ü", "U")
        .replace("ü", "u")
        .replace("Ö", "O")
        .replace("ö", "o")
        .replace("Ç", "C")
        .replace("ç", "c")
        .upper()
    )


def normalize_turkish_mojibake(text: str) -> str:
    """Repair legacy AutoCAD / Win-1254 Turkish font mojibake inside extracted PDF text."""
    if not text:
        return ""
    fixed = text.translate(_MOJIBAKE_TRANS)
    fixed = re.sub(r"(?<=[A-ZÇĞİÖŞÜ])—(?=[A-ZÇĞİÖŞÜ])", "Ğ", fixed)
    fixed = re.sub(r"(?<=[A-Za-zÇĞİÖŞÜçğıöşü])—(?=[A-Za-zÇĞİÖŞÜçğıöşü])", "ğ", fixed)
    fixed = re.sub(r"(?<=[A-ZÇĞİÖŞÜ])˙(?=[A-ZÇĞİÖŞÜ])", "Ç", fixed)
    fixed = re.sub(r"(?<=[A-Za-zÇĞİÖŞÜçğıöşü])˙(?=[A-Za-zÇĞİÖŞÜçğıöşü])", "ç", fixed)
    return fixed


def parse_number(raw: str) -> float | None:
    """Parse Turkish or English formatted number cleanly."""
    if not raw:
        return None
    s = raw.strip().replace("\u00a0", "").replace(" ", "")
    s = re.sub(r"[^0-9.,+\-]", "", s)
    if not s or s in {"-", "+", ".", ","}:
        return None
    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_kp_to_m(raw: str) -> float | None:
    """Parse K+MMM(.mm) chainage string into meters."""
    if not raw:
        return None
    cleaned = raw.strip().replace("%%U", "").replace("%%u", "")
    m = KP_PATTERN.search(cleaned)
    if not m:
        return None
    km_tok = m.group(1)
    km = int(km_tok)
    rem_str = m.group(2).replace(",", ".")
    try:
        rem = float(rem_str)
    except ValueError:
        return None
    sign = -1.0 if km_tok.startswith("-") else 1.0
    return sign * (abs(km) * 1000.0 + rem)


def _clean_kp_token(raw: str) -> float | None:
    cleaned = re.sub(r"\s+", "", raw)
    cleaned = cleaned.replace("/+", "+").replace("+/", "+").replace("|+", "+").replace("+|", "+")
    cleaned = cleaned.replace("/", "+") if "+" not in cleaned else cleaned
    return parse_kp_to_m(cleaned)


def infer_smys_from_grade(grade: str | None) -> float | None:
    """Map API 5L / ISO 3183 steel grade strings to SMYS (MPa)."""
    if not grade:
        return None
    up = re.sub(r"\b([XL])\s+(\d{2,3})([A-Z]?)\b", r"\1\2\3", grade.upper())
    m_xl = re.search(r"\b([XL]\d{2,3})[A-Z]?\b", up)
    if m_xl:
        return API_5L_GRADE_SMYS_MPA.get(m_xl.group(1))
    if re.search(r"\b(?:GR\.?\s*B|GRADE\s*B|PSL\s*[12]\s*B|5L\s*B)\b", up) or up.strip() == "B":
        return API_5L_GRADE_SMYS_MPA["B"]
    return None


def extract_od_mm_from_lines(lines: Sequence[str]) -> float | None:
    """Extract main pipeline OD (mm) from explicit mm strings or nominal inch annotations."""
    for t in lines:
        m = OD_PATTERN.search(t)
        if m:
            val = parse_number(m.group(1))
            if val and 50.0 <= val <= 2000.0:
                return val

    sym_hits: list[int] = []
    cap_hits: list[int] = []
    pipe_hits: list[int] = []
    for t in lines:
        up = t.upper()
        if "ÖLÇÜLERİ" in up or "OLCULERI" in up or "<" in t or ">" in t:
            continue
        for m in _OD_INCH_SYMBOL_RE.finditer(t):
            inch_val = int(m.group(1))
            if 4 <= inch_val <= 60:
                sym_hits.append(inch_val)
        for m in _OD_CAP_INCH_RE.finditer(t):
            inch_val = int(m.group(1))
            if 4 <= inch_val <= 60:
                cap_hits.append(inch_val)
        for m in _OD_PIPELINE_INCH_RE.finditer(t):
            inch_val = int(m.group(1))
            if 4 <= inch_val <= 60:
                pipe_hits.append(inch_val)

    chosen_inch = (
        (max(sym_hits) if sym_hits else None)
        or (max(cap_hits) if cap_hits else None)
        or (max(pipe_hits) if pipe_hits else None)
    )
    if chosen_inch is not None:
        return INCH_TO_MM.get(chosen_inch, round(chosen_inch * 25.4, 1))
    return None


def extract_od_mm_from_text(text: str) -> float | None:
    """Extract main pipeline OD (mm) from a multi-line text block."""
    if not text:
        return None
    return extract_od_mm_from_lines(text.splitlines())


def extract_protection_code(text: str) -> str:
    """Extract inline crossing protection code (CCW, LCW, CS, HDD, CASING)."""
    m = _INLINE_PROTECTION_RE.search(text or "")
    return m.group(1).upper() if m else ""


def classify_feature_text(text: str) -> tuple[FeatureKind, bool, bool] | None:
    """Classify a CAD/PDF feature label using word-boundary regexes."""
    if not text:
        return None
    stripped = text.strip()
    if len(stripped) > 140 or re.match(r"^\s*\d+\.\s*\t", text):
        return None
    if re.search(r"\.{4,}|\blm\s*-\s*\.{2,}", text, re.I):
        return None
    low = text.replace("İ", "i").replace("I", "ı").lower().replace("\u0307", "")
    low = re.sub(r"[_\-\u2010\u2011]+", " ", low).strip()
    if not low:
        return None
    if re.search(r"\b(?:lejant|semboller|legend)\b", low):
        return None
    if re.search(r"\b(?:bkz\.?|kurum\s+g[öo]r[üu][şs]leri|raporu\s+ile|bak[ıi]n[ıi]z)\b", low):
        return None
    if re.search(
        r"\b(?:yol\s+dolgusu|kamula[şs]t[ıi]rma\s+s[ıi]n[ıi]r\w*|kanal\s+kaz[ıi]\w*|"
        r"tip\s+kesit\w*|tipik\s+(?:ge[çc]i[şs]\w*|dere|hat)|ge[çc]i[şs]\s+hakk[ıi]|enh\s+dire[ğg]i)\b",
        low,
    ):
        return None
    if re.search(r"\b(?:pig|launcher|receiver|pig istasyon\w*)\b", low):
        return ("pig_station", True, False)
    if re.search(r"\b(?:vana\w*|valve\w*|mlv|block valve|hat vanas\w*)\b", low):
        return ("valve_station", True, False)
    if re.search(r"\b(?:hdd|yatay sondaj|directional)\b", low):
        return ("hdd", False, True)
    if re.search(r"\b(?:demiryol\w*|railway|tren|ddyol)\b", low):
        return ("railway", False, True)
    if re.search(r"\b(?:otoyol\w*|karayol\w*|highway|devlet yolu|asfalt yol)\b", low):
        return ("highway", False, True)
    if re.search(
        r"\b(?:sulu dere|ds[iı]\s*(?:sulama\s*)?kanal\w*|sulama\s*kanal\w*|nehr?[iı]\w*|nehir\w*|akarsu\w*|"
        r"ırmak|irmak|çay\w*|cay\w*|stream|river)\b",
        low,
    ):
        return ("wet_stream", False, True)
    if re.search(r"\b(?:kuru dere|dere|kanal\w*|canal|channel|bot typ pl 0*30)\b", low):
        return ("dry_stream", False, True)
    if re.search(r"\b(?:toprak yol|road|yol|yolu|bot typ pl 0*20)\b", low):
        return ("road", False, True)
    if re.search(
        r"\b(?:enh|enerji\s+nakil\w*|y[üu]ksek\s+gerilim|elektrik\s+hatt\w*|\d+(?:[.,]\d+)?\s*k[vw])\b",
        low,
    ):
        return ("power_line", False, True)
    if re.search(
        r"\b(?:t[üu]rk\s+telekom|telekom\w*|fiber\s*optik|fiber\s+hat\w*|"
        r"\d+\.?\s*fo\s*h|kablo\s+ge[çc]i[şs]\w*|haberle[şs]me)\b",
        low,
    ):
        return ("telecom", False, True)
    if re.search(
        r"\b(?:mevcut\s+boru|yabanc[ıi]\s+boru|musk[iı]|i[çc]me\s*suyu|"
        r"at[ıi]k\s*su|kanalizasyon|su\s+hatt\w*|boru\s+ge[çc]i[şs]\w*)\b",
        low,
    ):
        return ("foreign_pipe", False, True)
    return None


def _get_rapid_ocr_engine() -> Any:
    global _RAPID_OCR_ENGINE
    if _RAPID_OCR_ENGINE is None:
        with _RAPID_OCR_LOCK:
            if _RAPID_OCR_ENGINE is None:
                from rapidocr_onnxruntime import RapidOCR

                _RAPID_OCR_ENGINE = RapidOCR()
    return _RAPID_OCR_ENGINE


def _run_windows_winrt_tokens(
    pil_img: Image.Image, *, offset_x: float = 0.0, offset_y: float = 0.0
) -> list[OcrToken]:
    """Run Windows 10/11 WinRT ``Windows.Media.Ocr`` and return positioned ``OcrToken`` items."""
    import importlib

    from hidrostatik_test.services import report_ocr as _report_ocr

    ocr_mod = importlib.import_module("winrt.windows.media.ocr")
    glob_mod = importlib.import_module("winrt.windows.globalization")
    img_mod = importlib.import_module("winrt.windows.graphics.imaging")
    streams_mod = importlib.import_module("winrt.windows.storage.streams")

    rgb = pil_img.convert("RGB")
    orig_w, orig_h = rgb.size
    max_dim = 2600
    raw_limit = getattr(ocr_mod.OcrEngine, "max_image_dimension", None)
    if isinstance(raw_limit, int) and raw_limit > 0:
        max_dim = raw_limit
    scale = 1.0
    if max(orig_w, orig_h) > max_dim:
        scale = float(max_dim) / float(max(orig_w, orig_h))
        rgb = rgb.resize(
            (max(1, int(round(orig_w * scale))), max(1, int(round(orig_h * scale)))),
            _pil_lanczos(),
        )
    scaled_w, scaled_h = rgb.size

    png_buf = io.BytesIO()
    rgb.save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()
    if not png_bytes:
        return []

    async def _recognize() -> list[list[tuple[str, float, float, float, float]]]:
        stream = streams_mod.InMemoryRandomAccessStream()
        writer = None
        bitmap = None
        try:
            writer = streams_mod.DataWriter(stream)
            writer.write_bytes(png_bytes)
            await writer.store_async()
            await writer.flush_async()
            writer.detach_stream()
            stream.seek(0)

            decoder = await img_mod.BitmapDecoder.create_async(stream)
            bitmap = await decoder.get_software_bitmap_async()
            engine = None
            for tag in ("tr-TR", "tr", "en-US"):
                try:
                    lang = glob_mod.Language(tag)
                    if ocr_mod.OcrEngine.is_language_supported(lang):
                        engine = ocr_mod.OcrEngine.try_create_from_language(lang)
                        if engine is not None:
                            break
                except Exception:
                    continue
            if engine is None:
                engine = ocr_mod.OcrEngine.try_create_from_user_profile_languages()
            if engine is None:
                return []

            result = await engine.recognize_async(bitmap)
            lines_words: list[list[tuple[str, float, float, float, float]]] = []
            for line in getattr(result, "lines", []) or []:
                words_out: list[tuple[str, float, float, float, float]] = []
                for wd in getattr(line, "words", []) or []:
                    wtxt = str(getattr(wd, "text", "") or "").strip()
                    rect = getattr(wd, "bounding_rect", None)
                    if not wtxt or rect is None:
                        continue
                    words_out.append(
                        (
                            wtxt,
                            float(getattr(rect, "x", 0.0)),
                            float(getattr(rect, "y", 0.0)),
                            max(0.0, float(getattr(rect, "width", 0.0))),
                            max(0.0, float(getattr(rect, "height", 0.0))),
                        )
                    )
                if words_out:
                    lines_words.append(words_out)
            return lines_words
        finally:
            for obj in (bitmap, writer, stream):
                if obj is not None:
                    try:
                        obj.close()
                    except Exception:
                        pass

    lines_words = _report_ocr._run_winrt_coro(_recognize, timeout=45.0)
    vision_blocks = _report_ocr._windows_ocr_words_to_vision_blocks(
        lines_words, img_w=scaled_w, img_h=scaled_h
    )
    tokens: list[OcrToken] = []
    for txt, conf, (bx, by_bot, bw, bh) in vision_blocks:
        x0 = offset_x + bx * orig_w
        x1 = offset_x + (bx + bw) * orig_w
        y0 = offset_y + (1.0 - (by_bot + bh)) * orig_h
        y1 = offset_y + (1.0 - by_bot) * orig_h
        tokens.append(OcrToken(text=txt, confidence=conf, x0=x0, y0=y0, x1=x1, y1=y1))
    return tokens


def _run_tokens_single_image(
    pil_img: Image.Image, tmp_dir: Path, offset_x: float = 0.0, offset_y: float = 0.0
) -> tuple[list[OcrToken], str, str | None]:
    """Run local offline OCR on one Pillow RGB image returning positioned pixel tokens."""
    tmp_img = tmp_dir / "tile.png"
    pil_img.save(tmp_img, format="PNG")
    w, h = pil_img.size
    errors: list[str] = []

    if sys.platform == "darwin":
        try:
            from ocrmac import ocrmac

            try:
                annotations = ocrmac.OCR(
                    str(tmp_img), language_preference=["tr-TR", "en-US"]
                ).recognize()
            except ValueError:
                annotations = ocrmac.OCR(str(tmp_img)).recognize()
            tokens: list[OcrToken] = []
            for item in annotations or []:
                if not item or not item[0]:
                    continue
                txt = str(item[0]).strip()
                if not txt:
                    continue
                conf = float(item[1]) if len(item) > 1 and item[1] is not None else 0.75
                bbox = item[2] if len(item) > 2 and item[2] else (0.0, 0.0, 0.0, 0.0)
                if len(bbox) == 4:
                    bx, by_bot, bw, bh = (
                        float(bbox[0]),
                        float(bbox[1]),
                        float(bbox[2]),
                        float(bbox[3]),
                    )
                else:
                    bx, by_bot, bw, bh = (0.0, 0.0, 0.0, 0.0)
                x0 = offset_x + bx * w
                x1 = offset_x + (bx + bw) * w
                y0 = offset_y + (1.0 - (by_bot + bh)) * h
                y1 = offset_y + (1.0 - by_bot) * h
                tokens.append(OcrToken(text=txt, confidence=conf, x0=x0, y0=y0, x1=x1, y1=y1))
            if tokens:
                return (tokens, "macos_vision", None)
        except Exception as exc:
            errors.append(f"ocrmac: {exc}")

    try:
        engine = _get_rapid_ocr_engine()
        result, _ = engine(str(tmp_img))
        tokens = []
        for item in result or []:
            if not item or len(item) < 2 or not str(item[1]).strip():
                continue
            poly = item[0]
            txt = str(item[1]).strip()
            conf = float(item[2]) if len(item) > 2 and item[2] is not None else 0.72
            xs = [float(p[0]) for p in poly] if poly else [0.0]
            ys = [float(p[1]) for p in poly] if poly else [0.0]
            tokens.append(
                OcrToken(
                    text=txt,
                    confidence=conf,
                    x0=offset_x + min(xs),
                    y0=offset_y + min(ys),
                    x1=offset_x + max(xs),
                    y1=offset_y + max(ys),
                )
            )
        if tokens:
            return (tokens, "rapidocr", None)
    except Exception as exc:
        errors.append(f"rapidocr: {exc}")

    if sys.platform == "win32":
        try:
            win_tokens = _run_windows_winrt_tokens(pil_img, offset_x=offset_x, offset_y=offset_y)
            if win_tokens:
                return (win_tokens, "windows_ocr", None)
        except Exception as exc:
            errors.append(f"windows_ocr: {exc}")

    try:
        import pytesseract

        try:
            data = pytesseract.image_to_data(
                pil_img, lang="tur+eng", timeout=20, output_type=pytesseract.Output.DICT
            )
        except Exception:
            data = pytesseract.image_to_data(
                pil_img, lang="eng", timeout=20, output_type=pytesseract.Output.DICT
            )
        raw_tokens: list[OcrToken] = []
        n_items = len(data.get("text", []))
        for i in range(n_items):
            txt = str(data["text"][i] or "").strip()
            if not txt:
                continue
            raw_conf = float(data["conf"][i]) if data["conf"][i] not in ("-1", -1, None) else 65.0
            conf = max(0.0, min(1.0, raw_conf / 100.0))
            x0 = offset_x + float(data["left"][i])
            y0 = offset_y + float(data["top"][i])
            x1 = x0 + float(data["width"][i])
            y1 = y0 + float(data["height"][i])
            raw_tokens.append(OcrToken(text=txt, confidence=conf, x0=x0, y0=y0, x1=x1, y1=y1))
        if raw_tokens:
            return (_merge_tesseract_word_tokens(raw_tokens), "tesseract", None)
    except Exception as exc:
        errors.append(f"tesseract: {exc}")

    warn = "; ".join(errors) if errors else "OCR motoru metin algilayamadi."
    return ([], "none", warn)


def _merge_tesseract_word_tokens(raw_tokens: Sequence[OcrToken]) -> list[OcrToken]:
    """Merge adjacent horizontal Tesseract word tokens into phrase/line tokens."""
    if len(raw_tokens) <= 1:
        return list(raw_tokens)
    ordered = sorted(raw_tokens, key=lambda t: (round(t.cy / 8.0), t.x0))
    lines: list[list[OcrToken]] = []
    for tok in ordered:
        h_tok = max(4.0, tok.y1 - tok.y0)
        placed = False
        for line in reversed(lines):
            ref = line[-1]
            h_ref = max(4.0, ref.y1 - ref.y0)
            h_max = max(h_tok, h_ref)
            if abs(tok.cy - ref.cy) <= 0.55 * h_max:
                gap = tok.x0 - ref.x1
                if -0.4 * h_max <= gap <= 1.6 * h_max:
                    line.append(tok)
                    placed = True
                    break
        if not placed:
            lines.append([tok])

    merged: list[OcrToken] = []
    for grp in lines:
        grp.sort(key=lambda t: t.x0)
        if len(grp) == 1:
            merged.append(grp[0])
            continue
        merged.append(
            OcrToken(
                text=" ".join(t.text for t in grp),
                confidence=sum(t.confidence for t in grp) / len(grp),
                x0=min(t.x0 for t in grp),
                y0=min(t.y0 for t in grp),
                x1=max(t.x1 for t in grp),
                y1=max(t.y1 for t in grp),
            )
        )
    return merged


def _dedupe_tokens(tokens: Sequence[OcrToken], tol_px: float = 18.0) -> list[OcrToken]:
    """Merge duplicate tokens detected across overlapping tiles."""
    kept: list[OcrToken] = []
    for tok in sorted(tokens, key=lambda t: (-t.confidence, t.y0, t.x0)):
        duplicate = False
        for prev in kept:
            if (
                prev.text == tok.text
                and abs(prev.cx - tok.cx) <= tol_px
                and abs(prev.cy - tok.cy) <= tol_px
            ):
                duplicate = True
                break
        if not duplicate:
            kept.append(tok)
    kept.sort(key=lambda t: (t.y0, t.x0))
    return kept


def tokens_to_lines(tokens: Sequence[OcrToken]) -> str:
    """Group positioned OCR tokens into horizontal text lines preserving same-line structure."""
    if not tokens:
        return ""
    ordered = sorted(tokens, key=lambda t: (t.cy, t.x0))
    lines: list[list[OcrToken]] = []
    line_ys: list[float] = []
    for tok in ordered:
        tok_h = max(abs(tok.y1 - tok.y0), 8.0)
        tol = max(12.0, 0.65 * tok_h)
        if lines and abs(tok.cy - line_ys[-1]) <= tol:
            lines[-1].append(tok)
            line_ys[-1] = sum(t.cy for t in lines[-1]) / len(lines[-1])
        else:
            lines.append([tok])
            line_ys.append(tok.cy)
    return "\n".join(
        " ".join(t.text for t in sorted(line, key=lambda item: item.x0)) for line in lines
    )


def _pil_lanczos() -> Any:
    from PIL import Image

    return Image.Resampling.LANCZOS


def _prepare_rgb_frame(frame: Image.Image) -> Image.Image:
    from PIL import Image, ImageOps

    rgb_img = ImageOps.exif_transpose(frame).convert("RGB")
    w, h = rgb_img.size
    if w * h > MAX_OCR_IMAGE_PIXELS and w > 0 and h > 0:
        scale = math.sqrt(MAX_OCR_IMAGE_PIXELS / float(w * h))
        rgb_img = rgb_img.resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.LANCZOS,
        )
    return ImageOps.autocontrast(rgb_img, cutoff=1)


def _map_ccw90_token(t: OcrToken, strip_w: int, offset_x: float) -> OcrToken:
    """Map an OcrToken from +90 deg CCW rotated strip back into band image coordinates."""
    sx0 = offset_x + (strip_w - t.y1)
    sx1 = offset_x + (strip_w - t.y0)
    sy0 = t.x0
    sy1 = t.x1
    return OcrToken(
        text=t.text,
        confidence=t.confidence,
        x0=min(sx0, sx1),
        y0=min(sy0, sy1),
        x1=max(sx0, sx1),
        y1=max(sy0, sy1),
    )


def ocr_profile_band_image(
    band_img: Image.Image, tmp_dir: Path | None = None
) -> tuple[list[OcrToken], str, str | None]:
    """Slice wide BOTAŞ profile band into overlapping 2D tiles and run 0°/+90° CCW OCR."""
    bw, bh = band_img.size
    if bw <= 0 or bh <= 0:
        return ([], "none", "Bos profil bandi gorseli.")

    def _run_with_dir(work_dir: Path) -> tuple[list[OcrToken], str, str | None]:
        tile_w = min(bw, 1600)
        tile_h = min(bh, 1500)
        step_x = 1350 if bw > tile_w else tile_w
        step_y = 1200 if bh > tile_h else tile_h
        tiles: list[tuple[int, int, int, int]] = []
        y0 = 0
        while y0 < bh:
            y1 = min(bh, y0 + tile_h)
            x0 = 0
            while x0 < bw:
                x1 = min(bw, x0 + tile_w)
                tiles.append((x0, y0, x1, y1))
                if x1 >= bw:
                    break
                x0 += step_x
            if y1 >= bh:
                break
            y0 += step_y

        def _shift_y(t: OcrToken, dy: float) -> OcrToken:
            return OcrToken(
                text=t.text,
                confidence=t.confidence,
                x0=t.x0,
                y0=t.y0 + dy,
                x1=t.x1,
                y1=t.y1 + dy,
            )

        target_cx, target_cy = bw * 0.45, bh * 0.45
        probe_idx = min(
            range(len(tiles)),
            key=lambda i: (
                abs(0.5 * (tiles[i][0] + tiles[i][2]) - target_cx)
                + abs(0.5 * (tiles[i][1] + tiles[i][3]) - target_cy)
            ),
        )
        px0, py0, px1, py1 = tiles[probe_idx]
        probe_crop = band_img.crop((px0, py0, px1, py1))
        toks_0, eng_0, warn_0 = _run_tokens_single_image(
            probe_crop, work_dir, offset_x=float(px0), offset_y=float(py0)
        )
        toks_90_raw, eng_90, warn_90 = _run_tokens_single_image(
            probe_crop.rotate(90, expand=True), work_dir
        )
        toks_90 = [
            _shift_y(_map_ccw90_token(t, px1 - px0, float(px0)), float(py0)) for t in toks_90_raw
        ]

        def _num_kp_score(tlist: Sequence[OcrToken]) -> int:
            score = 0
            for t in tlist:
                raw = t.text.strip()
                up = raw.upper()
                if "TO" in up or "TF" in up:
                    continue
                if parse_kp_to_m(raw) is not None or re.fullmatch(r"-?\d{1,4}[.,: ]\d{1,3}", raw):
                    score += 1
            return score

        score_0 = _num_kp_score(toks_0)
        score_90 = _num_kp_score(toks_90)
        use_ccw90 = score_90 > 0 and score_90 >= int(0.85 * score_0)
        all_tokens: list[OcrToken] = list(toks_90 if use_ccw90 else toks_0)
        engine_used = eng_90 if use_ccw90 else eng_0
        last_warn = warn_90 if use_ccw90 else warn_0

        for idx, (sx0, sy0, sx1, sy1) in enumerate(tiles):
            if idx == probe_idx:
                continue
            crop = band_img.crop((sx0, sy0, sx1, sy1))
            if use_ccw90:
                raw_t, eng, warn = _run_tokens_single_image(crop.rotate(90, expand=True), work_dir)
                toks = [
                    _shift_y(_map_ccw90_token(t, sx1 - sx0, float(sx0)), float(sy0)) for t in raw_t
                ]
            else:
                toks, eng, warn = _run_tokens_single_image(
                    crop, work_dir, offset_x=float(sx0), offset_y=float(sy0)
                )
            if toks:
                all_tokens.extend(toks)
            if eng != "none" and engine_used == "none":
                engine_used = eng
            elif warn and last_warn is None:
                last_warn = warn

        deduped = _dedupe_tokens(all_tokens, tol_px=max(18.0, bw * 0.002))
        return (deduped, engine_used, last_warn if not deduped else None)

    if tmp_dir is not None:
        return _run_with_dir(tmp_dir)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        return _run_with_dir(Path(td))


def _ocr_single_rgb_frame(
    rgb_img: Image.Image, tmp_dir: Path
) -> tuple[list[OcrToken], str, str | None]:
    w, h = rgb_img.size
    if w <= 2400 and h <= 2400:
        return _run_tokens_single_image(rgb_img, tmp_dir)

    tile_w, tile_h = 1600, 1400
    step_x, step_y = 1360, 1180
    all_tokens: list[OcrToken] = []
    engine_used = "none"
    last_warn: str | None = None

    for y0 in range(0, h, step_y):
        y1 = min(h, y0 + tile_h)
        for x0 in range(0, w, step_x):
            x1 = min(w, x0 + tile_w)
            crop = rgb_img.crop((x0, y0, x1, y1))
            toks, eng, warn = _run_tokens_single_image(
                crop, tmp_dir, offset_x=float(x0), offset_y=float(y0)
            )
            if toks:
                all_tokens.extend(toks)
            if eng != "none":
                engine_used = eng
            elif warn and last_warn is None:
                last_warn = warn
            if x1 >= w:
                break
        if y1 >= h:
            break

    band_y0 = int(h * 0.60)
    band_crop = rgb_img.crop((0, band_y0, w, h))
    if w > 3200:
        band_toks, eng_band, _ = ocr_profile_band_image(band_crop, tmp_dir)
        for t in band_toks:
            if parse_kp_to_m(t.text) is not None or parse_number(t.text) is not None:
                all_tokens.append(
                    OcrToken(
                        text=t.text,
                        confidence=t.confidence,
                        x0=t.x0,
                        y0=t.y0 + float(band_y0),
                        x1=t.x1,
                        y1=t.y1 + float(band_y0),
                    )
                )
        if eng_band != "none" and engine_used == "none":
            engine_used = eng_band
    else:
        rot = band_crop.rotate(-90, expand=True)
        rot_w, _rot_h = rot.size
        rot_toks, eng_rot, _ = _run_tokens_single_image(rot, tmp_dir)
        for t in rot_toks:
            orig_x0 = t.y0
            orig_x1 = t.y1
            orig_y0 = band_y0 + (rot_w - t.x1)
            orig_y1 = band_y0 + (rot_w - t.x0)
            if parse_kp_to_m(t.text) is not None or parse_number(t.text) is not None:
                all_tokens.append(
                    OcrToken(
                        text=t.text,
                        confidence=t.confidence,
                        x0=min(orig_x0, orig_x1),
                        y0=min(orig_y0, orig_y1),
                        x1=max(orig_x0, orig_x1),
                        y1=max(orig_y0, orig_y1),
                    )
                )
        if eng_rot != "none" and engine_used == "none":
            engine_used = eng_rot

    deduped = _dedupe_tokens(all_tokens)
    return (deduped, engine_used, last_warn if not deduped else None)


def ocr_pil_image(
    pil_img: Image.Image,
    tmp_dir: Path | None = None,
) -> tuple[list[OcrToken], str, str | None]:
    """Run local offline OCR on an already-decoded Pillow RGB image."""
    w, h = pil_img.size
    if w <= 0 or h <= 0:
        return ([], "none", "Bos gorsel.")

    def _run(work_dir: Path) -> tuple[list[OcrToken], str, str | None]:
        if w <= 2800 and h <= 2800:
            return _run_tokens_single_image(pil_img, work_dir)
        return _ocr_single_rgb_frame(pil_img, work_dir)

    if tmp_dir is not None:
        return _run(tmp_dir)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        return _run(Path(td))


def run_offline_ocr_tokens(image_bytes: bytes) -> tuple[list[OcrToken], str, str | None]:
    """Run tiled offline OCR returning positioned tokens from raw image bytes."""
    from PIL import Image, ImageSequence

    frames: list[Image.Image] = []
    try:
        with Image.open(io.BytesIO(image_bytes)) as raw_img:
            for idx, frame in enumerate(ImageSequence.Iterator(raw_img)):
                if idx >= MAX_TIFF_FRAMES:
                    break
                frames.append(_prepare_rgb_frame(frame))
    except Exception as exc:
        return ([], "none", f"Gorsel cozulemedi: {exc}")

    if not frames:
        return ([], "none", "Gorsel cercevesi okunamadi.")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_dir = Path(tmpdir)
        if len(frames) == 1:
            return _ocr_single_rgb_frame(frames[0], tmp_dir)

        combined_tokens: list[OcrToken] = []
        engine_used = "none"
        last_warn: str | None = None
        y_offset = 0.0
        for frame in frames:
            toks, eng, warn = _ocr_single_rgb_frame(frame, tmp_dir)
            if toks:
                for t in toks:
                    combined_tokens.append(
                        OcrToken(
                            text=t.text,
                            confidence=t.confidence,
                            x0=t.x0,
                            y0=t.y0 + y_offset,
                            x1=t.x1,
                            y1=t.y1 + y_offset,
                        )
                    )
            if eng != "none":
                engine_used = eng
            elif warn and last_warn is None:
                last_warn = warn
            y_offset += float(frame.size[1]) + 40.0
        return (combined_tokens, engine_used, last_warn if not combined_tokens else None)


def run_offline_ocr_on_image_bytes(image_bytes: bytes) -> str:
    """Run local offline OCR and return line-grouped recognized text."""
    tokens, _, _ = run_offline_ocr_tokens(image_bytes)
    return tokens_to_lines(tokens)


# ---------------------------------------------------------------------------
# Task 2: 4-way auto orientation (0° / 90° CCW / 180° / 270° CCW)
# ---------------------------------------------------------------------------


def _score_orientation(tokens: Sequence[OcrToken], width: int, height: int) -> float:
    if not tokens or width <= 0 or height <= 0:
        return 0.0
    score = 0.0
    top_hits = 0
    bottom_hits = 0
    for tok in tokens:
        txt = tok.text.strip()
        if len(txt) < 2:
            continue
        bw = max(1.0, tok.x1 - tok.x0)
        bh = max(1.0, tok.y1 - tok.y0)
        horiz = bw > bh * 1.05
        up = _ascii_upper(txt)
        score += 1.0 if horiz else 0.25
        if any(kw in up for kw in _DOMAIN_KEYWORDS):
            score += 3.5 if horiz else 0.5
        if KP_PATTERN.search(txt) or _WT_MM_RE.search(txt):
            score += 2.0 if horiz else 0.3
        if any(k in up for k in ("HMAX", "HMIN", "HS:", "HE:")):
            top_hits += 1 if tok.cy < 0.65 * height else -1
        if any(k in up for k in ("DWG BORU", "BOTAS", "SETYOL", "YATAY", "EGIK", "ARAZI", "ZEMIN")):
            bottom_hits += 1 if tok.cy > 0.55 * height else -1
    score += 4.0 * max(-2, min(4, top_hits + bottom_hits))
    return score


def _scale_tokens(tokens: Sequence[OcrToken], scale_x: float, scale_y: float) -> list[OcrToken]:
    if abs(scale_x - 1.0) < 1e-6 and abs(scale_y - 1.0) < 1e-6:
        return list(tokens)
    return [
        OcrToken(
            text=t.text,
            confidence=t.confidence,
            x0=t.x0 * scale_x,
            y0=t.y0 * scale_y,
            x1=t.x1 * scale_x,
            y1=t.y1 * scale_y,
        )
        for t in tokens
    ]


def auto_orient_scanned_page(
    pil_img: Image.Image,
    probe_max_side: int = 2700,
) -> tuple[Image.Image, int, list[OcrToken], str, str | None]:
    """Detect upright orientation (0, 90 CCW, 180, 270 CCW) of a scanned drawing or profile."""
    w, h = pil_img.size
    if w <= 0 or h <= 0:
        return (pil_img, 0, [], "none", "Bos gorsel.")

    def _run_probe(candidate: Image.Image) -> tuple[list[OcrToken], str, str | None, float]:
        from PIL import Image

        cw, ch = candidate.size
        max_dim = max(cw, ch)
        if max_dim > probe_max_side:
            s = probe_max_side / float(max_dim)
            scaled = candidate.resize(
                (max(1, int(cw * s)), max(1, int(ch * s))), Image.Resampling.BILINEAR
            )
            toks, eng, warn = ocr_pil_image(scaled)
            toks = _scale_tokens(toks, cw / float(scaled.size[0]), ch / float(scaled.size[1]))
        else:
            toks, eng, warn = ocr_pil_image(candidate)
        return (toks, eng, warn, _score_orientation(toks, cw, ch))

    candidates: list[int] = [90, 270, 0] if h > w else [0, 180, 90, 270]
    best_deg = candidates[0]
    best_img = pil_img if best_deg == 0 else pil_img.rotate(best_deg, expand=True)
    best_toks: list[OcrToken] = []
    best_eng = "none"
    best_warn: str | None = None
    best_score = -1e9

    for idx, deg in enumerate(candidates):
        cand_img = pil_img if deg == 0 else pil_img.rotate(deg, expand=True)
        toks, eng, warn, sc = _run_probe(cand_img)
        if sc > best_score:
            best_score = sc
            best_deg = deg
            best_img = cand_img
            best_toks = toks
            best_eng = eng
            best_warn = warn
        if deg == 0 and h <= w and sc >= 20.0:
            break
        if idx == 1 and h > w and best_score >= 28.0:
            break

    return (best_img, best_deg, best_toks, best_eng, best_warn)


# ---------------------------------------------------------------------------
# Task 3: RANSAC X->KP band alignment, EM priority & profile band OCR
# ---------------------------------------------------------------------------


def is_interdistance_or_depth_band(vals: Sequence[float]) -> bool:
    """Detect constant spacing (~20 m) or shallow trench depth bands so they are excluded from elevations."""
    if not vals:
        return True
    svals = sorted(vals)
    n = len(svals)
    median_v = svals[n // 2]
    p15 = svals[int(0.15 * (n - 1))]
    p85 = svals[int(0.85 * (n - 1))]
    spread = svals[-1] - svals[0]
    if median_v < 30.0 and spread <= 0.5:
        return True
    if n >= 6 and (p85 - p15) <= 0.6 and 0.0 <= svals[0] and median_v <= 105.0:
        return True
    if n >= 10 and p15 >= 19.2 and median_v <= 22.5 and p85 <= 24.0 and (p85 - p15) <= 2.5:
        return True
    near_20 = sum(1 for v in svals if 19.7 <= v <= 20.8)
    if n >= 10 and near_20 >= int(0.45 * n) and p85 <= 21.5:
        return True
    if n >= 10 and p15 >= 0.5 and median_v <= 3.5 and p85 <= 4.5 and (p85 - p15) <= 2.5:
        return True
    return False


def _parse_ocr_elevation(raw: str) -> float | None:
    """Parse an OCR numeric token into a plausible elevation, repairing ':'/';'/space decimal glitches."""
    if not raw:
        return None
    s = raw.strip().strip("/|\\").strip()
    if not s or len(s.replace(" ", "")) > 10:
        return None
    up = s.upper()
    if any(ch in s for ch in ("+", "%", "=")) or any(
        kw in up for kw in ("LM", "STP", "OHM", "PAFTA", "M-")
    ):
        return None
    if re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", s):
        return None
    m_sep = re.fullmatch(r"(-?\d{1,4})\s*[:; ]\s*(\d{1,3})", s)
    if m_sep:
        s = f"{m_sep.group(1)}.{m_sep.group(2)}"
    val = parse_number(s)
    if val is not None and -150.0 <= val <= 4200.0:
        return val
    return None


def _fit_monotonic_kp_line(
    items: Sequence[tuple[OcrToken, float]], tol_kp_m: float = 60.0
) -> tuple[list[tuple[OcrToken, float]], float, float] | None:
    """Fit linear X -> KP(m) consensus line (RANSAC-style) rejecting stray OCR/adjacent-sheet KP tokens."""
    if len(items) < 3:
        return None
    pts = sorted(items, key=lambda pair: pair[0].cx)
    n = len(pts)
    step = max(1, n // 45)
    sample_idx = list(range(0, n, step))
    if sample_idx[-1] != n - 1:
        sample_idx.append(n - 1)

    best_inliers: list[tuple[OcrToken, float]] = []
    best_model: tuple[float, float] | None = None
    for a_i, i in enumerate(sample_idx):
        xi, ki = pts[i][0].cx, pts[i][1]
        for j in sample_idx[a_i + 1 :]:
            xj, kj = pts[j][0].cx, pts[j][1]
            dx = xj - xi
            if dx <= 40.0:
                continue
            slope = (kj - ki) / dx
            if not (0.02 <= slope <= 15.0):
                continue
            intercept = ki - slope * xi
            cnt = sum(1 for tok, kp in pts if abs(kp - (slope * tok.cx + intercept)) <= tol_kp_m)
            if cnt > len(best_inliers):
                best_model = (slope, intercept)
                best_inliers = [
                    (tok, kp)
                    for tok, kp in pts
                    if abs(kp - (slope * tok.cx + intercept)) <= tol_kp_m
                ]

    if best_model is None or len(best_inliers) < 3:
        return None

    mx = sum(t.cx for t, _ in best_inliers) / len(best_inliers)
    mk = sum(kp for _, kp in best_inliers) / len(best_inliers)
    denom = sum((t.cx - mx) ** 2 for t, _ in best_inliers)
    if denom > 1e-6:
        slope = sum((t.cx - mx) * (kp - mk) for t, kp in best_inliers) / denom
        intercept = mk - slope * mx
    else:
        slope, intercept = best_model
    if not (0.02 <= slope <= 15.0):
        slope, intercept = best_model

    final_raw = [(tok, kp) for tok, kp in pts if abs(kp - (slope * tok.cx + intercept)) <= tol_kp_m]
    if len(final_raw) < 3:
        return None

    dedup: list[tuple[OcrToken, float]] = []
    for tok, kp in final_raw:
        err = abs(kp - (slope * tok.cx + intercept))
        if not dedup or abs(tok.cx - dedup[-1][0].cx) > 12.0:
            dedup.append((tok, kp))
        else:
            prev_tok, prev_kp = dedup[-1]
            if err < abs(prev_kp - (slope * prev_tok.cx + intercept)):
                dedup[-1] = (tok, kp)
    return (dedup, slope, intercept) if len(dedup) >= 3 else None


def extract_profile_from_tokens(
    tokens: Sequence[OcrToken],
    filename: str,
) -> tuple[list[ProfilePoint], float]:
    """Reconstruct horizontal Y-bands & X-aligned KP->Elevation points (EM preferred, RANSAC filtered)."""
    if not tokens:
        return ([], 0.0)

    kp_tokens: list[tuple[OcrToken, float]] = []
    for tok in tokens:
        if "TO" in tok.text.upper() or "TF" in tok.text.upper():
            continue
        kp = parse_kp_to_m(tok.text)
        if kp is not None:
            kp_tokens.append((tok, kp))

    ref_toks = [t for t, _ in kp_tokens] if kp_tokens else list(tokens)
    stroke_hs = sorted(
        (
            min(t.y1 - t.y0, t.x1 - t.x0)
            if (t.y1 - t.y0) > 1.8 * max(1.0, t.x1 - t.x0)
            else (t.y1 - t.y0)
        )
        for t in ref_toks
        if t.y1 > t.y0 and t.x1 > t.x0
    )
    med_h = stroke_hs[len(stroke_hs) // 2] if stroke_hs else 14.0
    tol_y = max(20.0, min(65.0, med_h * 1.8))

    def _cluster_y(items: Sequence[tuple[OcrToken, float]]) -> list[list[tuple[OcrToken, float]]]:
        rows: list[list[tuple[OcrToken, float]]] = []
        for it in sorted(items, key=lambda pair: pair[0].cy):
            placed = False
            for r in rows:
                if abs(it[0].cy - r[0][0].cy) <= tol_y:
                    r.append(it)
                    placed = True
                    break
            if not placed:
                rows.append([it])
        return rows

    def _score_kp_candidate(
        inliers: Sequence[tuple[OcrToken, float]], prefer_count: bool = True
    ) -> tuple[int, float, float]:
        row_y = sum(t.cy for t, _ in inliers) / len(inliers)
        row_min_x = inliers[0][0].cx
        left_lbl = " ".join(
            tok.text.upper()
            for tok in tokens
            if tok.cx < row_min_x + 250.0 and abs(tok.cy - row_y) <= 2.5 * tol_y
        )
        has_egik = (
            any(k in left_lbl for k in ("EĞİK", "EGIK", "EÐIK", "SLOPE", "BORU BOYU"))
            and "ARA" not in left_lbl
        )
        has_yatay = ("YATAY" in left_lbl or "TOPLAM" in left_lbl) and not has_egik
        score = 1000 if has_egik else (-200 if has_yatay else 0)
        if prefer_count:
            return (score, float(len(inliers)), -inliers[0][1])
        return (score, -inliers[0][1], float(len(inliers)))

    best_kp_row: list[tuple[OcrToken, float]] = []
    kp_slope = 0.0
    kp_intercept = 0.0
    best_rank: tuple[int, float, float] | None = None

    if len(kp_tokens) >= 3:
        for row in _cluster_y(kp_tokens):
            if len(row) < 3:
                continue
            fit = _fit_monotonic_kp_line(row, tol_kp_m=60.0)
            if fit is None:
                continue
            inliers, s_k, i_k = fit
            rank = _score_kp_candidate(inliers, prefer_count=True)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_kp_row = inliers
                kp_slope, kp_intercept = s_k, i_k

    if len(best_kp_row) < 5:
        plain_candidates: list[tuple[OcrToken, float]] = []
        for tok in tokens:
            if "+" in tok.text or "%" in tok.text or "=" in tok.text:
                continue
            if re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", tok.text):
                continue
            v = parse_number(tok.text)
            if v is not None and 0.0 <= v <= 200_000.0:
                plain_candidates.append((tok, v))
        plain_best: list[tuple[OcrToken, float]] = []
        plain_rank: tuple[int, float, float] | None = None
        plain_slope, plain_intercept = 0.0, 0.0
        for row in _cluster_y(plain_candidates):
            if len(row) < 8:
                continue
            vals = [v for _, v in row]
            if is_interdistance_or_depth_band(vals):
                continue
            fit = _fit_monotonic_kp_line(row, tol_kp_m=60.0)
            if fit is None:
                continue
            inliers, s_k, i_k = fit
            if (
                len(inliers) >= max(8, int(len(row) * 0.55))
                and (inliers[-1][1] - inliers[0][1]) >= 500.0
            ):
                rank = _score_kp_candidate(inliers, prefer_count=False)
                if plain_rank is None or rank > plain_rank:
                    plain_rank = rank
                    plain_best = inliers
                    plain_slope, plain_intercept = s_k, i_k
        if len(plain_best) > len(best_kp_row):
            best_kp_row = plain_best
            kp_slope, kp_intercept = plain_slope, plain_intercept

    if len(best_kp_row) < 3:
        return ([], 0.0)

    x_min_kp = best_kp_row[0][0].cx
    x_max_kp = best_kp_row[-1][0].cx
    dxs = sorted(
        best_kp_row[i + 1][0].cx - best_kp_row[i][0].cx
        for i in range(len(best_kp_row) - 1)
        if best_kp_row[i + 1][0].cx > best_kp_row[i][0].cx + 2.0
    )
    median_dx = dxs[len(dxs) // 2] if dxs else 45.0
    col_dx = (20.0 / kp_slope) if kp_slope > 0.0 else median_dx
    tol_x = max(14.0, min(65.0, min(median_dx, col_dx) * 0.48))
    pad_x = max(2.0 * median_dx, 800.0)
    kp_band_y = sum(t.cy for t, _ in best_kp_row) / len(best_kp_row)
    max_y_dist = max(1400.0, 35.0 * tol_y)

    kp_tok_ids = {id(t) for t, _ in best_kp_row}
    num_tokens: list[tuple[OcrToken, float]] = []
    for tok in tokens:
        if id(tok) in kp_tok_ids:
            continue
        if tok.cx < x_min_kp - pad_x - tol_x or tok.cx > x_max_kp + pad_x + tol_x:
            continue
        dy = abs(tok.cy - kp_band_y)
        if dy <= tol_y * 0.7 or dy > max_y_dist:
            continue
        val = _parse_ocr_elevation(tok.text)
        if val is not None:
            num_tokens.append((tok, val))

    if not num_tokens:
        return ([], 0.0)

    elev_rows = _cluster_y(num_tokens)
    min_matches = max(3, int(len(best_kp_row) * 0.25))
    elev_bands: list[tuple[float, float, int, list[tuple[float, float, float]]]] = []
    for row in elev_rows:
        if len(row) < min_matches:
            continue
        vals = [val for _, val in row]
        if is_interdistance_or_depth_band(vals):
            continue
        lin_fit = _fit_monotonic_kp_line(row, tol_kp_m=60.0)
        if (
            lin_fit is not None
            and len(lin_fit[0]) >= max(6, int(len(row) * 0.6))
            and (lin_fit[0][-1][1] - lin_fit[0][0][1]) >= 500.0
        ):
            continue
        col_pts = [(tok.cx, val, tok.confidence) for tok, val in row]
        matched = sum(
            1
            for kp_tok, _ in best_kp_row
            if any(abs(cx - kp_tok.cx) <= tol_x for cx, _, _ in col_pts)
        )
        if matched >= min_matches:
            row_y = sum(t.cy for t, _ in row) / len(row)
            med_v = sorted(vals)[len(vals) // 2]
            elev_bands.append((row_y, med_v, matched, col_pts))

    if not elev_bands:
        return ([], 0.0)

    has_elevated = any(med > 40.0 for _, med, _, _ in elev_bands)
    if has_elevated:
        elev_bands = [
            b
            for b in elev_bands
            if not (min(v for _, v, _ in b[3]) >= 0.0 and max(v for _, v, _ in b[3]) <= 35.0)
        ]
    if not elev_bands:
        return ([], 0.0)

    ground_pts: list[tuple[float, float, float]] = []
    pipe_pts: list[tuple[float, float, float]] = []
    if len(elev_bands) >= 2:
        elev_bands.sort(key=lambda b: b[1])
        best_pair: (
            tuple[
                tuple[int, float],
                list[tuple[float, float, float]],
                list[tuple[float, float, float]],
            ]
            | None
        ) = None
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

    def _match_pt(
        pts_list: Sequence[tuple[float, float, float]], target_x: float
    ) -> tuple[float, float] | None:
        if not pts_list:
            return None
        best = min(pts_list, key=lambda item: abs(item[0] - target_x))
        return (best[1], best[2]) if abs(best[0] - target_x) <= tol_x else None

    points: list[ProfilePoint] = []
    confs: list[float] = []
    matched_g_indices: set[int] = set()
    for kp_tok, kp_val in best_kp_row:
        g_hit = None
        if ground_pts:
            best_idx = min(
                range(len(ground_pts)), key=lambda idx: abs(ground_pts[idx][0] - kp_tok.cx)
            )
            if abs(ground_pts[best_idx][0] - kp_tok.cx) <= tol_x:
                matched_g_indices.add(best_idx)
                g_hit = (ground_pts[best_idx][1], ground_pts[best_idx][2])
        p_hit = _match_pt(pipe_pts, kp_tok.cx)
        if g_hit is None and p_hit is None:
            continue
        assert g_hit is not None or p_hit is not None
        g_elev = g_hit[0] if g_hit is not None else p_hit[0]  # type: ignore[index]
        e_conf = g_hit[1] if g_hit is not None else p_hit[1]  # type: ignore[index]
        if p_hit is not None and g_hit is not None:
            p_elev: float | None = p_hit[0] if abs(p_hit[0] - g_elev) <= 15.0 else None
        elif p_hit is not None:
            p_elev = p_hit[0]
        else:
            p_elev = None
        c_here = min(1.0, max(0.3, 0.5 * (kp_tok.confidence + e_conf)))
        confs.append(c_here)
        points.append(
            ProfilePoint(
                kp_m=round(kp_val, 2),
                ground_elev_m=round(g_elev, 3),
                pipe_elev_m=round(p_elev, 3) if p_elev is not None else None,
                source_file=filename,
                confidence=round(c_here, 3),
            )
        )

    if kp_slope > 0.0 and ground_pts:
        x_lo = x_min_kp - pad_x
        x_hi = x_max_kp + pad_x
        for idx, (gx, g_elev, g_conf) in enumerate(ground_pts):
            if idx in matched_g_indices or gx < x_lo or gx > x_hi:
                continue
            est_kp = kp_slope * gx + kp_intercept
            if est_kp < -5.0:
                continue
            est_kp = max(0.0, est_kp)
            p_hit = _match_pt(pipe_pts, gx)
            p_elev = p_hit[0] if (p_hit is not None and abs(p_hit[0] - g_elev) <= 15.0) else None
            c_here = min(0.9, max(0.3, g_conf * 0.9))
            confs.append(c_here)
            points.append(
                ProfilePoint(
                    kp_m=round(est_kp, 2),
                    ground_elev_m=round(g_elev, 3),
                    pipe_elev_m=round(p_elev, 3) if p_elev is not None else None,
                    source_file=filename,
                    confidence=round(c_here, 3),
                )
            )

    points.sort(key=lambda p: (p.kp_m, -p.confidence))
    dedup_pts: list[ProfilePoint] = []
    for pt in points:
        if not dedup_pts or abs(pt.kp_m - dedup_pts[-1].kp_m) > 2.0:
            dedup_pts.append(pt)
        elif dedup_pts[-1].pipe_elev_m is None and pt.pipe_elev_m is not None:
            dedup_pts[-1] = pt

    avg_conf = sum(confs) / len(confs) if confs else 0.0
    return (dedup_pts, round(avg_conf, 3))


def sanitize_profile_points(
    points: Sequence[ProfilePoint], filename: str
) -> tuple[list[ProfilePoint], list[str]]:
    """Remove gross OCR KP and elevation outliers while preserving legitimate terrain relief."""
    if not points:
        return ([], [])
    pts = sorted(points, key=lambda p: p.kp_m)
    warnings: list[str] = []
    dropped_kp = 0
    dropped_elev = 0

    if len(pts) >= 6 and (pts[-1].kp_m - pts[0].kp_m) > 30_000.0:
        kps = [p.kp_m for p in pts]
        best_range: tuple[int, float, float] = (0, kps[0], kps[-1])
        j = 0
        for i in range(len(kps)):
            while j < len(kps) and kps[j] - kps[i] <= 25_000.0:
                j += 1
            cnt = j - i
            if cnt > best_range[0]:
                best_range = (cnt, kps[i] - 500.0, kps[j - 1] + 500.0)
        if best_range[0] >= max(5, int(len(pts) * 0.55)):
            filtered = [p for p in pts if best_range[1] <= p.kp_m <= best_range[2]]
            dropped_kp = len(pts) - len(filtered)
            pts = filtered

    if len(pts) >= 6:
        elevs = sorted(p.ground_elev_m for p in pts)
        n = len(elevs)
        med_e = elevs[n // 2]
        q1_e = elevs[n // 4]
        q3_e = elevs[(3 * n) // 4]
        iqr_e = max(1.0, q3_e - q1_e)
        max_dev = max(250.0, 4.0 * iqr_e)
        elev_filtered: list[ProfilePoint] = []
        for p in pts:
            if abs(p.ground_elev_m) < 1e-6 and med_e > 20.0:
                dropped_elev += 1
                continue
            if abs(p.ground_elev_m - med_e) > max_dev:
                dropped_elev += 1
                continue
            elev_filtered.append(p)
        if len(elev_filtered) >= 3:
            pts = elev_filtered

    if len(pts) >= 5:
        keep_mask = [True] * len(pts)
        for i in range(1, len(pts) - 1):
            dx1 = pts[i].kp_m - pts[i - 1].kp_m
            dx2 = pts[i + 1].kp_m - pts[i].kp_m
            if dx1 > 15.0 and dx2 > 15.0:
                s1 = (pts[i].ground_elev_m - pts[i - 1].ground_elev_m) / dx1
                s2 = (pts[i + 1].ground_elev_m - pts[i].ground_elev_m) / dx2
                if abs(s1) > 1.5 and abs(s2) > 1.5 and (s1 * s2) < 0.0:
                    keep_mask[i] = False
                    dropped_elev += 1
        pts = [p for p, keep in zip(pts, keep_mask) if keep]

    for p in pts:
        if p.pipe_elev_m is not None and abs(p.pipe_elev_m - p.ground_elev_m) > 50.0:
            p.pipe_elev_m = None

    if dropped_kp or dropped_elev:
        warnings.append(
            f"{filename}: Aykiri deger filtresi {dropped_kp} hatali KP ve {dropped_elev} hatali kot noktasini temizledi."
        )
    return (pts, warnings)


def _extract_meta_from_text_dump(
    text_dump: str,
) -> tuple[float | None, float | None, str | None, float | None, int | None]:
    od_mm = extract_od_mm_from_text(text_dump)
    smys_mpa = parse_number(m.group(1)) if (m := SMYS_PATTERN.search(text_dump)) else None
    grade = m.group(1).upper() if (m := GRADE_PATTERN.search(text_dump)) else None
    if smys_mpa is None and grade is not None:
        smys_mpa = infer_smys_from_grade(grade)
    design_p = parse_number(m.group(1)) if (m := DESIGN_P_PATTERN.search(text_dump)) else None
    loc_cls: int | None = None
    if m_cls := CLASS_PATTERN.search(text_dump):
        c1 = int(m_cls.group(1))
        c2 = int(m_cls.group(2)) if m_cls.group(2) else c1
        loc_cls = max(c1, c2)
    return (od_mm, smys_mpa, grade, design_p, loc_cls)


def parse_scanned_profile_band_image(
    pil_img: Image.Image,
    filename: str,
    page_idx: int = 0,
    orientation_deg: int = 0,
) -> ScannedProfileResult:
    """Extract KP->Elevation profile points from a wide raster plan-profile sheet via 2D tiled band OCR."""
    bw, bh = pil_img.size
    band_y0 = int(bh * 0.58)
    band_crop = pil_img.crop((int(bw * 0.02), band_y0, int(bw * 0.96), int(bh * 0.96)))
    band_tokens, engine_used, warn = ocr_profile_band_image(band_crop)
    raw_pts, avg_conf = extract_profile_from_tokens(band_tokens, filename)
    clean_pts, san_warns = sanitize_profile_points(raw_pts, filename)
    text_dump = tokens_to_lines(band_tokens)
    od_mm, smys_mpa, grade, design_p, loc_cls = _extract_meta_from_text_dump(text_dump)

    warnings: list[str] = list(san_warns)
    if warn and not clean_pts:
        warnings.append(f"{filename} (Sayfa {page_idx + 1}): {warn}")

    return ScannedProfileResult(
        filename=filename,
        parser_mode="ocr_profile_band",
        points=clean_pts,
        start_kp_m=clean_pts[0].kp_m if clean_pts else None,
        end_kp_m=clean_pts[-1].kp_m if clean_pts else None,
        od_mm=od_mm,
        smys_mpa=smys_mpa,
        material_grade=grade,
        design_pressure_bar=design_p,
        default_location_class=loc_cls,
        orientation_deg=orientation_deg,
        engine=engine_used,
        confidence=avg_conf,
        text_dump=text_dump,
        warnings=warnings,
    )


def _emit_progress(progress_callback: Callable[..., None] | None, **kwargs: Any) -> None:
    if progress_callback is None:
        return
    try:
        progress_callback(**kwargs)
    except Exception:
        pass


def _count_pdf_pages_capped(pdf_path: Path, max_pages: int) -> int:
    """Return min(actual_page_count, max_pages) without rendering any page."""
    try:
        import fitz

        with fitz.open(str(pdf_path)) as doc:
            return min(len(doc), max_pages)
    except Exception:
        pass
    try:
        import importlib

        pdfium = importlib.import_module("pypdfium2")
        pdf_doc = pdfium.PdfDocument(str(pdf_path))
        try:
            return min(len(pdf_doc), max_pages)
        finally:
            pdf_doc.close()
    except Exception:
        pass
    try:
        from hidrostatik_test.services import report_ocr as _report_ocr

        cnt = int(_report_ocr._safe_pdf_page_count(pdf_path) or 0)
        if cnt > 0:
            return min(cnt, max_pages)
    except Exception:
        pass
    return 0


def _compute_render_dpi(
    width_pt: float,
    height_pt: float,
    *,
    requested_dpi: int,
    dynamic_preflight: bool,
    max_pixels: int,
    min_dpi: int = 90,
) -> int:
    """Compute bounded render DPI (HydroSection preflight: 160 portrait / 120 landscape <= 24M px)."""
    if dynamic_preflight:
        base_dpi = 160 if height_pt > width_pt else 120
    else:
        base_dpi = requested_dpi
    est_px = max(1.0, (width_pt * base_dpi / 72.0) * (height_pt * base_dpi / 72.0))
    if est_px <= float(max_pixels):
        return base_dpi
    return max(min_dpi, int(base_dpi * math.sqrt(float(max_pixels) / est_px)))


def _iter_pdf_page_images(
    pdf_path: Path,
    *,
    dpi: int = 160,
    max_pages: int = 25,
    band_crop: tuple[float, float, float, float] | None = None,
    dynamic_preflight: bool = False,
    max_pixels: int = 24_000_000,
) -> Iterator[tuple[int, Image.Image]]:
    """Render PDF pages to RGB Pillow images via PyMuPDF (fitz), pypdfium2, or OS native fallback."""
    from PIL import Image, ImageOps

    try:
        import fitz
    except Exception:
        fitz = None

    if fitz is not None:
        with _NATIVE_PDF_LOCK, fitz.open(str(pdf_path)) as doc:
            page_total = min(len(doc), max_pages)
            rendered_pngs: list[tuple[int, bytes]] = []
            for pno in range(page_total):
                page = doc[pno]
                rect = page.rect
                if band_crop is not None:
                    rx0, ry0, rx1, ry1 = band_crop
                    clip = fitz.Rect(
                        rect.x0 + rect.width * rx0,
                        rect.y0 + rect.height * ry0,
                        rect.x0 + rect.width * rx1,
                        rect.y0 + rect.height * ry1,
                    )
                    eff_dpi = _compute_render_dpi(
                        clip.width,
                        clip.height,
                        requested_dpi=dpi,
                        dynamic_preflight=False,
                        max_pixels=max(max_pixels, 45_000_000),
                        min_dpi=160,
                    )
                    pix = page.get_pixmap(dpi=eff_dpi, clip=clip, alpha=False)
                else:
                    eff_dpi = _compute_render_dpi(
                        rect.width,
                        rect.height,
                        requested_dpi=dpi,
                        dynamic_preflight=dynamic_preflight,
                        max_pixels=max_pixels,
                        min_dpi=90,
                    )
                    pix = page.get_pixmap(dpi=eff_dpi, alpha=False)
                rendered_pngs.append((pno, pix.tobytes("png")))
        for pno, png_bytes in rendered_pngs:
            with Image.open(io.BytesIO(png_bytes)) as raw_im:
                if band_crop is not None:
                    yield pno, ImageOps.autocontrast(raw_im.convert("RGB"), cutoff=1)
                else:
                    yield pno, _prepare_rgb_frame(raw_im)
        return

    pdfium: Any = None
    try:
        import importlib

        pdfium = importlib.import_module("pypdfium2")
    except Exception:
        pdfium = None

    if pdfium is not None:
        rendered_pil_pages: list[tuple[int, Image.Image]] = []
        with _NATIVE_PDF_LOCK:
            try:
                pdf_doc = pdfium.PdfDocument(str(pdf_path))
            except Exception:
                pdf_doc = None
            if pdf_doc is not None:
                try:
                    for pno in range(min(len(pdf_doc), max_pages)):
                        page = pdf_doc[pno]
                        try:
                            pw, ph = page.get_size()
                            # Always cap DPI against full page dimensions (pypdfium2 renders uncropped page)
                            eff_dpi = _compute_render_dpi(
                                pw,
                                ph,
                                requested_dpi=dpi,
                                dynamic_preflight=dynamic_preflight and band_crop is None,
                                max_pixels=(
                                    max(max_pixels, 45_000_000)
                                    if band_crop is not None
                                    else max_pixels
                                ),
                                min_dpi=120 if band_crop is not None else 90,
                            )
                            bitmap = page.render(scale=eff_dpi / 72.0)
                            try:
                                pdfium_pil = bitmap.to_pil().copy()
                            finally:
                                bitmap.close()
                        finally:
                            page.close()
                        if band_crop is not None:
                            rx0, ry0, rx1, ry1 = band_crop
                            bw, bh = pdfium_pil.size
                            cropped = pdfium_pil.crop(
                                (
                                    max(0, int(bw * rx0)),
                                    max(0, int(bh * ry0)),
                                    min(bw, int(bw * rx1)),
                                    min(bh, int(bh * ry1)),
                                )
                            )
                            rendered_pil_pages.append(
                                (pno, ImageOps.autocontrast(cropped.convert("RGB"), cutoff=1))
                            )
                        else:
                            rendered_pil_pages.append((pno, _prepare_rgb_frame(pdfium_pil)))
                finally:
                    pdf_doc.close()
        if rendered_pil_pages:
            yield from rendered_pil_pages
            return

    # Fallback: use report_ocr's native OS PDF renderers (macOS Quartz / Windows WinRT PDF)
    from hidrostatik_test.services import report_ocr as _report_ocr

    fallback_dpi = 160 if dynamic_preflight else dpi
    for pno, pil_raw in enumerate(
        _report_ocr._iter_rendered_pdf_pages(
            pdf_path, start_page=0, max_pages=max_pages, dpi=fallback_dpi
        )
    ):
        if band_crop is not None:
            rx0, ry0, rx1, ry1 = band_crop
            bw, bh = pil_raw.size
            cropped = pil_raw.crop(
                (
                    max(0, int(bw * rx0)),
                    max(0, int(bh * ry0)),
                    min(bw, int(bw * rx1)),
                    min(bh, int(bh * ry1)),
                )
            )
            yield pno, ImageOps.autocontrast(cropped.convert("RGB"), cutoff=1)
        else:
            # Cap oversized fallback frames to stay <= 2700px max side in preflight mode
            if dynamic_preflight and max(pil_raw.size) > 2700:
                fw, fh = pil_raw.size
                ratio = 2700.0 / float(max(fw, fh))
                pil_raw = pil_raw.resize(
                    (max(1, int(round(fw * ratio))), max(1, int(round(fh * ratio)))),
                    _pil_lanczos(),
                )
            yield pno, _prepare_rgb_frame(pil_raw)


def parse_scanned_profile_band_pdf(
    pdf_path: Path | str,
    *,
    max_pages: int = 10,
    progress_callback: Callable[..., None] | None = None,
    deadline_monotonic: float | None = None,
) -> ScannedProfileResult:
    """Render profile band (3%..92% W, 60%..94% H) at 160-220 DPI and extract RANSAC KP->Elev."""
    path = Path(pdf_path)
    all_pts: list[ProfilePoint] = []
    all_warns: list[str] = []
    text_chunks: list[str] = []
    engine_used = "none"
    total_pages = _count_pdf_pages_capped(path, max_pages)
    if total_pages > 0:
        _emit_progress(
            progress_callback,
            stage="ocr_extract",
            pages_done=0,
            pages_total=total_pages,
            detail=f"Profil bandı OCR: Sayfa 1 / {total_pages}",
        )

    for pno, band_img in _iter_pdf_page_images(
        path, dpi=220, max_pages=max_pages, band_crop=(0.03, 0.60, 0.92, 0.94)
    ):
        if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
            all_warns.append(
                f"Profil bandı OCR zaman bütçesi dolduğu için {pno} sayfada durduruldu."
            )
            break
        if total_pages > 0:
            _emit_progress(
                progress_callback,
                stage="ocr_extract",
                pages_done=pno,
                pages_total=total_pages,
                detail=f"Profil bandı OCR: Sayfa {pno + 1} / {total_pages}",
            )
        band_tokens, eng, warn = ocr_profile_band_image(band_img)
        if eng != "none":
            engine_used = eng
        if total_pages > 0:
            _emit_progress(
                progress_callback,
                stage="ocr_extract",
                pages_done=pno + 1,
                pages_total=total_pages,
                engine=engine_used if engine_used != "none" else None,
                detail=f"Profil bandı OCR: Sayfa {pno + 1} / {total_pages} tamamlandı",
            )
        if not band_tokens:
            if warn:
                all_warns.append(f"{path.name} (Sayfa {pno + 1}): {warn}")
            continue
        text_chunks.append(tokens_to_lines(band_tokens))
        raw_pts, _ = extract_profile_from_tokens(band_tokens, path.name)
        clean_pts, san_warns = sanitize_profile_points(raw_pts, path.name)
        all_pts.extend(clean_pts)
        all_warns.extend(san_warns)

    all_pts.sort(key=lambda p: p.kp_m)
    text_dump = "\n".join(text_chunks)
    od_mm, smys_mpa, grade, design_p, loc_cls = _extract_meta_from_text_dump(text_dump)
    avg_conf = round(sum(p.confidence for p in all_pts) / len(all_pts), 3) if all_pts else 0.0

    return ScannedProfileResult(
        filename=path.name,
        parser_mode="ocr_profile_band",
        points=all_pts,
        start_kp_m=all_pts[0].kp_m if all_pts else None,
        end_kp_m=all_pts[-1].kp_m if all_pts else None,
        od_mm=od_mm,
        smys_mpa=smys_mpa,
        material_grade=grade,
        design_pressure_bar=design_p,
        default_location_class=loc_cls,
        engine=engine_used,
        confidence=avg_conf,
        text_dump=text_dump,
        warnings=all_warns,
    )


# ---------------------------------------------------------------------------
# Task 4: Graphical Hydrotest Section Profile OCR & Curve Digitization
# ---------------------------------------------------------------------------


def is_hydrotest_section_profile(tokens: Sequence[OcrToken]) -> bool:
    """Return True when OCR tokens match a graphical Hydrostatic Test Activity Section Profile."""
    if not tokens:
        return False
    joined = _normalize_ocr_profile_text("\n".join(t.text for t in tokens))
    up = _ascii_upper(joined)
    has_banner = bool(
        re.search(r"HIDROSTATIK\s+TEST\s+(?:AKTIVITESI\s+)?PROFILI", up)
        or (re.search(r"\bSECTION\s*[-:#]?\s*\d+\b", up) and "DWG BORU" in up)
    )
    callout_hits = len(_CALLOUT_ELEV_RE.findall(joined))
    has_em = bool(_EM_KP_RE.search(joined))
    has_ym = bool(_YM_KP_RE.search(joined))
    has_summary_table = bool(
        "UZUNLUK" in up
        and sum(
            1
            for kw in ("H S", "HS", "H MAX", "HMAX", "H MIN", "HMIN", "H E", "HE")
            if re.search(rf"\b{kw.replace(' ', r'\s*')}\b", up)
        )
        >= 2
    )
    kp_axis_hits = len(KP_PATTERN.findall(joined))
    signals = int(has_banner) + int(callout_hits >= 1) + int(has_em and has_ym)
    return signals >= 2 or bool(
        has_banner and (callout_hits >= 1 or has_summary_table or kp_axis_hits >= 3)
    )


def _parse_elev_value(raw_num: str) -> float | None:
    cleaned = re.sub(r"\s+", "", raw_num.strip())
    val = parse_number(cleaned)
    if val is not None and -200.0 <= val <= 5000.0:
        return round(val, 3)
    return None


def _extract_title_em_range(
    tokens: Sequence[OcrToken], w: int, h: int
) -> tuple[float | None, float | None, str | None]:
    start_em: float | None = None
    end_em: float | None = None
    sec_name: str | None = None

    for t in tokens:
        txt = _normalize_ocr_profile_text(t.text)
        if not sec_name and (sec_num := _extract_section_number(txt)):
            sec_name = f"BÖLÜM {sec_num}"
        if t.cy >= 0.78 * h and (m_rng := _TITLE_EM_RANGE_RE.search(txt)):
            k0 = parse_kp_to_m(m_rng.group(1))
            k1 = parse_kp_to_m(m_rng.group(2))
            if k0 is not None and k1 is not None and k1 > k0:
                start_em, end_em = k0, k1

    if start_em is None or end_em is None:
        left_kps: list[float] = []
        right_kps: list[float] = []
        for t in tokens:
            if not (0.72 * h <= t.cy <= 0.83 * h):
                continue
            kp = _clean_kp_token(t.text)
            if kp is None:
                continue
            if t.cx < 0.35 * w:
                left_kps.append(kp)
            elif t.cx > 0.65 * w:
                right_kps.append(kp)
        if start_em is None and left_kps:
            start_em = left_kps[0]
        if end_em is None and right_kps:
            end_em = right_kps[0]

    return (start_em, end_em, sec_name)


def _token_cleanliness(tok: OcrToken) -> float:
    txt = tok.text.strip()
    bonus = 0.0
    m_el = _CALLOUT_ELEV_RE.search(txt)
    if m_el:
        bonus += 1.0
        raw_num = m_el.group(2).strip()
        val = _parse_elev_value(raw_num)
        if val is not None and val >= 50.0:
            bonus += 0.6
        if "," in raw_num or len(raw_num) >= 6:
            bonus += 0.4
        bonus += min(0.3, 0.02 * len(txt))
    elif _EM_KP_RE.search(txt) or _YM_KP_RE.search(txt):
        bonus += 1.0
    if KP_PATTERN.search(txt):
        bonus += 0.5
    if "/" in txt and "+" not in txt and not m_el:
        bonus -= 0.5
    return tok.confidence + bonus


def _group_callout_blocks(tokens: Sequence[OcrToken], w: int, h: int) -> list[_CalloutBlock]:
    """Cluster callout lines (Hs/Hmax/Hmin/He, EM:, YM:, crossing name) above the WT bar."""
    cands = [t for t in tokens if 0.04 * h <= t.cy <= 0.71 * h]
    kept: list[OcrToken] = []
    for t in sorted(cands, key=lambda x: (-_token_cleanliness(x), x.y0, x.x0)):
        if any(abs(p.cx - t.cx) <= 0.025 * w and abs(p.cy - t.cy) <= 0.012 * h for p in kept):
            continue
        kept.append(t)

    clusters: list[list[OcrToken]] = []
    for tok in sorted(kept, key=lambda t: (t.cy, t.cx)):
        txt = _normalize_ocr_profile_text(tok.text)
        if _STAMP_NOISE_RE.search(txt):
            continue
        is_elev = bool(_CALLOUT_ELEV_RE.search(txt))
        is_em = bool(_EM_KP_RE.search(txt))
        is_ym = bool(_YM_KP_RE.search(txt))
        is_feat = bool(classify_feature_text(txt))
        if not (is_elev or is_em or is_ym or is_feat):
            continue

        matched_cluster: list[OcrToken] | None = None
        best_dist = 1e9
        for cl in clusters:
            cl_cx = sum(item.cx for item in cl) / len(cl)
            cl_max_y = max(item.cy for item in cl)
            dx = abs(tok.cx - cl_cx)
            dy = abs(tok.cy - cl_max_y)
            if dx <= 0.045 * w and dy <= 0.042 * h and (dx + dy) < best_dist:
                best_dist = dx + dy
                matched_cluster = cl
        if matched_cluster is not None:
            matched_cluster.append(tok)
        else:
            clusters.append([tok])

    blocks: list[_CalloutBlock] = []
    for cl in clusters:
        blk = _CalloutBlock(
            cx=sum(item.cx for item in cl) / len(cl),
            cy=sum(item.cy for item in cl) / len(cl),
        )
        for item in sorted(cl, key=lambda x: x.cy):
            txt = _normalize_ocr_profile_text(item.text)
            if m_el := _CALLOUT_ELEV_RE.search(txt):
                z = _parse_elev_value(m_el.group(2))
                if z is not None:
                    blk.label = m_el.group(1).strip()
                    blk.elev_m = z
            if m_em := _EM_KP_RE.search(txt):
                kp = _clean_kp_token(m_em.group(1))
                if kp is not None:
                    blk.em_kp_m = kp
            elif m_ym := _YM_KP_RE.search(txt):
                kp = _clean_kp_token(m_ym.group(1))
                if kp is not None:
                    blk.ym_kp_m = kp
            elif classify_feature_text(txt) and not _STAMP_NOISE_RE.search(txt):
                blk.feature_texts.append(txt)
        if blk.elev_m is not None or blk.em_kp_m is not None or blk.ym_kp_m is not None:
            blocks.append(blk)

    blocks.sort(key=lambda b: b.cx)
    return blocks


def _recover_missing_callout_rois(
    pil_img: Image.Image,
    blocks: Sequence[_CalloutBlock],
) -> None:
    """High-res 2x ROI OCR for any callout cluster missing its H*: elevation or EM: KP."""
    w, h = pil_img.size
    for blk in blocks:
        if blk.elev_m is not None and blk.em_kp_m is not None:
            continue
        x0 = max(0, int(blk.cx - 0.08 * w))
        x1 = min(w, int(blk.cx + 0.08 * w))
        y0 = max(0, int(blk.cy - 0.075 * h))
        y1 = min(h, int(blk.cy + 0.065 * h))
        if x1 - x0 < 30 or y1 - y0 < 20:
            continue
        crop = pil_img.crop((x0, y0, x1, y1))
        up = crop.resize((crop.size[0] * 2, crop.size[1] * 2), _pil_lanczos())
        roi_toks, _, _ = ocr_pil_image(up)
        for t in roi_toks:
            txt = t.text.strip()
            if blk.elev_m is None and (m_el := _CALLOUT_ELEV_RE.search(txt)):
                z = _parse_elev_value(m_el.group(2))
                if z is not None:
                    blk.label = m_el.group(1).strip()
                    blk.elev_m = z
            if blk.em_kp_m is None and (m_em := _EM_KP_RE.search(txt)):
                kp = _clean_kp_token(m_em.group(1))
                if kp is not None:
                    blk.em_kp_m = kp


def _clean_wt_length_tokens(
    tokens: Sequence[OcrToken], w: int, h: int
) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    """Extract deduplicated (val, cx, cy, score) tuples for WT (mm) and lengths (m)."""
    wt_cands: list[tuple[float, float, float, float]] = []
    len_cands: list[tuple[float, float, float, float]] = []

    for tok in tokens:
        if not (0.68 * h <= tok.cy <= 0.835 * h):
            continue
        txt = tok.text.strip()
        if m_wt := _WT_MM_RE.search(txt):
            val = parse_number(re.sub(r"\s+", "", m_wt.group(1)))
            if val is not None and 2.5 <= val <= 45.0:
                wt_cands.append((round(val, 2), tok.cx, tok.cy, tok.confidence + 1.0))
        len_txt = _WT_MM_RE.sub(" ", txt) if "mm" in txt.lower() else txt
        if "+" not in len_txt:
            if m_len := _LEN_M_RE.search(len_txt):
                val = parse_number(re.sub(r"\s+", "", m_len.group(1)))
                if val is not None and 0.5 <= val <= 25_000.0:
                    bonus = 0.0 if len_txt.lstrip().startswith((",", ".")) else 1.0
                    len_cands.append((round(val, 2), tok.cx, tok.cy, tok.confidence + bonus))
            elif m_sp := _LEN_SPACE_M_RE.search(len_txt):
                val = parse_number(f"{m_sp.group(1)}.{m_sp.group(2)}")
                if val is not None and 0.5 <= val <= 25_000.0:
                    len_cands.append((round(val, 2), tok.cx, tok.cy, tok.confidence + 0.6))

    def _dedupe_vals(
        items: list[tuple[float, float, float, float]],
    ) -> list[tuple[float, float, float, float]]:
        out: list[tuple[float, float, float, float]] = []
        for val, cx, cy, sc in sorted(items, key=lambda it: (-it[3], -it[0], it[1])):
            if any(
                abs(cx - px) <= max(24.0, 0.013 * w) and abs(cy - py) <= max(22.0, 0.015 * h)
                for _, px, py, _ in out
            ):
                continue
            out.append((val, cx, cy, sc))
        out.sort(key=lambda it: it[1])
        return out

    return (_dedupe_vals(wt_cands), _dedupe_vals(len_cands))


def _pair_wt_and_lengths(
    wt_cands: Sequence[tuple[float, float, float, float]],
    len_cands: Sequence[tuple[float, float, float, float]],
    w: int,
    h: int,
) -> list[tuple[float, float, float]]:
    """Pair each length label with its nearest WT thickness label above or beside it."""
    used_wt: set[int] = set()
    pairs: list[tuple[float, float, float]] = []

    for len_val, lcx, lcy, _ in len_cands:
        best_idx: int | None = None
        best_d = 1e9
        for i, (wt_val, wcx, wcy, _) in enumerate(wt_cands):
            if i in used_wt:
                continue
            dx = abs(lcx - wcx)
            dy = lcy - wcy
            if dx <= 0.032 * w and -0.020 * h <= dy <= 0.045 * h:
                dist = dx + 1.4 * abs(dy)
                if dist < best_d:
                    best_d = dist
                    best_idx = i
        if best_idx is not None:
            used_wt.add(best_idx)
            wt_val = wt_cands[best_idx][0]
            pairs.append((wt_val, len_val, 0.5 * (lcx + wt_cands[best_idx][1])))
        elif wt_cands:
            nearest_i = min(
                range(len(wt_cands)),
                key=lambda i: abs(wt_cands[i][1] - lcx) + 2.0 * abs(wt_cands[i][2] - lcy),
            )
            if (
                abs(wt_cands[nearest_i][1] - lcx) <= 0.055 * w
                and abs(wt_cands[nearest_i][2] - lcy) <= 0.055 * h
            ):
                pairs.append((wt_cands[nearest_i][0], len_val, lcx))

    pairs.sort(key=lambda p: p[2])
    return pairs


def _extract_wt_segments_closed(
    pil_img: Image.Image,
    tokens: Sequence[OcrToken],
    start_em: float | None,
    end_em: float | None,
    x_start: int | None,
    x_end: int | None,
) -> tuple[list[ProfileWallSegment], float]:
    """Extract WT segments with closure |sum(lengths) - (end_em - start_em)| <= 0.5 m."""
    if start_em is None or end_em is None or end_em <= start_em:
        return ([], 0.0)
    w, h = pil_img.size
    expected_len = end_em - start_em

    wt_cands, len_cands = _clean_wt_length_tokens(tokens, w, h)
    pairs = _pair_wt_and_lengths(wt_cands, len_cands, w, h)
    total_len = sum(p[1] for p in pairs)

    if abs(total_len - expected_len) > 0.5:
        bx0 = max(0, (x_start - 90) if x_start is not None else int(0.08 * w))
        bx1 = min(w, (x_end + 90) if x_end is not None else int(0.92 * w))
        by0 = max(0, int(0.69 * h))
        by1 = min(h, int(0.835 * h))
        band = pil_img.crop((bx0, by0, bx1, by1))
        scale = 2.5
        up_band = band.resize(
            (max(1, int(band.size[0] * scale)), max(1, int(band.size[1] * scale))),
            _pil_lanczos(),
        )
        uw, uh = up_band.size

        extra_tokens: list[OcrToken] = list(tokens)
        tile_w = min(uw, 1800)
        step_x = 1400 if uw > tile_w else tile_w
        tx = 0
        while tx < uw:
            tx1 = min(uw, tx + tile_w)
            crop_t = up_band.crop((tx, 0, tx1, uh))
            t0, _, _ = ocr_pil_image(crop_t)
            for tok in t0:
                extra_tokens.append(
                    OcrToken(
                        text=tok.text,
                        confidence=tok.confidence,
                        x0=bx0 + (tx + tok.x0) / scale,
                        y0=by0 + tok.y0 / scale,
                        x1=bx0 + (tx + tok.x1) / scale,
                        y1=by0 + tok.y1 / scale,
                    )
                )
            t90, _, _ = ocr_pil_image(crop_t.rotate(90, expand=True))
            strip_w = tx1 - tx
            for tok in t90:
                sx0 = bx0 + (tx + (strip_w - tok.y1)) / scale
                sx1 = bx0 + (tx + (strip_w - tok.y0)) / scale
                sy0 = by0 + tok.x0 / scale
                sy1 = by0 + tok.x1 / scale
                extra_tokens.append(
                    OcrToken(
                        text=tok.text,
                        confidence=tok.confidence,
                        x0=min(sx0, sx1),
                        y0=min(sy0, sy1),
                        x1=max(sx0, sx1),
                        y1=max(sy0, sy1),
                    )
                )
            if tx1 >= uw:
                break
            tx += step_x

        wt2, len2 = _clean_wt_length_tokens(extra_tokens, w, h)
        pairs2 = _pair_wt_and_lengths(wt2, len2, w, h)
        sum2 = sum(p[1] for p in pairs2)
        if abs(sum2 - expected_len) < abs(total_len - expected_len):
            pairs = pairs2
            total_len = sum2

    if not pairs:
        return ([], expected_len)

    segments: list[ProfileWallSegment] = []
    cur_kp = float(start_em)
    closure_err = abs(total_len - expected_len)
    for idx, (wt_mm, seg_len, _) in enumerate(pairs):
        nxt_kp = (
            float(end_em)
            if (idx == len(pairs) - 1 and closure_err <= 0.6)
            else min(float(end_em), round(cur_kp + seg_len, 2))
        )
        if nxt_kp > cur_kp + 0.05:
            segments.append(
                ProfileWallSegment(
                    start_kp_m=round(cur_kp, 2),
                    end_kp_m=round(nxt_kp, 2),
                    wall_thickness_mm=round(wt_mm, 2),
                    confidence=0.94 if closure_err <= 0.5 else 0.78,
                )
            )
            cur_kp = nxt_kp

    merged: list[ProfileWallSegment] = []
    for seg in segments:
        if (
            merged
            and abs(merged[-1].wall_thickness_mm - seg.wall_thickness_mm) < 1e-6
            and abs(merged[-1].end_kp_m - seg.start_kp_m) <= 0.05
        ):
            merged[-1] = ProfileWallSegment(
                start_kp_m=merged[-1].start_kp_m,
                end_kp_m=seg.end_kp_m,
                wall_thickness_mm=seg.wall_thickness_mm,
                confidence=min(merged[-1].confidence, seg.confidence),
            )
        else:
            merged.append(seg)
    return (merged, round(closure_err, 3))


def _locate_profile_frame(gray: np.ndarray) -> tuple[int, int, int] | None:
    """Detect (x_start, x_end, y_base) of the solid horizontal baseline in the lower profile band."""
    import numpy as np

    h, w = gray.shape
    dark = gray < 175
    y_lo, y_hi = int(0.64 * h), int(0.75 * h)
    x_probe0, x_probe1 = int(0.14 * w), int(0.86 * w)
    if y_hi <= y_lo or x_probe1 <= x_probe0:
        return None
    row_fracs = dark[y_lo:y_hi, x_probe0:x_probe1].mean(axis=1)

    peaks: list[list[int]] = []
    for dy in range(len(row_fracs)):
        if row_fracs[dy] > 0.24:
            y = y_lo + dy
            if not peaks or y - peaks[-1][-1] > 12:
                peaks.append([y])
            else:
                peaks[-1].append(y)
    if not peaks:
        return None

    y_base = int(round(sum(peaks[0]) / len(peaks[0])))
    band_dark = dark[max(0, y_base - 4) : min(h, y_base + 5), int(0.08 * w) : int(0.92 * w)].any(
        axis=0
    )
    xs = np.where(band_dark)[0] + int(0.08 * w)
    if len(xs) < 200:
        return None

    runs: list[tuple[int, int]] = []
    r0 = int(xs[0])
    r1 = int(xs[0])
    for x in xs[1:]:
        xi = int(x)
        if xi - r1 <= 30:
            r1 = xi
        else:
            runs.append((r0, r1))
            r0 = r1 = xi
    runs.append((r0, r1))
    x_start, x_end = max(runs, key=lambda pair: pair[1] - pair[0])
    if x_end - x_start < int(0.30 * w):
        return None
    return (x_start, x_end, y_base)


def _trace_profile_curve_y(
    gray: np.ndarray,
    x_start: int,
    x_end: int,
    y_base: int,
    tokens: Sequence[OcrToken],
) -> np.ndarray | None:
    """Trace upper raster profile envelope y_top(x) via morphological closing over hatched polygon."""
    import numpy as np

    h, _w = gray.shape
    mask = (gray < 175).copy()

    y_min_allowed = max(0, int(0.08 * h))
    for tok in tokens:
        if tok.cy < y_base - 4:
            tx0 = max(x_start + 3, int(tok.x0))
            tx1 = min(x_end - 2, int(tok.x1))
            ty0 = max(0, int(tok.y0))
            ty1 = min(y_base - 4, int(tok.y1))
            if tx1 > tx0 and ty1 > ty0:
                mask[ty0:ty1, tx0:tx1] = False

    if x_end - x_start + 1 < 50 or y_base <= y_min_allowed + 20:
        return None

    sub = mask[y_min_allowed:y_base, x_start : x_end + 1]
    sh, sw = sub.shape

    vd = sub.copy()
    for d in range(1, 3):
        vd[d:, :] |= sub[:-d, :]
        vd[:-d, :] |= sub[d:, :]
    vc = vd.copy()
    for d in range(1, 3):
        vc[d:, :] &= vd[:-d, :]
        vc[:-d, :] &= vd[d:, :]

    hd = vc.copy()
    for d in range(1, 13):
        hd[:, d:] |= vc[:, :-d]
        hd[:, :-d] |= vc[:, d:]
    hc = hd.copy()
    for d in range(1, 13):
        hc[:, d:] &= hd[:, :-d]
        hc[:, :-d] &= hd[:, d:]

    y_top = np.empty(sw, dtype=float)
    for col in range(sw):
        col_bits = hc[:, col]
        yt = sh - 1
        gap = 0
        for row in range(sh - 3, -1, -1):
            if col_bits[row]:
                yt = row
                gap = 0
            else:
                gap += 1
                if gap > 6:
                    break
        y_top[col] = float(y_min_allowed + yt)

    if float(np.max(y_top) - np.min(y_top)) < 8.0:
        return None

    pad = 3
    padded = np.pad(y_top, (pad, pad), mode="edge")
    smoothed = np.empty_like(y_top)
    for i in range(sw):
        smoothed[i] = float(np.median(padded[i : i + 7]))
    return smoothed


def parse_hydrotest_section_profile_image(
    pil_img: Image.Image,
    filename: str,
    page_idx: int = 0,
    initial_tokens: Sequence[OcrToken] | None = None,
    orientation_deg: int = 0,
) -> ScannedProfileResult:
    """Parse graphical Hydrostatic Test Activity Section Profile sheets with ROI + curve digitization."""
    w, h = pil_img.size
    warnings: list[str] = []
    engine_used = "none"

    tokens: list[OcrToken] = list(initial_tokens) if initial_tokens is not None else []
    if not tokens or max(w, h) > 2800:
        full_toks, full_eng, ocr_warn = ocr_pil_image(pil_img)
        if full_toks:
            tokens = [*tokens, *full_toks] if tokens else full_toks
            engine_used = full_eng or engine_used
        elif ocr_warn and not tokens:
            warnings.append(f"{filename} (Sayfa {page_idx + 1}): {ocr_warn}")

    start_em, end_em, sec_name = _extract_title_em_range(tokens, w, h)
    blocks = _group_callout_blocks(tokens, w, h)
    _recover_missing_callout_rois(pil_img, blocks)

    if start_em is None:
        em_blocks = [b for b in blocks if b.em_kp_m is not None]
        if em_blocks:
            start_em = em_blocks[0].em_kp_m
    if end_em is None:
        em_blocks = [b for b in blocks if b.em_kp_m is not None]
        if em_blocks:
            end_em = em_blocks[-1].em_kp_m

    for blk in blocks:
        if blk.em_kp_m is None:
            up_lbl = _ascii_upper(blk.label)
            if "HS" in up_lbl and start_em is not None and blk.cx < 0.38 * w:
                blk.em_kp_m = start_em
            elif "HE" in up_lbl and end_em is not None and blk.cx > 0.62 * w:
                blk.em_kp_m = end_em

    import numpy as np

    gray = np.array(pil_img.convert("L"))
    frame = _locate_profile_frame(gray)
    x_start = frame[0] if frame else None
    x_end = frame[1] if frame else None
    y_base = frame[2] if frame else None

    wt_segs, wt_closure_err = _extract_wt_segments_closed(
        pil_img, tokens, start_em, end_em, x_start, x_end
    )
    if wt_segs and wt_closure_err > 1.0:
        warnings.append(
            f"{filename} (Sayfa {page_idx + 1}, {sec_name or 'Profil'}): Et kalinligi uzunluk toplami "
            f"bolum uzunlugundan {wt_closure_err:.2f} m sapiyor."
        )

    anchors: list[tuple[float, float | None, float, float, str]] = []
    for blk in blocks:
        if blk.em_kp_m is not None and blk.elev_m is not None:
            anchors.append((blk.em_kp_m, blk.ym_kp_m, blk.elev_m, blk.cx, blk.label))
    anchors.sort(key=lambda a: a[0])

    points: list[ProfilePoint] = []
    curve_y = (
        _trace_profile_curve_y(gray, x_start, x_end, y_base, tokens)
        if frame is not None and x_start is not None and x_end is not None and y_base is not None
        else None
    )

    calibrated = False
    if (
        curve_y is not None
        and start_em is not None
        and end_em is not None
        and end_em > start_em + 10.0
        and x_start is not None
        and x_end is not None
        and len(anchors) >= 2
    ):
        slope: float | None = None
        intercept: float | None = None
        z_hmax = max((a[2] for a in anchors if "HMAX" in _ascii_upper(a[4])), default=None)
        z_hmin = min((a[2] for a in anchors if "HMIN" in _ascii_upper(a[4])), default=None)
        y_top_min = float(np.min(curve_y))
        y_bot_max = float(np.max(curve_y))
        if (
            z_hmax is not None
            and z_hmin is not None
            and z_hmax > z_hmin + 0.5
            and y_bot_max - y_top_min >= 12.0
        ):
            cand_slope = (z_hmax - z_hmin) / (y_top_min - y_bot_max)
            if -1.5 <= cand_slope <= -0.01:
                slope = cand_slope
                intercept = z_hmax - cand_slope * y_top_min

        if slope is None:
            ym_vals = [a[1] for a in anchors if a[1] is not None]
            sym, eym = (
                (min(ym_vals), max(ym_vals))
                if len(ym_vals) >= 2 and max(ym_vals) > min(ym_vals)
                else (start_em, end_em)
            )
            calib_pairs: list[tuple[float, float]] = []
            for em_kp, ym_kp, z_m, _cx, lbl in anchors:
                up_lbl = _ascii_upper(lbl)
                if ym_kp is not None and eym > sym:
                    frac = max(0.0, min(1.0, (ym_kp - sym) / (eym - sym)))
                else:
                    frac = max(0.0, min(1.0, (em_kp - start_em) / (end_em - start_em)))
                col_idx = min(len(curve_y) - 1, max(0, int(round(frac * (len(curve_y) - 1)))))
                win = max(8, int(0.05 * len(curve_y)))
                w0, w1 = max(0, col_idx - win), min(len(curve_y), col_idx + win + 1)
                if "HMAX" in up_lbl and "HS" not in up_lbl and "HE" not in up_lbl:
                    y_px = float(np.min(curve_y[w0:w1]))
                elif "HMIN" in up_lbl and "HS" not in up_lbl and "HE" not in up_lbl:
                    y_px = float(np.max(curve_y[w0:w1]))
                elif col_idx < 5 and len(curve_y) > 7:
                    y_px = float(curve_y[6])
                elif col_idx > len(curve_y) - 6 and len(curve_y) > 7:
                    y_px = float(curve_y[-7])
                else:
                    y_px = float(curve_y[col_idx])
                calib_pairs.append((y_px, z_m))

            ys_arr = np.asarray([p[0] for p in calib_pairs], dtype=float)
            zs_arr = np.asarray([p[1] for p in calib_pairs], dtype=float)
            if np.ptp(ys_arr) >= 12.0 and np.ptp(zs_arr) >= 1.0:
                cand_slope, cand_intercept = np.polyfit(ys_arr, zs_arr, 1)
                max_err = float(np.max(np.abs(cand_slope * ys_arr + cand_intercept - zs_arr)))
                if -1.5 <= cand_slope <= -0.01 and max_err <= 3.0:
                    slope, intercept = float(cand_slope), float(cand_intercept)

        if slope is not None and intercept is not None:
            calibrated = True
            total_len = end_em - start_em
            n_samples = max(12, min(160, int(round(total_len / 25.0)) + 1))
            for kp_val in np.linspace(start_em, end_em, n_samples):
                frac = float(kp_val - start_em) / total_len
                col_idx = min(len(curve_y) - 1, max(0, int(round(frac * (len(curve_y) - 1)))))
                z_val = float(slope * curve_y[col_idx] + intercept)
                if any(
                    abs(float(kp_val) - a_kp) < max(8.0, total_len * 0.012)
                    for a_kp, _, _, _, _ in anchors
                ):
                    continue
                points.append(
                    ProfilePoint(
                        kp_m=round(float(kp_val), 2),
                        ground_elev_m=round(z_val, 3),
                        pipe_elev_m=round(z_val, 3),
                        source_file=filename,
                        confidence=0.90,
                    )
                )

    for a_kp, _, a_z, _, _ in anchors:
        if not any(abs(p.kp_m - a_kp) <= 0.1 for p in points):
            points.append(
                ProfilePoint(
                    kp_m=round(a_kp, 2),
                    ground_elev_m=round(a_z, 3),
                    pipe_elev_m=round(a_z, 3),
                    source_file=filename,
                    confidence=0.96,
                )
            )
    points.sort(key=lambda p: p.kp_m)

    if not calibrated and len(points) < 3:
        chart_pts, chart_s, chart_e, chart_warns = _extract_chart_axis_points_and_summary(
            pil_img=pil_img,
            tokens=tokens,
            blocks=blocks,
            w=w,
            h=h,
            filename=filename,
            page_idx=page_idx,
            sec_name=sec_name,
        )
        if len(chart_pts) >= 2:
            points = chart_pts
            if start_em is None and chart_s is not None:
                start_em = chart_s
            if end_em is None and chart_e is not None:
                end_em = chart_e
            warnings.extend(w_msg for w_msg in chart_warns if w_msg not in warnings)
        elif anchors:
            warnings.append(
                f"{filename} (Sayfa {page_idx + 1}, {sec_name or 'Profil'}): Egri piksel kalibrasyonu yetersiz oldugu icin "
                f"yalnizca kesin cagri noktalari ({len(anchors)} nokta) alindi."
            )
    elif not calibrated and anchors:
        warnings.append(
            f"{filename} (Sayfa {page_idx + 1}, {sec_name or 'Profil'}): Egri piksel kalibrasyonu yetersiz oldugu icin "
            f"yalnizca kesin cagri noktalari ({len(anchors)} nokta) alindi."
        )

    features: list[ProfileCrossing] = []
    for blk in blocks:
        if blk.em_kp_m is None or not blk.feature_texts:
            continue
        for ftxt in blk.feature_texts:
            cls_info = classify_feature_text(ftxt)
            if not cls_info:
                continue
            ftype, _, _ = cls_info
            features.append(
                ProfileCrossing(
                    kp_start_m=round(blk.em_kp_m, 2),
                    kp_end_m=round(blk.em_kp_m, 2),
                    feature_type=ftype,
                    name=ftxt.strip()[:60],
                    protection_type=extract_protection_code(ftxt),
                    confidence=0.9,
                )
            )

    text_dump = tokens_to_lines(tokens)
    od_mm, smys_mpa, grade, design_p, loc_cls = _extract_meta_from_text_dump(text_dump)
    scalar_wt_mm = _extract_scalar_wall_thickness_mm(text_dump)
    mean_conf = round(sum(p.confidence for p in points) / len(points), 3) if points else 0.3

    return ScannedProfileResult(
        filename=filename,
        parser_mode="ocr_hydrotest_profile",
        section_name=sec_name or "",
        points=points,
        wt_segments=wt_segs,
        features=features,
        start_kp_m=start_em,
        end_kp_m=end_em,
        od_mm=od_mm,
        smys_mpa=smys_mpa,
        material_grade=grade,
        design_pressure_bar=design_p,
        default_location_class=loc_cls,
        orientation_deg=orientation_deg,
        engine=engine_used,
        confidence=mean_conf,
        text_dump=text_dump,
        warnings=warnings,
        wall_thickness_mm=scalar_wt_mm,
    )


def _extract_chart_axis_points_and_summary(
    *,
    pil_img: Image.Image,
    tokens: Sequence[OcrToken],
    blocks: Sequence[_CalloutBlock],
    w: int,
    h: int,
    filename: str,
    page_idx: int,
    sec_name: str | None,
) -> tuple[list[ProfilePoint], float | None, float | None, list[str]]:
    """Extract (kp, elev) vertices from Excel/line-chart hydrotest profiles using KP axis + data labels."""
    import numpy as np

    warns: list[str] = []
    # 1) Detect horizontal X-axis KP tick band in lower half of the chart
    raw_kp_hits: list[tuple[float, float, float]] = []  # (kp_m, cx, cy)
    for tok in tokens:
        if not (0.52 * h <= tok.cy <= 0.84 * h):
            continue
        norm_txt = _normalize_ocr_profile_text(tok.text)
        matches = list(KP_PATTERN.finditer(norm_txt))
        if not matches:
            continue
        kps_in_tok = [kp for m in matches if (kp := parse_kp_to_m(m.group(0))) is not None]
        if not kps_in_tok:
            continue
        if len(kps_in_tok) == 1:
            raw_kp_hits.append((kps_in_tok[0], tok.cx, tok.cy))
        else:
            span_w = max(1.0, tok.x1 - tok.x0)
            for j, kp_v in enumerate(kps_in_tok):
                cx_j = tok.x0 + ((j + 0.5) / len(kps_in_tok)) * span_w
                raw_kp_hits.append((kp_v, cx_j, tok.cy))

    if len(raw_kp_hits) < 2:
        return ([], None, None, warns)

    # Cluster by cy to isolate the KP axis row
    cy_clusters: list[list[tuple[float, float, float]]] = []
    for item in sorted(raw_kp_hits, key=lambda x: x[2]):
        placed = False
        for cl in cy_clusters:
            med_cy = sum(x[2] for x in cl) / len(cl)
            if abs(item[2] - med_cy) <= 0.03 * h:
                cl.append(item)
                placed = True
                break
        if not placed:
            cy_clusters.append([item])

    best_kp_cluster = max(cy_clusters, key=len)
    if len(best_kp_cluster) < 2:
        return ([], None, None, warns)

    y_kp_band = sum(x[2] for x in best_kp_cluster) / len(best_kp_cluster)
    best_kp_cluster.sort(key=lambda x: x[1])

    # Enforce monotonic KP sequence along X (drop non-monotonic outliers)
    kp_ticks: list[tuple[float, float]] = []
    for kp_v, cx_v, _cy_v in best_kp_cluster:
        if kp_ticks and kp_v < kp_ticks[-1][0] - 1.0:
            continue
        if (
            kp_ticks
            and abs(kp_v - kp_ticks[-1][0]) < 0.5
            and abs(cx_v - kp_ticks[-1][1]) < 0.02 * w
        ):
            continue
        kp_ticks.append((kp_v, cx_v))

    if len(kp_ticks) < 2:
        return ([], None, None, warns)

    min_kp_x = kp_ticks[0][1]
    max_kp_x = kp_ticks[-1][1]
    dxs = [
        kp_ticks[i + 1][1] - kp_ticks[i][1]
        for i in range(len(kp_ticks) - 1)
        if kp_ticks[i + 1][1] > kp_ticks[i][1]
    ]
    median_dx = (
        sorted(dxs)[len(dxs) // 2]
        if dxs
        else max(20.0, (max_kp_x - min_kp_x) / max(1, len(kp_ticks) - 1))
    )

    # 2) Y-axis tick calibration to validate data-label elevation values
    y_axis_pairs: list[tuple[float, float]] = []  # (cy, z_m)
    num_re = re.compile(r"^-?\d{1,4}(?:[.,]\d{1,3})?$")
    for tok in tokens:
        if not (0.04 * h <= tok.cy < y_kp_band - 0.01 * h):
            continue
        if tok.cx >= min_kp_x - 0.015 * w:
            continue
        clean = re.sub(r"\s+", "", _normalize_ocr_profile_text(tok.text))
        if not num_re.match(clean):
            continue
        val = _parse_elev_value(clean)
        if val is not None:
            y_axis_pairs.append((tok.cy, val))

    y_slope: float | None = None
    y_intercept: float | None = None
    z_axis_min: float | None = None
    z_axis_max: float | None = None
    if len(y_axis_pairs) >= 3:
        ys_a = np.asarray([p[0] for p in y_axis_pairs], dtype=float)
        zs_a = np.asarray([p[1] for p in y_axis_pairs], dtype=float)
        if np.ptp(ys_a) >= 20.0 and np.ptp(zs_a) >= 1.0:
            s_fit, b_fit = np.polyfit(ys_a, zs_a, 1)
            resids = np.abs(s_fit * ys_a + b_fit - zs_a)
            keep = resids <= 2.5
            if int(np.sum(keep)) >= 3 and np.ptp(ys_a[keep]) >= 20.0:
                s_fit, b_fit = np.polyfit(ys_a[keep], zs_a[keep], 1)
                max_r = float(np.max(np.abs(s_fit * ys_a[keep] + b_fit - zs_a[keep])))
                if s_fit < -0.005 and max_r <= 2.5:
                    y_slope = float(s_fit)
                    y_intercept = float(b_fit)
                    z_axis_min = float(np.min(zs_a[keep]))
                    z_axis_max = float(np.max(zs_a[keep]))

    # 3) Collect elevation data-label tokens inside the plot region
    label_cands: list[tuple[float, float, float]] = []  # (z_val, cx, cy)
    for tok in tokens:
        if not (0.04 * h <= tok.cy < y_kp_band - 0.015 * h):
            continue
        if not (min_kp_x - 0.05 * w <= tok.cx <= max_kp_x + 0.05 * w):
            continue
        norm_txt = _normalize_ocr_profile_text(tok.text)
        if _CALLOUT_ELEV_RE.search(norm_txt) or _STAMP_NOISE_RE.search(norm_txt):
            continue
        if KP_PATTERN.search(norm_txt) or re.search(r"[A-Za-zÇĞIİÖŞÜçğıöşü]{2,}", norm_txt):
            continue
        for m_num in re.finditer(r"-?\d{1,4}[.,]\d{1,3}", norm_txt):
            val = _parse_elev_value(m_num.group(0))
            if val is None:
                continue
            if (
                y_slope is not None
                and y_intercept is not None
                and z_axis_min is not None
                and z_axis_max is not None
            ):
                pred_z = y_slope * tok.cy + y_intercept
                tol_z = max(18.0, 0.30 * max(10.0, z_axis_max - z_axis_min))
                if abs(val - pred_z) > tol_z:
                    continue
            label_cands.append((val, tok.cx, tok.cy))

    # Match each label to its nearest KP tick column
    matched_by_idx: dict[int, tuple[float, float]] = {}  # idx -> (z_val, dist_x)
    for z_val, cx_v, cy_v in label_cands:
        best_idx = min(range(len(kp_ticks)), key=lambda i: abs(cx_v - kp_ticks[i][1]))
        dx = abs(cx_v - kp_ticks[best_idx][1])
        if dx > 0.62 * median_dx:
            continue
        prev = matched_by_idx.get(best_idx)
        if prev is None:
            matched_by_idx[best_idx] = (z_val, dx)
        else:
            # Prefer closer X; break near-ties using Y-axis prediction if available
            if dx + 3.0 < prev[1]:
                matched_by_idx[best_idx] = (z_val, dx)
            elif abs(dx - prev[1]) <= 3.0 and y_slope is not None and y_intercept is not None:
                pred_z = y_slope * cy_v + y_intercept
                if abs(z_val - pred_z) < abs(prev[0] - pred_z):
                    matched_by_idx[best_idx] = (z_val, dx)

    # 4) Parse summary block (Hs, Hmax, Hmin, He, UZUNLUK) below KP axis
    summary: dict[str, float] = {}
    summary_lbl_re = re.compile(r"(?i)^(?:H\s*(s|max|min|e)|UZUNLUK)\s*[:.=]?$")
    lbl_tokens: list[tuple[str, OcrToken]] = []
    val_tokens: list[tuple[float, OcrToken]] = []
    for tok in tokens:
        if tok.cy <= y_kp_band + 0.02 * h:
            continue
        norm_txt = _normalize_ocr_profile_text(tok.text)
        m_lbl = summary_lbl_re.match(norm_txt)
        if m_lbl:
            key = (
                "UZUNLUK" if "UZUNLUK" in norm_txt.upper() else f"H{(m_lbl.group(1) or '').lower()}"
            )
            lbl_tokens.append((key, tok))
            continue
        if _STAMP_NOISE_RE.search(norm_txt):
            continue
        clean_num = re.sub(r"\s+", "", norm_txt.rstrip("."))
        # Accept Turkish thousands format like 17.272,00 or 14156,00 or 230,31
        if re.match(r"^-?\d{1,3}(?:\.\d{3})+(?:,\d{1,3})?$", clean_num):
            clean_num = clean_num.replace(".", "").replace(",", ".")
            try:
                val = float(clean_num)
                val_tokens.append((val, tok))
            except ValueError:
                pass
        elif re.match(r"^-?\d{1,5}(?:[.,]\d{1,3})?$", clean_num):
            val = parse_number(clean_num)
            if val is not None:
                val_tokens.append((float(val), tok))

    used_val_ids: set[int] = set()
    for key, ltok in sorted(lbl_tokens, key=lambda x: x[1].cy):
        best_vi: int | None = None
        best_dx = 1e9
        for vi, (v_num, vtok) in enumerate(val_tokens):
            if vi in used_val_ids:
                continue
            if vtok.cx <= ltok.x1 - 5.0 or vtok.cx > ltok.x1 + 0.35 * w:
                continue
            if abs(vtok.cy - ltok.cy) <= 0.022 * h:
                dx = vtok.cx - ltok.x1
                if dx < best_dx:
                    best_dx = dx
                    best_vi = vi
        if best_vi is not None:
            used_val_ids.add(best_vi)
            summary[key] = round(val_tokens[best_vi][0], 3)

    # Recover unpaired He right above UZUNLUK in the summary value column (when OCR skipped "He" label)
    if "He" not in summary and "UZUNLUK" in summary and "Hmin" in summary:
        u_lbl = next((t for k, t in lbl_tokens if k == "UZUNLUK"), None)
        hmin_lbl = next((t for k, t in lbl_tokens if k == "Hmin"), None)
        if u_lbl is not None and hmin_lbl is not None:
            for vi, (v_num, vtok) in enumerate(val_tokens):
                if vi in used_val_ids:
                    continue
                if (
                    hmin_lbl.cy + 0.005 * h < vtok.cy < u_lbl.cy - 0.005 * h
                    and u_lbl.x1 < vtok.cx < u_lbl.x1 + 0.30 * w
                    and -200.0 <= v_num <= 5000.0
                ):
                    summary["He"] = round(v_num, 3)
                    used_val_ids.add(vi)
                    break

    # 5) Fill missing edge/intermediate points via summary & blue curve color mask
    if 0 not in matched_by_idx and "Hs" in summary:
        matched_by_idx[0] = (summary["Hs"], 0.0)
    last_i = len(kp_ticks) - 1
    if last_i not in matched_by_idx and "He" in summary:
        matched_by_idx[last_i] = (summary["He"], 0.0)

    if len(matched_by_idx) < len(kp_ticks) and y_slope is not None and y_intercept is not None:
        rgb_arr = np.array(pil_img.convert("RGB"), dtype=np.int16)
        blue_mask = (rgb_arr[:, :, 2] - rgb_arr[:, :, 0] > 25) & (rgb_arr[:, :, 2] > 100)
        y_lo = max(0, int(0.04 * h))
        y_hi = min(h, int(y_kp_band - 0.015 * h))
        for i, (_kp_v, cx_v) in enumerate(kp_ticks):
            if i in matched_by_idx:
                continue
            x0_s = max(0, int(round(cx_v)) - 6)
            x1_s = min(w, int(round(cx_v)) + 7)
            ys_hit, _ = np.where(blue_mask[y_lo:y_hi, x0_s:x1_s])
            if len(ys_hit) > 0:
                y_med = float(np.median(ys_hit)) + y_lo
                z_est = y_slope * y_med + y_intercept
                matched_by_idx[i] = (round(z_est, 2), 0.0)

    out_points: list[ProfilePoint] = []
    for i, (kp_v, _cx_v) in enumerate(kp_ticks):
        if i not in matched_by_idx:
            continue
        out_points.append(
            ProfilePoint(
                kp_m=round(kp_v, 2),
                ground_elev_m=round(matched_by_idx[i][0], 3),
                pipe_elev_m=round(matched_by_idx[i][0], 3),
                source_file=filename,
                confidence=0.95,
            )
        )

    if len(out_points) < 2:
        return ([], None, None, warns)

    start_kp = out_points[0].kp_m
    end_kp = out_points[-1].kp_m
    sec_tag = f"{filename} (Sayfa {page_idx + 1}, {sec_name or 'Profil'})"

    # 6) 4-way cross-validation: UZUNLUK, summary table, callout boxes, and chart vertices
    if "UZUNLUK" in summary and end_kp > start_kp:
        span_len = end_kp - start_kp
        if abs(summary["UZUNLUK"] - span_len) > 5.0:
            warns.append(
                f"{sec_tag}: Özet UZUNLUK ({summary['UZUNLUK']:.2f} m) ile KP farkı "
                f"({span_len:.2f} m) arasında {abs(summary['UZUNLUK'] - span_len):.2f} m fark var."
            )

    pt_hs = out_points[0].ground_elev_m
    pt_he = out_points[-1].ground_elev_m
    pt_hmin = min(p.ground_elev_m for p in out_points)
    pt_hmax = max(p.ground_elev_m for p in out_points)
    chart_stats = {"Hs": pt_hs, "He": pt_he, "Hmin": pt_hmin, "Hmax": pt_hmax}

    for k, pt_val in chart_stats.items():
        if k in summary and abs(summary[k] - pt_val) > 0.25:
            warns.append(
                f"{sec_tag}: Özet tablo {k}={summary[k]:.2f} m değeri grafik noktası "
                f"({pt_val:.2f} m) ile {abs(summary[k] - pt_val):.2f} m uyuşmuyor."
            )

    for blk in blocks:
        if blk.elev_m is None:
            continue
        up_lbl = _ascii_upper(blk.label)
        for k, pt_val in chart_stats.items():
            if k.upper() in up_lbl and abs(blk.elev_m - pt_val) > 0.25:
                warns.append(
                    f"{sec_tag}: Çağrı kutusu ({blk.label}={blk.elev_m:.2f} m) grafik değeri "
                    f"({pt_val:.2f} m) ile {abs(blk.elev_m - pt_val):.2f} m uyuşmuyor."
                )

    return (out_points, start_kp, end_kp, warns)


def parse_hydrotest_section_profile_pdf(
    pdf_path: Path | str,
    *,
    dpi: int = 160,
    max_pages: int = 25,
    progress_callback: Callable[..., None] | None = None,
    deadline_monotonic: float | None = None,
) -> list[ScannedProfileResult]:
    """Render and parse graphical hydrotest activity section profile pages from a PDF."""
    path = Path(pdf_path)
    results: list[ScannedProfileResult] = []
    total_pages = _count_pdf_pages_capped(path, max_pages)
    if total_pages > 0:
        _emit_progress(
            progress_callback,
            stage="ocr_extract",
            pages_done=0,
            pages_total=total_pages,
            detail=f"Sayfa 1 / {total_pages} OCR okunuyor",
        )
    for pno, rgb_img in _iter_pdf_page_images(
        path,
        dpi=dpi,
        max_pages=max_pages,
        dynamic_preflight=True,
        max_pixels=24_000_000,
    ):
        if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
            if results:
                results[-1].warnings.append(
                    f"Hidrostatik profil OCR zaman bütçesi dolduğu için {pno} sayfada durduruldu."
                )
            break
        oriented_img, deg, probe_tokens, eng, _ = auto_orient_scanned_page(rgb_img)
        if total_pages > 0:
            _emit_progress(
                progress_callback,
                stage="ocr_extract",
                pages_done=pno,
                pages_total=total_pages,
                engine=eng if eng != "none" else None,
                orientation_deg=deg,
                detail=f"Sayfa {pno + 1} / {total_pages} profil ayrıştırılıyor",
            )
        if not is_hydrotest_section_profile(probe_tokens):
            # Allow 1 cover/index page, then early-exit if first 2 pages have no hydrotest profile
            if pno >= 1 and not results:
                break
            if total_pages > 0:
                _emit_progress(
                    progress_callback,
                    stage="ocr_extract",
                    pages_done=pno + 1,
                    pages_total=total_pages,
                    engine=eng if eng != "none" else None,
                    orientation_deg=deg,
                )
            continue
        results.append(
            parse_hydrotest_section_profile_image(
                oriented_img,
                path.name,
                page_idx=pno,
                initial_tokens=probe_tokens,
                orientation_deg=deg,
            )
        )
        if total_pages > 0:
            _emit_progress(
                progress_callback,
                stage="ocr_extract",
                pages_done=pno + 1,
                pages_total=total_pages,
                engine=eng if eng != "none" else None,
                orientation_deg=deg,
                detail=f"Sayfa {pno + 1} / {total_pages} tamamlandı",
            )
    return results
