#!/usr/bin/env python3
"""Measure scanned BOTAŞ PDF classification, section detection, and Excel-schema field fill rate."""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = ROOT / "webapp" / "backend"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import dossier  # noqa: E402

from hidrostatik_test.services import report_ocr  # noqa: E402

# Canonical expected fields per BOTAŞ Excel form template (015_1 .. 023 + KUR-001)
EXPECTED_SCHEMA: dict[str, dict[str, list[str]]] = {
    "test_data": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
            "design_pressure_bar",
            "highest_elevation_m",
            "lowest_elevation_m",
            "start_elevation_m",
            "end_elevation_m",
            "head_1_no",
            "head_2_no",
        ],
        "body": ["form_date", "test_data.volume_segments", "test_data.test_measurements"],
    },
    "cleaning": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "length_m",
            "design_pressure_bar",
            "test_pressure_bar",
        ],
        "body": ["form_date", "pig_runs", "pig_events.travel_time_min"],
    },
    "filling": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
        ],
        "body": ["form_date", "filling.total_filled_m3", "filling.min_temp_c", "rows"],
    },
    "leak_stabilization": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
        ],
        "body": [
            "form_date",
            "monitoring.p_start_bar",
            "monitoring.p_end_bar",
            "monitoring.last_4h_delta_c",
            "monitoring.pipe_start_c",
            "monitoring.pipe_end_c",
            "rows",
        ],
    },
    "strength": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
        ],
        "body": [
            "form_date",
            "pressurization.vp_m3",
            "pressurization.vpa_m3",
            "pressurization.p_min_bar",
            "pressurization.p_max_bar",
            "pressurization.total_added_water_m3",
            "pressurization.temp_c",
            "rows",
        ],
    },
    "pressurization": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
        ],
        "body": [
            "form_date",
            "pressurization.vp_m3",
            "pressurization.vpa_m3",
            "pressurization.p_min_bar",
            "pressurization.p_max_bar",
            "pressurization.total_added_water_m3",
            "pressurization.temp_c",
            "rows",
        ],
    },
    "air_acceptance": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
        ],
        "body": [
            "form_date",
            "air_acceptance.vp_m3",
            "air_acceptance.vpa_m3",
            "air_acceptance.a_micro_per_bar",
            "air_acceptance.k_factor",
            "air_acceptance.excess_ratio",
            "air_acceptance.reported_passed",
        ],
    },
    "pressure_test": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
        ],
        "body": [
            "form_date",
            "monitoring.p_start_bar",
            "monitoring.p_end_bar",
            "monitoring.last_4h_delta_c",
            "monitoring.pipe_start_c",
            "monitoring.pipe_end_c",
            "rows",
        ],
    },
    "pressure_acceptance": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "wall_thickness_mm",
            "length_m",
            "section_volume_m3",
        ],
        "body": [
            "form_date",
            "pressure_acceptance.pa_bar",
            "pressure_acceptance.pt_bar",
            "pressure_acceptance.delta_t_c",
            "pressure_acceptance.b_micro_per_c",
            "pressure_acceptance.a_micro_per_bar",
            "pressure_acceptance.pa_minus_pt_bar",
            "pressure_acceptance.reported_passed",
        ],
    },
    "dewatering": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "length_m",
            "design_pressure_bar",
            "test_pressure_bar",
        ],
        "body": ["form_date", "pig_runs", "pig_events.travel_time_min"],
    },
    "pre_drying": {
        "header": [
            "section_no",
            "outside_diameter_mm",
            "inside_diameter_mm",
            "length_m",
            "design_pressure_bar",
            "test_pressure_bar",
        ],
        "body": ["form_date", "pig_runs", "pig_events.travel_time_min"],
    },
    "calculation_sheet": {
        "header": [
            "section_no",
            "start_kp",
            "end_kp",
            "length_m",
            "highest_elevation_m",
            "lowest_elevation_m",
        ],
        "body": [],
    },
}

_CACHE_CHUNK_RE = re.compile(
    r"(?m)^=== (?:PAGE|FILE) (\d+)(?:\.pdf)? \(conf=([0-9.]+), warn=(.*)\) ===\n"
)


def _get_nested(data: Any, path: str) -> Any:
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    if cur is None or cur == "" or cur == []:
        return None
    return cur


def _load_cached_ocr(path: Path) -> list[report_ocr.PageText]:
    raw = path.read_text(encoding="utf-8")
    chunks = _CACHE_CHUNK_RE.split(raw)
    return [
        report_ocr.PageText(
            page_number=int(chunks[i]),
            text=chunks[i + 3].strip(),
            source="ocr",
            confidence=float(chunks[i + 1]),
            warning=chunks[i + 2],
        )
        for i in range(1, len(chunks), 4)
    ]


def _extract_input_pages(path: Path, *, from_cache: bool, max_pages: int | None) -> list[Any]:
    if from_cache:
        pages = _load_cached_ocr(path)
        return pages[:max_pages] if max_pages else pages
    if path.is_dir():
        pdfs = sorted(path.glob("*.pdf"))
        out: list[Any] = []
        for pdf in pdfs:
            for pg in report_ocr.extract_text(pdf):
                out.append(pg)
                if max_pages and len(out) >= max_pages:
                    return out
        return out
    old_max = os.environ.get("HYDRO_OCR_MAX_PAGES")
    if max_pages:
        os.environ["HYDRO_OCR_MAX_PAGES"] = str(max_pages)
    try:
        return list(report_ocr.extract_text(path))
    finally:
        if old_max is None:
            os.environ.pop("HYDRO_OCR_MAX_PAGES", None)
        else:
            os.environ["HYDRO_OCR_MAX_PAGES"] = old_max


def evaluate_pages(pages_by_source: list[tuple[str, list[Any]]]) -> dict[str, Any]:
    per_form_pages: collections.Counter[str] = collections.Counter()
    per_form_hits: collections.Counter[str] = collections.Counter()
    per_form_total: collections.Counter[str] = collections.Counter()
    per_form_missing: dict[str, collections.Counter[str]] = collections.defaultdict(
        collections.Counter
    )
    total_pages = 0
    classified_pages = 0
    sectioned_pages = 0

    for _src, pages in pages_by_source:
        for pg in pages:
            total_pages += 1
            spec = dossier.classify_form_text(pg.text)
            sec = dossier.extract_page_section_no(pg.text)
            if spec:
                classified_pages += 1
            if sec:
                sectioned_pages += 1
            if not spec or spec.code not in EXPECTED_SCHEMA:
                continue
            code = spec.code
            per_form_pages[code] += 1
            ext = dossier._extract_form_specific_data(code, pg.text)
            sch = EXPECTED_SCHEMA[code]
            for hk in sch["header"]:
                per_form_total[code] += 1
                if _get_nested(ext.get("header") or {}, hk) is not None:
                    per_form_hits[code] += 1
                else:
                    per_form_missing[code][f"header.{hk}"] += 1
            for bk in sch["body"]:
                per_form_total[code] += 1
                if _get_nested(ext, bk) is not None:
                    per_form_hits[code] += 1
                else:
                    per_form_missing[code][bk] += 1

    tot_hits = sum(per_form_hits.values())
    tot_fields = sum(per_form_total.values())
    forms_report: dict[str, Any] = {}
    for code in sorted(per_form_pages.keys()):
        hits = per_form_hits[code]
        total = per_form_total[code]
        forms_report[code] = {
            "pages": per_form_pages[code],
            "hits": hits,
            "total": total,
            "rate": round((100.0 * hits / total) if total else 100.0, 2),
            "missed": dict(per_form_missing[code].most_common()),
        }

    return {
        "total_pages": total_pages,
        "classified_pages": classified_pages,
        "classification_rate": round(
            (100.0 * classified_pages / total_pages) if total_pages else 0.0, 2
        ),
        "sectioned_pages": sectioned_pages,
        "section_rate": round((100.0 * sectioned_pages / total_pages) if total_pages else 0.0, 2),
        "field_hits": tot_hits,
        "field_total": tot_fields,
        "field_fill_rate": round((100.0 * tot_hits / tot_fields) if tot_fields else 0.0, 2),
        "forms": forms_report,
    }


def _print_scorecard(report: dict[str, Any]) -> None:
    print(
        f"Pages: {report['total_pages']} | "
        f"Classification: {report['classified_pages']}/{report['total_pages']} ({report['classification_rate']:.1f}%) | "
        f"Section ID: {report['sectioned_pages']}/{report['total_pages']} ({report['section_rate']:.1f}%) | "
        f"Field Fill: {report['field_hits']}/{report['field_total']} ({report['field_fill_rate']:.1f}%)"
    )
    print(f"\n{'Form':22s} | {'Pages':5s} | {'Fields':11s} | {'Rate':6s} | Missed Fields")
    print("-" * 100)
    for code, item in report["forms"].items():
        missed = ", ".join(f"{k}({v})" for k, v in item["missed"].items())
        fields_str = f"{item['hits']}/{item['total']}"
        print(
            f"{code:22s} | {item['pages']:5d} | {fields_str:11s} | {item['rate']:5.1f}% | {missed}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "inputs", nargs="+", type=Path, help="PDF files, folders, or cached OCR dumps"
    )
    parser.add_argument(
        "--from-cache", action="store_true", help="Read saved === PAGE N ... === dumps"
    )
    parser.add_argument("--max-pages", type=int, default=None, help="Cap pages per input")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    pages_by_source = [
        (
            str(inp),
            _extract_input_pages(inp, from_cache=args.from_cache, max_pages=args.max_pages),
        )
        for inp in args.inputs
    ]
    report = evaluate_pages(pages_by_source)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_scorecard(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
