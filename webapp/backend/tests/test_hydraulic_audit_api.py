"""API integration tests for master alignment, DP sectioning, OCR commit hook, and hydraulic audit."""

from __future__ import annotations


def test_plan_profile_commit_triggers_hydraulic_audit(client, headers):
    commit_payload = {
        "project_name": "Hizan Test Hattı",
        "project_code": "HZ-01",
        "commit_mode": "create_sections",
        "sections": [
            {
                "section_no": "BÖLÜM 1",
                "start_kp": "0+000",
                "end_kp": "5+000",
                "start_m": 0.0,
                "end_m": 5000.0,
                "length_m": 5000.0,
                "description": "Test Bölüm 1",
                "start_elevation_m": 1000.0,
                "end_elevation_m": 1080.0,
                "highest_elevation_m": 1120.0,
                "lowest_elevation_m": 990.0,
                "outside_diameter_mm": 406.4,
                "wall_thickness_mm": 6.4,
                "design_pressure_bar": 75.0,
                "material_grade": "API 5L X60",
                "smys_mpa": 415.0,
            },
            {
                "section_no": "BÖLÜM 2",
                "start_kp": "5+000",
                "end_kp": "10+000",
                "start_m": 5000.0,
                "end_m": 10000.0,
                "length_m": 5000.0,
                "description": "Test Bölüm 2",
                "start_elevation_m": 1080.0,
                "end_elevation_m": 1020.0,
                "highest_elevation_m": 1100.0,
                "lowest_elevation_m": 1010.0,
                "outside_diameter_mm": 406.4,
                "wall_thickness_mm": 6.4,
                "design_pressure_bar": 75.0,
                "material_grade": "API 5L X60",
                "smys_mpa": 415.0,
            },
        ],
    }
    resp = client.post("/api/projects/plan-profile/commit", json=commit_payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["created_count"] == 2
    assert body["hydraulic_audit"] is not None
    assert body["hydraulic_audit"]["status"] == "ok"
    assert body["hydraulic_audit"]["plan"]["section_count"] == 2
    assert body["hydraulic_audit"]["plan"]["feasible_all"] is True

    project_id = body["project"]["id"]

    # GET persisted audit
    get_resp = client.get(f"/api/projects/{project_id}/hydraulic-audit", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["plan"]["section_count"] == 2

    # Re-evaluate with tighter SMYS limit -> triggers violations
    eval_resp = client.post(
        f"/api/projects/{project_id}/hydraulic-audit/evaluate",
        json={"policy": {"smys_limit_pct": 60.0, "water_temp_c": 15.0}},
        headers=headers,
    )
    assert eval_resp.status_code == 200
    eval_body = eval_resp.json()
    assert eval_body["status"] == "violations"
    assert eval_body["plan"]["feasible_all"] is False

    # Export Detailed PDF, A3 Overview PDF, and 7-Sheet Excel
    pdf_resp = client.post(
        f"/api/projects/{project_id}/hydraulic-audit/export/pdf",
        json={"contractor_name": "Yüklenici A.Ş.", "client_name": "BOTAŞ"},
        headers=headers,
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    ov_resp = client.post(
        f"/api/projects/{project_id}/hydraulic-audit/export/overview-pdf",
        json={},
        headers=headers,
    )
    assert ov_resp.status_code == 200
    assert ov_resp.content.startswith(b"%PDF-")

    xls_resp = client.post(
        f"/api/projects/{project_id}/hydraulic-audit/export/xlsx",
        json={},
        headers=headers,
    )
    assert xls_resp.status_code == 200
    assert xls_resp.content.startswith(b"PK\x03\x04")


def test_master_alignment_manual_profile_and_dp_sectioning_flow(client, headers):
    proj = client.post("/api/projects", json={"name": "Dağlık Proje", "code": "DP-01"}, headers=headers).json()
    pid = proj["id"]

    # PUT manual master alignment (12 km climb, 700 m elevation diff)
    pts = [{"kp_m": float(kp), "elevation_m": 1000.0 + (700.0 * kp / 12000.0)} for kp in range(0, 12001, 500)]
    put_resp = client.put(
        f"/api/projects/{pid}/master-alignment",
        json={
            "profile_points": pts,
            "pipe_meta": {
                "outside_diameter_mm": 406.4,
                "wall_thickness_mm": 6.4,
                "smys_mpa": 415.0,
                "material_grade": "API 5L X60",
                "design_pressure_bar": 75.0,
                "default_location_class": 1,
            },
        },
        headers=headers,
    )
    assert put_resp.status_code == 200, put_resp.text
    assert put_resp.json()["has_master_alignment"] is True
    assert put_resp.json()["pipe_meta_missing"] == []

    # Optimize sections with DP
    opt_resp = client.post(
        f"/api/projects/{pid}/sectioning/optimize",
        json={"policy": {"smys_limit_pct": 100.0, "water_temp_c": 15.0}},
        headers=headers,
    )
    assert opt_resp.status_code == 200, opt_resp.text
    opt_body = opt_resp.json()
    assert opt_body["status"] == "ok"
    assert opt_body["plan"]["section_count"] >= 2
    assert opt_body["plan"]["feasible_all"] is True

    # Commit optimized splits -> creates HydroSessions + runs hydraulic audit
    split_kps = opt_body["plan"]["split_kps"]
    commit_resp = client.post(
        f"/api/projects/{pid}/sectioning/commit",
        json={"split_kps": split_kps, "policy": {"smys_limit_pct": 100.0}},
        headers=headers,
    )
    assert commit_resp.status_code == 201, commit_resp.text
    c_body = commit_resp.json()
    assert c_body["created_count"] == opt_body["plan"]["section_count"]
    assert c_body["hydraulic_audit"]["status"] == "ok"


def test_structured_csv_scan_via_plan_profile_endpoint(client, headers):
    csv_bytes = (
        "KP,Zemin Kotu,Et Kalinligi\n"
        "0+000,1000.0,6.4\n"
        "3+000,1080.0,6.4\n"
        "6+000,1040.0,8.74\n"
    ).encode("utf-8")
    resp = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("hat.csv", csv_bytes, "text/csv")},
        data={"profile_mode": "auto"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["recommended_commit_mode"] == "master_alignment_only"
    assert len(body["profile_points"]) == 3
    assert "outside_diameter_mm" in body["pipe_meta_missing"]
