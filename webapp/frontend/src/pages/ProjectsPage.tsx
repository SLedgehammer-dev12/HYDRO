import { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  ChevronDown,
  Copy,
  Database,
  FileCheck2,
  FileScan,
  FileUp,
  FolderOpen,
  GitCompareArrows,
  Layers,
  LayoutGrid,
  MoreHorizontal,
  Pencil,
  Pin,
  Plus,
  Search,
  Sparkles,
  Table2,
  Trash2,
  X,
} from "lucide-react";
import { PageHeader } from "../components/layout/PageHeader";
import { SectionCard } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { ConfirmDialog, Modal } from "../components/ui/Dialog";
import { FieldGrid, NumberField, SelectField, TextField } from "../components/ui/Field";
import { EmptyState, InlineNotice } from "../components/ui/State";
import { PlanProfileScanModal } from "../features/projects/PlanProfileScanModal";
import { ProjectDataCenterModal } from "../features/projects/ProjectDataCenterModal";
import {
  ProjectHealthBadge,
  ProjectPortfolioTable,
  projectStatusLabel,
  projectStatusTone,
} from "../features/projects/ProjectPortfolioTable";
import { ProjectImportModal, SampleProjectModal } from "../features/projects/SampleAndImportModals";
import { SectionFormsModal } from "../features/projects/SectionFormsModal";
const PipelineScene = lazy(() => import("../components/three/PipelineScene"));
const SectionDetailModal = lazy(() => import("../components/three/SectionDetailModal"));
import {
  useBulkUpdateProjectStatus,
  useCloneProject,
  useCreateProject,
  useCreateSession,
  useDeleteProject,
  useDeleteSection,
  useDuplicateSession,
  useOpenSession,
  useProjectScene,
  useProjects,
  useSessions,
  useUpdateProject,
} from "../hooks/queries";
import { useAppStore } from "../store/useAppStore";
import { createEmptyInputs } from "../lib/mock";
import { toApiInputs } from "../lib/normalize";
import {
  evaluateProjectKpContinuity,
  formatKp,
  formatKpLocation,
  normalizeKpText,
  parseKpMeters,
  resolveSectionMeta,
} from "../lib/kp";
import { dateTime, num, relativeTime } from "../lib/format";
import type {
  BotasFormCode,
  Project,
  ProjectDefaults,
  ProjectStatus,
  SectionMeta,
  SessionListItem,
  SessionStatus,
} from "../lib/types";

interface ProjectForm {
  name: string;
  code: string;
  client: string;
  contractor: string;
  supervisor: string;
  pipeline_length_m: number | null;
  status: ProjectStatus;
  outside_diameter_mm: number | null;
  wall_thickness_mm: number | null;
  design_pressure_bar: number | null;
  material_grade: string;
  smys_mpa: number | null;
  location_class: string;
  description: string;
}

interface SectionForm {
  section_no: string;
  start_kp: string;
  end_kp: string;
  description: string;
  test_date: string;
  notes: string;
}

const EMPTY_FORM: ProjectForm = {
  name: "",
  code: "",
  client: "",
  contractor: "",
  supervisor: "",
  pipeline_length_m: null,
  status: "active",
  outside_diameter_mm: null,
  wall_thickness_mm: null,
  design_pressure_bar: null,
  material_grade: "",
  smys_mpa: null,
  location_class: "",
  description: "",
};

function statusTone(status: SessionStatus): "pass" | "info" | "pending" | "neutral" {
  if (status === "completed") return "pass";
  if (status === "active") return "info";
  if (status === "draft") return "pending";
  return "neutral";
}

function statusLabel(status: SessionStatus): string {
  if (status === "completed") return "Tamamlandı";
  if (status === "active") return "Aktif";
  if (status === "draft") return "Taslak";
  return "Arşiv";
}

const PINNED_PROJECTS_KEY = "hydro:pinned-projects";
const RECENT_PROJECTS_KEY = "hydro:recent-projects";
const PROJECTS_VIEW_KEY = "hydro:projects-view-mode";
const PROJECT_PAGE_SIZE = 25;

type ProjectStatusFilter = "all" | "active" | "completed" | "archived";
type ProjectSortKey = "updated" | "name" | "sections";
type ProjectsViewMode = "split" | "table";

function readProjectsHashParams(): {
  view?: ProjectsViewMode;
  status?: ProjectStatusFilter;
  q?: string;
  failed?: boolean;
} {
  if (typeof window === "undefined") return {};
  const rawHash = window.location.hash || "";
  const qIdx = rawHash.indexOf("?");
  if (qIdx < 0) return {};
  const base = rawHash.slice(0, qIdx).toLowerCase();
  if (base !== "#/projects") return {};
  const sp = new URLSearchParams(rawHash.slice(qIdx + 1));
  const out: {
    view?: ProjectsViewMode;
    status?: ProjectStatusFilter;
    q?: string;
    failed?: boolean;
  } = {};
  const v = sp.get("view");
  if (v === "table" || v === "split") out.view = v;
  const st = sp.get("status");
  if (st === "all" || st === "active" || st === "completed" || st === "archived") {
    out.status = st;
  }
  const q = sp.get("q");
  if (q) out.q = q;
  if (sp.get("failed") === "1") out.failed = true;
  return out;
}

function readStoredIds(key: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function writeStoredIds(key: string, ids: string[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key, JSON.stringify(ids));
  } catch {
    /* ignore storage quota/privacy restrictions */
  }
}

function nextSectionNo(sections: SessionListItem[]): string {
  return `K-${String(sections.length + 1).padStart(2, "0")}`;
}

export function ProjectsPage() {
  const projectsQuery = useProjects();
  const projects = useMemo(() => projectsQuery.data ?? [], [projectsQuery.data]);

  const setTab = useAppStore((state) => state.setTab);
  const openForm = useAppStore((state) => state.openForm);
  const projectId = useAppStore((state) => state.projectId);
  const setProject = useAppStore((state) => state.setProject);
  const setSceneScope = useAppStore((state) => state.setSceneScope);
  const applySessionInputs = useAppStore((state) => state.applySessionInputs);
  const setSessionMeta = useAppStore((state) => state.setSessionMeta);
  const markSaved = useAppStore((state) => state.markSaved);
  const pushToast = useAppStore((state) => state.pushToast);

  const createProject = useCreateProject();
  const updateProject = useUpdateProject();
  const bulkUpdateProjectStatus = useBulkUpdateProjectStatus();
  const cloneProject = useCloneProject();
  const deleteProject = useDeleteProject();
  const createSession = useCreateSession();
  const duplicateSession = useDuplicateSession();
  const deleteSession = useDeleteSection();
  const openSession = useOpenSession();

  const [initialHash] = useState(readProjectsHashParams);
  const [viewMode, setViewMode] = useState<ProjectsViewMode>(() => {
    if (initialHash.view) return initialHash.view;
    if (typeof window === "undefined") return "split";
    return window.localStorage.getItem(PROJECTS_VIEW_KEY) === "table" ? "table" : "split";
  });
  const [pinnedIds, setPinnedIds] = useState<string[]>(() => readStoredIds(PINNED_PROJECTS_KEY));
  const [recentIds, setRecentIds] = useState<string[]>(() => readStoredIds(RECENT_PROJECTS_KEY));
  const [projectQuery, setProjectQuery] = useState(() => initialHash.q ?? "");
  const [projectStatusFilter, setProjectStatusFilter] = useState<ProjectStatusFilter>(
    () => initialHash.status ?? "all",
  );
  const [projectClientFilter, setProjectClientFilter] = useState<string>("all");
  const [onlyFailedProjects, setOnlyFailedProjects] = useState(() => Boolean(initialHash.failed));
  const [projectSort, setProjectSort] = useState<ProjectSortKey>("updated");
  const [visibleProjectCount, setVisibleProjectCount] = useState(PROJECT_PAGE_SIZE);

  const [cloneTarget, setCloneTarget] = useState<Project | null>(null);
  const [cloneName, setCloneName] = useState("");
  const [cloneCode, setCloneCode] = useState("");
  const [cloneMode, setCloneMode] = useState<"template" | "full">("template");

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!window.location.hash.toLowerCase().startsWith("#/projects")) return;
    const sp = new URLSearchParams();
    if (viewMode === "table") sp.set("view", "table");
    if (projectStatusFilter !== "all") sp.set("status", projectStatusFilter);
    if (projectQuery.trim()) sp.set("q", projectQuery.trim());
    if (onlyFailedProjects) sp.set("failed", "1");
    const qs = sp.toString();
    const targetHash = qs ? `#/projects?${qs}` : "#/projects";
    if (window.location.hash !== targetHash) {
      window.history.replaceState(null, "", targetHash);
    }
  }, [viewMode, projectStatusFilter, projectQuery, onlyFailedProjects]);

  const [selectedId, setSelectedId] = useState<string | null>(projectId);
  const selected = useMemo(
    () => projects.find((project) => project.id === (selectedId ?? projectId)) ?? projects[0] ?? null,
    [projects, selectedId, projectId],
  );

  const pinnedSet = useMemo(() => new Set(pinnedIds), [pinnedIds]);

  const distinctClients = useMemo(() => {
    const unique = new Set<string>();
    for (const p of projects) {
      const c = p.client?.trim();
      if (c) unique.add(c);
    }
    return Array.from(unique).sort((a, b) => a.localeCompare(b, "tr"));
  }, [projects]);

  const filteredProjects = useMemo(() => {
    const q = projectQuery.trim().toLocaleLowerCase("tr-TR");
    const list = projects.filter((p) => {
      if (projectStatusFilter !== "all" && (p.status || "active") !== projectStatusFilter) {
        return false;
      }
      if (projectClientFilter !== "all" && (p.client || "").trim() !== projectClientFilter) {
        return false;
      }
      if (onlyFailedProjects && (p.health?.failed_sections ?? 0) === 0) {
        return false;
      }
      if (!q) return true;
      const haystack = `${p.name} ${p.code ?? ""} ${p.client ?? ""} ${p.contractor ?? ""}`.toLocaleLowerCase("tr-TR");
      return haystack.includes(q);
    });
    list.sort((a, b) => {
      const pinDiff = (pinnedSet.has(b.id) ? 1 : 0) - (pinnedSet.has(a.id) ? 1 : 0);
      if (pinDiff !== 0) return pinDiff;
      if (projectSort === "name") return a.name.localeCompare(b.name, "tr", { numeric: true });
      if (projectSort === "sections") {
        return b.section_count - a.section_count || b.updated_at.localeCompare(a.updated_at);
      }
      return b.updated_at.localeCompare(a.updated_at);
    });
    return list;
  }, [
    projects,
    projectQuery,
    projectStatusFilter,
    projectClientFilter,
    onlyFailedProjects,
    projectSort,
    pinnedSet,
  ]);

  const visibleProjects = useMemo(
    () => filteredProjects.slice(0, visibleProjectCount),
    [filteredProjects, visibleProjectCount],
  );

  const recentProjects = useMemo(() => {
    const byId = new Map(projects.map((p) => [p.id, p]));
    return recentIds.map((id) => byId.get(id)).filter((p): p is Project => Boolean(p));
  }, [projects, recentIds]);

  const hasActiveProjectFilters =
    projectQuery.trim() !== "" ||
    projectStatusFilter !== "all" ||
    projectClientFilter !== "all" ||
    onlyFailedProjects;

  function resetProjectFilters() {
    setProjectQuery("");
    setProjectStatusFilter("all");
    setProjectClientFilter("all");
    setOnlyFailedProjects(false);
    setVisibleProjectCount(PROJECT_PAGE_SIZE);
  }

  function openCloneProject(project: Project) {
    setCloneTarget(project);
    setCloneName(`${project.name} (Kopya)`);
    setCloneCode(project.code ? `${project.code}-K` : "");
    setCloneMode("template");
  }

  function submitCloneProject() {
    if (!cloneTarget) return;
    if (!cloneName.trim()) {
      pushToast("warning", "Proje adı gerekli", "Yeni proje adı boş olamaz.");
      return;
    }
    cloneProject.mutate(
      {
        projectId: cloneTarget.id,
        payload: {
          name: cloneName.trim(),
          code: cloneCode.trim() || undefined,
          mode: cloneMode,
        },
      },
      {
        onSuccess: (data) => {
          setCloneTarget(null);
          chooseProject(data.project);
        },
      },
    );
  }

  function changeViewMode(mode: ProjectsViewMode) {
    setViewMode(mode);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(PROJECTS_VIEW_KEY, mode);
      } catch {
        /* ignore storage quota/privacy restrictions */
      }
    }
  }

  function renderProjectFilters(layout: "rail" | "bar") {
    const statusOptions = [
      { key: "all", label: "Tümü" },
      { key: "active", label: "Aktif" },
      { key: "completed", label: "Tamamlandı" },
      { key: "archived", label: "Arşiv" },
    ] as const;
    return (
      <div
        className={
          layout === "bar"
            ? "flex flex-wrap items-center gap-2.5"
            : "space-y-2.5"
        }
      >
        <div className={layout === "bar" ? "relative min-w-[240px] flex-1" : "relative"}>
          <Search
            size={13}
            className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-faint)]"
            aria-hidden
          />
          <input
            type="search"
            value={projectQuery}
            onChange={(event) => {
              setProjectQuery(event.target.value);
              setVisibleProjectCount(PROJECT_PAGE_SIZE);
            }}
            placeholder="Proje adı, kod, işveren ara…"
            aria-label="Proje ara"
            className="input h-8 pl-8 pr-7 text-xs"
          />
          {projectQuery ? (
            <button
              type="button"
              aria-label="Proje aramasını temizle"
              onClick={() => {
                setProjectQuery("");
                setVisibleProjectCount(PROJECT_PAGE_SIZE);
              }}
              className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-[var(--text-faint)] hover:text-[var(--text)]"
            >
              <X size={12} aria-hidden />
            </button>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-1" role="group" aria-label="Proje durumu filtresi">
          {statusOptions.map((opt) => {
            const activeChip = projectStatusFilter === opt.key;
            return (
              <button
                key={opt.key}
                type="button"
                aria-pressed={activeChip}
                onClick={() => {
                  setProjectStatusFilter(opt.key);
                  setVisibleProjectCount(PROJECT_PAGE_SIZE);
                }}
                className={`rounded-lg border px-2 py-1 text-[11px] font-medium transition-colors ${
                  activeChip
                    ? "border-[color-mix(in_srgb,var(--primary)_45%,var(--border))] bg-[var(--primary-soft)] text-[var(--primary)]"
                    : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)] hover:bg-[var(--surface-3)]"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        <div
          className={
            layout === "bar"
              ? "flex flex-wrap items-center gap-1.5"
              : distinctClients.length >= 2
                ? "grid grid-cols-2 gap-1.5"
                : "grid grid-cols-1"
          }
        >
          <select
            aria-label="Proje sıralama"
            className="input h-8 w-full min-w-0 py-0 text-[11px] leading-none"
            value={projectSort}
            onChange={(event) => {
              setProjectSort(event.target.value as ProjectSortKey);
              setVisibleProjectCount(PROJECT_PAGE_SIZE);
            }}
          >
            <option value="updated">Son güncellenen</option>
            <option value="name">Ad (A→Z)</option>
            <option value="sections">Kesit sayısı</option>
          </select>
          {distinctClients.length >= 2 ? (
            <select
              aria-label="İşveren filtresi"
              className="input h-8 w-full min-w-0 py-0 text-[11px] leading-none"
              value={projectClientFilter}
              onChange={(event) => {
                setProjectClientFilter(event.target.value);
                setVisibleProjectCount(PROJECT_PAGE_SIZE);
              }}
            >
              <option value="all">Tüm işverenler</option>
              {distinctClients.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          ) : null}
        </div>
      </div>
    );
  }

  function togglePinProject(id: string) {
    setPinnedIds((prev) => {
      const next = prev.includes(id) ? prev.filter((item) => item !== id) : [id, ...prev];
      writeStoredIds(PINNED_PROJECTS_KEY, next);
      return next;
    });
  }
  const sectionsQuery = useSessions(selected?.id ?? null, { enabled: Boolean(selected) });
  const rawSections = useMemo(
    () => (selected ? (sectionsQuery.data ?? []) : []),
    [selected, sectionsQuery.data],
  );

  /* Projeye ait tüm kesitler için ardışık KP sürekliliği denetimi */
  const kpContinuity = useMemo(
    () => evaluateProjectKpContinuity(rawSections),
    [rawSections],
  );

  const [sortKey, setSortKey] = useState<"kp" | "name" | "updated" | "status">("kp");
  const sections = useMemo(() => {
    const items = [...rawSections];
    const orderIndex = new Map(kpContinuity.orderedIds.map((id, idx) => [id, idx]));
    items.sort((a, b) => {
      if (sortKey === "kp") {
        return (orderIndex.get(a.id) ?? 0) - (orderIndex.get(b.id) ?? 0);
      }
      if (sortKey === "updated") return b.updated_at.localeCompare(a.updated_at);
      if (sortKey === "status") return a.status.localeCompare(b.status) || a.name.localeCompare(b.name);
      return a.name.localeCompare(b.name, "tr", { numeric: true });
    });
    return items;
  }, [rawSections, sortKey, kpContinuity.orderedIds]);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Project | null>(null);
  const [form, setForm] = useState<ProjectForm>(EMPTY_FORM);
  const [deletingProject, setDeletingProject] = useState<Project | null>(null);
  const [deletingSection, setDeletingSection] = useState<SessionListItem | null>(null);
  const [formsModalSession, setFormsModalSession] = useState<SessionListItem | null>(null);

  /* Yeni kesit (section) oluşturma modal durumu */
  const [sectionDialogOpen, setSectionDialogOpen] = useState(false);
  const [sectionForm, setSectionForm] = useState<SectionForm>({
    section_no: "K-01",
    start_kp: "0+000",
    end_kp: "12+000",
    description: "",
    test_date: new Date().toISOString().slice(0, 10),
    notes: "",
  });

  /* Plan-Profil PDF/CAD çoklu pafta tarama ve taslak kesit üretimi modal durumu */
  const [scanDialogOpen, setScanDialogOpen] = useState(false);
  const [dataCenterOpen, setDataCenterOpen] = useState(false);
  const [sampleModalOpen, setSampleModalOpen] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [showDefaults, setShowDefaults] = useState(false);
  const [showProjectScene, setShowProjectScene] = useState(false);
  const [toolsMenuOpen, setToolsMenuOpen] = useState(false);
  const [projectMenuOpen, setProjectMenuOpen] = useState(false);
  const toolsMenuRef = useRef<HTMLDivElement | null>(null);
  const projectMenuRef = useRef<HTMLDivElement | null>(null);
  const [detailSessionId, setDetailSessionId] = useState<string | null>(null);
  const projectSceneQuery = useProjectScene(
    selected?.id ?? null,
    showProjectScene && Boolean(selected),
  );
  const masterAlignmentPts = (
    (selected?.defaults as Record<string, unknown> | undefined)?.master_alignment as
      | { profile_points?: unknown[] }
      | undefined
  )?.profile_points;
  const canOpenProjectScene =
    rawSections.length > 0 || (Array.isArray(masterAlignmentPts) && masterAlignmentPts.length >= 2);

  useEffect(() => {
    if (!toolsMenuOpen && !projectMenuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (toolsMenuOpen && toolsMenuRef.current && target && !toolsMenuRef.current.contains(target)) {
        setToolsMenuOpen(false);
      }
      if (projectMenuOpen && projectMenuRef.current && target && !projectMenuRef.current.contains(target)) {
        setProjectMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setToolsMenuOpen(false);
        setProjectMenuOpen(false);
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [toolsMenuOpen, projectMenuOpen]);

  /* Yeni kesit eklenirken bir önceki kesitin bitiş KP'sini bul */
  const lastOrderedSection = useMemo(() => {
    if (kpContinuity.orderedIds.length === 0) return null;
    const lastId = kpContinuity.orderedIds[kpContinuity.orderedIds.length - 1];
    return kpContinuity.byId[lastId] ?? null;
  }, [kpContinuity]);

  const modalStartM = parseKpMeters(sectionForm.start_kp);
  const modalEndM = parseKpMeters(sectionForm.end_kp);
  const modalSpanM = modalStartM !== null && modalEndM !== null ? modalEndM - modalStartM : null;
  const modalPrevEndM = lastOrderedSection?.endM ?? null;
  const modalDeltaFromPrevM =
    modalPrevEndM !== null && modalStartM !== null ? modalStartM - modalPrevEndM : null;
  const modalMatchesPrev =
    modalDeltaFromPrevM === null ? true : Math.abs(modalDeltaFromPrevM) <= 0.5;

  const totalSections = projects.reduce((sum, project) => sum + project.section_count, 0);

  function chooseProject(project: Project) {
    setSelectedId(project.id);
    setProject(project);
    setRecentIds((prev) => {
      const next = [project.id, ...prev.filter((id) => id !== project.id)].slice(0, 5);
      writeStoredIds(RECENT_PROJECTS_KEY, next);
      return next;
    });
  }

  function openCreateProject() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setShowDefaults(false);
    setDialogOpen(true);
  }

  function openEditProject(project: Project) {
    setEditing(project);
    const d = project.defaults ?? {};
    const hasDefaults = Boolean(
      d.outside_diameter_mm ||
        d.wall_thickness_mm ||
        d.design_pressure_bar ||
        d.material_grade ||
        d.smys_mpa ||
        d.location_class,
    );
    setShowDefaults(hasDefaults);
    setForm({
      name: project.name,
      code: project.code ?? "",
      client: project.client ?? "",
      contractor: project.contractor ?? "",
      supervisor: project.supervisor ?? "",
      pipeline_length_m: project.pipeline_length_m ?? null,
      status: project.status ?? "active",
      outside_diameter_mm: d.outside_diameter_mm ?? null,
      wall_thickness_mm: d.wall_thickness_mm ?? null,
      design_pressure_bar: d.design_pressure_bar ?? null,
      material_grade: d.material_grade ?? "",
      smys_mpa: d.smys_mpa ?? null,
      location_class: d.location_class ?? "",
      description: project.description ?? "",
    });
    setDialogOpen(true);
  }

  function submitProject() {
    if (!form.name.trim()) {
      pushToast("warning", "Proje adı gerekli", "Proje adı boş olamaz.");
      return;
    }
    const defaults: ProjectDefaults = {};
    if (form.outside_diameter_mm !== null) defaults.outside_diameter_mm = form.outside_diameter_mm;
    if (form.wall_thickness_mm !== null) defaults.wall_thickness_mm = form.wall_thickness_mm;
    if (form.design_pressure_bar !== null) defaults.design_pressure_bar = form.design_pressure_bar;
    if (form.material_grade.trim()) defaults.material_grade = form.material_grade.trim();
    if (form.smys_mpa !== null) defaults.smys_mpa = form.smys_mpa;
    if (form.location_class.trim()) defaults.location_class = form.location_class.trim();

    const payload = {
      name: form.name.trim(),
      code: form.code.trim(),
      client: form.client.trim(),
      contractor: form.contractor.trim(),
      supervisor: form.supervisor.trim(),
      pipeline_length_m: form.pipeline_length_m,
      status: form.status,
      defaults,
      description: form.description.trim(),
    };
    if (editing) {
      updateProject.mutate(
        { id: editing.id, patch: payload },
        {
          onSuccess: (project) => {
            setProject(project);
            setDialogOpen(false);
          },
        },
      );
    } else {
      createProject.mutate(payload, {
        onSuccess: (project) => {
          setSelectedId(project.id);
          setProject(project);
          setDialogOpen(false);
        },
      });
    }
  }

  function openSection(session: SessionListItem) {
    const project = projects.find((item) => item.id === session.project_id) ?? selected;
    if (project) setProject(project);
    openSession.mutate(session.id, {
      onSuccess: () => setTab("geometry"),
    });
  }

  function openSectionForms(session: SessionListItem, formCode?: BotasFormCode | string | null) {
    const project = projects.find((item) => item.id === session.project_id) ?? selected;
    if (project) setProject(project);
    const targetCode = (formCode || session.forms_summary?.first_issue_form_code || "test_data") as BotasFormCode;
    openSession.mutate(session.id, {
      onSuccess: () => openForm(targetCode),
    });
  }

  function openCreateSectionDialog() {
    if (!selected) return;
    /* Varsa son kesitin bitiş KP'sini yeni kesitin başlangıç KP'si olarak öner */
    const suggestedStartM = lastOrderedSection?.endM ?? 0;
    const suggestedEndM = suggestedStartM + 12_000;
    setSectionForm({
      section_no: nextSectionNo(rawSections),
      start_kp: formatKp(suggestedStartM),
      end_kp: formatKp(suggestedEndM),
      description: selected.name,
      test_date: new Date().toISOString().slice(0, 10),
      notes: "",
    });
    setSectionDialogOpen(true);
  }

  function submitCreateSection() {
    if (!selected) return;
    if (modalStartM === null || modalEndM === null) {
      pushToast(
        "warning",
        "KP bilgisi gerekli",
        "Başlangıç ve bitiş KP noktalarını girin (ör. 0+000 ve 12+000).",
      );
      return;
    }
    if (modalEndM <= modalStartM) {
      pushToast(
        "error",
        "Geçersiz KP aralığı",
        `Bitiş KP (${formatKp(modalEndM)}), başlangıç KP (${formatKp(modalStartM)}) değerinden büyük olmalıdır.`,
      );
      return;
    }

    const startFormatted = formatKp(modalStartM);
    const endFormatted = formatKp(modalEndM);
    const sectionNo = sectionForm.section_no.trim() || nextSectionNo(rawSections);
    const lengthM = Math.round((modalEndM - modalStartM) * 100) / 100;

    const inputs = createEmptyInputs();
    const meta: SectionMeta = {
      ...inputs.section_meta,
      section_no: sectionNo,
      description: sectionForm.description.trim() || selected.name,
      start_kp: startFormatted,
      end_kp: endFormatted,
      location: formatKpLocation(startFormatted, endFormatted),
      test_date: sectionForm.test_date || new Date().toISOString().slice(0, 10),
      test_type: "Hidrostatik test",
      notes: sectionForm.notes.trim(),
    };
    inputs.section_meta = meta;
    inputs.geometry.length_m = lengthM;

    const name = `${meta.section_no} · KP ${startFormatted}–${endFormatted} · ${selected.code || selected.name}`;
    createSession.mutate(
      { name, inputs: toApiInputs(inputs), projectId: selected.id },
      {
        onSuccess: ({ session }) => {
          setProject(selected);
          applySessionInputs(session.inputs);
          setSessionMeta({
            id: session.id,
            name: session.name,
            status: session.status,
            revision: session.revision,
          });
          markSaved(session.revision);
          setSectionDialogOpen(false);
          if (!modalMatchesPrev && lastOrderedSection) {
            pushToast(
              "warning",
              "KP süreklilik uyarısı",
              `${lastOrderedSection.sectionLabel} bitiş KP (${lastOrderedSection.endKp}) ile ${sectionNo} başlangıç KP (${startFormatted}) eşleşmiyor.`,
            );
          }
          setTab("geometry");
        },
      },
    );
  }

  function copySection(session: SessionListItem) {
    duplicateSession.mutate({
      id: session.id,
      name: `${session.name} (kopya)`,
    });
  }

  function openScanDialog() {
    if (!selected) return;
    setScanDialogOpen(true);
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Projeler & Kesitler"
        title="Proje kayıtları ve kesit envanteri"
        description="Projeyi seçin, boru kesitlerini başlangıç/bitiş KP noktalarıyla kaydedin, ardışık KP sürekliliğini denetleyin ve istediğiniz kesiti yeniden açın."
        meta={
          <>
            <Badge tone="info">{projects.length} proje</Badge>
            <Badge tone="neutral">{totalSections} kesit</Badge>
            {selected ? <span className="chip">{selected.code || "kod yok"}</span> : null}
            {rawSections.length > 0 ? (
              <Badge tone={kpContinuity.status}>
                {kpContinuity.status === "pass"
                  ? "KP sürekliliği uygun"
                  : kpContinuity.status === "fail"
                    ? "KP uyuşmazlığı var"
                    : "KP eksik"}
              </Badge>
            ) : null}
          </>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div ref={toolsMenuRef} className="relative">
              <Button
                size="lg"
                variant="default"
                aria-expanded={toolsMenuOpen}
                aria-haspopup="menu"
                onClick={() => setToolsMenuOpen((prev) => !prev)}
              >
                <span>Araçlar &amp; İçe Aktar</span>
                <ChevronDown size={15} aria-hidden />
              </Button>
              {toolsMenuOpen ? (
                <div
                  role="menu"
                  aria-label="Proje araçları ve içe aktarma"
                  className="absolute right-0 top-full z-40 mt-1.5 min-w-[230px] rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] p-1.5 shadow-xl"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setToolsMenuOpen(false);
                      setSampleModalOpen(true);
                    }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--text)] transition-colors hover:bg-[var(--surface-2)]"
                  >
                    <Sparkles size={15} className="text-[var(--primary)]" aria-hidden />
                    <span>Örnek Proje Üret</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setToolsMenuOpen(false);
                      setImportModalOpen(true);
                    }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--text)] transition-colors hover:bg-[var(--surface-2)]"
                  >
                    <FileUp size={15} className="text-[var(--primary)]" aria-hidden />
                    <span>Paket / DB İçe Aktar</span>
                  </button>
                </div>
              ) : null}
            </div>
            <Button size="lg" variant="primary" icon={<Plus size={16} />} onClick={openCreateProject}>
              Yeni Proje
            </Button>
          </div>
        }
      />

      <div className="panel flex flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2.5 text-[12px]">
        <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
          <Building2 size={14} className="text-[var(--primary)]" aria-hidden />
          <span>Proje:</span>
          <strong className="font-mono text-[var(--text)]">{num(projects.length, 0)}</strong>
        </span>
        <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
          <Layers size={14} className="text-[var(--primary)]" aria-hidden />
          <span>Toplam kesit:</span>
          <strong className="font-mono text-[var(--text)]">{num(totalSections, 0)}</strong>
        </span>
        {selected ? (
          <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
            <span>Seçili:</span>
            <strong className="text-[var(--text)]">{selected.name}</strong>
            <Badge tone="info">{num(selected.section_count, 0)} kesit</Badge>
          </span>
        ) : null}
        {rawSections.length > 0 ? (
          <>
            <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
              <span>KP sürekliliği:</span>
              <Badge
                tone={
                  kpContinuity.status === "pass"
                    ? "pass"
                    : kpContinuity.status === "fail"
                      ? "fail"
                      : "warning"
                }
              >
                {kpContinuity.status === "pass"
                  ? "Uyumlu"
                  : kpContinuity.status === "fail"
                    ? "Uyuşmazlık"
                    : "Eksik KP"}
              </Badge>
            </span>
            {kpContinuity.totalSectionsLengthM > 0 ? (
              <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
                <span>Σ Section:</span>
                <strong className="font-mono text-[var(--text)]">
                  {num(kpContinuity.totalSectionsLengthM, 0)} m
                </strong>
                {kpContinuity.pipelineSpanM !== null && kpContinuity.pipelineSpanM > 0 ? (
                  <span className="text-[11px] text-[var(--text-faint)]">
                    ({kpContinuity.sumMatchesPipeline
                      ? "hatla eşit"
                      : `fark ${kpContinuity.totalSectionsLengthM - kpContinuity.pipelineSpanM > 0 ? "+" : ""}${num(kpContinuity.totalSectionsLengthM - kpContinuity.pipelineSpanM, 0)} m`})
                  </span>
                ) : null}
              </span>
            ) : null}
          </>
        ) : null}
        <div
          className="ml-auto flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-0.5"
          role="group"
          aria-label="Görünüm modu"
        >
          <button
            type="button"
            aria-pressed={viewMode === "split"}
            onClick={() => changeViewMode("split")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
              viewMode === "split"
                ? "bg-[var(--surface)] text-[var(--text)] shadow-sm"
                : "text-[var(--text-faint)] hover:text-[var(--text)]"
            }`}
          >
            <LayoutGrid size={12} aria-hidden />
            Çalışma Alanı
          </button>
          <button
            type="button"
            aria-pressed={viewMode === "table"}
            onClick={() => changeViewMode("table")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
              viewMode === "table"
                ? "bg-[var(--surface)] text-[var(--text)] shadow-sm"
                : "text-[var(--text-faint)] hover:text-[var(--text)]"
            }`}
          >
            <Table2 size={12} aria-hidden />
            Portföy Tablosu
          </button>
        </div>
      </div>

      {viewMode === "table" ? (
        <div className="space-y-4">
          <div className="panel p-3">{renderProjectFilters("bar")}</div>
          <ProjectPortfolioTable
            projects={filteredProjects}
            allProjects={projects}
            totalCount={projects.length}
            selectedId={selected?.id ?? null}
            pinnedSet={pinnedSet}
            statusFilter={projectStatusFilter}
            onlyFailed={onlyFailedProjects}
            hasActiveFilters={hasActiveProjectFilters}
            bulkPending={bulkUpdateProjectStatus.isPending}
            onTogglePin={togglePinProject}
            onOpenProject={(project) => {
              chooseProject(project);
              changeViewMode("split");
            }}
            onCloneProject={openCloneProject}
            onStatusFilterChange={(nextStatus) => {
              setProjectStatusFilter(nextStatus);
              setVisibleProjectCount(PROJECT_PAGE_SIZE);
            }}
            onToggleOnlyFailed={() => {
              setOnlyFailedProjects((prev) => !prev);
              setVisibleProjectCount(PROJECT_PAGE_SIZE);
            }}
            onBulkStatus={(projectIds, status) =>
              bulkUpdateProjectStatus.mutate({ projectIds, status })
            }
            onResetFilters={resetProjectFilters}
          />
        </div>
      ) : (
        <>
          {showProjectScene && selected ? (
        <SectionCard
          title={`${selected.name} · Birleşik 3D Proje Görünümü`}
          description="Projedeki tüm test bölümleri (ayrı paftalardan yüklenenler dahil) KP ekseninde uç uca birleştirilerek görüntülenir. İstediğiniz segmente tıklayarak bölümü açabilirsiniz."
          icon={Layers}
          action={
            <div className="flex flex-wrap items-center gap-2">
              {projectSceneQuery.data ? (
                <>
                  <Badge tone={projectSceneQuery.data.continuity_ok ? "pass" : "warning"}>
                    {projectSceneQuery.data.section_count} bölüm ·{" "}
                    {num(projectSceneQuery.data.total_length_m, 0)} m
                  </Badge>
                  <Badge tone={projectSceneQuery.data.continuity_ok ? "pass" : "warning"}>
                    {projectSceneQuery.data.continuity_ok ? "Tam KP Zinciri" : "KP Farkı Var"}
                  </Badge>
                </>
              ) : null}
              <Button
                size="sm"
                variant="primary"
                onClick={() => {
                  setProject(selected);
                  setSceneScope("project");
                  useAppStore.getState().setPendingScrollTarget("sahne-3d");
                  setTab("geometry");
                }}
              >
                Saha Sekmesinde Aç
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setShowProjectScene(false)}>
                Gizle
              </Button>
            </div>
          }
          bodyClassName="pt-2"
        >
          {(() => {
            const continuityWarnings =
              projectSceneQuery.data && !projectSceneQuery.data.continuity_ok
                ? (projectSceneQuery.data.warnings ?? []).filter(
                    (w) =>
                      !w.includes("profile_points") &&
                      !w.includes("equipment") &&
                      !w.includes("4 noktadan yaklaşık"),
                  )
                : [];
            return continuityWarnings.length > 0 ? (
              <div className="mb-3">
                <InlineNotice tone="warning" title="Proje KP Sürekliliği Uyarısı">
                  <ul className="list-disc space-y-0.5 pl-4 text-[11.5px]">
                    {continuityWarnings.map((w, idx) => (
                      <li key={`${w}-${idx}`}>{w}</li>
                    ))}
                  </ul>
                </InlineNotice>
              </div>
            ) : null;
          })()}
          {projectSceneQuery.data &&
          projectSceneQuery.data.segments.length > 0 &&
          !projectSceneQuery.data.is_survey_profile ? (
            <div className="mb-3">
              <InlineNotice tone="warning" title="Yaklaşık 3D kot profili">
                Gerçek kot profili eksik olan kesitler 4 kot noktasından yaklaşık türetildi.
              </InlineNotice>
            </div>
          ) : null}
          {projectSceneQuery.isLoading && !projectSceneQuery.data ? (
            <div className="flex min-h-[260px] items-center justify-center text-xs text-[var(--text-muted)]">
              Proje genelindeki test bölümleri 3D görünümde birleştiriliyor...
            </div>
          ) : projectSceneQuery.data && projectSceneQuery.data.segments.length > 0 ? (
            <div className="scene-shell">
              <Suspense
                fallback={
                  <div className="flex min-h-[620px] items-center justify-center text-xs text-[var(--text-muted)] sm:min-h-[600px]">
                    3D saha görünümü yükleniyor...
                  </div>
                }
              >
                <PipelineScene
                  data={projectSceneQuery.data}
                  mode="overview"
                  className="min-h-[620px] sm:min-h-[600px]"
                  onSelectSection={(sid) => setDetailSessionId(sid)}
                  onOpenSession={(sid) =>
                    openSession.mutate(sid, {
                      onSuccess: () => {
                        setSceneScope("section");
                        setTab("geometry");
                      },
                    })
                  }
                />
              </Suspense>
            </div>
          ) : (
            <EmptyState
              title="3D sahne oluşturulamadı"
              description="Seçili projede 3D geometri oluşturacak kesit verisi henüz yok."
              icon={Layers}
            />
          )}
        </SectionCard>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[340px_1fr]">
        <div className="xl:sticky xl:top-16 self-start">
          <SectionCard
            title="Projeler"
            description="Seçim kesit listesini filtreler."
            icon={Building2}
            action={
              <Badge tone="neutral">
                {filteredProjects.length === projects.length
                  ? projects.length
                  : `${filteredProjects.length} / ${projects.length}`}
              </Badge>
            }
          >
            {projects.length === 0 ? (
              <EmptyState
                title="Henüz proje yok"
                description="İlk projeyi oluşturun; kesitler bu proje altında saklanır."
                icon={Building2}
                action={
                  <Button variant="primary" size="sm" icon={<Plus size={13} />} onClick={openCreateProject}>
                    Yeni proje
                  </Button>
                }
              />
            ) : (
              <div className="space-y-2.5">
                {renderProjectFilters("rail")}

                {recentProjects.length >= 2 ? (
                  <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1.5">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
                      Son açılanlar
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {recentProjects.map((rp) => (
                        <button
                          key={rp.id}
                          type="button"
                          onClick={() => chooseProject(rp)}
                          title={rp.name}
                          className={`max-w-[140px] truncate rounded border px-1.5 py-0.5 text-[11.5px] font-medium transition-colors ${
                            rp.id === selected?.id
                              ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                              : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] hover:bg-[var(--surface-3)]"
                          }`}
                        >
                          {rp.code || rp.name}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}

                {filteredProjects.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface-2)] px-3 py-6 text-center">
                    <p className="text-xs font-medium text-[var(--text-soft)]">
                      {projectQuery.trim()
                        ? `"${projectQuery.trim()}" için eşleşen proje yok.`
                        : "Bu filtrelerle eşleşen proje yok."}
                    </p>
                    {hasActiveProjectFilters ? (
                      <Button size="sm" variant="ghost" className="mt-2" onClick={resetProjectFilters}>
                        Filtreleri temizle
                      </Button>
                    ) : null}
                  </div>
                ) : (
                  <>
                    <ul
                      aria-label="Kayıtlı projeler listesi"
                      className="max-h-[calc(100vh-340px)] min-h-[240px] space-y-2 overflow-y-auto scroll-thin pr-1"
                    >
                      {visibleProjects.map((project) => {
                        const active = project.id === selected?.id;
                        const isPinned = pinnedSet.has(project.id);
                        return (
                          <li
                            key={project.id}
                            className={`flex items-stretch rounded-xl border transition-colors ${
                              active
                                ? "border-[color-mix(in_srgb,var(--primary)_45%,var(--border))] bg-[var(--primary-soft)]"
                                : "border-[var(--border)] bg-[var(--surface-2)] hover:bg-[var(--surface-3)]"
                            }`}
                          >
                            <button
                              type="button"
                              aria-current={active ? "true" : undefined}
                              className="min-w-0 flex-1 p-3 text-left"
                              onClick={() => chooseProject(project)}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <span className="min-w-0">
                                  <span className="block truncate text-[12.5px] font-semibold text-[var(--text)]">
                                    {project.name}
                                  </span>
                                  <span className="mt-0.5 block truncate font-mono text-[11px] text-[var(--text-faint)]">
                                    {project.code || "kod yok"} · {project.client || "müşteri yok"}
                                  </span>
                                </span>
                                <Badge tone={active ? "info" : "neutral"}>{project.section_count}</Badge>
                              </div>
                              <div className="mt-2 flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-[var(--text-faint)]">
                                <span>{relativeTime(project.updated_at)}</span>
                                <ProjectHealthBadge project={project} compact />
                                <span className="inline-flex items-center gap-1">
                                  Aç <ArrowRight size={10} />
                                </span>
                              </div>
                            </button>
                            <button
                              type="button"
                              aria-pressed={isPinned}
                              aria-label={
                                isPinned
                                  ? `${project.name} sabitlemesini kaldır`
                                  : `${project.name} projesini sabitle`
                              }
                              title={isPinned ? "Sabitlemeyi kaldır" : "Üste sabitle"}
                              onClick={() => togglePinProject(project.id)}
                              className={`flex shrink-0 items-start rounded-r-xl border-l border-[var(--border)] px-2 pt-3 transition-colors ${
                                isPinned
                                  ? "text-[var(--primary)]"
                                  : "text-[var(--text-faint)] hover:text-[var(--text)]"
                              }`}
                            >
                              <Pin size={13} className={isPinned ? "fill-current" : ""} aria-hidden />
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                    {filteredProjects.length > visibleProjectCount ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="w-full"
                        onClick={() => setVisibleProjectCount((prev) => prev + PROJECT_PAGE_SIZE)}
                      >
                        Daha fazla göster ({filteredProjects.length - visibleProjectCount} kaldı)
                      </Button>
                    ) : null}
                  </>
                )}
              </div>
            )}
          </SectionCard>
        </div>

        <div className="space-y-4">
          <SectionCard
            title={selected ? selected.name : "Kesitler"}
            description={
              selected
                ? selected.description || "Proje açıklaması girilmedi."
                : "Tüm kayıtlı kesitler."
            }
            icon={Layers}
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="md"
                  variant="primary"
                  icon={<Plus size={15} />}
                  disabled={!selected}
                  onClick={openCreateSectionDialog}
                >
                  Yeni Kesit
                </Button>
                {selected ? (
                  <div ref={projectMenuRef} className="relative">
                    <Button
                      size="md"
                      variant="default"
                      icon={<MoreHorizontal size={15} />}
                      aria-expanded={projectMenuOpen}
                      aria-haspopup="menu"
                      onClick={() => setProjectMenuOpen((prev) => !prev)}
                    >
                      <span>Proje İşlemleri</span>
                      <ChevronDown size={14} aria-hidden />
                    </Button>
                    {projectMenuOpen ? (
                      <div
                        role="menu"
                        aria-label="Seçili proje işlemleri"
                        className="absolute right-0 top-full z-40 mt-1.5 min-w-[220px] rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] p-1.5 shadow-xl"
                      >
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setProjectMenuOpen(false);
                            setDataCenterOpen(true);
                          }}
                          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--text)] hover:bg-[var(--surface-2)]"
                        >
                          <Database size={15} className="text-[var(--primary)]" aria-hidden />
                          <span>Proje Veri Merkezi</span>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setProjectMenuOpen(false);
                            openEditProject(selected);
                          }}
                          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--text)] hover:bg-[var(--surface-2)]"
                        >
                          <Pencil size={15} className="text-[var(--text-soft)]" aria-hidden />
                          <span>Proje Bilgilerini Düzenle</span>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setProjectMenuOpen(false);
                            openCloneProject(selected);
                          }}
                          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--text)] hover:bg-[var(--surface-2)]"
                        >
                          <Copy size={15} className="text-[var(--text-soft)]" aria-hidden />
                          <span>Projeyi Kopyala</span>
                        </button>
                        <div className="my-1 border-t border-[var(--border)]" />
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setProjectMenuOpen(false);
                            setDeletingProject(selected);
                          }}
                          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-[var(--danger)] hover:bg-[var(--danger-bg)]"
                        >
                          <Trash2 size={15} aria-hidden />
                          <span>Projeyi Sil</span>
                        </button>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            }
          >
            {selected ? (
              <div className="mb-3 flex flex-wrap items-center gap-2.5">
                <Button
                  size="md"
                  icon={<FileScan size={15} />}
                  onClick={openScanDialog}
                >
                  Plan-Profil Tara
                </Button>
                <Button
                  size="md"
                  variant={showProjectScene ? "primary" : "default"}
                  icon={<Layers size={15} />}
                  disabled={!canOpenProjectScene}
                  aria-pressed={showProjectScene}
                  onClick={() => setShowProjectScene((prev) => !prev)}
                >
                  3D Proje Sahnesi
                </Button>
              </div>
            ) : null}
            {selected ? (
              <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  <p className="eyebrow">Proje kodu &amp; durum</p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <span className="truncate font-mono text-[11.5px] text-[var(--text-soft)]">
                      {selected.code || "—"}
                    </span>
                    <Badge tone={projectStatusTone(selected.status)}>
                      {projectStatusLabel(selected.status)}
                    </Badge>
                  </div>
                </div>
                <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  <p className="eyebrow">Müşteri</p>
                  <p className="mt-1 truncate text-[11.5px] text-[var(--text-soft)]">{selected.client || "—"}</p>
                </div>
                <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  <p className="eyebrow">Yüklenici / Müşavir</p>
                  <p className="mt-1 truncate text-[11.5px] text-[var(--text-soft)]">
                    {selected.contractor || "—"}
                    {selected.supervisor ? ` · ${selected.supervisor}` : ""}
                  </p>
                </div>
                <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  <p className="eyebrow">Varsayılan Boru &amp; Basınç</p>
                  <p className="mt-1 truncate font-mono text-[11px] text-[var(--text-soft)]">
                    {selected.defaults?.outside_diameter_mm
                      ? `OD ${num(selected.defaults.outside_diameter_mm, 0)} × ${num(selected.defaults.wall_thickness_mm ?? null, 1)} mm`
                      : "Tanımlanmadı"}
                    {selected.defaults?.design_pressure_bar
                      ? ` · ${num(selected.defaults.design_pressure_bar, 1)} bar`
                      : ""}
                  </p>
                </div>
                <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  <p className="eyebrow">Son güncelleme</p>
                  <p className="mt-1 truncate text-[11.5px] text-[var(--text-soft)]">{dateTime(selected.updated_at)}</p>
                </div>
              </div>
            ) : null}

            {rawSections.length > 0 ? (
              <div className="mb-3">
                <InlineNotice
                  tone={
                    kpContinuity.status === "pass"
                      ? "success"
                      : kpContinuity.status === "fail"
                        ? "danger"
                        : "warning"
                  }
                  title="Ardışık kesit KP süreklilik kontrolü"
                  icon={GitCompareArrows}
                >
                  <p>{kpContinuity.headline}</p>
                  {kpContinuity.issues.length > 0 ? (
                    <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                      {kpContinuity.issues.map((issue) => (
                        <li key={issue}>{issue}</li>
                      ))}
                    </ul>
                  ) : null}
                </InlineNotice>
              </div>
            ) : null}

            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[10.5px] text-[var(--text-faint)]">
                {sections.length} kesit · sıralama:
              </span>
              <div className="seg-control" role="group" aria-label="Kesit sıralaması">
                {[
                  { key: "kp" as const, label: "KP sırası" },
                  { key: "name" as const, label: "Kesit no" },
                  { key: "updated" as const, label: "Güncelleme" },
                  { key: "status" as const, label: "Durum" },
                ].map((option) => (
                  <button
                    key={option.key}
                    type="button"
                    className="seg-btn"
                    aria-pressed={sortKey === option.key}
                    onClick={() => setSortKey(option.key)}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>

            {sections.length === 0 ? (
              <EmptyState
                title="Bu projede kesit yok"
                description="Yeni kesit oluşturarak başlangıç/bitiş KP noktalarını, geometriyi ve test kayıtlarını bu proje altında toplayın."
                icon={Layers}
                action={
                  <Button variant="primary" size="sm" icon={<Plus size={13} />} disabled={!selected} onClick={openCreateSectionDialog}>
                    Yeni kesit
                  </Button>
                }
              />
            ) : (
              <div className="table-wrap scroll-thin">
                <table className="data">
                  <caption>
                    {selected ? `${selected.code || selected.name} · kesitler` : "Tüm kesitler"}
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Kesit</th>
                      <th scope="col" className="num">Başlangıç KP</th>
                      <th scope="col" className="num">Bitiş KP</th>
                      <th scope="col">KP Sürekliliği</th>
                      <th scope="col">Durum</th>
                      <th scope="col">Form Takibi</th>
                      <th scope="col" className="num">Rev.</th>
                      <th scope="col">Güncelleme</th>
                      <th scope="col">İşlem</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sections.map((session) => {
                      const meta = resolveSectionMeta(session);
                      const check = kpContinuity.byId[session.id];
                      const fs = session.forms_summary;
                      const formTone = !fs
                        ? "neutral"
                        : fs.failed_forms.length > 0
                          ? "fail"
                          : fs.complete
                            ? "pass"
                            : "warning";
                      return (
                        <tr key={session.id}>
                          <td>
                            <span className="block max-w-[260px] truncate font-medium text-[var(--text)]">
                              {meta.section_no ? `${meta.section_no} · ` : ""}
                              {meta.description || session.name}
                            </span>
                            <span className="mt-0.5 block font-mono text-[11px] text-[var(--text-faint)]">
                              {session.name} · {session.id.slice(0, 8)}
                            </span>
                          </td>
                          <td className="num font-mono">
                            {check?.startKp || normalizeKpText(meta.start_kp) || "—"}
                          </td>
                          <td className="num font-mono">
                            {check?.endKp || normalizeKpText(meta.end_kp) || "—"}
                          </td>
                          <td>
                            {check ? (
                              <div className="space-y-0.5">
                                <Badge tone={check.tone}>{check.badgeLabel}</Badge>
                                <span className="block max-w-[230px] text-[11px] leading-snug text-[var(--text-muted)]">
                                  {check.prevCheck
                                    ? `Önceki (${check.prevCheck.prevLabel} bitiş ${check.prevCheck.prevEndKp}) → ${
                                        check.prevCheck.matched
                                          ? "eşleşiyor"
                                          : `${check.prevCheck.deltaM > 0 ? "+" : ""}${Math.round(check.prevCheck.deltaM)} m fark`
                                      }`
                                    : check.lengthM !== null
                                      ? `Uzunluk: ${num(check.lengthM, 0)} m`
                                      : check.detail}
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-[var(--text-faint)]">—</span>
                            )}
                          </td>
                          <td>
                            <Badge tone={statusTone(session.status)}>{statusLabel(session.status)}</Badge>
                          </td>
                          <td>
                            {fs ? (
                              <div className="space-y-1">
                                <div className="flex flex-wrap items-center gap-1">
                                  <Badge tone={formTone}>
                                    {fs.filled_required} / {fs.required_total} Form
                                  </Badge>
                                  {fs.supplementary_filled > 0 ? (
                                    <Badge tone="info">+{fs.supplementary_filled} Ek</Badge>
                                  ) : null}
                                </div>
                                {fs.findings_counts &&
                                (fs.findings_counts.passed +
                                  fs.findings_counts.warning +
                                  fs.findings_counts.failed >
                                  0) ? (
                                  <div className="flex flex-wrap gap-1 font-mono text-[11px]">
                                    <span className="tone-pass">✓{fs.findings_counts.passed}</span>
                                    {fs.findings_counts.warning > 0 ? (
                                      <span className="tone-warning">!{fs.findings_counts.warning}</span>
                                    ) : null}
                                    {fs.findings_counts.failed > 0 ? (
                                      <span className="text-[var(--danger)]">✕{fs.findings_counts.failed}</span>
                                    ) : null}
                                  </div>
                                ) : null}
                                {fs.key_metrics?.air_excess_pct !== undefined &&
                                fs.key_metrics?.air_excess_pct !== null ? (
                                  <span className="block font-mono text-[11px] text-[var(--text-muted)]">
                                    Hava %{num(fs.key_metrics.air_excess_pct, 2)}
                                    {fs.key_metrics.pa_minus_pt_bar !== undefined &&
                                    fs.key_metrics.pa_minus_pt_bar !== null
                                      ? ` · ΔP ${num(fs.key_metrics.pa_minus_pt_bar, 2)}b`
                                      : ""}
                                  </span>
                                ) : fs.failed_forms.length > 0 ? (
                                  <span className="block text-[11px] font-medium text-[var(--danger)]">
                                    {fs.failed_forms.length} form başarısız
                                  </span>
                                ) : fs.missing_required > 0 ? (
                                  <span className="block text-[11px] text-[var(--text-muted)]">
                                    {fs.missing_required} zorunlu eksik
                                  </span>
                                ) : (
                                  <span className="block text-[11px] text-[var(--text-muted)]">
                                    Tüm formlar tamam
                                  </span>
                                )}
                              </div>
                            ) : (
                              <span className="text-[11px] text-[var(--text-faint)]">0 / 11</span>
                            )}
                          </td>
                          <td className="num">{session.revision}</td>
                          <td>
                            <span className="block text-[11.5px] text-[var(--text-soft)]">{relativeTime(session.updated_at)}</span>
                            <span className="block text-[11px] text-[var(--text-faint)]">{dateTime(session.updated_at)}</span>
                          </td>
                          <td>
                            <div className="flex flex-wrap items-center gap-1">
                              <Button size="sm" variant="ghost" icon={<FolderOpen size={11} />} onClick={() => openSection(session)}>
                                Aç
                              </Button>
                              <Button size="sm" variant="primary" icon={<FileCheck2 size={11} />} onClick={() => openSectionForms(session)}>
                                Sıralı İncele
                              </Button>
                              <Button size="sm" variant="ghost" onClick={() => setFormsModalSession(session)}>
                                Özet
                              </Button>
                              <Button size="sm" variant="ghost" icon={<Copy size={11} />} onClick={() => copySection(session)}>
                                Kopyala
                              </Button>
                              <Button size="sm" variant="danger" icon={<Trash2 size={11} />} onClick={() => setDeletingSection(session)}>
                                Sil
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>

          <InlineNotice tone="info" title="Kesit kimliği ve KP kontrolü">
            Yeni kesit eklenirken bir önceki kesitin bitiş KP noktası otomatik olarak başlangıç KP
            alanına önerilir; ayrıca Geometri &amp; Saha sayfasındaki “Kesit kimliği ve KP aralığı”
            kartından da istediğiniz zaman düzenlenebilir.
          </InlineNotice>
        </div>
      </div>
        </>
      )}

      <Modal
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        className="max-w-2xl"
        title={editing ? "Projeyi düzenle" : "Yeni proje"}
        description="Proje adı zorunludur; yüklenici, müşavir ve varsayılan mühendislik parametreleri yeni açılacak kesitlere otomatik devredilir."
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialogOpen(false)}>
              Vazgeç
            </Button>
            <Button
              variant="primary"
              loading={createProject.isPending || updateProject.isPending}
              onClick={submitProject}
            >
              {editing ? "Kaydet" : "Projeyi oluştur"}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <FieldGrid cols={2}>
            <TextField
              label="Proje adı"
              value={form.name}
              onChange={(value) => setForm((current) => ({ ...current, name: value }))}
              placeholder="Doğu Hattı Hidrostatik Testi"
              required
              maxLength={200}
            />
            <TextField
              label="Proje kodu"
              value={form.code}
              onChange={(value) => setForm((current) => ({ ...current, code: value }))}
              placeholder="PRJ-DOGU-12"
              maxLength={64}
            />
            <TextField
              label="Müşteri / İşveren"
              value={form.client}
              onChange={(value) => setForm((current) => ({ ...current, client: value }))}
              placeholder="BOTAŞ"
              maxLength={200}
            />
            <SelectField
              label="Proje durumu"
              value={form.status}
              onChange={(value) =>
                setForm((current) => ({
                  ...current,
                  status: value === "completed" ? "completed" : value === "archived" ? "archived" : "active",
                }))
              }
              options={[
                { value: "active", label: "Aktif" },
                { value: "completed", label: "Tamamlandı" },
                { value: "archived", label: "Arşiv" },
              ]}
            />
            <TextField
              label="Yüklenici"
              value={form.contractor}
              onChange={(value) => setForm((current) => ({ ...current, contractor: value }))}
              placeholder="Ör: XYZ Boru İnşaat A.Ş."
              maxLength={200}
            />
            <TextField
              label="Kontrol / Müşavir"
              value={form.supervisor}
              onChange={(value) => setForm((current) => ({ ...current, supervisor: value }))}
              placeholder="Ör: Denetim Mühendislik"
              maxLength={200}
            />
            <NumberField
              label="Planlanan toplam hat boyu"
              unit="m"
              value={form.pipeline_length_m}
              onChange={(value) => setForm((current) => ({ ...current, pipeline_length_m: value }))}
              min={0}
              placeholder="Ör: 45000"
            />
            <TextField
              label="Açıklama"
              value={form.description}
              onChange={(value) => setForm((current) => ({ ...current, description: value }))}
              placeholder="Kısa kapsam notu"
            />
          </FieldGrid>

          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3">
            <button
              type="button"
              className="flex w-full items-center justify-between text-left text-[12px] font-semibold text-[var(--text-soft)]"
              onClick={() => setShowDefaults((prev) => !prev)}
            >
              <span>Varsayılan Boru &amp; Test Parametreleri (Kesit Mirası)</span>
              <span className="text-[11px] font-normal text-[var(--primary)]">
                {showDefaults ? "Gizle" : "Göster"}
              </span>
            </button>
            {showDefaults ? (
              <div className="mt-3">
                <FieldGrid cols={3}>
                  <NumberField
                    label="Dış çap (OD)"
                    unit="mm"
                    value={form.outside_diameter_mm}
                    onChange={(v) => setForm((c) => ({ ...c, outside_diameter_mm: v }))}
                    min={50}
                    placeholder="1016"
                  />
                  <NumberField
                    label="Et kalınlığı (WT)"
                    unit="mm"
                    value={form.wall_thickness_mm}
                    onChange={(v) => setForm((c) => ({ ...c, wall_thickness_mm: v }))}
                    min={1}
                    placeholder="12.7"
                  />
                  <NumberField
                    label="Dizayn basıncı"
                    unit="bar"
                    value={form.design_pressure_bar}
                    onChange={(v) => setForm((c) => ({ ...c, design_pressure_bar: v }))}
                    min={1}
                    placeholder="75"
                  />
                  <TextField
                    label="Çelik kalitesi"
                    value={form.material_grade}
                    onChange={(v) => setForm((c) => ({ ...c, material_grade: v }))}
                    placeholder="API 5L PSL2 X65..."
                  />
                  <NumberField
                    label="SMYS"
                    unit="MPa"
                    value={form.smys_mpa}
                    onChange={(v) => setForm((c) => ({ ...c, smys_mpa: v }))}
                    min={100}
                    placeholder="450"
                  />
                  <TextField
                    label="Lokasyon sınıfı"
                    value={form.location_class}
                    onChange={(v) => setForm((c) => ({ ...c, location_class: v }))}
                    placeholder="Class 1 - min 1.25 x dizayn basinci"
                  />
                </FieldGrid>
              </div>
            ) : null}
          </div>
        </div>
      </Modal>

      <Modal
        open={sectionDialogOpen}
        onClose={() => setSectionDialogOpen(false)}
        title="Yeni boru kesiti (section) oluştur"
        description={
          selected
            ? `${selected.name} (${selected.code || "proje"}) altına başlangıç ve bitiş KP noktalarıyla yeni kesit kaydedilir.`
            : "Başlangıç ve bitiş KP noktalarını girin."
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setSectionDialogOpen(false)}>
              Vazgeç
            </Button>
            <Button
              variant="primary"
              loading={createSession.isPending}
              onClick={submitCreateSection}
            >
              Kesiti oluştur ve aç
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {lastOrderedSection && lastOrderedSection.endM !== null ? (
            <div
              className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-[11.5px] ${
                modalMatchesPrev
                  ? "border-[var(--success-border)] bg-[var(--success-bg)]"
                  : "border-[var(--warning-border)] bg-[var(--warning-bg)]"
              }`}
            >
              {modalMatchesPrev ? (
                <CheckCircle2 size={14} className="mt-0.5 shrink-0 tone-pass" aria-hidden />
              ) : (
                <AlertTriangle size={14} className="mt-0.5 shrink-0 tone-warning" aria-hidden />
              )}
              <div>
                <p className="font-medium">
                  {modalMatchesPrev
                    ? `Önceki kesit (${lastOrderedSection.sectionLabel}) bitiş KP noktası (${lastOrderedSection.endKp}) ile yeni kesitin başlangıç KP noktası eşleşiyor.`
                    : `KP uyuşmazlığı: Önceki kesit (${lastOrderedSection.sectionLabel}) bitiş KP noktası ${lastOrderedSection.endKp} iken yeni kesit başlangıç KP noktası ${
                        modalStartM !== null ? formatKp(modalStartM) : sectionForm.start_kp || "—"
                      } (${
                        modalDeltaFromPrevM !== null
                          ? `${modalDeltaFromPrevM > 0 ? "+" : ""}${Math.round(modalDeltaFromPrevM)} m fark`
                          : "geçersiz KP"
                      }).`}
                </p>
                {!modalMatchesPrev ? (
                  <button
                    type="button"
                    className="mt-1 text-[10.5px] font-semibold text-[var(--primary)] underline"
                    onClick={() =>
                      setSectionForm((current) => ({
                        ...current,
                        start_kp: lastOrderedSection.endKp,
                      }))
                    }
                  >
                    Başlangıç KP&apos;yi {lastOrderedSection.endKp} olarak eşitle
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          <FieldGrid cols={3}>
            <TextField
              label="Kesit no"
              value={sectionForm.section_no}
              onChange={(value) => setSectionForm((current) => ({ ...current, section_no: value }))}
              placeholder="K-01"
              required
              maxLength={40}
            />
            <TextField
              label="Başlangıç KP"
              value={sectionForm.start_kp}
              onChange={(value) => setSectionForm((current) => ({ ...current, start_kp: value }))}
              placeholder="0+000"
              required
              maxLength={40}
              help={modalStartM !== null ? `${formatKp(modalStartM)} (${num(modalStartM, 0)} m)` : "Ör: 0+000"}
            />
            <TextField
              label="Bitiş KP"
              value={sectionForm.end_kp}
              onChange={(value) => setSectionForm((current) => ({ ...current, end_kp: value }))}
              placeholder="12+000"
              required
              maxLength={40}
              help={
                modalEndM !== null
                  ? `${formatKp(modalEndM)} (${num(modalEndM, 0)} m)${
                      modalSpanM !== null && modalSpanM > 0 ? ` · ΔKP ${num(modalSpanM, 0)} m` : ""
                    }`
                  : "Ör: 12+000"
              }
            />
          </FieldGrid>

          <FieldGrid cols={2}>
            <TextField
              label="Kesit açıklaması"
              value={sectionForm.description}
              onChange={(value) => setSectionForm((current) => ({ ...current, description: value }))}
              placeholder="Bölüm 12–13 · Doğu Hattı"
              maxLength={200}
            />
            <TextField
              label="Test tarihi"
              type="date"
              value={sectionForm.test_date}
              onChange={(value) => setSectionForm((current) => ({ ...current, test_date: value }))}
            />
          </FieldGrid>

          <TextField
            label="Not"
            value={sectionForm.notes}
            onChange={(value) => setSectionForm((current) => ({ ...current, notes: value }))}
            placeholder="Kısa saha notu"
            maxLength={240}
          />
        </div>
      </Modal>

      <PlanProfileScanModal
        open={scanDialogOpen}
        onClose={() => setScanDialogOpen(false)}
        selected={selected}
        rawSections={rawSections}
      />

      <ConfirmDialog
        open={Boolean(deletingProject)}
        title="Proje silinsin mi?"
        message={
          <span>
            <strong>{deletingProject?.name}</strong> ile birlikte bu projeye bağlı tüm test
            bölümleri ve BOTAŞ form kayıtları da silinecek.
          </span>
        }
        confirmLabel="Projeyi sil"
        danger
        onConfirm={() => {
          if (deletingProject) deleteProject.mutate(deletingProject.id);
        }}
        onClose={() => setDeletingProject(null)}
      />

      <ConfirmDialog
        open={Boolean(deletingSection)}
        title="Kesit silinsin mi?"
        message={
          <span>
            <strong>{deletingSection?.name}</strong> arşivlenecek. Bu işlem geri alınabilir kayıt
            bırakır ancak kesit listede görünmez.
          </span>
        }
        confirmLabel="Kesiti sil"
        danger
        onConfirm={() => {
          if (deletingSection) deleteSession.mutate(deletingSection.id);
        }}
        onClose={() => setDeletingSection(null)}
      />

      <SectionFormsModal
        session={formsModalSession}
        onClose={() => setFormsModalSession(null)}
        onOpenSection={openSection}
        onOpenSectionForm={openSectionForms}
      />

      <ProjectDataCenterModal
        open={dataCenterOpen}
        project={selected}
        onClose={() => setDataCenterOpen(false)}
        onProjectCloned={(cloned) => {
          setSelectedId(cloned.id);
          setProject(cloned);
        }}
      />

      <SampleProjectModal
        open={sampleModalOpen}
        onClose={() => setSampleModalOpen(false)}
        onCreated={(created) => {
          setSelectedId(created.id);
          setProject(created);
        }}
      />

      <ProjectImportModal
        open={importModalOpen}
        onClose={() => setImportModalOpen(false)}
        projects={projects}
        selectedProjectId={selected?.id ?? null}
        onImported={(imported) => {
          setSelectedId(imported.id);
          setProject(imported);
        }}
        onSessionImported={(session) => {
          if (session.project_id) {
            setSelectedId(session.project_id);
          }
          setTab("geometry");
        }}
      />
      {detailSessionId ? (
        <Suspense fallback={null}>
          <SectionDetailModal
            sessionId={detailSessionId}
            sections={projectSceneQuery.data?.sections ?? []}
            onClose={() => setDetailSessionId(null)}
            onSelectSection={(sid) => setDetailSessionId(sid)}
            onOpenWorkspace={(sid) =>
              openSession.mutate(sid, {
                onSuccess: () => {
                  setSceneScope("section");
                  setTab("geometry");
                },
              })
            }
          />
        </Suspense>
      ) : null}

      <Modal
        open={Boolean(cloneTarget)}
        onClose={() => setCloneTarget(null)}
        title="Projeyi kopyala"
        description={
          cloneTarget
            ? `${cloneTarget.name} projesini şablon (yalnızca ayar ve kesit iskeleti) veya tüm verileriyle yeni proje olarak kopyalayın.`
            : ""
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setCloneTarget(null)}>
              Vazgeç
            </Button>
            <Button
              variant="primary"
              loading={cloneProject.isPending}
              onClick={submitCloneProject}
            >
              Kopyayı oluştur
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <TextField
            label="Yeni proje adı"
            value={cloneName}
            onChange={setCloneName}
            required
          />
          <TextField
            label="Yeni proje kodu"
            value={cloneCode}
            onChange={setCloneCode}
          />
          <SelectField
            label="Kopyalama modu"
            value={cloneMode}
            onChange={(v) => setCloneMode(v === "full" ? "full" : "template")}
            options={[
              { value: "template", label: "Şablon (boru/KP yapısı, test verisi hariç)" },
              { value: "full", label: "Tam kopya (kesitler ve ölçümler dahil)" },
            ]}
          />
        </div>
      </Modal>
    </div>
  );
}
