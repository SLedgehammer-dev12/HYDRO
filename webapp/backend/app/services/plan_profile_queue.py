"""Bounded in-process background queue for heavy plan-profile CAD/PDF scans."""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, BinaryIO

from .. import db as db_module
from ..core.errors import AppError, not_found
from ..core.timeutil import json_safe, utcnow
from . import dossier as dossier_service
from . import plan_profile as plan_profile_service

logger = logging.getLogger("hydro.web.plan_profile_queue")

_MAX_JOBS = 100
_JOB_TTL_SECONDS = 3600


class PlanProfileScanQueue:
    """Thread-pool queue manager for asynchronous plan-profile scanning."""

    def __init__(self, max_workers: int = 4) -> None:
        self._lock = threading.Lock()
        self._max_workers = max(1, min(int(max_workers), 6))
        self._executor: ThreadPoolExecutor | None = None
        self._jobs: dict[str, dict[str, Any]] = {}
        self._futures: dict[str, Future[None]] = {}

    def _ensure_executor_locked(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=self._max_workers,
                thread_name_prefix="hydro-plan-profile",
            )
        return self._executor

    @staticmethod
    def _public_job(record: dict[str, Any]) -> dict[str, Any]:
        prog = dict(record.get("progress") or {})
        started_mono = record.get("_started_mono")
        finished_mono = record.get("_finished_mono")
        if isinstance(started_mono, (int, float)):
            end_mono = (
                finished_mono if isinstance(finished_mono, (int, float)) else time.monotonic()
            )
            prog["elapsed_s"] = round(max(0.0, float(end_mono) - float(started_mono)), 1)
        else:
            prog["elapsed_s"] = 0.0
        return {
            "job_id": record["job_id"],
            "status": record["status"],
            "file_name": record["file_name"],
            "created_at": record["created_at"],
            "started_at": record["started_at"],
            "finished_at": record["finished_at"],
            "progress": prog,
            "result": record["result"],
            "error_code": record["error_code"],
            "error_message": record["error_message"],
            "error_status_code": record["error_status_code"],
        }

    def _prune_jobs_locked(self, now_mono: float) -> None:
        expired = [
            jid
            for jid, rec in self._jobs.items()
            if rec["status"] in {"completed", "failed"}
            and (now_mono - rec["_updated_mono"]) > _JOB_TTL_SECONDS
        ]
        for jid in expired:
            self._jobs.pop(jid, None)
            self._futures.pop(jid, None)

        if len(self._jobs) < _MAX_JOBS:
            return

        finished_oldest = sorted(
            (
                (rec["_updated_mono"], jid)
                for jid, rec in self._jobs.items()
                if rec["status"] in {"completed", "failed"}
            ),
            key=lambda item: item[0],
        )
        for _, jid in finished_oldest:
            if len(self._jobs) < _MAX_JOBS:
                break
            self._jobs.pop(jid, None)
            self._futures.pop(jid, None)

    def enqueue_upload(
        self,
        *,
        workspace_hash: str,
        file_name: str | None,
        stream: BinaryIO,
        max_section_length_m: float = 12_000.0,
        max_elevation_diff_m: float | None = None,
        language: str | None = None,
        profile_mode: str = "auto",
        max_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Validate upload synchronously and enqueue heavy plan-profile parsing."""
        safe_name, ext, tmp_path = plan_profile_service.stage_plan_profile_upload(
            file_name=file_name,
            stream=stream,
            max_bytes=max_bytes,
        )

        job_id = uuid.uuid4().hex
        now_iso = utcnow().isoformat()
        now_mono = time.monotonic()
        record: dict[str, Any] = {
            "job_id": job_id,
            "workspace_hash": workspace_hash,
            "status": "queued",
            "file_name": safe_name,
            "created_at": now_iso,
            "started_at": None,
            "finished_at": None,
            "progress": {
                "stage": "queued",
                "percent": 0,
                "detail": "Kuyrukta bekliyor",
                "pages_done": 0,
                "pages_total": 0,
                "engine": None,
                "orientation_deg": None,
            },
            "result": None,
            "error_code": None,
            "error_message": None,
            "error_status_code": None,
            "_updated_mono": now_mono,
            "_started_mono": None,
            "_finished_mono": None,
            "_tmp_path": tmp_path,
        }

        def _report_progress(
            *,
            stage: str | None = None,
            percent: int | None = None,
            detail: str | None = None,
            pages_done: int | None = None,
            pages_total: int | None = None,
            engine: str | None = None,
            orientation_deg: int | None = None,
        ) -> None:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None or rec["status"] in {"completed", "failed"}:
                    return
                prog = rec["progress"]
                if stage is not None:
                    prog["stage"] = stage
                if percent is not None:
                    clamped = max(0, min(99, int(percent)))
                    prog["percent"] = max(int(prog.get("percent") or 0), clamped)
                if detail is not None:
                    prog["detail"] = detail
                if pages_done is not None:
                    prog["pages_done"] = max(0, int(pages_done))
                if pages_total is not None:
                    prog["pages_total"] = max(0, int(pages_total))
                if engine is not None:
                    prog["engine"] = engine
                if orientation_deg is not None:
                    prog["orientation_deg"] = int(orientation_deg) % 360
                rec["_updated_mono"] = time.monotonic()

        def _worker() -> None:
            start_mono = time.monotonic()
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    rec["status"] = "running"
                    rec["started_at"] = utcnow().isoformat()
                    rec["_started_mono"] = start_mono
                    rec["_updated_mono"] = start_mono
                    rec["progress"].update(
                        {
                            "stage": "prepare",
                            "percent": 5,
                            "detail": "Dosya hazırlanıyor...",
                        }
                    )
            try:
                payload = plan_profile_service.scan_plan_profile_staged_file(
                    tmp_path=tmp_path,
                    safe_name=safe_name,
                    ext=ext,
                    max_section_length_m=max_section_length_m,
                    max_elevation_diff_m=max_elevation_diff_m,
                    language=language,
                    profile_mode=profile_mode,
                    progress_callback=_report_progress,
                    deadline_monotonic=start_mono + 270.0,
                    unlink_staged=False,
                )
                _report_progress(
                    stage="finalize",
                    percent=96,
                    detail="Benzer projeler kontrol ediliyor...",
                )
                session_factory = db_module.get_sessionmaker()
                with session_factory() as wdb:
                    payload["similar_projects"] = dossier_service.find_similar_projects(
                        wdb,
                        workspace_hash,
                        payload.get("detected_project_name"),
                        threshold=0.70,
                    )
                safe_result = json_safe(payload)
                done_mono = time.monotonic()
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is not None:
                        rec["result"] = safe_result
                        rec["status"] = "completed"
                        rec["finished_at"] = utcnow().isoformat()
                        rec["_finished_mono"] = done_mono
                        rec["_updated_mono"] = done_mono
                        prog = rec["progress"]
                        prog["stage"] = "done"
                        prog["percent"] = 100
                        prog["detail"] = "Tamamlandı"
                        if prog.get("pages_total", 0) > 0:
                            prog["pages_done"] = prog["pages_total"]
            except AppError as exc:
                err_mono = time.monotonic()
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is not None:
                        rec["status"] = "failed"
                        rec["error_code"] = exc.code
                        rec["error_message"] = exc.message
                        rec["error_status_code"] = exc.status_code
                        rec["finished_at"] = utcnow().isoformat()
                        rec["_finished_mono"] = err_mono
                        rec["_updated_mono"] = err_mono
                        rec["progress"]["stage"] = "failed"
                        rec["progress"]["detail"] = exc.message
            except Exception:
                logger.warning("Plan-profile async scan failed job_id=%s", job_id, exc_info=True)
                err_mono = time.monotonic()
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is not None:
                        rec["status"] = "failed"
                        rec["error_code"] = "plan_profile_scan_failed"
                        rec["error_message"] = (
                            "Plan-profil taraması sırasında beklenmeyen bir hata oluştu."
                        )
                        rec["error_status_code"] = 500
                        rec["finished_at"] = utcnow().isoformat()
                        rec["_finished_mono"] = err_mono
                        rec["_updated_mono"] = err_mono
                        rec["progress"]["stage"] = "failed"
                        rec["progress"]["detail"] = rec["error_message"]
            finally:
                with self._lock:
                    self._futures.pop(job_id, None)
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        try:
            with self._lock:
                self._prune_jobs_locked(now_mono)
                self._jobs[job_id] = record
                snapshot = self._public_job(record)
                executor = self._ensure_executor_locked()
                self._futures[job_id] = executor.submit(_worker)
        except Exception:
            with self._lock:
                self._jobs.pop(job_id, None)
                self._futures.pop(job_id, None)
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

        return snapshot

    def get_job(self, job_id: str, *, workspace_hash: str) -> dict[str, Any]:
        """Return workspace-scoped public job state or raise 404."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None or record["workspace_hash"] != workspace_hash:
                raise not_found("plan_profile_scan_job", job_id)
            return self._public_job(record)

    def has_active_jobs(self) -> bool:
        """Return True while any plan-profile scan job is queued or running."""
        with self._lock:
            return any(rec.get("status") in ("queued", "running") for rec in self._jobs.values())

    def shutdown(self, *, wait: bool = True) -> None:
        """Shut down the worker pool cleanly."""
        stale_paths: list[str] = []
        with self._lock:
            for job_id, future in list(self._futures.items()):
                if future.cancel():
                    rec = self._jobs.get(job_id)
                    if rec and rec.get("_tmp_path"):
                        stale_paths.append(str(rec["_tmp_path"]))
            executor = self._executor
            self._executor = None
            self._futures.clear()
        for path in stale_paths:
            try:
                os.unlink(path)
            except OSError:
                pass
        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=True)


PLAN_PROFILE_QUEUE = PlanProfileScanQueue()

__all__ = ["PLAN_PROFILE_QUEUE", "PlanProfileScanQueue"]
