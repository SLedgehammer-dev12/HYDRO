import type { StageKey } from "./ocrStages";

/** Aşama başına toplam ilerleme aralığı (yüzde). OCR en ağır aşama olduğundan en geniş paya sahiptir. */
const STAGE_RANGE: Record<StageKey, readonly [number, number]> = {
  upload: [0, 5],
  extract: [5, 75],
  parse: [75, 90],
  compare: [90, 100],
};

export interface PageProgress {
  done: number;
  total: number;
}

/** Aşama ve sayfa ilerlemesinden 0–100 arası tahmini toplam yüzde üretir. */
export function overallPercent(stage: StageKey, pages?: PageProgress | null): number {
  const [low, high] = STAGE_RANGE[stage];
  if (stage === "extract" && pages && pages.total > 0) {
    const ratio = Math.min(1, Math.max(0, pages.done / pages.total));
    return Math.round(low + (high - low) * ratio);
  }
  return low;
}

/** Sayfa sayısı henüz bilinmeyen OCR aşaması belirsiz (indeterminate) gösterilir. */
export function isIndeterminate(stage: StageKey, pages?: PageProgress | null): boolean {
  return stage === "extract" && !(pages && pages.total > 0);
}

/**
 * Tahmini kalan süre (sn). İlk %10 ve ilk 5 sn güvenilir olmadığından `null` döner;
 * böylece ekranda sıçrayan tahminler görünmez.
 */
export function estimateRemainingSeconds(elapsedS: number, percent: number): number | null {
  if (!Number.isFinite(elapsedS) || !Number.isFinite(percent)) return null;
  if (elapsedS < 5 || percent < 10 || percent >= 100) return null;
  return Math.max(1, Math.round((elapsedS * (100 - percent)) / percent));
}

export function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.round(totalSeconds));
  if (seconds < 60) return `${seconds} sn`;
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return rest === 0 ? `${minutes} dk` : `${minutes} dk ${rest} sn`;
}

const ENGINE_LABELS: Record<string, string> = {
  vision: "macOS Vision",
  macos_vision: "macOS Vision",
  tesseract: "Tesseract",
  windows_ocr: "Windows OCR",
  rapidocr: "RapidOCR",
  libredwg: "LibreDWG",
  ezdxf: "ezdxf",
  fitz: "PyMuPDF",
};

export function engineLabel(engine: string | null | undefined): string | null {
  const key = (engine ?? "").trim().toLowerCase();
  if (!key) return null;
  return ENGINE_LABELS[key] ?? engine ?? null;
}

export function orientationLabel(degrees: number | null | undefined): string | null {
  if (typeof degrees !== "number" || !Number.isFinite(degrees)) return null;
  return `${((Math.round(degrees) % 360) + 360) % 360}°`;
}

export type QueueItemStatus = "pending" | "analyzing" | "succeeded" | "failed" | "cancelled";

export interface QueueProgressItem {
  status: QueueItemStatus;
  progress?: { percent: number } | null;
}

/** Satırdaki mini çubuğun yüzdesi. */
export function rowPercent(item: QueueProgressItem): number {
  if (item.status === "succeeded") return 100;
  if (item.status === "pending") return 0;
  return Math.min(100, Math.max(0, item.progress?.percent ?? 0));
}

/** Toplu kuyruk yüzdesi: biten (başarılı/hatalı/iptal) dosyalar %100, çalışan dosya kendi yüzdesi sayılır. */
export function batchPercent(items: readonly QueueProgressItem[]): number {
  if (items.length === 0) return 0;
  const total = items.reduce((sum, item) => {
    if (item.status === "failed" || item.status === "cancelled") return sum + 100;
    return sum + rowPercent(item);
  }, 0);
  return Math.round(total / items.length);
}
