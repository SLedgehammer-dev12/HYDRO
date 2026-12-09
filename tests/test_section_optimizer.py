from __future__ import annotations

import unittest

from hidrostatik_test.domain.hydraulic_audit import (
    ElevationPoint,
    PipelineProfile,
    SectioningPolicy,
    SpecialFeature,
    WallThicknessSegment,
    WaterSourcePoint,
)
from hidrostatik_test.domain.section_optimizer import (
    evaluate_custom_splits,
    optimize_sections,
)


def _steep_profile() -> PipelineProfile:
    points = [
        ElevationPoint(kp_m=float(kp), ground_elev_m=1000.0 + (700.0 * kp / 12000.0))
        for kp in range(0, 12001, 250)
    ]
    return PipelineProfile(
        project_name="Dağlık Hat",
        od_mm=406.4,
        default_wall_thickness_mm=6.4,
        smys_mpa=415.0,
        material_grade="API 5L X60",
        design_pressure_bar=75.0,
        default_location_class=1,
        points=points,
        water_sources=[
            WaterSourcePoint(kp_m=4000.0, name="Dere 1", has_road_access=True),
            WaterSourcePoint(kp_m=8000.0, name="Dere 2", has_road_access=True),
        ],
    )


class SectionOptimizerTests(unittest.TestCase):
    def test_optimize_sections_splits_steep_terrain_feasibly(self) -> None:
        profile = _steep_profile()
        plan = optimize_sections(profile, SectioningPolicy(water_temp_c=15.0, smys_limit_pct=100.0))

        self.assertGreaterEqual(plan.section_count, 2)
        self.assertTrue(plan.feasible_all)
        self.assertLessEqual(abs(plan.total_length_m - 12000.0), 1.0)
        self.assertEqual(plan.split_kps[0], 0.0)
        self.assertEqual(plan.split_kps[-1], 12000.0)

    def test_optimize_sections_respects_forbidden_crossing_and_locked_splits(self) -> None:
        profile = _steep_profile()
        profile.features = [
            SpecialFeature(
                kp_start_m=5900.0,
                kp_end_m=6100.0,
                feature_type="wet_stream",
                name="Büyük Dere Geçişi",
                forbid_header=True,
            )
        ]
        policy = SectioningPolicy(
            forbid_header_in_crossings=True,
            crossing_buffer_m=50.0,
            locked_split_kps=(3000.0,),
        )
        plan = optimize_sections(profile, policy)

        self.assertTrue(plan.feasible_all)
        self.assertTrue(any(abs(kp - 3000.0) <= 1.5 for kp in plan.split_kps))
        for kp in plan.split_kps[1:-1]:
            self.assertFalse(5850.0 < kp < 6150.0)

    def test_optimize_sections_pretest_crossing_isolation(self) -> None:
        profile = _steep_profile()
        profile.features = [
            SpecialFeature(
                kp_start_m=5000.0,
                kp_end_m=5120.0,
                feature_type="highway",
                name="Otoyol Geçişi",
                forbid_header=True,
                isolate_pretest=True,
            )
        ]
        plan = optimize_sections(
            profile,
            SectioningPolicy(forbid_header_in_crossings=True, crossing_buffer_m=25.0),
        )
        self.assertTrue(any(sec.is_pretest_crossing for sec in plan.sections))

    def test_optimize_sections_split_on_wt_change(self) -> None:
        profile = PipelineProfile(
            project_name="WT Değişim Hattı",
            od_mm=406.4,
            default_wall_thickness_mm=6.4,
            smys_mpa=415.0,
            design_pressure_bar=75.0,
            points=[
                ElevationPoint(kp_m=0.0, ground_elev_m=100.0),
                ElevationPoint(kp_m=5000.0, ground_elev_m=110.0),
                ElevationPoint(kp_m=10000.0, ground_elev_m=105.0),
            ],
            wt_segments=[
                WallThicknessSegment(start_kp_m=0.0, end_kp_m=5000.0, wall_thickness_mm=6.4),
                WallThicknessSegment(start_kp_m=5000.0, end_kp_m=10000.0, wall_thickness_mm=8.74),
            ],
        )
        plan = optimize_sections(profile, SectioningPolicy(split_on_wt_change=True))
        self.assertEqual(plan.section_count, 2)
        self.assertTrue(any(abs(kp - 5000.0) <= 1.0 for kp in plan.split_kps))

    def test_evaluate_custom_splits_warns_on_forbidden_header(self) -> None:
        profile = _steep_profile()
        profile.features = [
            SpecialFeature(
                kp_start_m=5950.0,
                kp_end_m=6050.0,
                feature_type="wet_stream",
                name="Dere",
                forbid_header=True,
            )
        ]
        plan = evaluate_custom_splits(
            profile,
            [6000.0],
            SectioningPolicy(forbid_header_in_crossings=True, crossing_buffer_m=25.0),
        )
        self.assertTrue(any("yasak geçiş" in w for w in plan.warnings))
