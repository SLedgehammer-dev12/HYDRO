"""Backend service for project-wide hydraulic control audit, master alignment editing, and DP sectioning."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session as OrmSession

from hidrostatik_test.domain.hydraulic_audit import (
    ElevationPoint,
    ExistingSectionInput,
    HorizontalCurve,
    LocationClassZone,
    PipelineProfile,
    SectioningPlanResult,
    SectioningPolicy,
    SpecialFeature,
    WallThicknessSegment,
    WaterSourcePoint,
    evaluate_existing_sections,
    format_kp,
)
from hidrostatik_test.domain.section_optimizer import (
    evaluate_custom_splits,
    optimize_sections,
)
from hidrostatik_test.services.profile_parsers import parse_kp_value

from ..core.timeutil import as_float
from ..models import HydroSession, Project
from . import audit as audit_service
from . import plan_profile as plan_profile_service

REQUIRED_PIPE_META_FIELDS = (
    "outside_diameter_mm",
    "wall_thickness_mm",
    "smys_mpa",
    "design_pressure_bar",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def compute_missing_pipe_meta(pipe_meta: dict[str, Any] | None) -> list[str]:
    meta = pipe_meta or {}
    missing: list[str] = []
    for key in REQUIRED_PIPE_META_FIELDS:
        val = as_float(meta.get(key))
        if val is None or val <= 0:
            missing.append(key)
    return missing


def _policy_from_dict(raw: dict[str, Any] | None) -> SectioningPolicy:
    d = raw or {}
    locked_raw = d.get("locked_split_kps") or []
    locked = tuple(float(x) for x in locked_raw if as_float(x) is not None)
    wt_temp = as_float(d.get("water_temp_c"))
    cross_buf = as_float(d.get("crossing_buffer_m"))
    ws_weight = as_float(d.get("water_source_preference_weight"))
    return SectioningPolicy(
        max_length_m=float(d.get("max_length_m") or 20000.0),
        max_volume_m3=float(d.get("max_volume_m3") or 12500.0),
        smys_limit_pct=float(d.get("smys_limit_pct") or 100.0),
        pressure_margin_bar=float(d.get("pressure_margin_bar") or 0.0),
        water_temp_c=wt_temp if wt_temp is not None else 15.0,
        split_on_wt_change=bool(d.get("split_on_wt_change", False)),
        split_on_class_change=bool(d.get("split_on_class_change", False)),
        split_at_stations=bool(d.get("split_at_stations", True)),
        forbid_header_in_crossings=bool(d.get("forbid_header_in_crossings", True)),
        crossing_buffer_m=cross_buf if cross_buf is not None else 25.0,
        isolate_crossings_as_pretest=bool(d.get("isolate_crossings_as_pretest", False)),
        locked_split_kps=locked,
        water_source_preference_weight=ws_weight if ws_weight is not None else 1.0,
        local_smys_check=bool(d.get("local_smys_check", False)),
        penalize_steep_headers=bool(d.get("penalize_steep_headers", True)),
    )


def _extract_location_class(raw: Any, default: int = 1) -> int:
    if isinstance(raw, int) and 1 <= raw <= 4:
        return raw
    if isinstance(raw, str):
        for n in (4, 3, 2, 1):
            if str(n) in raw:
                return n
    return default


def _build_profile_from_master_alignment(
    project: Project,
    alignment: dict[str, Any],
    pipe_override: dict[str, Any] | None = None,
) -> tuple[PipelineProfile | None, list[str]]:
    """Build PipelineProfile from master_alignment dict + optional manual pipe override."""
    pm = dict(alignment.get("pipe_meta") or {})
    if pipe_override:
        for k, v in pipe_override.items():
            if v is not None and v != "":
                pm[k] = v

    od_mm = as_float(pm.get("outside_diameter_mm") or pm.get("od_mm"))
    wt_mm = as_float(pm.get("wall_thickness_mm") or pm.get("default_wall_thickness_mm"))
    smys_mpa = as_float(pm.get("smys_mpa"))
    design_p = as_float(pm.get("design_pressure_bar"))
    grade = str(pm.get("material_grade") or "")
    default_cls = _extract_location_class(
        pm.get("default_location_class") or pm.get("location_class"), 1
    )

    missing: list[str] = []
    if not od_mm or od_mm <= 0:
        missing.append("outside_diameter_mm")
    if not wt_mm or wt_mm <= 0:
        missing.append("wall_thickness_mm")
    if not smys_mpa or smys_mpa <= 0:
        missing.append("smys_mpa")
    if not design_p or design_p <= 0:
        missing.append("design_pressure_bar")

    raw_pts = alignment.get("profile_points") or alignment.get("points") or []
    pts: list[ElevationPoint] = []
    for p in raw_pts:
        kp = as_float(p.get("kp_m") if "kp_m" in p else p.get("station_m"))
        p_el = as_float(p.get("pipe_elev_m"))
        g_el = as_float(p.get("ground_elev_m"))
        raw_el = as_float(p.get("elevation_m"))
        el = p_el if p_el is not None else (raw_el if raw_el is not None else g_el)
        if kp is None or el is None:
            continue
        pts.append(
            ElevationPoint(
                kp_m=kp,
                ground_elev_m=g_el if g_el is not None else el,
                pipe_elev_m=p_el if p_el is not None else el,
                plan_x_m=as_float(p.get("plan_x_m")),
                plan_z_m=as_float(p.get("plan_z_m")),
                source_file=str(p.get("source_file") or ""),
                confidence=float(as_float(p.get("confidence")) or 1.0),
            )
        )
    if len(pts) < 2:
        missing.append("profile_points")

    if missing:
        return None, missing

    wt_segs: list[WallThicknessSegment] = []
    for seg in alignment.get("wt_segments") or []:
        s_kp = as_float(seg.get("start_kp_m"))
        e_kp = as_float(seg.get("end_kp_m"))
        s_wt = as_float(seg.get("wall_thickness_mm"))
        if s_kp is None or e_kp is None or s_wt is None or s_wt <= 0 or e_kp < s_kp:
            continue
        wt_segs.append(
            WallThicknessSegment(
                start_kp_m=s_kp,
                end_kp_m=e_kp,
                wall_thickness_mm=s_wt,
                od_mm=as_float(seg.get("od_mm") or seg.get("outside_diameter_mm")),
                smys_mpa=as_float(seg.get("smys_mpa")),
                material_grade=str(seg.get("material_grade") or ""),
                confidence=float(as_float(seg.get("confidence")) or 1.0),
            )
        )

    cls_zones: list[LocationClassZone] = []
    for z in alignment.get("class_zones") or []:
        s_kp = as_float(z.get("start_kp_m"))
        e_kp = as_float(z.get("end_kp_m"))
        c_val = _extract_location_class(z.get("location_class"), 0)
        if s_kp is not None and e_kp is not None and e_kp >= s_kp and 1 <= c_val <= 4:
            cls_zones.append(
                LocationClassZone(start_kp_m=s_kp, end_kp_m=e_kp, location_class=c_val)
            )

    features: list[SpecialFeature] = []
    for f in alignment.get("features") or alignment.get("landmarks") or []:
        s_kp = as_float(f.get("kp_start_m") if "kp_start_m" in f else f.get("kp_m"))
        if s_kp is None:
            continue
        span = as_float(f.get("span_m")) or 0.0
        e_kp = as_float(f.get("kp_end_m"))
        if e_kp is None or e_kp < s_kp:
            e_kp = s_kp + max(span, 0.0)
        features.append(
            SpecialFeature(
                kp_start_m=s_kp,
                kp_end_m=e_kp,
                name=str(f.get("name") or f.get("label") or "Geçiş"),
                feature_type=str(f.get("feature_type") or f.get("kind") or "special_crossing"),
                protection_type=str(f.get("protection_type") or ""),
                force_split=bool(f.get("force_split", False)),
                forbid_header=bool(f.get("forbid_header", True)),
                isolate_pretest=bool(f.get("isolate_pretest", False)),
            )
        )

    water_sources: list[WaterSourcePoint] = []
    for ws in alignment.get("water_sources") or []:
        kp = as_float(ws.get("kp_m"))
        if kp is None:
            continue
        water_sources.append(
            WaterSourcePoint(
                kp_m=kp,
                name=str(ws.get("name") or "Su Kaynağı"),
                has_road_access=bool(ws.get("has_road_access", True)),
                purpose=str(ws.get("purpose") or "supply"),
                notes=str(ws.get("notes") or ""),
            )
        )

    curves: list[HorizontalCurve] = []
    for c in alignment.get("horizontal_curves") or []:
        kp = as_float(c.get("kp_m"))
        if kp is None:
            continue
        curves.append(
            HorizontalCurve(
                kp_m=kp,
                some_no=str(c.get("some_no") or ""),
                to_kp_m=as_float(c.get("to_kp_m")),
                tf_kp_m=as_float(c.get("tf_kp_m")),
                radius_m=float(as_float(c.get("radius_m")) or 0.0),
            )
        )

    assert od_mm is not None and wt_mm is not None and smys_mpa is not None and design_p is not None
    profile = PipelineProfile(
        project_name=project.name,
        od_mm=od_mm,
        default_wall_thickness_mm=wt_mm,
        smys_mpa=smys_mpa,
        material_grade=grade or "API 5L",
        design_pressure_bar=design_p,
        default_location_class=default_cls,
        points=sorted(pts, key=lambda p: p.kp_m),
        wt_segments=wt_segs,
        class_zones=cls_zones,
        features=features,
        water_sources=water_sources,
        horizontal_curves=curves,
        source_files=list(alignment.get("source_files") or []),
    )
    return profile, []


def _session_to_existing_section(
    idx: int,
    session: HydroSession,
    project_pipe_defaults: dict[str, Any],
    override: dict[str, Any] | None = None,
) -> tuple[ExistingSectionInput | None, list[str]]:
    """Map one HydroSession into ExistingSectionInput, returning missing field names if incomplete."""
    inp = dict(session.inputs or {})
    meta = dict(inp.get("section_meta") or {})
    geom = dict(inp.get("geometry") or {})
    prof = dict(inp.get("section_profile") or {})
    ovr = override or {}

    sec_name = str(ovr.get("name") or meta.get("section_no") or session.name or f"Bölüm {idx + 1}")
    start_kp = as_float(ovr.get("start_kp_m"))
    end_kp = as_float(ovr.get("end_kp_m"))
    if start_kp is None:
        start_kp = parse_kp_value(meta.get("start_kp"))
    if end_kp is None:
        end_kp = parse_kp_value(meta.get("end_kp"))
    length_m = as_float(geom.get("length_m"))
    if start_kp is None and length_m and length_m > 0:
        start_kp = 0.0
    if end_kp is None and start_kp is not None and length_m and length_m > 0:
        end_kp = start_kp + length_m

    raw_pts = inp.get("profile_points") or []
    pts: list[ElevationPoint] = []
    if start_kp is not None:
        for p in raw_pts:
            st = as_float(p.get("station_m"))
            kp = as_float(p.get("kp_m"))
            el = as_float(p.get("elevation_m"))
            if el is None:
                continue
            kp_val = kp if kp is not None else (start_kp + st if st is not None else None)
            if kp_val is None:
                continue
            pts.append(
                ElevationPoint(
                    kp_m=kp_val,
                    ground_elev_m=el,
                    plan_x_m=as_float(p.get("plan_x_m")),
                    plan_z_m=as_float(p.get("plan_z_m")),
                )
            )
    pts.sort(key=lambda p: p.kp_m)

    hs = as_float(ovr.get("hs_m"))
    he = as_float(ovr.get("he_m"))
    hmax = as_float(ovr.get("hmax_m"))
    hmin = as_float(ovr.get("hmin_m"))
    if hs is None:
        hs = as_float(prof.get("start_elevation_m"))
    if he is None:
        he = as_float(prof.get("end_elevation_m"))
    if hmax is None:
        hmax = as_float(prof.get("highest_elevation_m"))
    if hmin is None:
        hmin = as_float(prof.get("lowest_elevation_m"))

    if pts:
        if hs is None:
            hs = pts[0].ground_elev_m
        if he is None:
            he = pts[-1].ground_elev_m
        if hmax is None:
            hmax = max(p.ground_elev_m for p in pts)
        if hmin is None:
            hmin = min(p.ground_elev_m for p in pts)

    # Normalize boundary consistency if only hmax/hmin exist
    if hmax is not None and hmin is not None:
        if hs is None:
            hs = hmin
        if he is None:
            he = hmax

    missing: list[str] = []
    if start_kp is None or end_kp is None or end_kp <= start_kp:
        missing.append("kp_range")
    if hs is None or he is None or hmax is None or hmin is None:
        missing.append("elevations")

    od_mm = (
        as_float(ovr.get("od_mm"))
        or as_float(geom.get("outside_diameter_mm"))
        or as_float(project_pipe_defaults.get("od_mm"))
    )
    wt_mm = (
        as_float(ovr.get("wall_thickness_mm"))
        or as_float(geom.get("wall_thickness_mm"))
        or as_float(project_pipe_defaults.get("default_wall_thickness_mm"))
    )
    smys_mpa = (
        as_float(ovr.get("smys_mpa"))
        or as_float(prof.get("smys_mpa"))
        or as_float(project_pipe_defaults.get("smys_mpa"))
    )
    design_p = (
        as_float(ovr.get("design_pressure_bar"))
        or as_float(prof.get("design_pressure_bar"))
        or as_float(project_pipe_defaults.get("design_pressure_bar"))
    )
    grade = str(
        ovr.get("material_grade")
        or inp.get("material_grade")
        or project_pipe_defaults.get("material_grade")
        or ""
    )

    if not od_mm or od_mm <= 0:
        missing.append("outside_diameter_mm")
    if not wt_mm or wt_mm <= 0:
        missing.append("wall_thickness_mm")
    if not smys_mpa or smys_mpa <= 0:
        missing.append("smys_mpa")
    if not design_p or design_p <= 0:
        missing.append("design_pressure_bar")

    if missing:
        return None, missing

    assert start_kp is not None and end_kp is not None
    assert hs is not None and he is not None and hmax is not None and hmin is not None
    assert od_mm is not None and wt_mm is not None and smys_mpa is not None and design_p is not None

    # Ensure hmin <= min(hs, he) and hmax >= max(hs, he)
    hmin = min(hmin, hs, he)
    hmax = max(hmax, hs, he)

    wt_segs: list[WallThicknessSegment] = []
    raw_wt = ovr.get("wt_segments")
    if raw_wt is not None:
        for seg in raw_wt:
            s_k = as_float(seg.get("start_kp_m"))
            e_k = as_float(seg.get("end_kp_m"))
            w_t = as_float(seg.get("wall_thickness_mm"))
            if s_k is not None and e_k is not None and w_t and e_k >= s_k:
                wt_segs.append(
                    WallThicknessSegment(
                        start_kp_m=s_k,
                        end_kp_m=e_k,
                        wall_thickness_mm=w_t,
                        od_mm=as_float(seg.get("od_mm")) or od_mm,
                        smys_mpa=as_float(seg.get("smys_mpa")) or smys_mpa,
                        material_grade=str(seg.get("material_grade") or grade),
                    )
                )
    elif inp.get("segments"):
        cursor = start_kp
        for seg in inp.get("segments") or []:
            seg_len = as_float(seg.get("length_m")) or 0.0
            seg_wt = as_float(seg.get("wall_thickness_mm")) or wt_mm
            seg_od = as_float(seg.get("outside_diameter_mm")) or od_mm
            seg_smys = as_float(seg.get("smys_mpa")) or smys_mpa
            seg_grade = str(seg.get("material_grade") or grade)
            s_st = as_float(seg.get("start_station_m"))
            s_kp = (start_kp + s_st) if s_st is not None else cursor
            e_kp = min(end_kp, s_kp + seg_len) if seg_len > 0 else end_kp
            if e_kp > s_kp + 1e-3:
                wt_segs.append(
                    WallThicknessSegment(
                        start_kp_m=round(s_kp, 3),
                        end_kp_m=round(e_kp, 3),
                        wall_thickness_mm=seg_wt,
                        od_mm=seg_od,
                        smys_mpa=seg_smys,
                        material_grade=seg_grade,
                    )
                )
                cursor = e_kp

    if not wt_segs:
        wt_segs = [
            WallThicknessSegment(
                start_kp_m=round(start_kp, 3),
                end_kp_m=round(end_kp, 3),
                wall_thickness_mm=wt_mm,
                od_mm=od_mm,
                smys_mpa=smys_mpa,
                material_grade=grade,
            )
        ]

    loc_cls = ovr.get("location_class")
    if loc_cls is None:
        loc_cls = _extract_location_class(inp.get("location_class"), 0) or None

    features: list[SpecialFeature] = []
    for lm in inp.get("landmarks") or []:
        lm_kp = as_float(lm.get("kp_m"))
        if lm_kp is None and as_float(lm.get("station_m")) is not None:
            lm_kp = start_kp + float(as_float(lm.get("station_m")) or 0.0)
        if lm_kp is None:
            continue
        span = as_float(lm.get("span_m")) or 0.0
        features.append(
            SpecialFeature(
                kp_start_m=lm_kp,
                kp_end_m=lm_kp + max(span, 0.0),
                name=str(lm.get("label") or "Geçiş"),
                feature_type=str(lm.get("kind") or "special_crossing"),
                protection_type=str(lm.get("protection_type") or ""),
            )
        )

    return (
        ExistingSectionInput(
            section_no=idx + 1,
            name=sec_name,
            session_id=session.id,
            source_file=str(meta.get("source_file") or "hydro_session"),
            start_kp_m=round(start_kp, 3),
            end_kp_m=round(end_kp, 3),
            hs_m=round(hs, 3),
            he_m=round(he, 3),
            hmax_m=round(hmax, 3),
            hmin_m=round(hmin, 3),
            location_class=loc_cls,
            design_pressure_bar=design_p,
            wt_segments=wt_segs,
            points=pts,
            features=features,
            manual_override=bool(ovr.get("manual_override", False)),
        ),
        [],
    )


def _extract_project_pipe_defaults(
    project: Project,
    pipe_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    master = dict(defaults.get("master_alignment") or {})
    master_pm = dict(master.get("pipe_meta") or {})
    saved_audit = dict(defaults.get("hydraulic_audit") or {})
    saved_spec = dict(saved_audit.get("pipe_spec") or {})
    ovr = pipe_override or {}

    def _pick(*keys: str) -> Any:
        for src in (ovr, saved_spec, master_pm, defaults):
            for k in keys:
                val = src.get(k)
                if val is not None and val != "":
                    return val
        return None

    return {
        "project_name": project.name,
        "od_mm": as_float(_pick("od_mm", "outside_diameter_mm")),
        "default_wall_thickness_mm": as_float(
            _pick("default_wall_thickness_mm", "wall_thickness_mm")
        ),
        "smys_mpa": as_float(_pick("smys_mpa")),
        "material_grade": str(_pick("material_grade") or ""),
        "design_pressure_bar": as_float(_pick("design_pressure_bar")),
        "default_location_class": _extract_location_class(
            _pick("default_location_class", "location_class"), 1
        ),
    }


def run_project_hydraulic_audit(
    db: OrmSession,
    project: Project,
    workspace_hash: str,
    *,
    policy_dict: dict[str, Any] | None = None,
    pipe_override: dict[str, Any] | None = None,
    section_overrides: dict[str, dict[str, Any]] | None = None,
    persist: bool = True,
    commit: bool = True,
) -> dict[str, Any]:
    """Run NGTL 5007 hydraulic control audit across all active HydroSession test sections of a project."""
    sessions = (
        db.query(HydroSession)
        .filter(
            HydroSession.project_id == project.id,
            HydroSession.workspace_id_hash == workspace_hash,
            HydroSession.deleted_at.is_(None),
        )
        .order_by(HydroSession.created_at.asc())
        .all()
    )

    defaults = dict(project.defaults or {})
    saved_policy = (defaults.get("hydraulic_audit") or {}).get("policy") or defaults.get(
        "sectioning_policy"
    )
    policy = _policy_from_dict(policy_dict if policy_dict is not None else saved_policy)
    pipe_defaults = _extract_project_pipe_defaults(project, pipe_override=pipe_override)

    if not sessions:
        return {
            "status": "no_sections",
            "evaluated_at": _now_iso(),
            "project_id": project.id,
            "project_name": project.name,
            "pipe_spec": pipe_defaults,
            "pipe_meta_missing": compute_missing_pipe_meta(
                {
                    "outside_diameter_mm": pipe_defaults.get("od_mm"),
                    "wall_thickness_mm": pipe_defaults.get("default_wall_thickness_mm"),
                    "smys_mpa": pipe_defaults.get("smys_mpa"),
                    "design_pressure_bar": pipe_defaults.get("design_pressure_bar"),
                }
            ),
            "policy": policy.to_dict(),
            "missing_sections": [],
            "profile": None,
            "plan": None,
        }

    overrides = section_overrides or {}
    valid_inputs: list[ExistingSectionInput] = []
    missing_sections: list[dict[str, Any]] = []

    for idx, sess in enumerate(sessions):
        ovr = overrides.get(sess.id)
        sec_in, missing = _session_to_existing_section(idx, sess, pipe_defaults, override=ovr)
        if missing or sec_in is None:
            missing_sections.append(
                {
                    "session_id": sess.id,
                    "section_name": sess.name,
                    "missing_fields": missing,
                }
            )
        else:
            valid_inputs.append(sec_in)

    if not valid_inputs:
        payload = {
            "status": "incomplete_inputs",
            "evaluated_at": _now_iso(),
            "project_id": project.id,
            "project_name": project.name,
            "pipe_spec": pipe_defaults,
            "pipe_meta_missing": compute_missing_pipe_meta(
                {
                    "outside_diameter_mm": pipe_defaults.get("od_mm"),
                    "wall_thickness_mm": pipe_defaults.get("default_wall_thickness_mm"),
                    "smys_mpa": pipe_defaults.get("smys_mpa"),
                    "design_pressure_bar": pipe_defaults.get("design_pressure_bar"),
                }
            ),
            "policy": policy.to_dict(),
            "missing_sections": missing_sections,
            "profile": None,
            "plan": None,
        }
        return payload

    # Fill pipe_spec from first valid section if project defaults were empty
    first_wt = valid_inputs[0].wt_segments[0]
    effective_pipe_spec = {
        "project_name": project.name,
        "od_mm": pipe_defaults.get("od_mm") or first_wt.od_mm or 406.4,
        "default_wall_thickness_mm": pipe_defaults.get("default_wall_thickness_mm")
        or first_wt.wall_thickness_mm,
        "smys_mpa": pipe_defaults.get("smys_mpa") or first_wt.smys_mpa or 415.0,
        "material_grade": pipe_defaults.get("material_grade")
        or first_wt.material_grade
        or "API 5L",
        "design_pressure_bar": pipe_defaults.get("design_pressure_bar")
        or valid_inputs[0].design_pressure_bar
        or 75.0,
        "default_location_class": pipe_defaults.get("default_location_class") or 1,
    }

    merged_profile, plan = evaluate_existing_sections(effective_pipe_spec, valid_inputs, policy)
    status = "partial" if missing_sections else ("ok" if plan.feasible_all else "violations")

    payload = {
        "status": status,
        "evaluated_at": _now_iso(),
        "project_id": project.id,
        "project_name": project.name,
        "pipe_spec": effective_pipe_spec,
        "pipe_meta_missing": [],
        "policy": policy.to_dict(),
        "missing_sections": missing_sections,
        "profile": merged_profile.to_dict(),
        "plan": plan.to_dict(),
    }

    if persist:
        defaults["hydraulic_audit"] = payload
        project.defaults = defaults
        sess_by_id = {s.id: s for s in sessions}
        for sec_res in plan.sections:
            if sec_res.session_id and sec_res.session_id in sess_by_id:
                s = sess_by_id[sec_res.session_id]
                summary = dict(s.result_summary or {})
                summary["hydraulic_audit"] = {
                    "evaluated_at": payload["evaluated_at"],
                    "feasible": sec_res.feasible,
                    "p_min_bar": sec_res.p_min_bar,
                    "p_max_bar": sec_res.p_max_bar,
                    "allowable_p_max_bar": sec_res.allowable_p_max_bar,
                    "smys_utilization_pct": sec_res.smys_utilization_pct,
                    "volume_m3": sec_res.volume_m3,
                    "header_rating_bar": sec_res.header_rating_bar,
                    "vp_m3_per_bar": sec_res.vp_m3_per_bar,
                    "dp_dt_bar_per_c": sec_res.dp_dt_bar_per_c,
                }
                s.result_summary = summary
        audit_service.record(
            db,
            workspace_hash=workspace_hash,
            action="hydraulic_audit.evaluate",
            entity_type="project",
            entity_id=project.id,
            after={
                "status": status,
                "section_count": plan.section_count,
                "feasible_all": plan.feasible_all,
            },
        )
        if commit:
            db.commit()

    return payload


def get_project_hydraulic_audit(
    db: OrmSession,
    project: Project,
    workspace_hash: str,
) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    saved = defaults.get("hydraulic_audit")
    if isinstance(saved, dict) and saved.get("plan"):
        return saved
    return run_project_hydraulic_audit(db, project, workspace_hash, persist=False, commit=False)


def get_project_master_alignment(project: Project) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    master = dict(defaults.get("master_alignment") or {})
    pm = dict(master.get("pipe_meta") or {})
    return {
        "project_id": project.id,
        "project_name": project.name,
        "has_master_alignment": bool(master.get("profile_points")),
        "master_alignment": master,
        "pipe_meta_missing": compute_missing_pipe_meta(pm),
        "sectioning_policy": defaults.get("sectioning_policy") or SectioningPolicy().to_dict(),
    }


def update_project_master_alignment(
    db: OrmSession,
    project: Project,
    workspace_hash: str,
    alignment_payload: dict[str, Any],
) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    pts = alignment_payload.get("profile_points") or []
    pts_sorted = sorted(
        [
            p
            for p in pts
            if as_float(p.get("kp_m")) is not None and as_float(p.get("elevation_m")) is not None
        ],
        key=lambda p: float(p["kp_m"]),
    )
    min_kp = float(pts_sorted[0]["kp_m"]) if pts_sorted else 0.0
    max_kp = float(pts_sorted[-1]["kp_m"]) if pts_sorted else 0.0
    total_len = round(max(max_kp - min_kp, 0.0), 2)

    master = {
        "profile_points": pts_sorted,
        "wt_segments": list(alignment_payload.get("wt_segments") or []),
        "class_zones": list(alignment_payload.get("class_zones") or []),
        "landmarks": list(
            alignment_payload.get("landmarks") or alignment_payload.get("features") or []
        ),
        "features": list(
            alignment_payload.get("features") or alignment_payload.get("landmarks") or []
        ),
        "water_sources": list(alignment_payload.get("water_sources") or []),
        "horizontal_curves": list(alignment_payload.get("horizontal_curves") or []),
        "pipe_meta": dict(alignment_payload.get("pipe_meta") or {}),
        "source_files": list(alignment_payload.get("source_files") or ["manuel"]),
        "min_kp_m": round(min_kp, 3),
        "max_kp_m": round(max_kp, 3),
        "total_length_m": total_len,
        "updated_at": _now_iso(),
    }
    defaults["master_alignment"] = master
    project.defaults = defaults
    if total_len > 0:
        project.pipeline_length_m = total_len
    audit_service.record(
        db,
        workspace_hash=workspace_hash,
        action="master_alignment.update",
        entity_type="project",
        entity_id=project.id,
        after={"point_count": len(pts_sorted), "total_length_m": total_len},
    )
    db.commit()
    return get_project_master_alignment(project)


def optimize_project_sectioning(
    project: Project,
    *,
    alignment_override: dict[str, Any] | None = None,
    pipe_override: dict[str, Any] | None = None,
    policy_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    alignment = (
        alignment_override
        if alignment_override is not None
        else dict(defaults.get("master_alignment") or {})
    )
    profile, missing = _build_profile_from_master_alignment(
        project, alignment, pipe_override=pipe_override
    )
    policy = _policy_from_dict(policy_dict)
    if profile is None:
        return {
            "status": "incomplete_inputs",
            "missing_fields": missing,
            "profile": None,
            "plan": None,
        }
    plan: SectioningPlanResult = optimize_sections(profile, policy)
    return {
        "status": "ok" if plan.feasible_all else "violations",
        "missing_fields": [],
        "profile": profile.to_dict(),
        "plan": plan.to_dict(),
    }


def evaluate_project_custom_splits(
    project: Project,
    split_kps: list[float],
    *,
    alignment_override: dict[str, Any] | None = None,
    pipe_override: dict[str, Any] | None = None,
    policy_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    defaults = dict(project.defaults or {})
    alignment = (
        alignment_override
        if alignment_override is not None
        else dict(defaults.get("master_alignment") or {})
    )
    profile, missing = _build_profile_from_master_alignment(
        project, alignment, pipe_override=pipe_override
    )
    policy = _policy_from_dict(policy_dict)
    if profile is None:
        return {
            "status": "incomplete_inputs",
            "missing_fields": missing,
            "profile": None,
            "plan": None,
        }
    plan: SectioningPlanResult = evaluate_custom_splits(profile, split_kps, policy)
    return {
        "status": "ok" if plan.feasible_all else "violations",
        "missing_fields": [],
        "profile": profile.to_dict(),
        "plan": plan.to_dict(),
    }


def commit_sectioning_plan(
    db: OrmSession,
    project: Project,
    workspace_hash: str,
    *,
    split_kps: list[float],
    alignment_override: dict[str, Any] | None = None,
    pipe_override: dict[str, Any] | None = None,
    policy_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Commit optimized/custom-split sections into HydroSession rows and auto-run hydraulic audit."""
    if alignment_override is not None:
        update_project_master_alignment(db, project, workspace_hash, alignment_override)

    eval_res = evaluate_project_custom_splits(
        project,
        split_kps,
        alignment_override=alignment_override,
        pipe_override=pipe_override,
        policy_dict=policy_dict,
    )
    if eval_res["status"] == "incomplete_inputs" or not eval_res["plan"]:
        return eval_res

    plan_dict = eval_res["plan"]
    profile_dict = eval_res["profile"]
    pts_all = profile_dict.get("points") or []

    drafts: list[dict[str, Any]] = []
    for sec in plan_dict["sections"]:
        s_kp = float(sec["start_kp_m"])
        e_kp = float(sec["end_kp_m"])
        sliced_pts = [
            {
                "station_m": round(float(p["kp_m"]) - s_kp, 2),
                "elevation_m": round(
                    float(
                        p["pipe_elev_m"] if p.get("pipe_elev_m") is not None else p["ground_elev_m"]
                    ),
                    3,
                ),
                "plan_x_m": p.get("plan_x_m"),
                "plan_z_m": p.get("plan_z_m"),
            }
            for p in pts_all
            if s_kp - 0.5 <= float(p["kp_m"]) <= e_kp + 0.5
        ]
        wt_segs = [
            {
                "start_kp_m": item["start_kp_m"],
                "end_kp_m": item["end_kp_m"],
                "wall_thickness_mm": item["wall_thickness_mm"],
                "outside_diameter_mm": item["od_mm"],
                "smys_mpa": item["smys_mpa"],
                "material_grade": item["material_grade"],
            }
            for item in sec.get("wt_breakdown") or []
        ]
        drafts.append(
            {
                "section_no": f"BÖLÜM {sec['section_no']}",
                "start_kp": format_kp(s_kp),
                "end_kp": format_kp(e_kp),
                "start_m": s_kp,
                "end_m": e_kp,
                "length_m": sec["length_m"],
                "description": f"{sec['label']} (KP {sec['start_kp_formatted']} – {sec['end_kp_formatted']})",
                "start_elevation_m": sec["start_elevation_m"],
                "end_elevation_m": sec["end_elevation_m"],
                "highest_elevation_m": sec["max_elevation_m"],
                "lowest_elevation_m": sec["min_elevation_m"],
                "outside_diameter_mm": sec["limiting_od_mm"],
                "wall_thickness_mm": sec["limiting_wt_mm"],
                "design_pressure_bar": sec["design_pressure_bar"],
                "material_grade": profile_dict.get("material_grade") or "",
                "smys_mpa": sec["limiting_smys_mpa"],
                "location_class": sec["governing_class"],
                "profile_points": sliced_pts,
                "wt_segments": wt_segs,
            }
        )

    defaults = dict(project.defaults or {})
    defaults["sectioning_policy"] = plan_dict["policy"]
    project.defaults = defaults

    created = plan_profile_service.create_sections_from_drafts(
        db,
        workspace_hash=workspace_hash,
        project_id=project.id,
        drafts=drafts,
    )
    audit_res = run_project_hydraulic_audit(
        db,
        project,
        workspace_hash,
        policy_dict=plan_dict["policy"],
        pipe_override={
            "od_mm": profile_dict["od_mm"],
            "default_wall_thickness_mm": profile_dict["default_wall_thickness_mm"],
            "smys_mpa": profile_dict["smys_mpa"],
            "material_grade": profile_dict["material_grade"],
            "design_pressure_bar": profile_dict["design_pressure_bar"],
            "default_location_class": profile_dict["default_location_class"],
        },
        persist=True,
        commit=True,
    )
    return {
        **created,
        "hydraulic_audit": audit_res,
    }
