import { FileSpreadsheet, X } from "lucide-react";
import { Badge } from "../../../components/ui/Badge";
import type { PlanProfileScanProgress } from "../../../lib/api";
import {
  engineLabel,
  estimateRemainingSeconds,
  formatDuration,
  orientationLabel,
} from "../ocrProgress";

export type PlanProfileQueueStatus = "pending" | "scanning" | "done" | "error";

export interface PlanProfileQueueItem {
  id: string;
  file: File;
  status: PlanProfileQueueStatus;
  progress?: PlanProfileScanProgress | null;
  sectionCount?: number;
  error?: string;
}

export function sheetPercent(item: Pick<PlanProfileQueueItem, "status" | "progress">): number {
  if (item.status === "done") return 100;
  if (item.status === "pending") return 0;
  const raw = item.progress?.percent ?? (item.status === "scanning" ? 2 : 0);
  if (item.status === "scanning") {
    return Math.min(99, Math.max(0, Math.round(raw)));
  }
  return Math.min(100, Math.max(0, Math.round(raw)));
}

export function overallQueuePercent(
  items: readonly Pick<PlanProfileQueueItem, "status" | "progress">[],
): number {
  if (items.length === 0) return 0;
  const sum = items.reduce((acc, item) => {
    if (item.status === "done" || item.status === "error") return acc + 100;
    return acc + sheetPercent(item);
  }, 0);
  return Math.round(sum / items.length);
}

function buildRowSubtext(item: PlanProfileQueueItem): string {
  if (item.status === "error") {
    return item.error || "Tarama başarısız oldu";
  }
  if (item.status === "done") {
    return item.progress?.detail || "Tamamlandı";
  }
  if (item.status === "pending") {
    return "Sırada bekliyor";
  }
  const prog = item.progress;
  if (!prog) return "Hazırlanıyor...";
  const parts: string[] = [];
  if (prog.detail) {
    parts.push(prog.detail);
  } else if (prog.pages_total > 0) {
    parts.push(`Sayfa ${Math.min(prog.pages_done + 1, prog.pages_total)} / ${prog.pages_total}`);
  } else {
    parts.push("İşleniyor...");
  }
  const eng = engineLabel(prog.engine);
  if (eng) parts.push(eng);
  const orient = orientationLabel(prog.orientation_deg);
  if (orient && prog.orientation_deg !== 0) parts.push(`Yön ${orient}`);
  return parts.join(" · ");
}

export function PlanProfileQueueList({
  items,
  isScanning,
  elapsedS,
  progressText,
  onRemove,
  compact = false,
  sectionUnit = "bölüm",
}: {
  items: readonly PlanProfileQueueItem[];
  isScanning: boolean;
  elapsedS: number;
  progressText: string;
  onRemove: (id: string) => void;
  compact?: boolean;
  sectionUnit?: string;
}) {
  const overallPct = overallQueuePercent(items);
  const doneCount = items.filter((it) => it.status === "done").length;
  const errorCount = items.filter((it) => it.status === "error").length;
  const finishedCount = doneCount + errorCount;
  const hasActivity = isScanning || finishedCount > 0 || Boolean(progressText);
  const remainingS = isScanning ? estimateRemainingSeconds(elapsedS, overallPct) : null;
  const activeItem = items.find((it) => it.status === "scanning");

  return (
    <div className="space-y-2">
      {/* Genel ilerleme çubuğu */}
      {hasActivity ? (
        <div
          className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-2"
          role="status"
          aria-live="polite"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <span className="min-w-0 truncate font-medium text-[var(--text)]">
              {isScanning && activeItem
                ? `Genel İlerleme · ${finishedCount + 1}/${items.length} — ${activeItem.file.name}`
                : progressText || `${doneCount}/${items.length} pafta tamamlandı`}
            </span>
            <span className="flex shrink-0 items-center gap-2 font-mono text-[11px]">
              {elapsedS > 0 ? (
                <span className="text-[10.5px] text-[var(--text-muted)]">
                  Geçen {formatDuration(elapsedS)}
                  {remainingS !== null ? ` · Kalan ≈ ${formatDuration(remainingS)}` : ""}
                </span>
              ) : null}
              <strong className="text-[var(--text)] tabular-nums">%{overallPct}</strong>
            </span>
          </div>
          <div
            className="progress-track"
            role="progressbar"
            aria-label="Toplam pafta tarama ilerlemesi"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={overallPct}
          >
            <div
              className={`progress-fill ${
                isScanning
                  ? "is-animated"
                  : errorCount === items.length && errorCount > 0
                    ? "is-error"
                    : "is-ok"
              }`}
              style={{ width: `${overallPct}%` }}
            />
          </div>
          {!isScanning && progressText ? (
            <p className="text-[10.5px] text-[var(--text-muted)]">{progressText}</p>
          ) : null}
        </div>
      ) : null}

      {/* Kuyruktaki her dosya için ayrı yüzde barı */}
      <ul
        className={`${compact ? "max-h-44" : "max-h-56"} space-y-1.5 overflow-y-auto scroll-thin pr-1`}
      >
        {items.map((item, idx) => {
          const pct = sheetPercent(item);
          const subtext = buildRowSubtext(item);
          const showBar = hasActivity || item.status !== "pending";
          return (
            <li
              key={item.id}
              className="space-y-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-[11.5px]"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-1.5">
                  {!compact ? (
                    <FileSpreadsheet
                      size={13}
                      className="shrink-0 text-[var(--text-muted)]"
                      aria-hidden
                    />
                  ) : null}
                  <span className="font-mono text-[10px] text-[var(--text-faint)]">#{idx + 1}</span>
                  <span className="truncate font-medium text-[var(--text)]" title={item.file.name}>
                    {item.file.name}
                  </span>
                  <span className="shrink-0 text-[10px] text-[var(--text-faint)]">
                    ({(item.file.size / 1024).toFixed(0)} KB)
                  </span>
                </span>
                <span className="flex shrink-0 items-center gap-1.5">
                  {item.status === "scanning" ? (
                    <Badge tone="info">%{pct}</Badge>
                  ) : item.status === "done" ? (
                    <Badge tone="pass">
                      {item.sectionCount ?? 0} {sectionUnit}
                    </Badge>
                  ) : item.status === "error" ? (
                    <span title={item.error}>
                      <Badge tone="fail">Hata</Badge>
                    </span>
                  ) : (
                    <Badge tone="neutral">Bekliyor</Badge>
                  )}
                  <button
                    type="button"
                    disabled={isScanning}
                    onClick={() => onRemove(item.id)}
                    aria-label={`${item.file.name} paftasını kaldır`}
                    className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger)] disabled:opacity-40"
                  >
                    <X size={12} aria-hidden />
                  </button>
                </span>
              </div>

              {showBar ? (
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`min-w-0 truncate text-[10.5px] ${
                      item.status === "error"
                        ? "text-[var(--danger)]"
                        : "text-[var(--text-muted)]"
                    }`}
                    title={subtext}
                  >
                    {subtext}
                  </span>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <div
                      className="progress-track is-sm w-24 sm:w-32"
                      role="progressbar"
                      aria-label={`${item.file.name} ilerlemesi`}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={pct}
                    >
                      <div
                        className={`progress-fill ${
                          item.status === "scanning"
                            ? "is-animated"
                            : item.status === "done"
                              ? "is-ok"
                              : item.status === "error"
                                ? "is-error"
                                : ""
                        }`}
                        style={{
                          width: `${item.status === "error" ? Math.max(8, pct) : pct}%`,
                        }}
                      />
                    </div>
                    <span className="w-8 text-right font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                      %{pct}
                    </span>
                  </div>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
