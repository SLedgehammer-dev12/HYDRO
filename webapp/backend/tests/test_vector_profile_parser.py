"""Unit and integration tests for vector profile parser, multi-page OCR fixes, wt_segments, and 3D plan alignment."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.services import plan_profile as pp
from app.services.scene import build_scene
from fastapi.testclient import TestClient

from hidrostatik_test.services import scanned_profile_ocr as sp_ocr
from hidrostatik_test.services import vector_profile_parser as vpp

_TEST_SHEETS_DIR = Path("/Users/macbook/Documents/Kodlama/Hydrostatik Test Section/test_sheets")


def _w(
    x0: float, y0: float, x1: float, y1: float, text: str
) -> tuple[float, float, float, float, str, int, int, int]:
    return (x0, y0, x1, y1, text, 0, 0, 0)


def test_vector_band_wt_and_some_table_synthetic() -> None:
    # Build synthetic words mimicking a BOTAŞ alignment sheet band block:
    # KM label row at y=600, Ground at y=570, Pipe at y=550, Et Kalınlığı at y=520, SOME table at y=400..470
    words: list[tuple[float, float, float, float, str, int, int, int]] = [
        _w(40, 595, 95, 605, "KM"),
        _w(35, 565, 105, 575, "TABİİ ZEMİN"),
        _w(35, 545, 105, 555, "BORU KOTU"),
        _w(35, 515, 105, 525, "ET KALINLIĞI"),
    ]
    kps = ["0+000", "0+200", "0+400", "0+600", "0+800", "1+000"]
    ground = ["100.00", "112.50", "124.00", "118.40", "130.20", "142.00"]
    pipe = ["98.50", "111.00", "122.50", "116.90", "128.70", "140.50"]
    wts = ["5.2", "5.2", "7.1", "7.1", "5.2", "5.2"]
    for idx, kp_str in enumerate(kps):
        x = 150.0 + idx * 120.0
        words.append(_w(x - 20, 595, x + 20, 605, kp_str))
        words.append(_w(x - 20, 565, x + 20, 575, ground[idx]))
        words.append(_w(x - 20, 545, x + 20, 555, pipe[idx]))
        words.append(_w(x - 15, 515, x + 15, 525, wts[idx]))

    # Add a SOME curve table with deflection angle in grads
    some_rows = [
        ("SOME", ["S.1", "S.2"]),
        ("TO", ["0+250", "0+680"]),
        ("TF", ["0+310", "0+740"]),
        ("A", ["160.0", "235.0"]),
        ("R", ["80.0", "90.0"]),
        ("T", ["30.0", "32.0"]),
        ("L", ["60.0", "60.0"]),
    ]
    for r_idx, (key, vals) in enumerate(some_rows):
        y = 400.0 + r_idx * 12.0
        words.append(_w(40, y, 75, y + 8, key))
        words.append(_w(240, y, 290, y + 8, vals[0]))
        words.append(_w(420, y, 470, y + 8, vals[1]))

    pts = vpp._extract_vector_text_bands_from_words(words, "0-1000.pdf")
    assert len(pts) == 6
    assert pts[0].kp_m == pytest.approx(0.0)
    assert pts[-1].kp_m == pytest.approx(1000.0)
    assert pts[2].ground_elev_m == pytest.approx(124.0)
    assert pts[2].pipe_elev_m == pytest.approx(122.5)

    wt_segs = vpp._extract_wt_band_from_words(words, "0-1000.pdf", 0.0, 1000.0)
    assert len(wt_segs) == 3
    assert [seg["wall_thickness_mm"] for seg in wt_segs] == pytest.approx([5.2, 7.1, 5.2])

    curves = vpp._extract_some_table_from_words(words, 0.0, 1000.0)
    assert len(curves) == 2
    assert curves[0].some_no == "S.1"
    assert curves[0].angle_grad == pytest.approx(160.0)

    pts_3d = vpp.compute_plan_coordinates(pts, curves)
    assert len(pts_3d) == 6
    assert any(abs(pt.plan_z_m or 0.0) > 20.0 for pt in pts_3d)


def test_compute_plan_coordinates_utm_path() -> None:
    pts = [
        sp_ocr.ProfilePoint(kp_m=0.0, ground_elev_m=100.0, source_file="test.pdf"),
        sp_ocr.ProfilePoint(kp_m=500.0, ground_elev_m=110.0, source_file="test.pdf"),
        sp_ocr.ProfilePoint(kp_m=1000.0, ground_elev_m=105.0, source_file="test.pdf"),
    ]
    curves = [
        vpp.HorizontalCurve(
            some_no="S.1",
            kp_m=0.0,
            easting_m=500000.0,
            northing_m=4400000.0,
        ),
        vpp.HorizontalCurve(
            some_no="S.2",
            kp_m=500.0,
            to_kp_m=470.0,
            tf_kp_m=530.0,
            radius_m=80.0,
            tangent_m=30.0,
            easting_m=500500.0,
            northing_m=4400150.0,
        ),
        vpp.HorizontalCurve(
            some_no="S.3",
            kp_m=1000.0,
            easting_m=501000.0,
            northing_m=4400000.0,
        ),
    ]
    pts_3d = vpp.compute_plan_coordinates(pts, curves)
    assert pts_3d[0].plan_x_m == pytest.approx(0.0)
    assert pts_3d[0].plan_z_m == pytest.approx(0.0)
    assert pts_3d[1].plan_z_m is not None and abs(pts_3d[1].plan_z_m) > 50.0


def test_token_cleanliness_prefers_complete_callout_over_truncated() -> None:
    tok_full = sp_ocr.OcrToken(text="He/Hmin: 1.887,450", confidence=0.9, x0=0, y0=0, x1=100, y1=12)
    tok_trunc = sp_ocr.OcrToken(text="He/Hmin: 1.88", confidence=0.9, x0=0, y0=0, x1=80, y1=12)
    assert sp_ocr._token_cleanliness(tok_full) > sp_ocr._token_cleanliness(tok_trunc)


def test_commit_and_scene_preserve_wt_segments_and_plan_coords(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    payload = {
        "project_id": None,
        "project_name": "BOTAS Test 3D Kurp Projesi",
        "project_code": "TST-3D",
        "sections": [
            {
                "section_no": "K-01",
                "start_kp": "0+000",
                "end_kp": "1+000",
                "length_m": 1000.0,
                "outside_diameter_mm": 273.1,
                "wall_thickness_mm": 5.2,
                "design_pressure_bar": 68.0,
                "material_grade": "API-5L X46",
                "smys_mpa": 320.0,
                "profile_points": [
                    {"station_m": 0.0, "elevation_m": 100.0, "plan_x_m": 0.0, "plan_z_m": 0.0},
                    {
                        "station_m": 500.0,
                        "elevation_m": 120.0,
                        "plan_x_m": 480.0,
                        "plan_z_m": 140.0,
                    },
                    {"station_m": 1000.0, "elevation_m": 110.0, "plan_x_m": 960.0, "plan_z_m": 0.0},
                ],
                "wt_segments": [
                    {"start_kp_m": 0.0, "end_kp_m": 400.0, "wall_thickness_mm": 5.2},
                    {"start_kp_m": 400.0, "end_kp_m": 700.0, "wall_thickness_mm": 7.1},
                    {"start_kp_m": 700.0, "end_kp_m": 1000.0, "wall_thickness_mm": 5.2},
                ],
            }
        ],
    }
    resp = client.post("/api/projects/plan-profile/commit", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    proj_id = body["project"]["id"]
    sess_id = body["items"][0]["id"]

    sess_res = client.get(f"/api/sessions/{sess_id}", headers=headers)
    assert sess_res.status_code == 200
    sess_inputs = sess_res.json()["inputs"]
    assert len(sess_inputs["segments"]) == 3
    assert [s["wall_thickness_mm"] for s in sess_inputs["segments"]] == pytest.approx(
        [5.2, 7.1, 5.2]
    )

    scene_single = build_scene(sess_inputs)
    assert len(scene_single["plan_points"]) == 3
    assert len(scene_single["segments"]) == 3

    proj_scene_res = client.get(f"/api/projects/{proj_id}/scene", headers=headers)
    assert proj_scene_res.status_code == 200
    proj_scene = proj_scene_res.json()
    assert len(proj_scene["plan_points"]) == 3
    assert sorted({round(seg["wall_thickness_mm"], 1) for seg in proj_scene["segments"]}) == [
        5.2,
        7.1,
    ]


@pytest.mark.skipif(
    not (_TEST_SHEETS_DIR / "0-4000.pdf").exists(),
    reason="BOTAŞ reference PDF sheets not present on host",
)
def test_real_vector_alignment_sheet_0_4000() -> None:
    pdf_path = _TEST_SHEETS_DIR / "0-4000.pdf"
    with pdf_path.open("rb") as f:
        res = pp.scan_plan_profile_upload(file_name=pdf_path.name, stream=f)
    assert res["extraction_method"] == "pdf-vector-band"
    assert res["elevation_point_count"] >= 150
    assert res["horizontal_curves_count"] >= 4
    draft = res["draft_sections"][0]
    assert len(draft["wt_segments"]) >= 3
    assert any(
        pt.get("plan_x_m") is not None and abs(float(pt["plan_z_m"])) > 50.0
        for pt in draft["profile_points"]
    )


@pytest.mark.skipif(
    not (_TEST_SHEETS_DIR / "scan_gizem.yildizhan_2026-12-03-10-17-42.pdf").exists(),
    reason="Multi-page scanned PDF not present on host",
)
def test_multipage_scanned_pdf_not_hijacked_by_sideways_cad() -> None:
    pdf_path = _TEST_SHEETS_DIR / "scan_gizem.yildizhan_2026-12-03-10-17-42.pdf"
    assert (
        pp._extract_sideways_cad_plan_profile(
            str(pdf_path),
            safe_name=pdf_path.name,
            max_section_length_m=12_000.0,
            max_elevation_diff_m=None,
        )
        is None
    )
