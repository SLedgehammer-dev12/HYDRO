import { useEffect, useRef, useState, type ClipboardEvent, type ReactNode } from "react";
import { ClipboardPaste, GripHorizontal, Maximize2, Minimize2, Plus } from "lucide-react";
import { useAppStore } from "../../store/useAppStore";
import { Button } from "../../components/ui/Button";
import { isTabularClipboard } from "./pasteUtils";

export type DraftData = Record<string, unknown>;

export function toRecord(val: unknown): Record<string, unknown> {
  return val && typeof val === "object" && !Array.isArray(val) ? (val as Record<string, unknown>) : {};
}

export function toList(val: unknown): Array<Record<string, unknown>> {
  return Array.isArray(val)
    ? (val.filter((item) => item && typeof item === "object") as Array<Record<string, unknown>>)
    : [];
}

export function numVal(obj: Record<string, unknown>, key: string): string {
  const v = obj[key];
  if (v === null || v === undefined || v === "") return "";
  return String(v);
}

export function strVal(obj: Record<string, unknown>, key: string): string {
  const v = obj[key];
  return v === null || v === undefined ? "" : String(v);
}

export function CellInput({
  id,
  value,
  onChange,
  placeholder = "—",
  type = "text",
  align = "right",
  ariaLabel,
  className = "",
}: {
  id?: string;
  value: string;
  onChange: (next: string) => void;
  placeholder?: string;
  type?: "text" | "number";
  align?: "left" | "right";
  ariaLabel: string;
  className?: string;
}) {
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState(value);
  const isNumeric = type === "number";
  const displayValue = isNumeric && focused ? draft : value;

  return (
    <input
      id={id}
      type="text"
      inputMode={isNumeric ? "decimal" : undefined}
      autoCorrect="off"
      spellCheck={false}
      value={displayValue}
      placeholder={placeholder}
      aria-label={ariaLabel}
      onFocus={() => {
        setFocused(true);
        setDraft(value);
      }}
      onBlur={() => {
        setFocused(false);
      }}
      onChange={(e) => {
        const raw = e.target.value;
        setDraft(raw);
        const normalized =
          isNumeric && raw.includes(",") && !raw.includes(".") ? raw.replace(",", ".") : raw;
        onChange(normalized);
      }}
      onKeyDown={(e) => {
        if (e.nativeEvent.isComposing) return;
        if (e.key !== "Enter" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        const input = e.currentTarget;
        const cell = input.closest("td, th");
        const row = cell?.closest("tr");
        const tbody = row?.parentElement;
        if (!cell || !row || !tbody) return;
        const cellIndex = Array.from(row.children).indexOf(cell);
        if (cellIndex < 0) return;
        const rows = Array.from(tbody.children).filter(
          (el): el is HTMLTableRowElement => el.tagName === "TR",
        );
        const rowIndex = rows.indexOf(row as HTMLTableRowElement);
        const delta = e.key === "ArrowUp" ? -1 : 1;
        const targetRow = rows[rowIndex + delta];
        if (!targetRow) return;
        const targetCell = targetRow.children[cellIndex];
        const targetInput = targetCell?.querySelector<HTMLInputElement>(
          "input:not([disabled]):not([readonly])",
        );
        if (targetInput) {
          e.preventDefault();
          targetInput.focus();
          targetInput.select();
        }
      }}
      className={`h-7 rounded border border-[var(--border)] bg-[var(--canvas)] px-2 font-mono text-[11px] text-[var(--text)] focus:border-[var(--primary)] focus:outline-none ${
        align === "right" ? "text-right" : "text-left"
      } ${className}`}
    />
  );
}

export function useTableClipboardPaste(
  parser: (rawText: string) => Array<Record<string, unknown>>,
  onAppendRows: (rows: Array<Record<string, unknown>>) => void,
) {
  const pushToast = useAppStore((state) => state.pushToast);

  return (event: ClipboardEvent<HTMLElement>) => {
    const raw = event.clipboardData?.getData("text/plain") ?? "";
    if (!isTabularClipboard(raw)) return;
    const parsed = parser(raw);
    if (parsed.length === 0) return;
    event.preventDefault();
    onAppendRows(parsed);
    pushToast("success", "Tablo satırları eklendi", `${parsed.length} satır panodan aktarıldı.`);
  };
}

export function PasteRowsTray({
  hint,
  parser,
  hasExistingRows,
  onApplyRows,
}: {
  hint: string;
  parser: (rawText: string) => Array<Record<string, unknown>>;
  hasExistingRows: boolean;
  onApplyRows: (rows: Array<Record<string, unknown>>, replace: boolean) => void;
}) {
  const pushToast = useAppStore((state) => state.pushToast);
  const [open, setOpen] = useState(false);
  const [raw, setRaw] = useState("");

  function submit(replace: boolean) {
    const parsed = parser(raw);
    if (parsed.length === 0) {
      pushToast(
        "warning",
        "Uygun satır bulunamadı",
        "Excel veya metin tablosundan en az bir sayısal satır yapıştırın.",
      );
      return;
    }
    onApplyRows(parsed, replace);
    pushToast(
      "success",
      replace ? "Tablo güncellendi" : "Satırlar eklendi",
      `${parsed.length} satır aktarıldı.`,
    );
    setRaw("");
    setOpen(false);
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-end gap-1.5">
        <Button
          size="sm"
          variant="ghost"
          icon={<ClipboardPaste size={12} />}
          onClick={() => setOpen((v) => !v)}
          title="Excel'den kopyalanan çoklu satırları topluca yapıştır"
        >
          {open ? "Yapıştırmayı Kapat" : "Excel'den Yapıştır"}
        </Button>
      </div>

      {open ? (
        <div className="space-y-2 rounded-xl border border-[var(--primary-border)] bg-[var(--surface-2)] p-3">
          <p className="text-[11px] font-medium text-[var(--text-soft)]">
            Excel veya BOTAŞ tablosundan kopyaladığınız satırları aşağıya yapıştırın (veya doğrudan
            tablodaki bir hücreye <kbd className="kbd">Ctrl+V</kbd> yapın):
          </p>
          <p className="font-mono text-[10px] text-[var(--text-faint)]">Sütun sırası: {hint}</p>
          <textarea
            rows={4}
            value={raw}
            onChange={(e) => setRaw(e.target.value)}
            placeholder="08:00&#9;60.0&#9;12.0&#9;..."
            className="textarea min-h-[76px] font-mono text-[11px]"
          />
          <div className="flex flex-wrap justify-end gap-2">
            {hasExistingRows ? (
              <Button size="sm" variant="ghost" onClick={() => submit(true)}>
                Mevcut Satırları Değiştir
              </Button>
            ) : null}
            <Button size="sm" variant="primary" icon={<Plus size={12} />} onClick={() => submit(false)}>
              Satırları Ekle
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export type TableHeightPreset = "auto" | "S" | "M" | "L" | "custom";
export type TableDensityMode = "compact" | "standard" | "comfort";

interface TablePrefs {
  preset: TableHeightPreset;
  customPx: number;
  density: TableDensityMode;
}

const TABLE_PREFS_KEY = "hydro:form-table-prefs-v1";

function readTablePrefs(storageKey?: string): TablePrefs {
  const fallback: TablePrefs = { preset: "auto", customPx: 420, density: "standard" };
  if (typeof window === "undefined") return fallback;
  try {
    const raw =
      (storageKey ? window.localStorage.getItem(`${TABLE_PREFS_KEY}:${storageKey}`) : null) ??
      window.localStorage.getItem(TABLE_PREFS_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as Partial<TablePrefs>;
    const preset: TableHeightPreset =
      parsed.preset === "S" ||
      parsed.preset === "M" ||
      parsed.preset === "L" ||
      parsed.preset === "custom"
        ? parsed.preset
        : "auto";
    const density: TableDensityMode =
      parsed.density === "compact" || parsed.density === "comfort" ? parsed.density : "standard";
    const customPx =
      typeof parsed.customPx === "number" && Number.isFinite(parsed.customPx)
        ? Math.min(900, Math.max(220, parsed.customPx))
        : 420;
    return { preset, customPx, density };
  } catch {
    return fallback;
  }
}

function writeTablePrefs(prefs: TablePrefs, storageKey?: string): void {
  if (typeof window === "undefined") return;
  try {
    const serialized = JSON.stringify(prefs);
    window.localStorage.setItem(TABLE_PREFS_KEY, serialized);
    if (storageKey) {
      window.localStorage.setItem(`${TABLE_PREFS_KEY}:${storageKey}`, serialized);
    }
  } catch {
    /* ignore storage quota/privacy restrictions */
  }
}

function clampHeightPx(px: number): number {
  const maxPx =
    typeof window !== "undefined" && window.innerHeight
      ? Math.max(320, Math.round(window.innerHeight * 0.78))
      : 760;
  return Math.round(Math.min(maxPx, Math.max(220, px)));
}

/**
 * Ekran çözünürlüğüne uyarlanan, alttan sürüklenerek boyutu değişebilen ve
 * Sıkı/Normal/Geniş satır yoğunluğu ile Tam Genişlik desteği sunan tablo kabuğu.
 */
export function ResizableFormTableShell({
  ariaLabel,
  storageKey,
  rowCount,
  onPaste,
  tabIndex,
  children,
}: {
  ariaLabel: string;
  storageKey?: string;
  rowCount?: number;
  onPaste?: (e: ClipboardEvent<HTMLDivElement>) => void;
  tabIndex?: number;
  children: ReactNode;
}) {
  const desktopSidebarOpen = useAppStore((state) => state.desktopSidebarOpen);
  const toggleDesktopSidebar = useAppStore((state) => state.toggleDesktopSidebar);

  const [prefs, setPrefs] = useState<TablePrefs>(() => readTablePrefs(storageKey));
  const [dragging, setDragging] = useState(false);
  const regionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    writeTablePrefs(prefs, storageKey);
  }, [prefs, storageKey]);

  const maxHeightValue =
    prefs.preset === "S"
      ? "260px"
      : prefs.preset === "M"
        ? "420px"
        : prefs.preset === "L"
          ? "620px"
          : prefs.preset === "custom"
            ? `${prefs.customPx}px`
            : "clamp(260px, 50dvh, 720px)";

  const densityClass =
    prefs.density === "compact"
      ? "table-density-compact"
      : prefs.density === "comfort"
        ? "table-density-comfort"
        : "table-density-standard";

  function handleResizeStart(clientY: number) {
    const startHeight = regionRef.current?.getBoundingClientRect().height || prefs.customPx || 360;
    setDragging(true);
    const onMove = (moveEvt: PointerEvent | MouseEvent) => {
      const nextPx = clampHeightPx(startHeight + (moveEvt.clientY - clientY));
      setPrefs((prev) => ({ ...prev, preset: "custom", customPx: nextPx }));
    };
    const onUp = () => {
      setDragging(false);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  return (
    <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 text-xs">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Tablo yüksekliği">
          <span className="font-semibold text-[var(--text-muted)]">Yükseklik:</span>
          {(
            [
              { key: "S", label: "S" },
              { key: "M", label: "M" },
              { key: "L", label: "L" },
              { key: "auto", label: "Oto" },
            ] as const
          ).map((item) => {
            const active = prefs.preset === item.key;
            return (
              <button
                key={item.key}
                type="button"
                aria-pressed={active}
                onClick={() => setPrefs((prev) => ({ ...prev, preset: item.key }))}
                className={`rounded-md border px-2 py-0.5 font-mono text-xs font-semibold transition-colors ${
                  active
                    ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                    : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] hover:text-[var(--text)]"
                }`}
              >
                {item.label}
              </button>
            );
          })}
          {prefs.preset === "custom" ? (
            <span className="rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--primary)]">
              {prefs.customPx}px
            </span>
          ) : null}
          {typeof rowCount === "number" ? (
            <span className="ml-1 font-mono text-xs text-[var(--text-faint)]">
              {rowCount} satır
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1" role="group" aria-label="Satır yoğunluğu">
            {(
              [
                { key: "compact", label: "Sıkı" },
                { key: "standard", label: "Normal" },
                { key: "comfort", label: "Geniş" },
              ] as const
            ).map((d) => {
              const active = prefs.density === d.key;
              return (
                <button
                  key={d.key}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setPrefs((prev) => ({ ...prev, density: d.key }))}
                  className={`rounded-md border px-2 py-0.5 text-xs font-semibold transition-colors ${
                    active
                      ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] hover:text-[var(--text)]"
                  }`}
                >
                  {d.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            aria-pressed={!desktopSidebarOpen}
            onClick={toggleDesktopSidebar}
            title={desktopSidebarOpen ? "Sol menüyü gizleyip tabloyu tam genişliğe yay" : "Sol menüyü tekrar göster"}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-semibold transition-colors ${
              !desktopSidebarOpen
                ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] hover:text-[var(--text)]"
            }`}
          >
            {!desktopSidebarOpen ? <Minimize2 size={12} aria-hidden /> : <Maximize2 size={12} aria-hidden />}
            <span>Tam Genişlik</span>
          </button>
        </div>
      </div>

      <div
        ref={regionRef}
        tabIndex={tabIndex}
        role="region"
        aria-label={ariaLabel}
        onPaste={onPaste}
        style={{ maxHeight: maxHeightValue }}
        className={`table-wrap table-sticky overflow-auto scroll-thin border-0 rounded-none ${densityClass}`}
      >
        {children}
      </div>

      <button
        type="button"
        role="slider"
        aria-orientation="horizontal"
        aria-label={`${ariaLabel} yüksekliğini ayarla`}
        aria-valuemin={220}
        aria-valuemax={780}
        aria-valuenow={prefs.preset === "custom" ? prefs.customPx : 420}
        onPointerDown={(e) => {
          e.preventDefault();
          handleResizeStart(e.clientY);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            const cur = regionRef.current?.getBoundingClientRect().height || prefs.customPx || 360;
            setPrefs((prev) => ({ ...prev, preset: "custom", customPx: clampHeightPx(cur + 36) }));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            const cur = regionRef.current?.getBoundingClientRect().height || prefs.customPx || 360;
            setPrefs((prev) => ({ ...prev, preset: "custom", customPx: clampHeightPx(cur - 36) }));
          }
        }}
        className={`resize-handle-bar w-full ${dragging ? "is-dragging" : ""}`}
        title="Tablo yüksekliğini ayarlamak için sürükleyin (veya Yukarı/Aşağı ok tuşları)"
      >
        <GripHorizontal size={14} aria-hidden />
        <span>Yüksekliği Sürükle</span>
      </button>
    </div>
  );
}
