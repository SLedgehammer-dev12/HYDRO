"""Pydantic request schemas.

Validation is intentionally structural only: physical/physics rules are left
to the domain so the API returns ``400 domain_validation_error`` (not 422)
for the same inputs the desktop application rejects.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

B_SOURCE = Literal["institutional", "gail", "auto"]
STEEL_MODEL = Literal["volumetric", "linear", "volumetric_temperature"]
SESSION_STATUS = Literal["draft", "active", "completed", "archived", "final"]
TEST_TYPE = Literal[
    "air",
    "pressure",
    "coefficient_a",
    "coefficient_b",
    "profile",
    "pig",
    "pressurization",
    "thermal_balance",
    "pressurization_ramp",
    "pressure_hold",
    "depressurization",
    "discharge",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class StrictWriteModel(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PipeSectionIn(StrictModel):
    outside_diameter_mm: float
    wall_thickness_mm: float
    length_m: float
    nps_label: str | None = None
    schedule_label: str | None = None
    start_station_m: float | None = None
    smys_mpa: float | None = None
    material_grade: str | None = Field(default=None, max_length=160)

    @field_validator(
        "outside_diameter_mm",
        "wall_thickness_mm",
        "length_m",
        "start_station_m",
        "smys_mpa",
        mode="before",
    )
    @classmethod
    def _reject_bool_numbers(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Boolean deger sayisal alan icin gecersizdir.")
        return value


class GeometryIn(StrictModel):
    sections: list[PipeSectionIn] = Field(default_factory=list, max_length=2000)


# ---------------------------------------------------------------------------
# Coefficients
# ---------------------------------------------------------------------------


class CoefficientARequest(StrictWriteModel):
    temperature_c: float
    pressure_bar: float
    backend: str | None = None


class CoefficientBRequest(StrictWriteModel):
    source: B_SOURCE = "institutional"
    temperature_c: float
    pressure_bar: float
    steel_alpha_micro_per_c: float = 12.0
    steel_model: STEEL_MODEL = "volumetric"
    backend: str | None = None


class CoefficientCompareRequest(StrictModel):
    temperature_c: float
    pressure_bar: float
    steel_alpha_micro_per_c: float = 12.0
    steel_model: STEEL_MODEL = "volumetric"
    backend: str | None = None


class CoefficientTableRequest(StrictModel):
    table: Literal["institutional", "gail"] = "institutional"
    temperature_c: float
    pressure_bar: float
    repair_anomalies: bool = True


class ReferenceCompareRequest(StrictModel):
    temperature_c: float
    pressure_bar: float
    repair_anomalies: bool = True


class BackendComparisonRequest(StrictModel):
    temperature_c: float
    pressure_bar: float
    include_dev_backends: bool = False


# ---------------------------------------------------------------------------
# Calculations
# ---------------------------------------------------------------------------


class AirContentRequest(StrictModel):
    geometry: GeometryIn
    a_micro_per_bar: float
    pressure_rise_bar: float = 1.0
    k_factor: float = 1.02
    actual_added_water_m3: float


class PressureVariationRequest(StrictModel):
    geometry: GeometryIn
    a_micro_per_bar: float
    b_micro_per_c: float
    delta_t_c: float
    actual_pressure_change_bar: float


class PressureProfileRequest(StrictModel):
    geometry: GeometryIn
    design_pressure_bar: float
    smys_mpa: float
    location_class: str
    highest_elevation_m: float
    lowest_elevation_m: float
    start_elevation_m: float
    end_elevation_m: float
    pump_location: str
    monitored_pressure_bar: float | None = None

    @field_validator(
        "design_pressure_bar",
        "smys_mpa",
        "highest_elevation_m",
        "lowest_elevation_m",
        "start_elevation_m",
        "end_elevation_m",
        "monitored_pressure_bar",
        mode="before",
    )
    @classmethod
    def _reject_bool_numbers(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Boolean deger sayisal alan icin gecersizdir.")
        return value


class PigSpeedRequest(StrictModel):
    mode: str
    distance_m: float
    travel_time_min: float


class PressurizationRequest(StrictModel):
    initial_volume_m3: float
    added_volume_m3: float
    theoretical_volume_m3: float
    pressure_bar: float
    expected_pressure_bar: float


class PressurizationReadingIn(StrictModel):
    elapsed_min: float
    pressure_bar: float
    cumulative_added_volume_m3: float


class PressurizationRampRequest(StrictWriteModel):
    readings: list[PressurizationReadingIn] = Field(default_factory=list, max_length=5000)
    test_pressure_100_smys_bar: float
    total_filled_volume_m3: float


class PressureHoldReadingIn(StrictModel):
    elapsed_min: float
    pressure_bar: float
    temperature_c: float


class PressureHoldRequest(StrictWriteModel):
    readings: list[PressureHoldReadingIn] = Field(default_factory=list, max_length=5000)
    target_pressure_bar: float


class DepressurizationRequest(StrictWriteModel):
    test_passed: bool | None = None
    release_valve_diameter_in: float | None = None
    pipe_equipment_checked: bool | None = None
    environmental_impact_checked: bool | None = None


class DischargeRequest(StrictWriteModel):
    destination: str | None = None
    used_discharge_pig: bool | None = None
    hydraulic_load_measures_taken: bool | None = None
    approvals_obtained: bool | None = None
    treatment_requested: bool = False
    treatment_done: bool | None = None
    sample_analysis_requested: bool = False
    sample_analysis_done: bool | None = None
    erosion_prevented: bool | None = None
    report_date: str = ""
    report_time: str = ""
    pig_name: str = ""
    discharge_location: str = ""
    duration_min: float | None = None


class _TimeSeriesRecordBase(StrictModel):
    timestamp: datetime | None = None
    pressure_bar: float
    temperature_c: float
    volume_m3: float | None = None
    notes: str = Field(default="", max_length=500)

    @field_validator("pressure_bar", "temperature_c", "volume_m3", mode="before")
    @classmethod
    def _reject_bool_numbers(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Sayisal alan boolean olamaz.")
        return value

    @field_validator("pressure_bar", "temperature_c", "volume_m3")
    @classmethod
    def _validate_finite_numbers(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("Sonlu bir sayisal deger olmalidir.")
        return value


class ThermalBalanceRecordIn(_TimeSeriesRecordBase):
    pass


class ThermalBalanceRequest(StrictWriteModel):
    records: list[ThermalBalanceRecordIn] = Field(default_factory=list, max_length=10000)


class WaterDensityRequest(StrictWriteModel):
    temperature_c: float = 15.0
    pressure_bar: float = 1.0


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


class SessionCreate(StrictWriteModel):
    name: str | None = Field(default=None, max_length=200)
    project_id: str | None = None
    inputs: dict[str, Any] | None = None
    wizard_state: dict[str, Any] | None = None


class SessionUpdate(StrictWriteModel):
    name: str | None = Field(default=None, max_length=200)
    project_id: str | None = None
    status: SESSION_STATUS | None = None
    inputs: dict[str, Any] | None = None
    wizard_state: dict[str, Any] | None = None
    notes: str | None = None


PROJECT_STATUS = Literal["active", "completed", "archived"]


class ProjectCreate(StrictWriteModel):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    client: str | None = Field(default=None, max_length=200)
    contractor: str | None = Field(default=None, max_length=200)
    supervisor: str | None = Field(default=None, max_length=200)
    pipeline_length_m: float | None = Field(default=None, ge=0, le=5_000_000)
    status: PROJECT_STATUS = "active"
    defaults: dict[str, Any] = Field(default_factory=dict)
    description: str | None = None


class ProjectUpdate(StrictWriteModel):
    name: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    client: str | None = Field(default=None, max_length=200)
    contractor: str | None = Field(default=None, max_length=200)
    supervisor: str | None = Field(default=None, max_length=200)
    pipeline_length_m: float | None = Field(default=None, ge=0, le=5_000_000)
    status: PROJECT_STATUS | None = None
    defaults: dict[str, Any] | None = None
    description: str | None = None


class ProjectSummary(StrictModel):
    id: str
    code: str = ""
    name: str
    client: str | None = None
    contractor: str | None = None
    supervisor: str | None = None
    pipeline_length_m: float | None = None
    status: PROJECT_STATUS = "active"
    defaults: dict[str, Any] = Field(default_factory=dict)
    description: str | None = None
    section_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class ProjectExportRequest(StrictWriteModel):
    format: Literal["xlsx", "pdf", "csv", "json"] = "xlsx"


class ProjectGenerateSectionsRequest(StrictWriteModel):
    total_length_m: float = Field(gt=0, le=500_000)
    start_kp_m: float = Field(default=0.0, ge=0, le=2_000_000)
    max_section_length_m: float = Field(default=12_000.0, ge=100, le=20_000)
    respect_volume_limit: bool = True
    section_prefix: str = Field(default="K-", min_length=1, max_length=16)
    outside_diameter_mm: float | None = Field(default=None, gt=0, le=5000)
    wall_thickness_mm: float | None = Field(default=None, gt=0, le=200)
    material_grade: str | None = Field(default=None, max_length=160)
    smys_mpa: float | None = Field(default=None, gt=0, le=2000)
    design_pressure_bar: float | None = Field(default=None, gt=0, le=1000)
    location_class: str | None = Field(default=None, max_length=120)
    base_elevation_m: float = Field(default=200.0, ge=-500, le=8000)
    elevation_amplitude_m: float = Field(default=85.0, ge=0, le=2000)
    test_date: str | None = Field(default=None, max_length=40)
    initialize_forms: bool = True


class ProjectSyncFormsRequest(StrictWriteModel):
    overwrite_existing: bool = False
    form_codes: list[str] | None = Field(default=None, max_length=20)


class SampleProjectGenerateRequest(StrictWriteModel):
    scenario: Literal["passing", "mixed", "failing"] = "mixed"
    section_count: int = Field(default=3, ge=1, le=6)
    name: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    include_time_series: bool = True
    include_forms: bool = True
    reuse_existing: bool = True


class ProjectCloneRequest(StrictWriteModel):
    name: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    mode: Literal["template", "full"] = "template"


class ProjectBulkStatusRequest(StrictWriteModel):
    project_ids: list[str] = Field(min_length=1, max_length=200)
    status: Literal["active", "completed", "archived"]


class WorkspaceClaimRequest(StrictWriteModel):
    source_workspace_hash: str = Field(min_length=8, max_length=64)
    source_workspace_key: str | None = Field(default=None, min_length=1, max_length=256)


class TrashRestoreRequest(StrictModel):
    entity_type: Literal["project", "session"]
    entity_id: str = Field(min_length=1, max_length=64)


class DbBackupRequest(StrictModel):
    reason: str = Field(default="manual", max_length=32)


class DbRestoreRequest(StrictModel):
    backup_filename: str = Field(min_length=1, max_length=180)


class DbMaintenanceRequest(StrictModel):
    checkpoint_wal: bool = True
    vacuum: bool = False
    clean_exports: bool = True
    clean_orphan_uploads: bool = False


class SectionProfilePointIn(StrictModel):
    station_m: float = Field(ge=0, le=1_000_000)
    elevation_m: float = Field(ge=-500, le=10_000)
    plan_x_m: float | None = None
    plan_z_m: float | None = None


class SectionWallSegmentIn(StrictModel):
    start_kp_m: float = Field(ge=0, le=10_000_000)
    end_kp_m: float = Field(ge=0, le=10_000_000)
    wall_thickness_mm: float = Field(gt=0, le=200)


class SectionLandmarkIn(StrictModel):
    station_m: float = Field(ge=0, le=1_000_000)
    kp: str = Field(default="", max_length=40)
    kind: str = Field(default="crossing", max_length=32)
    label: str = Field(min_length=1, max_length=120)
    elevation_m: float | None = None
    protection_type: str = Field(default="", max_length=24)
    span_m: float | None = Field(default=None, ge=0, le=50_000)


class SectionEquipmentIn(StrictModel):
    id: str = Field(default="", max_length=64)
    type: str = Field(default="valve", max_length=32)
    label: str = Field(min_length=1, max_length=120)
    station_m: float = Field(ge=0, le=1_000_000)
    elevation_m: float | None = Field(default=None, ge=-500, le=10_000)
    status: str = Field(default="pass", max_length=16)


class DraftSectionIn(StrictModel):
    section_no: str = Field(min_length=1, max_length=40)
    start_kp: str = Field(min_length=1, max_length=40)
    end_kp: str = Field(min_length=1, max_length=40)
    length_m: float | None = Field(default=None, gt=0, le=1_000_000)
    description: str | None = Field(default=None, max_length=240)
    start_elevation_m: float | None = None
    end_elevation_m: float | None = None
    highest_elevation_m: float | None = None
    lowest_elevation_m: float | None = None
    outside_diameter_mm: float | None = Field(default=None, gt=0, le=5000)
    wall_thickness_mm: float | None = Field(default=None, gt=0, le=200)
    design_pressure_bar: float | None = Field(default=None, gt=0, le=1000)
    material_grade: str | None = Field(default=None, max_length=120)
    smys_mpa: float | None = Field(default=None, gt=0, le=2000)
    test_date: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=400)
    profile_points: list[SectionProfilePointIn] = Field(default_factory=list, max_length=250)
    wt_segments: list[SectionWallSegmentIn] = Field(default_factory=list, max_length=64)
    landmarks: list[SectionLandmarkIn] = Field(default_factory=list, max_length=40)
    equipment: list[SectionEquipmentIn] = Field(default_factory=list, max_length=64)


class DraftSectionBatchCreate(StrictModel):
    sections: list[DraftSectionIn] = Field(min_length=1, max_length=100)


class MasterAlignmentPointIn(StrictModel):
    kp_m: float = Field(ge=-1000, le=10_000_000)
    elevation_m: float = Field(ge=-500, le=10_000)
    plan_x_m: float | None = None
    plan_z_m: float | None = None


class MasterAlignmentLandmarkIn(StrictModel):
    kp_m: float = Field(ge=-1000, le=10_000_000)
    kp: str = Field(default="", max_length=40)
    kind: str = Field(default="crossing", max_length=32)
    label: str = Field(min_length=1, max_length=120)
    elevation_m: float | None = None
    protection_type: str = Field(default="", max_length=24)
    span_m: float | None = Field(default=None, ge=0, le=50_000)


class MasterAlignmentIn(StrictModel):
    sheet_kind: Literal["detailed_plan_profile", "hydrotest_section_profile"] = (
        "detailed_plan_profile"
    )
    source_files: list[str] = Field(default_factory=list, max_length=64)
    min_kp_m: float | None = None
    max_kp_m: float | None = None
    pipe_meta: dict[str, Any] = Field(default_factory=dict)
    profile_points: list[MasterAlignmentPointIn] = Field(default_factory=list, max_length=2000)
    wt_segments: list[SectionWallSegmentIn] = Field(default_factory=list, max_length=256)
    landmarks: list[MasterAlignmentLandmarkIn] = Field(default_factory=list, max_length=256)


class PlanProfileCommitRequest(StrictModel):
    project_id: str | None = None
    project_name: str | None = Field(default=None, max_length=200)
    project_code: str | None = Field(default=None, max_length=64)
    commit_mode: Literal["create_sections", "master_alignment_only"] = "create_sections"
    sections: list[DraftSectionIn] = Field(default_factory=list, max_length=100)
    master_alignment: MasterAlignmentIn | None = None


class SessionDuplicate(StrictWriteModel):
    name: str | None = Field(default=None, max_length=200)


class ResultCreate(StrictWriteModel):
    test_type: TEST_TYPE
    payload: dict[str, Any] = Field(default_factory=dict)


class TimeSeriesCreate(_TimeSeriesRecordBase):
    source: str = Field(default="manual", min_length=1, max_length=16)


class TimeSeriesBatchCreate(StrictWriteModel):
    records: list[TimeSeriesCreate] = Field(min_length=1, max_length=1000)
    mode: Literal["append", "replace"] = "append"
    source: str | None = Field(default=None, min_length=1, max_length=16)


class TimeSeriesSyncFormRequest(StrictWriteModel):
    form_code: Literal["leak_stabilization", "pressure_test"]
    direction: Literal["from_form", "to_form"] = "from_form"
    mode: Literal["append", "replace"] = "replace"
    base_date: str | None = Field(default=None, max_length=32)


class SnapshotApply(StrictWriteModel):
    snapshot: dict[str, Any]
    mode: Literal["merge", "replace"] = "merge"


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


class ReportExportRequest(StrictWriteModel):
    format: Literal["pdf", "xlsx", "txt"]
    title: str = "Hidrostatik Test Degerlendirme Raporu"
    metadata: dict[str, str] = Field(default_factory=dict)
    geometry_data: dict[str, str] = Field(default_factory=dict)
    test_results: dict[str, str] = Field(default_factory=dict)
    checklist: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------


class OcrApproveField(StrictWriteModel):
    value: float | str | None = None
    unit: str = ""
    approved: bool = True


class OcrApproveRequest(StrictWriteModel):
    fields: dict[str, OcrApproveField] = Field(default_factory=dict)
    approve_all: bool = False
    reviewer_note: str = Field(default="", max_length=2000)


# ---------------------------------------------------------------------------
# Hydraulic Control Audit & Sectioning Studio
# ---------------------------------------------------------------------------


class HydraulicAuditPolicyIn(StrictModel):
    max_length_m: float = Field(default=20000.0, gt=0)
    max_volume_m3: float = Field(default=12500.0, gt=0)
    smys_limit_pct: float = Field(default=100.0, gt=0, le=100.0)
    pressure_margin_bar: float = Field(default=0.0, ge=0.0)
    water_temp_c: float = Field(default=15.0, ge=0.0, le=40.0)
    split_on_wt_change: bool = False
    split_on_class_change: bool = False
    split_at_stations: bool = True
    forbid_header_in_crossings: bool = True
    crossing_buffer_m: float = Field(default=25.0, ge=0.0)
    isolate_crossings_as_pretest: bool = False
    locked_split_kps: list[float] = Field(default_factory=list)
    water_source_preference_weight: float = Field(default=1.0, ge=0.0)
    local_smys_check: bool = False
    penalize_steep_headers: bool = True


class HydraulicAuditEvaluateRequest(StrictModel):
    policy: HydraulicAuditPolicyIn | None = None
    pipe_override: dict[str, Any] | None = None
    section_overrides: dict[str, dict[str, Any]] | None = None
    persist: bool = True


class MasterAlignmentUpdateRequest(StrictModel):
    profile_points: list[dict[str, Any]] = Field(default_factory=list, max_length=5000)
    wt_segments: list[dict[str, Any]] = Field(default_factory=list, max_length=512)
    class_zones: list[dict[str, Any]] = Field(default_factory=list, max_length=512)
    landmarks: list[dict[str, Any]] = Field(default_factory=list, max_length=512)
    features: list[dict[str, Any]] = Field(default_factory=list, max_length=512)
    water_sources: list[dict[str, Any]] = Field(default_factory=list, max_length=256)
    horizontal_curves: list[dict[str, Any]] = Field(default_factory=list, max_length=512)
    pipe_meta: dict[str, Any] = Field(default_factory=dict)
    source_files: list[str] = Field(default_factory=list, max_length=64)


class SectioningOptimizeRequest(StrictModel):
    policy: HydraulicAuditPolicyIn | None = None
    alignment_override: dict[str, Any] | None = None
    pipe_override: dict[str, Any] | None = None


class SectioningEvaluateRequest(StrictModel):
    split_kps: list[float] = Field(default_factory=list)
    policy: HydraulicAuditPolicyIn | None = None
    alignment_override: dict[str, Any] | None = None
    pipe_override: dict[str, Any] | None = None


class HydraulicReportExportRequest(StrictModel):
    contractor_name: str = Field(default="", max_length=200)
    client_name: str = Field(default="BOTAŞ", max_length=200)
    document_title: str = Field(default="HİDROSTATİK TEST HİDROLİK KONTROL RAPORU", max_length=240)
    revision: str = Field(default="Rev.0", max_length=32)
    report_date: str = Field(default="", max_length=32)
    policy: HydraulicAuditPolicyIn | None = None
    pipe_override: dict[str, Any] | None = None
    section_overrides: dict[str, dict[str, Any]] | None = None



class OcrApplyRequest(StrictWriteModel):
    session_id: str | None = None
    fields: list[str] | None = None
    overwrite: bool = False


class OcrDossierCommitRequest(StrictWriteModel):
    target_project_id: str | None = None
    create_new_project: bool = False
    new_project_name: str | None = Field(default=None, max_length=200)
    new_project_code: str | None = Field(default=None, max_length=64)
    overwrite_filled: bool = False
    selected_sections: list[str] | None = None


class SectionFormUpdateRequest(StrictWriteModel):
    form_date: str | None = Field(default=None, max_length=40)
    extracted_data: dict[str, Any] = Field(default_factory=dict)
    overwrite_session_inputs: bool = True
    revision: int | None = None


class MappingProfileCreate(StrictWriteModel):
    name: str = Field(min_length=1, max_length=200)
    format_key: str = Field(min_length=1, max_length=120)
    schema_version: int = 1
    mode: Literal["pre_extract", "post_map"] = "pre_extract"
    is_default: bool = False
    mapping: dict[str, Any] = Field(default_factory=dict)


class MappingProfileUpdate(StrictWriteModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    format_key: str | None = Field(default=None, min_length=1, max_length=120)
    schema_version: int | None = None
    mode: Literal["pre_extract", "post_map"] | None = None
    is_default: bool | None = None
    mapping: dict[str, Any] | None = None


class ApprovalCreateRequest(StrictWriteModel):
    action: Literal["session_finalize", "db_restore"]
    target_id: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionRequest(StrictWriteModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=500)


__all__ = [
    "AirContentRequest",
    "ApprovalCreateRequest",
    "ApprovalDecisionRequest",
    "BackendComparisonRequest",
    "CoefficientARequest",
    "CoefficientBRequest",
    "CoefficientCompareRequest",
    "CoefficientTableRequest",
    "DbBackupRequest",
    "DbMaintenanceRequest",
    "DbRestoreRequest",
    "DraftSectionBatchCreate",
    "DraftSectionIn",
    "GeometryIn",
    "MappingProfileCreate",
    "MappingProfileUpdate",
    "MasterAlignmentIn",
    "MasterAlignmentLandmarkIn",
    "MasterAlignmentPointIn",
    "OcrApplyRequest",
    "OcrApproveField",
    "OcrApproveRequest",
    "OcrDossierCommitRequest",
    "PigSpeedRequest",
    "PipeSectionIn",
    "PlanProfileCommitRequest",
    "PressureProfileRequest",
    "PressureVariationRequest",
    "PressurizationRampRequest",
    "PressurizationReadingIn",
    "PressurizationRequest",
    "PressureHoldReadingIn",
    "PressureHoldRequest",
    "DepressurizationRequest",
    "DischargeRequest",
    "ProjectCloneRequest",
    "ProjectCreate",
    "ProjectExportRequest",
    "ProjectGenerateSectionsRequest",
    "ProjectSummary",
    "ProjectSyncFormsRequest",
    "ProjectUpdate",
    "ReferenceCompareRequest",
    "ReportExportRequest",
    "ResultCreate",
    "SampleProjectGenerateRequest",
    "SectionEquipmentIn",
    "SectionFormUpdateRequest",
    "SectionLandmarkIn",
    "SectionProfilePointIn",
    "SectionWallSegmentIn",
    "SessionCreate",
    "SessionDuplicate",
    "SessionUpdate",
    "SnapshotApply",
    "ThermalBalanceRecordIn",
    "ThermalBalanceRequest",
    "TimeSeriesCreate",
    "TrashRestoreRequest",
    "WaterDensityRequest",
    "WorkspaceClaimRequest",
]
