from __future__ import annotations

import math

import pytest

from hidrostatik_test.domain.hydraulic_audit import (
    ElevationPoint,
    ExistingSectionInput,
    LocationClassZone,
    PipelineProfile,
    SectioningPolicy,
    WallThicknessSegment,
    compute_probes,
    evaluate_existing_sections,
    evaluate_section,
    format_kp,
    hoop_stress_mpa,
    hydraulic_head_bar,
    pipe_internal_volume_m3,
    smys_pressure_bar,
    water_ab_coefficients,
)


def _sample_profile(max_elev: float = 1200.0, min_elev: float = 1000.0) -> PipelineProfile:
    return PipelineProfile(
        project_name="Test Hattı",
        od_mm=406.4,
        default_wall_thickness_mm=6.4,
        smys_mpa=415.0,
        material_grade="API 5L X60",
        design_pressure_bar=75.0,
        default_location_class=1,
        points=[
            ElevationPoint(kp_m=0.0, ground_elev_m=min_elev),
            ElevationPoint(kp_m=5000.0, ground_elev_m=max_elev),
            ElevationPoint(kp_m=10000.0, ground_elev_m=(min_elev + max_elev) * 0.5),
        ],
    )


def test_format_kp() -> None:
    assert format_kp(0.0) == "0+000"
    assert format_kp(12345.0) == "12+345"
    assert format_kp(12345.67) == "12+345.67"
    assert format_kp(999.999) == "1+000"


def test_evaluate_section_accept_and_field_metrics() -> None:
    profile = _sample_profile(max_elev=1150.0, min_elev=1000.0)
    policy = SectioningPolicy(water_temp_c=15.0, smys_limit_pct=100.0)
    res = evaluate_section(profile, 0.0, 10000.0, policy, section_no=1)

    assert res.feasible is True
    assert res.within_length_limit is True
    assert res.within_volume_limit is True
    assert res.within_pressure_limit is True
    assert res.governing_class == 1
    assert res.min_test_factor == 1.25
    assert math.isclose(res.p_min_bar, 93.75, abs_tol=1e-3)
    expected_span = hydraulic_head_bar(150.0, 15.0)
    assert math.isclose(res.hydraulic_span_bar, expected_span, abs_tol=0.01)
    assert math.isclose(res.p_max_bar, 93.75 + expected_span, abs_tol=0.01)
    assert math.isclose(
        res.limiting_p_100_smys_bar, smys_pressure_bar(406.4, 6.4, 415.0), abs_tol=0.01
    )
    assert math.isclose(res.header_rating_bar, round(1.33 * res.p_max_bar, 2), abs_tol=0.02)
    assert res.vp_m3_per_bar > 0
    assert res.dp_dt_bar_per_c > 0
    assert math.isclose(res.yield_volume_02pct_m3, round(0.002 * res.volume_m3, 3), abs_tol=1e-3)
    assert math.isclose(
        res.hoop_stress_max_mpa, hoop_stress_mpa(res.p_max_bar, 406.4, 6.4), abs_tol=0.05
    )
    # 10,000 m section -> probes at 1 m, 2500.5 m, 5000 m, 7499.5 m, 9999 m (5 probes)
    assert len(res.probes) == 5
    assert res.probes[0].role == "start_offset"
    assert res.probes[-1].role == "end_offset"


def test_evaluate_section_reject_smys_and_length() -> None:
    # 450 m elevation difference on 16" 6.4mm X60 -> Pmax > 130.7 bar (100% SMYS)
    profile = _sample_profile(max_elev=1450.0, min_elev=1000.0)
    policy = SectioningPolicy(max_length_m=8000.0, water_temp_c=15.0)
    res = evaluate_section(profile, 0.0, 10000.0, policy, section_no=1)

    assert res.feasible is False
    assert res.within_length_limit is False
    assert res.within_pressure_limit is False
    assert len(res.infeasible_reasons) >= 2


def test_local_smys_vs_conservative_multi_wt() -> None:
    # Valley at KP 0..2000 has thick pipe (9.5 mm), hilltop at KP 2000..4000 has thin pipe (6.4 mm).
    # Conservative mode fails (6.4 mm checked against valley Pmax), Local SMYS mode passes!
    profile = PipelineProfile(
        project_name="Multi-WT Valley",
        od_mm=406.4,
        default_wall_thickness_mm=6.4,
        smys_mpa=415.0,
        material_grade="API 5L X60",
        design_pressure_bar=75.0,
        default_location_class=1,
        points=[
            ElevationPoint(kp_m=0.0, ground_elev_m=1000.0),
            ElevationPoint(kp_m=2000.0, ground_elev_m=1300.0),
            ElevationPoint(kp_m=4000.0, ground_elev_m=1420.0),
        ],
        wt_segments=[
            WallThicknessSegment(start_kp_m=0.0, end_kp_m=2000.0, wall_thickness_mm=9.5),
            WallThicknessSegment(start_kp_m=2000.0, end_kp_m=4000.0, wall_thickness_mm=6.4),
        ],
    )
    res_cons = evaluate_section(profile, 0.0, 4000.0, SectioningPolicy(local_smys_check=False))
    res_local = evaluate_section(profile, 0.0, 4000.0, SectioningPolicy(local_smys_check=True))

    assert res_cons.within_pressure_limit is False
    assert any("Yerel SMYS" in cause for cause in res_cons.infeasibility_causes)
    assert res_local.within_pressure_limit is True
    assert res_local.feasible is True


def test_class_3_governing_factor() -> None:
    profile = _sample_profile(max_elev=1100.0, min_elev=1000.0)
    profile.class_zones = [LocationClassZone(start_kp_m=2000.0, end_kp_m=4000.0, location_class=3)]
    res = evaluate_section(profile, 0.0, 10000.0, SectioningPolicy())
    assert res.governing_class == 3
    assert res.min_test_factor == 1.50
    assert math.isclose(res.p_min_bar, 112.5, abs_tol=1e-3)


def test_evaluate_existing_sections_synthesis_and_cascade_water() -> None:
    sections = [
        ExistingSectionInput(
            section_no=1,
            name="Bölüm 1",
            session_id="sess-1",
            start_kp_m=0.0,
            end_kp_m=5000.0,
            hs_m=1000.0,
            he_m=1080.0,
            hmax_m=1120.0,
            hmin_m=990.0,
        ),
        ExistingSectionInput(
            section_no=2,
            name="Bölüm 2",
            session_id="sess-2",
            start_kp_m=5000.0,
            end_kp_m=10000.0,
            hs_m=1080.0,
            he_m=1020.0,
            hmax_m=1100.0,
            hmin_m=1010.0,
        ),
    ]
    pipe_spec = {
        "project_name": "Didim DGBH",
        "od_mm": 406.4,
        "default_wall_thickness_mm": 6.4,
        "smys_mpa": 415.0,
        "material_grade": "API 5L X60",
        "design_pressure_bar": 75.0,
        "default_location_class": 1,
    }
    merged, plan = evaluate_existing_sections(pipe_spec, sections, SectioningPolicy())

    assert plan.section_count == 2
    assert plan.feasible_all is True
    assert plan.sections[0].session_id == "sess-1"
    assert plan.sections[0].section_name == "Bölüm 1"
    expected_vol = pipe_internal_volume_m3(406.4, 6.4, 5000.0)
    assert math.isclose(plan.sections[0].volume_m3, expected_vol, rel_tol=1e-3)
    assert math.isclose(plan.cascade_reusable_m3, round(expected_vol * 0.8, 2), abs_tol=0.1)
    assert plan.net_water_demand_m3 < plan.total_volume_m3
    assert len(merged.points) >= 4


def test_evaluate_existing_sections_validation_errors() -> None:
    bad_sec = ExistingSectionInput(
        start_kp_m=5000.0,
        end_kp_m=4000.0,
        hs_m=100.0,
        he_m=100.0,
        hmax_m=100.0,
        hmin_m=100.0,
    )
    with pytest.raises(ValueError, match="Bitiş KP"):
        evaluate_existing_sections({"od_mm": 406.4}, [bad_sec])


def test_water_ab_and_probes_short_section() -> None:
    a, b = water_ab_coefficients(15.0, 100.0)
    assert 35.0 <= a <= 55.0
    assert 80.0 <= b <= 200.0
    probes = compute_probes(0.0, 2.0)
    assert len(probes) == 1
    assert probes[0].kp_m == 1.0
