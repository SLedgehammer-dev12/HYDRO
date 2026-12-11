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
    assert res["detected_sheet_kind"] == "detailed_plan_profile"
    assert res["recommended_commit_mode"] == "master_alignment_only"
    assert res["draft_sections"] == []
    assert res["elevation_point_count"] >= 150
    assert res["horizontal_curves_count"] >= 4
    assert len(res["wt_segments"]) >= 3
    assert any(
        pt.get("plan_x_m") is not None and abs(float(pt["plan_z_m"])) > 50.0
        for pt in res["profile_points"]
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


@pytest.mark.skipif(
    not (_TEST_SHEETS_DIR / "0-4000.pdf").exists()
    or not (_TEST_SHEETS_DIR / "scan_gizem.yildizhan_2026-12-03-10-17-42.pdf").exists(),
    reason="Reference test_sheets PDFs not present on host",
)
def test_pypdfium2_fallbacks_without_fitz(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "fitz", None)

    scan_pdf = _TEST_SHEETS_DIR / "scan_gizem.yildizhan_2026-12-03-10-17-42.pdf"
    images = list(sp_ocr._iter_pdf_page_images(str(scan_pdf), dpi=100, max_pages=1))
    assert len(images) == 1
    page_idx, img = images[0]
    assert page_idx == 0
    assert img.width > 500 and img.height > 500

    vec_pdf = _TEST_SHEETS_DIR / "0-4000.pdf"
    vec_res = vpp.parse_vector_profile_pdf(str(vec_pdf))
    assert vec_res is not None
    assert len(vec_res.points) >= 150
    assert len(vec_res.wt_segments) >= 3
    assert len(vec_res.horizontal_curves) >= 4


def test_build_scanned_profile_response_partial_kp_recovery() -> None:
    sections = [
        sp_ocr.ScannedProfileResult(
            filename="page1.pdf",
            parser_mode="hydrotest_section_profile",
            section_name="BÖLÜM 13",
            start_kp_m=24000.0,
            end_kp_m=25500.0,
            od_mm=406.4,
            material_grade="API-5L X52",
            smys_mpa=360.0,
            points=[
                sp_ocr.ProfilePoint(kp_m=24000.0, ground_elev_m=100.0),
                sp_ocr.ProfilePoint(kp_m=25500.0, ground_elev_m=120.0),
            ],
        ),
        sp_ocr.ScannedProfileResult(
            filename="page2.pdf",
            parser_mode="hydrotest_section_profile",
            section_name="BÖLÜM 14",
            start_kp_m=None,
            end_kp_m=None,
            od_mm=406.4,
            points=[
                sp_ocr.ProfilePoint(kp_m=25500.0, ground_elev_m=120.0),
                sp_ocr.ProfilePoint(kp_m=26250.0, ground_elev_m=135.0),
                sp_ocr.ProfilePoint(kp_m=27000.0, ground_elev_m=110.0),
            ],
        ),
        sp_ocr.ScannedProfileResult(
            filename="page3.pdf",
            parser_mode="hydrotest_section_profile",
            section_name="BÖLÜM 15",
            start_kp_m=27000.0,
            end_kp_m=28500.0,
            od_mm=406.4,
            points=[
                sp_ocr.ProfilePoint(kp_m=27000.0, ground_elev_m=110.0),
                sp_ocr.ProfilePoint(kp_m=28500.0, ground_elev_m=105.0),
            ],
        ),
    ]
    res = pp._build_scanned_profile_response(
        sections,
        max_section_length_m=12_000.0,
        max_elevation_diff_m=None,
        pipe_meta_fallback={
            "outside_diameter_mm": 406.4,
            "wall_thickness_mm": 8.74,
            "design_pressure_bar": None,
            "material_grade": "API-5L X52",
            "smys_mpa": 360.0,
        },
        file_name="partial_test.pdf",
        fallback_text="",
        extraction_method="ocr-hydrotest-profile",
    )
    assert res is not None
    assert res["strategy"] == "explicit"
    assert len(res["draft_sections"]) == 3
    assert res["draft_sections"][1]["start_kp"] == "25+500"
    assert res["draft_sections"][1]["end_kp"] == "27+000"
    pp._warn_missing_design_pressure(res, profile_mode="auto")
    assert res["detected_sheet_kind"] == "hydrotest_section_profile"
    assert res["recommended_commit_mode"] == "create_sections"


def test_mod1_master_alignment_scene_and_dossier_slicing_validation(
    client: TestClient,
    headers: dict[str, str],
) -> None:
    commit_payload = {
        "project_id": None,
        "project_name": "Mod1 Master Alignment Test",
        "project_code": "MOD1-TST",
        "commit_mode": "master_alignment_only",
        "sections": [],
        "master_alignment": {
            "sheet_kind": "detailed_plan_profile",
            "source_files": ["0-4000.pdf"],
            "min_kp_m": 0.0,
            "max_kp_m": 4000.0,
            "pipe_meta": {
                "outside_diameter_mm": 609.6,
                "wall_thickness_mm": 7.92,
                "design_pressure_bar": 75.0,
                "material_grade": "API-5L X60",
                "smys_mpa": 415.0,
            },
            "profile_points": [
                {"kp_m": 0.0, "elevation_m": 100.0, "plan_x_m": 0.0, "plan_z_m": 0.0},
                {"kp_m": 1000.0, "elevation_m": 120.0, "plan_x_m": 1000.0, "plan_z_m": 0.0},
                {"kp_m": 2000.0, "elevation_m": 150.0, "plan_x_m": 1950.0, "plan_z_m": 180.0},
                {"kp_m": 3000.0, "elevation_m": 110.0, "plan_x_m": 2900.0, "plan_z_m": 260.0},
                {"kp_m": 4000.0, "elevation_m": 130.0, "plan_x_m": 3900.0, "plan_z_m": 260.0},
            ],
            "wt_segments": [
                {"start_kp_m": 0.0, "end_kp_m": 2000.0, "wall_thickness_mm": 7.92},
                {"start_kp_m": 2000.0, "end_kp_m": 4000.0, "wall_thickness_mm": 9.52},
            ],
            "landmarks": [
                {
                    "kp_m": 1500.0,
                    "kp": "1+500",
                    "kind": "crossing",
                    "label": "Karayolu Geçişi",
                    "elevation_m": 135.0,
                },
                {
                    "kp_m": 2500.0,
                    "kp": "2+500",
                    "kind": "river",
                    "label": "Dere Geçişi",
                    "elevation_m": 130.0,
                },
            ],
        },
    }
    res = client.post("/api/projects/plan-profile/commit", json=commit_payload, headers=headers)
    assert res.status_code == 201, res.text
    commit_data = res.json()
    assert commit_data["created_count"] == 0
    assert commit_data["master_alignment_saved"] is True
    proj_id = commit_data["project"]["id"]

    scene_res = client.get(f"/api/projects/{proj_id}/scene", headers=headers)
    assert scene_res.status_code == 200, scene_res.text
    scene = scene_res.json()
    assert scene["section_count"] == 0
    assert scene["master_alignment_preview"] is True
    assert len(scene["profile_points"]) == 5
    assert len(scene["plan_points"]) == 5
    assert [round(seg["wt_mm"], 2) for seg in scene["segments"]] == pytest.approx([7.92, 9.52])
    assert len(scene["landmarks"]) == 2

    # Now create a session in DB matching KP 1+000..2+500 and test dossier slicing & tolerances
    from app import db as app_db
    from app.core.security import workspace_hash
    from app.core.timeutil import utcnow
    from app.models import HydroSession
    from app.services import dossier as dossier_service
    from app.services.projects import new_uuid

    ws_hash = workspace_hash(headers["X-Session-ID"])
    factory = app_db.get_sessionmaker()
    with factory() as sdb:
        # 1) Exact match inside master alignment bounds (1+000 .. 2+500)
        sess = HydroSession(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            project_id=proj_id,
            name="BÖLÜM 1",
            status="active",
            revision=1,
            inputs={
                "geometry": {
                    "outside_diameter_mm": 609.6,
                    "wall_thickness_mm": 7.92,
                    "length_m": 1500.0,
                },
                "section_meta": {"section_no": "BÖLÜM 1", "start_kp": "1+000", "end_kp": "2+500"},
                "section_profile": {},
            },
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        sdb.add(sess)
        sdb.flush()

        inputs_ok: dict = dict(sess.inputs)
        findings_ok = dossier_service._apply_master_alignment_and_validate(
            sdb,
            sess,
            inputs_ok,
            merged_header={
                "start_kp": "1+000",
                "end_kp": "2+500",
                "lowest_elevation_m": 120.0,
                "highest_elevation_m": 150.0,
            },
            header_hint={
                "start_kp": "1+000",
                "end_kp": "2+500",
                "lowest_elevation_m": 120.0,
                "highest_elevation_m": 150.0,
            },
            filled_by_code={},
        )
        assert findings_ok == []
        assert inputs_ok["alignment_check"]["status"] == "ok"
        assert len(inputs_ok["profile_points"]) >= 3
        assert any(pt.get("plan_x_m") is not None for pt in inputs_ok["profile_points"])
        assert [round(s["wall_thickness_mm"], 2) for s in inputs_ok["segments"]] == pytest.approx(
            [7.92, 9.52]
        )
        assert any(lm["label"] == "Karayolu Geçişi" for lm in inputs_ok["landmarks"])

        # 2) KP warning (>5m) + elevation warning (>2m)
        inputs_warn: dict = dict(sess.inputs)
        findings_warn = dossier_service._apply_master_alignment_and_validate(
            sdb,
            sess,
            inputs_warn,
            merged_header={"start_kp": "1+010", "end_kp": "2+500"},
            header_hint={"start_kp": "1+010", "end_kp": "2+500", "lowest_elevation_m": 124.0},
            filled_by_code={},
        )
        codes_warn = {f["code"]: f["status"] for f in findings_warn}
        assert codes_warn.get("alignment_kp_mismatch") == "warning"
        assert codes_warn.get("alignment_elev_mismatch") == "warning"

        # 3) KP fail (>25m) + elevation fail (>10m)
        inputs_fail: dict = dict(sess.inputs)
        findings_fail = dossier_service._apply_master_alignment_and_validate(
            sdb,
            sess,
            inputs_fail,
            merged_header={"start_kp": "1+040", "end_kp": "2+500"},
            header_hint={"start_kp": "1+040", "end_kp": "2+500", "lowest_elevation_m": 136.0},
            filled_by_code={},
        )
        codes_fail = {f["code"]: f["status"] for f in findings_fail}
        assert codes_fail.get("alignment_kp_mismatch") == "failed"
        assert codes_fail.get("alignment_elev_mismatch") == "failed"

        # 4) Out of range KP (5+000..6+000 vs 0+000..4+000)
        sess_oor = HydroSession(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            project_id=proj_id,
            name="BÖLÜM OOR",
            status="active",
            revision=1,
            inputs={
                "section_meta": {"section_no": "BÖLÜM OOR", "start_kp": "5+000", "end_kp": "6+000"}
            },
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        inputs_oor: dict = dict(sess_oor.inputs)
        findings_oor = dossier_service._apply_master_alignment_and_validate(
            sdb,
            sess_oor,
            inputs_oor,
            merged_header={"start_kp": "5+000", "end_kp": "6+000"},
            header_hint={"start_kp": "5+000", "end_kp": "6+000"},
            filled_by_code={},
        )
        assert any(
            f["code"] == "alignment_out_of_range" and f["status"] == "failed" for f in findings_oor
        )


def test_scanned_and_vector_responses_prefer_pipe_elevation_and_dxf_boru_band(
    tmp_path: Path,
) -> None:
    # 1) _build_scanned_profile_response prefers pipe_elev_m over ground_elev_m
    scanned_res = sp_ocr.ScannedProfileResult(
        filename="sec1.pdf",
        parser_mode="ocr_hydrotest_profile",
        section_name="BÖLÜM 1",
        start_kp_m=0.0,
        end_kp_m=1000.0,
        points=[
            sp_ocr.ProfilePoint(kp_m=0.0, ground_elev_m=100.0, pipe_elev_m=98.5),
            sp_ocr.ProfilePoint(kp_m=500.0, ground_elev_m=120.0, pipe_elev_m=118.2),
            sp_ocr.ProfilePoint(kp_m=1000.0, ground_elev_m=110.0, pipe_elev_m=None),
        ],
    )
    built_scanned = pp._build_scanned_profile_response(
        [scanned_res],
        max_section_length_m=12_000.0,
        max_elevation_diff_m=None,
        pipe_meta_fallback={},
        file_name="sec1.pdf",
        fallback_text="",
        extraction_method="ocr-hydrotest-profile",
    )
    assert built_scanned is not None
    assert built_scanned["profile_points"][0]["elevation_m"] == pytest.approx(98.5)
    assert built_scanned["profile_points"][1]["elevation_m"] == pytest.approx(118.2)
    assert built_scanned["profile_points"][2]["elevation_m"] == pytest.approx(110.0)

    # 2) _build_vector_profile_response prefers pipe_elev_m over ground_elev_m
    vec_pts = [
        vpp.VectorPoint3D(kp_m=float(i * 250), ground_elev_m=200.0, pipe_elev_m=197.8)
        for i in range(5)
    ]
    vec_res = vpp.VectorProfileResult(points=vec_pts)
    built_vec = pp._build_vector_band_response(
        vec_res,
        text_parsed={},
        full_text="",
        max_section_length_m=12_000.0,
        max_elevation_diff_m=None,
        file_name="vec.pdf",
    )
    assert built_vec is not None
    assert built_vec["profile_points"][0]["elevation_m"] == pytest.approx(197.8)

    # 3) DXF parser prefers BORU ÜST KOTU over ZEMİN KOTU when both bands exist
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("BORU ÜST KOTU", dxfattribs={"insert": (-300, -100)})
    msp.add_text("ZEMİN KOTU", dxfattribs={"insert": (-300, -250)})
    for i in range(12):
        x = float(i * 100)
        msp.add_text(f"{i}+000", dxfattribs={"insert": (x, 0.0)})
        msp.add_text(f"{150.0 + i:.2f}", dxfattribs={"insert": (x, -100.0)})
        msp.add_text(f"{152.0 + i:.2f}", dxfattribs={"insert": (x, -250.0)})
    dxf_path = tmp_path / "boru_vs_zemin.dxf"
    doc.saveas(str(dxf_path))
    parsed_dxf = pp.scan_plan_profile_staged_file(
        tmp_path=str(dxf_path),
        safe_name="boru_vs_zemin.dxf",
        ext=".dxf",
        unlink_staged=False,
    )
    assert parsed_dxf["profile_points"][0]["elevation_m"] == pytest.approx(150.0)
    assert parsed_dxf["profile_points"][-1]["elevation_m"] == pytest.approx(161.0)


def test_vector_extract_profile_single_elevation_band_populates_pipe_elev_m() -> None:
    words = []
    for i in range(6):
        x0 = 100.0 + i * 100.0
        words.append((x0, 100.0, x0 + 30.0, 112.0, f"{i}+000", 0, 0, 0))
        words.append((x0, 160.0, x0 + 30.0, 172.0, f"{140.0 + i:.2f}", 0, 1, 0))
    pts = vpp._extract_vector_text_bands_from_words(words, "single_vec.pdf")
    assert len(pts) == 6
    for pt in pts:
        assert pt.pipe_elev_m is not None
        assert pt.pipe_elev_m == pytest.approx(pt.ground_elev_m)
