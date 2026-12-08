"""Multi-section NGTL 5007 hydraulic control audit engine.

Adapted from Hydrostatik Test Section (`section_engine/domain/physics.py` &
`models.py`) into HYDRO's dependency-free engineering core so both the web
backend and desktop/CLI layers share a single source of truth.
"""

from __future__ import annotations

import functools
import math
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Final

from .pressure_profile import (
    CLASS_1_2_MIN_FACTOR,
    CLASS_3_4_MIN_FACTOR,
    GRAVITY_M_PER_S2,
    MAX_TEST_SECTION_LENGTH_M,
    MAX_TEST_SECTION_VOLUME_M3,
    PRESSURE_CONVERSION_PASCAL_TO_BAR,
)
from .water_properties import calculate_water_density

MAX_PROBE_SPACING_M: Final[float] = 2500.0
PROBE_END_OFFSET_M: Final[float] = 1.0

VALID_FEATURE_TYPES: Final[frozenset[str]] = frozenset(
    {
        "pig_station",
        "valve_station",
        "wet_stream",
        "dry_stream",
        "highway",
        "road",
        "railway",
        "hdd",
        "power_line",
        "telecom",
        "foreign_pipe",
        "special_crossing",
    }
)


def format_kp(kp_m: float) -> str:
    """Format distance in meters to standard K+MMM(.MM) notation."""
    sign = "-" if kp_m < 0 else ""
    val = round(abs(float(kp_m)), 2)
    km = int(val // 1000.0)
    rem = val - km * 1000.0
    if abs(rem - round(rem)) < 1e-2:
        rem_int = int(round(rem))
        if rem_int >= 1000:
            km += rem_int // 1000
            rem_int %= 1000
        return f"{sign}{km}+{rem_int:03d}"
    return f"{sign}{km}+{rem:06.2f}"


@dataclass(frozen=True)
class ElevationPoint:
    kp_m: float
    ground_elev_m: float
    pipe_elev_m: float | None = None
    plan_x_m: float | None = None
    plan_z_m: float | None = None
    source_file: str = ""
    confidence: float = 1.0

    def effective_elevation_m(self) -> float:
        return self.pipe_elev_m if self.pipe_elev_m is not None else self.ground_elev_m

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class HorizontalCurve:
    kp_m: float
    some_no: str = ""
    to_kp_m: float | None = None
    tf_kp_m: float | None = None
    radius_m: float = 0.0
    angle_grad: float = 0.0
    tangent_m: float = 0.0
    arc_length_m: float = 0.0
    bisectrix_m: float = 0.0
    easting_m: float | None = None
    northing_m: float | None = None
    source_file: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class WallThicknessSegment:
    start_kp_m: float
    end_kp_m: float
    wall_thickness_mm: float
    od_mm: float | None = None
    smys_mpa: float | None = None
    material_grade: str = ""
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.wall_thickness_mm <= 0:
            raise ValueError("wall_thickness_mm must be > 0")
        if self.end_kp_m < self.start_kp_m:
            raise ValueError("end_kp_m must be >= start_kp_m")
        if self.od_mm is not None and self.od_mm <= 0:
            raise ValueError("od_mm must be > 0")
        if self.smys_mpa is not None and self.smys_mpa <= 0:
            raise ValueError("smys_mpa must be > 0")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LocationClassZone:
    start_kp_m: float
    end_kp_m: float
    location_class: int = 1
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.end_kp_m < self.start_kp_m:
            raise ValueError("end_kp_m must be >= start_kp_m")
        if not (1 <= int(self.location_class) <= 4):
            raise ValueError("location_class must be between 1 and 4")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SpecialFeature:
    kp_start_m: float
    kp_end_m: float
    name: str
    feature_type: str = "special_crossing"
    typical_ref: str = ""
    protection_type: str = ""
    crossing_length_m: float | None = None
    force_split: bool = False
    forbid_header: bool = True
    isolate_pretest: bool = False
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.kp_end_m < self.kp_start_m:
            raise ValueError("kp_end_m must be >= kp_start_m")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class WaterSourcePoint:
    kp_m: float
    name: str
    has_road_access: bool = True
    purpose: str = "supply"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PipelineProfile:
    project_name: str = "Boru Hattı Projesi"
    od_mm: float = 406.4
    default_wall_thickness_mm: float = 6.4
    smys_mpa: float = 415.0
    material_grade: str = "API 5L PSL2 X60"
    design_pressure_bar: float = 75.0
    default_location_class: int = 1
    points: list[ElevationPoint] = field(default_factory=list)
    wt_segments: list[WallThicknessSegment] = field(default_factory=list)
    class_zones: list[LocationClassZone] = field(default_factory=list)
    features: list[SpecialFeature] = field(default_factory=list)
    water_sources: list[WaterSourcePoint] = field(default_factory=list)
    horizontal_curves: list[HorizontalCurve] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.od_mm <= 0:
            raise ValueError("od_mm must be > 0")
        if self.default_wall_thickness_mm <= 0:
            raise ValueError("default_wall_thickness_mm must be > 0")
        if self.smys_mpa <= 0:
            raise ValueError("smys_mpa must be > 0")
        if self.design_pressure_bar <= 0:
            raise ValueError("design_pressure_bar must be > 0")
        if not (1 <= int(self.default_location_class) <= 4):
            raise ValueError("default_location_class must be between 1 and 4")

    @property
    def min_kp_m(self) -> float:
        return min(p.kp_m for p in self.points) if self.points else 0.0

    @property
    def max_kp_m(self) -> float:
        return max(p.kp_m for p in self.points) if self.points else 0.0

    @property
    def distinct_wall_thicknesses(self) -> list[float]:
        wts = {round(seg.wall_thickness_mm, 3) for seg in self.wt_segments}
        if not wts:
            return [round(self.default_wall_thickness_mm, 3)]
        if self.points and self.max_kp_m > self.min_kp_m + 1e-3:
            lo, hi = self.min_kp_m, self.max_kp_m
            intervals = sorted(
                (max(lo, s.start_kp_m), min(hi, s.end_kp_m))
                for s in self.wt_segments
                if s.end_kp_m > lo + 1e-6 and s.start_kp_m < hi - 1e-6
            )
            covered = 0.0
            if intervals:
                cur_a, cur_b = intervals[0]
                for a, b in intervals[1:]:
                    if a <= cur_b + 1e-2:
                        cur_b = max(cur_b, b)
                    else:
                        covered += max(cur_b - cur_a, 0.0)
                        cur_a, cur_b = a, b
                covered += max(cur_b - cur_a, 0.0)
            if covered < (hi - lo) - 1.0:
                wts.add(round(self.default_wall_thickness_mm, 3))
        return sorted(wts)

    @property
    def has_multiple_wall_thicknesses(self) -> bool:
        return len(self.distinct_wall_thicknesses) > 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "od_mm": self.od_mm,
            "default_wall_thickness_mm": self.default_wall_thickness_mm,
            "smys_mpa": self.smys_mpa,
            "material_grade": self.material_grade,
            "design_pressure_bar": self.design_pressure_bar,
            "default_location_class": self.default_location_class,
            "points": [p.to_dict() for p in self.points],
            "wt_segments": [s.to_dict() for s in self.wt_segments],
            "class_zones": [z.to_dict() for z in self.class_zones],
            "features": [f.to_dict() for f in self.features],
            "water_sources": [w.to_dict() for w in self.water_sources],
            "horizontal_curves": [c.to_dict() for c in self.horizontal_curves],
            "source_files": list(self.source_files),
            "warnings": list(self.warnings),
            "confidence": self.confidence,
            "min_kp_m": round(self.min_kp_m, 3),
            "max_kp_m": round(self.max_kp_m, 3),
            "distinct_wall_thicknesses": self.distinct_wall_thicknesses,
            "has_multiple_wall_thicknesses": self.has_multiple_wall_thicknesses,
        }


@dataclass(frozen=True)
class SectioningPolicy:
    max_length_m: float = MAX_TEST_SECTION_LENGTH_M
    max_volume_m3: float = MAX_TEST_SECTION_VOLUME_M3
    smys_limit_pct: float = 100.0
    pressure_margin_bar: float = 0.0
    water_temp_c: float = 15.0
    split_on_wt_change: bool = False
    split_on_class_change: bool = False
    split_at_stations: bool = True
    forbid_header_in_crossings: bool = True
    crossing_buffer_m: float = 25.0
    isolate_crossings_as_pretest: bool = False
    locked_split_kps: tuple[float, ...] = ()
    water_source_preference_weight: float = 1.0
    local_smys_check: bool = False
    penalize_steep_headers: bool = True

    def __post_init__(self) -> None:
        if self.max_length_m <= 0:
            raise ValueError("max_length_m must be > 0")
        if self.max_volume_m3 <= 0:
            raise ValueError("max_volume_m3 must be > 0")
        if not (0.0 < self.smys_limit_pct <= 100.0):
            raise ValueError("smys_limit_pct must be in (0, 100]")
        if self.pressure_margin_bar < 0:
            raise ValueError("pressure_margin_bar must be >= 0")
        if not (0.0 <= self.water_temp_c <= 40.0):
            raise ValueError("water_temp_c must be in [0, 40]")
        if self.crossing_buffer_m < 0:
            raise ValueError("crossing_buffer_m must be >= 0")
        if self.water_source_preference_weight < 0:
            raise ValueError("water_source_preference_weight must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["locked_split_kps"] = list(self.locked_split_kps)
        return d


@dataclass(frozen=True)
class WtBreakdownItem:
    start_kp_m: float
    end_kp_m: float
    length_m: float
    wall_thickness_mm: float
    od_mm: float
    smys_mpa: float
    material_grade: str
    volume_m3: float
    p_100_smys_bar: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProbeLocation:
    index: int
    kp_m: float
    kp_formatted: str
    distance_from_start_m: float
    role: str
    has_soil_probe: bool = True
    soil_probe_offset_cm: float = 30.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TestSectionResult:
    section_no: int
    label: str
    start_kp_m: float
    end_kp_m: float
    start_kp_formatted: str
    end_kp_formatted: str
    length_m: float
    volume_m3: float
    start_elevation_m: float
    end_elevation_m: float
    min_elevation_m: float
    min_elevation_kp_m: float
    max_elevation_m: float
    max_elevation_kp_m: float
    governing_class: int
    min_test_factor: float
    design_pressure_bar: float
    p_min_bar: float
    hydraulic_span_bar: float
    p_max_bar: float
    p_start_bar: float
    p_end_bar: float
    limiting_wt_mm: float
    limiting_od_mm: float
    limiting_smys_mpa: float
    limiting_p_100_smys_bar: float
    allowable_p_max_bar: float
    smys_utilization_pct: float
    within_length_limit: bool
    within_volume_limit: bool
    within_pressure_limit: bool
    feasible: bool
    section_name: str = ""
    session_id: str | None = None
    hoop_stress_min_mpa: float = 0.0
    hoop_stress_max_mpa: float = 0.0
    infeasible_reasons: tuple[str, ...] = ()
    wt_breakdown: tuple[WtBreakdownItem, ...] = ()
    probes: tuple[ProbeLocation, ...] = ()
    nearest_start_water_source: str | None = None
    nearest_end_water_source: str | None = None
    is_pretest_crossing: bool = False
    features_inside: tuple[str, ...] = ()
    header_rating_bar: float = 0.0
    vp_m3_per_bar: float = 0.0
    dp_dt_bar_per_c: float = 0.0
    yield_volume_02pct_m3: float = 0.0
    fill_direction: str = ""
    air_vent_kps: tuple[float, ...] = ()
    drain_kps: tuple[float, ...] = ()
    infeasibility_causes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_no": self.section_no,
            "section_name": self.section_name,
            "session_id": self.session_id,
            "label": self.label,
            "start_kp_m": self.start_kp_m,
            "end_kp_m": self.end_kp_m,
            "start_kp_formatted": self.start_kp_formatted,
            "end_kp_formatted": self.end_kp_formatted,
            "length_m": self.length_m,
            "volume_m3": self.volume_m3,
            "start_elevation_m": self.start_elevation_m,
            "end_elevation_m": self.end_elevation_m,
            "min_elevation_m": self.min_elevation_m,
            "min_elevation_kp_m": self.min_elevation_kp_m,
            "max_elevation_m": self.max_elevation_m,
            "max_elevation_kp_m": self.max_elevation_kp_m,
            "governing_class": self.governing_class,
            "min_test_factor": self.min_test_factor,
            "design_pressure_bar": self.design_pressure_bar,
            "p_min_bar": self.p_min_bar,
            "hydraulic_span_bar": self.hydraulic_span_bar,
            "p_max_bar": self.p_max_bar,
            "p_start_bar": self.p_start_bar,
            "p_end_bar": self.p_end_bar,
            "limiting_wt_mm": self.limiting_wt_mm,
            "limiting_od_mm": self.limiting_od_mm,
            "limiting_smys_mpa": self.limiting_smys_mpa,
            "limiting_p_100_smys_bar": self.limiting_p_100_smys_bar,
            "allowable_p_max_bar": self.allowable_p_max_bar,
            "smys_utilization_pct": self.smys_utilization_pct,
            "hoop_stress_min_mpa": self.hoop_stress_min_mpa,
            "hoop_stress_max_mpa": self.hoop_stress_max_mpa,
            "within_length_limit": self.within_length_limit,
            "within_volume_limit": self.within_volume_limit,
            "within_pressure_limit": self.within_pressure_limit,
            "feasible": self.feasible,
            "infeasible_reasons": list(self.infeasible_reasons),
            "wt_breakdown": [item.to_dict() for item in self.wt_breakdown],
            "probes": [p.to_dict() for p in self.probes],
            "nearest_start_water_source": self.nearest_start_water_source,
            "nearest_end_water_source": self.nearest_end_water_source,
            "is_pretest_crossing": self.is_pretest_crossing,
            "features_inside": list(self.features_inside),
            "header_rating_bar": self.header_rating_bar,
            "vp_m3_per_bar": self.vp_m3_per_bar,
            "dp_dt_bar_per_c": self.dp_dt_bar_per_c,
            "yield_volume_02pct_m3": self.yield_volume_02pct_m3,
            "fill_direction": self.fill_direction,
            "air_vent_kps": list(self.air_vent_kps),
            "drain_kps": list(self.drain_kps),
            "infeasibility_causes": list(self.infeasibility_causes),
        }


@dataclass(frozen=True)
class SectioningPlanResult:
    project_name: str
    total_length_m: float
    total_volume_m3: float
    section_count: int
    feasible_all: bool
    split_kps: tuple[float, ...]
    locked_split_kps: tuple[float, ...]
    sections: tuple[TestSectionResult, ...]
    policy: SectioningPolicy
    forbidden_intervals: tuple[tuple[float, float], ...] = ()
    warnings: tuple[str, ...] = ()
    net_water_demand_m3: float = 0.0
    cascade_reusable_m3: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "total_length_m": self.total_length_m,
            "total_volume_m3": self.total_volume_m3,
            "section_count": self.section_count,
            "feasible_all": self.feasible_all,
            "split_kps": list(self.split_kps),
            "locked_split_kps": list(self.locked_split_kps),
            "forbidden_intervals": [[a, b] for a, b in self.forbidden_intervals],
            "sections": [s.to_dict() for s in self.sections],
            "warnings": list(self.warnings),
            "policy": self.policy.to_dict(),
            "net_water_demand_m3": self.net_water_demand_m3,
            "cascade_reusable_m3": self.cascade_reusable_m3,
        }


@dataclass
class ExistingSectionInput:
    start_kp_m: float
    end_kp_m: float
    hs_m: float
    he_m: float
    hmax_m: float
    hmin_m: float
    section_no: int = 1
    name: str = ""
    session_id: str | None = None
    source_file: str = "manuel"
    hmax_kp_m: float | None = None
    hmin_kp_m: float | None = None
    location_class: int | None = None
    design_pressure_bar: float | None = None
    wt_segments: list[WallThicknessSegment] = field(default_factory=list)
    points: list[ElevationPoint] = field(default_factory=list)
    features: list[SpecialFeature] = field(default_factory=list)
    water_sources: list[WaterSourcePoint] = field(default_factory=list)
    confidence: float = 1.0
    warnings: list[str] = field(default_factory=list)
    manual_override: bool = False


@functools.lru_cache(maxsize=64)
def water_density_kg_per_m3(temp_c: float = 15.0) -> float:
    """Return water density at atmospheric pressure for the given temperature (NGTL 5007 / 5.6)."""
    try:
        return float(calculate_water_density(float(temp_c), 1.01325))
    except Exception:
        t = float(temp_c)
        return (
            999.83952
            + 16.945176 * t
            - 7.9870401e-3 * t * t
            - 46.170461e-6 * (t**3)
            + 105.56302e-9 * (t**4)
            - 280.54253e-12 * (t**5)
        ) / (1.0 + 16.879850e-3 * t)


def hydraulic_head_bar(delta_h_m: float, temp_c: float = 15.0) -> float:
    """Compute ΔP = ρ * Δh * g / 100000 (bar) per NGTL 5007 Section 5.6."""
    rho = water_density_kg_per_m3(temp_c)
    return rho * float(delta_h_m) * GRAVITY_M_PER_S2 / PRESSURE_CONVERSION_PASCAL_TO_BAR


@functools.lru_cache(maxsize=256)
def water_ab_coefficients(temp_c: float = 15.0, pressure_bar: float = 100.0) -> tuple[float, float]:
    """Return NGTL 5007 Section 5.5 / 13 / 15.2 water compressibility A (1e-6/bar) and net thermal diff B (1e-6/°C)."""
    t = float(temp_c)
    p = max(1.0, float(pressure_bar))
    try:
        from CoolProp.CoolProp import PropsSI

        t_k = 273.15 + t
        p_pa = p * PRESSURE_CONVERSION_PASCAL_TO_BAR
        kappa_t_pa = float(PropsSI("ISOTHERMAL_COMPRESSIBILITY", "T", t_k, "P", p_pa, "Water"))
        beta_k = float(PropsSI("ISOBARIC_EXPANSION_COEFFICIENT", "T", t_k, "P", p_pa, "Water"))
        a_coeff = max(20.0, kappa_t_pa * 1e11)
        b_coeff = (beta_k - 3.0 * 1.11e-5) * 1e6
        return (round(a_coeff, 4), round(b_coeff, 4))
    except Exception:
        a_coeff = max(35.0, 47.2 - 0.015 * p - 0.11 * (t - 15.0))
        alpha_w = 1.50e-4 + 1.05e-5 * (t - 15.0) + 1.4e-7 * p
        b_coeff = (alpha_w - 3.33e-5) * 1e6
        return (round(a_coeff, 4), round(b_coeff, 4))


def generate_ab_table(
    temp_min_c: int = 5,
    temp_max_c: int = 30,
    pressures_bar: tuple[int, ...] = (50, 75, 100, 125, 150),
) -> list[dict[str, float]]:
    """Generate NGTL 5007 Section 5.5 reference A & B coefficient grid across temperature and pressure."""
    rows: list[dict[str, float]] = []
    for t in range(int(temp_min_c), int(temp_max_c) + 1):
        for p in pressures_bar:
            a_val, b_val = water_ab_coefficients(float(t), float(p))
            rows.append(
                {
                    "temp_c": float(t),
                    "pressure_bar": float(p),
                    "a_1e6_per_bar": a_val,
                    "b_1e6_per_c": b_val,
                }
            )
    return rows


def smys_pressure_bar(od_mm: float, wt_mm: float, smys_mpa: float) -> float:
    """Barlow 100% SMYS internal pressure in bar: (2 * SMYS[MPa] * t / D) * 10."""
    return (2.0 * float(smys_mpa) * float(wt_mm) / float(od_mm)) * 10.0


def hoop_stress_mpa(pressure_bar: float, od_mm: float, wt_mm: float) -> float:
    """Barlow hoop stress in MPa: (P[bar] * D[mm]) / (2 * t[mm] * 10)."""
    return (float(pressure_bar) * float(od_mm)) / (2.0 * max(float(wt_mm), 1e-6) * 10.0)


def pipe_internal_volume_m3(od_mm: float, wt_mm: float, length_m: float) -> float:
    """Compute geometric internal volume in m³."""
    id_m = max((float(od_mm) - 2.0 * float(wt_mm)) / 1000.0, 0.0)
    return (math.pi / 4.0) * (id_m**2) * max(float(length_m), 0.0)


def interpolate_elevation(points: list[ElevationPoint], kp_m: float) -> float:
    """Linearly interpolate effective pipe/ground elevation at kp_m."""
    if not points:
        return 0.0
    if kp_m <= points[0].kp_m:
        return points[0].effective_elevation_m()
    if kp_m >= points[-1].kp_m:
        return points[-1].effective_elevation_m()

    lo, hi = 0, len(points) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if points[mid].kp_m <= kp_m:
            lo = mid
        else:
            hi = mid

    p0, p1 = points[lo], points[hi]
    span = p1.kp_m - p0.kp_m
    if span <= 1e-9:
        return p0.effective_elevation_m()
    frac = (kp_m - p0.kp_m) / span
    e0 = p0.effective_elevation_m()
    e1 = p1.effective_elevation_m()
    return e0 + frac * (e1 - e0)


def slice_elevation_points(
    points: list[ElevationPoint], start_kp_m: float, end_kp_m: float
) -> list[tuple[float, float]]:
    """Return sorted (kp_m, elevation_m) pairs within [start_kp_m, end_kp_m] including boundaries."""
    if not points:
        return [(start_kp_m, 0.0), (end_kp_m, 0.0)]

    start_elev = interpolate_elevation(points, start_kp_m)
    end_elev = interpolate_elevation(points, end_kp_m)
    sliced: list[tuple[float, float]] = [(start_kp_m, start_elev)]
    for pt in points:
        if start_kp_m + 1e-6 < pt.kp_m < end_kp_m - 1e-6:
            sliced.append((pt.kp_m, pt.effective_elevation_m()))
    sliced.append((end_kp_m, end_elev))
    return sliced


def compute_probes(start_kp_m: float, end_kp_m: float) -> list[ProbeLocation]:
    """Place temperature probes per NGTL 5007 Section 10.4.3."""
    length_m = end_kp_m - start_kp_m
    if length_m <= 0:
        return []
    if length_m <= 2.0 * PROBE_END_OFFSET_M + 1.0:
        mid = 0.5 * (start_kp_m + end_kp_m)
        return [
            ProbeLocation(
                index=1,
                kp_m=round(mid, 2),
                kp_formatted=format_kp(mid),
                distance_from_start_m=round(mid - start_kp_m, 2),
                role="intermediate",
            )
        ]

    first_kp = start_kp_m + PROBE_END_OFFSET_M
    last_kp = end_kp_m - PROBE_END_OFFSET_M
    inner_span = last_kp - first_kp
    intervals = max(1, math.ceil(inner_span / MAX_PROBE_SPACING_M))
    step = inner_span / intervals

    probes: list[ProbeLocation] = []
    for i in range(intervals + 1):
        kp = first_kp + i * step
        if i == 0:
            role = "start_offset"
        elif i == intervals:
            role = "end_offset"
            kp = last_kp
        else:
            role = "intermediate"
        probes.append(
            ProbeLocation(
                index=i + 1,
                kp_m=round(kp, 2),
                kp_formatted=format_kp(kp),
                distance_from_start_m=round(kp - start_kp_m, 2),
                role=role,
            )
        )
    return probes


def _build_wt_item(
    start_kp_m: float,
    end_kp_m: float,
    length_m: float,
    wt_mm: float,
    od_mm: float,
    smys_mpa: float,
    material_grade: str,
) -> WtBreakdownItem:
    vol = pipe_internal_volume_m3(od_mm, wt_mm, length_m)
    p100 = smys_pressure_bar(od_mm, wt_mm, smys_mpa)
    return WtBreakdownItem(
        start_kp_m=round(start_kp_m, 3),
        end_kp_m=round(end_kp_m, 3),
        length_m=round(length_m, 2),
        wall_thickness_mm=round(wt_mm, 3),
        od_mm=round(od_mm, 2),
        smys_mpa=round(smys_mpa, 2),
        material_grade=material_grade,
        volume_m3=round(vol, 3),
        p_100_smys_bar=round(p100, 3),
    )


def _resolve_wt_breakdown(
    profile: PipelineProfile, start_kp_m: float, end_kp_m: float
) -> list[WtBreakdownItem]:
    if end_kp_m - start_kp_m <= 1e-6:
        return []

    overlapping = [
        seg
        for seg in profile.wt_segments
        if seg.end_kp_m > start_kp_m + 1e-6 and seg.start_kp_m < end_kp_m - 1e-6
    ]
    if not overlapping:
        return [
            _build_wt_item(
                start_kp_m,
                end_kp_m,
                end_kp_m - start_kp_m,
                profile.default_wall_thickness_mm,
                profile.od_mm,
                profile.smys_mpa,
                profile.material_grade,
            )
        ]

    breaks: set[float] = {start_kp_m, end_kp_m}
    for seg in overlapping:
        breaks.add(max(start_kp_m, seg.start_kp_m))
        breaks.add(min(end_kp_m, seg.end_kp_m))
    pts = sorted(breaks)

    raw_spans: list[tuple[float, float, float, float, float, str]] = []
    for a, b in zip(pts, pts[1:]):
        if b - a <= 1e-3:
            continue
        mid = 0.5 * (a + b)
        covering = [s for s in overlapping if s.start_kp_m <= mid <= s.end_kp_m]
        if covering:
            chosen = min(
                covering,
                key=lambda s: smys_pressure_bar(
                    s.od_mm or profile.od_mm,
                    s.wall_thickness_mm,
                    s.smys_mpa or profile.smys_mpa,
                ),
            )
            spec = (
                chosen.wall_thickness_mm,
                chosen.od_mm or profile.od_mm,
                chosen.smys_mpa or profile.smys_mpa,
                chosen.material_grade or profile.material_grade,
            )
        else:
            spec = (
                profile.default_wall_thickness_mm,
                profile.od_mm,
                profile.smys_mpa,
                profile.material_grade,
            )

        if raw_spans and raw_spans[-1][2:] == spec and abs(raw_spans[-1][1] - a) <= 1e-3:
            pa, _, wt, od, smys, grade = raw_spans[-1]
            raw_spans[-1] = (pa, b, wt, od, smys, grade)
        else:
            raw_spans.append((a, b, *spec))

    return [
        _build_wt_item(a, b, b - a, wt, od, smys, grade) for a, b, wt, od, smys, grade in raw_spans
    ]


def _governing_location_class(profile: PipelineProfile, start_kp_m: float, end_kp_m: float) -> int:
    overlapping: list[tuple[float, float, int]] = []
    for zone in profile.class_zones:
        if zone.end_kp_m > start_kp_m + 1e-6 and zone.start_kp_m < end_kp_m - 1e-6:
            overlapping.append(
                (
                    max(start_kp_m, zone.start_kp_m),
                    min(end_kp_m, zone.end_kp_m),
                    zone.location_class,
                )
            )
    if not overlapping:
        return profile.default_location_class

    max_explicit = max(z[2] for z in overlapping)
    intervals = sorted((a, b) for a, b, _ in overlapping)
    merged_cov = 0.0
    cur_a, cur_b = intervals[0]
    for a, b in intervals[1:]:
        if a <= cur_b + 1e-3:
            cur_b = max(cur_b, b)
        else:
            merged_cov += cur_b - cur_a
            cur_a, cur_b = a, b
    merged_cov += cur_b - cur_a

    if merged_cov < (end_kp_m - start_kp_m) - 1e-2:
        return max(max_explicit, profile.default_location_class)
    return max_explicit


def _find_internal_extrema(
    sliced: list[tuple[float, float]], prominence_m: float = 2.0
) -> tuple[list[float], list[float]]:
    """Detect intermediate local peaks (air vent candidates) and valleys (drain candidates)."""
    if len(sliced) < 3:
        return ([], [])
    peaks: list[float] = []
    valleys: list[float] = []
    for idx in range(1, len(sliced) - 1):
        kp, el = sliced[idx]
        left_min = min(e for _, e in sliced[max(0, idx - 5) : idx])
        right_min = min(e for _, e in sliced[idx + 1 : min(len(sliced), idx + 6)])
        left_max = max(e for _, e in sliced[max(0, idx - 5) : idx])
        right_max = max(e for _, e in sliced[idx + 1 : min(len(sliced), idx + 6)])
        if el > sliced[idx - 1][1] and el >= sliced[idx + 1][1]:
            if el - max(left_min, right_min) >= prominence_m:
                peaks.append(round(kp, 2))
        elif el < sliced[idx - 1][1] and el <= sliced[idx + 1][1]:
            if min(left_max, right_max) - el >= prominence_m:
                valleys.append(round(kp, 2))
    return (peaks, valleys)


def _nearest_water_source_name(profile: PipelineProfile, kp_m: float) -> str | None:
    if not profile.water_sources:
        return None
    best = min(profile.water_sources, key=lambda ws: abs(ws.kp_m - kp_m))
    dist = abs(best.kp_m - kp_m)
    return f"{best.name} ({dist:.0f} m)"


def evaluate_section(
    profile: PipelineProfile,
    start_kp_m: float,
    end_kp_m: float,
    policy: SectioningPolicy,
    section_no: int = 1,
) -> TestSectionResult:
    """Evaluate a candidate or existing test section against NGTL 5007 & policy."""
    sorted_pts = sorted(profile.points, key=lambda p: p.kp_m)
    sliced = slice_elevation_points(sorted_pts, start_kp_m, end_kp_m)
    length_m = max(end_kp_m - start_kp_m, 0.0)

    start_elev = sliced[0][1]
    end_elev = sliced[-1][1]
    min_kp, min_elev = min(sliced, key=lambda pair: pair[1])
    max_kp, max_elev = max(sliced, key=lambda pair: pair[1])

    wt_breakdown = _resolve_wt_breakdown(profile, start_kp_m, end_kp_m)
    if not wt_breakdown:
        wt_breakdown = [
            _build_wt_item(
                start_kp_m,
                end_kp_m,
                0.0,
                profile.default_wall_thickness_mm,
                profile.od_mm,
                profile.smys_mpa,
                profile.material_grade,
            )
        ]
    total_volume_m3 = sum(item.volume_m3 for item in wt_breakdown)

    governing_class = _governing_location_class(profile, start_kp_m, end_kp_m)
    min_factor = CLASS_3_4_MIN_FACTOR if governing_class >= 3 else CLASS_1_2_MIN_FACTOR

    p_min_bar = profile.design_pressure_bar * min_factor
    hydraulic_span_bar = hydraulic_head_bar(max_elev - min_elev, policy.water_temp_c)
    p_max_bar = p_min_bar + hydraulic_span_bar
    p_start_bar = p_min_bar + hydraulic_head_bar(max_elev - start_elev, policy.water_temp_c)
    p_end_bar = p_min_bar + hydraulic_head_bar(max_elev - end_elev, policy.water_temp_c)

    limiting_seg = min(wt_breakdown, key=lambda item: item.p_100_smys_bar)
    limiting_p_100 = limiting_seg.p_100_smys_bar
    smys_factor = policy.smys_limit_pct / 100.0
    allowable_p_max_bar = max(
        limiting_p_100 * smys_factor - policy.pressure_margin_bar,
        0.0,
    )
    smys_utilization_pct = (p_max_bar / limiting_p_100 * 100.0) if limiting_p_100 > 0 else 999.0

    local_exceeded = False
    worst_local_p = p_max_bar
    worst_local_elev = min_elev
    if policy.local_smys_check and wt_breakdown:
        max_local_util = 0.0
        worst_local_seg = limiting_seg
        worst_local_allow = allowable_p_max_bar
        check_samples: list[tuple[float, float]] = list(sliced)
        for seg in wt_breakdown:
            for k_b in (seg.start_kp_m, seg.end_kp_m):
                check_samples.append((k_b, interpolate_elevation(sorted_pts, k_b)))
        for s_kp, s_el in check_samples:
            p_loc = p_min_bar + hydraulic_head_bar(max_elev - s_el, policy.water_temp_c)
            covering_segs = [
                seg for seg in wt_breakdown if seg.start_kp_m - 1e-2 <= s_kp <= seg.end_kp_m + 1e-2
            ]
            seg_here = (
                min(covering_segs, key=lambda seg: seg.p_100_smys_bar)
                if covering_segs
                else limiting_seg
            )
            seg_allow = max(seg_here.p_100_smys_bar * smys_factor - policy.pressure_margin_bar, 0.0)
            util = (
                (p_loc / seg_here.p_100_smys_bar * 100.0) if seg_here.p_100_smys_bar > 0 else 999.0
            )
            if util > max_local_util:
                max_local_util = util
                worst_local_seg = seg_here
                worst_local_allow = seg_allow
                worst_local_p = p_loc
                worst_local_elev = s_el
            if p_loc > seg_allow + 1e-6:
                local_exceeded = True
        limiting_seg = worst_local_seg
        limiting_p_100 = worst_local_seg.p_100_smys_bar
        allowable_p_max_bar = worst_local_allow
        smys_utilization_pct = max_local_util

    within_length = length_m <= policy.max_length_m + 1e-6
    within_volume = total_volume_m3 <= policy.max_volume_m3 + 1e-6
    within_pressure = (
        (not local_exceeded)
        if policy.local_smys_check
        else (p_max_bar <= allowable_p_max_bar + 1e-6)
    )

    reasons: list[str] = []
    if not within_length:
        reasons.append(
            f"Uzunluk ({length_m:.0f} m) maksimum limiti ({policy.max_length_m:.0f} m) aşıyor."
        )
    if not within_volume:
        reasons.append(
            f"Hacim ({total_volume_m3:.1f} m³) maksimum limiti ({policy.max_volume_m3:.1f} m³) aşıyor."
        )
    if not within_pressure:
        report_p = worst_local_p if policy.local_smys_check else p_max_bar
        report_elev = worst_local_elev if policy.local_smys_check else min_elev
        reasons.append(
            f"Pmax ({report_p:.2f} bar), izin verilen %{policy.smys_limit_pct:.1f} SMYS - "
            f"{policy.pressure_margin_bar:.1f} bar marj limitini ({allowable_p_max_bar:.2f} bar) aşıyor "
            f"(en ince/kritik et kalınlığı {limiting_seg.wall_thickness_mm:.2f} mm, kot {report_elev:.2f} m)."
        )

    header_rating_bar = round(1.33 * p_max_bar, 2)
    p_avg = 0.5 * (p_min_bar + p_max_bar)
    a_coeff, b_coeff = water_ab_coefficients(policy.water_temp_c, p_avg)
    welded_k = 1.02
    total_vp = 0.0
    weighted_pipe_term = 0.0
    for item in wt_breakdown:
        r_i = max((item.od_mm - 2.0 * item.wall_thickness_mm) * 0.5, 1.0)
        pipe_term = 0.884 * r_i / max(item.wall_thickness_mm, 0.1)
        total_vp += ((pipe_term + a_coeff) * 1e-6) * item.volume_m3 * welded_k
        weighted_pipe_term += pipe_term * item.volume_m3
    avg_pipe_term = (weighted_pipe_term / total_volume_m3) if total_volume_m3 > 1e-9 else 0.0
    dp_dt_bar_per_c = b_coeff / max(avg_pipe_term + a_coeff, 1e-6)
    yield_vol_02 = round(0.002 * total_volume_m3, 3)

    if end_elev >= start_elev + 1.0:
        fill_direction = "Başlangıç → Bitiş (Yokuş Yukarı)"
    elif start_elev >= end_elev + 1.0:
        fill_direction = "Bitiş → Başlangıç (Yokuş Yukarı)"
    else:
        fill_direction = "Başlangıç → Bitiş (Yatay)"
    air_vents, drains = _find_internal_extrema(sliced, prominence_m=2.0)

    causes = list(reasons)
    if (
        not within_pressure
        and not policy.split_on_wt_change
        and len({round(i.wall_thickness_mm, 2) for i in wt_breakdown}) > 1
    ):
        causes.append(
            "Çoklu et kalınlığı nedeniyle vadi basıncı ince et kalınlığına göre sınırlandı; "
            "'Et Kalınlığı Değişiminde Böl' veya 'Yerel SMYS' denenebilir."
        )

    features_inside: list[str] = []
    is_pretest = False
    feat_tol = max(5.0, policy.crossing_buffer_m + 5.0)
    pretest_spans: list[tuple[float, float]] = []
    for feat in profile.features:
        if feat.kp_end_m > start_kp_m + 1e-3 and feat.kp_start_m < end_kp_m - 1e-3:
            features_inside.append(f"{feat.name} ({format_kp(feat.kp_start_m)})")
            if (
                policy.isolate_crossings_as_pretest or feat.isolate_pretest
            ) and feat.feature_type not in {"pig_station", "valve_station"}:
                pretest_spans.append((feat.kp_start_m - feat_tol, feat.kp_end_m + feat_tol))
    if pretest_spans:
        pretest_spans.sort()
        merged_pretest: list[tuple[float, float]] = [pretest_spans[0]]
        for p_lo, p_hi in pretest_spans[1:]:
            prev_lo, prev_hi = merged_pretest[-1]
            if p_lo <= prev_hi + 1e-3:
                merged_pretest[-1] = (prev_lo, max(prev_hi, p_hi))
            else:
                merged_pretest.append((p_lo, p_hi))
        is_pretest = any(
            lo <= start_kp_m + 1e-3 and end_kp_m <= hi + 1e-3 for lo, hi in merged_pretest
        )

    label = f"Bölüm {section_no}" + (" (Ön Test)" if is_pretest else "")
    probes = compute_probes(start_kp_m, end_kp_m)
    sigma_min = hoop_stress_mpa(p_min_bar, limiting_seg.od_mm, limiting_seg.wall_thickness_mm)
    sigma_max = hoop_stress_mpa(p_max_bar, limiting_seg.od_mm, limiting_seg.wall_thickness_mm)

    return TestSectionResult(
        section_no=section_no,
        label=label,
        start_kp_m=round(start_kp_m, 2),
        end_kp_m=round(end_kp_m, 2),
        start_kp_formatted=format_kp(start_kp_m),
        end_kp_formatted=format_kp(end_kp_m),
        length_m=round(length_m, 2),
        volume_m3=round(total_volume_m3, 3),
        start_elevation_m=round(start_elev, 3),
        end_elevation_m=round(end_elev, 3),
        min_elevation_m=round(min_elev, 3),
        min_elevation_kp_m=round(min_kp, 2),
        max_elevation_m=round(max_elev, 3),
        max_elevation_kp_m=round(max_kp, 2),
        governing_class=governing_class,
        min_test_factor=min_factor,
        design_pressure_bar=round(profile.design_pressure_bar, 2),
        p_min_bar=round(p_min_bar, 3),
        hydraulic_span_bar=round(hydraulic_span_bar, 3),
        p_max_bar=round(p_max_bar, 3),
        p_start_bar=round(p_start_bar, 3),
        p_end_bar=round(p_end_bar, 3),
        limiting_wt_mm=limiting_seg.wall_thickness_mm,
        limiting_od_mm=limiting_seg.od_mm,
        limiting_smys_mpa=limiting_seg.smys_mpa,
        limiting_p_100_smys_bar=round(limiting_p_100, 3),
        allowable_p_max_bar=round(allowable_p_max_bar, 3),
        smys_utilization_pct=round(smys_utilization_pct, 2),
        hoop_stress_min_mpa=round(sigma_min, 2),
        hoop_stress_max_mpa=round(sigma_max, 2),
        within_length_limit=within_length,
        within_volume_limit=within_volume,
        within_pressure_limit=within_pressure,
        feasible=within_length and within_volume and within_pressure,
        infeasible_reasons=tuple(reasons),
        wt_breakdown=tuple(wt_breakdown),
        probes=tuple(probes),
        nearest_start_water_source=_nearest_water_source_name(profile, start_kp_m),
        nearest_end_water_source=_nearest_water_source_name(profile, end_kp_m),
        is_pretest_crossing=is_pretest,
        features_inside=tuple(features_inside),
        header_rating_bar=header_rating_bar,
        vp_m3_per_bar=round(total_vp, 4),
        dp_dt_bar_per_c=round(dp_dt_bar_per_c, 3),
        yield_volume_02pct_m3=yield_vol_02,
        fill_direction=fill_direction,
        air_vent_kps=tuple(air_vents),
        drain_kps=tuple(drains),
        infeasibility_causes=tuple(causes),
    )


def synthesize_existing_section_points(sec: ExistingSectionInput) -> list[ElevationPoint]:
    """Build authoritative profile points when manual override is active or curve points are absent."""
    s_kp = float(sec.start_kp_m)
    e_kp = float(sec.end_kp_m)
    span = e_kp - s_kp

    if sec.points and len(sec.points) >= 2 and not sec.manual_override:
        sorted_pts = sorted(sec.points, key=lambda p: p.kp_m)
        if (
            sorted_pts[0].kp_m <= s_kp + 1.0
            and sorted_pts[-1].kp_m >= e_kp - 1.0
            and abs(sorted_pts[0].effective_elevation_m() - sec.hs_m) <= 0.15
            and abs(sorted_pts[-1].effective_elevation_m() - sec.he_m) <= 0.15
            and abs(max(p.effective_elevation_m() for p in sorted_pts) - sec.hmax_m) <= 0.15
            and abs(min(p.effective_elevation_m() for p in sorted_pts) - sec.hmin_m) <= 0.15
        ):
            return sorted_pts

    raw_pts: list[tuple[float, float]] = [(s_kp, float(sec.hs_m)), (e_kp, float(sec.he_m))]
    if sec.hmax_m > max(sec.hs_m, sec.he_m) + 0.01:
        cand_hmax_kp = sec.hmax_kp_m if sec.hmax_kp_m is not None else (s_kp + 0.35 * span)
        kp_max = min(
            e_kp - min(0.5, span * 0.1), max(s_kp + min(0.5, span * 0.1), float(cand_hmax_kp))
        )
        raw_pts.append((kp_max, float(sec.hmax_m)))
    if sec.hmin_m < min(sec.hs_m, sec.he_m) - 0.01:
        cand_hmin_kp = sec.hmin_kp_m if sec.hmin_kp_m is not None else (s_kp + 0.65 * span)
        kp_min = min(
            e_kp - min(0.5, span * 0.1), max(s_kp + min(0.5, span * 0.1), float(cand_hmin_kp))
        )
        if any(abs(kp_min - k) <= 0.25 for k, _ in raw_pts):
            for frac in (0.65, 0.35, 0.5, 0.25, 0.75):
                alt_kp = s_kp + frac * span
                if all(abs(alt_kp - k) > 0.25 for k, _ in raw_pts):
                    kp_min = alt_kp
                    break
            else:
                kp_min = min(e_kp - 0.1, kp_min + 0.3)
        raw_pts.append((kp_min, float(sec.hmin_m)))

    dedup: list[ElevationPoint] = []
    for k, z in sorted(raw_pts, key=lambda pair: pair[0]):
        if dedup and abs(k - dedup[-1].kp_m) <= 0.05:
            continue
        dedup.append(
            ElevationPoint(
                kp_m=round(k, 3),
                ground_elev_m=round(z, 3),
                source_file=sec.source_file or "manuel",
                confidence=round(sec.confidence, 3),
            )
        )
    return dedup


def evaluate_existing_sections(
    pipe_spec: dict[str, Any],
    sections_in: list[ExistingSectionInput],
    policy: SectioningPolicy | None = None,
) -> tuple[PipelineProfile, SectioningPlanResult]:
    """Evaluate pre-defined or project test sections through the NGTL 5007 engine."""
    if not sections_in:
        raise ValueError("Kontrol için en az bir test bölümü girilmelidir.")
    if policy is None:
        policy = SectioningPolicy()

    project_name = str(pipe_spec.get("project_name") or "Mevcut Bölüm Kontrolü")
    od_mm = float(pipe_spec.get("od_mm") or 406.4)
    default_wt_mm = float(pipe_spec.get("default_wall_thickness_mm") or 6.4)
    smys_mpa = float(pipe_spec.get("smys_mpa") or 415.0)
    material_grade = str(pipe_spec.get("material_grade") or "API 5L X60")
    design_p = float(pipe_spec.get("design_pressure_bar") or 75.0)
    default_cls = int(pipe_spec.get("default_location_class") or 1)

    ordered = sorted(sections_in, key=lambda s: (s.start_kp_m, s.section_no))
    evaluated_sections: list[TestSectionResult] = []
    all_points: list[ElevationPoint] = []
    all_wt_segs: list[WallThicknessSegment] = []
    all_cls_zones: list[LocationClassZone] = []
    all_features: list[SpecialFeature] = []
    all_waters: list[WaterSourcePoint] = []
    warnings: list[str] = []
    boundary_kps: list[float] = []

    for idx, sec in enumerate(ordered):
        sec_label = (sec.name or "").strip() or f"Bölüm {idx + 1}"
        if sec.end_kp_m <= sec.start_kp_m:
            raise ValueError(
                f"{sec_label}: Bitiş KP ({format_kp(sec.end_kp_m)}), başlangıç KP ({format_kp(sec.start_kp_m)}) değerinden büyük olmalıdır."
            )
        if sec.hmin_m > min(sec.hs_m, sec.he_m) + 0.05:
            raise ValueError(
                f"{sec_label}: Hmin ({sec.hmin_m:.2f} m), Hs ({sec.hs_m:.2f} m) ve He ({sec.he_m:.2f} m) değerlerinden büyük olamaz."
            )
        if sec.hmax_m < max(sec.hs_m, sec.he_m) - 0.05:
            raise ValueError(
                f"{sec_label}: Hmax ({sec.hmax_m:.2f} m), Hs ({sec.hs_m:.2f} m) ve He ({sec.he_m:.2f} m) değerlerinden küçük olamaz."
            )

        sec_points = synthesize_existing_section_points(sec)
        sec_wt = list(sec.wt_segments)
        if not sec_wt:
            sec_wt = [
                WallThicknessSegment(
                    start_kp_m=round(sec.start_kp_m, 3),
                    end_kp_m=round(sec.end_kp_m, 3),
                    wall_thickness_mm=default_wt_mm,
                    od_mm=od_mm,
                    smys_mpa=smys_mpa,
                    material_grade=material_grade,
                    confidence=sec.confidence,
                )
            ]
        sec_cls = (
            [
                LocationClassZone(
                    start_kp_m=round(sec.start_kp_m, 3),
                    end_kp_m=round(sec.end_kp_m, 3),
                    location_class=sec.location_class,
                    confidence=1.0,
                )
            ]
            if sec.location_class is not None
            else []
        )

        sec_design_p = float(sec.design_pressure_bar) if sec.design_pressure_bar else design_p
        sub_profile = PipelineProfile(
            project_name=project_name,
            od_mm=od_mm,
            default_wall_thickness_mm=default_wt_mm,
            smys_mpa=smys_mpa,
            material_grade=material_grade,
            design_pressure_bar=sec_design_p,
            default_location_class=sec.location_class or default_cls,
            points=sec_points,
            wt_segments=sec_wt,
            class_zones=sec_cls,
            features=list(sec.features),
            water_sources=list(sec.water_sources),
            warnings=list(sec.warnings),
        )
        res = evaluate_section(
            sub_profile, sec.start_kp_m, sec.end_kp_m, policy, section_no=idx + 1
        )
        res = replace(
            res,
            section_name=(sec.name or "").strip(),
            session_id=sec.session_id,
        )
        evaluated_sections.append(res)

        all_points.extend(sec_points)
        all_wt_segs.extend(sec_wt)
        all_cls_zones.extend(sec_cls)
        all_features.extend(sec.features)
        all_waters.extend(sec.water_sources)
        warnings.extend(sec.warnings)
        if idx == 0:
            boundary_kps.append(round(sec.start_kp_m, 3))
        elif abs(sec.start_kp_m - ordered[idx - 1].end_kp_m) > 50.0:
            boundary_kps.append(round(sec.start_kp_m, 3))
        boundary_kps.append(round(sec.end_kp_m, 3))

    all_points.sort(key=lambda p: (p.kp_m, -p.confidence))
    dedup_points: list[ElevationPoint] = []
    for p in all_points:
        if dedup_points and abs(p.kp_m - dedup_points[-1].kp_m) <= 0.1:
            continue
        dedup_points.append(p)

    merged_wt: list[WallThicknessSegment] = []
    for seg in sorted(all_wt_segs, key=lambda s: (s.start_kp_m, s.end_kp_m)):
        s_kp = seg.start_kp_m
        if merged_wt and s_kp < merged_wt[-1].end_kp_m - 1e-3:
            s_kp = merged_wt[-1].end_kp_m
        if seg.end_kp_m <= s_kp + 1e-3:
            continue
        merged_wt.append(replace(seg, start_kp_m=round(s_kp, 3)))

    merged_profile = PipelineProfile(
        project_name=project_name,
        od_mm=od_mm,
        default_wall_thickness_mm=merged_wt[0].wall_thickness_mm if merged_wt else default_wt_mm,
        smys_mpa=smys_mpa,
        material_grade=material_grade,
        design_pressure_bar=design_p,
        default_location_class=default_cls,
        points=dedup_points,
        wt_segments=merged_wt,
        class_zones=all_cls_zones,
        features=all_features,
        water_sources=all_waters,
        warnings=list(dict.fromkeys(warnings)),
    )

    total_len = sum(s.length_m for s in evaluated_sections)
    total_vol = sum(s.volume_m3 for s in evaluated_sections)
    feasible_all = all(s.feasible for s in evaluated_sections) and len(evaluated_sections) > 0
    cascade_reusable = 0.0
    for k in range(len(evaluated_sections) - 1):
        if abs(evaluated_sections[k + 1].start_kp_m - evaluated_sections[k].end_kp_m) <= 50.0:
            cascade_reusable += (
                min(evaluated_sections[k].volume_m3, evaluated_sections[k + 1].volume_m3) * 0.8
            )
    cascade_reusable = round(cascade_reusable, 2)
    peak_sec_vol = max((s.volume_m3 for s in evaluated_sections), default=0.0)
    net_water_demand = round(max(total_vol - cascade_reusable, peak_sec_vol), 2)

    plan = SectioningPlanResult(
        project_name=project_name,
        total_length_m=round(total_len, 2),
        total_volume_m3=round(total_vol, 3),
        section_count=len(evaluated_sections),
        feasible_all=feasible_all,
        split_kps=tuple(boundary_kps),
        locked_split_kps=(),
        forbidden_intervals=(),
        sections=tuple(evaluated_sections),
        warnings=tuple(dict.fromkeys(warnings)),
        policy=policy,
        net_water_demand_m3=net_water_demand,
        cascade_reusable_m3=cascade_reusable,
    )
    return merged_profile, plan
