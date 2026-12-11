import { Suspense, lazy, useEffect, useId, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Eye,
  FileScan,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  Layers,
  Loader2,
  Plus,
  Ruler,
  Trash2,
  Upload,
} from "lucide-react";
import { buildScanPreviewSceneData } from "../../../lib/scene";
const PipelineScene = lazy(() => import("../../../components/three/PipelineScene"));
import {
  PipeMaterialParamBar,
  type PipeMaterialParams,
} from "../../projects/PipeMaterialParamBar";
import type { HydraulicAuditResponse } from "../../../lib/types";
import { SectionCard, KpiCard } from "../../../components/ui/Card";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { FieldGrid, NumberField, SelectField, TextField } from "../../../components/ui/Field";
import { InlineNotice } from "../../../components/ui/State";
import {
  useCommitPlanProfile,
  useCreateProject,
  useProjects,
  useSessions,
} from "../../../hooks/queries";
import { api } from "../../../lib/api";
import { PlanProfileQueueList, type PlanProfileQueueItem } from "./PlanProfileQueueList";
import { useAppStore } from "../../../store/useAppStore";
import { formatKp, mergePlanProfileScans, parseKpMeters, pickBestDetectedProjectName } from "../../../lib/kp";
import { num } from "../../../lib/format";
import type {
  DraftSectionItem,
  MasterAlignmentPayload,
  PlanProfileCommitMode,
  PlanProfileMode,
  PlanProfileScanResponse,
} from "../../../lib/types";

function fileKey(file: File): string {
  return `${file.name}::${file.size}::${file.lastModified}`;
}

function strategyLabel(strategy: PlanProfileScanResponse["strategy"]): string {
  if (strategy === "cad_profile") return "CAD Pafta Sınırları";
  if (strategy === "explicit") return "Açık Kesit Tanımları";
  return "Otomatik KP Bölme";
}

export default function PlanProfilePanel() {
  const queryClient = useQueryClient();
  const projectsQuery = useProjects();
  const projects = useMemo(() => projectsQuery.data ?? [], [projectsQuery.data]);

  const activeProjectId = useAppStore((s) => s.projectId);
  const backend = useAppStore((s) => s.backend);
  const setProject = useAppStore((s) => s.setProject);
  const setTab = useAppStore((s) => s.setTab);
  const setSceneScope = useAppStore((s) => s.setSceneScope);
  const setPendingScrollTarget = useAppStore((s) => s.setPendingScrollTarget);
  const pushToast = useAppStore((s) => s.pushToast);

  const createProject = useCreateProject();
  const commitPlanProfile = useCommitPlanProfile();

  const [projectMode, setProjectMode] = useState<"existing" | "new">("existing");
  const [targetProjectId, setTargetProjectId] = useState<string>(activeProjectId ?? "");
  const [showNewProject, setShowNewProject] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [newProjectCode, setNewProjectCode] = useState("");

  const [fileQueue, setFileQueue] = useState<PlanProfileQueueItem[]>([]);
  const [isScanning, setIsScanning] = useState(false);
  const [scanProgressText, setScanProgressText] = useState("");
  const [scannedDoneCount, setScannedDoneCount] = useState(0);
  const [scanElapsedS, setScanElapsedS] = useState(0);
  const scanAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!isScanning) return;
    const started = Date.now();
    setScanElapsedS(0);
    const id = window.setInterval(() => {
      setScanElapsedS(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(id);
  }, [isScanning]);

  useEffect(
    () => () => {
      scanAbortRef.current?.abort();
    },
    [],
  );
  const [profileMode, setProfileMode] = useState<PlanProfileMode>("auto");
  const [commitMode, setCommitMode] = useState<PlanProfileCommitMode>("create_sections");
  const [maxSectionLengthM, setMaxSectionLengthM] = useState<number>(12000);
  const [maxElevDiffM, setMaxElevDiffM] = useState<string>("");
  const [scanResult, setScanResult] = useState<PlanProfileScanResponse | null>(null);
  const [draftRows, setDraftRows] = useState<DraftSectionItem[]>([]);
  const [masterAlignment, setMasterAlignment] = useState<MasterAlignmentPayload | null>(null);
  const [createdCount, setCreatedCount] = useState<number | null>(null);
  const [savedMasterAlignment, setSavedMasterAlignment] = useState(false);
  const [lastHydraulicAudit, setLastHydraulicAudit] = useState<HydraulicAuditResponse | null>(null);
  const [committedProjectId, setCommittedProjectId] = useState<string | null>(null);
  const [exportBusy, setExportBusy] = useState<"pdf" | "xlsx" | null>(null);
  const [showScan3D, setShowScan3D] = useState(true);
  const [pipeParams, setPipeParams] = useState<PipeMaterialParams>({
    outside_diameter_mm: null,
    wall_thickness_mm: null,
    smys_mpa: null,
    material_grade: "",
    design_pressure_bar: null,
    default_location_class: 1,
  });

  const fileInputId = useId();
  const appendInputId = useId();

  const selectedProject = useMemo(
    () => projects.find((p) => p.id === (targetProjectId || activeProjectId)) ?? projects[0] ?? null,
    [projects, targetProjectId, activeProjectId],
  );
  const existingSessionsQuery = useSessions(selectedProject?.id ?? null);
  const existingSessions = existingSessionsQuery.data ?? [];
  const previewSceneData = useMemo(
    () =>
      scanResult
        ? buildScanPreviewSceneData(scanResult, draftRows, masterAlignment, pipeParams)
        : null,
    [scanResult, draftRows, masterAlignment, pipeParams],
  );

  function addFilesToQueue(files: FileList | File[] | null) {
    if (isScanning || !files || files.length === 0) return;
    const incoming = Array.from(files);
    if (incoming.length > 1) {
      incoming.sort((a, b) => a.name.localeCompare(b.name, "tr", { numeric: true }));
    }
    setFileQueue((prev) => {
      const seen = new Set(prev.map((item) => fileKey(item.file)));
      const next = [...prev];
      for (const file of incoming) {
        const key = fileKey(file);
        if (!seen.has(key)) {
          seen.add(key);
          next.push({ id: key, file, status: "pending" });
        }
      }
      return next;
    });
    setCreatedCount(null);
  }

  function removeFileFromQueue(id: string) {
    if (isScanning) return;
    setFileQueue((prev) => prev.filter((item) => item.id !== id));
    setCreatedCount(null);
  }

  function clearQueue() {
    if (isScanning) return;
    setFileQueue([]);
    setScanResult(null);
    setDraftRows([]);
    setMasterAlignment(null);
    setCommitMode("create_sections");
    setCreatedCount(null);
    setSavedMasterAlignment(false);
    setScanProgressText("");
    setScannedDoneCount(0);
  }

  async function runScan() {
    if (fileQueue.length === 0) {
      pushToast("error", "Dosya seçilmedi", "Önce bir veya daha fazla Plan-Profil paftası seçin.");
      return;
    }
    setIsScanning(true);
    setCreatedCount(null);
    setScannedDoneCount(0);
    setScanElapsedS(0);
    scanAbortRef.current?.abort();
    const controller = new AbortController();
    scanAbortRef.current = controller;
    setFileQueue((prev) =>
      prev.map((item) => ({
        ...item,
        status: "pending",
        progress: undefined,
        sectionCount: undefined,
        error: undefined,
      })),
    );

    const elevNum = maxElevDiffM.trim() ? Number(maxElevDiffM) : null;
    const validElev = elevNum && Number.isFinite(elevNum) && elevNum > 0 ? elevNum : null;

    const completedByIndex: Array<PlanProfileScanResponse | undefined> = new Array(fileQueue.length);
    let nextIdx = 0;
    let doneCount = 0;
    const concurrency = Math.min(3, fileQueue.length);

    const runWorker = async () => {
      while (!controller.signal.aborted) {
        const idx = nextIdx;
        nextIdx += 1;
        if (idx >= fileQueue.length) break;
        const item = fileQueue[idx];
        setScanProgressText(
          `Pafta taranıyor (${doneCount + 1} / ${fileQueue.length}) — ${item.file.name}`,
        );
        setFileQueue((prev) =>
          prev.map((entry) => (entry.id === item.id ? { ...entry, status: "scanning" } : entry)),
        );

        try {
          const res = await api.scanPlanProfile(
            {
              file: item.file,
              maxSectionLengthM,
              maxElevationDiffM: validElev,
              profileMode,
              onProgress: (prog) => {
                setFileQueue((prev) =>
                  prev.map((entry) =>
                    entry.id === item.id ? { ...entry, status: "scanning", progress: prog } : entry,
                  ),
                );
              },
            },
            controller.signal,
          );
          completedByIndex[idx] = res;
          setFileQueue((prev) =>
            prev.map((entry) =>
              entry.id === item.id
                ? {
                    ...entry,
                    status: "done",
                    sectionCount: res.draft_sections.length,
                    progress: {
                      stage: "done",
                      percent: 100,
                      detail: "Tamamlandı",
                      pages_done: entry.progress?.pages_total ?? res.page_count ?? 1,
                      pages_total: entry.progress?.pages_total ?? res.page_count ?? 1,
                      engine: entry.progress?.engine ?? null,
                      orientation_deg: entry.progress?.orientation_deg ?? null,
                      elapsed_s: entry.progress?.elapsed_s ?? 0,
                    },
                  }
                : entry,
            ),
          );
        } catch (err) {
          if (controller.signal.aborted) break;
          const msg = err instanceof Error ? err.message : "Tarama hatası";
          setFileQueue((prev) =>
            prev.map((entry) =>
              entry.id === item.id ? { ...entry, status: "error", error: msg } : entry,
            ),
          );
        }
        doneCount += 1;
        setScannedDoneCount(doneCount);
      }
    };

    await Promise.all(Array.from({ length: concurrency }, () => runWorker()));
    const completedScans = completedByIndex.filter(
      (res): res is PlanProfileScanResponse => Boolean(res),
    );

    if (scanAbortRef.current === controller) {
      setIsScanning(false);
    }
    if (controller.signal.aborted) return;

    if (completedScans.length === 0) {
      setScanProgressText("Hiçbir pafta okunamadı.");
      pushToast("error", "Paftalar okunamadı", "Yüklenen paftaların hiçbiri çözümlenemedi.");
      return;
    }

    let targetExisting = projectMode === "existing" ? existingSessions : [];
    const allSim = completedScans.flatMap((s) => s.similar_projects ?? []);
    const exact = allSim.find((p) => p.exact_match || p.similarity >= 0.9);
    const detectedName = pickBestDetectedProjectName(
      completedScans.map((s) => s.detected_project_name),
    );

    if (exact) {
      setProjectMode("existing");
      setTargetProjectId(exact.id);
      setShowNewProject(false);
      if (exact.id !== selectedProject?.id && backend === "online") {
        try {
          const resp = await queryClient.fetchQuery({
            queryKey: ["sessions", exact.id],
            queryFn: async () => (await api.sessions(exact.id)).items,
          });
          targetExisting = resp;
        } catch {
          targetExisting = [];
        }
      }
    } else if (detectedName) {
      setNewProjectName(detectedName);
      if (allSim.length > 0) {
        setProjectMode("existing");
        setTargetProjectId(allSim[0].id);
        setShowNewProject(false);
        if (allSim[0].id !== selectedProject?.id && backend === "online") {
          try {
            const resp = await queryClient.fetchQuery({
              queryKey: ["sessions", allSim[0].id],
              queryFn: async () => (await api.sessions(allSim[0].id)).items,
            });
            targetExisting = resp;
          } catch {
            targetExisting = [];
          }
        }
      } else {
        setProjectMode("new");
        setShowNewProject(true);
        targetExisting = [];
      }
    }

    const {
      mergedScan,
      drafts,
      masterAlignment: mergedAlignment,
    } = mergePlanProfileScans(completedScans, targetExisting, profileMode);
    setScanResult(mergedScan);
    setDraftRows(drafts);
    setMasterAlignment(mergedAlignment);
    setLastHydraulicAudit(null);
    setPipeParams({
      outside_diameter_mm: mergedScan.pipe_meta.outside_diameter_mm ?? null,
      wall_thickness_mm: mergedScan.pipe_meta.wall_thickness_mm ?? null,
      smys_mpa: mergedScan.pipe_meta.smys_mpa ?? null,
      material_grade: mergedScan.pipe_meta.material_grade ?? "",
      design_pressure_bar: mergedScan.pipe_meta.design_pressure_bar ?? null,
      default_location_class: 1,
    });
    const nextCommitMode: PlanProfileCommitMode =
      mergedScan.recommended_commit_mode ?? "create_sections";
    setCommitMode(nextCommitMode);
    setSavedMasterAlignment(false);
    setScanProgressText(
      nextCommitMode === "master_alignment_only"
        ? `${completedScans.length} / ${fileQueue.length} detaylı plan-profil paftası birleştirildi · 1 tam Ana Güzergâh (0 test bölümü) hazır.`
        : `${completedScans.length} / ${fileQueue.length} pafta tarandı · ${drafts.length} test bölümü hazır.`,
    );
    pushToast(
      "success",
      completedScans.length > 1 ? "Paftalar sırayla tarandı" : "Pafta tarandı",
      nextCommitMode === "master_alignment_only"
        ? `${completedScans.length} detaylı plan-profil paftasından Ana Güzergâh Referansı (${mergedScan.elevation_point_count} kot noktası) çıkarıldı.`
        : `${completedScans.length} paftadan toplam ${drafts.length} taslak test bölümü (${strategyLabel(mergedScan.strategy)}) çıkarıldı.`,
    );
  }

  function updateRow(index: number, patch: Partial<DraftSectionItem>) {
    setDraftRows((prev) =>
      prev.map((row, i) => {
        if (i !== index) return row;
        const next = { ...row, ...patch };
        const sm = parseKpMeters(next.start_kp);
        const em = parseKpMeters(next.end_kp);
        if (sm !== null && em !== null) {
          next.start_m = sm;
          next.end_m = em;
          next.length_m = Math.max(0, Math.round((em - sm) * 100) / 100);
          if (
            (patch.start_kp !== undefined || patch.end_kp !== undefined) &&
            em > sm &&
            scanResult?.profile_points &&
            scanResult.profile_points.length >= 2
          ) {
            const globalPts = [...scanResult.profile_points].sort((a, b) => a.station_m - b.station_m);
            const interp = (target: number): number | null => {
              if (target <= globalPts[0].station_m) return globalPts[0].elevation_m;
              const last = globalPts[globalPts.length - 1];
              if (target >= last.station_m) return last.elevation_m;
              for (let k = 1; k < globalPts.length; k += 1) {
                const p0 = globalPts[k - 1];
                const p1 = globalPts[k];
                if (target <= p1.station_m) {
                  const span = p1.station_m - p0.station_m;
                  return span > 1e-6
                    ? p0.elevation_m + ((p1.elevation_m - p0.elevation_m) * (target - p0.station_m)) / span
                    : p1.elevation_m;
                }
              }
              return last.elevation_m;
            };
            const startEl = interp(sm);
            const endEl = interp(em);
            const sliced: Array<{ station_m: number; elevation_m: number }> = [];
            if (startEl !== null) sliced.push({ station_m: 0, elevation_m: Math.round(startEl * 100) / 100 });
            for (const pt of globalPts) {
              if (pt.station_m > sm && pt.station_m < em) {
                sliced.push({
                  station_m: Math.round((pt.station_m - sm) * 100) / 100,
                  elevation_m: Math.round(pt.elevation_m * 100) / 100,
                });
              }
            }
            if (endEl !== null) {
              sliced.push({
                station_m: Math.round((em - sm) * 100) / 100,
                elevation_m: Math.round(endEl * 100) / 100,
              });
            }
            if (sliced.length >= 2) {
              next.profile_points = sliced;
              next.start_elevation_m = sliced[0].elevation_m;
              next.end_elevation_m = sliced[sliced.length - 1].elevation_m;
              next.highest_elevation_m = Math.round(Math.max(...sliced.map((p) => p.elevation_m)) * 10) / 10;
              next.lowest_elevation_m = Math.round(Math.min(...sliced.map((p) => p.elevation_m)) * 10) / 10;
            }
          }
        }
        return next;
      }),
    );
  }

  function addEmptyRow() {
    const last = draftRows[draftRows.length - 1];
    const startKp = last ? last.end_kp : "0+000";
    const sm = parseKpMeters(startKp) ?? 0;
    const em = sm + 5000;
    const endKp = formatKp(em);
    setDraftRows((prev) => [
      ...prev,
      {
        section_no: `BÖLÜM ${prev.length + 1}`,
        start_kp: startKp,
        end_kp: endKp,
        start_m: sm,
        end_m: em,
        length_m: 5000,
        description: `Plan-Profil Taslak Kesit BÖLÜM ${prev.length + 1} (KP ${startKp} – ${endKp})`,
        start_elevation_m: null,
        end_elevation_m: null,
        highest_elevation_m: null,
        lowest_elevation_m: null,
        outside_diameter_mm: scanResult?.pipe_meta.outside_diameter_mm ?? null,
        wall_thickness_mm: scanResult?.pipe_meta.wall_thickness_mm ?? null,
        design_pressure_bar: scanResult?.pipe_meta.design_pressure_bar ?? null,
        material_grade: scanResult?.pipe_meta.material_grade ?? "",
        smys_mpa: scanResult?.pipe_meta.smys_mpa ?? null,
        prev_end_kp: last ? last.end_kp : null,
        continuity_ok: true,
        continuity_note: "Manuel eklendi",
      },
    ]);
  }

  function removeRow(index: number) {
    setDraftRows((prev) => prev.filter((_, i) => i !== index));
  }

  function enrichedDrafts(): DraftSectionItem[] {
    return draftRows.map((row) => ({
      ...row,
      outside_diameter_mm: row.outside_diameter_mm ?? pipeParams.outside_diameter_mm,
      wall_thickness_mm: row.wall_thickness_mm ?? pipeParams.wall_thickness_mm,
      smys_mpa: row.smys_mpa ?? pipeParams.smys_mpa,
      material_grade: row.material_grade || pipeParams.material_grade,
      design_pressure_bar: row.design_pressure_bar ?? pipeParams.design_pressure_bar,
    }));
  }

  function enrichedMasterAlignment(): MasterAlignmentPayload | null {
    if (!masterAlignment) return null;
    return {
      ...masterAlignment,
      pipe_meta: {
        outside_diameter_mm: pipeParams.outside_diameter_mm ?? masterAlignment.pipe_meta.outside_diameter_mm,
        wall_thickness_mm: pipeParams.wall_thickness_mm ?? masterAlignment.pipe_meta.wall_thickness_mm,
        design_pressure_bar: pipeParams.design_pressure_bar ?? masterAlignment.pipe_meta.design_pressure_bar,
        material_grade: pipeParams.material_grade || masterAlignment.pipe_meta.material_grade,
        smys_mpa: pipeParams.smys_mpa ?? masterAlignment.pipe_meta.smys_mpa,
      },
    };
  }

  async function downloadPostCommitReport(kind: "pdf" | "xlsx") {
    const pid = committedProjectId || targetProjectId || selectedProject?.id;
    if (!pid) return;
    setExportBusy(kind);
    try {
      const dl =
        kind === "pdf"
          ? await api.exportHydraulicDetailedPdf(pid, {})
          : await api.exportHydraulicExcel(pid, {});
      const url = URL.createObjectURL(dl.blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = dl.filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      pushToast("error", "Rapor indirilemedi", err instanceof Error ? err.message : "Bilinmeyen hata");
    } finally {
      setExportBusy(null);
    }
  }

  async function handleCreateNewProject() {
    if (!newProjectName.trim()) {
      pushToast("error", "Proje adı gerekli", "Yeni proje için bir ad girin.");
      return;
    }
    if (draftRows.length > 0 || (commitMode === "master_alignment_only" && masterAlignment)) {
      commitPlanProfile.mutate(
        {
          project_id: null,
          project_name: newProjectName.trim(),
          project_code: newProjectCode.trim() || null,
          commit_mode: commitMode,
          sections: commitMode === "master_alignment_only" ? [] : enrichedDrafts(),
          master_alignment: enrichedMasterAlignment(),
        },
        {
          onSuccess: (res) => {
            setCreatedCount(res.created_count + (res.updated_count ?? 0));
            setSavedMasterAlignment(Boolean(res.master_alignment_saved));
            setLastHydraulicAudit(res.hydraulic_audit ?? null);
            setCommittedProjectId(res.project.id);
            setTargetProjectId(res.project.id);
            setProject(res.project);
            setShowNewProject(false);
            setProjectMode("existing");
            setNewProjectName("");
            setNewProjectCode("");
          },
          onError: (err) => {
            pushToast("error", "Kayıt başarısız", err.message);
          },
        },
      );
      return;
    }
    createProject.mutate(
      {
        name: newProjectName.trim(),
        code: newProjectCode.trim(),
        client: "",
        description: fileQueue.length
          ? `Plan-Profil paftalarından oluşturuldu: ${fileQueue.map((item) => item.file.name).join(", ")}`
          : "",
      },
      {
        onSuccess: (created) => {
          setTargetProjectId(created.id);
          setProject(created);
          setShowNewProject(false);
          setProjectMode("existing");
          setNewProjectName("");
          setNewProjectCode("");
          pushToast("success", "Proje oluşturuldu", `${created.name} hedef proje olarak seçildi.`);
        },
        onError: (err) => {
          pushToast("error", "Proje oluşturulamadı", err.message);
        },
      },
    );
  }

  function commitSectionsToProject() {
    if (commitMode === "create_sections" && draftRows.length === 0) {
      pushToast("error", "Kesit yok", "Oluşturulacak en az bir test bölümü olmalıdır.");
      return;
    }
    if (commitMode === "master_alignment_only" && !masterAlignment) {
      pushToast("error", "Referans yok", "Ana güzergâh referansı için en az bir pafta taranmalıdır.");
      return;
    }
    const useNewProject = projectMode === "new" || showNewProject;
    if (useNewProject) {
      if (!newProjectName.trim()) {
        pushToast("error", "Proje adı yok", "Yeni proje oluşturmak için proje adı girin.");
        return;
      }
    } else if (!selectedProject) {
      pushToast("error", "Hedef proje yok", "Önce kayıtlı bir proje seçin veya yeni proje oluşturun.");
      return;
    }

    commitPlanProfile.mutate(
      {
        project_id: useNewProject ? null : selectedProject?.id ?? null,
        project_name: useNewProject ? newProjectName.trim() : null,
        project_code: useNewProject && newProjectCode.trim() ? newProjectCode.trim() : null,
        commit_mode: commitMode,
        sections: commitMode === "master_alignment_only" ? [] : enrichedDrafts(),
        master_alignment: enrichedMasterAlignment(),
      },
      {
        onSuccess: (res) => {
          setCreatedCount(res.created_count + (res.updated_count ?? 0));
          setSavedMasterAlignment(Boolean(res.master_alignment_saved));
          setLastHydraulicAudit(res.hydraulic_audit ?? null);
          setCommittedProjectId(res.project.id);
          setTargetProjectId(res.project.id);
          setProject(res.project);
          setShowNewProject(false);
          setProjectMode("existing");
        },
        onError: (err) => {
          pushToast("error", "Kayıt başarısız", err.message);
        },
      },
    );
  }

  const totalDraftLength = useMemo(
    () => draftRows.reduce((acc, row) => acc + (Number(row.length_m) || 0), 0),
    [draftRows],
  );
  const showSourceColumn = useMemo(
    () => fileQueue.length > 1 || draftRows.some((row) => Boolean(row.source_file)),
    [fileQueue.length, draftRows],
  );

  return (
    <div className="space-y-4">
      <SectionCard
        title="Plan-Profil Paftası Tarama ve Otomatik Bölüm (Section) Üretimi"
        description="AutoCAD / PDF plan-profil paftalarındaki KP ekseni, dikey bölüm sınırları (BÖLÜM 1..N) ve zemin kotlarını okur; her bölümü ayrı paftalarla da gelse sırayla tarayıp hedef projede birleştirir."
        icon={FileScan}
      >
        <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
          {/* Sol: Çoklu dosya yükleme ve tarama parametreleri */}
          <div className="space-y-3">
            <div className="relative">
              <input
                id={fileInputId}
                type="file"
                multiple
                accept=".pdf,.dwg,.dxf,.png,.jpg,.jpeg,.tif,.tiff,.xlsx,.xlsm,.csv,.tsv,.txt,.ncn,.kml,.kmz,.geojson,.gpx,.xml"
                className="visually-hidden"
                onChange={(e) => {
                  addFilesToQueue(e.target.files);
                  e.target.value = "";
                }}
              />
              <label
                htmlFor={fileInputId}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  addFilesToQueue(e.dataTransfer.files);
                }}
                className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--surface-2)] px-4 py-5 text-center transition-colors hover:border-[var(--primary)] hover:bg-[var(--surface-3)] [input:focus-visible+&]:outline [input:focus-visible+&]:outline-2 [input:focus-visible+&]:outline-offset-2 [input:focus-visible+&]:outline-[var(--focus)]"
              >
                <Upload size={22} className="mb-2 text-[var(--primary)]" aria-hidden />
                <span className="text-[13px] font-medium text-[var(--text)]">
                  {fileQueue.length > 0
                    ? `${fileQueue.length} pafta seçildi (sürükleyip bırakarak veya tıklayarak ekleyebilirsiniz)`
                    : "Bir veya birden fazla Plan-Profil paftası (.pdf / .dwg / .dxf) seçin veya sürükleyin"}
                </span>
                <span className="mt-1 text-[11px] text-[var(--text-muted)]">
                  Her test bölümü ayrı paftadaysa tümünü birden veya sırayla ekleyebilirsiniz · dosya başına en fazla 500 MB.
                </span>
              </label>
            </div>

            {fileQueue.length > 0 ? (
              <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold text-[var(--text)]">
                    Tarama Kuyruğu ({fileQueue.length} pafta)
                  </span>
                  <div className="flex items-center gap-2">
                    <div className="relative">
                      <input
                        id={appendInputId}
                        type="file"
                        multiple
                        accept=".pdf,.dwg,.dxf,.png,.jpg,.jpeg,.tif,.tiff,.xlsx,.xlsm,.csv,.tsv,.txt,.ncn,.kml,.kmz,.geojson,.gpx,.xml"
                        className="visually-hidden"
                        disabled={isScanning}
                        onChange={(e) => {
                          addFilesToQueue(e.target.files);
                          e.target.value = "";
                        }}
                      />
                      <label
                        htmlFor={appendInputId}
                        className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-soft)] hover:border-[var(--primary)] hover:text-[var(--text)] [input:focus-visible+&]:outline [input:focus-visible+&]:outline-2 [input:focus-visible+&]:outline-offset-2 [input:focus-visible+&]:outline-[var(--focus)]"
                      >
                        <Plus size={12} aria-hidden />
                        Başka Pafta Ekle
                      </label>
                    </div>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={isScanning}
                      onClick={clearQueue}
                    >
                      Listeyi Temizle
                    </Button>
                  </div>
                </div>

                <PlanProfileQueueList
                  items={fileQueue}
                  isScanning={isScanning}
                  elapsedS={scanElapsedS}
                  progressText={scanProgressText}
                  onRemove={removeFileFromQueue}
                  sectionUnit="bölüm"
                />
              </div>
            ) : null}

            <div className="space-y-1.5">
              <span className="block text-[11px] font-medium text-[var(--text-soft)]">
                Pafta Tipi
              </span>
              <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Pafta Tipi">
                {(
                  [
                    { id: "auto", label: "Otomatik" },
                    { id: "detailed_plan_profile", label: "Detaylı Plan-Profil" },
                    { id: "hydrotest_section_profile", label: "Hidrostatik Test Profili" },
                  ] as const
                ).map((opt) => {
                  const active = profileMode === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      disabled={isScanning}
                      onClick={() => setProfileMode(opt.id)}
                      className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                        active
                          ? "border-[var(--primary)] bg-[var(--primary)]/12 text-[var(--primary)]"
                          : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] hover:border-[var(--primary)]"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
              <p className="text-[10.5px] text-[var(--text-muted)]">
                Detaylı Plan-Profil paftaları Ana Güzergâh Referansı olarak kaydedilir; test raporları yüklendikçe KP ve yükseklikler otomatik doğrulanır.
              </p>
            </div>

            <FieldGrid cols={2}>
              <NumberField
                label="Yedek otomatik bölme sınırı (m)"
                value={maxSectionLengthM}
                onChange={(v) => setMaxSectionLengthM(v ?? 12000)}
                min={500}
                max={25000}
                step={500}
                help="Yalnızca paftada BÖLÜM / kesit sınırları yoksa devreye girer."
              />
              <TextField
                label="Maks. kot farkı sınırı (m, ops.)"
                value={maxElevDiffM}
                onChange={setMaxElevDiffM}
                placeholder="Ör: 150"
                help="Otomatik bölmede statik yük sınırı."
              />
            </FieldGrid>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="lg"
                variant="primary"
                icon={isScanning ? <Loader2 size={15} className="animate-spin" /> : <FileScan size={15} />}
                disabled={fileQueue.length === 0 || isScanning}
                onClick={() => void runScan()}
              >
                {isScanning
                  ? `Taranıyor (${scannedDoneCount}/${fileQueue.length})...`
                  : fileQueue.length > 1
                    ? `${fileQueue.length} Paftayı Sırayla Tara & Birleştir`
                    : "Paftayı Tara & Bölümleri Çıkar"}
              </Button>
            </div>
          </div>

          {/* Sağ: Hedef proje seçimi */}
          <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text)]">
                <Building2 size={14} className="text-[var(--primary)]" />
                Hedef Proje
              </div>
              <Button
                size="sm"
                variant="ghost"
                icon={<Plus size={12} />}
                onClick={() => {
                  if (showNewProject || projectMode === "new") {
                    setShowNewProject(false);
                    setProjectMode("existing");
                  } else {
                    setShowNewProject(true);
                    setProjectMode("new");
                  }
                }}
              >
                {showNewProject || projectMode === "new" ? "Vazgeç" : "Yeni proje"}
              </Button>
            </div>

            {showNewProject || projectMode === "new" ? (
              <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5">
                <TextField
                  label="Proje adı (yeni proje)"
                  value={newProjectName}
                  onChange={setNewProjectName}
                  placeholder="Ör: 10&quot; KAĞIZMAN DGBH"
                />
                <TextField
                  label="Proje kodu (opsiyonel)"
                  value={newProjectCode}
                  onChange={setNewProjectCode}
                  placeholder="Ör: KGZ-01"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={createProject.isPending || commitPlanProfile.isPending}
                    onClick={handleCreateNewProject}
                  >
                    {createProject.isPending || commitPlanProfile.isPending
                      ? "Oluşturuluyor..."
                      : commitMode === "master_alignment_only" && masterAlignment
                        ? "Projeyi + Ana Güzergâhı Oluştur"
                        : draftRows.length > 0
                          ? `Projeyi + ${draftRows.length} Bölümü Oluştur`
                          : "Şimdi Oluştur ve Seç"}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setShowNewProject(false);
                      setProjectMode("existing");
                    }}
                  >
                    Mevcut Projelerden Seç
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-2">
                <SelectField
                  label="Bölümlerin ekleneceği proje"
                  value={selectedProject?.id ?? ""}
                  onChange={(val) => {
                    setProjectMode("existing");
                    setTargetProjectId(val);
                    const found = projects.find((p) => p.id === val);
                    if (found) setProject(found);
                  }}
                  options={
                    projects.length > 0
                      ? projects.map((p) => ({
                          value: p.id,
                          label: `${p.code ? `[${p.code}] ` : ""}${p.name} (${p.section_count} bölüm)`,
                        }))
                      : [{ value: "", label: "Kayıtlı proje bulunamadı — yeni oluşturun" }]
                  }
                />
                {selectedProject &&
                ((commitMode === "master_alignment_only" && Boolean(masterAlignment)) ||
                  (commitMode === "create_sections" && draftRows.length > 0)) ? (
                  <Button
                    size="sm"
                    variant="primary"
                    icon={
                      commitPlanProfile.isPending ? (
                        <Loader2 size={13} className="animate-spin" />
                      ) : (
                        <CheckCircle2 size={13} />
                      )
                    }
                    disabled={commitPlanProfile.isPending}
                    onClick={commitSectionsToProject}
                  >
                    {commitPlanProfile.isPending
                      ? "Kaydediliyor..."
                      : commitMode === "master_alignment_only"
                        ? `${selectedProject.name} Projesine Ana Güzergâhı Kaydet`
                        : `${selectedProject.name} Projesine ${draftRows.length} Bölümü Kaydet`}
                  </Button>
                ) : null}
              </div>
            )}

            {scanResult?.detected_project_name ? (
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5 text-[11px]">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-semibold text-[var(--text)]">
                    Paftadan Okunan Proje:
                  </span>
                  <Badge tone="pass">{scanResult.detected_project_name}</Badge>
                </div>
                {(scanResult.similar_projects ?? []).length > 0 ? (
                  <div className="mt-2 space-y-1">
                    <span className="block text-[10.5px] text-[var(--text-muted)]">
                      %70+ benzer kayıtlı projeler:
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {(scanResult.similar_projects ?? []).map((cand) => (
                        <button
                          key={cand.id}
                          type="button"
                          onClick={() => {
                            setProjectMode("existing");
                            setShowNewProject(false);
                            setTargetProjectId(cand.id);
                          }}
                          className={`rounded-md border px-2 py-0.5 text-[10.5px] font-medium ${
                            projectMode === "existing" && targetProjectId === cand.id
                              ? "border-[var(--primary)] bg-[var(--surface-2)] text-[var(--text)]"
                              : "border-[var(--border)] text-[var(--text-muted)]"
                          }`}
                        >
                          {cand.name} (%{Math.round(cand.similarity_pct)})
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : scanResult ? (
              <InlineNotice tone="warning" title="Paftadan Proje Adı Okunamadı">
                Kayıtlı bir projeyi seçebilir veya “Yeni proje” ile yeni proje adı girerek bölümleri oluşturabilirsiniz.
              </InlineNotice>
            ) : null}

            <p className="text-[11px] leading-relaxed text-[var(--text-muted)]">
              Paftadan çıkarılan her <strong className="text-[var(--text)]">Test Bölümü (Section)</strong>, başlangıç/bitiş KP sınırları, zemin kotları ve her bölüm için <strong className="text-[var(--text)]">11 zorunlu BOTAŞ formu boş şablon slotu</strong> ile birlikte veritabanına kaydedilir.
            </p>
          </div>
        </div>
      </SectionCard>

      {scanResult ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              label="Tarama Yöntemi"
              value={strategyLabel(scanResult.strategy)}
              icon={FileScan}
              tone="info"
              hint={scanResult.extraction_method}
            />
            <KpiCard
              label={commitMode === "master_alignment_only" ? "Ana Güzergâh" : "Tespit Edilen Bölüm"}
              value={commitMode === "master_alignment_only" ? "1 tam hat" : num(draftRows.length, 0)}
              unit={commitMode === "master_alignment_only" ? "" : "section"}
              icon={Layers}
              tone="pass"
              hint={
                commitMode === "master_alignment_only"
                  ? `0 test bölümü · KP ${scanResult.min_kp} → ${scanResult.max_kp}`
                  : `KP ${scanResult.min_kp} → ${scanResult.max_kp}`
              }
            />
            <KpiCard
              label="Toplam Uzunluk"
              value={num(
                commitMode === "master_alignment_only"
                  ? scanResult.total_length_m
                  : totalDraftLength,
                0,
              )}
              unit="m"
              icon={Ruler}
              hint={`${scanResult.station_count} KP istasyonu · ${scanResult.elevation_point_count} kot noktası`}
            />
            <KpiCard
              label="KP Sürekliliği"
              value={scanResult.continuity_ok ? "Tam Zincir" : "Kontrol Gerekli"}
              icon={CheckCircle2}
              tone={scanResult.continuity_ok ? "pass" : "warning"}
              hint={
                scanResult.pipe_meta.outside_diameter_mm
                  ? `Tespit edilen çap: ${num(scanResult.pipe_meta.outside_diameter_mm, 1)} mm`
                  : "Bölüm sınırları ardışık eşleşti"
              }
            />
          </div>

          {scanResult.detected_sheet_kind === "detailed_plan_profile" ? (
            <InlineNotice
              tone="info"
              title="Mod 1: Detaylı Plan-Profil Paftası (Ana Güzergâh Referansı · 0 Test Bölümü)"
            >
              <div className="space-y-2 text-[11.5px]">
                <p>
                  Yüklenen paftalar <strong>Detaylı Plan-Profil</strong> olarak birleştirildi.
                  Başlangıçta test bölümü oluşturulmaz; boru hattının tamamı ({scanResult.min_kp} →{" "}
                  {scanResult.max_kp}) <strong>1 tam 2D/3D güzergâh</strong> olarak kaydedilir.
                  Test raporları yüklendikçe veya manuel bölüm eklendikçe ilgili bölümler otomatik
                  olarak bu tam hattın üzerine işlenir ve KP sınırları doğrulanır.
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    size="sm"
                    variant="primary"
                    icon={
                      commitPlanProfile.isPending ? (
                        <Loader2 size={13} className="animate-spin" />
                      ) : (
                        <CheckCircle2 size={13} />
                      )
                    }
                    disabled={
                      !masterAlignment ||
                      commitPlanProfile.isPending ||
                      ((projectMode === "new" || showNewProject)
                        ? !newProjectName.trim()
                        : !selectedProject)
                    }
                    onClick={commitSectionsToProject}
                  >
                    {commitPlanProfile.isPending
                      ? "Kaydediliyor..."
                      : "Ana Güzergâhı (1 Tam Hat) Kaydet"}
                  </Button>
                </div>
              </div>
            </InlineNotice>
          ) : scanResult.detected_sheet_kind === "hydrotest_section_profile" ? (
            <InlineNotice tone="info" title="Mod 2: Hidrostatik Test Profil Paftası">
              <p className="text-[11.5px]">
                Paftadan çıkarılan {draftRows.length} adet test bölümü ({scanResult.min_kp} →{" "}
                {scanResult.max_kp}), kot profili ve et kalınlığı segmentleri doğrudan bölüm olarak
                oluşturulur; aynı zamanda yüklenen raporlar için Ana Güzergâh Referansı da
                kaydedilir.
              </p>
            </InlineNotice>
          ) : scanResult.strategy === "cad_profile" || scanResult.strategy === "explicit" ? (
            <InlineNotice tone="info" title="Pafta Üzerindeki Gerçek Bölüm Sınırları Okundu">
              <p className="text-[11.5px]">
                Otomatik uzunluk bölmesi kullanılmadı; {draftRows.length} adet test bölümünün başlangıç ve bitiş KP noktaları doğrudan pafta sınırlarından çıkarıldı.
              </p>
            </InlineNotice>
          ) : null}

          {scanResult.warnings.length > 0 ? (
            <InlineNotice tone="warning" title="Tarama Notları">
              <ul className="list-disc pl-4 text-[11.5px]">
                {scanResult.warnings.map((w, idx) => (
                  <li key={`${w}-${idx}`}>{w}</li>
                ))}
              </ul>
            </InlineNotice>
          ) : null}

          <PipeMaterialParamBar
            value={pipeParams}
            onChange={setPipeParams}
            title="Boru & Malzeme Parametreleri (OCR'da Okunamayan Alanları Buradan Girin)"
          />

          {previewSceneData ? (
            <SectionCard
              title="3D Güzergâh & Kesit Önizleme (Anlık)"
              description={
                commitMode === "master_alignment_only"
                  ? "Ana plan-profil güzergâhı veritabanına kaydedilmeden önce anında 3D olarak önizleniyor."
                  : "Çıkarılan test bölümleri hendek kesiti ve %SMYS / bölüm renkleriyle anında 3D olarak önizleniyor."
              }
              icon={Layers}
              action={
                <Button
                  size="sm"
                  variant={showScan3D ? "primary" : "default"}
                  icon={<Eye size={13} />}
                  onClick={() => setShowScan3D((prev) => !prev)}
                >
                  {showScan3D ? "3D Önizlemeyi Gizle" : "3D Önizlemeyi Aç"}
                </Button>
              }
            >
              {showScan3D ? (
                <Suspense
                  fallback={
                    <div className="flex h-[440px] items-center justify-center text-xs text-[var(--text-muted)]">
                      3D önizleme sahnesi yükleniyor...
                    </div>
                  }
                >
                  <PipelineScene
                    data={previewSceneData}
                    mode="overview"
                    heightClassName="h-[460px]"
                    hideDataTable
                  />
                </Suspense>
              ) : null}
            </SectionCard>
          ) : null}

          {createdCount !== null ? (
            <InlineNotice
              tone="success"
              title={
                savedMasterAlignment && createdCount === 0
                  ? "Ana Güzergâh Referansı projeye kaydedildi"
                  : `${createdCount} Test Bölümü (Section) veritabanına kaydedildi`
              }
            >
              {savedMasterAlignment && createdCount === 0 ? (
                <p className="text-[11.5px]">
                  Detaylı plan-profil kotları, yatay kurp koordinatları ve et kalınlığı verileri
                  proje referansı olarak kaydedildi. <strong>Projeler</strong> sayfasındaki{" "}
                  <strong>Profil & Bölümleme Stüdyosu</strong> ile otomatik test bölümleri oluşturabilirsiniz.
                </p>
              ) : null}
              {lastHydraulicAudit?.plan ? (
                <div className="mt-2 rounded-lg border border-slate-200/80 bg-white/80 p-3 text-[11.5px] dark:border-slate-700 dark:bg-slate-900/60">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      Otomatik Hidrolik Kontrol Özeti (NGTL 5007):{" "}
                      {lastHydraulicAudit.plan.feasible_all ? "TÜM BÖLÜMLER UYGUN" : "AŞIM TESPİT EDİLDİ"}
                    </span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      {lastHydraulicAudit.plan.section_count} bölüm · {(lastHydraulicAudit.plan.total_length_m / 1000).toFixed(2)} km ·{" "}
                      {lastHydraulicAudit.plan.total_volume_m3.toFixed(1)} m³ · Net Su: {lastHydraulicAudit.plan.net_water_demand_m3.toFixed(1)} m³
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      icon={exportBusy === "pdf" ? <Loader2 size={13} className="animate-spin" /> : <FileText size={13} />}
                      disabled={exportBusy !== null}
                      onClick={() => void downloadPostCommitReport("pdf")}
                    >
                      Detaylı Hidrolik PDF (A4+A3)
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={exportBusy === "xlsx" ? <Loader2 size={13} className="animate-spin" /> : <FileSpreadsheet size={13} />}
                      disabled={exportBusy !== null}
                      onClick={() => void downloadPostCommitReport("xlsx")}
                    >
                      7 Sekmeli Hidrolik Excel
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setTab("reports")}>
                      Raporlar & Hidrolik Kontrolü Aç
                    </Button>
                  </div>
                </div>
              ) : lastHydraulicAudit?.status === "incomplete_inputs" ? (
                <p className="mt-1 text-[11.5px] text-amber-700 dark:text-amber-300">
                  Hidrolik kontrol için bazı bölümlerde boru/kot bilgisi eksik. Yukarıdaki Boru & Malzeme
                  alanlarını doldurup Raporlar → Hidrolik Kontrol sekmesinden hesaplayabilirsiniz.
                </p>
              ) : null}
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  icon={<Layers size={13} />}
                  onClick={() => {
                    setSceneScope("project");
                    setPendingScrollTarget("sahne-3d");
                    setTab("field");
                  }}
                >
                  Tüm Projeyi 3D Görünümde Aç
                </Button>
                <Button size="sm" variant="ghost" icon={<FolderOpen size={13} />} onClick={() => setTab("projects")}>
                  Projeler & Profil Stüdyosu'nda Aç
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setTab("geometry")}>
                  Geometri & Saha'ya Geç
                </Button>
              </div>
            </InlineNotice>
          ) : null}

          {commitMode === "create_sections" ? (
          <SectionCard
            title="Çıkarılan Test Bölümleri (Düzenlenebilir Taslak)"
            description="Kaydetmeden önce bölüm adlarını, KP sınırlarını veya açıklamaları düzenleyebilirsiniz."
            icon={Layers}
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="ghost" icon={<Plus size={13} />} onClick={addEmptyRow}>
                  Satır Ekle
                </Button>
                <Button
                  size="lg"
                  variant="primary"
                  icon={commitPlanProfile.isPending ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
                  disabled={
                    draftRows.length === 0 ||
                    commitPlanProfile.isPending ||
                    ((projectMode === "new" || showNewProject) ? !newProjectName.trim() : !selectedProject)
                  }
                  onClick={commitSectionsToProject}
                >
                  {commitPlanProfile.isPending
                    ? "Kaydediliyor..."
                    : `${draftRows.length} Bölümü + 11 Form Slotunu Oluştur`}
                </Button>
              </div>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-[var(--border)] text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="py-2 pr-3">Bölüm No</th>
                    <th className="py-2 pr-3">Başlangıç KP</th>
                    <th className="py-2 pr-3">Bitiş KP</th>
                    <th className="py-2 pr-3 text-right">Uzunluk (m)</th>
                    <th className="py-2 pr-3">Kot Aralığı (m)</th>
                    {showSourceColumn ? <th className="py-2 pr-3">Kaynak Pafta</th> : null}
                    <th className="py-2 pr-3">Açıklama</th>
                    <th className="py-2 text-right">İşlem</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {draftRows.map((row, idx) => (
                    <tr key={`${idx}-${row.section_no}`} className="hover:bg-[var(--surface-2)]">
                      <td className="py-2 pr-3">
                        <input
                          type="text"
                          value={row.section_no}
                          aria-label={`Bölüm no satır ${idx + 1}`}
                          autoCorrect="off"
                          autoCapitalize="none"
                          spellCheck={false}
                          onChange={(e) => updateRow(idx, { section_no: e.target.value })}
                          className="w-28 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[12px] font-semibold"
                        />
                      </td>
                      <td className="py-2 pr-3">
                        <input
                          type="text"
                          value={row.start_kp}
                          aria-label={`Başlangıç KP satır ${idx + 1}`}
                          autoCorrect="off"
                          autoCapitalize="none"
                          spellCheck={false}
                          onChange={(e) => updateRow(idx, { start_kp: e.target.value })}
                          className="w-24 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[12px]"
                        />
                      </td>
                      <td className="py-2 pr-3">
                        <input
                          type="text"
                          value={row.end_kp}
                          aria-label={`Bitiş KP satır ${idx + 1}`}
                          autoCorrect="off"
                          autoCapitalize="none"
                          spellCheck={false}
                          onChange={(e) => updateRow(idx, { end_kp: e.target.value })}
                          className="w-24 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[12px]"
                        />
                      </td>
                      <td className="py-2 pr-3 text-right font-mono font-medium">
                        {num(row.length_m, 0)} m
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-[var(--text-muted)]">
                        {row.lowest_elevation_m !== null && row.highest_elevation_m !== null ? (
                          <Badge tone="neutral">
                            {num(row.lowest_elevation_m, 1)} – {num(row.highest_elevation_m, 1)} m
                            {row.profile_points?.length ? ` · ${row.profile_points.length} nokta` : ""}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      {showSourceColumn ? (
                        <td className="max-w-[160px] truncate py-2 pr-3 text-[11px] text-[var(--text-muted)]" title={row.source_file}>
                          {row.source_file || "—"}
                        </td>
                      ) : null}
                      <td className="py-2 pr-3">
                        <input
                          type="text"
                          value={row.description}
                          aria-label={`Açıklama satır ${idx + 1}`}
                          onChange={(e) => updateRow(idx, { description: e.target.value })}
                          className="w-full min-w-[200px] rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-[12px]"
                        />
                      </td>
                      <td className="py-2 text-right">
                        <button
                          type="button"
                          onClick={() => removeRow(idx)}
                          aria-label={`Satır ${idx + 1} (${row.section_no}) sil`}
                          className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger)]"
                          title="Satırı sil"
                        >
                          <Trash2 size={14} aria-hidden />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!(projectMode === "new" || showNewProject) && !selectedProject ? (
              <div className="mt-3 flex items-center gap-2 rounded-lg border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3 py-2 text-[11.5px]">
                <AlertTriangle size={14} className="shrink-0 tone-warning" />
                <span>Kesitleri kaydetmek için sağ üstten bir hedef proje seçin veya yeni proje oluşturun.</span>
              </div>
            ) : null}
          </SectionCard>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
