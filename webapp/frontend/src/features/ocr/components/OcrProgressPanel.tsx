import clsx from "clsx";
import { CheckCircle2, Loader2 } from "lucide-react";
import {
  engineLabel,
  estimateRemainingSeconds,
  formatDuration,
  isIndeterminate,
  orientationLabel,
  overallPercent,
  type PageProgress,
} from "../ocrProgress";
import { STAGES, type StageKey } from "../ocrStages";

interface Props {
  stage: StageKey;
  pageProgress: PageProgress | null;
  elapsedS: number;
  timeoutS?: number;
  stageNote: string | null;
  engine?: string | null;
  orientationDeg?: number | null;
  fileName?: string | null;
}

/** Tek dosya / aktif dosya için toplam yüzde, aşama adımları ve sayfa ilerlemesi. */
export default function OcrProgressPanel({
  stage,
  pageProgress,
  elapsedS,
  timeoutS = 600,
  stageNote,
  engine,
  orientationDeg,
  fileName,
}: Props) {
  const activeIndex = Math.max(
    0,
    STAGES.findIndex((item) => item.key === stage),
  );
  const indeterminate = isIndeterminate(stage, pageProgress);
  const percent = overallPercent(stage, pageProgress);
  const remaining = estimateRemainingSeconds(elapsedS, percent);
  const engineText = engineLabel(engine);
  const orientationText = orientationLabel(orientationDeg);
  const pageText =
    pageProgress && pageProgress.total > 0
      ? `Sayfa ${pageProgress.done} / ${pageProgress.total} okunuyor`
      : null;
  const detail = [
    pageText,
    engineText ? `Motor: ${engineText}` : null,
    orientationText ? `Yön: ${orientationText}` : null,
  ].filter(Boolean);
  const stageLabel = STAGES[activeIndex].label;

  return (
    <div className="panel-soft mt-4 p-4" aria-busy="true" data-testid="ocr-progress-panel">
      {/* Ekran okuyucu duyurusu yalnızca aşama değişince güncellenir (her yoklamada değil). */}
      <p className="sr-only" role="status" aria-live="polite">
        Analiz sürüyor: {stageLabel}
        {fileName ? ` · ${fileName}` : ""}
      </p>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-[var(--text)]">
            <Loader2
              size={15}
              className="animate-spin text-[var(--primary)] motion-reduce:animate-none"
              aria-hidden="true"
            />
            {stageLabel}
            {fileName ? (
              <span className="max-w-[240px] truncate rounded-md border border-[var(--border)] bg-[var(--surface-3)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-soft)]">
                {fileName}
              </span>
            ) : null}
          </p>
          {detail.length > 0 ? (
            <p className="mt-1 text-xs text-[var(--text-muted)]">{detail.join(" · ")}</p>
          ) : null}
        </div>
        <div className="text-right">
          <p className="numeric text-3xl font-bold leading-none text-[var(--text)]">
            {indeterminate ? "…" : `${percent}%`}
          </p>
          <p className="numeric mt-1 text-[11px] text-[var(--text-faint)]">
            Geçen {formatDuration(elapsedS)}
            {remaining !== null ? ` · tahmini kalan ≈ ${formatDuration(remaining)}` : ""}
            {` · ${timeoutS} sn sınırı`}
          </p>
        </div>
      </div>

      <div
        className="progress-track mt-3.5"
        role="progressbar"
        aria-label="Toplam OCR ilerlemesi"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : percent}
        aria-valuetext={indeterminate ? "Sayfa sayısı belirleniyor" : `%${percent} (tahmini)`}
      >
        <div
          className={clsx("progress-fill is-animated", indeterminate && "is-indeterminate")}
          style={indeterminate ? undefined : { width: `${percent}%` }}
        />
      </div>

      <ol className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {STAGES.map((item, index) => {
          const completed = index < activeIndex;
          const active = index === activeIndex;
          return (
            <li
              key={item.key}
              aria-current={active ? "step" : undefined}
              className="flex flex-col items-center text-center"
            >
              <span
                className={clsx(
                  "grid h-7 w-7 place-items-center rounded-full border-2 text-xs font-bold",
                  completed
                    ? "border-[var(--success)] bg-[var(--success)] text-[#04140d]"
                    : active
                      ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-ink)] shadow-[0_0_0_5px_var(--primary-soft)]"
                      : "border-[var(--border-strong)] bg-[var(--surface-2)] text-[var(--text-faint)]",
                )}
              >
                {completed ? <CheckCircle2 size={14} aria-hidden="true" /> : index + 1}
              </span>
              <span
                className={clsx(
                  "mt-1.5 text-xs font-semibold",
                  active ? "text-[var(--text)]" : "text-[var(--text-soft)]",
                )}
              >
                {item.label}
              </span>
              <span className="numeric text-[10.5px] text-[var(--text-faint)]">
                {completed
                  ? "Tamamlandı"
                  : active
                    ? item.key === "extract" && pageProgress
                      ? `${pageProgress.done} / ${pageProgress.total} sayfa`
                      : "Sürüyor"
                    : "Bekliyor"}
              </span>
            </li>
          );
        })}
      </ol>

      {pageProgress && pageProgress.total > 0 ? (
        <div className="mt-3.5 space-y-1">
          <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
            <span>Sayfa OCR ilerlemesi</span>
            <span className="numeric font-semibold text-[var(--primary)]">
              {pageProgress.done} / {pageProgress.total}
            </span>
          </div>
          <div
            className="progress-track is-sm"
            role="progressbar"
            aria-label="OCR sayfa ilerlemesi"
            aria-valuemin={0}
            aria-valuemax={pageProgress.total}
            aria-valuenow={pageProgress.done}
          >
            <div
              className="progress-fill"
              style={{
                width: `${Math.min(100, Math.round((pageProgress.done / pageProgress.total) * 100))}%`,
              }}
            />
          </div>
        </div>
      ) : null}

      {stageNote ? (
        <p className="mt-2.5 text-[11px] leading-relaxed text-[var(--text-faint)]">{stageNote}</p>
      ) : null}
    </div>
  );
}
