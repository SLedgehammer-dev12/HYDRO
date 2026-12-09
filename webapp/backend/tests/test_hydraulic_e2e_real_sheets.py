"""End-to-end (E2E) tests against real project sheets and full API -> Report pipelines."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest

WORKSPACE_DATA_DIR = Path(__file__).resolve().parents[4]
KAGIZMAN_PDF = WORKSPACE_DATA_DIR / "Kağızman DGBH Hidrostatik Test Profili-Model A0.pdf"
DIDIM_PDF = WORKSPACE_DATA_DIR / "Didim DGBH H.Test-revize.pdf"
DWG_SHEET = WORKSPACE_DATA_DIR / "00_04.DWG"


@pytest.mark.skipif(not KAGIZMAN_PDF.is_file(), reason="Gerçek Kağızman A0 PDF paftası bulunamadı")
def test_e2e_real_kagizman_hydrotest_profile_to_reports(client, headers):
    # 1. Scan real A0 Hydrostatic Test Profile PDF
    with KAGIZMAN_PDF.open("rb") as fh:
        scan_resp = client.post(
            "/api/projects/plan-profile/scan",
            files={"file": (KAGIZMAN_PDF.name, fh.read(), "application/pdf")},
            data={"profile_mode": "hydrotest_section_profile"},
            headers=headers,
        )
    assert scan_resp.status_code == 200, scan_resp.text
    scan = scan_resp.json()
    assert scan["recommended_commit_mode"] == "create_sections"
    assert len(scan["draft_sections"]) >= 1
    assert isinstance(scan.get("pipe_meta_missing"), list)

    # 2. Enrich missing pipe/material fields manually (simulating PipeMaterialParamBar)
    pm = scan.get("pipe_meta") or {}
    od = pm.get("outside_diameter_mm") or 406.4
    wt = pm.get("wall_thickness_mm") or 6.4
    smys = pm.get("smys_mpa") or 415.0
    grade = pm.get("material_grade") or "API 5L X60"
    dp = pm.get("design_pressure_bar") or 75.0

    enriched_sections = []
    for ds in scan["draft_sections"]:
        row = dict(ds)
        row["outside_diameter_mm"] = row.get("outside_diameter_mm") or od
        row["wall_thickness_mm"] = row.get("wall_thickness_mm") or wt
        row["smys_mpa"] = row.get("smys_mpa") or smys
        row["material_grade"] = row.get("material_grade") or grade
        row["design_pressure_bar"] = row.get("design_pressure_bar") or dp
        enriched_sections.append(row)

    # 3. Commit sections -> must auto-run Hydraulic Audit
    commit_resp = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "Kağızman DGBH E2E",
            "project_code": "KGZ-E2E",
            "commit_mode": "create_sections",
            "sections": enriched_sections,
        },
        headers=headers,
    )
    assert commit_resp.status_code == 201, commit_resp.text
    commit_body = commit_resp.json()
    assert commit_body["created_count"] == len(enriched_sections)
    audit = commit_body["hydraulic_audit"]
    assert audit is not None
    assert audit["status"] in {"ok", "violations", "partial"}
    assert audit["plan"] is not None
    assert audit["plan"]["section_count"] >= 1
    pid = commit_body["project"]["id"]

    # 4. Re-evaluate with local_smys_check=True
    eval_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/evaluate",
        json={"policy": {"local_smys_check": True, "smys_limit_pct": 100.0, "water_temp_c": 15.0}},
        headers=headers,
    )
    assert eval_resp.status_code == 200, eval_resp.text
    assert eval_resp.json()["plan"]["section_count"] == audit["plan"]["section_count"]

    # 5. Export Detailed PDF (A4+A3) and verify with PyMuPDF
    fitz = pytest.importorskip("fitz")
    pdf_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/export/pdf",
        json={"contractor_name": "E2E Yüklenici", "client_name": "BOTAŞ", "revision": "Rev.1"},
        headers=headers,
    )
    assert pdf_resp.status_code == 200, pdf_resp.text
    doc = fitz.open(stream=pdf_resp.content, filetype="pdf")
    try:
        # Cover + Pipe Ref + Master Summary + (2 pages * N sections)
        assert len(doc) >= 3 + 2 * audit["plan"]["section_count"]
        cover_text = doc[0].get_text()
        assert "BOTAŞ" in cover_text
    finally:
        doc.close()

    # 6. Export A3 Overview PDF
    ov_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/export/overview-pdf",
        json={},
        headers=headers,
    )
    assert ov_resp.status_code == 200
    assert ov_resp.content.startswith(b"%PDF-")

    # 7. Export 7-Sheet Formula Excel and verify with openpyxl
    xls_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/export/xlsx",
        json={"contractor_name": "E2E Yüklenici"},
        headers=headers,
    )
    assert xls_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xls_resp.content), data_only=False)
    try:
        assert len(wb.sheetnames) == 7
        ws1 = wb["Test Bölümleri Özeti"]
        assert ws1["E5"].value > 0
    finally:
        wb.close()


def test_e2e_csv_master_alignment_dp_sectioning_custom_split_and_reports(client, headers):
    # 1. Scan multi-format CSV profile (detailed_plan_profile -> master_alignment_only)
    lines = ["KP;Zemin Kotu;Et Kalınlığı;İnşaat Sınıfı;Geçiş"]
    for kp in range(0, 15001, 500):
        elev = 900.0 + (650.0 * kp / 15000.0)
        wt = "6.4" if kp < 8000 else "8.74"
        cls = "1" if kp < 10000 else "3"
        feat = "Dere Geçişi" if kp == 7500 else ""
        km = kp // 1000
        rem = kp % 1000
        lines.append(f"{km}+{rem:03d};{elev:.1f};{wt};{cls};{feat}")
    csv_bytes = "\n".join(lines).encode("utf-8")

    scan_resp = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("e2e_daglik_hat.csv", csv_bytes, "text/csv")},
        data={"profile_mode": "auto"},
        headers=headers,
    )
    assert scan_resp.status_code == 200, scan_resp.text
    scan = scan_resp.json()
    assert scan["recommended_commit_mode"] == "master_alignment_only"
    assert len(scan["profile_points"]) == 31
    assert "outside_diameter_mm" in scan["pipe_meta_missing"]

    # 2. Commit Master Alignment with manual pipe_meta (OD/WT/SMYS/Pd)
    commit_ma = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "E2E Dağlık Hat",
            "project_code": "DAG-E2E",
            "commit_mode": "master_alignment_only",
            "sections": [],
            "master_alignment": {
                "sheet_kind": "detailed_plan_profile",
                "source_files": ["e2e_daglik_hat.csv"],
                "min_kp_m": 0.0,
                "max_kp_m": 15000.0,
                "pipe_meta": {
                    "outside_diameter_mm": 406.4,
                    "wall_thickness_mm": 6.4,
                    "design_pressure_bar": 75.0,
                    "material_grade": "API 5L X60",
                    "smys_mpa": 415.0,
                },
                "profile_points": [
                    {"kp_m": p["kp_m"], "elevation_m": p["elevation_m"]}
                    for p in scan["profile_points"]
                ],
                "wt_segments": scan["wt_segments"],
                "landmarks": scan["landmarks"],
            },
        },
        headers=headers,
    )
    assert commit_ma.status_code == 201, commit_ma.text
    pid = commit_ma.json()["project"]["id"]

    # 3. Run DP Automatic Sectioning Optimizer on saved master alignment
    opt_resp = client.post(
        f"/api/projects/{pid}/sectioning/optimize",
        json={
            "policy": {
                "smys_limit_pct": 100.0,
                "water_temp_c": 15.0,
                "forbid_header_in_crossings": True,
                "crossing_buffer_m": 50.0,
            }
        },
        headers=headers,
    )
    assert opt_resp.status_code == 200, opt_resp.text
    opt = opt_resp.json()
    assert opt["status"] == "ok"
    assert opt["plan"]["section_count"] >= 2
    assert opt["plan"]["feasible_all"] is True

    # 4. Evaluate custom nudged split KP
    interior = opt["plan"]["split_kps"][1:-1]
    nudged = [round(interior[0] + 100.0, 1), *interior[1:]]
    eval_custom = client.post(
        f"/api/projects/{pid}/sectioning/evaluate",
        json={"split_kps": nudged, "policy": {"smys_limit_pct": 100.0}},
        headers=headers,
    )
    assert eval_custom.status_code == 200
    assert eval_custom.json()["plan"]["section_count"] == len(nudged) + 1

    # 5. Commit optimized splits -> creates HydroSessions + auto hydraulic audit
    commit_sec = client.post(
        f"/api/projects/{pid}/sectioning/commit",
        json={"split_kps": interior, "policy": {"smys_limit_pct": 100.0}},
        headers=headers,
    )
    assert commit_sec.status_code == 201, commit_sec.text
    cs = commit_sec.json()
    assert cs["created_count"] == opt["plan"]["section_count"]
    assert cs["hydraulic_audit"]["status"] == "ok"

    # 6. Export Detailed PDF & Excel from committed sections
    pdf_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/export/pdf", json={}, headers=headers
    )
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF-")

    xls_resp = client.post(
        f"/api/projects/{pid}/hydraulic-audit/export/xlsx", json={}, headers=headers
    )
    assert xls_resp.status_code == 200 and xls_resp.content.startswith(b"PK\x03\x04")
