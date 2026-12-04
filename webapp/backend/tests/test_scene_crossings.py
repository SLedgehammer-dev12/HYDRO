from __future__ import annotations

import pytest
from app.services import plan_profile as pp
from app.services import scene as scene_service

from hidrostatik_test.services import scanned_profile_ocr as sp_ocr


@pytest.mark.parametrize(
    ("label", "expected_kind"),
    [
        ("DSİ SULAMA KANALI GEÇİŞİ (CCW)", "wet_stream"),
        ("ARAS NEHRİ GEÇİŞİ", "wet_stream"),
        ("KURU DERE GEÇİŞİ LCW", "dry_stream"),
        ("YATAY SONDAJ (HDD)", "hdd"),
        ("DEVLET KARAYOLU GEÇİŞİ CS", "highway"),
        ("STABİLİZE KÖY YOLU GEÇİŞİ", "road"),
        ("TCDD DEMİRYOLU GEÇİŞİ CASING", "railway"),
        ("380 kV ENERJİ NAKİL HATTI (ENH)", "power_line"),
        ("FİBER OPTİK TELEKOM HATTI", "telecom"),
        ("MEVCUT İÇME SUYU BORU GEÇİŞİ", "foreign_pipe"),
        ("PİG LAUNCHER İSTASYONU", "pig"),
        ("HAT VANASI MLV-01", "valve"),
    ],
)
def test_classify_landmark_text_supports_all_9_crossings_and_stations(
    label: str, expected_kind: str
) -> None:
    assert pp._classify_landmark_text(label) == expected_kind


@pytest.mark.parametrize(
    ("label", "expected_code"),
    [
        ("DERE GECISI CCW", "CCW"),
        ("KURU DERE LCW", "LCW"),
        ("KARAYOLU CS", "CS"),
        ("NEHIR YATAY SONDAJ HDD", "HDD"),
        ("TCDD DEMIRYOLU CASING", "CASING"),
        ("STABILIZE YOL", ""),
    ],
)
def test_extract_protection_code_and_slice_section_landmarks(
    label: str, expected_code: str
) -> None:
    assert sp_ocr.extract_protection_code(label) == expected_code
    sliced = pp._slice_section_landmarks(
        [(1500.0, pp._classify_landmark_text(label) or "crossing", label)],
        [(1000.0, 120.0), (2000.0, 140.0)],
        1000.0,
        2000.0,
    )
    assert len(sliced) == 1
    assert sliced[0]["protection_type"] == expected_code
    assert sliced[0]["station_m"] == pytest.approx(500.0)


def test_build_scene_and_project_scene_serialize_protection_and_span() -> None:
    inputs = {
        "geometry": {
            "outside_diameter_mm": 406.4,
            "wall_thickness_mm": 9.53,
            "length_m": 2000.0,
        },
        "section_meta": {"section_no": "BÖLÜM 1", "start_kp": "10+000", "end_kp": "12+000"},
        "landmarks": [
            {
                "station_m": 450.0,
                "kp": "10+450",
                "kind": "wet_stream",
                "label": "DSİ SULAMA KANALI (CCW)",
                "protection_type": "CCW",
                "span_m": 18.5,
            },
            {
                "station_m": 1100.0,
                "kp": "11+100",
                "kind": "railway",
                "label": "TCDD DEMİRYOLU CASING",
            },
        ],
    }
    single = scene_service.build_scene(inputs)
    lms = single["landmarks"]
    assert len(lms) == 2
    assert lms[0]["kind"] == "wet_stream"
    assert lms[0]["protection_type"] == "CCW"
    assert lms[0]["span_m"] == pytest.approx(18.5)
    assert lms[1]["kind"] == "railway"
    assert lms[1]["protection_type"] == "CASING"
