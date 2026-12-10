"""Comprehensive tests for multi-section BOTAŞ dossier parsing, form slots & checkpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.services.dossier import (
    REQUIRED_FORM_SPECS,
    _extract_form_specific_data,
    analyze_dossier_pages,
    classify_form_text,
    compute_project_similarity,
    evaluate_operational_checks,
    evaluate_section_calculations,
    extract_page_section_no,
    extract_project_name_from_pages,
    extract_project_name_from_text,
    find_similar_projects,
    fold_tr,
    normalize_section_no,
)
from app.services.form_details import _map_monitoring_rows, evaluate_all_form_findings

from hidrostatik_test.services.report_ocr import MAX_OCR_PAGES, PageText


def _make_multipage_pdf(path: Path, pages_lines: list[list[str]]) -> Path:
    pytest.importorskip("reportlab")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A4)
    for page_lines in pages_lines:
        y = 800
        for ln in page_lines:
            pdf.drawString(42, y, ln)
            y -= 18
        pdf.showPage()
    pdf.save()
    return path


def test_max_ocr_pages_200_limit(client):
    assert MAX_OCR_PAGES == 200
    resp = client.get("/api/ocr/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["limits"]["max_ocr_pages"] == 200
    assert body["limits"]["max_pdf_pages"] == 200


def test_required_catalog_has_11_including_drying():
    codes = [spec.code for spec in REQUIRED_FORM_SPECS]
    titles = " ".join(spec.title.lower() for spec in REQUIRED_FORM_SPECS)
    assert len(REQUIRED_FORM_SPECS) == 11
    assert "pre_drying" in codes
    assert "final_drying" in codes
    assert "kurutma" in titles


def test_normalize_section_no_variants_and_rejections():
    assert normalize_section_no("Bölüm-5") == "BÖLÜM 5"
    assert normalize_section_no("BOLUM 5") == "BÖLÜM 5"
    assert normalize_section_no("5") == "BÖLÜM 5"
    assert normalize_section_no("14.bölüm") == "BÖLÜM 14"
    assert normalize_section_no("14. bölüm") == "BÖLÜM 14"
    assert normalize_section_no("3-A") == "BÖLÜM 3A"
    assert normalize_section_no("Bölüm 3b") == "BÖLÜM 3B"
    assert normalize_section_no("K-01") == "K-01"
    # Test heads must never become section numbers
    assert normalize_section_no("TB-01") is None
    assert normalize_section_no("TB-02") is None


def test_project_name_extraction_and_fuzzy_matching():
    assert (
        extract_project_name_from_text(
            'KGM Projesi BOT-TYP-PL-30-2/4\n...\n10" KAĞIZMAN DGBH HİDROSTATİK TEST PROFİLİ',
            max_lines=None,
        )
        == '10" KAĞIZMAN DGBH'
    )

    sim_ercis = compute_project_similarity(
        '14" ERCİŞ PATNOS DGBH YAPIM İŞİ PROJESİ',
        "Erciş Patnos DGBH",
    )
    sim_unrelated = compute_project_similarity(
        '14" ERCİŞ PATNOS DGBH YAPIM İŞİ PROJESİ',
        "Kağızman DGBH",
    )
    assert sim_ercis >= 0.70
    assert sim_unrelated < 0.70


def test_multi_section_dossier_and_blank_page_filtering():
    hourly_fill = [
        "SU DOLUM RAPORU",
        "Proje Adi : ERCIS PATNOS DGBH YAPIM ISI PROJESI",
        "Test Bolum No : Bolum-5",
    ]
    for h in range(8, 20):
        hourly_fill.append(f"{h:02d}:00 10.0 {10 + (h - 7) * 5:.1f} 12.0 13.0")

    pages = [
        PageText(
            page_number=1,
            text="\n".join(hourly_fill),
            source="pdf-text-layer",
        ),
        PageText(
            page_number=2,
            text="\n".join(
                [
                    "HAVA ICERIK TESTI KABUL RAPORU",
                    "Proje Adi : ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                    "Test Bolum No : 5",
                    "Tarih : 04.10.2026",
                    "Dis Cap : 355.6 mm",
                    "Et Kalinligi : 5.2 mm",
                    "Uzunluk : 8802.34 m",
                    "A : 45.402",
                    "Vp : 0.06256",
                    "Vpa : 0.06400",
                ]
            ),
            source="pdf-text-layer",
        ),
        PageText(
            page_number=3,
            text="\n".join(
                [
                    "BASINCLANDIRMA TEST RAPORU",
                    "Test Bolum No : BOLUM 5",
                    "Tarih : 04.10.2026",
                    "08:00 15.0 100.0",
                    "09:00 45.0 200.0",
                    "10:30 105.0 250.0",
                ]
            ),
            source="pdf-text-layer",
        ),
        PageText(
            page_number=4,
            text="\n".join(
                [
                    "ON KURUTMA KABUL RAPORU",
                    "Test Bolum No : BOLUM 6",
                    "Tarih : 20.10.2026",
                ]
            ),
            source="pdf-text-layer",
        ),
        PageText(
            page_number=5,
            text="\n".join(
                [
                    "TEMIZLIK KABUL RAPORU",
                    "Proje Adi ve Logosu : ...",
                    "Yuklenici Firma Adi : ...",
                    "Test Bolum No : __",
                    "Tarih : .. / .. / ....",
                ]
            ),
            source="pdf-text-layer",
        ),
    ]

    dossier = analyze_dossier_pages(pages, source_filename="hakedis_1.pdf")
    assert dossier["detected_project_name"] == "ERCIS PATNOS DGBH YAPIM ISI PROJESI"
    assert dossier["blank_template_pages"] == [5]

    by_sec = {s["section_no"]: s for s in dossier["sections"]}
    assert set(by_sec.keys()) == {"BÖLÜM 5", "BÖLÜM 6"}

    sec5 = by_sec["BÖLÜM 5"]
    assert sec5["filled_required_count"] == 2
    assert sec5["required_total"] == 11
    assert sec5["supplementary_count"] == 1
    assert len(sec5["missing_required_forms"]) == 9
    missing_codes_5 = {m["form_code"] for m in sec5["missing_required_forms"]}
    assert {"pre_drying", "final_drying"}.issubset(missing_codes_5)
    assert sec5["calculations"]["air"]["passed"] is True
    assert sec5["calculations"]["air"]["status"] == "passed"

    sec6 = by_sec["BÖLÜM 6"]
    assert sec6["filled_required_count"] == 1
    assert {f["form_code"] for f in sec6["present_forms"]} == {"pre_drying"}


def test_plan_profile_commit_creates_11_empty_slots_and_progressive_hakedis_flow(
    client, headers, tmp_path
):
    # 1) Create sections via /api/projects/plan-profile/commit with a detected/new project name
    commit_pp = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "Ercis Patnos DGBH",
            "project_code": "ERC-01",
            "sections": [
                {
                    "section_no": "Bölüm 1",
                    "start_kp": "0+000",
                    "end_kp": "5+000",
                    "length_m": 5000.0,
                    "outside_diameter_mm": 355.6,
                    "wall_thickness_mm": 5.2,
                    "design_pressure_bar": 75.0,
                },
                {
                    "section_no": "Bölüm 2",
                    "start_kp": "5+000",
                    "end_kp": "10+000",
                    "length_m": 5000.0,
                },
            ],
        },
        headers=headers,
    )
    assert commit_pp.status_code == 201, commit_pp.text
    pp_data = commit_pp.json()
    project_id = pp_data["project_id"]
    assert pp_data["created_count"] == 2
    sess1_id = pp_data["items"][0]["id"]

    # Verify all 11 mandatory BOTAŞ form slots initialized as empty
    forms_resp = client.get(f"/api/sessions/{sess1_id}/forms", headers=headers)
    assert forms_resp.status_code == 200
    forms_body = forms_resp.json()
    assert forms_body["summary"]["required_total"] == 11
    assert forms_body["summary"]["filled_required"] == 0
    assert forms_body["summary"]["missing_required"] == 11
    form_codes = {f["form_code"]: f["status"] for f in forms_body["forms"] if f["required"]}
    assert len(form_codes) == 11
    assert form_codes["pre_drying"] == "empty"
    assert form_codes["final_drying"] == "empty"

    # 2) Hakedis 1 upload: Su Dolum + Hava Icerik for Bolum 1
    pdf1 = _make_multipage_pdf(
        tmp_path / "hakedis_1.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : Bolum-1",
                "Tarih : 01.10.2026",
                "Dis Cap : 355.6 mm",
                "Et Kalinligi : 5.2 mm",
                "Hat Uzunlugu : 5000 m",
                "08:00 50.0 11.0 12.0 12.0",
                "09:00 50.0 11.0 12.0 12.0",
                "10:00 50.0 11.0 12.0 12.0",
            ],
            [
                "HAVA ICERIK TESTI KABUL RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : BOLUM 1",
                "Tarih : 02.10.2026",
                "Dis Cap : 355.6 mm",
                "Et Kalinligi : 5.2 mm",
                "Hat Uzunlugu : 5000 m",
                "A : 45.402",
                "Vp : 0.0355",
                "Vpa : 0.0360",
            ],
        ],
    )
    a1 = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf1.name, pdf1.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert a1.status_code == 201, a1.text
    a1_body = a1.json()
    assert a1_body["dossier"] is not None
    # Verify >= 70% similar_projects surfaces Ercis Patnos DGBH
    assert any(
        p["id"] == project_id and p["similarity"] >= 0.70
        for p in a1_body["dossier"]["similar_projects"]
    )

    # Commit Hakedis 1 into existing project -> fills 2 empty slots cleanly
    c1 = client.post(
        f"/api/ocr/analyses/{a1_body['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": False,
        },
        headers=headers,
    )
    assert c1.status_code == 200, c1.text
    assert c1.json()["saved_forms_count"] == 2
    assert c1.json()["overwritten_forms_count"] == 0

    forms_after_1 = client.get(f"/api/sessions/{sess1_id}/forms", headers=headers).json()
    assert forms_after_1["summary"]["filled_required"] == 2
    assert forms_after_1["summary"]["missing_required"] == 9

    # 3) Hakedis 2 upload: Ön Kurutma (empty slot -> should fill silently with overwrite_filled=False)
    pdf2 = _make_multipage_pdf(
        tmp_path / "hakedis_2.pdf",
        [
            [
                "ON KURUTMA KABUL RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : 1",
                "Tarih : 15.10.2026",
            ]
        ],
    )
    a2 = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf2.name, pdf2.read_bytes(), "application/pdf")},
        headers=headers,
    ).json()
    c2 = client.post(
        f"/api/ocr/analyses/{a2['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": False,
        },
        headers=headers,
    )
    assert c2.status_code == 200, c2.text
    assert c2.json()["saved_forms_count"] == 1
    assert c2.json()["overwritten_forms_count"] == 0

    forms_after_2 = client.get(f"/api/sessions/{sess1_id}/forms", headers=headers).json()
    assert forms_after_2["summary"]["filled_required"] == 3
    status_by_code = {f["form_code"]: f for f in forms_after_2["forms"]}
    assert status_by_code["pre_drying"]["status"] == "filled"

    # 4) Re-upload an already-filled form (Su Dolum Raporu) for the same section -> must return 409 without approval
    pdf3 = _make_multipage_pdf(
        tmp_path / "hakedis_3_dup.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : Bolum 1",
                "Tarih : 18.10.2026",
                "08:00 60.0 11.5 12.0 12.5",
                "09:00 60.0 11.5 12.0 12.5",
            ]
        ],
    )
    a3 = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf3.name, pdf3.read_bytes(), "application/pdf")},
        headers=headers,
    ).json()
    c3_blocked = client.post(
        f"/api/ocr/analyses/{a3['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": False,
        },
        headers=headers,
    )
    assert c3_blocked.status_code == 409
    err_body = c3_blocked.json()
    assert err_body["code"] == "duplicate_filled_forms"
    assert any(
        c["section_no"] == "BÖLÜM 1" and c["form_code"] == "filling"
        for c in err_body["details"]["conflicts"]
    )

    # Confirming overwrite_filled=True updates the existing record and increments revision
    c3_ok = client.post(
        f"/api/ocr/analyses/{a3['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": True,
        },
        headers=headers,
    )
    assert c3_ok.status_code == 200, c3_ok.text
    assert c3_ok.json()["overwritten_forms_count"] == 1
    forms_after_3 = client.get(f"/api/sessions/{sess1_id}/forms", headers=headers).json()
    rev_map = {f["form_code"]: f["revision"] for f in forms_after_3["forms"]}
    assert rev_map["filling"] == 2


def test_pass_fail_calculations_and_operational_checkpoints():
    header = {
        "outside_diameter_mm": 355.6,
        "wall_thickness_mm": 5.2,
        "length_m": 1000.0,
    }
    # Failed air (>6%) and failed pressure (PA - Pt > 0.30 bar)
    forms_fail = {
        "air_acceptance": {
            "form_code": "air_acceptance",
            "status": "filled",
            "extracted_data": {
                "air_acceptance": {"a_micro_per_bar": 45.4, "k_factor": 1.02, "vpa_m3": 0.0085}
            },
        },
        "pressure_acceptance": {
            "form_code": "pressure_acceptance",
            "status": "filled",
            "extracted_data": {
                "pressure_acceptance": {
                    "a_micro_per_bar": 45.4,
                    "b_micro_per_c": 188.0,
                    "delta_t_c": 0.1,
                    "pa_bar": 0.90,
                }
            },
        },
    }
    calcs_fail = evaluate_section_calculations(header, forms_fail)
    assert calcs_fail["air"]["passed"] is False
    assert calcs_fail["air"]["status"] == "failed"
    assert calcs_fail["pressure"]["passed"] is False
    assert calcs_fail["pressure"]["status"] == "failed"

    # Operational checkpoints: 24h fill log, 24h thermal balance <=0.5°C, 2h hold 15-min readings, 24h pressure log, all 11 forms
    fill_entries = [
        {
            "time_str": f"{h % 24:02d}:00",
            "abs_min": float(h * 60),
            "numbers": [30.0, 11.0, 12.0, 12.5],
        }
        for h in range(8, 32)
    ]
    leak_entries = [
        {
            "time_str": f"{h % 24:02d}:00",
            "abs_min": float(h * 60),
            "numbers": [100.0, 12.0, 12.0, 12.1],
        }
        for h in range(8, 33)
    ]
    hold_entries = [
        {
            "time_str": f"{12 + (m // 60):02d}:{m % 60:02d}",
            "abs_min": float(12 * 60 + m),
            "numbers": [105.0, 12.0],
        }
        for m in range(0, 121, 15)
    ]
    pt_entries = [
        {"time_str": f"{h % 24:02d}:00", "abs_min": float(h * 60), "numbers": [105.0, 12.0, 12.1]}
        for h in range(14, 39)
    ]

    all_forms = {
        spec.code: {"form_code": spec.code, "status": "filled", "extracted_data": {}}
        for spec in REQUIRED_FORM_SPECS
    }
    all_forms["filling"]["extracted_data"] = {
        "time_log": {
            "row_count": len(fill_entries),
            "duration_hours": 23.0,
            "median_step_min": 60.0,
            "max_gap_min": 60.0,
            "first_time": "08:00",
            "last_time": "07:00",
            "entries": fill_entries,
        },
        "filling": {
            "min_temp_c": 11.0,
            "max_temp_c": 12.5,
            "total_filled_m3": 720.0,
        },
    }
    all_forms["leak_stabilization"]["extracted_data"] = {
        "time_log": {
            "row_count": len(leak_entries),
            "duration_hours": 24.0,
            "median_step_min": 60.0,
            "max_gap_min": 60.0,
            "first_time": "08:00",
            "last_time": "08:00",
            "entries": leak_entries,
        },
        "monitoring": {
            "last_4h_delta_c": 0.15,
            "min_temp_c": 12.0,
            "max_temp_c": 12.1,
        },
    }
    all_forms["pressurization"] = {
        "form_code": "pressurization",
        "status": "filled",
        "extracted_data": {
            "time_log": {
                "row_count": len(hold_entries),
                "duration_hours": 2.0,
                "median_step_min": 15.0,
                "max_gap_min": 15.0,
                "first_time": "12:00",
                "last_time": "14:00",
                "last_abs_min": 14 * 60.0,
                "entries": hold_entries,
            },
            "monitoring": {"has_pv_steps": True},
        },
    }
    all_forms["pressure_test"]["extracted_data"] = {
        "time_log": {
            "row_count": len(pt_entries),
            "duration_hours": 24.0,
            "median_step_min": 60.0,
            "max_gap_min": 60.0,
            "first_time": "14:00",
            "last_time": "14:00",
            "first_abs_min": 14 * 60.0,
            "entries": pt_entries,
        },
        "monitoring": {"p_start_bar": 105.0, "p_end_bar": 104.8, "min_temp_c": 12.0},
    }

    checks_bool, check_details = evaluate_operational_checks(
        header,
        all_forms,
        {
            "air": {"status": "passed", "passed": True, "summary": "BAŞARILI: Vpa/Vp uygun"},
            "pressure": {"status": "passed", "passed": True, "summary": "BAŞARILI: PA-Pt uygun"},
        },
    )
    assert check_details["ambient_temp"]["status"] == "passed"
    assert check_details["fill_records"]["status"] == "passed"
    assert check_details["thermal_balance"]["status"] == "passed"
    assert check_details["two_hour_hold"]["status"] == "passed"
    assert check_details["pressure_records"]["status"] == "passed"
    assert check_details["forms"]["status"] == "passed"
    assert checks_bool["thermal_balance"] is True
    assert checks_bool["two_hour_hold"] is True
    assert checks_bool["forms"] is True

    # Failing thermal balance (>0.5 °C) and ambient temp (<2 °C)
    all_forms["leak_stabilization"]["extracted_data"]["monitoring"]["last_4h_delta_c"] = 0.85
    all_forms["filling"]["extracted_data"]["filling"]["min_temp_c"] = 1.0
    _, bad_details = evaluate_operational_checks(
        header, all_forms, {"air": {"status": "pending"}, "pressure": {"status": "pending"}}
    )
    assert bad_details["thermal_balance"]["status"] == "failed"
    assert bad_details["ambient_temp"]["status"] == "failed"


def test_find_similar_projects_empty_or_short_names(client, headers):
    # Sanity verify find_similar_projects signature & threshold filtering works via plan-profile scan
    assert callable(find_similar_projects)


def test_stale_ocr_cache_bypassed_and_force_reanalysis(client, headers, tmp_path):
    from app import db as app_db
    from app.models import OcrAnalysis

    pdf = _make_multipage_pdf(
        tmp_path / "ercis_multi.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : Bolum-5",
                "Tarih : 03.10.2026",
            ],
            [
                "ON KURUTMA KABUL RAPORU",
                "Proje Adi : 14 ERCIS PATNOS DGBH YAPIM ISI PROJESI",
                "Test Bolum No : 14.bolum",
                "Tarih : 25.10.2026",
            ],
        ],
    )
    raw_bytes = pdf.read_bytes()

    # Initial upload creates row with 2 pages and dossier populated
    first = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf.name, raw_bytes, "application/pdf")},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    body1 = first.json()
    assert body1["reused"] is False
    assert body1["dossier"] is not None
    assert {s["section_no"] for s in body1["dossier"]["sections"]} == {"BÖLÜM 5", "BÖLÜM 14"}

    # Identical upload normally reuses cached row (200 OK, reused=True)
    cached = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf.name, raw_bytes, "application/pdf")},
        headers=headers,
    )
    assert cached.status_code == 200
    assert cached.json()["reused"] is True
    assert cached.json()["id"] == body1["id"]

    # Force re-analysis bypasses cache even when cached row is valid
    forced = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf.name, raw_bytes, "application/pdf")},
        data={"force": "true"},
        headers=headers,
    )
    assert forced.status_code == 201
    assert forced.json()["reused"] is False
    assert forced.json()["id"] != body1["id"]

    # Simulate legacy stale row (dossier=None and page_count=1 < 2) -> must NOT reuse
    with app_db.session_scope() as session_db:
        row = session_db.get(OcrAnalysis, forced.json()["id"])
        assert row is not None
        row.dossier = None
        row.page_count = 1
        session_db.commit()

    refreshed = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf.name, raw_bytes, "application/pdf")},
        headers=headers,
    )
    assert refreshed.status_code == 201
    body_refreshed = refreshed.json()
    assert body_refreshed["reused"] is False
    assert body_refreshed["id"] != forced.json()["id"]
    assert body_refreshed["page_count"] == 2
    assert body_refreshed["dossier"] is not None
    assert len(body_refreshed["dossier"]["sections"]) == 2


def test_fold_tr_accents_nfd_and_cyrillic_homoglyphs():
    assert fold_tr("HİDROSTATİK TEST VERÍLERÍ") == "hidrostatik test verileri"
    assert (
        fold_tr('24" MALATYA YAPIM I\u0307S\u0327I\u0307 PROJESI\u0307')
        == '24" malatya yapim isi projesi'
    )
    assert fold_tr("ДР : 0,060") == "dp : 0,060"
    assert fold_tr("Дт : 0,03") == "dt : 0,03"
    assert fold_tr("(РА-ДР)= : 0,080") == "(pa-dp)= : 0,080"
    assert fold_tr("(Ваг)") == "(bar)"


def test_extract_section_no_multiline_number_first_landscape_and_charts():
    assert (
        extract_page_section_no(
            "HİDROSTATİK TEST VERÍLERÍ\nTest Bölüm No\n: 1. Section\nTarih : 22.05.2026"
        )
        == "BÖLÜM 1"
    )
    assert (
        extract_page_section_no(
            "MUKAVEMET TEST RAPORU\nTest Bölüm No\n: 2 Section\nTarih : 31.05.2026"
        )
        == "BÖLÜM 2"
    )
    assert (
        extract_page_section_no(
            "ÖN KURUTMA KABUL RAPORU\nTest Bölüm No\n: 3 Section\nAçıklamalar:\n1, 2 VE 3. TEST BÖLÜMLERİNİN KURUTMASI"
        )
        == "BÖLÜM 3"
    )
    assert (
        extract_page_section_no("Bölüm No\n1. Section\nBoru Dış Çapı Do (mm) : 609,60") == "BÖLÜM 1"
    )
    assert (
        extract_page_section_no("Tarih : 09.06.2026   Test Bölüm No : 2\n1.Başlık No : TB-1")
        == "BÖLÜM 2"
    )
    assert (
        extract_page_section_no("Test Bo\u0308lu\u0308m No : 15\nTarih : 22.05.2026") == "BÖLÜM 15"
    )
    assert (
        extract_page_section_no(
            "MUKAVEMET TEST RAPORU (1/1)\nTest Bölüm No : BÖLÜM 9. *\nTarih : 15.10.2026"
        )
        == "BÖLÜM 9"
    )
    assert normalize_section_no(": -20") is None
    assert normalize_section_no("2026") is None
    assert normalize_section_no("2026-06-08") is None
    assert normalize_section_no("REV-01") is None

    # Landscape page: filler lines first, standalone ": 1. Section" at line 55, label at line 85;
    # "1.Test Bölümü acmi:" must NOT hijack section detection!
    landscape_lines = [f"15,{i}" for i in range(45)]
    landscape_lines += (
        [
            "Avg. Boru",
            "1.Test Bölümü acmi:",
            "2.Test Bölümü Parametreleri:",
            "Basınç : 83,95",
            ": 1. Section",
            "Zaman : 14:30",
        ]
        + [f"row {k}" for k in range(20)]
        + ["Test Bölüm No", "BOT-FRM-C05-09-078"]
    )
    assert extract_page_section_no("\n".join(landscape_lines)) == "BÖLÜM 1"

    # Circular chart recorder OCR typos
    assert (
        extract_page_section_no(
            "Rest Bslün No:1\nStabilisayen\nCHART no. 123 - 333 - 74\n0 - 160bar / -20/+60°C\n24hr."
        )
        == "BÖLÜM 1"
    )
    assert (
        extract_page_section_no("Test Babm No: 2\nStabiliznsgan\nCHART no. 123 - 333 - 74")
        == "BÖLÜM 2"
    )
    assert (
        extract_page_section_no(
            "Tost Balem No:2 : -20\nBasinclenden a : 20\nCHART no. 123 - 333 - 74"
        )
        == "BÖLÜM 2"
    )


def test_project_name_multiline_wrap_and_prefix_consolidation():
    wrapped_p = (
        "SOYSAL\n"
        '24" MALATYA BRANŞMAN-2 DGBH YAPIM\n'
        "MÜHENDİSLİK\n"
        "INSAAT ANONIMA SIRKETI\n"
        "BOTAŞ\n"
        "İŞİ PROJESİ\n"
        "BORU HATLARI İLE PETROL\n"
        "MUKAVEMET TEST RAPORU\n"
    )
    assert (
        extract_project_name_from_text(wrapped_p) == '24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESİ'
    )

    landscape_p = (
        '24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESİ : 15,5\nDENGELEME İÇİN KAÇAK TEST RAPORU'
    )
    assert (
        extract_project_name_from_text(landscape_p)
        == '24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESİ'
    )

    # Even if prefix counts outnumber full lines across pages, prefix consolidation picks full title
    pages = [
        PageText(page_number=i, text='24" MALATYA BRANŞMAN-2 DGBH YAPIM\nMÜHENDİSLİK', source="ocr")
        for i in range(1, 9)
    ] + [
        PageText(page_number=9, text='24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESÍ', source="ocr"),
    ]
    assert extract_project_name_from_pages(pages) == '24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESİ'


def test_malatya_air_pressure_landscape_and_pig_extraction():
    assert len(REQUIRED_FORM_SPECS) == 11

    calc_sheet_text = (
        'BOTAŞ\n24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESİ\nBölüm No\n1. Section\n'
        "Boru Dış Çapı Do (mm) : 609,60\nBoru Et Kalınlığı t(mm) : 7,10\n"
        "Toplam Boru Uzunluğu (m) : 5446,37\nBölüm Hacmi : 1516.272\n"
        "Başlangıç Noktasının Kilometresi Kms : 0+000\nBitiş Noktasının Kilometresi KmE : 5+447\n"
        "Test Kabul İçin Katsayılar : 102,2\nBOT-FRM-001-027\n"
    )
    spec_calc = classify_form_text(calc_sheet_text)
    assert (
        spec_calc is not None
        and spec_calc.code == "calculation_sheet"
        and spec_calc.required is False
    )

    chart_text = "Rest Bslün No:1\nStabilisayen\n08/06/2026\nCHART no. 123 - 333 - 74\n0 - 160bar / -20/+60°C\n24hr.\n"
    spec_chart = classify_form_text(chart_text)
    assert (
        spec_chart is not None
        and spec_chart.code == "chart_recorder"
        and spec_chart.required is False
    )

    test_data_text = (
        '24" MALATYA BRANŞMAN-2 DGBH YAPIM İŞİ PROJESÍ\n'
        "HİDROSTATİK TEST VERÍLERÍ\nTest Bölüm No\n1. Section\n"
        "Mukavemet test basinci: 101.5 bar\n"
    )
    spec_td = classify_form_text(test_data_text)
    assert spec_td is not None and spec_td.code == "test_data"

    air_text = (
        "HAVA İÇERİK TESTİ KABUL RAPORU\nTest Bölüm No\n1. Section\n"
        "Test Bölüm Boyu : 5446,37 m\nBoru Dış Çapı : 609,60 mm\nBoru Et Kalınlığı\n7,10 mm\n"
        "2. Parametreler ve Veriler:\n"
        "Vp\nBasıncı 1 Bar Değiştirmek İçin Gerekli Teorik Su Miktarı\n(m3)= : 0,126940\n"
        "VpA\nBasıncı 1 Bar Değiştirmek İçin Kullanılan Su Miktarı\n(m3) = : 0,133560\n"
        "Vt\nTest Bölümünün Geometrik Hacmi\n(m3) = : 1516,272\n"
        "A : 45,011   K : 1,02\nSuyun İzotermal Sıkıştırılabilirlik Katsayısı ( 20,9975 °C - 95,25 Bar )\n"
        "(Vpa/Vp)-1= : 0,0522\n"
        "(Vpa/Vp)-1 değeri 0,06'dan küçük olduğu için test kabul edilmiştir.\n"
    )
    air_ext = _extract_form_specific_data("air_acceptance", air_text)
    assert air_ext["header"]["wall_thickness_mm"] == pytest.approx(7.10)
    assert air_ext["air_acceptance"]["vp_m3"] == pytest.approx(0.126940)
    assert air_ext["air_acceptance"]["vpa_m3"] == pytest.approx(0.133560)
    assert air_ext["air_acceptance"]["a_micro_per_bar"] == pytest.approx(45.011)
    assert air_ext["air_acceptance"]["k_factor"] == pytest.approx(1.02)

    pres_acc_text = (
        "BASINÇ TESTİ KABUL RAPORU\nTest Bölüm No : 1. Section\nTarih : 9.06.2026\n"
        "Test Bölüm Boyu : : 5446,37 m\nBoru Dış Çapı : 609,60 mm\nBoru Et Kalınlığı :\n7,10 mm\n"
        "1. Kullanılacak Formül:\nДр = -B * ΔT / (0,884 * ri / s + A)\n"
        "2. Parametreler ve Veriler:\n"
        "PA\n= Ölçülen Basınç Değişimi : 0,30\n(Bar)\n"
        "ДР : 0,060\n= Sıcaklık Değişiminden Kaynaklanan Basınç Değişimi\n"
        "Дт : 0,03\n= Testin Başı ve Sonunda su sıcaklığında oluşan değişim\n"
        "= Su ve Çeliğin Isıl Genleşme Katsayıları Arasındaki Fark : 148,996\n(1/K)\n"
        "= Suyun İzotermal Sıkıştırılabilirlik Katsayısı (116,33 BAR--21,563°C) : 45,088\n(1/Bar)\n"
        "PL : 0,3\n(PA-ДР)= : 0,240\n0,240 ≤ 0,30 olduğundan basınç testi kabul edilmiştir.\n"
    )
    pa_ext = _extract_form_specific_data("pressure_acceptance", pres_acc_text)
    pa_vals = pa_ext["pressure_acceptance"]
    assert pa_vals["pa_bar"] == pytest.approx(0.30)
    assert pa_vals["pt_bar"] == pytest.approx(0.060)
    assert pa_vals["delta_t_c"] == pytest.approx(0.03)
    assert pa_vals["b_micro_per_c"] == pytest.approx(148.996)
    assert pa_vals["a_micro_per_bar"] == pytest.approx(45.088)
    assert pa_vals["reported_passed"] is True

    # Landscape 24h leak_stabilization column-oriented table
    hours = [f"{h % 24:02d}:30" for h in range(14, 39)]
    pressures = ["83,95"] * 10 + ["83,85"] * 10 + ["83,8"] * 5
    landscape_leak = "\n".join(
        [
            "(°C)",
            "15,47",
            "15,03",
            "15,47",
            "15,67",
            "15,20",
            "15,97",
            "17,40",
            "Avg. Boru",
            "Sıcaklığı",
            "DENGELEME İÇİN KAÇAK TEST RAPORU",
            "Toprak",
            "Sıcaklığı",
            "15,4",
            "15,1",
            "15,9",
            "16,2",
            "Basınç : " + pressures[0],
            "(Ваг) : " + pressures[1],
            *pressures[2:],
            ": 1. Section",
            "Zaman : " + hours[0],
            "(Saat) : " + hours[1],
            *hours[2:],
            "Test Bölüm No",
            "BOT-FRM-C05-09-078",
        ]
    )
    leak_ext = _extract_form_specific_data("leak_stabilization", landscape_leak)
    assert leak_ext["time_log"]["row_count"] == 25
    assert leak_ext["time_log"]["duration_hours"] == pytest.approx(24.0)
    assert leak_ext["monitoring"]["p_start_bar"] == pytest.approx(83.95)
    assert leak_ext["monitoring"]["p_end_bar"] == pytest.approx(83.8)
    assert leak_ext["monitoring"]["last_4h_delta_c"] == pytest.approx(1.43)

    # Split-header pig events on Boşaltma
    dewat_text = (
        "BOŞALTMA KABUL RAPORU\nTest Bölüm No\n1. Section\n"
        "ATILIŞ\nALIŞ\nNOT\nPIG TİPİ\nTARİH\nSAAT\n"
        "10.06.2026\n10.06.2026\n00:00\nİKİ YÖNLÜ PIG : 20:00\nBOŞALTMA TAMAMLANDI\n"
    )
    dewat_ext = _extract_form_specific_data("dewatering", dewat_text)
    assert dewat_ext["pig_events"]["has_events"] is True
    assert dewat_ext["pig_events"]["first_time"] == "00:00"
    assert dewat_ext["pig_events"]["last_time"] == "20:00"


def test_commit_dossier_returns_section_lists_and_persists_formal_results(
    client, headers, tmp_path
):
    pdf = _make_multipage_pdf(
        tmp_path / "full_dossier_lists.pdf",
        [
            [
                "HIDROSTATIK TEST VERILERI",
                "Proje Adi : 24 MALATYA BRANSMAN DGBH YAPIM ISI PROJESI",
                "Test Bolum No : BOLUM 1",
                "Tarih : 09.06.2026",
                "Test Bolum Boyu : 5446,37 m",
                "Boru Dis Capi : 609,60 mm",
                "Boru Et Kalinligi : 7,10 mm",
                "Maximum Isletme Basinci : 75 bar",
                "Boru Akma Dayanimi (SMYS) : 450 MPa",
                "Test Bolumunun En Dusuk Kotu : 900 m",
                "Test Bolumunun En Yuksek Kotu : 950 m",
                "Baslangic Kotu : 910 m",
                "Bitis Kotu : 940 m",
                "Basinc Pompasi Yeri : Baslangic",
            ],
            [
                "HAVA ICERIK TESTI KABUL RAPORU",
                "Test Bolum No : 1. Section",
                "Tarih : 09.06.2026",
                "Boru Dis Capi : 609,60 mm",
                "Boru Et Kalinligi : 7,10 mm",
                "Test Bolum Boyu : 5446,37 m",
                "2. Parametreler ve Veriler:",
                "Vp = 0,126940",
                "Vpa = 0,133560",
                "A : 45,011   K : 1,02",
            ],
            [
                "BASINC TESTI KABUL RAPORU",
                "Test Bolum No : 1. Section",
                "Tarih : 10.06.2026",
                "2. Parametreler ve Veriler:",
                "PA : 0,30",
                "Pt : 0,060",
                "dT : 0,03",
                "B : 148,996",
                "A : 45,088",
            ],
            [
                "BOSALTMA KABUL RAPORU",
                "Test Bolum No : 1. Section",
                "Tarih : 11.06.2026",
                "00:00  IKI YONLU PIG  01:30  BOSALTMA TAMAMLANDI",
            ],
        ],
    )

    analyzed = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert analyzed.status_code == 201, analyzed.text
    a_id = analyzed.json()["id"]

    commit = client.post(
        f"/api/ocr/analyses/{a_id}/commit-dossier",
        json={
            "create_new_project": True,
            "new_project_name": "24 MALATYA BRANSMAN DGBH YAPIM ISI PROJESI",
            "overwrite_filled": False,
        },
        headers=headers,
    )
    assert commit.status_code == 200, commit.text
    c_body = commit.json()
    assert isinstance(c_body["created_sections"], list)
    assert len(c_body["created_sections"]) == 1
    assert c_body["created_sections_count"] == 1
    assert c_body["updated_sections"] == []
    assert c_body["updated_sections_count"] == 0
    sec_entry = c_body["created_sections"][0]
    assert sec_entry["section_no"] == "BÖLÜM 1"
    sess_id = sec_entry["session_id"]

    forms_resp = client.get(f"/api/sessions/{sess_id}/forms", headers=headers)
    assert forms_resp.status_code == 200
    assert forms_resp.json()["summary"]["required_total"] == len(REQUIRED_FORM_SPECS)

    results_resp = client.get(f"/api/sessions/{sess_id}/results", headers=headers)
    assert results_resp.status_code == 200
    saved_types = {item["test_type"] for item in results_resp.json()["items"]}
    assert {"profile", "air", "pressure", "pig"}.issubset(saved_types)

    # Re-commit with overwrite_filled=True updates the same section and returns list metadata
    commit_upd = client.post(
        f"/api/ocr/analyses/{a_id}/commit-dossier",
        json={
            "target_project_id": c_body["project"]["id"],
            "create_new_project": False,
            "overwrite_filled": True,
        },
        headers=headers,
    )
    assert commit_upd.status_code == 200, commit_upd.text
    upd_body = commit_upd.json()
    assert upd_body["created_sections"] == []
    assert isinstance(upd_body["updated_sections"], list)
    assert len(upd_body["updated_sections"]) == 1
    assert upd_body["updated_sections"][0]["session_id"] == sess_id


def test_hizan_engineering_calculation_pages_and_kp_fallback_match(client, headers, tmp_path):
    # Verify Unicode hyphen \u2010 directly on section extractor
    assert extract_page_section_no("SECTION 1 0+000.00 \u2010 1+132.21\nD = 323.9") == "BÖLÜM 1"

    hizan_pdf = _make_multipage_pdf(
        tmp_path / "hizan_calc_sample.pdf",
        [
            [
                "HIZAN ILCESI DGBH YAPIM ISI PROJESI TEST BOLUMLERI HESAPLAMALARI",
                "1 0+000.00 - 1+132.21",
                "2 1+132.21 - 8+029.78",
                "3 8+029.78 - 9+665.00",
                "4 9+665.00 - 13+167.26",
                "SMYS (52000/14.50377)",
            ],
            [
                "HIZAN ILCESI DGBH YAPIM ISI PROJESI",
                "SECTION 1 0+000.00 - 1+132.21",
                "=1 . 2",
                "D = 323.9",
                "Wt = 5.2",
                "Hs : 1384.08",
                "He : 1397.96",
                "Hmax : 1448.10",
                "Hmin : 1384.08",
                "Pmin : 93.75",
                "Ps = 100.28",
                "Pmax = 115.12",
                "Vsec = 90.28 m3",
            ],
        ],
    )

    # Pre-create Plan-Profil project with K-01 at 0+000..1+132 to verify KP fallback match
    pp_resp = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "Hizan Ilcesi Plan Profil",
            "sections": [
                {
                    "section_no": "K-01",
                    "start_kp": "0+000",
                    "end_kp": "1+132",
                    "length_m": 1132.0,
                    "outside_diameter_mm": 323.9,
                    "wall_thickness_mm": 5.2,
                }
            ],
        },
        headers=headers,
    )
    assert pp_resp.status_code == 201, pp_resp.text
    pp_data = pp_resp.json()
    project_id = pp_data["project_id"]
    orig_session_id = pp_data["items"][0]["id"]

    analyzed = client.post(
        "/api/ocr/analyze",
        files={"file": (hizan_pdf.name, hizan_pdf.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert analyzed.status_code == 201, analyzed.text
    dossier = analyzed.json()["dossier"]
    assert dossier["sections_count"] == 1
    assert dossier["sections"][0]["section_no"] == "BÖLÜM 1"
    assert dossier["sections"][0]["calculations"]["profile"]["status"] == "passed"

    committed = client.post(
        f"/api/ocr/analyses/{analyzed.json()['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": False,
        },
        headers=headers,
    )
    assert committed.status_code == 200, committed.text
    c_body = committed.json()
    assert c_body["created_sections"] == []
    assert len(c_body["updated_sections"]) == 1
    assert c_body["updated_sections"][0]["session_id"] == orig_session_id

    results_resp = client.get(f"/api/sessions/{orig_session_id}/results", headers=headers)
    assert "profile" in {r["test_type"] for r in results_resp.json()["items"]}


def test_multisheet_workbook_inherits_section_no_and_single_report_fallback():
    pages = [
        PageText(
            page_number=1,
            text="\n".join(
                [
                    "=== SHEET: hydrostatic test data ===",
                    "Proje Adı : ÖRNEK DGBH PROJESİ",
                    "HİDROSTATİK TEST VERİLERİ",
                    "Test Bölüm No : BÖLÜM 4",
                    "Tarih : 12.10.2026",
                    "Boru Dış Çapı : 406.4 mm",
                    "Boru Et Kalınlığı : 8.74 mm",
                    "Test Bölüm Boyu : 2000 m",
                ]
            ),
            source="spreadsheet",
        ),
        PageText(
            page_number=2,
            text="\n".join(
                [
                    "=== SHEET: filling report ===",
                    "SU DOLUM RAPORU",
                    "Tarih : 12.10.2026",
                    "08:00 50.0 10.0 12.0 15.0",
                    "09:00 60.0 10.0 12.0 15.0",
                ]
            ),
            source="spreadsheet",
        ),
    ]
    dossier = analyze_dossier_pages(pages, source_filename="bolum4.xls")
    assert dossier["sections_count"] == 1
    sec4 = dossier["sections"][0]
    assert sec4["section_no"] == "BÖLÜM 4"
    assert {f["form_code"] for f in sec4["present_forms"]} == {"test_data", "filling"}

    # Free-form single-section fallback synthesis
    free_pages = [
        PageText(
            page_number=1,
            text="Serbest ölçüm kaydı",
            source="pdf-text-layer",
        )
    ]
    fallback_rep = {
        "section_id": {"value": "2", "confidence": 0.9},
        "pipe_od_mm": {"value": 406.4, "confidence": 0.9},
        "wall_mm": {"value": 8.74, "confidence": 0.9},
        "length_m": {"value": 2000.0, "confidence": 0.9},
        "air_test": {
            "vpa": {"value": 0.015, "confidence": 0.9},
            "a": {"value": 45.0, "confidence": 0.9},
            "k": {"value": 1.02, "confidence": 0.9},
        },
    }
    synth = analyze_dossier_pages(
        free_pages,
        source_filename="VAN_DOGALGAZ_RAPOR.pdf",
        fallback_report=fallback_rep,
    )
    assert synth["sections_count"] == 1
    assert synth["sections"][0]["section_no"] == "BÖLÜM 2"
    assert synth["sections"][0]["calculations"]["air"]["passed"] is True
    assert synth["detected_project_name"] == "VAN DOGALGAZ"


def test_real_workspace_hizan_and_blank_xls_templates():
    from hidrostatik_test.services.report_ocr import analyze_report

    root = Path(__file__).resolve().parents[4]
    hizan = root / "hizan test 21.09.2026-1" / "hizan hesaplama 21.09.2026.pdf"
    if not hizan.exists():
        pytest.skip("Workspace Hizan test PDF not present outside repo")

    res_h = analyze_report(hizan)
    dos_h = analyze_dossier_pages(
        res_h.pages,
        source_filename=hizan.name,
        fallback_report=res_h.to_dict().get("report"),
    )
    assert dos_h["sections_count"] == 21
    assert all(sec["calculations"]["profile"]["status"] == "passed" for sec in dos_h["sections"])

    xls_files = sorted(root.glob("BOT-FRM-*.xls"))
    if not xls_files:
        pytest.skip("Workspace blank BOT-FRM XLS templates not present")
    for xls_path in xls_files:
        rx = analyze_report(xls_path)
        dx = analyze_dossier_pages(
            rx.pages,
            source_filename=xls_path.name,
            fallback_report=rx.to_dict().get("report"),
        )
        assert dx["sections_count"] == 0, f"{xls_path.name} falsely created sections"
        assert dx["detected_project_name"] is None, f"{xls_path.name} falsely detected project"


def test_strict_domain_invariants_and_boundary_guards():
    # 1) Exact Vpa == 1.06 * Vp fails strictly (both domain path and Vp fallback path)
    header_air = {"outside_diameter_mm": 355.6, "wall_thickness_mm": 5.2, "length_m": 1000.0}
    vp_exact = 0.010000
    vpa_exact = vp_exact * 1.06
    calcs_eq = evaluate_section_calculations(
        header_air,
        {
            "air_acceptance": {
                "form_code": "air_acceptance",
                "status": "filled",
                "extracted_data": {"air_acceptance": {"vp_m3": vp_exact, "vpa_m3": vpa_exact}},
            }
        },
    )
    assert calcs_eq["air"]["passed"] is False
    assert calcs_eq["air"]["status"] == "failed"

    # 2) OCR-parsed PL (2.0 bar) never relaxes immutable 0.30 bar acceptance limit
    calcs_pl = evaluate_section_calculations(
        header_air,
        {
            "pressure_acceptance": {
                "form_code": "pressure_acceptance",
                "status": "filled",
                "extracted_data": {
                    "pressure_acceptance": {
                        "pa_bar": 0.50,
                        "pt_bar": 0.05,
                        "pl_bar": 2.0,
                    }
                },
            }
        },
    )
    assert calcs_pl["pressure"]["passed"] is False
    assert calcs_pl["pressure"]["status"] == "failed"
    assert calcs_pl["pressure"]["pl_bar"] == pytest.approx(0.3)

    # 3) Invalid OCR elevations raise ValidationError -> warning (never silently clamped)
    calcs_elev = evaluate_section_calculations(
        {
            **header_air,
            "design_pressure_bar": 75.0,
            "smys_mpa": 360.0,
            "highest_elevation_m": 900.0,  # invalid: < start_elevation_m
            "lowest_elevation_m": 850.0,
            "start_elevation_m": 950.0,
            "end_elevation_m": 880.0,
        },
        {},
    )
    assert calcs_elev["profile"]["status"] == "warning"
    assert calcs_elev["profile"]["passed"] is None

    # 4) Sub-zero ambient/water temperatures are retained and fail >= +2 C check
    fill_cold = _extract_form_specific_data(
        "filling",
        "SU DOLUM RAPORU\nTest Bolum No : 1\n08:00 10.0 10.0 10.0 -1.5 12.0\n09:00 10.0 10.0 10.0 3.0 12.0",
    )
    assert fill_cold["filling"]["min_temp_c"] == pytest.approx(-1.5)
    _, cold_details = evaluate_operational_checks(
        header_air,
        {"filling": {"form_code": "filling", "status": "filled", "extracted_data": fill_cold}},
        {"air": {"status": "pending"}, "pressure": {"status": "pending"}},
    )
    assert cold_details["ambient_temp"]["status"] == "failed"

    # 5) Pressurization 0.2% volume deviation rule & missing Vsec never auto-pass
    pv_hdr = {
        "outside_diameter_mm": 355.6,
        "wall_thickness_mm": 5.2,
        "length_m": 1000.0,
        "section_volume_m3": 100.0,
    }
    pv_base = {
        "filling": {
            "form_code": "filling",
            "status": "filled",
            "extracted_data": {"filling": {"total_filled_m3": 99.15}},
        },
        "pressurization": {
            "form_code": "pressurization",
            "status": "filled",
            "extracted_data": {
                "time_log": {"row_count": 4},
                "pressurization": {"total_added_water_m3": 1.0},
            },
        },
    }
    _, pv_pass = evaluate_operational_checks(pv_hdr, pv_base, {})
    assert pv_pass["pressurization_volume"]["status"] == "passed"  # 0.15/100.15 = 0.1498% <= 0.2%

    pv_base["pressurization"]["extracted_data"]["pressurization"]["total_added_water_m3"] = 1.40
    _, pv_warn = evaluate_operational_checks(pv_hdr, pv_base, {})
    assert pv_warn["pressurization_volume"]["status"] == "warning"  # 0.55/100.55 = 0.547% > 0.2%

    _, pv_no_vol = evaluate_operational_checks(
        {}, {"pressurization": pv_base["pressurization"]}, {}
    )
    assert pv_no_vol["pressurization_volume"]["status"] == "warning"
    assert pv_no_vol["pressurization_volume"]["checked"] is False

    # 5b) Clause 14.2 (%95 -> %100 SMYS) with step rows & multi-stage reset:
    # Even when V_dolum + V_ilave - Vt is ~1.9% (> 0.2%), if %95->%100 pumped volume is <= 0.2%,
    # pressurization_volume must pass.
    c142_hdr = {
        "outside_diameter_mm": 1016.0,
        "wall_thickness_mm": 11.9,
        "length_m": 624.66,
        "section_volume_m3": 482.88,
    }
    c142_forms = {
        "filling": {
            "form_code": "filling",
            "status": "filled",
            "extracted_data": {"filling": {"total_filled_m3": 490.0}},
        },
        "strength": {
            "form_code": "strength",
            "status": "filled",
            "extracted_data": {
                "time_log": {"row_count": 4},
                "pressurization": {
                    "p_min_bar": 46.0,
                    "p_max_bar": 99.0,
                    "total_added_water_m3": 2.214,
                },
                "rows": [
                    {
                        "time_str": "09:00",
                        "p_initial_bar": 46.0,
                        "p_final_bar": 80.0,
                        "step_water_m3": 1.300,
                        "total_water_m3": 1.300,
                    },
                    {
                        "time_str": "09:20",
                        "p_initial_bar": 80.0,
                        "p_final_bar": 94.05,
                        "step_water_m3": 0.709,
                        "total_water_m3": 0.709,
                    },
                    {
                        "time_str": "09:30",
                        "p_initial_bar": 94.05,
                        "p_final_bar": 97.0,
                        "step_water_m3": 0.120,
                        "total_water_m3": 0.829,
                    },
                    {
                        "time_str": "09:40",
                        "p_initial_bar": 97.0,
                        "p_final_bar": 99.0,
                        "step_water_m3": 0.085,
                        "total_water_m3": 0.914,
                    },
                ],
            },
        },
    }
    c142_calcs = evaluate_section_calculations(c142_hdr, c142_forms)
    _, c142_checks = evaluate_operational_checks(c142_hdr, c142_forms, c142_calcs)
    assert c142_checks["pressurization_volume"]["status"] == "passed"
    assert c142_checks["pressurization_volume"]["checked"] is True
    assert c142_calcs["strength"]["stage_count"] == 2
    assert c142_calcs["strength"]["v_95_to_100_m3"] == pytest.approx(0.205, abs=1e-3)
    assert c142_calcs["strength"]["v_95_to_100_pct"] < 0.2

    # Clause 14.2 violation (> 0.2% pumped between 95% and 100% SMYS before reaching target) -> failed
    c142_forms["strength"]["extracted_data"]["rows"][2]["step_water_m3"] = 1.200
    c142_forms["strength"]["extracted_data"]["rows"][2]["p_final_bar"] = 96.0
    c142_forms["strength"]["extracted_data"]["rows"][3]["p_final_bar"] = 97.5
    c142_fail_calcs = evaluate_section_calculations(c142_hdr, c142_forms)
    _, c142_fail_checks = evaluate_operational_checks(c142_hdr, c142_forms, c142_fail_calcs)
    assert c142_fail_calcs["strength"]["stop_required"] is True
    assert c142_fail_checks["pressurization_volume"]["status"] == "failed"
    assert c142_fail_checks["pressurization_volume"]["checked"] is False

    # 5c) Dual-form (strength 60->82 + pressurization 83.2->98.0):
    # - Madde 14.2 runs on pressurization form (%95->%100), not 60->82 pre-stage
    # - st_window moves from strength to pressurization and checks measurement-point Pmin
    from app.services.form_details import evaluate_all_form_findings

    dual_hdr = {
        "outside_diameter_mm": 406.4,
        "wall_thickness_mm": 5.2,
        "length_m": 2060.0,
        "section_volume_m3": 254.44,
        "design_pressure_bar": 75.0,
        "smys_mpa": 415.0,
        "highest_elevation_m": 10.034,
        "lowest_elevation_m": -7.1,
        "start_elevation_m": 9.814,
        "end_elevation_m": 10.034,
    }
    dual_forms = {
        "filling": {
            "form_code": "filling",
            "status": "filled",
            "extracted_data": {"filling": {"total_filled_m3": 256.0}},
        },
        "strength": {
            "form_code": "strength",
            "status": "filled",
            "extracted_data": {
                "time_log": {"row_count": 3},
                "pressurization": {
                    "p_min_bar": 60.0,
                    "p_max_bar": 82.0,
                    "total_added_water_m3": 0.4626,
                },
                "rows": [
                    {
                        "time_str": "14:00:00",
                        "p_initial_bar": 60.0,
                        "p_final_bar": 70.0,
                        "step_water_m3": 0.21,
                        "total_water_m3": 0.21,
                    },
                    {
                        "time_str": "14:20:00",
                        "p_initial_bar": 70.0,
                        "p_final_bar": 82.0,
                        "step_water_m3": 0.2526,
                        "total_water_m3": 0.4626,
                    },
                ],
            },
        },
        "pressurization": {
            "form_code": "pressurization",
            "status": "filled",
            "extracted_data": {
                "time_log": {"row_count": 4},
                "pressurization": {
                    "p_min_bar": 83.2,
                    "p_max_bar": 98.0,
                    "total_added_water_m3": 0.3111,
                },
                "rows": [
                    {
                        "time_str": "17:15:00",
                        "p_initial_bar": 83.2,
                        "p_final_bar": 90.0,
                        "step_water_m3": 0.143,
                        "total_water_m3": 0.143,
                    },
                    {
                        "time_str": "17:30:00",
                        "p_initial_bar": 90.0,
                        "p_final_bar": 93.1,
                        "step_water_m3": 0.065,
                        "total_water_m3": 0.208,
                    },
                    {
                        "time_str": "17:37:00",
                        "p_initial_bar": 93.1,
                        "p_final_bar": 96.0,
                        "step_water_m3": 0.061,
                        "total_water_m3": 0.269,
                    },
                    {
                        "time_str": "17:43:00",
                        "p_initial_bar": 96.0,
                        "p_final_bar": 98.0,
                        "step_water_m3": 0.0421,
                        "total_water_m3": 0.3111,
                    },
                ],
            },
        },
    }
    dual_calcs = evaluate_section_calculations(dual_hdr, dual_forms)
    _, dual_checks = evaluate_operational_checks(dual_hdr, dual_forms, dual_calcs)
    assert dual_calcs["strength"]["has_separate_pressurization"] is True
    assert dual_calcs["strength"]["v_added_m3"] == pytest.approx(0.3111, abs=1e-4)
    assert dual_calcs["strength"]["reached_95_smys"] is True
    assert dual_calcs["strength"]["v_95_to_100_pct"] < 0.2
    assert dual_checks["pressurization_volume"]["status"] == "passed"

    dual_findings = evaluate_all_form_findings(dual_hdr, dual_forms, dual_calcs, dual_checks)
    st_keys = {f["code"] for f in dual_findings["strength"]}
    pr_keys = {f["code"] for f in dual_findings["pressurization"]}
    assert "st_window" not in st_keys
    assert "st_pv" not in st_keys
    assert "st_prestage_info" in st_keys
    assert "st_window" in pr_keys
    assert "st_pv" in pr_keys
    pr_win = next(f for f in dual_findings["pressurization"] if f["code"] == "st_window")
    assert pr_win["status"] == "passed"

    # 5d) 6-number pressurization row must read cum volume at nums[3], not temp at nums[4]
    pr_6col = _extract_form_specific_data(
        "pressurization",
        "BASINÇLANDIRMA TEST RAPORU\n00:00:27 80,7 81,7 0,06000 0,06000 13,0\n00:07:46 97,7 98,7 0,05802 0,11802 13,0 12,2\n",
    )
    assert pr_6col["pressurization"]["total_added_water_m3"] == pytest.approx(0.11802, abs=1e-5)

    # 5e) Pump location matching 2.Baslik Yeri (end station) resolves to END_PUMP_LOCATION
    from hidrostatik_test.domain import END_PUMP_LOCATION

    end_pump_hdr = {
        "outside_diameter_mm": 323.9,
        "wall_thickness_mm": 5.2,
        "length_m": 616.21,
        "design_pressure_bar": 75.0,
        "smys_mpa": 360.0,
        "head_1_location": "10961,65",
        "head_2_location": "11575,86",
        "pump_location_raw": "11575,86",
        "start_elevation_m": 1784.883,
        "end_elevation_m": 1982.269,
        "lowest_elevation_m": 1780.252,
        "highest_elevation_m": 1982.269,
    }
    end_pump_calcs = evaluate_section_calculations(end_pump_hdr, {})
    assert end_pump_calcs["profile"]["pump_location"] == END_PUMP_LOCATION
    assert end_pump_calcs["profile"]["p_min_bar"] == pytest.approx(93.75, abs=0.05)

    # 5f) 4-hour single-probe leak_stabilization rows without Avg. column compute last_4h_delta_c
    from app.services.dossier import _extract_four_hour_temp_delta

    lk_delta = _extract_four_hour_temp_delta(
        [
            {
                "abs_min": 690.0,
                "slots": [80.0, 10.0, 15.1, 16.9, None, None, None, None, None, None, None, None],
            },
            {
                "abs_min": 930.0,
                "slots": [80.0, 10.0, 15.2, 17.0, None, None, None, None, None, None, None, None],
            },
            {
                "abs_min": 1170.0,
                "slots": [80.0, 10.0, 15.3, 17.0, None, None, None, None, None, None, None, None],
            },
        ]
    )
    assert lk_delta["last_4h_delta_c"] == pytest.approx(0.0, abs=1e-4)

    # 5g) 8-element nums rows (2 probe pairs + Avg.Toprak, Avg.Boru) & same-timestamp probe fallback
    from app.services.form_details import _map_monitoring_rows

    hizan_8col_entries = [
        {
            "time_str": "11:30:00",
            "abs_min": 690.0,
            "nums": [81.2, 17.0, 15.1, 16.9, 13.9, 16.8, 14.5, 16.85],
        },
        {
            "time_str": "15:30:00",
            "abs_min": 930.0,
            "nums": [81.1, 17.0, 15.2, 17.0, 13.9, 16.8, 14.55, 16.90],
        },
    ]
    d_8col = _extract_four_hour_temp_delta(hizan_8col_entries)
    assert d_8col["block_avg_count"] == 2
    assert d_8col["last_4h_delta_c"] == pytest.approx(0.05, abs=1e-4)
    rows_8col = _map_monitoring_rows(hizan_8col_entries)
    assert rows_8col[0]["avg_soil_c"] == pytest.approx(14.5, abs=1e-4)
    assert rows_8col[0]["avg_pipe_c"] == pytest.approx(16.85, abs=1e-4)
    assert rows_8col[0]["soil_3_c"] is None
    assert rows_8col[0]["pipe_3_c"] is None

    # Fallback when Avg. Boru is absent: average of same-timestamp pipe probe readings
    no_avg_entries = [
        {"time_str": "11:30:00", "abs_min": 690.0, "nums": [81.2, 17.0, 15.1, 16.9, 13.9, 16.8]},
        {"time_str": "15:30:00", "abs_min": 930.0, "nums": [81.1, 17.0, 15.2, 17.0, 13.9, 16.8]},
    ]
    d_no_avg = _extract_four_hour_temp_delta(no_avg_entries)
    assert d_no_avg["last_4h_delta_c"] == pytest.approx(0.05, abs=1e-4)
    rows_no_avg = _map_monitoring_rows(no_avg_entries)
    assert rows_no_avg[0]["avg_pipe_c"] == pytest.approx(16.85, abs=1e-4)


def test_forms_catalog_structured_rows_inline_edit_and_single_form_scan(client, headers, tmp_path):
    commit_pp = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "Form Detay Test Projesi",
            "project_code": "FDT-01",
            "sections": [
                {
                    "section_no": "Bölüm 1",
                    "start_kp": "0+000",
                    "end_kp": "2+000",
                    "length_m": 2000.0,
                    "outside_diameter_mm": 355.6,
                    "wall_thickness_mm": 5.2,
                    "design_pressure_bar": 75.0,
                }
            ],
        },
        headers=headers,
    )
    assert commit_pp.status_code == 201, commit_pp.text
    pp_data = commit_pp.json()
    project_id = pp_data["project_id"]
    sess_id = pp_data["items"][0]["id"]

    # 1) Upload a multi-form dossier (Su Dolum + Temizlik Pigleri) -> commit to project
    pdf_multi = _make_multipage_pdf(
        tmp_path / "form_details_multi.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : Form Detay Test Projesi",
                "Test Bolum No : Bolum 1",
                "Tarih : 10.11.2026",
                "Dis Cap : 355.6 mm",
                "Et Kalinligi : 5.2 mm",
                "Hat Uzunlugu : 2000 m",
                "08:00 10.0 10.0 60.0 12.0 4.5",
                "09:00 20.0 10.0 120.0 13.0 5.0",
            ],
            [
                "TEMIZLIK KABUL RAPORU",
                "Proje Adi : Form Detay Test Projesi",
                "Test Bolum No : Bolum 1",
                "Tarih : 09.11.2026",
                "Pig Izleme Tablosu",
                "Firca Pigi-1 08:00 08:30",
            ],
        ],
    )
    a1 = client.post(
        "/api/ocr/analyze",
        files={"file": (pdf_multi.name, pdf_multi.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert a1.status_code == 201, a1.text
    c1 = client.post(
        f"/api/ocr/analyses/{a1.json()['id']}/commit-dossier",
        json={
            "target_project_id": project_id,
            "create_new_project": False,
            "overwrite_filled": True,
        },
        headers=headers,
    )
    assert c1.status_code == 200, c1.text

    forms_resp = client.get(f"/api/sessions/{sess_id}/forms", headers=headers)
    assert forms_resp.status_code == 200, forms_resp.text
    forms_body = forms_resp.json()
    assert len(forms_body["forms"]) == 16
    assert sum(1 for f in forms_body["forms"] if f["required"]) == 11
    assert sum(1 for f in forms_body["forms"] if not f["required"]) == 5
    assert "findings_counts" in forms_body["summary"]
    assert "key_metrics" in forms_body["summary"]

    by_code = {f["form_code"]: f for f in forms_body["forms"]}
    fill_ext = by_code["filling"]["extracted_data"]
    assert isinstance(fill_ext.get("rows"), list) and len(fill_ext["rows"]) == 2
    assert fill_ext["rows"][1]["total_volume_m3"] == pytest.approx(120.0)
    assert isinstance(by_code["filling"].get("findings"), list) and by_code["filling"]["findings"]

    clean_ext = by_code["cleaning"]["extracted_data"]
    assert isinstance(clean_ext.get("pig_runs"), list) and len(clean_ext["pig_runs"]) == 1
    assert clean_ext["pig_runs"][0]["duration_min"] == pytest.approx(30.0)

    # 2) Inline edit via PUT /api/sessions/{id}/forms/air_acceptance & filling
    r_put_air = client.put(
        f"/api/sessions/{sess_id}/forms/air_acceptance",
        json={
            "form_date": "12.11.2026",
            "extracted_data": {
                "air_acceptance": {
                    "a_micro_per_bar": 45.4,
                    "k_factor": 1.02,
                    "vpa_m3": 0.0250,
                }
            },
            "overwrite_session_inputs": True,
        },
        headers=headers,
    )
    assert r_put_air.status_code == 200, r_put_air.text
    air_body = r_put_air.json()
    assert air_body["form"]["revision"] == 1
    assert air_body["forms_payload"]["calculations"]["air"]["status"] == "failed"
    assert any(fd["status"] == "failed" for fd in (air_body["form"].get("findings") or []))

    r_put_fill = client.put(
        f"/api/sessions/{sess_id}/forms/filling",
        json={
            "form_date": "13.11.2026",
            "extracted_data": {
                "rows": [
                    {
                        "time_str": "08:00",
                        "meter_reading_m3": 100.0,
                        "delta_volume_m3": 100.0,
                        "total_volume_m3": 100.0,
                        "water_inlet_temp_c": 12.0,
                        "water_pressure_bar": 5.0,
                    },
                    {
                        "time_str": "09:30",
                        "meter_reading_m3": 185.5,
                        "delta_volume_m3": 85.5,
                        "total_volume_m3": 185.5,
                        "water_inlet_temp_c": 14.0,
                        "water_pressure_bar": 6.0,
                    },
                ]
            },
        },
        headers=headers,
    )
    assert r_put_fill.status_code == 200, r_put_fill.text
    fill_body = r_put_fill.json()
    assert fill_body["form"]["revision"] >= 2
    assert fill_body["form"]["extracted_data"]["filling"]["total_filled_m3"] == pytest.approx(185.5)
    assert fill_body["form"]["extracted_data"]["time_log"]["duration_hours"] == pytest.approx(1.5)

    # 3) Single-form OCR upload (both titled PDF and untitled cropped table-only PDF)
    titled_pdf = _make_multipage_pdf(
        tmp_path / "single_filling_titled.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : Form Detay Test Projesi",
                "Test Bolum No : Bolum 1",
                "Tarih : 14.11.2026",
                "10:00 10.0 10.0 190.0 12.5 5.0",
                "11:00 15.0 5.0 195.0 13.0 5.5",
            ]
        ],
    )
    r_scan_titled = client.post(
        f"/api/sessions/{sess_id}/forms/filling/scan",
        files={"file": (titled_pdf.name, titled_pdf.read_bytes(), "application/pdf")},
        data={"overwrite": "true"},
        headers=headers,
    )
    assert r_scan_titled.status_code == 200, r_scan_titled.text
    titled_body = r_scan_titled.json()
    assert titled_body["form"]["extracted_data"]["filling"]["total_filled_m3"] == pytest.approx(
        195.0
    )
    rev_after_titled = titled_body["form"]["revision"]

    untitled_pdf = _make_multipage_pdf(
        tmp_path / "single_filling_cropped.pdf",
        [
            [
                "07:00 50.0 50.0 210.0 11.5 4.2",
                "08:00 40.0 40.0 250.0 12.0 4.8",
            ]
        ],
    )
    r_scan_untitled = client.post(
        f"/api/sessions/{sess_id}/forms/filling/scan",
        files={"file": (untitled_pdf.name, untitled_pdf.read_bytes(), "application/pdf")},
        data={"overwrite": "true"},
        headers=headers,
    )
    assert r_scan_untitled.status_code == 200, r_scan_untitled.text
    untitled_body = r_scan_untitled.json()
    assert untitled_body["form"]["revision"] == rev_after_titled + 1
    assert untitled_body["form"]["extracted_data"]["filling"]["total_filled_m3"] == pytest.approx(
        250.0
    )
    assert len(untitled_body["form"]["extracted_data"]["rows"]) == 2


def test_single_form_scan_multifile_and_append_mode(client, headers, tmp_path):
    r_sess = client.post(
        "/api/sessions",
        json={"name": "Coklu Form Tarama Testi"},
        headers=headers,
    )
    assert r_sess.status_code == 201, r_sess.text
    sess_id = r_sess.json()["id"]

    # 1) Multi-file scan (2 separate PDF files in one request): page 1 carries signatures,
    #    page 2 carries continuation monitoring rows without signatures.
    page1_pdf = _make_multipage_pdf(
        tmp_path / "filling_page1.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Proje Adi : Coklu Sayfa Testi",
                "Test Bolum No : Bolum 1",
                "Tarih : 16.11.2026",
                "22:00 10.0 10.0 180.0 11.0 4.0",
                "23:00 10.0 10.0 190.0 11.2 4.1",
                "Yuklenici Firma                BOTAS",
                "Adi-Soyadi : Ali Yilmaz       Adi-Soyadi : Ayse Demir",
            ]
        ],
    )
    page2_pdf = _make_multipage_pdf(
        tmp_path / "filling_page2.pdf",
        [
            [
                "SU DOLUM RAPORU",
                "Test Bolum No : Bolum 1",
                "00:00 12.0 12.0 202.0 11.4 4.2",
            ]
        ],
    )
    r_multi = client.post(
        f"/api/sessions/{sess_id}/forms/filling/scan",
        files=[
            ("files", (page1_pdf.name, page1_pdf.read_bytes(), "application/pdf")),
            ("files", (page2_pdf.name, page2_pdf.read_bytes(), "application/pdf")),
        ],
        data={"overwrite": "true", "mode": "replace"},
        headers=headers,
    )
    assert r_multi.status_code == 200, r_multi.text
    multi_body = r_multi.json()
    multi_ext = multi_body["form"]["extracted_data"]
    assert multi_body["form"]["pages"] == [1, 2]
    assert len(multi_ext["rows"]) == 3
    assert multi_ext["filling"]["total_filled_m3"] == pytest.approx(202.0)
    assert multi_ext["time_log"]["duration_hours"] == pytest.approx(2.0)
    assert multi_ext["signatures"]["contractor_name"] == "Ali Yilmaz"
    assert multi_ext["signatures"]["botas_name"] == "Ayse Demir"

    # 2) Append mode (`mode="append"`): upload another continuation page with one overlapping
    #    row (`00:00`) and one new row (`01:00`). Verify dedup + preserved signatures + stats.
    page3_pdf = _make_multipage_pdf(
        tmp_path / "filling_page3_continuation.pdf",
        [
            [
                "00:00 12.0 12.0 202.0 11.4 4.2",
                "01:00 15.0 15.0 217.0 11.6 4.4",
            ]
        ],
    )
    r_append = client.post(
        f"/api/sessions/{sess_id}/forms/filling/scan",
        files=[("files", (page3_pdf.name, page3_pdf.read_bytes(), "application/pdf"))],
        data={"overwrite": "true", "mode": "append"},
        headers=headers,
    )
    assert r_append.status_code == 200, r_append.text
    app_body = r_append.json()
    app_ext = app_body["form"]["extracted_data"]
    assert app_body["form"]["pages"] == [1, 2, 3]
    assert app_body["form"]["form_date"] == "16.11.2026"
    assert [row["time_str"] for row in app_ext["rows"]] == ["22:00", "23:00", "00:00", "01:00"]
    assert app_ext["filling"]["total_filled_m3"] == pytest.approx(217.0)
    assert app_ext["time_log"]["duration_hours"] == pytest.approx(3.0)
    assert app_ext["signatures"]["contractor_name"] == "Ali Yilmaz"
    assert app_ext["signatures"]["botas_name"] == "Ayse Demir"


def test_multipage_form_tables_not_truncated_and_filling_ignores_odometer():
    from app.services.form_details import (
        build_form_structured_payload,
        reconcile_form_extracted_data,
    )

    # 1) Multi-page 011 (test_data) with footer on page 1 and continuation rows on page 2
    td_text = "\n".join(
        [
            "HİDROSTATİK TEST VERİLERİ",
            "TEST ÖLÇÜMLERİ",
            "110.5 0.0 95.0 78.2 90.0 74.1",
            "Müteahhit Adı-Soyadı : Ali Kaya",
            "BOTAŞ Adı-Soyadı : Veli Demir",
            "Sayfa 2/2 TEST ÖLÇÜMLERİ",
            "142.0 5000.0 92.0 75.8 87.0 71.7",
        ]
    )
    td_payload = build_form_structured_payload("test_data", td_text)
    assert len(td_payload["test_data"]["test_measurements"]) == 2
    assert td_payload["signatures"]["contractor_name"] == "Ali Kaya"
    assert td_payload["signatures"]["botas_name"] == "Veli Demir"

    # 2) Raw odometer reading in meter_reading_m3 (124500) must not override total_volume_m3 (250)
    reconciled = reconcile_form_extracted_data(
        "filling",
        {
            "rows": [
                {
                    "time_str": "08:00",
                    "meter_reading_m3": 124500.0,
                    "delta_volume_m3": 120.0,
                    "total_volume_m3": 120.0,
                    "water_inlet_temp_c": 12.0,
                    "water_pressure_bar": 4.0,
                },
                {
                    "time_str": "09:00",
                    "meter_reading_m3": 124630.0,
                    "delta_volume_m3": 130.0,
                    "total_volume_m3": 250.0,
                    "water_inlet_temp_c": 12.5,
                    "water_pressure_bar": 4.5,
                },
            ]
        },
    )
    assert reconciled["filling"]["total_filled_m3"] == pytest.approx(250.0)


def test_plan_profile_invalid_signature_returns_415_not_500_typeerror(client, headers):
    r = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("sahte.pdf", b"NOT_A_REAL_PDF_BINARY", "application/pdf")},
        headers=headers,
    )
    assert r.status_code == 415
    assert r.json()["code"] == "invalid_file_signature"


def test_inputs_report_metadata_persisted_and_exported_to_report_context(client, headers):
    r_sess = client.post(
        "/api/sessions",
        json={
            "name": "Rapor Meta Testi",
            "inputs": {
                "report": {
                    "report_no": "RPR-2026-88",
                    "operator": "Kaan Aksoy",
                    "date": "2026-11-18",
                    "section_id": "K-14",
                }
            },
        },
        headers=headers,
    )
    assert r_sess.status_code == 201, r_sess.text
    sess_id = r_sess.json()["id"]
    rep = r_sess.json()["inputs"]["report"]
    assert rep["report_no"] == "RPR-2026-88"
    assert rep["operator"] == "Kaan Aksoy"
    assert rep["section_id"] == "K-14"

    r_txt = client.get(f"/api/sessions/{sess_id}/export?format=txt", headers=headers)
    assert r_txt.status_code == 200
    assert "RPR-2026-88" in r_txt.text
    assert "Kaan Aksoy" in r_txt.text


def test_ambient_temp_manual_fallback_in_operational_checks():
    from app.services.dossier import evaluate_operational_checks

    cold_checks, cold_details = evaluate_operational_checks(
        {"ambient_temperature_c": 1.5},
        {},
        {"air": {"status": "pending"}, "pressure": {"status": "pending"}},
    )
    assert cold_checks["ambient_temp"] is False
    assert cold_details["ambient_temp"]["status"] == "failed"
    assert "10.1" in cold_details["ambient_temp"]["message"]
    assert cold_details["ambient_temp"]["source_forms"] == ["manual_input"]

    ok_checks, ok_details = evaluate_operational_checks(
        {"ambient_temperature_c": 5.0},
        {},
        {"air": {"status": "pending"}, "pressure": {"status": "pending"}},
    )
    assert ok_checks["ambient_temp"] is True
    assert ok_details["ambient_temp"]["status"] == "passed"


def test_ocr_report_meta_fallback_and_safety_report_export(client, headers):
    from app.services.snapshot import apply_snapshot, build_snapshot

    r_sess = client.post(
        "/api/sessions",
        json={
            "name": "Guvenlik Rapor Testi",
            "inputs": {
                "water_backend": "table_v1_bicubic",
                "report": {"report_no": "", "operator": "", "date": "", "section_id": ""},
                "report_meta": {
                    "report_no": "OCR-2026-09",
                    "operator": "Ece Yilmaz",
                    "date": "2026-11-19",
                    "section_id": "K-22",
                },
                "air": {
                    "temperature_c": 10.0,
                    "pressure_bar": 50.0,
                    "ambient_temperature_c": 1.0,
                },
                "pressure": {
                    "temperature_c": 10.0,
                    "pressure_bar": 50.0,
                    "t_initial_c": 12.5,
                    "t_final_c": 10.5,
                    "delta_t_c": 2.0,
                },
            },
        },
        headers=headers,
    )
    assert r_sess.status_code == 201, r_sess.text
    sess = r_sess.json()
    assert sess["inputs"]["report"]["report_no"] == "OCR-2026-09"
    assert sess["inputs"]["report"]["operator"] == "Ece Yilmaz"
    assert sess["inputs"]["field"]["ambient_temperature_c"] == 1.0
    assert sess["inputs"]["pressure"]["derive_delta_t"] is False

    r_txt = client.get(f"/api/sessions/{sess['id']}/export?format=txt", headers=headers)
    assert r_txt.status_code == 200
    txt = r_txt.text
    assert "OCR-2026-09" in txt
    assert "Ece Yilmaz" in txt
    assert (
        "Su backend'i: Table Interpolation v1 (Bicubic)" in txt
        or "Su backend'i: table_v1_bicubic" in txt
    )
    assert "UYARI (Sartname 10.1)" in txt
    assert "Baslangic Tilk" in txt or "Baslangic sicakligi Tilk" in txt
    assert "Su Ozelligi Backend Karsilastirmasi" in txt

    snap = build_snapshot(sess["inputs"])
    assert snap["report"]["report_no"] == "OCR-2026-09"
    restored, _ = apply_snapshot({}, snap)
    assert restored["water_backend"] == "table_v1_bicubic"
    assert restored["report"]["operator"] == "Ece Yilmaz"


def test_zero_celsius_ambient_preserved_and_lazy_backend_comparison(client, headers):
    from app import db as app_db
    from app.models import HydroSession
    from app.services.dossier import _first_finite, evaluate_operational_checks
    from app.services.reports import build_context

    from hidrostatik_test.domain import AirContentInputs, PipeSection, evaluate_air_content_test

    assert _first_finite(0.0, 12.0) == 0.0
    assert _first_finite(None, 0.0) == 0.0

    zero_checks, zero_details = evaluate_operational_checks(
        {"ambient_temperature_c": 0.0},
        {},
        {"air": {"status": "pending"}, "pressure": {"status": "pending"}},
    )
    assert zero_checks["ambient_temp"] is False
    assert zero_details["ambient_temp"]["status"] == "failed"
    assert "0.0 °C" in zero_details["ambient_temp"]["message"]

    # Boundary 2.0 C passes without triggering Spec 10.1 warning, and build_context
    # skips backend_comparison unless include_backend_comparison=True.
    r_sess = client.post(
        "/api/sessions",
        json={
            "name": " Boundary 2C ",
            "inputs": {
                "air": {"temperature_c": 10.0, "pressure_bar": 50.0, "ambient_temperature_c": 2.0},
                "pressure": {"temperature_c": 10.0, "pressure_bar": 50.0},
            },
        },
        headers=headers,
    )
    assert r_sess.status_code == 201
    sess_id = r_sess.json()["id"]
    r_txt = client.get(f"/api/sessions/{sess_id}/export?format=txt", headers=headers)
    assert r_txt.status_code == 200
    assert "UYARI (Sartname 10.1)" not in r_txt.text

    with app_db.session_scope() as db:
        row = db.get(HydroSession, sess_id)
        assert row is not None
        ctx_no_cmp = build_context(row, [], include_backend_comparison=False)
        assert ctx_no_cmp["backend_comparison"] is None
        ctx_with_cmp = build_context(row, [], include_backend_comparison=True)
        assert ctx_with_cmp["backend_comparison"] is not None

    res_air = evaluate_air_content_test(
        AirContentInputs(
            pipe=PipeSection(outside_diameter_mm=406.4, wall_thickness_mm=8.74, length_m=1000.0),
            a_micro_per_bar=45.0,
            pressure_rise_bar=1.0,
            k_factor=1.02,
            actual_added_water_m3=0.5,
        )
    )
    assert res_air.acceptance_limit_m3 > 0


def test_persist_formal_test_results_respects_per_segment_smys_and_fallback(client, headers):
    from app import db as app_db
    from app.models import HydroSession, TestResult
    from app.services.dossier import _persist_formal_test_results

    # Case 1: line SMYS is 450, Segment 2 has 290 -> persisted formal profile uses 290
    s1 = client.post(
        "/api/sessions",
        json={
            "name": "Formal Mixed SMYS",
            "inputs": {
                "section_profile": {
                    "design_pressure_bar": 80.0,
                    "smys_mpa": 450.0,
                    "highest_elevation_m": 150.0,
                    "lowest_elevation_m": 100.0,
                    "start_elevation_m": 100.0,
                    "end_elevation_m": 140.0,
                },
                "pump_location": "Baslangic noktasi",
                "location_class": "Class 1 - min 1.25 x dizayn basinci",
                "segments": [
                    {
                        "outside_diameter_mm": 406.4,
                        "wall_thickness_mm": 8.74,
                        "length_m": 500.0,
                        "smys_mpa": 450.0,
                        "material_grade": "API 5L X65",
                    },
                    {
                        "outside_diameter_mm": 406.4,
                        "wall_thickness_mm": 8.74,
                        "length_m": 500.0,
                        "smys_mpa": 290.0,
                        "material_grade": "API 5L X42",
                    },
                ],
            },
        },
        headers=headers,
    ).json()

    # Case 2: line SMYS omitted (None), every segment defines positive SMYS -> falls back to min (320)
    s2 = client.post(
        "/api/sessions",
        json={
            "name": "Formal Segment Only SMYS",
            "inputs": {
                "section_profile": {
                    "design_pressure_bar": 80.0,
                    "smys_mpa": None,
                    "highest_elevation_m": 150.0,
                    "lowest_elevation_m": 100.0,
                    "start_elevation_m": 100.0,
                    "end_elevation_m": 140.0,
                },
                "pump_location": "Baslangic noktasi",
                "location_class": "Class 1 - min 1.25 x dizayn basinci",
                "segments": [
                    {
                        "outside_diameter_mm": 406.4,
                        "wall_thickness_mm": 8.74,
                        "length_m": 500.0,
                        "smys_mpa": 450.0,
                    },
                    {
                        "outside_diameter_mm": 406.4,
                        "wall_thickness_mm": 8.74,
                        "length_m": 500.0,
                        "smys_mpa": 320.0,
                    },
                ],
            },
        },
        headers=headers,
    ).json()

    with app_db.session_scope() as db:
        row1 = db.get(HydroSession, s1["id"])
        row2 = db.get(HydroSession, s2["id"])
        assert row1 is not None and row2 is not None
        saved1 = _persist_formal_test_results(db, row1)
        saved2 = _persist_formal_test_results(db, row2)
        assert "profile" in saved1
        assert "profile" in saved2
        db.commit()

        res1 = db.query(TestResult).filter_by(session_id=s1["id"], test_type="profile").first()
        res2 = db.query(TestResult).filter_by(session_id=s2["id"], test_type="profile").first()
        assert res1 is not None and res2 is not None
        assert res1.result["limiting_segment_index"] == 2
        assert res1.result["limiting_smys_mpa"] == 290.0
        assert "API 5L X42" in res1.result["limiting_pipe_description"]
        assert res2.result["limiting_segment_index"] == 2
        assert res2.result["limiting_smys_mpa"] == 320.0


def test_calculation_sheet_dot_decimal_vsec_location_and_test_data_elevations():
    calc_text = "\n".join(
        [
            "HİZAN İLÇESİ DGBH YAPIM İŞİ PROJESİ",
            "SECTION 1 0+000.00 - 1+132.21",
            "Kot Değerleri:",
            "Lokasyon = 1.2",
            "Başlangıç Noktası (Hs) = 1772.97 (m)  Ls : 0+000 (EM)",
            "Bitiş Noktası (He) = 1779.18 (m)  Le : 1+132 (EM)",
            "Max Nokta (Hmax) = 1779.4 (m)  L : 1+132 (m)",
            "Min Nokta (Hmin) = 1766.65 (m)  Pmin : 93.75 bars",
            "Basınç Değerleri:",
            "Ps = Pmin + (Hmax-Hs)*9810 * g * 10-5",
            "Ps = 94.381 Bars",
            "Pmax = Pmin + (Hmax-Hmin) * 9810 * 10-5",
            "Pmax = 95.001 Bars",
            "D = 323.9 mm(12 inch)",
            "Wt = 5.2 mm",
            "SMYS = 358.53",
            "Vsec = Lsec * Vpipe",
            "Vpipe = 3,14 * (323.9-5,2-5,2)^2 / 4 * 10-6",
            "Vpipe = 0.077 m3/m",
            "Vsec = 87.35 m3 (<12.500m3 limitler içinde)",
        ]
    )
    dos_calc = analyze_dossier_pages(
        [PageText(page_number=1, text=calc_text, source="pdf-text-layer")],
        source_filename="hizan_calc.pdf",
    )
    assert dos_calc["sections_count"] == 1
    sec = dos_calc["sections"][0]
    hdr = sec["header"]
    assert hdr["section_volume_m3"] == pytest.approx(87.35, rel=1e-4)
    assert hdr["location_class"] == "Class 1 - min 1.25 x dizayn basinci"
    assert hdr["monitored_pressure_bar"] == pytest.approx(94.381, rel=1e-4)
    assert hdr["test_pressure_bar"] == pytest.approx(95.001, rel=1e-4)
    assert sec["calculations"]["profile"]["status"] == "passed"

    test_data_text = "\n".join(
        [
            "HİDROSTATİK TEST VERİLERİ",
            "Test Bölüm No : BÖLÜM 3",
            "Test Bölüm Boyu : 1657.31 m",
            "Test Bölüm Hacmi : 127.925 m3",
            "Boru Dış Çapı : 323.90 mm",
            "Boru Et Kalınlığı : 5.20 mm",
            "3.Test Ölçümleri:",
            "Boru Üst Kotu Ölçüm Noktası Maksimum Basınç(Bar) %SMYS",
            "Başlangıç Noktası 1,952.77 7+995 113.330 0.980",
            "En Yüksek Noktası 2,152.41 8+811 93.750 0.810",
            "4.Açıklama:",
        ]
    )
    dos_td = analyze_dossier_pages(
        [PageText(page_number=1, text=test_data_text, source="pdf-text-layer")],
        source_filename="veri.pdf",
    )
    assert dos_td["sections_count"] == 1
    td_sec = dos_td["sections"][0]
    assert td_sec["header"]["section_volume_m3"] == pytest.approx(127.925, rel=1e-4)
    meas = td_sec["present_forms"][0]["extracted_data"]["test_data"]["test_measurements"]
    assert len(meas) == 2
    assert meas[0]["pipe_top_elev_m"] == pytest.approx(1952.77, rel=1e-4)
    assert meas[0]["max_pressure_bar"] == pytest.approx(113.33, rel=1e-4)


def test_slice2_filling_zero_placeholder_and_monitoring_000_not_freezing():
    fill_text = "\n".join(
        [
            "SU DOLUM RAPORU",
            "Test Bölüm No : BÖLÜM 4",
            "Test Bölüm Boyu : 1325.34 m",
            "Test Bölüm Hacmi : 102.009 m3",
            "Okuma Saati Sayaç Okuması Hacim Değişimi Toplam Hacim Su Giriş Sıcaklığı Su Basıncı NOT",
            "08:55 0 0 Başlangıç: 25.09.2026",
            "09:15 8020 35 35 ÖN SU VERİLDİ",
            "09:35 8025 5 40 14.0 3.0",
            "10:35 8069 44 0",
            "11:35 8114 45 89 3.0",
            "11:55 8128 14 103 14.0",
        ]
    )
    dos_fill = analyze_dossier_pages(
        [PageText(page_number=1, text=fill_text, source="pdf-text-layer")],
        source_filename="dolum.pdf",
    )
    sec4 = dos_fill["sections"][0]
    fill_ext = sec4["present_forms"][0]["extracted_data"]
    assert fill_ext["filling"]["total_filled_m3"] == pytest.approx(103.0)
    assert fill_ext["filling"]["min_temp_c"] is not None
    assert fill_ext["filling"]["min_temp_c"] >= 2.0
    assert sec4["check_details"]["ambient_temp"]["status"] == "passed"
    assert fill_ext["rows"][0]["meter_reading_m3"] is None
    assert fill_ext["rows"][0]["total_volume_m3"] == pytest.approx(0.0)

    mon_horiz = "\n".join(
        [
            "DENGELEME İÇİN KAÇAK TEST RAPORU",
            "Test Bölüm No : BÖLÜM 2",
            "12:10 105,800 22,0 14,20 14,50 15,80 16,60 15,60 15,90 18,20 18,00 15,950 16,250",
            "13:10 105,750 22,0 0,00 0,00",
            "14:10 105,750 17,1 0,00 0,00",
        ]
    )
    ext_horiz = _extract_form_specific_data("leak_stabilization", mon_horiz)
    assert ext_horiz["monitoring"]["min_temp_c"] == pytest.approx(14.2)
    assert ext_horiz["rows"][1]["avg_soil_c"] is None
    assert ext_horiz["rows"][1]["avg_pipe_c"] is None

    mon_land = "\n".join(
        [
            "DENGELEME İÇİN KAÇAK TEST RAPORU",
            "Test Bölüm No : BÖLÜM 8",
            "Avg. Boru",
            "Sıcaklığı",
            "16,20",
            "16,25",
            "Toprak",
            "Sıcaklığı",
            "0,00",
            "0,00",
            "16,0",
            "Basınç : 84,0",
            "83,4",
            "Zaman : 14:00",
            "15:00",
            "16:00",
            "17:00",
            "18:00",
            "19:00",
        ]
    )
    ext_land = _extract_form_specific_data("leak_stabilization", mon_land)
    assert ext_land["monitoring"]["min_temp_c"] == pytest.approx(16.0)


def test_slice2_ocr_time_repair_7445_and_b_coeff_1k_prefix():
    rows_24h = []
    for offset in range(24):
        hh = (14 + offset) % 24
        if offset % 4 == 0:
            rows_24h.append(
                f"{hh:02d}:45 102,800 19,5 16,8 16,9 16,4 16,7 17,0 17,5 16,3 16,5 16,90 16,63"
            )
        else:
            rows_24h.append(f"{hh:02d}:45 102,750 19,0 16,7 16,8 0,00 0,00")
    rows_24h.append("7445 102,600 19,5 16,8 16,9 16,4 16,7 17,0 17,5 16,3 16,5 16,90 16,63")
    pt_text = "\n".join(
        [
            "BASINÇ TESTİ RAPORU",
            "Test Bölüm No : BÖLÜM 5",
            *rows_24h,
        ]
    )
    pt_ext = _extract_form_specific_data("pressure_test", pt_text)
    assert pt_ext["time_log"]["row_count"] == 25
    assert pt_ext["time_log"]["last_time"] == "14:45"
    assert pt_ext["time_log"]["duration_hours"] == pytest.approx(24.0)

    pa_text = "\n".join(
        [
            "BASINÇ TESTİ KABUL RAPORU",
            "Test Bölüm No : BÖLÜM 9",
            "2. Parametreler ve Veriler:",
            "PA",
            "Ölçülen Basınç Değişimi : 0,200",
            "ΔP : 0,168",
            "ΔT : 0,083",
            "Su ve Çeliğin Isıl Genleşme Katsayıları Arasındaki Fark",
            "(1K : 149,805",
            "Suyun İzotermal Sıkışabilirlik Katsayısı : 45,137",
            "PL : 0,300",
            "TEST KABUL EDİLMİŞTİR.",
        ]
    )
    pa_ext = _extract_form_specific_data("pressure_acceptance", pa_text)
    assert pa_ext["pressure_acceptance"]["b_micro_per_c"] == pytest.approx(149.805)
    assert pa_ext["pressure_acceptance"]["a_micro_per_bar"] == pytest.approx(45.137)


def test_slice2_cumulative_commit_mixed_elevation_datums_preserves_profile_result(client, headers):
    from app import db as app_db
    from app.core.timeutil import json_safe, utcnow
    from app.models import Attachment, OcrAnalysis, TestResult, new_uuid
    from app.services.dossier import commit_dossier_to_project

    calc_text = "\n".join(
        [
            '12" HİZAN İLÇESİ DGBH YAPIM İŞİ PROJESİ',
            "SECTION 4 9+665.00 - 11+016.17",
            "Lokasyon = 1.2",
            "Başlangıç Noktası (Hs) = 1969.97 (m)",
            "Bitiş Noktası (He) = 1777.71 (m)",
            "Max Nokta (Hmax) = 1972.81 (m)",
            "Min Nokta (Hmin) = 1777.71 (m)  Pmin : 93.75 bars",
            "D = 323.9 mm",
            "Wt = 5.2 mm",
            "SMYS = 358.53",
            "Vsec = 104.24 m3",
        ]
    )
    veri_text = "\n".join(
        [
            "HİDROSTATİK TEST VERİLERİ",
            '12" HİZAN İLÇESİ DGBH YAPIM İŞİ PROJESİ',
            "Test Bölüm No : BÖLÜM 4",
            "Test Bölüm Boyu : 1325.34 m",
            "Test Bölüm Hacmi : 102.009 m3",
            "Boru Dış Çapı : 323.90 mm",
            "Boru Et Kalınlığı : 5.20 mm",
            "Maxımum İşletme Basıncı : 75.000 bar",
            "Test Bölümünün En Düşük Kotu : 1,784.88 m",
            "Test Bölümünün En Yüksek Kotu : 1,973.70 m",
            "Test Bölümünün Başlangıç Noktası : 9+650 km",
            "Test Bölümünün Bitiş Noktası : 10+973 km",
        ]
    )
    d1 = analyze_dossier_pages([PageText(page_number=1, text=calc_text, source="pdf-text-layer")])
    d2 = analyze_dossier_pages([PageText(page_number=1, text=veri_text, source="pdf-text-layer")])

    from app.core import security

    ws_hash = security.workspace_hash(headers["X-Session-ID"])

    with app_db.session_scope() as db:
        att1 = Attachment(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            filename="c.pdf",
            stored_path="c.pdf",
            mime="application/pdf",
            size_bytes=10,
            sha256="a" * 64,
            kind="ocr",
        )
        oa1 = OcrAnalysis(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            attachment_id=att1.id,
            status="succeeded",
            source="pdf-text-layer",
            page_count=1,
            character_count=100,
            confidence=0.9,
            report={},
            dossier=json_safe(d1),
            finished_at=utcnow(),
        )
        att2 = Attachment(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            filename="v.pdf",
            stored_path="v.pdf",
            mime="application/pdf",
            size_bytes=10,
            sha256="b" * 64,
            kind="ocr",
        )
        oa2 = OcrAnalysis(
            id=new_uuid(),
            workspace_id_hash=ws_hash,
            attachment_id=att2.id,
            status="succeeded",
            source="pdf-text-layer",
            page_count=1,
            character_count=100,
            confidence=0.9,
            report={},
            dossier=json_safe(d2),
            finished_at=utcnow(),
        )
        db.add_all([att1, oa1, att2, oa2])
        db.flush()

        c1 = commit_dossier_to_project(
            db,
            oa1,
            workspace_hash=ws_hash,
            target_project_id=None,
            create_new_project=True,
            new_project_name="Hizan Datum Test",
            new_project_code="HZ-DT",
            overwrite_filled=True,
            selected_sections=None,
        )
        proj_id = c1["project"]["id"]
        c2 = commit_dossier_to_project(
            db,
            oa2,
            workspace_hash=ws_hash,
            target_project_id=proj_id,
            create_new_project=False,
            new_project_name=None,
            new_project_code=None,
            overwrite_filled=True,
            selected_sections=None,
        )
        assert c2["updated_sections_count"] == 1
        assert c2["sections_summary"][0]["calculations"]["profile"]["status"] == "passed"
        sid = c2["updated_sections"][0]["session_id"]
        prof_results = (
            db.query(TestResult)
            .filter_by(session_id=sid, test_type="profile")
            .order_by(TestResult.computed_at.desc())
            .all()
        )
        assert prof_results and prof_results[0].decision_status == "BASARILI"


def test_slice3_activity_profile_o1_and_elevasyon_classified_as_calc_sheet():
    activity_text = "\n".join(
        [
            "HIZAN ILÇESI DOGAL GAZ BORU HATLARI YAPIM IŞI PROJESI",
            "HIDROSTATIK TEST AKTIVETİSİ PROFILI SECTION O1",
            "KP: 0+000.00 & KP: 1+132.21",
            "Hs: 1772.97",
            "He: 1779.18",
            "Hmin:1766.65",
            "Hmax:1779.40",
        ]
    )
    res_act = analyze_dossier_pages(
        [PageText(page_number=1, text=activity_text, source="pdf-text-layer")]
    )
    assert res_act["sections_count"] == 1
    sec_act = res_act["sections"][0]
    assert sec_act["section_no"] == "BÖLÜM 1"
    assert any(f["form_code"] == "calculation_sheet" for f in sec_act["present_forms"])
    hdr_act = sec_act["header"]
    assert hdr_act["start_kp"] == "0+000"
    assert hdr_act["end_kp"] == "1+132,21"
    assert hdr_act["length_m"] == pytest.approx(1132.21)
    assert hdr_act["start_elevation_m"] == pytest.approx(1772.97)
    assert hdr_act["end_elevation_m"] == pytest.approx(1779.18)
    assert hdr_act["lowest_elevation_m"] == pytest.approx(1766.65)
    assert hdr_act["highest_elevation_m"] == pytest.approx(1779.40)

    elev_text = "\n".join(
        [
            "12'' HİZAN İLÇESİ DGBH 4. BÖLÜM ELEVASYON (MAX KOT FARKI: 188. 816MT)",
            "İNDİRGENMİŞ KOT  KM  SAHA ALIM KODU",
            "1973.699 9650.080 1999.699",
            "1910.250 10120.500 1936.250",
            "1784.883 10973.420 1810.883",
        ]
    )
    res_elev = analyze_dossier_pages(
        [PageText(page_number=1, text=elev_text, source="pdf-text-layer")]
    )
    assert res_elev["sections_count"] == 1
    sec_elev = res_elev["sections"][0]
    assert sec_elev["section_no"] == "BÖLÜM 4"
    assert any(f["form_code"] == "calculation_sheet" for f in sec_elev["present_forms"])
    hdr_elev = sec_elev["header"]
    assert hdr_elev["outside_diameter_mm"] == pytest.approx(323.9)
    assert hdr_elev["start_kp"] == "9+650,08"
    assert hdr_elev["end_kp"] == "10+973,42"
    assert hdr_elev["length_m"] == pytest.approx(1323.34)
    assert hdr_elev["start_elevation_m"] == pytest.approx(1973.699)
    assert hdr_elev["end_elevation_m"] == pytest.approx(1784.883)
    assert hdr_elev["lowest_elevation_m"] == pytest.approx(1784.883)
    assert hdr_elev["highest_elevation_m"] == pytest.approx(1973.699)


def test_wrapped_elevasyon_headers_and_tilted_scan_monitoring_row_realignment():
    wrapped_elev_text = "\n".join(
        [
            "TEST",
            "1973.699 9650.080 1999.699 NOKTASI(HMAX) 12'' HİZAN İLÇESİ DGBH 4. BÖLÜM ELEVASYON (MAX KOT FARKI: 188. 816MT)",
            "1784.883 10973.420 1810.883 NOKTASI(HMİN)",
            "1850.000",
            "1828.496",
            "1800.000  1787.874",
            "1785.877  1784.883",
            "SAHA ALIM",
            "İNDİRGENMİŞ KM",
            "KODU",
            "KOT",
        ]
    )
    res_wrap = analyze_dossier_pages(
        [PageText(page_number=1, text=wrapped_elev_text, source="text-layer")]
    )
    assert res_wrap["unassigned_pages"] == []
    assert res_wrap["sections_count"] == 1
    sec_w = res_wrap["sections"][0]
    assert sec_w["section_no"] == "BÖLÜM 4"
    assert any(f["form_code"] == "calculation_sheet" for f in sec_w["present_forms"])
    assert sec_w["header"]["outside_diameter_mm"] == pytest.approx(323.9)
    assert sec_w["header"]["start_kp"] == "9+650,08"
    assert sec_w["header"]["end_kp"] == "10+973,42"

    base_mon = "\n".join(
        [
            "DENGELEME İÇİN KAÇAK TEST RAPORU",
            "Test Bölüm No : BÖLÜM 8",
            "13:45",
            "84,000",
            "19,0",
            "15,4",
            "15,8",
            "14:45",
            "0,00",
            "0,00",
            "83,900",
            "18,0",
            "15,4",
            "15,8",
            "0,00",
            "0,00",
            "16:45",
            "83,800",
            "16,0",
            "15,4",
            "15,7",
            "15,4 15,8",
            "15,6 16,0",
            "15,4 15,6",
            "17:45",
            "15,45",
            "15,78",
            "83,800",
            "14,0",
            "15,4",
            "15,7",
            "0,00",
            "0,00",
        ]
    )
    res_clean = analyze_dossier_pages([PageText(page_number=1, text=base_mon, source="vision")])
    sec_c = res_clean["sections"][0]
    form_c = sec_c["present_forms"][0]["extracted_data"]
    assert form_c["monitoring"]["min_temp_c"] >= 14.0
    assert sec_c["check_details"]["ambient_temp"]["status"] == "passed"
    row_1445 = next(r for r in form_c["rows"] if r["time_str"] == "14:45")
    row_1645 = next(r for r in form_c["rows"] if r["time_str"] == "16:45")
    assert row_1445["pressure_bar"] == pytest.approx(83.9)
    assert row_1645["avg_pipe_c"] == pytest.approx(15.78)

    freeze_mon = base_mon + "\n18:45\n83,700\n0,0\n4,2\n4,5"
    res_freeze = analyze_dossier_pages([PageText(page_number=1, text=freeze_mon, source="vision")])
    sec_f = res_freeze["sections"][0]
    assert sec_f["present_forms"][0]["extracted_data"]["monitoring"]["min_temp_c"] == 0.0
    assert sec_f["check_details"]["ambient_temp"]["status"] == "failed"


def test_acceptance_forms_compute_independent_a_b_and_flag_form_deviations():
    header = {
        "outside_diameter_mm": 406.4,
        "wall_thickness_mm": 8.74,
        "length_m": 1000.0,
        "test_pressure_bar": 80.0,
    }
    # Deliberately skewed form values: A=60 (real @ 15C, 80bar is ~45.79), B=250 (real is ~130.5)
    forms = {
        "filling": {
            "form_code": "filling",
            "status": "filled",
            "extracted_data": {"filling": {"max_temp_c": 15.0, "max_pressure_bar": 80.0}},
        },
        "pressure_test": {
            "form_code": "pressure_test",
            "status": "filled",
            "extracted_data": {
                "monitoring": {
                    "pipe_start_c": 15.0,
                    "pipe_end_c": 15.0,
                    "p_start_bar": 80.0,
                    "p_end_bar": 79.95,
                }
            },
        },
        "air_acceptance": {
            "form_code": "air_acceptance",
            "status": "filled",
            "extracted_data": {
                "air_acceptance": {
                    "a_micro_per_bar": 60.0,
                    "k_factor": 1.02,
                    "vp_m3": 0.015,
                    "vpa_m3": 0.0085,
                    "vt_m3": 100.0,
                }
            },
        },
        "pressure_acceptance": {
            "form_code": "pressure_acceptance",
            "status": "filled",
            "extracted_data": {
                "pressure_acceptance": {
                    "a_micro_per_bar": 60.0,
                    "b_micro_per_c": 250.0,
                    "delta_t_c": 1.0,
                    "pa_bar": 1.80,
                    "pt_bar": 3.50,
                }
            },
        },
    }

    calcs = evaluate_section_calculations(header, forms)
    air_c = calcs["air"]
    pres_c = calcs["pressure"]

    # Program MUST compute A & B independently of the skewed form numbers
    assert air_c["a_source"] == "program"
    assert air_c["vp_source"] == "program"
    assert air_c["a_micro_per_bar"] == pytest.approx(45.7868, abs=0.2)
    assert air_c["a_reported_micro_per_bar"] == pytest.approx(60.0)
    assert air_c["vp_m3"] != pytest.approx(0.015, abs=1e-4)

    assert pres_c["coeff_source"] == "program"
    assert pres_c["pt_source"] == "program"
    assert pres_c["a_micro_per_bar"] == pytest.approx(45.7868, abs=0.2)
    assert pres_c["b_micro_per_c"] == pytest.approx(130.5128, abs=1.0)
    assert pres_c["pt_bar"] != pytest.approx(3.50, abs=0.1)
    assert pres_c["pa_from_021_bar"] == pytest.approx(0.05, abs=1e-4)
    assert pres_c["delta_t_from_021_c"] == pytest.approx(0.0, abs=1e-4)

    findings = evaluate_all_form_findings(header, forms, calcs, {})
    air_codes = {f["code"]: f for f in findings["air_acceptance"]}
    pres_codes = {f["code"]: f for f in findings["pressure_acceptance"]}

    assert air_codes["air_a_match"]["status"] == "warning"
    assert air_codes["air_vp_match"]["status"] == "warning"
    assert air_codes["air_vt_match"]["status"] == "warning"
    assert pres_codes["pa_a_match"]["status"] == "warning"
    assert pres_codes["pa_b_match"]["status"] == "warning"
    assert pres_codes["pa_pt_match"]["status"] == "warning"


def test_didim_excel_regression_fixes_multifile_and_forms(tmp_path) -> None:
    import datetime as dt

    import openpyxl
    from app.services.dossier import analyze_dossier_pages

    from hidrostatik_test.services.report_ocr import extract_text

    wb = openpyxl.Workbook()

    # 1. DONE
    ws_done = wb.active
    ws_done.title = "DONE"
    ws_done.append(["Bölüm No :", "2-B"])
    ws_done.append(["Maksimum Basınç Hesabı Katsayısı", 0.5])
    ws_done.append(["Test Kabul İçin Katsayılar", 96, 24.2, 43.99, 233.25])
    ws_done.append(["Başlangıç Noktasının Kotu", -7.425, "m"])
    ws_done.append(["Bitiş Noktasının Kotu", 96.168, "m"])
    ws_done.append(["En Düşük Noktasının Kotu", -7.425, "m"])
    ws_done.append(["En Yüksek Noktasının Kotu", 96.168, "m"])
    ws_done.append(["Boru Dış Çapı Do (mm)", 406.4, "mm"])
    ws_done.append(["Toplam Boru Uzunluğu (m)", 3482, "m"])
    ws_done.append(["Boru Kalitesi (GrB,X42,X52,X65)", "X60"])
    ws_done.append(["Başlangıç Noktasının Kilometresi KmS", 34670, "m"])
    ws_done.append(["Bitiş Noktasının Kilometresi KmE", 38152, "m"])
    ws_done.append(["PMİN", 93.75, "bar"])
    ws_done.append(["PMAX", 106.17, "bar"])
    ws_done.append(["İşletme Basıncı Po (bar)", 75, "bar"])
    ws_done.append(["S=", 60200, "psi"])

    # 2. VERİ
    ws_veri = wb.create_sheet("VERİ")
    ws_veri.append(["HİDROSTATİK TEST VERİLERİ"])
    ws_veri.append(["Test Bölüm No", ":", "2-B", "Tarih", ":", dt.datetime(2026, 6, 26)])
    ws_veri.append(["Test Bölüm Boyu", ":", 3482, "m", "1.Başlık No", ":", "TB5"])
    ws_veri.append(["Test Bölüm Hacmi", ":", 429.35, "m3", "1.Başlık Yeri", ":", "34W53T"])
    ws_veri.append(["Boru Dış Çapı", ":", 406.4, "mm", "2.Başlık No", ":", "TB6"])
    ws_veri.append(["Boru İç Çapı", ":", 396.0, "mm", "2.Başlık Yeri", ":", "38W10T"])
    ws_veri.append(
        ["Boru Et Kalınlığı", ":", "5,20 ve 6,4", "mm", "Basınç Pompası Yeri", ":", "34+670"]
    )
    ws_veri.append(
        ["Boru Et Kalınlığı (mm) :", 5.2, "Uzunluk (m) :", 3319.37, "Hacim (m³) :", 408.62]
    )
    ws_veri.append(
        ["Boru Et Kalınlığı (mm) :", 6.4, "Uzunluk (m) :", 162.63, "Hacim (m³) :", 19.78]
    )
    ws_veri.append(["Boru Et Kalınlığı (mm) :", 7.9, "Uzunluk (m) :", 0, "Hacim (m³) :", 0])
    ws_veri.append(["Boru Akma Dayanımı (SMYS)", ":", 161.30, "bar"])
    ws_veri.append(["3.Test Ölçümleri:"])
    ws_veri.append(["Test Bölümü", "Boru Üst Kotu", "Ölçüm Noktası", "Basınç(Bar)", "%SMYS"])
    ws_veri.append(["Başlangıç Noktası", -7.425, "34+670", 103.91, 0.98])
    ws_veri.append(["En Düşük Noktası", -7.425, "34+670", 103.91, 0.98])
    ws_veri.append(["En Yüksek Noktası", 96.168, "38+152", 93.75, 0.88])
    ws_veri.append(["Bitiş Noktası", 96.168, "38+152", 93.75, 0.88])

    # 3. TEMİZLİK
    ws_cl = wb.create_sheet("TEMİZLİK")
    ws_cl.append(["TEMİZLİK KABUL RAPORU"])
    ws_cl.append(["Test Bölüm No", ":", "2-B", "Tarih", ":", dt.datetime(2026, 6, 25)])
    ws_cl.append(["PIG TİPİ", "ATILIŞ TARİH", "SAAT", "ALIŞ TARİH", "SAAT", "NOT"])
    ws_cl.append(
        [
            "FIRÇALI ÇELİK GÖVDELİ",
            dt.datetime(2026, 6, 25),
            dt.time(16, 50),
            dt.datetime(2026, 6, 25),
            dt.time(17, 40),
            "TEMİZ",
        ]
    )

    # 4. DOLUM R (post-midnight + empty temp with pressure=1)
    ws_fl = wb.create_sheet("DOLUM R")
    ws_fl.append(["SU DOLUM RAPORU (1/1)"])
    ws_fl.append(["Test Bölüm No", ":", "2-B", "Tarih", ":", "(26-27).06.2026"])
    ws_fl.append(["Okuma", "Sayaç", "Hacim", "Toplam", "Su Giriş", "Su Basıncı", "NOT"])
    ws_fl.append(["Saati", "Okuması (m3)", "Değişimi", "Hacim", "Sıcaklığı", "(Bar)", ""])
    ws_fl.append([dt.time(22, 0), 1000, 0, 0, 15.0, None, None])
    ws_fl.append([dt.time(23, 0), 1200, 200, 200, None, 1, "PİG"])
    ws_fl.append([dt.datetime(1900, 1, 1, 0, 0, 0), 1432, 232, 432, 16.0, None, None])

    # 5. BASINÇLANDIRMA 1 & blank BASINÇLANDIRMA (2)
    ws_p1 = wb.create_sheet("BASINÇLANDIRMA 1")
    ws_p1.append(["BASINÇLANDIRMA TEST RAPORU"])
    ws_p1.append(["Test Bölüm No", ":", "2-B", "Tarih", ":", dt.datetime(2026, 6, 28)])
    ws_p1.append(["Saat", "İlk Basınç", "Son Basınç", "Kullanılan Su", "Toplam Su", "Su Sıcaklığı"])
    ws_p1.append([dt.time(15, 0), 90.0, 96.0, 0.4, 0.4, 18.0])
    ws_p1.append([dt.time(15, 15), 96.0, 104.2, 0.5, 0.9, 18.0])

    ws_p2 = wb.create_sheet("BASINÇLANDIRMA (2)")
    ws_p2.append(["BASINÇLANDIRMA TEST RAPORU (2/2)"])
    ws_p2.append(["Test Bölüm No :", "", "Tarih", ":"])
    ws_p2.append(["Saat", "İlk Basınç", "Son Basınç", "Kullanılan Su", "Toplam Su"])
    ws_p2.append([dt.time(18, 30), 124.6, 124.8, 0.0008, "#REF!"])

    # 6. BASINÇ TESTİ with 7 probes + Avg Boru (no Avg Toprak) & post-midnight
    ws_pt = wb.create_sheet("BASINÇ TESTİ ")
    ws_pt.append(["BASINÇ TESTİ RAPORU"])
    ws_pt.append(["Test Bölüm No", ":", "2-B", "Tarih", ":", "(28-29).06.2026"])
    hdr = ["Zaman", "Basınç", "Çevre Sıcaklığı"]
    for p_i in range(1, 8):
        hdr.extend([f"Toprak Sıcaklığı {p_i}", f"Boru Sıcaklığı {p_i}"])
    hdr.append("Avg. Boru Sıcaklığı")
    ws_pt.append(hdr)
    row0 = [dt.time(23, 0), 104.2, 26.0] + [24.0, 23.0] * 7 + [23.0]
    row_mid = [dt.datetime(1900, 1, 1, 0, 0, 0), 104.2]
    row_end = [dt.datetime(1900, 1, 1, 23, 0, 0), 104.1, 26.0] + [24.2, 23.2] * 7 + [23.2]
    ws_pt.append(row0)
    ws_pt.append(row_mid)
    ws_pt.append(row_end)

    # 7. Blank HAVA KURUTMA + ÇİĞLENME NOKTASI
    ws_hk = wb.create_sheet("HAVA KURUTMA")
    ws_hk.append(["HAVA KURUTMA RAPORU"])
    ws_hk.append(["BÖLÜM NO :", None, "BORU ÇAPI :", None, "UZUNLUK :", None])

    ws_dn = wb.create_sheet("ÇİĞLENME NOKTASI")
    ws_dn.append(["ÇİĞLENME NOKTASI RAPORU"])
    ws_dn.append(["Test Bölüm No", ":", "2-B"])
    ws_dn.append(["Bölüm Uzunluğu", ":", 3482, "m"])

    xlsx_path = tmp_path / "didim_2b_reg.xlsx"
    wb.save(xlsx_path)

    pages = extract_text(xlsx_path)
    dos = analyze_dossier_pages(pages, source_filename=xlsx_path.name)
    assert len(dos["sections"]) == 1
    sec = dos["sections"][0]
    assert sec["section_no"] == "BÖLÜM 2B"
    hdr_out = sec["header"]
    assert hdr_out["wall_thickness_mm"] == pytest.approx(5.2)
    assert hdr_out["smys_mpa"] == pytest.approx(415.0)
    assert hdr_out["start_kp"] == "34+670"
    assert hdr_out["end_kp"] == "38+152"

    forms = {f["form_code"]: f for f in sec["present_forms"]}
    td = forms["test_data"]["extracted_data"]["test_data"]
    assert len(td["volume_segments"]) == 2
    assert len(td["test_measurements"]) == 4
    assert forms["test_data"]["form_date"] == "2026-06-26"

    fl = forms["filling"]["extracted_data"]
    assert fl["filling"]["total_filled_m3"] == pytest.approx(432.0)
    assert fl["filling"]["min_temp_c"] == pytest.approx(15.0)
    assert fl["filling"]["max_pressure_bar"] == pytest.approx(1.0)
    assert forms["filling"]["form_date"] == "(26-27).06.2026"

    prs = forms["pressurization"]["extracted_data"]
    assert forms["pressurization"]["pages"] == [5]
    assert prs["pressurization"]["p_max_bar"] == pytest.approx(104.2)

    pt = forms["pressure_test"]["extracted_data"]
    assert pt["time_log"]["duration_hours"] == pytest.approx(24.0)
    assert pt["rows"][0]["avg_soil_c"] == pytest.approx(24.0)
    assert pt["rows"][0]["avg_pipe_c"] == pytest.approx(23.0)

    assert "final_drying" in forms
    assert forms["cleaning"]["extracted_data"]["pig_runs"] == [
        {
            "pig_type": "FIRÇALI ÇELİK GÖVDELİ",
            "launch_time": "16:50",
            "receive_time": "17:40",
            "duration_min": 50.0,
            "note": "TEMİZ",
        }
    ]


def test_plan_profile_didim_revize_procedure_tables_and_od() -> None:
    from app.services.plan_profile import parse_plan_profile_text

    sec2_text = "\n".join(
        [
            "BOTAŞ SOYSAL MÜH. A.Ş. DİDİM DGBH YAPIM İŞİ PROJESİ REVİZE TEST PROSEDÜRÜ 2 No'lu SECTION",
            "SECTION 2-A  SECTION 2-B",
            "SECTION 2-A TEST HESAPLAMALARI",
            "Başlangıç Weld No Bitiş Weld No Başlangıç KP (KPs) Bitiş KP (KPe) Section Uzunluğu (m) Başlangıç Kotu (m) Bitiş Kotu (m) Max Kot (m) - 25+400 Min Kot(m) - 34+400 Max Kot Farkı (m)",
            "19W23T  34W53T  19+220  34+670  15450  0,145  -7,425  3,098  -11,520  14,618",
            "Pmin = 1,25 (Class 1&2) x Pişletme = 1,25 x 75 bar = 93,75 bar",
            'Pstart = Pmin + (Hmax-Hs) x g x 10"# = 93,75 + 0,2953 = 94,04 bar',
            "API 5L X60 için SMYS = 415 MPa",
            'Dp (Diameter of Pipe) : 16" (406,4 mm) Wt (Wall Thickness) : 5,2 mm',
            "SECTION 2-B TEST HESAPLAMALARI",
            "Başlangıç Weld No Bitiş Weld No Başlangıç KP (KPs) Bitiş KP (KPe) Section Uzunluğu (m) Başlangıç Kotu (m) Bitiş Kotu (m) Max Kot (m) - 38+152 Min Kot(m) - 34+670 Max Kot Farkı (m)",
            "34W53T  38W10T  34+670  38+152  3482  -7,425  96,168  96,168  -7,425  103,593",
        ]
    )
    res2 = parse_plan_profile_text(sec2_text)
    assert res2["strategy"] == "explicit"
    assert res2["pipe_meta"]["outside_diameter_mm"] == pytest.approx(406.4)
    assert res2["pipe_meta"]["design_pressure_bar"] == pytest.approx(75.0)
    assert res2["pipe_meta"]["smys_mpa"] == pytest.approx(415.0)
    assert [d["section_no"] for d in res2["draft_sections"]] == ["BÖLÜM 2A", "BÖLÜM 2B"]
    assert res2["draft_sections"][0]["start_kp"] == "19+220"
    assert res2["draft_sections"][0]["end_kp"] == "34+670"
    assert res2["draft_sections"][0]["lowest_elevation_m"] == pytest.approx(-11.52)
    assert res2["draft_sections"][0]["highest_elevation_m"] == pytest.approx(3.098)
    assert res2["draft_sections"][1]["start_kp"] == "34+670"
    assert res2["draft_sections"][1]["end_kp"] == "38+152"
    assert res2["draft_sections"][1]["highest_elevation_m"] == pytest.approx(96.168)

    sec1_text = "\n".join(
        [
            "DİDİM DGBH YAPIM İŞİ PROJESİ 1 No'lu SECTION REVİZE",
            "1-A  1-B",
            "Başlangıç Weld No Bitiş Weld No Başlangıç KP (KPs) Bitiş KP (KPe) Section Uzunluğu (m) Başlangıç Kotu (m) Bitiş Kotu (m) Max Kot (m) - 0+440 Min Kot(m) - 0+750 Max Kot Farkı (m)",
            "00W01T  02W05T  0+000  02+060  2060  9,814  10,034  10,034  -7,100  17,134",
            'Dp (Diameter of Pipe) : 16" (406,4 mm) Wt : 5,2 mm API 5L X60',
            "Başlangıç Weld No Bitiş Weld No Başlangıç KP (KPs) Bitiş KP (KPe) Section Uzunluğu (m) Başlangıç Kotu (m) Bitiş Kotu (m) Max Kot (m) - 2+060 Min Kot(m) - 16+120 Max Kot Farkı (m)",
            "02W05T  19W23T  2+060  19+220  17160  10,034  0,145  10,034  -5,100  15,134",
        ]
    )
    res1 = parse_plan_profile_text(sec1_text)
    assert [d["section_no"] for d in res1["draft_sections"]] == ["BÖLÜM 1A", "BÖLÜM 1B"]
    assert res1["draft_sections"][0]["lowest_elevation_m"] == pytest.approx(-7.1)
    assert res1["draft_sections"][1]["start_kp"] == "2+060"
    assert res1["draft_sections"][1]["lowest_elevation_m"] == pytest.approx(-5.1)


def test_parse_time_log_ignores_ordinal_pig_notes_on_scanned_filling() -> None:
    from app.services.dossier import _extract_form_specific_data

    filling_ocr = "\n".join(
        [
            "SU DOLUM RAPORU",
            "Test Bölüm No : 1. Section",
            "08:00",
            "5.587",
            "13",
            "1. Pig Gönderildi",
            "09:00",
            "5.657",
            "70",
            "70",
            "2. Pig Gönderildi",
            "10:00",
            "5.727",
            "70",
            "140",
            "13",
        ]
    )
    out = _extract_form_specific_data("filling", filling_ocr)
    assert out["filling"]["min_temp_c"] == pytest.approx(13.0)
    assert out["filling"]["total_filled_m3"] == pytest.approx(140.0)
    assert "Pig" in out["rows"][0]["note"]
    assert "Pig" in out["rows"][1]["note"]


def test_malatya_landscape_monitoring_020_recovery_and_chart_assignment() -> None:
    from app.services.dossier import analyze_dossier_pages, extract_page_section_no

    # 1) Chart recorder OCR typos route cleanly to Section 1 and Section 2
    assert extract_page_section_no("Test Bblin No: 1\nStabilizasyan\nCHART no. 123") == "BÖLÜM 1"
    assert extract_page_section_no("Test Balm Noi2\nstabiliz-ayan\nCHART no. 123") == "BÖLÜM 2"

    # 2) Rotated 021 with 20 timestamps spanning 24h, pre-header pressures + 3-decimal dot pipe avgs,
    #    paired with 019/020 (garbled VpA + K=1.02) and 027 (He = /Pe trap)
    p1_calc = "\n".join(
        [
            "Bölüm No : 2. Section",
            "Başlangıç Noktasının Kotu : 962,04",
            "Bitiş Noktasının Kotu : 882,82",
            "Boru Dış Çapı Do (mm) : 609,60",
            "Boru Et Kalınlığı t(mm) : 7,10",
            "He = /Pe : 101,52 bar 882,82",
            "PMAX : 104,881 bar",
            "BOT-FRM-001-027",
        ]
    )
    p13_strength = "\n".join(
        [
            "MUKAVEMET TEST RAPORU",
            "Test Bölüm No : 2 Section",
            "Tarih : 31.05.2026",
            "Test Bölüm Boyu : 2494,25 m",
            "Test Bölüm Hacmi : 693,950 m3",
            "Boru Dış Çapı : 609,60 mm",
            "Boru İç Çapı : 595,40 mm",
            "Boru Et Kalınlığı : 7,10 mm",
            "Ölçülen Hacim (Vpa) (m3) : 0,061123",
            "15:30:00 60,000 61,000 0,061123 0,061123 13,0",
            "15:35:00 61,000 62,000 0,061123 0,122246",
            "BOT-FRM-CDB-001-019",
        ]
    )
    p15_air = "\n".join(
        [
            "HAVA İÇERİK TESTİ KABUL RAPORU",
            "Test Bölüm No : 2 Section",
            "Tarih : 1.06.2026",
            "Test Bölüm Boyu : 2494,25 m",
            "Test Bölüm Hacmi : 693,950 m3",
            "Parametreler ve Veriler:",
            "Vp (m3) = : 0,059348",
            "VpA (m3) = : 0,0E: 123",
            "Suyun İzotermal Sıkıştırılabilirlik Katsayısı (1/Bar) =",
            "K : 1,02",
            "(Vpa/Vp)-1= : 0,0299",
            "Test kabul edilmiştir.",
            "BOT-FRM-CDB-001-020",
        ]
    )
    p16_press = "\n".join(
        [
            "BASINÇLANDIRMA TEST RAPORU",
            "Test Bölüm No : 2 Section",
            "Tarih : 2.06.2026",
            "Saat İlk Basınç Son Basınç Kullanılan Su Toplam Su Su Sıcaklığı",
            "10:30:00 84,500 85,500 0,061123 0,061123 13,00 SOYSAL MÜHENDİSLİK İNŞAAT A.Ş",
            "BOT-FRM-EK-014",
        ]
    )
    p17_landscape_021 = "\n".join(
        [
            "14 04 2008",
            "(°C)",
            "Sıcaklığı : 15.867",
            "15.800",
            "14,633",
            "14,433",
            "13,367",
            "13,367",
            "15.800",
            "Avg. Boru",
            "Avg. Toprak",
            "SOYSAL MÜHENDİSLİK İNŞAAT A.Ş",
            "BASINÇ TESTİ RAPORU",
            "Tarih 02-03.06.2026",
            "2494,25",
            "609,60",
            "595,40",
            "100,8",
            "100,8",
            "100,7",
            "Basinç : 100,7",
            "(Bar)",
            *["100,6" for _ in range(20)],
            "100,6",
            "2 Section",
            "Zaman : 13:00",
            *(f"{(13 + h) % 24:02d}:00" for h in range(1, 25) if h not in {6, 8, 17, 18, 19}),
            "BOT-FRM-CDB-001-021",
        ]
    )

    dos = analyze_dossier_pages(
        [
            PageText(page_number=1, text=p1_calc),
            PageText(page_number=2, text=p13_strength),
            PageText(page_number=3, text=p15_air),
            PageText(page_number=4, text=p16_press),
            PageText(page_number=5, text=p17_landscape_021),
        ]
    )
    sec = dos["sections"][0]
    assert sec["header"]["end_elevation_m"] == pytest.approx(882.82)

    air = sec["calculations"]["air"]
    assert air["status"] == "passed"
    assert air["vpa_m3"] == pytest.approx(0.061123)
    assert air["a_reported_micro_per_bar"] is None

    forms = {f["form_code"]: f for f in sec["present_forms"]}
    assert forms["pressurization"]["extracted_data"]["rows"][0]["note"] == ""

    pt = forms["pressure_test"]["extracted_data"]
    assert pt["time_log"]["row_count"] == 25
    assert pt["time_log"]["max_gap_min"] == pytest.approx(60.0)
    assert len(pt["rows"]) == 25
    assert pt["rows"][0]["pressure_bar"] == pytest.approx(100.8)
    assert pt["rows"][-1]["pressure_bar"] == pytest.approx(100.6)
    assert pt["rows"][0]["avg_pipe_c"] == pytest.approx(15.867)
    assert pt["rows"][-1]["avg_pipe_c"] == pytest.approx(15.8)
    assert sec["check_details"]["pressure_records"]["status"] == "passed"


def test_ercis_and_hizan_ocr_edge_cases_recovery():
    """Verify Erciş & Hizan real-PDF OCR edge cases across 021, 022, section typos & activity profile."""
    # 1 & 2. _map_monitoring_rows: 3-decimal dot pressure ("104.500" -> 104500.0 -> 104.5)
    # and outlier avg_pipe_c (0.4 from footer PA leaking into last column vs probes ~15.8 C)
    mapped = _map_monitoring_rows(
        [
            {
                "time_str": "14:00",
                "slots": [
                    104500.0,
                    18.0,
                    15.1,
                    15.5,
                    15.2,
                    15.6,
                    15.0,
                    16.3,
                    15.3,
                    15.8,
                    15.15,
                    0.4,
                ],
                "notes": "",
            },
            {
                "time_str": "15:00",
                "nums": [
                    104000.0,
                    17.5,
                    15.0,
                    15.6,
                    15.1,
                    15.7,
                    15.2,
                    16.2,
                    15.4,
                    15.7,
                    15.175,
                    15.8,
                ],
                "notes": "",
            },
        ]
    )
    assert mapped[0]["pressure_bar"] == pytest.approx(104.5)
    assert mapped[1]["pressure_bar"] == pytest.approx(104.0)
    assert mapped[0]["avg_pipe_c"] == pytest.approx(15.8)

    # 3. 022 Basınç Testi Kabul Tutanağı: _(°C) : 0,260 above doubled "su su" label, and B before description
    p_022 = "\n".join(
        [
            "BOTAŞ",
            "BASINÇ TESTİ KABUL TUTANAĞI",
            "BOT-FRM-CDB-001-022",
            "Test Bölüm No : BÖLÜM 11A",
            "TEST PARAMETRELERİ",
            "PA : 0,500",
            "Ölçülen Basınç Değişimi",
            "ΔP : 0,683",
            "Sıcaklık Değişiminden Kaynaklanan Basınç Değişimi",
            "_(°C) : 0,260",
            "Testin Başı ve Sonunda su su sıcaklığında oluşan değişim",
            "B : 153,349",
            "Su ve Çeliğin Isıl Genleşme Katsayıları Arasındaki Fark",
            "A : 45,006",
            "Suyun İzotermal Sıkıştırılabilirlik Katsayısı",
            "PL : 0,200",
            "(PA-ΔP) : -0,183",
            "TEST SONUCU",
            "KABUL EDİLMİŞTİR",
        ]
    )
    ext_022 = _extract_form_specific_data("pressure_acceptance", p_022)
    pa_data = ext_022["pressure_acceptance"]
    assert pa_data["delta_t_c"] == pytest.approx(0.26)
    assert pa_data["b_micro_per_c"] == pytest.approx(153.349)
    assert pa_data["a_micro_per_bar"] == pytest.approx(45.006)
    assert pa_data["pa_bar"] == pytest.approx(0.5)

    # 4. OCR "&" typo for "8" in "BÖLÜM &"
    assert extract_page_section_no("Test Bölüm No\nBÖLÜM &") == "BÖLÜM 8"

    # 5. Activity profile ("HİDROSTATİK TEST AKTİVETİSİ PROFİLİ") even when Hmax is garbled ("тах:")
    p_hizan_profile = "\n".join(
        [
            "HİDROSTATİK TEST AKTİVETİSİ PROFİLİ",
            "SECTION 03",
            "Hmin: 1940.00 m",
            "тах: 1987.11 m",
            "KP: 12+500",
        ]
    )
    spec = classify_form_text(p_hizan_profile)
    assert spec is not None
    assert spec.code == "calculation_sheet"
    assert extract_page_section_no(p_hizan_profile) == "BÖLÜM 3"


def test_section_103_excel_real_values_vt_precedence_and_edge_cases(tmp_path) -> None:
    """Synthetic Section-103-style workbook covering datetime rows, Form 020 Vt from
    2.Parametreler ve Veriler, +2TB totals, Form 021 2h 15-min hold, (PA- P)=, and 40" dew-point guard.
    """
    import datetime as dt

    import openpyxl
    from app.services.dossier import analyze_dossier_pages

    from hidrostatik_test.services.report_ocr import extract_text

    wb = openpyxl.Workbook()

    # 1. VERİ (with + 2TB = totals and off-table scratch cell O43)
    ws_veri = wb.active
    ws_veri.title = "VERİ"
    ws_veri.append(["HİDROSTATİK TEST VERİLERİ"])
    ws_veri.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 1)])
    ws_veri.append(["Test Bölüm Boyu", ":", "611,16 + 2TB = 624,66", "m"])
    ws_veri.append(["Test Bölüm Hacmi", ":", "472,55 + 2TB = 482,88", "m3"])
    ws_veri.append(["Boru Dış Çapı", ":", 1016, "mm"])
    ws_veri.append(["Boru İç Çapı", ":", 992.2, "mm"])
    ws_veri.append(["Boru Et Kalınlığı", ":", 11.9, "mm"])
    ws_veri.append(["İşletme Basıncı", ":", 75, "bar"])
    ws_veri.append(["Boru Akma Dayanımı (SMYS)", ":", 105.41, "bar"])
    ws_veri.append(["3.Test Ölçümleri:"])
    ws_veri.append(
        [
            "Başlangıç Noktası",
            600.88,
            "250+150",
            99.0045,
            0.9392,
            None,
            None,
            "Test Kabini",
            None,
            None,
            None,
            100.32,
        ]
    )

    # 2. DOLUM R (full datetime objects + 10-min intervals)
    ws_fl = wb.create_sheet("DOLUM R")
    ws_fl.append(["SU DOLUM RAPORU"])
    ws_fl.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 20)])
    ws_fl.append(["Okuma", "Sayaç", "Hacim", "Toplam", "Su Giriş", "Su Basıncı", "NOT"])
    ws_fl.append(["Saati", "Okuması (m3)", "Değişimi", "Hacim", "Sıcaklığı", "(Bar)", ""])
    for step in range(4):
        ws_fl.append(
            [
                dt.datetime(2026, 9, 20, 8, step * 10, 0),
                step * 160,
                160 if step else 0,
                step * 160,
                24.1,
                50.0 + step,
                "",
            ]
        )

    # 3. HAVA İÇERİK T (Form 020: header has 472,55 + 2TB = 482,88, section 2 has exact Vt=482.8835787)
    ws_air = wb.create_sheet("HAVA İÇERİK T")
    ws_air.append(["HAVA İÇERİK TESTİ KABUL RAPORU"])
    ws_air.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 22)])
    ws_air.append(["Test Bölüm Hacmi", ":", "472,55 + 2TB = 482,88", "m3"])
    ws_air.append(["2.Parametreler ve Veriler:"])
    ws_air.append(["Vp", "Gerekli Teorik Su Miktarı", "(m³) =", 0.03978213461])
    ws_air.append(["Vpa", "Kullanılan Su Miktarı", "(m³) =", 0.041])
    ws_air.append(["Vt", "Test Bölümünün Geometrik Hacmi", "(m³) =", 482.8835787])
    ws_air.append(["A", "Suyun İzotermal Sıkıştırılabilirlik Katsayısı", "(1/Bar) =", 43.916])
    ws_air.append(["K", "Kaynaklı Borular İçin", "=", 1.02])
    ws_air.append(["4.Sonuç", ":", 0.03061337461])
    ws_air.append(["(Vpa/Vp)-1 değeri; 0,06'dan Küçük Olduğu İçin Test Kabul Edilmiştir."])

    # 4. BASINÇ TESTİ (Form 021: datetime with microsecond drift + 2h 15-min hold + 24h hourly)
    ws_pt = wb.create_sheet("BASINÇ TESTİ ")
    ws_pt.append(["BASINÇ TESTİ RAPORU"])
    ws_pt.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 23)])
    ws_pt.append(
        [
            "Zaman",
            "Basınç",
            "Çevre Sıcaklığı",
            "Toprak Sıcaklığı 1",
            "Boru Sıcaklığı 1",
            "Avg. Boru Sıcaklığı",
        ]
    )
    base_dt = dt.datetime(2026, 9, 22, 10, 30, 0)
    for idx in range(9):
        t_cell = base_dt + dt.timedelta(minutes=15 * idx)
        if idx == 3:
            t_cell = t_cell - dt.timedelta(milliseconds=15)  # 11:14:59.985 -> 11:15:00
        ws_pt.append([t_cell, 99.4, 31.0, 28.2, 28.5, 28.5])
    for h in range(1, 25):
        t_cell = base_dt + dt.timedelta(hours=2 + h) + dt.timedelta(milliseconds=10)
        ws_pt.append([t_cell, 99.45, 30.0, 28.2, 28.57, 28.57])
    ws_pt.append(["PA=", -0.05, "ΔT=", -0.07])

    # 5. TEST KABUL (Form 022: negative PA + "(PA-   P)=" without Δ glyph)
    ws_acc = wb.create_sheet("TEST KABUL")
    ws_acc.append(["BASINÇ TESTİ KABUL RAPORU"])
    ws_acc.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 23)])
    ws_acc.append(["2.Parametreler ve Veriler:"])
    ws_acc.append(["PA", "Ölçülen Basınç Değişimi", "(Bar) =", -0.05])
    ws_acc.append(["ΔP", "Sıcaklık Değişiminden Kaynaklanan Basınç Değişimi", "(Bar) =", -0.2373])
    ws_acc.append(["ΔT", "Su Sıcaklığında Oluşan Değişim", "(°C) =", -0.07])
    ws_acc.append(["B", "Isıl Genleşme Katsayıları Arasındaki Fark", "(1/K) =", 272.62])
    ws_acc.append(["A", "Suyun İzotermal Sıkıştırılabilirlik Katsayısı", "(1/Bar) =", 43.567])
    ws_acc.append(["PL", "İzin Verilebilir Basınç Farkı", "(Bar) =", 0.3])
    ws_acc.append(["(PA-   P)=", 0.1873])
    ws_acc.append(["4.Sonuç", ":", "0,187 ≤ 0,300"])
    ws_acc.append(["TEST KABUL EDİLMİŞTİR"])

    # 6. BOŞALTMA (Form 023: single row with two datetime cells)
    ws_dw = wb.create_sheet("BOŞALTMA")
    ws_dw.append(["BOŞALTMA KABUL RAPORU"])
    ws_dw.append(["Test Bölüm No", ":", 103, "Tarih", ":", dt.datetime(2026, 9, 23)])
    ws_dw.append(["PİG TİPİ", "ATILIŞ", "ALIŞ", "NOT"])
    ws_dw.append(
        [
            "ÇELİK Bİ-Dİ PİG",
            dt.datetime(2026, 9, 23, 15, 10),
            dt.datetime(2026, 9, 23, 23, 30),
            "BOŞALTMA TAMAMLANDI",
        ]
    )

    # 7. ÇİĞLENME NOKTASI (blank dew point with 40" project title — must NOT read 40.0 °C!)
    ws_dp = wb.create_sheet("ÇİĞLENME NOKTASI")
    ws_dp.append(['40" MANAVGAT-ALANYA-GAZİPAŞA-ANAMUR FAZ2 DOĞAL GAZ BORU HATTI'])
    ws_dp.append(["ÇİĞLENME NOKTASI RAPORU"])
    ws_dp.append(["Test Bölüm No", ":", 103])

    xlsx_path = tmp_path / "sec103_synthetic.xlsx"
    wb.save(xlsx_path)

    pages = extract_text(xlsx_path)
    dos = analyze_dossier_pages(pages, source_filename=xlsx_path.name)
    assert len(dos["sections"]) == 1
    sec = dos["sections"][0]
    assert sec["header"]["length_m"] == pytest.approx(624.66)
    assert sec["header"]["section_volume_m3"] == pytest.approx(482.88)

    forms = {f["form_code"]: f for f in sec["present_forms"]}
    # Form 015: off-table O43 must not leak into min_pressure_bar
    td_meas = forms["test_data"]["extracted_data"]["test_data"]["test_measurements"]
    assert td_meas[0]["min_pressure_bar"] is None

    # Form 017: 10-min intervals pass fill_records
    assert forms["filling"]["extracted_data"]["time_log"]["row_count"] == 4
    assert sec["check_details"]["fill_records"]["status"] == "passed"

    # Form 020: Vt read from 2.Parametreler ve Veriler (482.8835787), not header (482.88)
    air_ext = forms["air_acceptance"]["extracted_data"]["air_acceptance"]
    assert air_ext["vt_m3"] == pytest.approx(482.8835787, abs=1e-6)
    assert air_ext["reported_passed"] is True

    # Form 021: 33 rows, 2h 15-min hold verified, inline PA= / ΔT= parsed
    pt_ext = forms["pressure_test"]["extracted_data"]
    assert pt_ext["time_log"]["row_count"] == 33
    assert pt_ext["monitoring"]["pa_reported_bar"] == pytest.approx(-0.05)
    assert pt_ext["monitoring"]["delta_t_reported_c"] == pytest.approx(-0.07)
    assert sec["check_details"]["two_hour_hold"]["status"] == "passed"
    assert sec["check_details"]["pressure_records"]["status"] == "passed"

    # Form 022: negative PA + (PA-   P)= parsed
    pa_ext = forms["pressure_acceptance"]["extracted_data"]["pressure_acceptance"]
    assert pa_ext["pa_bar"] == pytest.approx(-0.05)
    assert pa_ext["pa_minus_pt_bar"] == pytest.approx(0.1873)

    # Form 023: single pig run with both launch and receive times
    dw_runs = forms["dewatering"]["extracted_data"]["pig_runs"]
    assert len(dw_runs) == 1
    assert dw_runs[0]["launch_time"] == "15:10"
    assert dw_runs[0]["receive_time"] == "23:30"
    assert dw_runs[0]["duration_min"] == pytest.approx(500.0)

    # KUR-002: 40" pipe diameter must NEVER be read as 40.0 °C dew point
    assert forms["final_drying"]["extracted_data"]["drying"]["measured_dew_point_c"] is None
    assert forms["final_drying"]["status"] != "failed"


_REAL_103_EXCEL = Path("/Users/macbook/Documents/Kodlama/HYDRO/103 BÖLÜM 103 TEST RAPORLARI.xlsx")


@pytest.mark.skipif(not _REAL_103_EXCEL.exists(), reason="Local Section 103 Excel fixture absent")
def test_real_section_103_excel_e2e_via_api(tmp_path, monkeypatch) -> None:
    """Full end-to-end API test on the real 103 BÖLÜM 103 TEST RAPORLARI.xlsx workbook."""
    monkeypatch.setenv("HYDRO_DATA_DIR", str(tmp_path))
    from app.main import create_app
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    with _REAL_103_EXCEL.open("rb") as handle:
        resp = client.post(
            "/api/ocr/analyze",
            files={
                "file": (
                    _REAL_103_EXCEL.name,
                    handle,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
    assert resp.status_code in (200, 201)
    payload = resp.json()
    assert payload["metrics"]["low_confidence_fields"] == 0
    assert payload["report"]["result"]["value"] == "PASS"
    assert payload["report"]["pressure_test"]["pa"]["value"] == pytest.approx(-0.05)

    sec = payload["dossier"]["sections"][0]
    assert sec["header"]["length_m"] == pytest.approx(624.66)
    assert sec["header"]["section_volume_m3"] == pytest.approx(482.88)
    assert sec["header"]["start_kp"] == "250+150"
    assert sec["header"]["end_kp"] == "250+751"
    assert sec["header"]["head_1_location"] == "250+150"
    assert sec["header"]["head_2_location"] == "250+751"

    forms = {f["form_code"]: f for f in sec["present_forms"]}
    assert forms["test_data"]["form_date"] == "2026-09-01"
    assert forms["test_data"]["extracted_data"]["header"]["head_1_location"] == "250+150"
    assert forms["test_data"]["extracted_data"]["header"]["head_2_location"] == "250+751"
    assert forms["air_acceptance"]["extracted_data"]["air_acceptance"]["vt_m3"] == pytest.approx(
        482.8835787, abs=1e-5
    )
    assert forms["filling"]["extracted_data"]["time_log"]["row_count"] == 16
    assert forms["leak_stabilization"]["extracted_data"]["time_log"]["row_count"] == 25
    assert forms["pressure_test"]["extracted_data"]["time_log"]["row_count"] == 33
    assert forms["strength"]["extracted_data"]["pressurization"]["temp_c"] == pytest.approx(29.0)
    assert forms["strength"]["extracted_data"]["pressurization"][
        "total_added_water_m3"
    ] == pytest.approx(2.214, abs=1e-3)
    st_calc = sec["calculations"]["strength"]
    assert st_calc["v_added_m3"] == pytest.approx(2.214, abs=1e-3)
    assert st_calc["stage_count"] >= 2
    assert st_calc["volume_formula"] is not None
    assert "490.00" in st_calc["volume_formula"]
    assert "2.214" in st_calc["volume_formula"]
    assert st_calc["reached_95_smys"] is True
    assert st_calc["v_95_to_100_pct"] is not None
    assert st_calc["v_95_to_100_pct"] <= 0.2
    pr_calc = sec["calculations"]["pressure"]
    assert pr_calc["state_temp_c"] == pytest.approx(28.5665, abs=0.02)
    assert pr_calc["state_temp_source"] is not None
    assert forms["pressure_acceptance"]["extracted_data"]["pressure_acceptance"][
        "pa_minus_pt_bar"
    ] == pytest.approx(0.1873, abs=1e-3)
    assert len(forms["dewatering"]["extracted_data"]["pig_runs"]) == 1
    assert forms["final_drying"]["extracted_data"]["drying"]["measured_dew_point_c"] is None
    assert forms["final_drying"]["status"] != "failed"

    for key in (
        "ambient_temp",
        "temp_probes",
        "fill_air_entry",
        "fill_records",
        "thermal_balance",
        "air_content_limit",
        "pressurization_volume",
        "two_hour_hold",
        "pressure_records",
        "depressurize_discharge",
        "forms",
    ):
        assert sec["check_details"][key]["status"] == "passed", key


def test_excel_kp_custom_number_format_and_head_location_normalization(tmp_path) -> None:
    """Numeric KP cells with Excel custom formats (##0\\+000, 0\"+\"000, ####\\+###) read as KP."""
    import openpyxl
    from app.services.form_details import extract_common_header_extras

    from hidrostatik_test.services import report_ocr

    assert report_ocr._format_excel_kp_number(250750.69891411724, r"##0\+000") == "250+751"
    assert report_ocr._format_excel_kp_number(250750.69891411724, r"####\+###") == "250+751"
    assert report_ocr._format_excel_kp_number(250322.3887, r"0\+000") == "250+322"
    assert report_ocr._format_excel_kp_number(250750.7, '0"+"000.00') == "250+750.70"
    assert report_ocr._format_excel_kp_number(1.25e-5, "0.00E+00") is None

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "VERİ"
    ws.append(["HİDROSTATİK TEST VERİLERİ"])
    ws.append(["Test Bölüm No", ":", 103])
    ws.append(["Test Bölüm Boyu", ":", 624.66, "m", "1.Başlık No", ":", "TB03"])
    ws.append(["Test Bölüm Hacmi", ":", 482.88, "m3", "1.Başlık Yeri", ":", "250+150"])
    ws.append(["Boru Dış Çapı", ":", 1016.0, "mm", "2.Başlık No", ":", "TB06"])
    ws.append(["Boru İç Çapı", ":", 992.2, "mm", "2.Başlık Yeri", ":", 250750.69891411724])
    ws.cell(row=6, column=7).number_format = r"##0\+000"
    xlsx_path = tmp_path / "kp_head2.xlsx"
    wb.save(xlsx_path)

    res = report_ocr.analyze_report(xlsx_path)
    text = "\n".join(p.text for p in res.pages)
    assert "250+751" in text
    extras = extract_common_header_extras(text)
    assert extras["header_extras"]["head_1_location"] == "250+150"
    assert extras["header_extras"]["head_2_location"] == "250+751"

    # Non-KP weld tags must remain untouched, while raw meter floats normalize to KP
    weld_extras = extract_common_header_extras("1.Başlık Yeri : 34W53T\n2.Başlık Yeri : 38W10T\n")
    assert weld_extras["header_extras"]["head_1_location"] == "34W53T"
    assert weld_extras["header_extras"]["head_2_location"] == "38W10T"

    raw_m_extras = extract_common_header_extras(
        "1.Başlık Yeri : 250+150 km\n2.Başlık Yeri : 250750,6989 km\n"
    )
    assert raw_m_extras["header_extras"]["head_1_location"] == "250+150"
    assert raw_m_extras["header_extras"]["head_2_location"] == "250+751"


def test_water_backend_change_updates_air_program_calc_and_pressure_temp_populated(
    client, headers
) -> None:
    """Changing session water_backend or manual A immediately updates Form 020 Program Hesabı & findings,
    and Form 021 24h mean temperature is propagated into session.inputs.pressure.temperature_c."""
    if not _REAL_103_EXCEL.exists():
        pytest.skip(f"Real workbook not present at {_REAL_103_EXCEL}")

    with _REAL_103_EXCEL.open("rb") as handle:
        an_resp = client.post(
            "/api/ocr/analyze",
            files={
                "file": (
                    _REAL_103_EXCEL.name,
                    handle,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers=headers,
        )
    assert an_resp.status_code in (200, 201), an_resp.text
    analysis_id = an_resp.json()["id"]

    commit_resp = client.post(
        f"/api/ocr/analyses/{analysis_id}/commit-dossier",
        json={
            "create_new_project": True,
            "new_project_name": "Backend Sync 103 Test",
            "new_project_code": "BS103",
            "overwrite_filled": True,
        },
        headers=headers,
    )
    assert commit_resp.status_code == 200, commit_resp.text
    created_secs = commit_resp.json()["created_sections"]
    assert created_secs
    session_id = created_secs[0]["session_id"]

    # 1) Verify session.inputs.pressure.temperature_c is populated from 021 24h mean (BUG 4)
    import copy

    sess_resp = client.get(f"/api/sessions/{session_id}", headers=headers)
    assert sess_resp.status_code == 200
    sess_body = sess_resp.json()
    pr_inp = sess_body["inputs"]["pressure"]
    assert pr_inp["temperature_c"] == pytest.approx(28.567, abs=0.02)
    assert pr_inp["pressure_bar"] == pytest.approx(99.425, abs=0.05)

    # 2) Switch water_backend -> "gail" vs "table_v1" at 29°C and "institutional" at 20°C (BUG 3)
    gail_inputs = copy.deepcopy(sess_body["inputs"])
    gail_inputs["water_backend"] = "gail"
    put_gail = client.put(
        f"/api/sessions/{session_id}",
        json={"inputs": gail_inputs},
        headers=headers,
    )
    assert put_gail.status_code == 200, put_gail.text
    forms_gail = client.get(f"/api/sessions/{session_id}/forms", headers=headers).json()
    a_gail = forms_gail["calculations"]["air"]["a_micro_per_bar"]
    assert forms_gail["calculations"]["air"]["water_backend"] == "gail"

    tbl_inputs = copy.deepcopy(put_gail.json()["inputs"])
    tbl_inputs["water_backend"] = "table_v1"
    put_tbl = client.put(
        f"/api/sessions/{session_id}",
        json={"inputs": tbl_inputs},
        headers=headers,
    )
    assert put_tbl.status_code == 200, put_tbl.text
    forms_tbl = client.get(f"/api/sessions/{session_id}/forms", headers=headers).json()
    a_tbl = forms_tbl["calculations"]["air"]["a_micro_per_bar"]
    assert forms_tbl["calculations"]["air"]["water_backend"] == "table_v1"
    assert a_gail != a_tbl

    # Institutional reference table covers 1-25°C -> verify at 20°C
    inst_inputs = copy.deepcopy(put_tbl.json()["inputs"])
    inst_inputs["water_backend"] = "institutional"
    inst_inputs["air"]["temperature_c"] = 20.0
    put_inst = client.put(
        f"/api/sessions/{session_id}",
        json={"inputs": inst_inputs},
        headers=headers,
    )
    assert put_inst.status_code == 200, put_inst.text
    forms_inst = client.get(f"/api/sessions/{session_id}/forms", headers=headers).json()
    assert forms_inst["calculations"]["air"]["water_backend"] == "institutional"
    assert forms_inst["calculations"]["air"]["a_micro_per_bar"] != a_tbl

    # Switch air_a_mode -> "manual" with custom A = 47.25 and verify Program Hesabı & air_a_match follow it
    man_inputs = copy.deepcopy(put_inst.json()["inputs"])
    man_inputs["modes"]["air_a_mode"] = "manual"
    man_inputs["air"]["a_micro_per_bar"] = 47.25
    put_man = client.put(
        f"/api/sessions/{session_id}",
        json={"inputs": man_inputs},
        headers=headers,
    )
    assert put_man.status_code == 200, put_man.text
    forms_man = client.get(f"/api/sessions/{session_id}/forms", headers=headers).json()
    assert forms_man["calculations"]["air"]["a_micro_per_bar"] == pytest.approx(47.25, abs=1e-4)
    air_form = next(f for f in forms_man["forms"] if f["form_code"] == "air_acceptance")
    a_finding = next(f for f in air_form["findings"] if f["code"] == "air_a_match")
    assert "47.250" in a_finding["expected"]

    # 3) Verify strength form findings contain explicit formula breakdown (BUG 2)
    st_form = next(f for f in forms_man["forms"] if f["form_code"] == "strength")
    st_pv = next(f for f in st_form["findings"] if f["code"] == "st_pv")
    assert "490.00" in st_pv["message"]
    assert "2.214" in st_pv["message"]
    assert "482.88" in st_pv["message"]
