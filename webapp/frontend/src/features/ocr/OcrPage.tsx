import { Suspense, lazy, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import {
  AlertTriangle,
  ArrowRight,
  Clipboard,
  Download,
  FileJson,
  FileScan,
  Loader2,
  RefreshCw,
  RotateCcw,
  ScanLine,
  ShieldAlert,
  Square,
  Trash2,
} from "lucide-react";
import Dropzone, { MAX_FILE_BYTES } from "./components/Dropzone";
import SummaryCard from "./components/SummaryCard";
import FieldsTable from "./components/FieldsTable";
import DiscrepanciesTable from "./components/DiscrepanciesTable";
import WarningsPanel from "./components/WarningsPanel";
import MappingPanel from "./components/MappingPanel";
import StatusPanel from "./components/StatusPanel";
import HistoryPanel from "./components/HistoryPanel";
import PlanProfilePanel from "./components/PlanProfilePanel";
import DossierPanel from "./components/DossierPanel";
import ApplyToSessionPanel from "./components/ApplyToSessionPanel";
import OcrProgressPanel from "./components/OcrProgressPanel";
import {
  batchPercent,
  estimateRemainingSeconds,
  formatDuration,
  overallPercent,
  rowPercent,
} from "./ocrProgress";

const PagePreviewDrawer = lazy(() => import("./components/PagePreviewDrawer"));
import { PageHeader } from "../../components/layout/PageHeader";
import { ConfirmDialog } from "../../components/ui/Dialog";
import { useMeta, useOpenSession, useProjects, useSessions } from "../../hooks/queries";
import { api } from "../../lib/api";
import { createEmptyInputs } from "../../lib/mock";
import { toApiInputs } from "../../lib/normalize";
import { useAppStore } from "../../store/useAppStore";
import { flattenReport } from "./fields";
import {
  DEMO_MAPPING_PROFILES,
  DEMO_RESULT,
  SAMPLE_CALCULATED,
} from "./demoData";
import {
  OcrApiError,
  type OcrQueueOverview,
  analyzeOcr,
  applyOcrAnalysis,
  approveOcrAnalysis,
  cancelOcrAnalysis,
  commitOcrDossier,
  currentSessionId,
  getMappingProfile,
  getOcrQueue,
  getOcrStatus,
  isAbortError,
  listAnalyses,
  listMappingProfiles,
  retryOcrAnalysis,
  toOcrApiError,
  waitForAnalysis,
} from "./ocrApi";
import { formatDateTime, formatNumber, shortId } from "./format";
import {
  ANALYSIS_STATUS_LABELS,
  SOURCE_LABELS,
  isBlockingDiscrepancy,
  type ApprovedField,
  type MappingProfile,
  type OcrAnalysisResult,
  type OcrAnalysisSummary,
  type OcrErrorDetail,
  type OcrStatus,
} from "./types";
import {
  type StageKey,
  mapServerStage,
  parseExtractProgress,
  serverStageLabel,
  wait,
} from "./ocrStages";

type Phase = "idle" | "analyzing" | "done" | "error";
type TabKey = "fields" | "discrepancies" | "warnings";
type BatchItemStatus = "pending" | "analyzing" | "succeeded" | "failed" | "cancelled";

interface OcrBatchItem {
  key: string;
  file: File;
  status: BatchItemStatus;
  analysisId?: string;
  result?: OcrAnalysisResult;
  error?: string;
  committedProjectName?: string;
  /** Dosya başına canlı ilerleme (yalnızca analiz sırasında doldurulur). */
  progress?: { percent: number; label: string };
}

const BATCH_STATUS_LABEL: Record<BatchItemStatus, string> = {
  pending: "Bekliyor",
  analyzing: "Analiz ediliyor",
  succeeded: "Tamamlandı",
  failed: "Hata",
  cancelled: "İptal",
};

function getBatchFileKey(target: File): string {
  return `${target.name}:${target.size}:${target.lastModified}`;
}

export default function OcrPage() {
  const [ocrMode, setOcrMode] = useState<"report" | "plan_profile">("report");
  const [files, setFiles] = useState<File[]>([]);
  const [batchItems, setBatchItems] = useState<OcrBatchItem[]>([]);
  const [activeBatchKey, setActiveBatchKey] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const file = files[0] ?? null;

  const [phase, setPhase] = useState<Phase>("idle");
  const [stage, setStage] = useState<StageKey>("upload");
  const [stageNote, setStageNote] = useState<string | null>(null);
  const [pageProgress, setPageProgress] = useState<{ done: number; total: number } | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [ocrMeta, setOcrMeta] = useState<{ engine: string | null; orientationDeg: number | null } | null>(
    null,
  );

  const [result, setResult] = useState<OcrAnalysisResult | null>(null);
  const [resultDemo, setResultDemo] = useState(false);
  const [error, setError] = useState<OcrApiError | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [copiedRequestId, setCopiedRequestId] = useState(false);

  const [useCalculated, setUseCalculated] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [calculatedJson, setCalculatedJson] = useState("");
  const [calculatedError, setCalculatedError] = useState<string | null>(null);
  const [comparisonRequested, setComparisonRequested] = useState(false);

  const [selectedFields, setSelectedFields] = useState<Set<string>>(new Set());
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [tab, setTab] = useState<TabKey>("fields");
  const [previewPage, setPreviewPage] = useState<number | null>(null);

  const [status, setStatus] = useState<OcrStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState(false);
  const [statusErrorDetail, setStatusErrorDetail] = useState<OcrApiError | null>(null);

  const [history, setHistory] = useState<OcrAnalysisSummary[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState(false);
  const [historyDemo, setHistoryDemo] = useState(false);
  const [openingHistoryId, setOpeningHistoryId] = useState<string | null>(null);
  const [retryingHistoryId, setRetryingHistoryId] = useState<string | null>(null);
  const [queueOverview, setQueueOverview] = useState<OcrQueueOverview | null>(null);

  const [profiles, setProfiles] = useState<MappingProfile[]>([]);
  const [profilesLoading, setProfilesLoading] = useState(true);
  const [profilesError, setProfilesError] = useState<string | null>(null);
  const [profilesDemo, setProfilesDemo] = useState(false);
  const [selectedProfileId, setSelectedProfileId] = useState<string | null>(null);
  const [profileDetail, setProfileDetail] = useState<MappingProfile | null>(null);
  const [profileDetailLoading, setProfileDetailLoading] = useState(false);
  const [profileDetailError, setProfileDetailError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const unmountRef = useRef(false);
  const startedAtRef = useRef(0);
  const resultHeadingRef = useRef<HTMLHeadingElement>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const sessionId = useMemo(() => currentSessionId(), []);

  const queryClient = useQueryClient();
  const activeProjectId = useAppStore((s) => s.projectId);
  const activeSessionId = useAppStore((s) => s.sessionId);
  const setStoreProject = useAppStore((s) => s.setProject);
  const setStoreTab = useAppStore((s) => s.setTab);
  const setActiveOcrJob = useAppStore((s) => s.setActiveOcrJob);
  const pushToast = useAppStore((s) => s.pushToast);

  const projectsQuery = useProjects();
  const metaQuery = useMeta();
  const projects = useMemo(() => projectsQuery.data ?? [], [projectsQuery.data]);
  const [applyMode, setApplyMode] = useState<"existing" | "new">("existing");
  const [applyProjectId, setApplyProjectId] = useState<string>("");
  const [applySessionId, setApplySessionId] = useState<string>("");
  const [newApplyProjectName, setNewApplyProjectName] = useState<string>("");
  const [newApplySectionNo, setNewApplySectionNo] = useState<string>("BÖLÜM 1");
  const [overwriteExisting, setOverwriteExisting] = useState(false);
  const [approvedKeys, setApprovedKeys] = useState<Set<string>>(new Set());
  const [approving, setApproving] = useState(false);
  const [applying, setApplying] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [appliedSessionId, setAppliedSessionId] = useState<string | null>(null);
  const [batchCommitting, setBatchCommitting] = useState(false);
  const [batchCommitError, setBatchCommitError] = useState<string | null>(null);
  const [batchCommitTargetProjectId, setBatchCommitTargetProjectId] = useState<string>("");
  const [batchCommitNewProjectName, setBatchCommitNewProjectName] = useState<string>("");
  const [batchCommitOverwrite, setBatchCommitOverwrite] = useState(false);

  const targetSessionsQuery = useSessions(
    applyMode === "existing" && applyProjectId ? applyProjectId : null,
  );
  const targetSessions = useMemo(
    () => targetSessionsQuery.data ?? [],
    [targetSessionsQuery.data],
  );
  const openSession = useOpenSession();

  useEffect(() => {
    if (applyMode !== "existing") return;
    if (!applyProjectId && projects.length > 0) {
      const preferred =
        activeProjectId && projects.some((p) => p.id === activeProjectId)
          ? activeProjectId
          : projects[0].id;
      setApplyProjectId(preferred);
    } else if (projects.length === 0) {
      setApplyMode("new");
    }
  }, [applyMode, applyProjectId, activeProjectId, projects]);

  useEffect(() => {
    if (applyMode !== "existing" || !applyProjectId) return;
    if (applySessionId === "__NEW__") return;
    if (targetSessions.length === 0) {
      setApplySessionId("__NEW__");
      return;
    }
    if (!applySessionId || !targetSessions.some((s) => s.id === applySessionId)) {
      const preferred =
        activeSessionId && targetSessions.some((s) => s.id === activeSessionId)
          ? activeSessionId
          : targetSessions[0].id;
      setApplySessionId(preferred);
    }
  }, [applyMode, applyProjectId, applySessionId, targetSessions, activeSessionId]);

  const demoMode = import.meta.env.VITE_DEMO_MODE === "true";
  const calcToggleId = useId();
  const selectedProfile = useMemo(
    () => profiles.find((profile) => profile.id === selectedProfileId) ?? null,
    [profiles, selectedProfileId],
  );

  const fields = useMemo(() => flattenReport(result?.report), [result]);
  const lowThreshold = status?.thresholds?.low_confidence ?? 0.6;
  const criticalThreshold = status?.thresholds?.critical_confidence ?? 0.4;
  const pendingLowConfidence = useMemo(
    () =>
      fields.filter(
        (item) => item.field.confidence < lowThreshold && !selectedFields.has(item.descriptor.key),
      ),
    [fields, selectedFields, lowThreshold],
  );
  const editedCount = Object.keys(edits).length;
  const allSelected = fields.length > 0 && selectedFields.size === fields.length;

  const loadStatus = useCallback(async (refresh = false) => {
    setStatusLoading(true);
    try {
      const data = await getOcrStatus(undefined, refresh);
      setStatus(data);
      setStatusError(false);
      setStatusErrorDetail(null);
    } catch (caught) {
      setStatus(null);
      setStatusError(true);
      setStatusErrorDetail(toOcrApiError(caught));
    } finally {
      setStatusLoading(false);
    }
  }, []);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const [data, queueData] = await Promise.all([
        listAnalyses({ limit: 20 }),
        getOcrQueue().catch(() => null),
      ]);
      setHistory(data.items);
      if (queueData) setQueueOverview(queueData);
      setHistoryDemo(false);
      setHistoryError(false);
    } catch {
      setHistory([]);
      setHistoryDemo(false);
      setHistoryError(true);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  const loadProfiles = useCallback(async () => {
    setProfilesLoading(true);
    try {
      const data = await listMappingProfiles();
      if (data.items.length > 0) {
        setProfiles(data.items);
        setProfilesDemo(false);
        setProfilesError(null);
        setSelectedProfileId((current) => {
          if (current && data.items.some((item) => item.id === current)) return current;
          return data.items.find((item) => item.is_default)?.id ?? data.items[0].id;
        });
      } else {
        setProfiles(DEMO_MAPPING_PROFILES);
        setProfilesDemo(true);
        setProfilesError(null);
        setSelectedProfileId((current) => current ?? DEMO_MAPPING_PROFILES[0].id);
      }
    } catch {
      setProfiles(DEMO_MAPPING_PROFILES);
      setProfilesDemo(true);
      setProfilesError("Sunucu eşleme profilleri okunamadı; standart şablon kullanılıyor.");
      setSelectedProfileId((current) => current ?? DEMO_MAPPING_PROFILES[0].id);
    } finally {
      setProfilesLoading(false);
    }
  }, []);

  useEffect(() => {
    unmountRef.current = false;
    void loadStatus();
    void loadHistory();
    void loadProfiles();
    return () => {
      unmountRef.current = true;
      abortRef.current?.abort();
    };
  }, [loadStatus, loadHistory, loadProfiles]);

  useEffect(() => {
    if (phase !== "analyzing") return;
    const timer = window.setInterval(() => {
      setElapsed(Math.max(0, Math.floor((Date.now() - startedAtRef.current) / 1000)));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [phase]);

  useEffect(() => {
    if (phase !== "error") return;
    const timer = window.setTimeout(() => errorRef.current?.focus(), 40);
    return () => window.clearTimeout(timer);
  }, [phase]);

  useEffect(() => {
    const selected = profiles.find((profile) => profile.id === selectedProfileId) ?? null;
    if (!selected) {
      setProfileDetail(null);
      setProfileDetailError(null);
      setProfileDetailLoading(false);
      return;
    }
    if (selected.mapping || profilesDemo) {
      setProfileDetail(selected);
      setProfileDetailError(null);
      setProfileDetailLoading(false);
      return;
    }
    const controller = new AbortController();
    let cancelled = false;
    setProfileDetailLoading(true);
    setProfileDetailError(null);
    getMappingProfile(selected.id, controller.signal)
      .then((detail) => {
        if (!cancelled) setProfileDetail(detail);
      })
      .catch((caught) => {
        if (cancelled || isAbortError(caught)) return;
        setProfileDetail(selected);
        setProfileDetailError(
          "Profil tanımı yüklenemedi; alan listesi varsayılan etiketlerle gösteriliyor.",
        );
      })
      .finally(() => {
        if (!cancelled) setProfileDetailLoading(false);
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [profiles, profilesDemo, selectedProfileId]);

  const applyResult = (analysis: OcrAnalysisResult, demo: boolean, keepAnalyzing = false) => {
    const flattened = flattenReport(analysis.report);
    setResult(analysis);
    setResultDemo(demo);
    if (!keepAnalyzing) {
      setPhase("done");
      setStageNote(null);
      setPageProgress(null);
    }
    setError(null);
    setEdits({});
    setSelectedFields(
      new Set(
        flattened
          .filter((item) => item.field.confidence >= lowThreshold)
          .map((item) => item.descriptor.key),
      ),
    );
    setApprovedKeys(new Set(Object.keys(analysis.approved_fields ?? {})));
    setActionError(null);
    setAppliedSessionId(null);
    const secVal = analysis.report?.section_id?.value;
    if (secVal) setNewApplySectionNo(String(secVal));
    if (analysis.dossier?.detected_project_name) {
      setNewApplyProjectName(analysis.dossier.detected_project_name);
    }
    const nextTab: TabKey = (analysis.discrepancies ?? []).some(isBlockingDiscrepancy)
      ? "discrepancies"
      : "fields";
    setTab(nextTab);
    setComparisonRequested((analysis.discrepancies ?? []).length > 0);
    if (!keepAnalyzing) {
      window.setTimeout(() => resultHeadingRef.current?.focus(), 40);
    }
  };

  const runDemo = async (signal: AbortSignal) => {
    setStage("upload");
    setStageNote("Dosya okunuyor (yerel)...");
    await wait(500, signal);
    setStage("extract");
    setStageNote("Metin katmanı çıkarılıyor...");
    await wait(950, signal);
    setStage("parse");
    setStageNote("Alan etiketleri eşleniyor...");
    await wait(800, signal);
    setStage("compare");
    setStageNote("Toleranslar kontrol ediliyor...");
    await wait(650, signal);
    applyResult(DEMO_RESULT, true);
  };

  const readCalculatedPayload = (): {
    value: Record<string, unknown> | null;
    error: string | null;
  } => {
    if (!useCalculated) return { value: null, error: null };
    const raw = calculatedJson.trim();
    if (!raw) return { value: null, error: null };
    try {
      const parsed: unknown = JSON.parse(raw);
      if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        return {
          value: null,
          error:
            "Kök değer bir JSON nesnesi olmalı: { \"test_pressure_bar\": 80.0, ... } gibi.",
        };
      }
      return { value: parsed as Record<string, unknown>, error: null };
    } catch (caught) {
      return {
        value: null,
        error: `JSON okunamadı: ${caught instanceof Error ? caught.message : "geçersiz sözdizimi"}`,
      };
    }
  };

  const showFailure = (detail: OcrErrorDetail | null | undefined, fallback: string) => {
    setError(
      new OcrApiError({
        code: detail?.code ?? "ocr_error",
        message: detail?.message ?? fallback,
        details: detail?.detail ? { detail: detail.detail } : {},
        status: 200,
      }),
    );
    setPhase("error");
  };

  const runAnalysis = async (force = false) => {
    if (files.length === 0) {
      setFileError("Analiz için önce bir dosya seçin.");
      return;
    }
    const parsed = readCalculatedPayload();
    if (parsed.error) {
      setCalculatedError(parsed.error);
      return;
    }
    setCalculatedError(null);
    setFileError(null);
    setResult(null);
    setResultDemo(false);
    setError(null);
    setEdits({});
    setPhase("analyzing");
    setStage("upload");
    setPageProgress(null);
    setOcrMeta(null);
    setStageNote(demoMode ? "Sunucu kapalı; yerel ön kontrol yürütülüyor." : null);
    setElapsed(0);
    startedAtRef.current = Date.now();
    const controller = new AbortController();
    abortRef.current = controller;

    if (files.length === 1) {
      const targetFile = files[0];
      setBatchItems([]);
      setActiveBatchKey(null);
      try {
        if (demoMode) {
          await runDemo(controller.signal);
          return;
        }
        const job = await analyzeOcr(
          {
            file: targetFile,
            calculated: parsed.value,
            mappingProfileId: profilesDemo ? null : selectedProfileId,
            sessionId,
            force,
          },
          controller.signal,
        );
        setJobId(job.analysis_id);
        setActiveOcrJob({
          id: job.analysis_id,
          fileName: targetFile.name,
          stage: job.status === "queued" ? "Kuyrukta" : "Analiz ediliyor",
        });
        setStage("extract");
        setStageNote(
          job.reused
            ? "Aynı dosya daha önce yüklenmiş; mevcut analiz yeniden kullanılıyor."
            : job.estimated_wait_s
              ? `Tahmini bekleme: ${formatNumber(job.estimated_wait_s, 0)} sn.`
              : "Sunucu analizi başlattı.",
        );
        const serverTimeoutS = metaQuery.data?.limits?.ocr_timeout_s ?? 600;
        const final = await waitForAnalysis(job.analysis_id, {
          signal: controller.signal,
          timeoutMs: (serverTimeoutS + 30) * 1000,
          onProgress: (info) => {
            const parsedProgress = parseExtractProgress(
              info.stage,
              info.pages_done,
              info.pages_total,
            );
            if (parsedProgress) {
              setPageProgress(parsedProgress);
            }
            if (info.engine || typeof info.orientation_deg === "number") {
              setOcrMeta({
                engine: info.engine ?? null,
                orientationDeg: info.orientation_deg ?? null,
              });
            }
            const pageSuffix = parsedProgress
              ? ` · Sayfa ${parsedProgress.done} / ${parsedProgress.total}`
              : "";
            const label =
              info.status === "queued"
                ? "Kuyrukta"
                : `${serverStageLabel(info.stage)}${pageSuffix}`;
            setActiveOcrJob({
              id: job.analysis_id,
              fileName: targetFile.name,
              stage: label,
            });
            setStage(mapServerStage(info.stage));
            setStageNote(
              info.status === "queued"
                ? "Kuyrukta; önceki analiz bitince başlayacak."
                : `Sunucu aşaması: ${serverStageLabel(info.stage)}${pageSuffix}`,
            );
          },
        });
        setActiveOcrJob(null);
        if (final.status === "succeeded") {
          applyResult({ ...final, reused: Boolean(job.reused) }, false);
          if (statusError) {
            void loadStatus();
          }
        } else if (final.status === "failed") {
          showFailure(final.error, "Analiz tamamlanamadı; sunucu hata ayrıntısı göndermedi.");
        } else if (final.status === "cancelled") {
          setPhase("idle");
          setStageNote("Analiz iptal edildi.");
        }
      } catch (caught) {
        if (isAbortError(caught) || controller.signal.aborted) {
          if (!unmountRef.current) {
            setActiveOcrJob(null);
            setPhase("idle");
            setStageNote("Analiz iptal edildi.");
          }
        } else {
          setActiveOcrJob(null);
          setError(toOcrApiError(caught));
          setPhase("error");
        }
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        setJobId(null);
        setElapsed(0);
      }
      return;
    }

    const initialQueue: OcrBatchItem[] = files.map((item) => ({
      key: getBatchFileKey(item),
      file: item,
      status: "pending",
    }));
    setBatchItems(initialQueue);
    setActiveBatchKey(null);

    let firstShown = false;
    let succeededCount = 0;
    let failedCount = 0;
    let lastError: OcrApiError | null = null;
    const serverTimeoutS = metaQuery.data?.limits?.ocr_timeout_s ?? 600;

    try {
      for (let idx = 0; idx < initialQueue.length; idx += 1) {
        if (controller.signal.aborted) {
          setBatchItems((prev) =>
            prev.map((entry) =>
              entry.status === "pending" || entry.status === "analyzing"
                ? { ...entry, status: "cancelled" }
                : entry,
            ),
          );
          break;
        }
        const entry = initialQueue[idx];
        setBatchItems((prev) =>
          prev.map((item) => (item.key === entry.key ? { ...item, status: "analyzing" } : item)),
        );
        setStage("upload");
        setPageProgress(null);
        setOcrMeta(null);
        setStageNote(`Dosya ${idx + 1} / ${initialQueue.length}: ${entry.file.name} gönderiliyor…`);

        try {
          if (demoMode) {
            await wait(350, controller.signal);
            const demoCopy: OcrAnalysisResult = {
              ...DEMO_RESULT,
              id: `demo-${idx + 1}`,
            };
            succeededCount += 1;
            setBatchItems((prev) =>
              prev.map((item) =>
                item.key === entry.key
                  ? { ...item, status: "succeeded", analysisId: demoCopy.id, result: demoCopy }
                  : item,
              ),
            );
            if (!firstShown) {
              firstShown = true;
              applyResult(demoCopy, true, true);
              setActiveBatchKey(entry.key);
            }
            continue;
          }

          const job = await analyzeOcr(
            {
              file: entry.file,
              calculated: parsed.value,
              mappingProfileId: profilesDemo ? null : selectedProfileId,
              sessionId,
              force,
            },
            controller.signal,
          );
          setJobId(job.analysis_id);
          setActiveOcrJob({
            id: job.analysis_id,
            fileName: `${idx + 1}/${initialQueue.length} · ${entry.file.name}`,
            stage: job.status === "queued" ? "Kuyrukta" : "Analiz ediliyor",
          });
          setStage("extract");
          setStageNote(
            job.reused
              ? `Dosya ${idx + 1} / ${initialQueue.length}: mevcut analiz yeniden kullanılıyor.`
              : `Dosya ${idx + 1} / ${initialQueue.length}: ${entry.file.name} okunuyor…`,
          );

          const final = await waitForAnalysis(job.analysis_id, {
            signal: controller.signal,
            timeoutMs: (serverTimeoutS + 30) * 1000,
            onProgress: (info) => {
              const parsedProgress = parseExtractProgress(
                info.stage,
                info.pages_done,
                info.pages_total,
              );
              if (parsedProgress) setPageProgress(parsedProgress);
              if (info.engine || typeof info.orientation_deg === "number") {
                setOcrMeta({
                  engine: info.engine ?? null,
                  orientationDeg: info.orientation_deg ?? null,
                });
              }
              const pageSuffix = parsedProgress
                ? ` · Sayfa ${parsedProgress.done} / ${parsedProgress.total}`
                : "";
              const label =
                info.status === "queued"
                  ? "Kuyrukta"
                  : `${serverStageLabel(info.stage)}${pageSuffix}`;
              const itemPercent =
                info.status === "queued"
                  ? 0
                  : overallPercent(mapServerStage(info.stage), parsedProgress);
              setBatchItems((prev) =>
                prev.map((item) =>
                  item.key === entry.key && item.status === "analyzing"
                    ? {
                        ...item,
                        progress: {
                          percent: Math.max(item.progress?.percent ?? 0, itemPercent),
                          label,
                        },
                      }
                    : item,
                ),
              );
              setActiveOcrJob({
                id: job.analysis_id,
                fileName: `${idx + 1}/${initialQueue.length} · ${entry.file.name}`,
                stage: label,
              });
              setStage(mapServerStage(info.stage));
              setStageNote(
                `Dosya ${idx + 1} / ${initialQueue.length} (${entry.file.name}): ${label}`,
              );
            },
          });

          if (final.status === "succeeded") {
            const enriched = { ...final, reused: Boolean(job.reused) };
            succeededCount += 1;
            setBatchItems((prev) =>
              prev.map((item) =>
                item.key === entry.key
                  ? { ...item, status: "succeeded", analysisId: job.analysis_id, result: enriched }
                  : item,
              ),
            );
            if (!firstShown) {
              firstShown = true;
              applyResult(enriched, false, true);
              setActiveBatchKey(entry.key);
              const detected = enriched.dossier?.detected_project_name?.trim() || "";
              const simProj =
                enriched.dossier?.similar_projects?.find((p) => p.exact_match || p.similarity >= 0.9) ??
                enriched.dossier?.similar_projects?.[0];
              if (simProj) {
                setBatchCommitTargetProjectId(simProj.id);
              } else {
                setBatchCommitTargetProjectId("__NEW__");
              }
              if (detected) {
                setBatchCommitNewProjectName(detected);
              }
            }
          } else if (final.status === "cancelled") {
            setBatchItems((prev) =>
              prev.map((item) =>
                item.key === entry.key || item.status === "pending"
                  ? { ...item, status: "cancelled" }
                  : item,
              ),
            );
            break;
          } else {
            const errMsg = final.error?.message ?? "Analiz tamamlanamadı.";
            failedCount += 1;
            lastError = new OcrApiError({
              code: final.error?.code ?? "ocr_error",
              message: errMsg,
              details: final.error?.detail ? { detail: final.error.detail } : {},
              status: 200,
            });
            setBatchItems((prev) =>
              prev.map((item) =>
                item.key === entry.key ? { ...item, status: "failed", error: errMsg } : item,
              ),
            );
          }
        } catch (caught) {
          if (isAbortError(caught) || controller.signal.aborted) {
            setBatchItems((prev) =>
              prev.map((item) =>
                item.key === entry.key || item.status === "pending"
                  ? { ...item, status: "cancelled" }
                  : item,
              ),
            );
            throw caught;
          }
          const apiErr = toOcrApiError(caught);
          failedCount += 1;
          lastError = apiErr;
          setBatchItems((prev) =>
            prev.map((item) =>
              item.key === entry.key ? { ...item, status: "failed", error: apiErr.message } : item,
            ),
          );
        }
      }

      setActiveOcrJob(null);
      if (controller.signal.aborted) {
        if (!unmountRef.current) {
          setPhase("idle");
          setStageNote("Toplu analiz iptal edildi.");
        }
      } else if (firstShown) {
        setPhase("done");
        setStageNote(null);
        setPageProgress(null);
        if (failedCount > 0) {
          pushToast(
            "warning",
            "Toplu Analiz Kısmen Tamamlandı",
            `${succeededCount} dosya tamamlandı, ${failedCount} dosya hata verdi.`,
          );
        } else {
          pushToast(
            "success",
            "Toplu Analiz Tamamlandı",
            `${succeededCount} test raporu başarıyla okundu.`,
          );
        }
      } else {
        setError(
          lastError ??
            new OcrApiError({
              code: "ocr_batch_error",
              message: "Toplu analizde hiçbir dosya tamamlanamadı.",
              details: {},
              status: 200,
            }),
        );
        setPhase("error");
      }
      if (!demoMode) {
        void loadHistory();
        if (statusError) void loadStatus();
      }
    } catch (caught) {
      setActiveOcrJob(null);
      if (isAbortError(caught) || controller.signal.aborted) {
        if (!unmountRef.current) {
          setPhase("idle");
          setStageNote("Toplu analiz iptal edildi.");
        }
      } else {
        setError(toOcrApiError(caught));
        setPhase("error");
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setJobId(null);
      setElapsed(0);
    }
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    if (jobId) {
      void cancelOcrAnalysis(jobId).catch(() => undefined);
    }
    setBatchItems((prev) =>
      prev.map((item) =>
        item.status === "pending" || item.status === "analyzing"
          ? { ...item, status: "cancelled" }
          : item,
      ),
    );
    setActiveOcrJob(null);
    setPhase("idle");
    setStageNote("Analiz iptal edildi.");
  };

  const openHistoryItem = async (item: OcrAnalysisSummary) => {
    if (phase === "analyzing") return;
    if (historyDemo || item.id.startsWith("demo")) {
      applyResult({ ...DEMO_RESULT, id: item.id }, true);
      return;
    }
    setOpeningHistoryId(item.id);
    setError(null);
    setResult(null);
    setResultDemo(false);
    setEdits({});
    setPhase("analyzing");
    setStage(mapServerStage(item.status));
    setStageNote("Geçmiş analiz yükleniyor…");
    setElapsed(0);
    startedAtRef.current = Date.now();
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const final = await waitForAnalysis(item.id, {
        signal: controller.signal,
        onProgress: (info) => {
          setStage(mapServerStage(info.stage));
          setStageNote(`Sunucu aşaması: ${serverStageLabel(info.stage)}`);
        },
      });
      if (final.status === "succeeded") {
        applyResult(final, false);
      } else if (final.status === "failed") {
        showFailure(final.error, "Geçmiş analiz başarısız; hata ayrıntısı yok.");
      } else if (final.status === "cancelled") {
        setPhase("idle");
        setStageNote("Bu analiz iptal edilmiş.");
      }
    } catch (caught) {
      if (isAbortError(caught) || controller.signal.aborted) {
        setPhase("idle");
      } else {
        setError(toOcrApiError(caught));
        setPhase("error");
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setOpeningHistoryId(null);
      setElapsed(0);
    }
  };

  const retryHistoryItem = async (item: OcrAnalysisSummary) => {
    if (phase === "analyzing" || historyDemo || item.id.startsWith("demo")) return;
    setRetryingHistoryId(item.id);
    setError(null);
    setResult(null);
    setResultDemo(false);
    setEdits({});
    setPhase("analyzing");
    setStage("extract");
    setStageNote("Başarısız analiz yeniden kuyruğa alınıyor…");
    setElapsed(0);
    startedAtRef.current = Date.now();
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const job = await retryOcrAnalysis(item.id, controller.signal);
      setJobId(job.analysis_id);
      setActiveOcrJob({
        id: job.analysis_id,
        fileName: item.id.slice(0, 10),
        stage: "Kuyrukta",
      });
      const serverTimeoutS = metaQuery.data?.limits?.ocr_timeout_s ?? 600;
      const final = await waitForAnalysis(job.analysis_id, {
        signal: controller.signal,
        timeoutMs: (serverTimeoutS + 30) * 1000,
        onProgress: (info) => {
          setStage(mapServerStage(info.stage));
          setStageNote(`Sunucu aşaması: ${serverStageLabel(info.stage)}`);
        },
      });
      setActiveOcrJob(null);
      if (final.status === "succeeded") {
        applyResult(final, false);
        void loadHistory();
      } else if (final.status === "failed") {
        showFailure(final.error, "Yeniden denenen analiz başarısız oldu.");
        void loadHistory();
      } else if (final.status === "cancelled") {
        setPhase("idle");
        setStageNote("Analiz iptal edildi.");
        void loadHistory();
      }
    } catch (caught) {
      setActiveOcrJob(null);
      if (isAbortError(caught) || controller.signal.aborted) {
        if (!unmountRef.current) setPhase("idle");
      } else {
        setError(toOcrApiError(caught));
        setPhase("error");
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setJobId(null);
      setRetryingHistoryId(null);
      setElapsed(0);
    }
  };

  const resetAll = () => {
    if (abortRef.current) {
      abortRef.current.abort();
      if (jobId) void cancelOcrAnalysis(jobId).catch(() => undefined);
    }
    setFiles([]);
    setBatchItems([]);
    setActiveBatchKey(null);
    setBatchCommitError(null);
    setFileError(null);
    setResult(null);
    setResultDemo(false);
    setError(null);
    setEdits({});
    setSelectedFields(new Set());
    setPhase("idle");
    setStage("upload");
    setStageNote(null);
    setElapsed(0);
    setJobId(null);
    setTab("fields");
    setComparisonRequested(false);
  };

  const downloadJson = () => {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `ocr-${shortId(result.id).replace("…", "")}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  const copyRequestId = async () => {
    if (!error?.requestId) return;
    try {
      await navigator.clipboard.writeText(error.requestId);
      setCopiedRequestId(true);
      window.setTimeout(() => setCopiedRequestId(false), 2500);
    } catch {
      setCopiedRequestId(false);
    }
  };

  const toggleField = (key: string, checked: boolean) => {
    setSelectedFields((previous) => {
      const next = new Set(previous);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  };

  const editField = (key: string, value: string | null) => {
    setEdits((previous) => {
      const next = { ...previous };
      if (value === null) delete next[key];
      else next[key] = value;
      return next;
    });
  };

  const tabs = [
    { key: "fields" as TabKey, label: "Alanlar", count: fields.length },
    {
      key: "discrepancies" as TabKey,
      label: "Uyuşmazlıklar",
      count: result?.discrepancies?.length ?? 0,
    },
    {
      key: "warnings" as TabKey,
      label: "Uyarılar",
      count: (result?.warnings?.length ?? 0) + (result?.issues?.length ?? 0),
    },
  ];

  const activeBatchFile = batchItems.find((item) => item.status === "analyzing") ?? null;
  const queuePercent = batchPercent(batchItems);
  const queueRemaining =
    phase === "analyzing" ? estimateRemainingSeconds(elapsed, queuePercent) : null;

  const analyzeDisabledReason = !file
    ? "Analiz için önce bir dosya seçin."
    : phase === "analyzing"
      ? "Analiz sürüyor; bitmesini bekleyin veya iptal edin."
      : calculatedError
        ? "Hesaplanan değer JSON'unu düzeltin."
        : null;

  const approveDisabledReason = !result
    ? "Önce analiz tamamlanmalıdır."
    : selectedFields.size === 0
      ? "Onaylamak için en az bir alan seçin."
      : null;

  const canApplyToSession =
    Boolean(result) &&
    !resultDemo &&
    approvedKeys.size > 0 &&
    !applying &&
    (applyMode === "new"
      ? newApplyProjectName.trim().length > 0
      : Boolean(applyProjectId));

  const handleApproveSelected = async () => {
    if (!result || selectedFields.size === 0) return;
    setApproving(true);
    setActionError(null);
    try {
      const fieldsPayload: Record<string, ApprovedField> = {};
      for (const item of fields) {
        const key = item.descriptor.key;
        if (!selectedFields.has(key)) continue;
        const editedVal = edits[key];
        fieldsPayload[key] = {
          value: editedVal !== undefined ? editedVal : item.field.value,
          unit: item.field.unit || item.descriptor.unit || "",
          approved: true,
        };
      }
      if (resultDemo) {
        setApprovedKeys((prev) => new Set([...prev, ...Object.keys(fieldsPayload)]));
        pushToast("info", "Alanlar Yerel Onaylandı (Demo)", `${Object.keys(fieldsPayload).length} alan onaylandı.`);
        return;
      }
      const res = await approveOcrAnalysis(result.id, {
        fields: fieldsPayload,
        approve_all: allSelected && pendingLowConfidence.length === 0,
      });
      setApprovedKeys((prev) => new Set([...prev, ...Object.keys(fieldsPayload)]));
      pushToast("success", "Alanlar Onaylandı", `${res.approved_count} alan denetim iziyle kaydedildi.`);
    } catch (caught) {
      const apiErr = toOcrApiError(caught);
      setActionError(apiErr.message);
      pushToast("error", "Alan onayı başarısız", apiErr.message);
    } finally {
      setApproving(false);
    }
  };

  const handleApplyToSession = async () => {
    if (!result || resultDemo || approvedKeys.size === 0) return;
    setApplying(true);
    setActionError(null);
    try {
      let targetProjectId = applyProjectId;
      if (applyMode === "new") {
        const pname = newApplyProjectName.trim();
        if (!pname) {
          setActionError("Yeni proje adı boş bırakılamaz.");
          return;
        }
        const createdProj = await api.createProject({ name: pname, client: "BOTAŞ" });
        setStoreProject(createdProj);
        targetProjectId = createdProj.id;
        setApplyMode("existing");
        setApplyProjectId(createdProj.id);
        void queryClient.invalidateQueries({ queryKey: ["projects"] });
      } else {
        const projObj = projects.find((p) => p.id === targetProjectId);
        if (projObj) setStoreProject(projObj);
      }

      if (!targetProjectId) {
        setActionError("Lütfen hedef projeyi seçin veya yeni proje oluşturun.");
        return;
      }

      let targetSessionId = applySessionId;
      if (!targetSessionId || targetSessionId === "__NEW__") {
        const secLabel = newApplySectionNo.trim() || "BÖLÜM 1";
        const projObj = projects.find((p) => p.id === targetProjectId);
        const emptyInputs = createEmptyInputs();
        emptyInputs.section_meta.section_no = secLabel;
        emptyInputs.section_meta.description = projObj
          ? `${projObj.name} · ${secLabel}`
          : secLabel;
        const createdSess = await api.createSession({
          name: projObj ? `${secLabel} · ${projObj.code || projObj.name}` : secLabel,
          project_id: targetProjectId,
          inputs: toApiInputs(emptyInputs),
        });
        targetSessionId = createdSess.id;
        setApplySessionId(targetSessionId);
        void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      }

      const appliedRes = await applyOcrAnalysis(result.id, {
        session_id: targetSessionId,
        fields: Array.from(approvedKeys),
        overwrite: overwriteExisting,
      });

      setAppliedSessionId(targetSessionId);
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      void queryClient.invalidateQueries({ queryKey: ["session", targetSessionId] });
      void queryClient.invalidateQueries({ queryKey: ["results", targetSessionId] });
      await openSession.mutateAsync(targetSessionId);
      pushToast(
        "success",
        "Test Raporu Kesite İşlendi",
        `${appliedRes.applied.length} alan aktarıldı, form slotları ve hesaplamalar güncellendi.`,
      );
    } catch (caught) {
      const apiErr = toOcrApiError(caught);
      setActionError(apiErr.message);
      pushToast("error", "Kesite aktarım tamamlanamadı", apiErr.message);
    } finally {
      setApplying(false);
    }
  };

  const handleBatchCommitAll = async () => {
    const candidates = batchItems.filter(
      (item) =>
        item.status === "succeeded" &&
        item.analysisId &&
        item.result?.dossier &&
        item.result.dossier.sections.length > 0 &&
        !item.committedProjectName,
    );
    if (candidates.length === 0) return;

    const useNew = batchCommitTargetProjectId === "__NEW__" || !batchCommitTargetProjectId;
    if (useNew && !batchCommitNewProjectName.trim()) {
      setBatchCommitError("Yeni proje adı boş bırakılamaz.");
      return;
    }

    setBatchCommitting(true);
    setBatchCommitError(null);
    let resolvedProjectId = useNew ? "" : batchCommitTargetProjectId;
    let resolvedProjectName = "";
    let savedFiles = 0;
    let savedSections = 0;
    let savedForms = 0;

    try {
      for (const item of candidates) {
        const res = await commitOcrDossier(item.analysisId!, {
          target_project_id: resolvedProjectId || null,
          create_new_project: !resolvedProjectId,
          new_project_name: !resolvedProjectId ? batchCommitNewProjectName.trim() : null,
          overwrite_filled: batchCommitOverwrite,
          selected_sections: item.result!.dossier!.sections.map((s) => s.section_no),
        });
        resolvedProjectId = res.project.id;
        resolvedProjectName = res.project.name;
        setStoreProject(res.project);
        setBatchCommitTargetProjectId(res.project.id);
        savedFiles += 1;
        savedSections += (res.created_sections?.length ?? 0) + (res.updated_sections?.length ?? 0);
        savedForms += res.saved_forms_count ?? 0;

        setBatchItems((prev) =>
          prev.map((entry) =>
            entry.key === item.key
              ? { ...entry, committedProjectName: res.project.name }
              : entry,
          ),
        );
      }
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      void queryClient.invalidateQueries({ queryKey: ["session-forms"] });
      void queryClient.invalidateQueries({ queryKey: ["project-scene"] });
      pushToast(
        "success",
        "Tüm Dosyalar Projeye Kaydedildi",
        `${resolvedProjectName}: ${savedFiles} dosya, ${savedSections} kesit, ${savedForms} form işlendi.`,
      );
    } catch (caught) {
      const apiErr = toOcrApiError(caught);
      setBatchCommitError(
        `${apiErr.message} (${savedFiles}/${candidates.length} dosya işlendi)`,
      );
      pushToast("error", "Toplu proje kaydı kesildi", apiErr.message);
    } finally {
      setBatchCommitting(false);
    }
  };

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const tablist = event.currentTarget.closest('[role="tablist"]');
    if (!tablist) return;
    const buttons = Array.from(tablist.querySelectorAll<HTMLButtonElement>('[role="tab"]'));
    const currentIndex = buttons.findIndex((button) => button.getAttribute("aria-selected") === "true");
    const direction = event.key === "ArrowRight" ? 1 : -1;
    const nextIndex = (currentIndex + direction + buttons.length) % buttons.length;
    const nextTab = tabs[nextIndex];
    if (!nextTab) return;
    setTab(nextTab.key);
    buttons[nextIndex]?.focus();
  };

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="OCR · Belge & Pafta Okuma"
        title={ocrMode === "plan_profile" ? "Plan-Profil Paftasından Kesit Üret" : "Test Raporu Kontrolü"}
        description={
          ocrMode === "plan_profile"
            ? "Plan-profil PDF/CAD paftasını tarayarak test bölümlerini (Section), KP aralıklarını ve kotları çıkarın; seçili projede otomatik oluşturun."
            : "PDF, Excel (.xlsx/.xls) veya taranmış test raporunu yükleyin; alanlar çıkarılır, hesaplanan değerlerle toleranslı karşılaştırılır ve insan onayına sunulur."
        }
        actions={
          <div className="flex flex-col items-end gap-1.5 text-right">
            <span
              className={clsx(
                "rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em]",
                statusError
                  ? "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]"
                  : status?.available
                    ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
                    : "border-[var(--border)] bg-[var(--surface-3)] text-[var(--text-soft)]",
              )}
            >
              {statusLoading
                ? "Motor kontrol ediliyor"
                : statusError
                  ? "Sunucu çevrimdışı"
                  : status?.available
                    ? "OCR hazır"
                    : "OCR kullanılamıyor"}
            </span>
            <p className="numeric text-[10px] text-[var(--text-faint)]" title={sessionId}>
              Çalışma Alanı: {shortId(sessionId)}
            </p>
            {queueOverview &&
            (queueOverview.counts.queued + queueOverview.counts.running > 0 ||
              queueOverview.dead_letter_count > 0) ? (
              <span
                data-testid="ocr-queue-badge"
                className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2 py-0.5 text-[10px] font-medium text-[var(--info)]"
              >
                Kuyruk: {queueOverview.counts.queued + queueOverview.counts.running} · Başarısız:{" "}
                {queueOverview.dead_letter_count}
              </span>
            ) : null}
          </div>
        }
      />

      <div
        role="tablist"
        aria-label="OCR iş akışı"
        className="inline-flex flex-wrap gap-2 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] p-1.5"
      >
        <button
          type="button"
          role="tab"
          aria-selected={ocrMode === "report"}
          onClick={() => setOcrMode("report")}
          className={clsx(
            "inline-flex min-h-[44px] items-center gap-2.5 rounded-xl px-4 py-2.5 text-[14px] font-bold transition-colors",
            ocrMode === "report"
              ? "bg-[var(--primary)] text-[var(--primary-ink)] shadow-sm"
              : "text-[var(--text-soft)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]",
          )}
        >
          <ScanLine size={17} aria-hidden="true" />
          Test Raporu Kontrolü
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={ocrMode === "plan_profile"}
          onClick={() => setOcrMode("plan_profile")}
          className={clsx(
            "inline-flex min-h-[44px] items-center gap-2.5 rounded-xl px-4 py-2.5 text-[14px] font-bold transition-colors",
            ocrMode === "plan_profile"
              ? "bg-[var(--primary)] text-[var(--primary-ink)] shadow-sm"
              : "text-[var(--text-soft)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]",
          )}
        >
          <FileScan size={17} aria-hidden="true" />
          Plan-Profil Paftasından Kesit Üret
        </button>
      </div>

      {ocrMode === "plan_profile" ? (
        <PlanProfilePanel />
      ) : (
        <>

      <div className="flex items-start gap-2.5 rounded-xl border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3.5 py-3 text-[11px] leading-relaxed text-[var(--warning)]">
        <ShieldAlert size={16} className="mt-0.5 shrink-0 text-[var(--warning)]" aria-hidden="true" />
        <p>
          <strong className="font-semibold text-[var(--warning)]">OCR çıktısı resmi kabul değildir.</strong>{" "}
          Yetkili personel onayı zorunludur; onaylanan değerler ham rapordaki değeri değiştirmez,
          denetim izine yazılır. Rapor dosyası bulut OCR'a gönderilmez.
        </p>
      </div>

      <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-5">
          <section className="panel p-5" aria-labelledby="ocr-upload-title">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="grid h-8 w-8 place-items-center rounded-lg border border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--primary)]">
                  <FileJson size={16} aria-hidden="true" />
                </span>
                <div>
                  <h2 id="ocr-upload-title" className="text-[18px] font-bold text-[var(--text)]">
                    1 · Rapor dosyaları
                  </h2>
                  <p className="text-[11px] text-[var(--text-faint)]">
                    Tek veya çoklu dosya · en fazla{" "}
                    {Math.round((status?.limits?.max_file_size_bytes ?? MAX_FILE_BYTES) / (1024 * 1024))} MB
                  </p>
                </div>
              </div>
              <span className="rounded-full border border-[var(--border)] bg-[var(--surface-3)] px-2.5 py-1 text-[10px] text-[var(--text-soft)]">
                {demoMode ? "Demo modu" : statusError ? "Durum uyarısı" : "Sunucu analizi"}
              </span>
            </div>

            <div className="mt-4">
              <Dropzone
                multiple
                files={files}
                file={file}
                error={fileError}
                maxBytes={status?.limits?.max_file_size_bytes}
                disabled={phase === "analyzing"}
                onSelect={(next) => {
                  setFiles([next]);
                  setBatchItems([]);
                  setActiveBatchKey(null);
                  setFileError(null);
                  if (phase === "done" || phase === "error") {
                    setResult(null);
                    setPhase("idle");
                    setStageNote(null);
                  }
                }}
                onSelectFiles={(nextFiles) => {
                  setFiles(nextFiles);
                  setBatchItems([]);
                  setActiveBatchKey(null);
                  setFileError(null);
                  if (phase === "done" || phase === "error") {
                    setResult(null);
                    setPhase("idle");
                    setStageNote(null);
                  }
                }}
                onRemove={() => {
                  setFiles([]);
                  setBatchItems([]);
                  setActiveBatchKey(null);
                  setFileError(null);
                }}
                onRemoveFile={(idx) => {
                  setFiles((prev) => prev.filter((_, i) => i !== idx));
                  setBatchItems([]);
                  setActiveBatchKey(null);
                  setFileError(null);
                }}
                onClearAll={() => {
                  setFiles([]);
                  setBatchItems([]);
                  setActiveBatchKey(null);
                  setFileError(null);
                }}
                onError={(message) => setFileError(message)}
              />
            </div>

            {statusError && !demoMode ? (
              <p className="mt-3 rounded-lg border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3 py-2 text-[11px] leading-relaxed text-[var(--warning)]">
                OCR durum kontrolü yanıt veremedi (
                {statusErrorDetail?.code === "aborted"
                  ? "zaman aşımı"
                  : statusErrorDetail && statusErrorDetail.status >= 400
                    ? `HTTP ${statusErrorDetail.status}`
                    : "bağlantı kontrol edilmeli"}
                ); ancak <strong>Analiz Et</strong> dediğinizde dosya yine doğrudan yerel
                sunucuya gönderilir (cihazdan çıkmaz). Metin katmanlı PDF, CAD ve Excel dosyaları
                harici OCR olmadan da okunur.
              </p>
            ) : null}

            <details className="panel-soft mt-4 p-4">
              <summary className="cursor-pointer select-none text-xs font-semibold text-[var(--text-soft)]">
                Gelişmiş: Hesaplanan JSON ile karşılaştır (isteğe bağlı)
              </summary>
              <div className="mt-3">
                <div className="flex items-start gap-3">
                  <input
                    id={calcToggleId}
                    type="checkbox"
                    className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[var(--primary)]"
                    checked={useCalculated}
                    onChange={(event) => {
                      setUseCalculated(event.target.checked);
                      setCalculatedError(null);
                    }}
                  />
                  <label htmlFor={calcToggleId} className="cursor-pointer">
                    <span className="text-sm font-medium text-[var(--text)]">
                      Hesaplanan değerlerle karşılaştır
                    </span>
                    <span className="mt-0.5 block text-[11px] leading-relaxed text-[var(--text-faint)]">
                      Karşılaştırma verisini JSON olarak girebilirsiniz. Boş bırakılırsa yalnızca alan
                      çıkarımı yapılır.
                    </span>
                  </label>
                </div>

                {useCalculated ? (
                  <div className="mt-3">
                    <label
                      htmlFor="ocr-calculated"
                      className="text-[10px] font-medium uppercase tracking-[0.16em] text-[var(--text-muted)]"
                    >
                      calculated JSON (opsiyonel)
                    </label>
                    <textarea
                      id="ocr-calculated"
                      value={calculatedJson}
                      onChange={(event) => {
                        setCalculatedJson(event.target.value);
                        setCalculatedError(null);
                      }}
                      rows={4}
                      spellCheck={false}
                      placeholder='{"test_pressure_bar": 80.0, "air_test": {"vpa_m3": 0.00768}}'
                      aria-invalid={calculatedError ? true : undefined}
                      aria-describedby="ocr-calculated-hint"
                      className={clsx(
                        "numeric mt-1.5 w-full resize-y rounded-lg border bg-[var(--surface-2)] px-3 py-2 text-[11px] leading-relaxed text-[var(--text)] placeholder:text-[var(--text-faint)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]",
                        calculatedError ? "border-[var(--danger-border)]" : "border-[var(--border)]",
                      )}
                    />
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p id="ocr-calculated-hint" className="text-[10px] text-[var(--text-faint)]">
                        Şema: <span className="numeric">pipe_od_mm</span>,{" "}
                        <span className="numeric">test_pressure_bar</span>,{" "}
                        <span className="numeric">air_test.vpa_m3</span>,{" "}
                        <span className="numeric">pressure_test.pa_bar</span>,{" "}
                        <span className="numeric">result</span>.
                      </p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setCalculatedJson(JSON.stringify(SAMPLE_CALCULATED, null, 2));
                            setCalculatedError(null);
                          }}
                          className="rounded-md border border-[var(--border)] px-2.5 py-1 text-[10px] font-medium text-[var(--text-soft)] transition hover:border-[var(--info-border)] hover:text-[var(--primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
                        >
                          Örnek doldur
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setCalculatedJson("");
                            setCalculatedError(null);
                          }}
                          disabled={calculatedJson.length === 0}
                          className="rounded-md border border-[var(--border)] px-2.5 py-1 text-[10px] font-medium text-[var(--text-soft)] transition hover:border-[var(--border-strong)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          Temizle
                        </button>
                      </div>
                    </div>
                    {calculatedError ? (
                      <p
                        id="ocr-calculated-error"
                        role="alert"
                        className="mt-2 rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2.5 py-1.5 text-[11px] text-[var(--danger)]"
                      >
                        {calculatedError}
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </details>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t hairline pt-4">
              <div className="min-w-0">
                <p className="text-xs text-[var(--text-soft)]">
                  Eşleme profili:{" "}
                  <span className="font-medium text-[var(--text)]">
                    {selectedProfile?.name ?? "Varsayılan etiket sözlüğü"}
                  </span>
                </p>
                <p className="mt-0.5 text-[10px] text-[var(--text-faint)]">
                  {profilesDemo
                    ? "Standart etiket sözlüğü kullanılıyor."
                    : `Karşılaştırma: ${useCalculated && calculatedJson.trim() ? "JSON payload gönderilecek" : "yalnızca alan çıkarımı"}`}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                {phase === "analyzing" ? (
                  <button
                    type="button"
                    onClick={handleCancel}
                    className="btn btn-danger"
                  >
                    <Square size={16} aria-hidden="true" />
                    İptal
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => {
                    void runAnalysis();
                  }}
                  disabled={files.length === 0 || phase === "analyzing"}
                  aria-describedby={analyzeDisabledReason ? "ocr-analyze-reason" : undefined}
                  className="btn btn-primary btn-lg"
                >
                  {phase === "analyzing" ? (
                    <Loader2 size={18} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />
                  ) : (
                    <ScanLine size={18} aria-hidden="true" />
                  )}
                  {files.length > 1 ? `Analiz Et (${files.length} dosya)` : "Analiz Et"}
                </button>
              </div>
            </div>

            {analyzeDisabledReason ? (
              <p id="ocr-analyze-reason" className="mt-2 text-right text-[10px] text-[var(--text-faint)]">
                {analyzeDisabledReason}
              </p>
            ) : null}

            {phase === "analyzing" ? (
              <OcrProgressPanel
                stage={stage}
                pageProgress={pageProgress}
                elapsedS={elapsed}
                timeoutS={metaQuery.data?.limits?.ocr_timeout_s ?? 600}
                stageNote={stageNote}
                engine={ocrMeta?.engine}
                orientationDeg={ocrMeta?.orientationDeg}
                fileName={batchItems.length > 1 ? (activeBatchFile?.file.name ?? null) : (file?.name ?? null)}
              />
            ) : null}

            {phase === "idle" && stageNote ? (
              <p
                role="status"
                className="mt-3 rounded-lg border border-[var(--border)] bg-[var(--surface-3)] px-3 py-2 text-[11px] text-[var(--text-soft)]"
              >
                {stageNote}
              </p>
            ) : null}
          </section>

          {error ? (
            <div
              ref={errorRef}
              tabIndex={-1}
              role="alert"
              className="panel border-[var(--danger-border)] p-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="flex items-center gap-2 text-sm font-semibold text-[var(--danger)]">
                  <AlertTriangle size={17} aria-hidden="true" />
                  Analiz tamamlanamadı
                </p>
                <span className="numeric rounded border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-[10px] text-[var(--danger)]">
                  {error.code}
                </span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text)]">{error.message}</p>
              <p className="mt-1.5 text-[11px] leading-relaxed text-[var(--warning)]">{error.hint}</p>

              {Object.keys(error.details).length > 0 ? (
                <details className="mt-3">
                  <summary className="cursor-pointer text-[11px] font-medium text-[var(--text-muted)]">
                    Teknik ayrıntı
                  </summary>
                  <pre className="numeric mt-2 max-h-48 overflow-auto rounded-lg border hairline bg-[var(--surface-2)] p-3 text-[10px] leading-relaxed text-[var(--text-soft)]">
                    {JSON.stringify(error.details, null, 2)}
                  </pre>
                </details>
              ) : null}

              {error.requestId ? (
                <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-[var(--text-muted)]">
                  <span>
                    request_id: <span className="numeric text-[var(--text-soft)]">{error.requestId}</span>
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      void copyRequestId();
                    }}
                    className="inline-flex items-center gap-1 rounded border border-[var(--border)] px-2 py-0.5 text-[10px] text-[var(--text-soft)] hover:border-[var(--info-border)] hover:text-[var(--primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
                  >
                    <Clipboard size={11} aria-hidden="true" />
                    {copiedRequestId ? "Kopyalandı" : "Kopyala"}
                  </button>
                  <span aria-live="polite" className="sr-only">
                    {copiedRequestId ? "request_id panoya kopyalandı" : ""}
                  </span>
                </div>
              ) : null}

              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => {
                    void runAnalysis();
                  }}
                  disabled={!file}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-xs font-semibold text-[var(--primary-ink)] hover:bg-[var(--primary-strong)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <RefreshCw size={13} aria-hidden="true" />
                  Yeniden dene
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmResetOpen(true)}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[var(--border)] px-3.5 py-2 text-xs font-medium text-[var(--text-soft)] hover:border-[var(--border-strong)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
                >
                  <RotateCcw size={13} aria-hidden="true" />
                  Yeni analiz
                </button>
              </div>
            </div>
          ) : null}

          {batchItems.length > 1 ? (
            <section
              className="panel p-4"
              aria-labelledby="ocr-batch-queue-title"
              data-testid="ocr-batch-queue"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b hairline pb-3">
                <div>
                  <h2 id="ocr-batch-queue-title" className="text-sm font-bold text-[var(--text)]">
                    Toplu Analiz Kuyruğu
                  </h2>
                  <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                    Tamamlanan:{" "}
                    <span className="numeric font-semibold text-[var(--text)]">
                      {batchItems.filter((item) => item.status === "succeeded").length} / {batchItems.length}
                    </span>
                    {batchItems.some((item) => item.status === "failed")
                      ? ` · Hata: ${batchItems.filter((item) => item.status === "failed").length}`
                      : ""}
                    {" · "}İncelemek için tamamlanan bir dosyaya tıklayın.
                  </p>
                </div>
                <div className="text-right">
                  <p className="numeric text-2xl font-bold leading-none text-[var(--text)]">
                    {queuePercent}%
                  </p>
                  <p className="numeric mt-1 text-[11px] text-[var(--text-faint)]">
                    {queueRemaining !== null
                      ? `Kalan ≈ ${formatDuration(queueRemaining)}`
                      : phase === "analyzing"
                        ? `Geçen ${formatDuration(elapsed)}`
                        : "Tamamlandı"}
                  </p>
                </div>
              </div>
              <div
                className="progress-track mt-3"
                role="progressbar"
                aria-label="Toplu analiz ilerlemesi"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={queuePercent}
                aria-valuetext={`%${queuePercent} (tahmini)`}
              >
                <div
                  className={clsx(
                    "progress-fill",
                    phase === "analyzing" && "is-animated",
                    phase !== "analyzing" && "is-ok",
                  )}
                  style={{ width: `${queuePercent}%` }}
                />
              </div>
              <ul className="mt-3 grid gap-2">
                {batchItems.map((item) => {
                  const isActive = item.key === activeBatchKey;
                  const canInspect = item.status === "succeeded" && Boolean(item.result);
                  return (
                    <li key={item.key}>
                      <button
                        type="button"
                        disabled={!canInspect}
                        onClick={() => {
                          if (!item.result) return;
                          applyResult(item.result, demoMode, phase === "analyzing");
                          setActiveBatchKey(item.key);
                        }}
                        className={clsx(
                          "flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]",
                          isActive
                            ? "border-[var(--primary)] bg-[var(--info-bg)]"
                            : "border-[var(--border)] bg-[var(--surface-2)] hover:border-[var(--border-strong)]",
                          !canInspect && "cursor-default opacity-80",
                        )}
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-medium text-[var(--text)]" title={item.file.name}>
                            {item.file.name}
                          </p>
                          {item.error ? (
                            <p className="truncate text-[10px] text-[var(--danger)]" title={item.error}>
                              {item.error}
                            </p>
                          ) : item.result?.dossier?.sections?.[0]?.section_no ? (
                            <p className="text-[10px] text-[var(--text-muted)]">
                              {item.result.dossier.sections.map((s) => s.section_no).join(", ")}
                              {item.committedProjectName ? ` · Kaydedildi (${item.committedProjectName})` : ""}
                            </p>
                          ) : item.status === "analyzing" ? (
                            <p className="numeric truncate text-[10px] text-[var(--text-muted)]">
                              {item.progress?.label ?? "Gönderiliyor…"}
                            </p>
                          ) : item.status === "pending" ? (
                            <p className="text-[10px] text-[var(--text-faint)]">Sırada</p>
                          ) : null}
                        </div>
                        <div
                          className="progress-track is-sm hidden w-40 shrink-0 sm:block"
                          role="progressbar"
                          aria-label={`${item.file.name} ilerlemesi`}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={rowPercent(item)}
                        >
                          <div
                            className={clsx(
                              "progress-fill",
                              item.status === "analyzing" && "is-animated",
                              item.status === "succeeded" && "is-ok",
                              (item.status === "failed" || item.status === "cancelled") && "is-error",
                            )}
                            style={{ width: `${rowPercent(item)}%` }}
                          />
                        </div>
                        <span
                          className={clsx(
                            "shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold",
                            item.committedProjectName
                              ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
                              : item.status === "succeeded"
                                ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
                                : item.status === "failed"
                                  ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]"
                                  : item.status === "analyzing"
                                    ? "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--primary)]"
                                    : "border-[var(--border)] bg-[var(--surface-3)] text-[var(--text-muted)]",
                          )}
                        >
                          {item.committedProjectName ? "Kaydedildi ✓" : BATCH_STATUS_LABEL[item.status]}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>

              {(() => {
                const pendingCommit = batchItems.filter(
                  (item) =>
                    item.status === "succeeded" &&
                    item.analysisId &&
                    item.result?.dossier &&
                    item.result.dossier.sections.length > 0 &&
                    !item.committedProjectName,
                );
                if (phase === "analyzing" || pendingCommit.length === 0) return null;
                const totalSecCount = pendingCommit.reduce(
                  (sum, it) => sum + (it.result?.dossier?.sections.length ?? 0),
                  0,
                );
                return (
                  <div className="mt-3 rounded-xl border border-[var(--info-border)] bg-[var(--surface-2)] p-3">
                    <div className="flex flex-wrap items-end gap-2">
                      <label className="min-w-[180px] flex-1 text-[11px] font-medium text-[var(--text-soft)]">
                        Hedef Proje
                        <select
                          value={batchCommitTargetProjectId || "__NEW__"}
                          onChange={(e) => {
                            setBatchCommitTargetProjectId(e.target.value);
                            setBatchCommitError(null);
                          }}
                          className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)]"
                        >
                          {projects.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.section_count} kesit)
                            </option>
                          ))}
                          <option value="__NEW__">+ Yeni proje oluştur</option>
                        </select>
                      </label>
                      {(batchCommitTargetProjectId === "__NEW__" || !batchCommitTargetProjectId) ? (
                        <label className="min-w-[200px] flex-1 text-[11px] font-medium text-[var(--text-soft)]">
                          Yeni Proje Adı
                          <input
                            type="text"
                            value={batchCommitNewProjectName}
                            onChange={(e) => {
                              setBatchCommitNewProjectName(e.target.value);
                              setBatchCommitError(null);
                            }}
                            placeholder="Örn. Didim Doğalgaz Hattı"
                            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)]"
                          />
                        </label>
                      ) : null}
                      <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 text-[11px] text-[var(--text-soft)]">
                        <input
                          type="checkbox"
                          checked={batchCommitOverwrite}
                          onChange={(e) => setBatchCommitOverwrite(e.target.checked)}
                          className="h-3.5 w-3.5 accent-[var(--primary)]"
                        />
                        Mevcut formların üzerine yaz
                      </label>
                      <button
                        type="button"
                        disabled={batchCommitting}
                        onClick={() => {
                          void handleBatchCommitAll();
                        }}
                        className="btn btn-primary"
                      >
                        {batchCommitting ? (
                          <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                        ) : null}
                        Tüm Bölümleri Projeye Kaydet ({pendingCommit.length} dosya / {totalSecCount} bölüm)
                      </button>
                    </div>
                    {batchCommitError ? (
                      <p className="mt-2 text-xs text-[var(--danger)]">{batchCommitError}</p>
                    ) : null}
                  </div>
                );
              })()}
            </section>
          ) : null}

          {!result && phase === "idle" ? (
            <section className="panel p-6" aria-labelledby="ocr-empty-title">
              <div className="flex items-start gap-4">
                <span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl border border-[var(--border)] bg-[var(--surface-3)] text-[var(--text-soft)]">
                  <ArrowRight size={20} aria-hidden="true" />
                </span>
                <div>
                  <h2 id="ocr-empty-title" className="text-[18px] font-bold text-[var(--text)]">
                    Henüz analiz yok
                  </h2>
                  <p className="mt-1 max-w-2xl text-xs leading-relaxed text-[var(--text-muted)]">
                    Raporu yükleyip <strong className="text-[var(--text-soft)]">Analiz Et</strong> ile
                    başlayın. Sonuç; özet, alan tablosu, uyuşmazlıklar, uyarılar ve insan onayı
                    adımlarıyla burada açılır.
                  </p>
                  <ol className="mt-3 grid gap-2 text-[11px] text-[var(--text-muted)] sm:grid-cols-3">
                    <li className="rounded-lg border border-[var(--border)] bg-[var(--surface-3)] px-3 py-2">
                      <span className="numeric text-[var(--primary)]">01</span> · Dosyayı yükleyin
                    </li>
                    <li className="rounded-lg border border-[var(--border)] bg-[var(--surface-3)] px-3 py-2">
                      <span className="numeric text-[var(--primary)]">02</span> · Alanları inceleyin
                    </li>
                    <li className="rounded-lg border border-[var(--border)] bg-[var(--surface-3)] px-3 py-2">
                      <span className="numeric text-[var(--primary)]">03</span> · Onaya hazırlayın
                    </li>
                  </ol>
                </div>
              </div>
            </section>
          ) : null}

          {result ? (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-[10px] font-medium uppercase tracking-[0.2em] text-[var(--text-faint)]">
                    Sonuç
                  </p>
                  <h2
                    ref={resultHeadingRef}
                    tabIndex={-1}
                    className="mt-1 text-[20px] font-bold text-[var(--text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
                  >
                    Analiz sonucu{" "}
                    <span className="numeric text-xs font-normal text-[var(--text-faint)]">
                      #{shortId(result.id)}
                    </span>
                  </h2>
                  <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                    {result.source ? SOURCE_LABELS[result.source] : "Kaynak bilinmiyor"} ·{" "}
                    {formatNumber(result.page_count ?? 0, 0)} sayfa ·{" "}
                    {formatDateTime(result.finished_at ?? result.created_at)}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {resultDemo ? (
                    <span className="self-center rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-[var(--warning)]">
                      çevrimdışı kayıt
                    </span>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => {
                      void runAnalysis(true);
                    }}
                    disabled={!file || phase === "analyzing"}
                    className="btn"
                    title="Mevcut önbelleği atlayıp belgeyi baştan OCR ile analiz eder"
                  >
                    <RefreshCw size={16} aria-hidden="true" />
                    Yeniden Analiz Et
                  </button>
                  <button
                    type="button"
                    onClick={downloadJson}
                    className="btn"
                  >
                    <Download size={16} aria-hidden="true" />
                    JSON İndir
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmResetOpen(true)}
                    className="btn"
                  >
                    <Trash2 size={16} aria-hidden="true" />
                    Yeni Analiz
                  </button>
                </div>
              </div>

              <div
                role="status"
                className="rounded-xl border border-[var(--danger-border)] bg-[var(--danger-bg)] px-4 py-3"
              >
                <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-[var(--danger)]">
                  <ShieldAlert size={16} aria-hidden="true" />
                  İnsan onayı gerekli
                </p>
                <p className="mt-1 text-[11px] leading-relaxed text-[var(--danger)]">
                  {(result.discrepancies ?? []).some(isBlockingDiscrepancy)
                    ? "Engelleyici uyuşmazlık var; kabul akışı durduruldu. İki kişi onayı önerilir."
                    : "Otomatik çıktı kabul kararı değildir. Tüm alanlar yetkili personel tarafından doğrulanmalıdır."}
                </p>
              </div>

              {(() => {
                const rawResultBlocks = (
                  <>
                    <SummaryCard result={result} demo={resultDemo} />

                    <section className="panel" aria-labelledby="ocr-result-table-title">
                      <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4">
                        <h2
                          id="ocr-result-table-title"
                          className="text-[18px] font-bold text-[var(--text)]"
                        >
                          Sonuç ayrıntıları
                        </h2>
                        <p className="text-[10px] text-[var(--text-faint)]">
                          {ANALYSIS_STATUS_LABELS[result.status]} ·{" "}
                          {comparisonRequested ? "karşılaştırma yapıldı" : "karşılaştırma yapılmadı"}
                        </p>
                      </div>
                      <div
                        role="tablist"
                        aria-label="Analiz sonucu sekmeleri"
                        className="mt-3 flex flex-wrap gap-1 border-b hairline px-3"
                      >
                        {tabs.map((item) => {
                          const selected = tab === item.key;
                          return (
                            <button
                              key={item.key}
                              type="button"
                              role="tab"
                              id={`ocr-tab-${item.key}`}
                              aria-selected={selected}
                              aria-controls={`ocr-panel-${item.key}`}
                              tabIndex={selected ? 0 : -1}
                              onClick={() => setTab(item.key)}
                              onKeyDown={handleTabKeyDown}
                              className={clsx(
                                "inline-flex min-h-10 items-center gap-1.5 rounded-t-lg border-b-2 px-3 py-2 text-xs font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]",
                                selected
                                  ? "border-[var(--primary)] text-[var(--primary)]"
                                  : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-soft)]",
                              )}
                            >
                              {item.label}
                              <span
                                className={clsx(
                                  "numeric rounded-full px-1.5 py-0.5 text-[10px]",
                                  selected ? "bg-[var(--primary-soft)] text-[var(--primary)]" : "bg-[var(--surface-3)] text-[var(--text-muted)]",
                                )}
                              >
                                {item.count}
                              </span>
                            </button>
                          );
                        })}
                      </div>

                      <div
                        role="tabpanel"
                        id={`ocr-panel-${tab}`}
                        aria-labelledby={`ocr-tab-${tab}`}
                        className="pb-1"
                      >
                        {tab === "fields" ? (
                          <FieldsTable
                            fields={fields}
                            selected={selectedFields}
                            edits={edits}
                            suggestedFixes={result.suggested_fixes}
                            lowThreshold={lowThreshold}
                            onToggle={toggleField}
                            onEdit={editField}
                            onPreviewPage={(page) => setPreviewPage(page)}
                          />
                        ) : null}
                        {tab === "discrepancies" ? (
                          <DiscrepanciesTable
                            items={result.discrepancies ?? []}
                            hasCalculated={comparisonRequested}
                          />
                        ) : null}
                        {tab === "warnings" ? (
                          <WarningsPanel
                            warnings={result.warnings ?? []}
                            issues={result.issues ?? []}
                            reportWarnings={result.report?.warnings ?? []}
                          />
                        ) : null}
                      </div>
                    </section>
                  </>
                );

                const approvalPanel = (
                  <ApplyToSessionPanel
                    fields={fields}
                    selectedFields={selectedFields}
                    approvedKeys={approvedKeys}
                    lowThreshold={lowThreshold}
                    criticalThreshold={criticalThreshold}
                    allSelected={allSelected}
                    pendingLowConfidence={pendingLowConfidence}
                    editedCount={editedCount}
                    resultDemo={resultDemo}
                    applyMode={applyMode}
                    applyProjectId={applyProjectId}
                    applySessionId={applySessionId}
                    newApplyProjectName={newApplyProjectName}
                    newApplySectionNo={newApplySectionNo}
                    overwriteExisting={overwriteExisting}
                    projects={projects}
                    targetSessions={targetSessions}
                    actionError={actionError}
                    approveDisabledReason={approveDisabledReason}
                    approving={approving}
                    canApplyToSession={canApplyToSession}
                    applying={applying}
                    appliedSessionId={appliedSessionId}
                    onSelectAll={() => setSelectedFields(new Set(fields.map((item) => item.descriptor.key)))}
                    onClearSelection={() => setSelectedFields(new Set())}
                    onChangeApplyMode={setApplyMode}
                    onChangeApplyProjectId={(id) => {
                      setApplyProjectId(id);
                      setApplySessionId("");
                    }}
                    onChangeApplySessionId={setApplySessionId}
                    onChangeNewProjectName={setNewApplyProjectName}
                    onChangeNewSectionNo={setNewApplySectionNo}
                    onChangeOverwriteExisting={setOverwriteExisting}
                    onApproveSelected={() => {
                      void handleApproveSelected();
                    }}
                    onApplyToSession={() => {
                      void handleApplyToSession();
                    }}
                    onOpenGeometry={() => setStoreTab("geometry")}
                  />
                );

                return result.dossier && result.dossier.sections.length > 0 ? (
                  <>
                    <DossierPanel
                      analysisId={result.id}
                      dossier={result.dossier}
                      autoOpenModal={batchItems.length <= 1}
                    />
                    <details className="panel p-4">
                      <summary className="cursor-pointer text-sm font-semibold text-[var(--text-muted)]">
                        Ham Tekil OCR Alan Dökümü ve Alan Onayı (Çoklu bölüm dokümanlarında yukarıdaki Bölüm Kartlarını kullanın)
                      </summary>
                      <div className="mt-4 space-y-5">
                        {rawResultBlocks}
                        {approvalPanel}
                      </div>
                    </details>
                  </>
                ) : (
                  <>
                    {rawResultBlocks}
                    {approvalPanel}
                  </>
                );
              })()}
            </div>
          ) : null}
        </div>

        <aside className="space-y-5" aria-label="OCR bağlamı">
          <StatusPanel
            status={status}
            loading={statusLoading}
            error={statusError}
            errorDetail={statusErrorDetail}
            onRetry={() => {
              void loadStatus(true);
            }}
          />
          <HistoryPanel
            items={history}
            loading={historyLoading}
            error={historyError}
            openingId={openingHistoryId}
            retryingId={retryingHistoryId}
            selectedId={result?.id ?? null}
            onOpen={(item) => {
              void openHistoryItem(item);
            }}
            onRetry={(item) => {
              void retryHistoryItem(item);
            }}
            onRefresh={() => {
              void loadHistory();
            }}
          />
        </aside>
      </div>

      <div>
        <MappingPanel
          profiles={profiles}
          selectedProfileId={selectedProfileId}
          onSelectProfile={setSelectedProfileId}
          profile={profileDetail}
          loading={profilesLoading || profileDetailLoading}
          error={profileDetailError ?? profilesError}
          onRetry={() => {
            void loadProfiles();
          }}
          demo={profilesDemo}
        />
      </div>
        </>
      )}

      <ConfirmDialog
        open={confirmResetOpen}
        title="Mevcut OCR analizi temizlensin mi?"
        message="Seçili dosya ve ekrandaki OCR çıktısı temizlenir (sunucudaki geçmiş analizler korunur)."
        confirmLabel="Yeni Analiz Başlat"
        danger
        onConfirm={resetAll}
        onClose={() => setConfirmResetOpen(false)}
      />

      {previewPage !== null && result ? (
        <Suspense fallback={null}>
          <PagePreviewDrawer
            analysisId={result.id}
            pageNo={previewPage}
            pageCount={result.page_count ?? 1}
            demo={resultDemo}
            onPageChange={setPreviewPage}
            onClose={() => setPreviewPage(null)}
          />
        </Suspense>
      ) : null}
    </div>
  );
}
