"""Regression tests for P0/P1 plan-profile parser improvements."""

from __future__ import annotations

import io
import time

import ezdxf
import pytest
from app.core.errors import AppError
from app.services.plan_profile import (
    _MISSING_DP_WARNING,
    _extract_pipe_meta,
    _filter_elevation_outliers,
    _filter_station_outliers,
    parse_plan_profile_text,
    scan_plan_profile_upload,
)
from fastapi.testclient import TestClient


def test_dxf_zero_handle_recovery_and_anahtar_plan_warning() -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ANAHTAR PLAN - PAFTA INDEKSI", dxfattribs={"insert": (0, 200)})
    msp.add_text("PAFTA 1: 0+000 - 4+000", dxfattribs={"insert": (0, 100)})
    msp.add_text("PAFTA 2: 4+000 - 8+000", dxfattribs={"insert": (1000, 100)})

    buf = io.StringIO()
    doc.write(buf)
    raw_lines = buf.getvalue().splitlines()
    # Inject LibreDWG-style Invalid handle 0 on LAYER table entry
    injected = False
    for idx in range(0, len(raw_lines) - 1, 2):
        if raw_lines[idx].strip() == "0" and raw_lines[idx + 1].strip() == "LAYER":
            for j in range(idx + 2, min(len(raw_lines) - 1, idx + 12), 2):
                if raw_lines[j].strip() == "5":
                    raw_lines[j + 1] = "0"
                    injected = True
                    break
        if injected:
            break
    assert injected

    payload = ("\n".join(raw_lines) + "\n").encode("utf-8")
    res = scan_plan_profile_upload(file_name="key_plan.dxf", stream=io.BytesIO(payload))
    assert res["extraction_method"] == "dxf-ezdxf"
    assert res["elevation_point_count"] == 0
    assert any("Anahtar Plan" in w for w in res["warnings"])


def test_dxf_paperspace_antet_overrides_modelspace_crossing() -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text('Mevcut 24" İskenderun DGBH', dxfattribs={"insert": (0, 300)})
    for idx in range(5):
        msp.add_text(f"{16 + idx}+000", dxfattribs={"insert": (idx * 1000.0, -455.0)})
        msp.add_text(f"{120.0 + idx * 10:.2f}", dxfattribs={"insert": (idx * 1000.0, -604.0)})

    ps = doc.layouts.new("PP-06")
    ps.add_text('DÖRTYOL FSRU 30" DOĞAL GAZ BORU HATTI', dxfattribs={"insert": (10, 100)})
    ps.add_text("ÇAP : 30'' API 5L X65", dxfattribs={"insert": (10, 80)})
    ps.add_text("11.1 mm et kalınlığı", dxfattribs={"insert": (10, 60)})

    buf = io.StringIO()
    doc.write(buf)
    res = scan_plan_profile_upload(
        file_name="dortyol_pp06.dxf",
        stream=io.BytesIO(buf.getvalue().encode("utf-8")),
    )
    meta = res["pipe_meta"]
    assert meta["outside_diameter_mm"] == pytest.approx(762.0)
    assert meta["wall_thickness_mm"] == pytest.approx(11.1)
    assert "X65" in meta["material_grade"]
    assert meta["smys_mpa"] == pytest.approx(450.0)
    assert res["detected_project_name"] == 'DÖRTYOL FSRU 30" DOĞAL GAZ BORU HATTI'


def test_adjacent_chainages_do_not_truncate_kp_or_emit_fake_elevations() -> None:
    sample_lines = [
        "39.33  12.49 21+060.00  21+097.22  2041.055  2039.669",
        "21+120.00  2038.120",
        "21+500.00  2045.400",
        "22+000.00  2052.100",
        "23+000.00  2060.200",
        "24+000.00  2068.500",
        ".764  20.00  56+090.70  56+443.68  1234.992  1231.383",
    ]
    res_kgz6 = parse_plan_profile_text("\n".join(sample_lines[:6]))
    stations_m = [pt["station_m"] for pt in res_kgz6["profile_points"]]
    assert 1097.2 not in stations_m
    assert 21097.2 in stations_m
    assert all(el >= 2000.0 for pt in res_kgz6["profile_points"] for el in [pt["elevation_m"]])
    assert res_kgz6["min_kp"] == "21+060"
    assert res_kgz6["max_kp"] == "24+000"

    res_kgz15 = parse_plan_profile_text(sample_lines[-1])
    pts_15 = res_kgz15["profile_points"]
    assert all(pt["station_m"] != pytest.approx(6443.7, abs=0.2) for pt in pts_15)
    assert any(
        pt["station_m"] == pytest.approx(56443.7, abs=0.2)
        and pt["elevation_m"] == pytest.approx(1234.992, abs=0.01)
        for pt in pts_15
    )


def test_elevation_outlier_filter_strips_spikes_and_preserves_valid_climb() -> None:
    # 1858-1898m profile with 0.7m and 5000.0m bogus captures
    noisy = [
        (4000.0, 1858.9),
        (4500.0, 1862.4),
        (5000.0, 1871.2),
        (5500.0, 0.7),
        (6000.0, 1882.0),
        (6500.0, 5000.0),
        (7000.0, 1891.5),
        (7500.0, 1898.0),
    ]
    cleaned = _filter_elevation_outliers(noisy)
    elevs = [el for _, el in cleaned]
    assert 0.7 not in elevs
    assert 5000.0 not in elevs
    assert min(elevs) == pytest.approx(1858.9)
    assert max(elevs) == pytest.approx(1898.0)

    # Genuine climb 120m -> 700m over 20 stations must be preserved intact
    climb = [(40000.0 + i * 200.0, 120.0 + i * 30.0) for i in range(20)]
    climb_out = _filter_elevation_outliers(climb)
    assert len(climb_out) == len(climb)


def test_grade_and_wall_thickness_and_od_variants() -> None:
    # Spaced API-5L X 42 + value-first "5.20 mm w.t." + ÇAP : 8 ''
    text_dwg = "\n".join(
        [
            "ÇAP : 8 ''",
            '8" Line pipe, 5.20 mm w.t. ,PSL 2',
            "API-5L X 42",
        ]
    )
    m_dwg = _extract_pipe_meta(text_dwg)
    assert m_dwg["outside_diameter_mm"] == pytest.approx(219.1)
    assert m_dwg["wall_thickness_mm"] == pytest.approx(5.2)
    assert "X42" in m_dwg["material_grade"]
    assert m_dwg["smys_mpa"] == pytest.approx(290.0)

    # Ignore false 'x14', support X46 (320 MPa), prefer Hat borusu 5.2 mm over Aras Nehri 7.1 mm
    text_kgz = "\n".join(
        [
            "Detay 15x14 mm",
            "ÇAP: 10''",
            "API-5L X46 PSL2 Özel geçiş bo. 5.6 mm et kalınlıklı",
            "Aras Nehri , 7.1 mm et kalınlık.",
            "Hat borusu,5.2 mm et kalınlıklı",
            'DOĞAL GAZ BORU HATTI 24"',
            "API 5L X42",
        ]
    )
    m_kgz = _extract_pipe_meta(text_kgz)
    assert m_kgz["outside_diameter_mm"] == pytest.approx(273.1)
    assert m_kgz["wall_thickness_mm"] == pytest.approx(5.2)
    assert "X42" in m_kgz["material_grade"]

    m_x46 = _extract_pipe_meta("x14 plaka\nAPI-5L X46 PSL2")
    assert "X46" in m_x46["material_grade"]
    assert m_x46["smys_mpa"] == pytest.approx(320.0)


def test_isolated_outlier_station_cluster_trimmed() -> None:
    stations = [0.0, 20.0] + [16000.0 + i * 20.0 for i in range(12)]
    trimmed = _filter_station_outliers(stations)
    assert trimmed[0] == pytest.approx(16000.0)
    assert trimmed[-1] == pytest.approx(16220.0)
    assert 0.0 not in trimmed

    # Real 16000+16163.19-like text with stray 0+786.26 note
    lines = ["0+786.26  46.84"] + [f"16+{i * 20:03d}  {13.0 + i:.2f}" for i in range(10)]
    res = parse_plan_profile_text("\n".join(lines), max_section_length_m=4000.0)
    assert res["min_kp"] == "16+000"
    assert res["max_kp"] == "16+180"
    assert len(res["draft_sections"]) == 1


def test_dxf_sortentstable_blkreff_recovery_and_xref_warning() -> None:
    doc = ezdxf.new("R2010")
    doc.blocks.new("MISSING_XREF_DGN")
    msp = doc.modelspace()
    msp.add_blockref("MISSING_XREF_DGN", insert=(0, 0))
    msp.add_text("KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HATTI", dxfattribs={"insert": (0, 200)})

    buf = io.StringIO()
    doc.write(buf)
    lines = buf.getvalue().splitlines()
    # Inject corrupt {BLKREFS 331 group inside BLOCK_RECORD _Model_Space and broken SORTENTSTABLE
    out_lines: list[str] = []
    injected_blkref = False
    for i in range(0, len(lines) - 1, 2):
        code, val = lines[i].strip(), lines[i + 1].strip()
        out_lines.extend([lines[i], lines[i + 1]])
        if not injected_blkref and code == "2" and val == "*Model_Space":
            out_lines.extend(["102", "{BLKREFS", "331", "190", "102", "}"])
            injected_blkref = True
    # Append invalid SORTENTSTABLE (two consecutive 331 codes) before final EOF
    assert out_lines[-2].strip() == "0" and out_lines[-1].strip() == "EOF"
    corrupt_sort = ["0", "SORTENTSTABLE", "5", "FFFF", "331", "10", "331", "20"]
    final_lines = out_lines[:-2] + corrupt_sort + out_lines[-2:]

    res = scan_plan_profile_upload(
        file_name="corrupt_sort.dxf",
        stream=io.BytesIO(("\n".join(final_lines) + "\n").encode("utf-8")),
    )
    assert res["extraction_method"] == "dxf-ezdxf"
    assert any("XREF" in w for w in res["warnings"])


def test_dxf_elev_excludes_ara_mesafe_and_picks_round_kp_band() -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ZEMİN", dxfattribs={"insert": (-500, 100)})
    msp.add_text("ARA MESAFE", dxfattribs={"insert": (-500, 500)})

    # Band 1: 12 round 20m KPs at y=1000
    for idx in range(12):
        x = idx * 100.0
        msp.add_text(f"24+{idx * 20:03d}.000", dxfattribs={"insert": (x, 1000.0)})
        # Spacing row near ARA MESAFE (y=500): all 20.00 / 12.50
        msp.add_text("20.00" if idx % 3 else "12.50", dxfattribs={"insert": (x, 500.0)})
        # True terrain elevation row at y=2800 (above ZEMIN hint by >60 units, slightly offset in x=x+8)
        msp.add_text(f"{2025.0 + idx:.2f}", dxfattribs={"insert": (x + 8.0, 2800.0)})

    # Band 2: 13 slanted KPs at y=850 (1 more item, not multiples of 20)
    for idx in range(13):
        msp.add_text(f"24+{648 + idx * 17:03d}.707", dxfattribs={"insert": (idx * 90.0, 850.0)})

    buf = io.StringIO()
    doc.write(buf)
    res = scan_plan_profile_upload(
        file_name="24_28_test.dxf",
        stream=io.BytesIO(buf.getvalue().encode("utf-8")),
    )
    assert res["min_kp"] == "24+000"
    assert res["max_kp"] == "24+220"
    assert res["detected_sheet_kind"] == "detailed_plan_profile"
    assert res["draft_sections"] == []
    elevs = [p["elevation_m"] for p in res["profile_points"]]
    assert min(elevs) == pytest.approx(2025.0)
    assert max(elevs) == pytest.approx(2036.0)


def test_dxf_stepped_multi_y_kp_merging() -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ZEMİN", dxfattribs={"insert": (-200, -900)})
    # Stepped KP bands: 3 bands with 9 stations each -> 27 total (0+000..4+000)
    for step_idx in range(3):
        y_kp = -1000.0 - step_idx * 300.0
        y_el = y_kp - 100.0
        for j in range(9):
            km_m = step_idx * 1500.0 + j * 150.0
            x = step_idx * 2000.0 + j * 150.0
            km = int(km_m // 1000)
            m_rem = km_m - km * 1000
            msp.add_text(f"{km}+{m_rem:06.2f}", dxfattribs={"insert": (x, y_kp)})
            msp.add_text(f"{110.0 + step_idx * 20 + j:.2f}", dxfattribs={"insert": (x, y_el)})

    buf = io.StringIO()
    doc.write(buf)
    res = scan_plan_profile_upload(
        file_name="stepped_0_4000.dxf",
        stream=io.BytesIO(buf.getvalue().encode("utf-8")),
    )
    assert res["min_kp"] == "0+000"
    assert res["max_kp"] == "4+200"
    assert res["station_count"] == 27


def test_x65m_grade_mojibake_fix_and_mevcut_project_filter() -> None:
    from app.services import dossier as dossier_service
    from app.services.plan_profile import _fix_turkish_mojibake

    meta = _extract_pipe_meta("ÇAP : 40''  API X65M")
    assert "X65" in meta["material_grade"]
    assert meta["smys_mpa"] == pytest.approx(450.0)
    assert meta["outside_diameter_mm"] == pytest.approx(1016.0)

    assert _fix_turkish_mojibake("SÝLÝFKE ÝLÇESÝ") == "SİLİFKE İLÇESİ"

    proj = dossier_service.extract_project_name_from_text(
        "\n".join(
            [
                "MEVCUT DGBH",
                'MEVCUT 8" PT1 DGBH',
                "BORU HATTI İŞARETLERİ",
                "ALİAĞA - ÜÇPINAR DOĞAL GAZ BORU HATTI",
            ]
        ),
        max_lines=None,
    )
    assert proj == "ALİAĞA - ÜÇPINAR DOĞAL GAZ BORU HATTI"


def test_numbered_note_exclusion_zemin_interp_and_unitless_wt_row() -> None:
    from app.services import dossier as dossier_service

    # Numbered DSİ/engineering notes must not be extracted as project title
    note_only = "\n".join(
        [
            "2. DEVLET SU İŞLERİ 2. BÖLGE MÜDÜRLÜĞÜNÜN YAZISINDA BORU HATTININ TESİS EDİLMESİ BELİRTİLMİŞTİR.",
            "EGE BÖLGESİ ALİAĞA DGBH PROJESİ",
        ]
    )
    assert dossier_service.extract_project_name_from_text(note_only, max_lines=None) == (
        "EGE BÖLGESİ ALİAĞA DGBH PROJESİ"
    )

    # DXF with unitless ET KALINLIĞI (mm) row and ZEMİN row whose x coordinates sit between KP ticks
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ÇAP : 40'' API X65M", dxfattribs={"insert": (-300, 300)})
    msp.add_text("ET KALINLIĞI (mm)", dxfattribs={"insert": (-300, 100)})
    msp.add_text("14.3", dxfattribs={"insert": (100, 108)})
    msp.add_text("14.3", dxfattribs={"insert": (300, 108)})
    msp.add_text("11.9", dxfattribs={"insert": (500, 108)})
    msp.add_text("ZEMİN", dxfattribs={"insert": (-300, -200)})

    # 12 KP stations at x = 0, 200, 400, ... (0+000 .. 2+200)
    for idx in range(12):
        km_m = idx * 200
        msp.add_text(f"{km_m // 1000}+{km_m % 1000:03d}", dxfattribs={"insert": (idx * 200.0, 0.0)})
        # Place terrain elevations at x shifted by +35 (outside x_tol=15) on ZEMIN row y=-215
        msp.add_text(f"{320.0 + idx:.2f}", dxfattribs={"insert": (idx * 200.0 + 35.0, -215.0)})

    buf = io.StringIO()
    doc.write(buf)
    res = scan_plan_profile_upload(
        file_name="aliaga_unitless_wt.dxf",
        stream=io.BytesIO(buf.getvalue().encode("utf-8")),
    )
    assert res["pipe_meta"]["wall_thickness_mm"] == pytest.approx(14.3)
    assert res["elevation_point_count"] == 12
    assert res["detected_sheet_kind"] == "detailed_plan_profile"
    assert res["draft_sections"] == []
    elevs = [p["elevation_m"] for p in res["profile_points"]]
    assert min(elevs) == pytest.approx(320.0)
    assert max(elevs) == pytest.approx(331.0)


def test_missing_design_pressure_warns_on_scan_and_stays_none_on_commit(
    client: TestClient, headers: dict[str, str]
) -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ÇAP : 16'' API 5L X52", dxfattribs={"insert": (-200, 200)})
    for idx in range(4):
        msp.add_text(f"{idx}+000", dxfattribs={"insert": (idx * 500.0, 0.0)})
        msp.add_text(f"{100.0 + idx:.2f}", dxfattribs={"insert": (idx * 500.0, -100.0)})

    buf = io.StringIO()
    doc.write(buf)
    res_no_dp = scan_plan_profile_upload(
        file_name="no_dp.dxf",
        stream=io.BytesIO(buf.getvalue().encode("utf-8")),
    )
    assert res_no_dp["pipe_meta"]["design_pressure_bar"] is None
    assert _MISSING_DP_WARNING in res_no_dp["warnings"]

    msp.add_text("TASARIM BASINCI : 67.5 bar", dxfattribs={"insert": (-200, 150)})
    buf_dp = io.StringIO()
    doc.write(buf_dp)
    res_with_dp = scan_plan_profile_upload(
        file_name="with_dp.dxf",
        stream=io.BytesIO(buf_dp.getvalue().encode("utf-8")),
    )
    assert res_with_dp["pipe_meta"]["design_pressure_bar"] == pytest.approx(67.5)
    assert _MISSING_DP_WARNING not in res_with_dp["warnings"]

    commit_resp = client.post(
        "/api/projects/plan-profile/commit",
        json={
            "project_name": "DP Guard Test DGBH",
            "project_code": "DPG-01",
            "sections": [
                {
                    "section_no": "Bölüm 1",
                    "start_kp": "0+000",
                    "end_kp": "3+000",
                    "length_m": 3000.0,
                },
                {
                    "section_no": "Bölüm 2",
                    "start_kp": "3+000",
                    "end_kp": "6+000",
                    "length_m": 3000.0,
                    "design_pressure_bar": 67.5,
                },
            ],
        },
        headers=headers,
    )
    assert commit_resp.status_code == 201, commit_resp.text
    items = commit_resp.json()["items"]
    s1 = client.get(f"/api/sessions/{items[0]['id']}", headers=headers).json()
    s2 = client.get(f"/api/sessions/{items[1]['id']}", headers=headers).json()
    assert s1["inputs"]["section_profile"]["design_pressure_bar"] is None
    assert s2["inputs"]["section_profile"]["design_pressure_bar"] == pytest.approx(67.5)


def test_dgn_upload_returns_explicit_conversion_guidance() -> None:
    with pytest.raises(AppError) as exc_info:
        scan_plan_profile_upload(
            file_name="BTE-TMK-KGZ-PL-MEC-DGN-0001.dgn",
            stream=io.BytesIO(b"dummy"),
        )
    assert exc_info.value.status_code == 415
    assert exc_info.value.code == "unsupported_format"
    assert ".dgn" in exc_info.value.message
    assert "PDF veya DWG/DXF" in exc_info.value.message


def test_neighbor_sheet_kp_overflow_trimmed_to_elevation_profile() -> None:
    lines = ["ÇAP : 10'' API 5L X46", "5.2 mm"]
    for idx in range(21):
        km_m = 40_000 + idx * 200
        elev = 2125.0 + idx * 4.45
        lines.append(f"KP {km_m // 1000}+{km_m % 1000:03d}   Kot: {elev:.2f} m")
    lines.extend(["KP 39+800", "KP 39+900", "KP 44+300", "KP 44+700"])

    res = parse_plan_profile_text("\n".join(lines))
    assert res["min_kp"] == "40+000"
    assert res["max_kp"] == "44+000"
    assert res["draft_sections"][0]["length_m"] == pytest.approx(4000.0)

    long_lines = ["ÇAP : 10'' API 5L X46", "5.2 mm"]
    for idx in range(21):
        km_m = idx * 500
        elev = 100.0 + idx * 5.0
        long_lines.append(f"KP {km_m // 1000}+{km_m % 1000:03d}   Kot: {elev:.2f} m")
    long_lines.append("KP 10+100")

    res_long = parse_plan_profile_text("\n".join(long_lines))
    assert res_long["min_kp"] == "0+000"
    assert res_long["max_kp"] == "10+100"


def test_plan_profile_scan_async_queue_and_workspace_isolation(
    client: TestClient, headers: dict[str, str]
) -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_text("ÇAP : 16'' API 5L X52", dxfattribs={"insert": (-200, 200)})
    for idx in range(4):
        msp.add_text(f"{idx}+000", dxfattribs={"insert": (idx * 500.0, 0.0)})
        msp.add_text(f"{100.0 + idx:.2f}", dxfattribs={"insert": (idx * 500.0, -100.0)})
    buf = io.StringIO()
    doc.write(buf)
    dxf_bytes = buf.getvalue().encode("utf-8")

    # 1) async_mode="true" returns 202 and completes in background
    enqueue_resp = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("async_test.dxf", dxf_bytes, "application/dxf")},
        data={"async_mode": "true"},
        headers=headers,
    )
    assert enqueue_resp.status_code == 202, enqueue_resp.text
    job = enqueue_resp.json()
    job_id = job["job_id"]
    assert job["status"] in {"queued", "running", "completed"}

    deadline = time.monotonic() + 5.0
    while job["status"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(0.05)
        poll_resp = client.get(f"/api/projects/plan-profile/scan-jobs/{job_id}", headers=headers)
        assert poll_resp.status_code == 200
        job = poll_resp.json()

    assert job["status"] == "completed", job
    assert job["result"]["extraction_method"] == "dxf-ezdxf"
    assert isinstance(job["result"]["similar_projects"], list)
    assert isinstance(job.get("progress"), dict)
    assert job["progress"]["stage"] == "done"
    assert job["progress"]["percent"] == 100
    assert job["progress"]["elapsed_s"] >= 0.0

    # 2) Workspace isolation (anti-IDOR)
    other_resp = client.get(
        f"/api/projects/plan-profile/scan-jobs/{job_id}",
        headers={"X-Session-ID": "other-workspace"},
    )
    assert other_resp.status_code == 404

    # 3) Prefer: respond-async also triggers 202
    prefer_resp = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("prefer_test.dxf", dxf_bytes, "application/dxf")},
        headers={**headers, "Prefer": "respond-async"},
    )
    assert prefer_resp.status_code == 202, prefer_resp.text
    prefer_job = prefer_resp.json()
    prefer_deadline = time.monotonic() + 5.0
    while prefer_job["status"] in {"queued", "running"} and time.monotonic() < prefer_deadline:
        time.sleep(0.05)
        prefer_job = client.get(
            f"/api/projects/plan-profile/scan-jobs/{prefer_job['job_id']}", headers=headers
        ).json()
    assert prefer_job["status"] == "completed"

    # 4) .dgn fails synchronously with 415 even when async_mode=true
    dgn_resp = client.post(
        "/api/projects/plan-profile/scan",
        files={"file": ("sample.dgn", b"dummy", "application/octet-stream")},
        data={"async_mode": "true"},
        headers=headers,
    )
    assert dgn_resp.status_code == 415
    assert dgn_resp.json()["code"] == "unsupported_format"


def test_em_priority_over_ym_in_activity_profile_and_dossier() -> None:
    from app.services import dossier as dossier_service

    text = "\n".join(
        [
            "BOTAS HIZAN DGBH HIDROSTATIK TEST AKTIVITESI PROFILI SECTION 4",
            "YM: 10+000.00   YM: 11+150.00",
            "EM: 10+000.00 - EM: 11+215.50",
            "Hs: 1410.00   Hmax: 1520.00   Hmin: 1390.00   He: 1450.00",
        ]
    )
    res = parse_plan_profile_text(text)
    assert len(res["draft_sections"]) == 1
    ds = res["draft_sections"][0]
    assert ds["start_m"] == pytest.approx(10_000.0)
    assert ds["end_m"] == pytest.approx(11_215.5)
    assert ds["length_m"] == pytest.approx(1215.5)

    # Also verify dossier parse_hydrotest_form_text picks EM over YM
    dossier_text = "\n".join(
        [
            "HIDROSTATIK TEST RAPORU",
            "BOLUM NO: 4",
            "YM: 10+000.00 - YM: 11+150.00",
            "EM: 10+000.00 - EM: 11+215.50",
            "DIS CAP: 406.4 mm   ET KALINLIGI: 9.53 mm   TEST BASINCI: 95 bar",
        ]
    )
    parsed_form = dossier_service._extract_form_specific_data("pressure_test", dossier_text)
    hdr = parsed_form.get("header") or {}
    assert "10+000" in str(hdr.get("start_kp"))
    assert "11+215" in str(hdr.get("end_kp"))
    assert hdr.get("length_m") == pytest.approx(1215.5)


def test_scan_plan_profile_upload_uses_scanned_profile_ocr_fallbacks(monkeypatch) -> None:
    from app.services import plan_profile as pp
    from PIL import Image

    from hidrostatik_test.services import scanned_profile_ocr as sp_ocr

    hydro_result = sp_ocr.ScannedProfileResult(
        filename="hizan_sec1.pdf",
        parser_mode="ocr_hydrotest_profile",
        section_name="BÖLÜM 1",
        points=[
            sp_ocr.ProfilePoint(kp_m=1000.0, ground_elev_m=1100.0, source_file="hizan_sec1.pdf"),
            sp_ocr.ProfilePoint(kp_m=1500.0, ground_elev_m=1145.0, source_file="hizan_sec1.pdf"),
            sp_ocr.ProfilePoint(kp_m=2200.0, ground_elev_m=1120.0, source_file="hizan_sec1.pdf"),
        ],
        wt_segments=[
            sp_ocr.ProfileWallSegment(start_kp_m=1000.0, end_kp_m=1800.0, wall_thickness_mm=9.53),
            sp_ocr.ProfileWallSegment(start_kp_m=1800.0, end_kp_m=2200.0, wall_thickness_mm=12.70),
        ],
        features=[
            sp_ocr.ProfileCrossing(
                kp_start_m=1600.0,
                kp_end_m=1600.0,
                feature_type="dry_stream",
                name="DERE GECISI",
                protection_type="CCW",
            )
        ],
        start_kp_m=1000.0,
        end_kp_m=2200.0,
        od_mm=406.4,
        smys_mpa=450.0,
        material_grade="API 5L X65",
        design_pressure_bar=80.0,
        engine="mock",
        confidence=0.92,
    )

    monkeypatch.setattr(pp, "_extract_sideways_cad_plan_profile", lambda *a, **kw: None)
    monkeypatch.setattr(pp, "_extract_pdf_text_fitz", lambda *a, **kw: [""])
    monkeypatch.setattr(pp, "extract_text", pp._DEFAULT_EXTRACT_TEXT)
    monkeypatch.setattr(pp, "_DEFAULT_EXTRACT_TEXT", lambda *_a, **_kw: [])
    monkeypatch.setattr(pp, "_extract_cad_plan_profile", lambda *a, **kw: None)
    monkeypatch.setattr(
        sp_ocr, "parse_hydrotest_section_profile_pdf", lambda *a, **kw: [hydro_result]
    )

    # Note: scan_plan_profile_upload checks `extract_text is _DEFAULT_EXTRACT_TEXT`,
    # so re-bind both to a dummy callable returning empty pages.
    empty_extract = lambda *_a, **_kw: []  # noqa: E731
    monkeypatch.setattr(pp, "_DEFAULT_EXTRACT_TEXT", empty_extract)
    monkeypatch.setattr(pp, "extract_text", empty_extract)

    res_pdf = scan_plan_profile_upload(
        file_name="hizan_sec1.pdf",
        stream=io.BytesIO(b"%PDF-1.4 dummy scanned profile"),
    )
    assert res_pdf["extraction_method"] == "ocr-hydrotest-profile"
    assert res_pdf["elevation_point_count"] == 3
    assert res_pdf["pipe_meta"]["outside_diameter_mm"] == pytest.approx(406.4)
    assert res_pdf["pipe_meta"]["wall_thickness_mm"] == pytest.approx(9.53)
    assert res_pdf["pipe_meta"]["design_pressure_bar"] == pytest.approx(80.0)
    assert res_pdf["draft_sections"][0]["section_no"] == "BÖLÜM 1"
    assert res_pdf["draft_sections"][0]["landmarks"][0]["kind"] == "dry_stream"

    # Now test raster PNG band fallback
    buf_png = io.BytesIO()
    Image.new("RGB", (600, 300), "white").save(buf_png, format="PNG")
    band_res = sp_ocr.ScannedProfileResult(
        filename="sheet.png",
        parser_mode="ocr_profile_band",
        points=[
            sp_ocr.ProfilePoint(kp_m=0.0, ground_elev_m=100.0, source_file="sheet.png"),
            sp_ocr.ProfilePoint(kp_m=500.0, ground_elev_m=118.0, source_file="sheet.png"),
        ],
        start_kp_m=0.0,
        end_kp_m=500.0,
        od_mm=323.9,
        design_pressure_bar=64.0,
        engine="mock",
        confidence=0.88,
    )
    monkeypatch.setattr(
        sp_ocr,
        "auto_orient_scanned_page",
        lambda img, **_kw: (img, 0, [], "mock", None),
    )
    monkeypatch.setattr(sp_ocr, "is_hydrotest_section_profile", lambda _toks: False)
    monkeypatch.setattr(sp_ocr, "parse_scanned_profile_band_image", lambda *a, **kw: band_res)

    res_png = scan_plan_profile_upload(
        file_name="sheet.png",
        stream=io.BytesIO(buf_png.getvalue()),
    )
    assert res_png["extraction_method"] == "ocr-profile-band"
    assert res_png["elevation_point_count"] == 2
    assert res_png["pipe_meta"]["outside_diameter_mm"] == pytest.approx(323.9)
