import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpCircle,
  Check,
  ChevronDown,
  ChevronRight,
  Circle,
  FileText,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Map as MapIcon,
  RefreshCw,
  Ruler,
  ScanLine,
  Settings,
  Sigma,
  Table2,
  Wind,
  X,
  XCircle,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { BOTAS_FORM_NAV_ITEMS, VISIBLE_TABS } from "../../lib/constants";
import type { BackendMode, BotasFormCode, TabKey } from "../../lib/types";
import {
  useCheckUpdates,
  useMeta,
  useSessionForms,
  useUpdateStatus,
} from "../../hooks/queries";
import { useAppStore } from "../../store/useAppStore";
import { HydroLogo } from "../ui/HydroLogo";
import { cn } from "../../lib/utils";

const ICONS: Record<TabKey, LucideIcon> = {
  dashboard: LayoutDashboard,
  projects: FolderKanban,
  geometry: Ruler,
  coefficients: Sigma,
  coefficient_detail: Table2,
  air: Wind,
  pressure: Gauge,
  forms: FileText,
  field: MapIcon,
  reports: FileText,
  ocr: ScanLine,
  settings: Settings,
};

type FormFilter = "all" | "issues" | "empty";

function BackendDot({ backend }: { backend: BackendMode }) {
  return (
    <span
      className={cn(
        "status-dot",
        backend === "online" && "tone-pass",
        backend === "demo" && "tone-warning",
        backend === "checking" && "tone-pending",
      )}
      aria-hidden
    />
  );
}

function FormStatusBadge({ status }: { status: string }) {
  if (status === "passed") {
    return (
      <span
        className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-[var(--success-bg)] text-[var(--success)]"
        title="Kontrolden geçti"
      >
        <Check size={10} strokeWidth={2.8} aria-hidden />
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span
        className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-[var(--danger-bg)] text-[var(--danger)]"
        title="Bulgu / Hata var"
      >
        <XCircle size={10} strokeWidth={2.5} aria-hidden />
      </span>
    );
  }
  if (status === "warning") {
    return (
      <span
        className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-[var(--warning-bg)] text-[var(--warning)]"
        title="Uyarı / İnceleme gerekli"
      >
        <AlertTriangle size={10} strokeWidth={2.5} aria-hidden />
      </span>
    );
  }
  if (status === "filled") {
    return (
      <span
        className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-[var(--primary-soft)] text-[var(--primary)]"
        title="Dolduruldu"
      >
        <Circle size={8} fill="currentColor" aria-hidden />
      </span>
    );
  }
  return (
    <span
      className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-[var(--surface-3)] text-[var(--text-faint)]"
      title="Boş"
    >
      <Circle size={8} aria-hidden />
    </span>
  );
}

export function Sidebar() {
  const tab = useAppStore((state) => state.tab);
  const setTab = useAppStore((state) => state.setTab);
  const activeFormCode = useAppStore((state) => state.activeFormCode);
  const openForm = useAppStore((state) => state.openForm);
  const sessionId = useAppStore((state) => state.sessionId);
  const sidebarOpen = useAppStore((state) => state.sidebarOpen);
  const desktopSidebarOpen = useAppStore((state) => state.desktopSidebarOpen);
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen);
  const setUpdateModalOpen = useAppStore((state) => state.setUpdateModalOpen);
  const backend = useAppStore((state) => state.backend);
  const sessionApiReady = useAppStore((state) => state.sessionApiReady);

  const { data: meta } = useMeta();
  const { data: formsPayload } = useSessionForms(sessionId);
  const { data: updateStatus } = useUpdateStatus();
  const checkUpdates = useCheckUpdates();
  const silentCheckFired = useRef(false);
  const lastSilentCheckRef = useRef(0);
  const checkUpdatesMutateRef = useRef(checkUpdates.mutate);
  checkUpdatesMutateRef.current = checkUpdates.mutate;
  const mobileDrawerRef = useRef<HTMLDialogElement>(null);

  const [formsExpanded, setFormsExpanded] = useState(false);
  const [extrasExpanded, setExtrasExpanded] = useState(false);
  const [formFilter, setFormFilter] = useState<FormFilter>("all");

  useEffect(() => {
    if (tab === "forms") {
      setFormsExpanded(true);
    }
  }, [tab]);

  useEffect(() => {
    if (backend !== "online") return;
    const TEN_MINUTES_MS = 10 * 60 * 1000;
    const THIRTY_MINUTES_MS = 30 * 60 * 1000;
    const runSilentCheck = () => {
      lastSilentCheckRef.current = Date.now();
      checkUpdatesMutateRef.current({ force: false, silent: true });
    };

    if (!silentCheckFired.current) {
      silentCheckFired.current = true;
      runSilentCheck();
    }

    const intervalId = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        runSilentCheck();
      }
    }, THIRTY_MINUTES_MS);

    const onVisibilityChange = () => {
      if (
        document.visibilityState === "visible" &&
        Date.now() - lastSilentCheckRef.current >= TEN_MINUTES_MS
      ) {
        runSilentCheck();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [backend]);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const onMediaChange = () => {
      if (mq.matches) {
        setSidebarOpen(false);
      }
    };
    if (mq.matches && sidebarOpen) {
      setSidebarOpen(false);
    }
    mq.addEventListener("change", onMediaChange);
    return () => mq.removeEventListener("change", onMediaChange);
  }, [sidebarOpen, setSidebarOpen]);

  /* Mobil gezinme çekmecesi: yerel <dialog> top-layer */
  useEffect(() => {
    const dialog = mobileDrawerRef.current;
    if (!dialog) return;
    if (sidebarOpen) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [sidebarOpen]);

  useEffect(() => {
    const dialog = mobileDrawerRef.current;
    if (!dialog) return;
    const onClose = () => {
      dialog.returnValue = "";
      setSidebarOpen(false);
    };
    dialog.addEventListener("close", onClose);

    let cleanupFallback: (() => void) | undefined;
    if (typeof HTMLDialogElement !== "undefined" && !("closedBy" in HTMLDialogElement.prototype)) {
      let pressedOutside = false;
      const outside = (e: PointerEvent) => {
        const r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      const onPointerDown = (e: PointerEvent) => {
        pressedOutside = e.target === dialog && outside(e);
      };
      const onPointerUp = (e: PointerEvent) => {
        if (pressedOutside && e.target === dialog && outside(e) && dialog.open) {
          dialog.close();
        }
        pressedOutside = false;
      };
      dialog.addEventListener("pointerdown", onPointerDown);
      dialog.addEventListener("pointerup", onPointerUp);
      cleanupFallback = () => {
        dialog.removeEventListener("pointerdown", onPointerDown);
        dialog.removeEventListener("pointerup", onPointerUp);
      };
    }

    return () => {
      dialog.removeEventListener("close", onClose);
      cleanupFallback?.();
    };
  }, [sidebarOpen, setSidebarOpen]);

  const formByCode = useMemo(
    () => new Map((formsPayload?.forms ?? []).map((row) => [row.form_code, row])),
    [formsPayload?.forms],
  );
  const summary = formsPayload?.summary;

  const mandatoryForms = useMemo(() => {
    const base = BOTAS_FORM_NAV_ITEMS.filter((item) => item.required);
    if (formFilter === "all") return base;
    return base.filter((item) => {
      const st = formByCode.get(item.code)?.status ?? "empty";
      if (formFilter === "issues") return st === "failed" || st === "warning";
      return st === "empty";
    });
  }, [formFilter, formByCode]);

  const extraForms = useMemo(() => {
    const base = BOTAS_FORM_NAV_ITEMS.filter((item) => !item.required);
    if (formFilter === "all") return base;
    return base.filter((item) => {
      const st = formByCode.get(item.code)?.status ?? "empty";
      if (formFilter === "issues") return st === "failed" || st === "warning";
      return st === "empty";
    });
  }, [formFilter, formByCode]);

  const issueCount =
    (summary?.failed_forms?.length ?? 0) + (summary?.warning_forms_count ?? 0);
  const missingCount = summary?.missing_required ?? 11;

  function renderFormNavRow(item: (typeof BOTAS_FORM_NAV_ITEMS)[number]) {
    const rec = formByCode.get(item.code);
    const st = rec?.status ?? "empty";
    const isActive = tab === "forms" && activeFormCode === item.code;
    return (
      <button
        key={item.code}
        type="button"
        onClick={() => {
          openForm(item.code as BotasFormCode);
          setSidebarOpen(false);
        }}
        title={`${item.botasCode} — ${item.title}`}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          "flex w-full items-center justify-between gap-1.5 rounded-lg border px-2 py-1.5 text-left text-[11px] transition-colors",
          isActive
            ? "border-[var(--primary-border)] bg-[var(--primary-soft)] font-semibold text-[var(--text)]"
            : "border-transparent text-[var(--text-soft)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]",
        )}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          <span
            className={cn(
              "shrink-0 font-mono text-[11px] font-bold",
              isActive ? "text-[var(--primary)]" : "text-[var(--text-faint)]",
            )}
          >
            {item.shortCode}
          </span>
          <span className="truncate leading-snug">{item.shortTitle}</span>
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {item.hasDetailCalc ? (
            <span className="rounded bg-[var(--surface-3)] px-1 py-0.5 text-[11px] font-bold uppercase text-[var(--primary)]">
              Hesap
            </span>
          ) : null}
          <FormStatusBadge status={st} />
        </span>
      </button>
    );
  }

  function renderNavButton(item: (typeof VISIBLE_TABS)[number]) {
    const Icon = ICONS[item.key];
    return (
      <button
        key={item.key}
        type="button"
        data-tour={`nav-${item.key}`}
        className="nav-item"
        aria-current={tab === item.key ? "page" : undefined}
        title={`${item.label} · Alt+${item.index}`}
        onClick={() => {
          setTab(item.key);
          setSidebarOpen(false);
        }}
      >
        <Icon size={16} strokeWidth={1.9} aria-hidden />
        <span>{item.label}</span>
        <span className="nav-index">{item.index}</span>
      </button>
    );
  }

  const startTabs = VISIBLE_TABS.filter((item) => item.key === "dashboard" || item.key === "projects");
  const auditAndCalcTabs = VISIBLE_TABS.filter((item) =>
    item.key === "ocr" || item.key === "geometry" || item.key === "air" || item.key === "pressure",
  );
  const outputTabs = VISIBLE_TABS.filter((item) => item.key === "reports");
  const advancedTabs = VISIBLE_TABS.filter(
    (item) => item.key === "coefficients" || item.key === "settings",
  );

  const nav = (
    <nav className="flex h-full flex-col gap-3" aria-label="Ana gezinme">
      <div className="flex items-center justify-between px-1">
        <button
          type="button"
          className="flex items-center gap-2.5 text-left"
          onClick={() => {
            setTab("dashboard");
            setSidebarOpen(false);
          }}
        >
          <HydroLogo size={38} />
          <div>
            <p className="text-[17px] font-bold leading-none tracking-[-0.02em] text-[var(--text)]">
              HYDRO
            </p>
            <p className="mt-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--text-muted)]">
              Test Platformu
            </p>
          </div>
        </button>
        <button
          type="button"
          className="btn btn-icon lg:hidden"
          aria-label="Menüyü kapat"
          onClick={() => setSidebarOpen(false)}
        >
          <X size={16} />
        </button>
      </div>

      <div className="min-h-0 flex-1 space-y-3.5 overflow-y-auto pb-2 pr-0.5 scroll-thin">
        {/* 1. Başlangıç */}
        <div>
          <p className="px-2 pb-1 text-[11px] font-bold uppercase tracking-[0.14em] text-[var(--text-muted)]">
            Başlangıç
          </p>
          <div className="space-y-0.5">{startTabs.map((item) => renderNavButton(item))}</div>
        </div>

        {/* 2. Denetim & Hesap */}
        <div>
          <p className="px-2 pb-1 text-[11px] font-bold uppercase tracking-[0.14em] text-[var(--text-muted)]">
            Denetim &amp; Hesap
          </p>
          <div className="space-y-0.5">{auditAndCalcTabs.map((item) => renderNavButton(item))}</div>
        </div>

        {/* Seçenek 1: Kesite Bağlı Açılır Test Bölümü Formları Ağacı */}
        <div className="rounded-xl border border-[var(--border)] bg-[color-mix(in_srgb,var(--surface-2)_65%,transparent)] p-1.5">
          <button
            type="button"
            onClick={() => setFormsExpanded((prev) => !prev)}
            aria-expanded={formsExpanded}
            className="flex w-full items-center justify-between gap-1.5 rounded-lg px-1.5 py-1 text-left hover:bg-[var(--surface-3)]"
          >
            <span className="flex items-center gap-1 text-[11px] font-extrabold uppercase tracking-[0.06em] text-[var(--text-soft)]">
              {formsExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              Test Bölümü Formları
            </span>
            <span
              className={cn(
                "rounded-full px-1.5 py-0.5 font-mono text-[11px] font-bold",
                summary?.failed_forms?.length
                  ? "bg-[var(--danger-bg)] text-[var(--danger)]"
                  : summary?.complete
                    ? "bg-[var(--success-bg)] text-[var(--success)]"
                    : "bg-[var(--surface-3)] text-[var(--text-muted)]",
              )}
            >
              {summary?.filled_required ?? 0}/{summary?.required_total ?? 11}
            </span>
          </button>

          {formsExpanded ? (
            <div className="mt-1.5 space-y-1">
              {/* Hızlı durum filtresi */}
              <div
                role="group"
                aria-label="Form durum filtresi"
                className="grid grid-cols-3 gap-1 px-0.5"
              >
                {(
                  [
                    ["all", "Tümü"],
                    ["issues", `Bulgulu${issueCount ? ` (${issueCount})` : ""}`],
                    ["empty", `Eksik (${missingCount})`],
                  ] as const
                ).map(([key, lbl]) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={formFilter === key}
                    onClick={() => setFormFilter(key)}
                    className={cn(
                      "rounded-md border px-1.5 py-0.5 text-[11px] font-semibold transition-colors",
                      formFilter === key
                        ? "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--primary)]"
                        : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-faint)] hover:text-[var(--text-soft)]",
                    )}
                  >
                    {lbl}
                  </button>
                ))}
              </div>

              {mandatoryForms.length === 0 ? (
                <p className="px-2 py-2 text-center text-[11px] text-[var(--text-faint)]">
                  {formFilter === "issues"
                    ? "Bulgu veya uyarı içeren form yok."
                    : "Eksik zorunlu form kalmadı."}
                </p>
              ) : (
                <div className="space-y-0.5">
                  {mandatoryForms.map((item) => renderFormNavRow(item))}
                </div>
              )}

              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => setExtrasExpanded((prev) => !prev)}
                  aria-expanded={extrasExpanded}
                  className="flex w-full items-center justify-between rounded-lg border border-dashed border-[var(--border-strong)] bg-[var(--surface)] px-2 py-1 text-[11px] font-semibold text-[var(--text-muted)] hover:text-[var(--text)]"
                >
                  <span className="flex items-center gap-1">
                    {extrasExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                    Ek Raporlar (5 doküman)
                  </span>
                  <span className="font-mono text-[11px] text-[var(--primary)]">
                    {summary?.supplementary_filled ?? 0} dolu
                  </span>
                </button>
                {extrasExpanded ? (
                  <div className="mt-1 space-y-0.5 pl-1">
                    {extraForms.length === 0 ? (
                      <p className="px-2 py-1 text-[11px] text-[var(--text-faint)]">
                        Seçili filtreye uyan ek form yok.
                      </p>
                    ) : (
                      extraForms.map((item) => renderFormNavRow(item))
                    )}
                  </div>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>

        {/* 3. Çıktı & Araçlar */}
        <div>
          <p className="px-2 pb-1 text-[11px] font-bold uppercase tracking-[0.14em] text-[var(--text-muted)]">
            Çıktı &amp; Araçlar
          </p>
          <div className="space-y-0.5">{outputTabs.map((item) => renderNavButton(item))}</div>
          <details
            className="mt-1.5 rounded-xl border border-[var(--border)] bg-[color-mix(in_srgb,var(--surface-2)_45%,transparent)] p-1"
            open={tab === "coefficients" || tab === "settings" ? true : undefined}
          >
            <summary className="cursor-pointer list-none rounded-lg px-2 py-1 text-[11px] font-semibold text-[var(--text-muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]">
              Gelişmiş &amp; Ayarlar
            </summary>
            <div className="mt-1 space-y-0.5">{advancedTabs.map((item) => renderNavButton(item))}</div>
          </details>
        </div>
      </div>

      {/* Alt Sunucu & Güncelleme Yöneticisi Satırı */}
      <div className="shrink-0 flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
        <span className="flex min-w-0 items-center gap-1.5 text-[11px] font-semibold text-[var(--text-muted)]">
          <BackendDot backend={backend} />
          <span className="truncate">
            {backend === "online"
              ? sessionApiReady === false
                ? "Kısmi"
                : "Bağlı"
              : backend === "demo"
                ? "Çevrimdışı"
                : "Kontrol"}
          </span>
          <span className="font-mono text-[11px] text-[var(--text-faint)]">
            · v{meta?.app.version ?? "—"}
          </span>
        </span>
        <button
          type="button"
          onClick={() => {
            setUpdateModalOpen(true);
            setSidebarOpen(false);
          }}
          title={
            updateStatus?.update_available && updateStatus.latest_version
              ? `Yeni sürüm v${updateStatus.latest_version} mevcut`
              : "Güncelleme Yöneticisi"
          }
          className={cn(
            "inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold transition-colors",
            updateStatus?.update_available
              ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
              : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:border-[var(--primary)] hover:text-[var(--text)]",
          )}
        >
          {updateStatus?.update_available ? (
            <ArrowUpCircle size={11} aria-hidden />
          ) : (
            <RefreshCw size={10} aria-hidden />
          )}
          {updateStatus?.update_available && updateStatus.latest_version
            ? `v${updateStatus.latest_version}`
            : "Güncelle"}
        </button>
      </div>
    </nav>
  );

  return (
    <>
      <aside
        className={cn(
          "hidden w-[280px] shrink-0 border-r border-[var(--border)] bg-[color-mix(in_srgb,var(--surface-2)_72%,transparent)] px-3 py-3.5",
          desktopSidebarOpen && "lg:block",
        )}
      >
        <div className="sticky top-3.5 h-[calc(100dvh-1.75rem)]">{nav}</div>
      </aside>

      {sidebarOpen ? (
        <dialog
          ref={mobileDrawerRef}
          aria-label="Gezinme menüsü"
          {...({ closedby: "any" } as Record<string, unknown>)}
          className="drawer-dialog lg:hidden"
        >
          <div className="h-full px-3 py-4">{nav}</div>
        </dialog>
      ) : null}
    </>
  );
}
