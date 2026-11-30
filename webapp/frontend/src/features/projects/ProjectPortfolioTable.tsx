import { useMemo, useState } from "react";
import { Archive, ArrowRight, Building2, CheckCircle2, Copy, Download, Pin, PlayCircle } from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { SectionCard } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/State";
import { num, relativeTime } from "../../lib/format";
import type { Project, ProjectStatus } from "../../lib/types";

const PORTFOLIO_PAGE_SIZE = 25;

export function projectStatusLabel(status?: ProjectStatus): string {
  if (status === "completed") return "Tamamlandı";
  if (status === "archived") return "Arşiv";
  return "Aktif";
}

export function projectStatusTone(status?: ProjectStatus): "pass" | "info" | "neutral" {
  if (status === "completed") return "pass";
  if (status === "archived") return "neutral";
  return "info";
}

/**
 * Renders a compact traffic-light summary badge derived from project.health.
 */
export function ProjectHealthBadge({
  project,
  compact = false,
}: {
  project: Project;
  compact?: boolean;
}) {
  if (project.section_count === 0) {
    if (compact) return null;
    return <span className="text-[11px] text-[var(--text-faint)]">Kesit yok</span>;
  }
  const h = project.health;
  if (!h) {
    if (compact) return null;
    return <Badge tone="neutral">Bekliyor</Badge>;
  }
  if (h.failed_sections > 0) {
    return (
      <span className="inline-flex flex-wrap items-center gap-1">
        <Badge tone="fail">{h.failed_sections} başarısız</Badge>
        {!compact && h.passed_sections > 0 ? (
          <Badge tone="pass">{h.passed_sections} uygun</Badge>
        ) : null}
      </span>
    );
  }
  if (h.passed_sections > 0) {
    return (
      <Badge tone="pass">
        {h.passed_sections}/{project.section_count} uygun
      </Badge>
    );
  }
  if (compact) return null;
  if (h.completed_sections > 0) {
    return (
      <Badge tone="neutral">
        {h.completed_sections}/{project.section_count} tamam
      </Badge>
    );
  }
  return <Badge tone="neutral">Bekliyor</Badge>;
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? "");
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

/**
 * Exports project rows to a UTF-8 BOM CSV file compatible with Excel.
 */
export function exportProjectsCsv(rows: Project[]): void {
  if (typeof window === "undefined" || typeof document === "undefined" || rows.length === 0) {
    return;
  }
  const header = [
    "Kod",
    "Proje Adı",
    "İşveren",
    "Yüklenici",
    "Kontrol Mühendisi",
    "Hat Uzunluğu (m)",
    "Kesit Sayısı",
    "Uygun Kesit",
    "Başarısız Kesit",
    "Bekleyen Kesit",
    "Durum",
    "Güncelleme",
  ];
  const lines = [
    header.map(escapeCsvCell).join(","),
    ...rows.map((p) => {
      const h = p.health;
      return [
        p.code || "",
        p.name,
        p.client || "",
        p.contractor || "",
        p.supervisor || "",
        p.pipeline_length_m ?? "",
        p.section_count,
        h?.passed_sections ?? 0,
        h?.failed_sections ?? 0,
        h?.pending_sections ?? p.section_count,
        projectStatusLabel(p.status),
        p.updated_at,
      ]
        .map(escapeCsvCell)
        .join(",");
    }),
  ];
  const csvContent = `\uFEFF${lines.join("\r\n")}`;
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `hydro-projeler-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export interface ProjectPortfolioTableProps {
  projects: Project[];
  allProjects: Project[];
  totalCount: number;
  selectedId: string | null;
  pinnedSet: Set<string>;
  statusFilter: "all" | "active" | "completed" | "archived";
  onlyFailed: boolean;
  hasActiveFilters: boolean;
  bulkPending: boolean;
  onTogglePin: (projectId: string) => void;
  onOpenProject: (project: Project) => void;
  onCloneProject: (project: Project) => void;
  onStatusFilterChange: (status: "all" | "active" | "completed" | "archived") => void;
  onToggleOnlyFailed: () => void;
  onBulkStatus: (projectIds: string[], status: ProjectStatus) => void;
  onResetFilters: () => void;
}

export function ProjectPortfolioTable({
  projects,
  allProjects,
  totalCount,
  selectedId,
  pinnedSet,
  statusFilter,
  onlyFailed,
  hasActiveFilters,
  bulkPending,
  onTogglePin,
  onOpenProject,
  onCloneProject,
  onStatusFilterChange,
  onToggleOnlyFailed,
  onBulkStatus,
  onResetFilters,
}: ProjectPortfolioTableProps) {
  const [checkedIds, setCheckedIds] = useState<Set<string>>(() => new Set());
  const [visibleCount, setVisibleCount] = useState(PORTFOLIO_PAGE_SIZE);

  const kpi = useMemo(() => {
    let activeCount = 0;
    let completedCount = 0;
    let failingProjectCount = 0;
    for (const p of allProjects) {
      const st = p.status || "active";
      if (st === "active") activeCount += 1;
      if (st === "completed") completedCount += 1;
      if ((p.health?.failed_sections ?? 0) > 0) failingProjectCount += 1;
    }
    const filteredLengthM = projects.reduce((sum, p) => sum + (p.pipeline_length_m ?? 0), 0);
    return { activeCount, completedCount, failingProjectCount, filteredLengthM };
  }, [allProjects, projects]);

  const visibleRows = useMemo(
    () => projects.slice(0, visibleCount),
    [projects, visibleCount],
  );

  const projectIdSet = useMemo(() => new Set(projects.map((p) => p.id)), [projects]);
  const selectedIds = useMemo(
    () => Array.from(checkedIds).filter((id) => projectIdSet.has(id)),
    [checkedIds, projectIdSet],
  );
  const selectedRows = useMemo(() => {
    const idSet = new Set(selectedIds);
    return projects.filter((p) => idSet.has(p.id));
  }, [projects, selectedIds]);

  const allVisibleChecked =
    visibleRows.length > 0 && visibleRows.every((p) => checkedIds.has(p.id));

  function toggleRow(id: string) {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAllVisible() {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      if (allVisibleChecked) {
        for (const p of visibleRows) next.delete(p.id);
      } else {
        for (const p of visibleRows) next.add(p.id);
      }
      return next;
    });
  }

  function runBulkStatus(status: ProjectStatus) {
    if (selectedIds.length === 0) return;
    onBulkStatus(selectedIds, status);
    setCheckedIds(new Set());
  }

  return (
    <SectionCard
      title="Proje Portföy Tablosu"
      description={
        projects.length === totalCount
          ? `${totalCount} proje listeleniyor. Çoklu seçimle durum güncelleyebilir veya CSV olarak dışa aktarabilirsiniz.`
          : `${projects.length} / ${totalCount} proje filtrelenmiş durumda.`
      }
      icon={Building2}
      action={
        <Button
          size="sm"
          variant="ghost"
          icon={<Download size={13} />}
          disabled={projects.length === 0}
          onClick={() => exportProjectsCsv(projects)}
        >
          CSV İndir
        </Button>
      }
    >
      {allProjects.length > 0 ? (
        <div
          className="mb-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4"
          role="region"
          aria-label="Portföy özet metrikleri"
        >
          <button
            type="button"
            aria-pressed={statusFilter === "active"}
            onClick={() => onStatusFilterChange(statusFilter === "active" ? "all" : "active")}
            className={`rounded-xl border px-3 py-2 text-left transition-colors ${
              statusFilter === "active"
                ? "border-[color-mix(in_srgb,var(--primary)_45%,var(--border))] bg-[var(--primary-soft)]"
                : "border-[var(--border)] bg-[var(--surface-2)] hover:bg-[var(--surface-3)]"
            }`}
          >
            <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
              Aktif Projeler
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text)]">
              {num(kpi.activeCount, 0)}
            </div>
          </button>
          <button
            type="button"
            aria-pressed={statusFilter === "completed"}
            onClick={() => onStatusFilterChange(statusFilter === "completed" ? "all" : "completed")}
            className={`rounded-xl border px-3 py-2 text-left transition-colors ${
              statusFilter === "completed"
                ? "border-[var(--success-border)] bg-[var(--success-bg)]"
                : "border-[var(--border)] bg-[var(--surface-2)] hover:bg-[var(--surface-3)]"
            }`}
          >
            <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
              Tamamlanan
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text)]">
              {num(kpi.completedCount, 0)}
            </div>
          </button>
          <button
            type="button"
            aria-pressed={onlyFailed}
            onClick={onToggleOnlyFailed}
            className={`rounded-xl border px-3 py-2 text-left transition-colors ${
              onlyFailed
                ? "border-[var(--danger-border)] bg-[var(--danger-bg)]"
                : kpi.failingProjectCount > 0
                  ? "border-[color-mix(in_srgb,var(--danger)_30%,var(--border))] bg-[var(--surface-2)] hover:bg-[var(--surface-3)]"
                  : "border-[var(--border)] bg-[var(--surface-2)] hover:bg-[var(--surface-3)]"
            }`}
          >
            <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
              Başarısız Kesitli
            </div>
            <div
              className={`mt-0.5 font-mono text-base font-semibold tabular-nums ${
                kpi.failingProjectCount > 0 ? "text-[var(--danger)]" : "text-[var(--text)]"
              }`}
            >
              {num(kpi.failingProjectCount, 0)}
            </div>
          </button>
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
            <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
              Filtrelenen Hat
            </div>
            <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text)]">
              {kpi.filteredLengthM >= 1000
                ? `${num(kpi.filteredLengthM / 1000, 1)} km`
                : `${num(kpi.filteredLengthM, 0)} m`}
            </div>
          </div>
        </div>
      ) : null}
      {selectedIds.length > 0 ? (
        <div
          className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[color-mix(in_srgb,var(--primary)_40%,var(--border))] bg-[var(--primary-soft)] px-3 py-2 text-xs"
          role="region"
          aria-label="Toplu proje işlemleri"
        >
          <span className="font-semibold text-[var(--primary)]">
            {selectedIds.length} proje seçildi
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              size="sm"
              variant="ghost"
              icon={<Archive size={13} />}
              disabled={bulkPending}
              onClick={() => runBulkStatus("archived")}
            >
              Arşivle
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<PlayCircle size={13} />}
              disabled={bulkPending}
              onClick={() => runBulkStatus("active")}
            >
              Aktif Yap
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<CheckCircle2 size={13} />}
              disabled={bulkPending}
              onClick={() => runBulkStatus("completed")}
            >
              Tamamlandı
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<Download size={13} />}
              onClick={() => exportProjectsCsv(selectedRows)}
            >
              Seçiliyi CSV İndir
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setCheckedIds(new Set())}>
              Seçimi temizle
            </Button>
          </div>
        </div>
      ) : null}

      {projects.length === 0 ? (
        <EmptyState
          title="Eşleşen proje bulunamadı"
          description="Arama veya durum/işveren filtrelerini sıfırlayarak tüm projeleri görüntüleyebilirsiniz."
          icon={Building2}
          action={
            hasActiveFilters ? (
              <Button size="sm" variant="primary" onClick={onResetFilters}>
                Filtreleri temizle
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          <div className="max-h-[68vh] overflow-auto rounded-xl border border-[var(--border)] scroll-thin">
            <table
              className="w-full border-collapse text-left text-xs"
              aria-label="Proje portföy tablosu"
            >
              <thead className="sticky top-0 z-10 border-b border-[var(--border)] bg-[var(--surface-2)] text-[11px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
                <tr>
                  <th className="w-9 px-3 py-2.5">
                    <input
                      type="checkbox"
                      checked={allVisibleChecked}
                      onChange={toggleAllVisible}
                      aria-label="Görünür projelerin tümünü seç"
                      className="h-3.5 w-3.5 accent-[var(--primary)]"
                    />
                  </th>
                  <th className="w-8 px-1 py-2.5 text-center" aria-label="Sabitle" title="Sabitle">
                    <Pin size={12} className="mx-auto text-[var(--text-faint)]" aria-hidden />
                  </th>
                  <th className="px-3 py-2.5">Proje</th>
                  <th className="px-3 py-2.5">İşveren / Yüklenici</th>
                  <th className="px-3 py-2.5 text-right">Kesit</th>
                  <th className="px-3 py-2.5 text-right">Hat (m)</th>
                  <th className="px-3 py-2.5">Test Sağlığı</th>
                  <th className="px-3 py-2.5">Durum</th>
                  <th className="px-3 py-2.5 text-right">İşlem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)] bg-[var(--surface)]">
                {visibleRows.map((project) => {
                  const isSelected = project.id === selectedId;
                  const isPinned = pinnedSet.has(project.id);
                  const isChecked = checkedIds.has(project.id);
                  return (
                    <tr
                      key={project.id}
                      className={`transition-colors ${
                        isSelected
                          ? "bg-[var(--primary-soft)]/60"
                          : "hover:bg-[var(--surface-2)]"
                      }`}
                    >
                      <td className="px-3 py-2.5 align-middle">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleRow(project.id)}
                          aria-label={`${project.name} projesini seç`}
                          className="h-3.5 w-3.5 accent-[var(--primary)]"
                        />
                      </td>
                      <td className="px-1 py-2.5 align-middle">
                        <button
                          type="button"
                          aria-pressed={isPinned}
                          aria-label={
                            isPinned
                              ? `${project.name} sabitlemesini kaldır`
                              : `${project.name} projesini sabitle`
                          }
                          title={isPinned ? "Sabitlemeyi kaldır" : "Üste sabitle"}
                          onClick={() => onTogglePin(project.id)}
                          className={`rounded p-1 transition-colors ${
                            isPinned
                              ? "text-[var(--primary)]"
                              : "text-[var(--text-faint)] hover:text-[var(--text)]"
                          }`}
                        >
                          <Pin size={13} className={isPinned ? "fill-current" : ""} aria-hidden />
                        </button>
                      </td>
                      <td className="px-3 py-2.5 align-middle">
                        <div className="font-semibold text-[var(--text)]">{project.name}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-2 font-mono text-[10.5px] text-[var(--text-faint)]">
                          <span>{project.code || "kod yok"}</span>
                          <span>·</span>
                          <span>{relativeTime(project.updated_at)}</span>
                        </div>
                      </td>
                      <td className="px-3 py-2.5 align-middle">
                        <div className="text-[var(--text)]">{project.client || "—"}</div>
                        {project.contractor ? (
                          <div className="text-[11px] text-[var(--text-faint)]">
                            {project.contractor}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-[var(--text)] align-middle">
                        {num(project.section_count, 0)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-[var(--text-soft)] align-middle">
                        {project.pipeline_length_m ? num(project.pipeline_length_m, 0) : "—"}
                      </td>
                      <td className="px-3 py-2.5 align-middle">
                        <ProjectHealthBadge project={project} />
                      </td>
                      <td className="px-3 py-2.5 align-middle">
                        <Badge tone={projectStatusTone(project.status)}>
                          {projectStatusLabel(project.status)}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 text-right align-middle">
                        <div className="inline-flex items-center justify-end gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<Copy size={12} />}
                            onClick={() => onCloneProject(project)}
                            aria-label={`${project.name} projesini şablon olarak kopyala`}
                            title="Şablon olarak kopyala"
                          />
                          <Button
                            size="sm"
                            variant={isSelected ? "primary" : "ghost"}
                            icon={<ArrowRight size={12} />}
                            onClick={() => onOpenProject(project)}
                            aria-label={`${project.name} projesini aç`}
                          >
                            Aç
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {projects.length > visibleCount ? (
            <div className="flex items-center justify-between text-xs text-[var(--text-faint)]">
              <span>
                Gösterilen: {visibleRows.length} / {projects.length}
              </span>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setVisibleCount((prev) => prev + PORTFOLIO_PAGE_SIZE)}
              >
                Daha fazla göster ({projects.length - visibleCount} kaldı)
              </Button>
            </div>
          ) : null}
        </div>
      )}
    </SectionCard>
  );
}
