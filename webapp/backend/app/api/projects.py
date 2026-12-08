"""Project CRUD routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session as OrmSession
from starlette.background import BackgroundTask

from .. import schemas
from ..core import security
from ..core.config import Settings
from ..core.rate_limit import enforce_rate_limit
from ..core.timeutil import json_safe
from ..db import get_db
from ..services import dossier as dossier_service
from ..services import hydraulic_audit as hydraulic_audit_service
from ..services import plan_profile as plan_profile_service
from ..services import project_archive as project_archive_service
from ..services import project_data as project_data_service
from ..services import projects as project_service
from ..services import scene as scene_service
from ..services.plan_profile_queue import PLAN_PROFILE_QUEUE
from .deps import Workspace, get_settings, get_workspace

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def list_projects(
    response: Response,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    status: str | None = Query(default=None, max_length=32),
    sort: str = Query(default="updated", pattern="^(updated|name|sections)$"),
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    payload = project_service.list_projects(
        db,
        workspace.hash,
        limit=limit,
        offset=offset,
        q=q,
        status=status,
        sort=sort,
    )
    response.headers["X-Total-Count"] = str(payload["total"])
    return json_safe(payload)


@router.post("", status_code=201)
def create_project(
    payload: schemas.ProjectCreate,
    response: Response,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.create_project(db, workspace.hash, payload)
    response.headers["Location"] = f"/api/projects/{project.id}"
    return json_safe(project_service.serialize_project(project))


@router.post("/generate-sample", status_code=201)
def generate_sample_project(
    request: Request,
    payload: schemas.SampleProjectGenerateRequest,
    db: OrmSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    enforce_rate_limit(request, settings, bucket="project_generate_sample", limit=5, window_s=60.0)
    return json_safe(
        project_data_service.generate_sample_project(
            db,
            workspace.hash,
            scenario=payload.scenario,
            section_count=payload.section_count,
            name=payload.name,
            code=payload.code,
            include_time_series=payload.include_time_series,
            include_forms=payload.include_forms,
            reuse_existing=payload.reuse_existing,
        )
    )


@router.post("/import-archive", status_code=201)
async def import_project_archive(
    request: Request,
    file: UploadFile = File(...),
    target_project_name: str | None = Form(default=None),
    target_project_code: str | None = Form(default=None),
    include_attachments: bool = Form(default=True),
    db: OrmSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    enforce_rate_limit(request, settings, bucket="project_import", limit=30)
    temp_archive = await security.stream_upload_to_tempfile(
        file,
        min(settings.max_upload_bytes, project_archive_service.MAX_ARCHIVE_BYTES),
        suffix=".zip",
        temp_dir=settings.data_dir,
    )
    try:
        return json_safe(
            project_archive_service.import_project_archive(
                db,
                settings,
                workspace.hash,
                archive_path=temp_archive,
                target_project_name=target_project_name,
                target_project_code=target_project_code,
                include_attachments=include_attachments,
            )
        )
    finally:
        temp_archive.unlink(missing_ok=True)


@router.post("/bulk-status")
def bulk_update_project_status(
    payload: schemas.ProjectBulkStatusRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    return json_safe(
        project_service.bulk_update_project_status(
            db,
            workspace.hash,
            project_ids=payload.project_ids,
            status=payload.status,
        )
    )


@router.get("/{project_id}")
def get_project(
    project_id: str,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    count = project_service.section_count(db, project.id)
    health = project_service.project_health(db, project.id)
    return json_safe(project_service.serialize_project(project, count, health=health))


@router.get("/{project_id}/scene")
def get_project_scene(
    project_id: str,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    return json_safe(scene_service.build_project_scene(db, project_id, workspace.hash))


@router.put("/{project_id}")
def update_project(
    project_id: str,
    payload: schemas.ProjectUpdate,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    project = project_service.update_project(
        db, project, changes=payload.model_dump(exclude_unset=True)
    )
    count = project_service.section_count(db, project.id)
    health = project_service.project_health(db, project.id)
    return json_safe(project_service.serialize_project(project, count, health=health))


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    hard: bool = Query(default=False),
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
    settings: Settings = Depends(get_settings),
) -> Response:
    project = project_service.get_project(db, project_id, workspace.hash)
    project_service.delete_project(db, project, hard=hard, uploads_dir=settings.uploads_dir)
    return Response(status_code=204)


@router.post("/plan-profile/scan")
def scan_plan_profile(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    max_section_length_m: float = Form(default=12_000.0),
    max_elevation_diff_m: float | None = Form(default=None),
    language: str | None = Form(default=None),
    profile_mode: str = Form(default="auto"),
    async_mode: bool = Form(default=False),
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
    settings: Settings = Depends(get_settings),
) -> dict:
    enforce_rate_limit(request, settings, bucket="plan_profile_scan", limit=30)
    prefer_async = "respond-async" in (request.headers.get("prefer") or "").lower()
    if async_mode or prefer_async:
        job = PLAN_PROFILE_QUEUE.enqueue_upload(
            workspace_hash=workspace.hash,
            file_name=file.filename,
            stream=file.file,
            max_section_length_m=max_section_length_m,
            max_elevation_diff_m=max_elevation_diff_m,
            language=language,
            profile_mode=profile_mode,
            max_bytes=settings.max_upload_bytes,
        )
        response.status_code = 202
        return json_safe(job)

    payload = plan_profile_service.scan_plan_profile_upload(
        file_name=file.filename,
        stream=file.file,
        max_section_length_m=max_section_length_m,
        max_elevation_diff_m=max_elevation_diff_m,
        language=language,
        profile_mode=profile_mode,
        max_bytes=settings.max_upload_bytes,
    )
    payload["similar_projects"] = dossier_service.find_similar_projects(
        db,
        workspace.hash,
        payload.get("detected_project_name"),
        threshold=0.70,
    )
    return json_safe(payload)


@router.get("/plan-profile/scan-jobs/{job_id}")
async def get_plan_profile_scan_job(
    job_id: str,
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    return json_safe(PLAN_PROFILE_QUEUE.get_job(job_id, workspace_hash=workspace.hash))


@router.post("/plan-profile/commit", status_code=201)
def commit_plan_profile(
    payload: schemas.PlanProfileCommitRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    from ..core.errors import validation_error

    master_dict = payload.master_alignment.model_dump() if payload.master_alignment else None
    if payload.commit_mode == "master_alignment_only":
        if not master_dict or len(master_dict.get("profile_points") or []) < 2:
            raise validation_error(
                "Ana güzergâh referansı kaydetmek için en az 2 kot noktası gereklidir.",
                field="master_alignment",
            )
    elif not payload.sections:
        raise validation_error(
            "Kesit oluşturmak için en az bir taslak kesit gereklidir.",
            field="sections",
        )

    if payload.project_id:
        project = project_service.get_project(db, payload.project_id, workspace.hash)
    else:
        name = (payload.project_name or "").strip()
        if not name:
            raise validation_error(
                "Hedef proje secilmeli veya yeni proje adi girilmelidir.",
                field="project_name",
            )
        project = project_service.create_project(
            db,
            workspace.hash,
            {"name": name, "code": (payload.project_code or "").strip(), "client": "BOTAŞ"},
            commit=False,
        )

    if payload.commit_mode == "master_alignment_only":
        assert master_dict is not None
        summary = plan_profile_service.save_project_master_alignment(
            db,
            workspace_hash=workspace.hash,
            project_id=project.id,
            alignment=master_dict,
            commit=True,
        )
        return json_safe(
            {
                "project_id": project.id,
                "created_count": 0,
                "updated_count": 0,
                "items": [],
                "master_alignment_saved": True,
                "master_alignment_summary": summary,
                "project": project_service.serialize_project(
                    project, project_service.section_count(db, project.id)
                ),
            }
        )

    result = plan_profile_service.create_sections_from_drafts(
        db,
        workspace_hash=workspace.hash,
        project_id=project.id,
        drafts=[item.model_dump() for item in payload.sections],
        master_alignment=master_dict,
    )
    result["master_alignment_saved"] = bool(master_dict)
    try:
        if (result.get("created_count", 0) + result.get("updated_count", 0)) > 0:
            result["hydraulic_audit"] = hydraulic_audit_service.run_project_hydraulic_audit(
                db,
                project,
                workspace.hash,
                persist=True,
                commit=True,
            )
        else:
            result["hydraulic_audit"] = None
    except Exception:
        result["hydraulic_audit"] = None
    result["project"] = project_service.serialize_project(
        project, project_service.section_count(db, project.id)
    )
    return json_safe(result)


@router.post("/{project_id}/sections/batch", status_code=201)
def create_sections_batch(
    project_id: str,
    payload: schemas.DraftSectionBatchCreate,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    result = plan_profile_service.create_sections_from_drafts(
        db,
        workspace_hash=workspace.hash,
        project_id=project_id,
        drafts=[item.model_dump() for item in payload.sections],
    )
    try:
        if (result.get("created_count", 0) + result.get("updated_count", 0)) > 0:
            project = project_service.get_project(db, project_id, workspace.hash)
            result["hydraulic_audit"] = hydraulic_audit_service.run_project_hydraulic_audit(
                db,
                project,
                workspace.hash,
                persist=True,
                commit=True,
            )
        else:
            result["hydraulic_audit"] = None
    except Exception:
        result["hydraulic_audit"] = None
    return json_safe(result)


@router.get("/{project_id}/dataset")
def get_project_dataset(
    project_id: str,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(project_data_service.build_project_dataset(db, project, workspace.hash))


@router.post("/{project_id}/export")
def export_project_dataset(
    project_id: str,
    payload: schemas.ProjectExportRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    project = project_service.get_project(db, project_id, workspace.hash)
    dataset = project_data_service.build_project_dataset(db, project, workspace.hash)
    out_path, media_type, download_name = project_data_service.export_project_dataset(
        settings, dataset, fmt=payload.format
    )
    return FileResponse(path=out_path, media_type=media_type, filename=download_name)


@router.post("/{project_id}/generate-sections", status_code=201)
def generate_project_sections(
    project_id: str,
    payload: schemas.ProjectGenerateSectionsRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        project_data_service.generate_project_sections(db, project, workspace.hash, payload)
    )


@router.post("/{project_id}/sync-forms")
def sync_project_forms(
    project_id: str,
    payload: schemas.ProjectSyncFormsRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        project_data_service.sync_project_forms(
            db,
            project,
            workspace.hash,
            overwrite_existing=payload.overwrite_existing,
            form_codes=payload.form_codes,
        )
    )


@router.post("/{project_id}/clone", status_code=201)
def clone_project(
    project_id: str,
    payload: schemas.ProjectCloneRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        project_data_service.clone_project(
            db,
            project,
            workspace.hash,
            name=payload.name,
            code=payload.code,
            mode=payload.mode,
        )
    )


def _unlink_temp_archive(path: Path) -> None:
    path.unlink(missing_ok=True)


@router.get("/{project_id}/archive")
def export_project_archive(
    request: Request,
    project_id: str,
    include_attachments: bool = Query(default=True),
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
    settings: Settings = Depends(get_settings),
) -> Response:
    enforce_rate_limit(request, settings, bucket="project_archive", limit=15)
    zip_path, download_name = project_archive_service.export_project_archive_to_tempfile(
        db,
        settings,
        workspace.hash,
        project_id,
        include_attachments=include_attachments,
    )
    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=download_name,
        background=BackgroundTask(_unlink_temp_archive, zip_path),
    )


@router.get("/{project_id}/master-alignment")
def get_master_alignment(
    project_id: str,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(hydraulic_audit_service.get_project_master_alignment(project))


@router.put("/{project_id}/master-alignment")
def update_master_alignment(
    project_id: str,
    payload: schemas.MasterAlignmentUpdateRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.update_project_master_alignment(
            db,
            project,
            workspace.hash,
            payload.model_dump(),
        )
    )


@router.post("/{project_id}/sectioning/optimize")
def optimize_project_sectioning(
    project_id: str,
    payload: schemas.SectioningOptimizeRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.optimize_project_sectioning(
            project,
            alignment_override=payload.alignment_override,
            pipe_override=payload.pipe_override,
            policy_dict=payload.policy.model_dump() if payload.policy else None,
        )
    )


@router.post("/{project_id}/sectioning/evaluate")
def evaluate_project_sectioning(
    project_id: str,
    payload: schemas.SectioningEvaluateRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.evaluate_project_custom_splits(
            project,
            payload.split_kps,
            alignment_override=payload.alignment_override,
            pipe_override=payload.pipe_override,
            policy_dict=payload.policy.model_dump() if payload.policy else None,
        )
    )


@router.post("/{project_id}/sectioning/commit", status_code=201)
def commit_project_sectioning(
    project_id: str,
    payload: schemas.SectioningEvaluateRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.commit_sectioning_plan(
            db,
            project,
            workspace.hash,
            split_kps=payload.split_kps,
            alignment_override=payload.alignment_override,
            pipe_override=payload.pipe_override,
            policy_dict=payload.policy.model_dump() if payload.policy else None,
        )
    )


@router.get("/{project_id}/hydraulic-audit")
def get_project_hydraulic_audit(
    project_id: str,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.get_project_hydraulic_audit(db, project, workspace.hash)
    )


@router.post("/{project_id}/hydraulic-audit/evaluate")
def evaluate_project_hydraulic_audit(
    project_id: str,
    payload: schemas.HydraulicAuditEvaluateRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> dict:
    project = project_service.get_project(db, project_id, workspace.hash)
    return json_safe(
        hydraulic_audit_service.run_project_hydraulic_audit(
            db,
            project,
            workspace.hash,
            policy_dict=payload.policy.model_dump() if payload.policy else None,
            pipe_override=payload.pipe_override,
            section_overrides=payload.section_overrides,
            persist=payload.persist,
            commit=True,
        )
    )


def _resolve_audit_for_export(
    db: OrmSession,
    project_id: str,
    workspace_hash: str,
    payload: schemas.HydraulicReportExportRequest,
) -> tuple[Any, dict[str, Any], dict[str, str]]:
    from ..core.errors import validation_error

    project = project_service.get_project(db, project_id, workspace_hash)
    if payload.policy or payload.pipe_override or payload.section_overrides:
        audit_res = hydraulic_audit_service.run_project_hydraulic_audit(
            db,
            project,
            workspace_hash,
            policy_dict=payload.policy.model_dump() if payload.policy else None,
            pipe_override=payload.pipe_override,
            section_overrides=payload.section_overrides,
            persist=True,
            commit=True,
        )
    else:
        audit_res = hydraulic_audit_service.get_project_hydraulic_audit(db, project, workspace_hash)

    if not audit_res.get("plan") or not audit_res.get("profile"):
        raise validation_error(
            "Hidrolik rapor üretmek için geçerli test bölümleri ve boru/kot verileri gereklidir.",
            field="hydraulic_audit",
        )
    meta = {
        "contractor_name": payload.contractor_name or project.contractor or "",
        "client_name": payload.client_name or project.client or "BOTAŞ",
        "document_title": payload.document_title or "HİDROSTATİK TEST HİDROLİK KONTROL RAPORU",
        "revision": payload.revision or "Rev.0",
        "report_date": payload.report_date or "",
    }
    return project, audit_res, meta


def _ascii_filename_slug(raw: str | None, fallback: str = "hidrolik") -> str:
    import re
    from urllib.parse import quote

    tr_map = str.maketrans("ÇĞİIÖŞÜçğıiöşü", "CGIIOSUcgiiosu")
    text = (raw or "").translate(tr_map)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._-")[:48]
    _ = quote  # keep available if RFC 5987 needed
    return slug or fallback


@router.post("/{project_id}/hydraulic-audit/export/pdf")
def export_hydraulic_detailed_pdf(
    project_id: str,
    payload: schemas.HydraulicReportExportRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> Response:
    from hidrostatik_test.services.hydraulic_report_export import build_detailed_hydraulic_pdf_bytes

    project, audit_res, meta = _resolve_audit_for_export(db, project_id, workspace.hash, payload)
    pdf_bytes = build_detailed_hydraulic_pdf_bytes(audit_res["profile"], audit_res["plan"], meta)
    safe_slug = _ascii_filename_slug(project.code or project.name)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}_hidrolik_rapor.pdf"'},
    )


@router.post("/{project_id}/hydraulic-audit/export/overview-pdf")
def export_hydraulic_overview_pdf(
    project_id: str,
    payload: schemas.HydraulicReportExportRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> Response:
    from hidrostatik_test.services.hydraulic_report_export import build_overview_pdf_bytes

    project, audit_res, meta = _resolve_audit_for_export(db, project_id, workspace.hash, payload)
    pdf_bytes = build_overview_pdf_bytes(audit_res["profile"], audit_res["plan"], meta)
    safe_slug = _ascii_filename_slug(project.code or project.name)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}_genel_profil_A3.pdf"'},
    )


@router.post("/{project_id}/hydraulic-audit/export/xlsx")
def export_hydraulic_excel(
    project_id: str,
    payload: schemas.HydraulicReportExportRequest,
    db: OrmSession = Depends(get_db),
    workspace: Workspace = Depends(get_workspace),
) -> Response:
    from hidrostatik_test.services.hydraulic_report_export import build_hydraulic_excel_bytes

    project, audit_res, meta = _resolve_audit_for_export(db, project_id, workspace.hash, payload)
    xlsx_bytes = build_hydraulic_excel_bytes(audit_res["profile"], audit_res["plan"], meta)
    safe_slug = _ascii_filename_slug(project.code or project.name)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_slug}_hidrolik_kontrol.xlsx"'
        },
    )


__all__ = ["router"]
