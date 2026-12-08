from __future__ import annotations

import io

import ezdxf
import pytest
from app.services import plan_profile as pp


def _make_dxf_bytes(builder) -> bytes:
    doc = ezdxf.new("R2010")
    builder(doc.modelspace())
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def test_geology_and_some_signals_classify_as_detailed_plan_profile_with_zero_drafts() -> None:
    def _build(msp) -> None:
        msp.add_text("JEOLOJİK ETÜT BİLGİLERİ", dxfattribs={"insert": (-400, 600)})
        msp.add_text("KAZI SINIFI", dxfattribs={"insert": (-400, 400)})
        msp.add_text("ZEMİN ÖZGÜL DİRENCİ", dxfattribs={"insert": (-400, 200)})
        msp.add_text("SOME-1 KURP TABLOSU", dxfattribs={"insert": (-400, 800)})
        msp.add_text("ZEMİN KOTU", dxfattribs={"insert": (-400, -100)})
        msp.add_text("EĞİK MESAFE", dxfattribs={"insert": (-400, 0)})
        for idx in range(10):
            x = idx * 100.0
            msp.add_text(f"0+{idx * 100:03d}", dxfattribs={"insert": (x, 0.0)})
            msp.add_text(f"{500.0 + idx * 2:.2f}", dxfattribs={"insert": (x, -100.0)})

    payload = _make_dxf_bytes(_build)
    for mode in ("auto", "detailed_plan_profile"):
        res = pp.scan_plan_profile_upload(
            file_name="00_04.dxf",
            stream=io.BytesIO(payload),
            profile_mode=mode,
        )
        assert res["detected_sheet_kind"] == "detailed_plan_profile"
        assert res["recommended_commit_mode"] == "master_alignment_only"
        assert res["draft_sections"] == []
        assert res["section_count"] == 0
        assert res["min_kp"] == "0+000"
        assert res["max_kp"] == "0+900"
        assert res["elevation_point_count"] == 10
        assert "geology_or_excavation_band" in res["sheet_classification"]["plan_signals"]


def test_dxf_prefers_egik_mesafe_over_yatay_mesafe() -> None:
    def _build(msp) -> None:
        msp.add_text("ZEMİN KOTU", dxfattribs={"insert": (-300, -200)})
        msp.add_text("YATAY MESAFE", dxfattribs={"insert": (-300, 0)})
        msp.add_text("EĞİK MESAFE", dxfattribs={"insert": (-300, -100)})
        for idx in range(10):
            x = idx * 100.0
            # Yatay Mesafe: round 20m multiples (0+000 .. 0+180)
            msp.add_text(f"0+{idx * 20:03d}", dxfattribs={"insert": (x, 0.0)})
            # Eğik Mesafe: slightly longer due to slope (0+000 .. 0+198.5)
            em_m = round(idx * 22.05, 1)
            msp.add_text(f"0+{em_m:05.1f}", dxfattribs={"insert": (x, -100.0)})
            msp.add_text(f"{1000.0 + idx * 5:.2f}", dxfattribs={"insert": (x, -200.0)})

    payload = _make_dxf_bytes(_build)
    res = pp.scan_plan_profile_upload(
        file_name="slope_test.dxf",
        stream=io.BytesIO(payload),
        profile_mode="detailed_plan_profile",
    )
    assert res["min_kp"] == "0+000"
    assert res["max_kp"].startswith("0+198")


def test_false_positive_vertical_table_header_bolum_no_ignored() -> None:
    text = (
        "PLAN VE PROFİL PAFTASI\n"
        "JEOLOJİK ETÜT\n"
        "HİDROSTATİK TEST BÖLÜM NO\n"
        "50\n"
        "KP 0+000 1000.0\n"
        "KP 4+000 1050.0\n"
    )
    assert pp._extract_single_section_label(text, "BTE-TMK-KGZ-PL-MEC-DWG-0003.pdf") is None


def test_hydrotest_section_profile_mode_preserves_exact_kp_without_auto_split() -> None:
    def _build(msp) -> None:
        msp.add_text("HİDROSTATİK TEST PROFİLİ", dxfattribs={"insert": (-300, 400)})
        msp.add_text("SECTION 7", dxfattribs={"insert": (-300, 300)})
        msp.add_text(
            "Hs: 1200.0  He: 1250.0  Hmax: 1320.0  Hmin: 1180.0", dxfattribs={"insert": (0, 300)}
        )
        msp.add_text("ZEMİN KOTU", dxfattribs={"insert": (-300, -100)})
        # 18 km span (> 12 km max_section_length_m): must NOT be auto-split in hydrotest mode!
        for idx in range(10):
            x = idx * 200.0
            km = idx * 2000
            msp.add_text(f"{km // 1000}+{km % 1000:03d}", dxfattribs={"insert": (x, 0.0)})
            msp.add_text(f"{1200.0 + idx * 5:.2f}", dxfattribs={"insert": (x, -100.0)})

    payload = _make_dxf_bytes(_build)
    res = pp.scan_plan_profile_upload(
        file_name="Section_7.dxf",
        stream=io.BytesIO(payload),
        profile_mode="hydrotest_section_profile",
        max_section_length_m=12_000.0,
    )
    assert res["detected_sheet_kind"] == "hydrotest_section_profile"
    assert res["recommended_commit_mode"] == "create_sections"
    assert len(res["draft_sections"]) == 1
    assert res["draft_sections"][0]["start_kp"] == "0+000"
    assert res["draft_sections"][0]["end_kp"] == "18+000"


def test_hybrid_project_scene_keeps_master_alignment_and_overlays_sections(client, headers) -> None:
    # 1) Create project with 20 km Master Alignment and 0 sections
    master_points = [
        {"kp_m": float(i * 1000), "elevation_m": 1000.0 + (i % 5) * 10.0} for i in range(21)
    ]
    commit_resp = client.post(
        "/api/projects/plan-profile/commit",
        headers=headers,
        json={
            "project_name": "Hibrit 3D Test Hattı",
            "commit_mode": "master_alignment_only",
            "sections": [],
            "master_alignment": {
                "sheet_kind": "detailed_plan_profile",
                "source_files": ["00_04.DWG", "04_08.DWG", "08_12.DWG", "12_16.DWG", "16_20.DWG"],
                "min_kp_m": 0.0,
                "max_kp_m": 20000.0,
                "pipe_meta": {
                    "outside_diameter_mm": 1219.2,
                    "wall_thickness_mm": 14.3,
                    "material_grade": "X65",
                },
                "profile_points": master_points,
                "wt_segments": [],
                "landmarks": [],
            },
        },
    )
    assert commit_resp.status_code in (200, 201)
    project_id = commit_resp.json()["project_id"]

    # Initially 0 sections -> preview shows full 20 km line
    scene0 = client.get(f"/api/projects/{project_id}/scene", headers=headers).json()
    assert scene0["section_count"] == 0
    assert scene0["total_length_m"] == pytest.approx(20000.0)
    assert scene0["master_alignment_preview"] is True

    # 2) Add first test report (BÖLÜM 2: KP 5+000 – 12+000) -> full 20 km line must stay visible!
    s2 = client.post(
        "/api/sessions",
        headers=headers,
        json={
            "project_id": project_id,
            "name": "BÖLÜM 2",
            "inputs": {
                "section_meta": {"section_no": "BÖLÜM 2", "start_kp": "5+000", "end_kp": "12+000"},
                "geometry": {
                    "length_m": 7000.0,
                    "outside_diameter_mm": 1219.2,
                    "wall_thickness_mm": 14.3,
                },
                "section_profile": {"start_elevation_m": 1000.0, "end_elevation_m": 1020.0},
            },
        },
    )
    assert s2.status_code in (200, 201)

    scene1 = client.get(f"/api/projects/{project_id}/scene", headers=headers).json()
    assert scene1["master_alignment_overlay"] is True
    assert scene1["total_length_m"] == pytest.approx(20000.0)
    assert scene1["start_kp_m"] == pytest.approx(0.0)
    assert scene1["section_count"] == 1
    pending_segs = [seg for seg in scene1["segments"] if seg.get("section_id") == "master-pending"]
    assert len(pending_segs) == 2
    assert pending_segs[0]["start_m"] == pytest.approx(0.0)
    assert pending_segs[0]["end_m"] == pytest.approx(5000.0)
    assert pending_segs[1]["start_m"] == pytest.approx(12000.0)
    assert pending_segs[1]["end_m"] == pytest.approx(20000.0)
    cov1 = scene1["master_coverage"]
    assert cov1["coverage_pct"] == pytest.approx(35.0)
    assert cov1["complete"] is False

    # 3) Add remaining sections (BÖLÜM 1: 0+000–5+000, BÖLÜM 3: 12+000–20+000) -> 100% complete!
    for sec_no, skp, ekp, ln in [
        ("BÖLÜM 1", "0+000", "5+000", 5000.0),
        ("BÖLÜM 3", "12+000", "20+000", 8000.0),
    ]:
        resp = client.post(
            "/api/sessions",
            headers=headers,
            json={
                "project_id": project_id,
                "name": sec_no,
                "inputs": {
                    "section_meta": {"section_no": sec_no, "start_kp": skp, "end_kp": ekp},
                    "geometry": {
                        "length_m": ln,
                        "outside_diameter_mm": 1219.2,
                        "wall_thickness_mm": 14.3,
                    },
                    "section_profile": {"start_elevation_m": 1000.0, "end_elevation_m": 1020.0},
                },
            },
        )
        assert resp.status_code in (200, 201)

    scene_full = client.get(f"/api/projects/{project_id}/scene", headers=headers).json()
    cov_full = scene_full["master_coverage"]
    assert cov_full["coverage_pct"] == pytest.approx(100.0)
    assert cov_full["uncovered_spans"] == []
    assert cov_full["start_kp_matched"] is True
    assert cov_full["end_kp_matched"] is True
    assert cov_full["complete"] is True


@pytest.mark.parametrize("mode", ["auto", "hydrotest_section_profile"])
def test_multipage_hydrotest_text_fallback_preserves_all_sections(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """When scanned_profile_ocr returns None, per-page OCR text must still yield all 11 sections."""
    from types import SimpleNamespace

    section_specs = [
        (13, "31+138,40", "33+773,76", "2.037,330", "2.104,516", "1.941,930", "5,20 mm"),
        (14, "33+773,76", "34+499,04", "1.941,930", "2.150,230", "1.941,930", "5,20 mm"),
        (15, "34+499,04", "36+218,29", "2.150,230", "2.275,052", "2.065,050", "5,20 mm"),
        (16, "36+218,29", "37+177,85", "2.065,050", "2.065,216", "1.855,220", "5,20 mm"),
        (17, "37+177,85", "37+881,80", "1.855,220", "1.855,220", "1.725,376", "6,40 mm"),
    ]
    fake_pages = [
        SimpleNamespace(
            page_number=idx + 1,
            source="ocr",
            text=(
                f"HİZAN İLÇESİ DOĞAL GAZ BORU HATLARI YAPIM İŞİ PROJESİ\n"
                f"EM: {skp} & EM: {ekp}\n"
                f"HİDROSTATİK TEST AKTİVİTESİ PROFİLİ\n"
                f"SECTION {sec_no}\n"
                f"Hs: {hs}\nHmax: {hmax}\nHmin: {hmin}\n"
                f"{wt}\n"
                f"BOTAŞ SETYOL DWG BORU PROFİLİ\n"
            ),
        )
        for idx, (sec_no, skp, ekp, hs, hmax, hmin, wt) in enumerate(section_specs)
    ]

    monkeypatch.setattr(pp, "_extract_pdf_text_fitz", lambda _p: None)
    monkeypatch.setattr(pp, "_extract_sideways_cad_plan_profile", lambda *a, **kw: None)
    monkeypatch.setattr(pp, "_extract_cad_plan_profile", lambda *a, **kw: None)
    monkeypatch.setattr(pp, "_try_scanned_profile_fallback", lambda *a, **kw: None)
    monkeypatch.setattr(pp, "_DEFAULT_EXTRACT_TEXT", lambda _p: fake_pages)
    monkeypatch.setattr(pp, "extract_text", lambda _p: fake_pages)

    res = pp.scan_plan_profile_upload(
        file_name="scan_hizan_sections.pdf",
        stream=io.BytesIO(b"%PDF-1.4\n%%EOF"),
        profile_mode=mode,
    )
    assert res["detected_sheet_kind"] == "hydrotest_section_profile"
    assert res["strategy"] == "explicit"
    drafts = res["draft_sections"]
    assert len(drafts) == len(section_specs)
    assert [d["section_no"] for d in drafts] == [f"BÖLÜM {s[0]}" for s in section_specs]
    assert drafts[0]["start_m"] == pytest.approx(31138.4, abs=0.2)
    assert drafts[0]["end_m"] == pytest.approx(33773.76, abs=0.2)
    assert drafts[-1]["end_m"] == pytest.approx(37881.8, abs=0.2)
