import { useEffect, useRef } from "react";
import {
  FileText,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Map as MapIcon,
  Ruler,
  ScanLine,
  Settings,
  Sigma,
  Table2,
  Wind,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { VISIBLE_TABS } from "../../lib/constants";
import type { BackendMode, TabKey } from "../../lib/types";
import {
  useCheckUpdates,
  useMeta,
  useSessionForms,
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

export function Sidebar() {
  const tab = useAppStore((state) => state.tab);
  const setTab = useAppStore((state) => state.setTab);
  const sessionId = useAppStore((state) => state.sessionId);
  const sidebarOpen = useAppStore((state) => state.sidebarOpen);
  const desktopSidebarOpen = useAppStore((state) => state.desktopSidebarOpen);
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen);
  const backend = useAppStore((state) => state.backend);
  const sessionApiReady = useAppStore((state) => state.sessionApiReady);

  const { data: meta } = useMeta();
  const { data: formsPayload } = useSessionForms(sessionId);
  const checkUpdates = useCheckUpdates();
  const silentCheckFired = useRef(false);
  const lastSilentCheckRef = useRef(0);
  const checkUpdatesMutateRef = useRef(checkUpdates.mutate);
  checkUpdatesMutateRef.current = checkUpdates.mutate;
  const mobileDrawerRef = useRef<HTMLDialogElement>(null);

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

  const summary = formsPayload?.summary;

  function renderNavButton(item: (typeof VISIBLE_TABS)[number], badgeText?: string) {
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
        <Icon size={17} strokeWidth={2.0} aria-hidden />
        <span className="truncate">{item.label}</span>
        {badgeText ? (
          <span
            className={cn(
              "ml-auto rounded-full px-2 py-0.5 font-mono text-xs font-bold",
              summary?.failed_forms?.length
                ? "bg-[var(--danger-bg)] text-[var(--danger)]"
                : summary?.complete
                  ? "bg-[var(--success-bg)] text-[var(--success)]"
                  : "bg-[var(--surface-3)] text-[var(--text-muted)]",
            )}
          >
            {badgeText}
          </span>
        ) : (
          <span className="nav-index">{item.index}</span>
        )}
      </button>
    );
  }

  const prepTabs = VISIBLE_TABS.filter(
    (item) => item.key === "dashboard" || item.key === "projects" || item.key === "geometry",
  );
  const auditTabs = VISIBLE_TABS.filter(
    (item) => item.key === "ocr" || item.key === "forms" || item.key === "air" || item.key === "pressure",
  );
  const outputTabs = VISIBLE_TABS.filter(
    (item) => item.key === "reports" || item.key === "coefficients" || item.key === "settings",
  );

  const formProgressText = summary
    ? `${summary.filled_required}/${summary.required_total}`
    : undefined;

  const nav = (
    <nav className="flex h-full flex-col gap-3.5" aria-label="Ana gezinme">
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
            <p className="text-lg font-black leading-none tracking-[-0.02em] text-[var(--text)]">
              HYDRO
            </p>
            <p className="mt-1 text-xs font-bold uppercase tracking-[0.12em] text-[var(--text-muted)]">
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

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pb-2 pr-0.5 scroll-thin">
        <div>
          <p className="px-2.5 pb-1 text-xs font-extrabold uppercase tracking-[0.12em] text-[var(--text-muted)]">
            1. Hazırlık
          </p>
          <div className="space-y-0.5">{prepTabs.map((item) => renderNavButton(item))}</div>
        </div>

        <div>
          <p className="px-2.5 pb-1 text-xs font-extrabold uppercase tracking-[0.12em] text-[var(--text-muted)]">
            2. Denetim &amp; Test
          </p>
          <div className="space-y-0.5">
            {auditTabs.map((item) =>
              renderNavButton(item, item.key === "forms" ? formProgressText : undefined),
            )}
          </div>
        </div>

        <div>
          <p className="px-2.5 pb-1 text-xs font-extrabold uppercase tracking-[0.12em] text-[var(--text-muted)]">
            3. Çıktı &amp; Ayarlar
          </p>
          <div className="space-y-0.5">{outputTabs.map((item) => renderNavButton(item))}</div>
        </div>
      </div>

      <div className="shrink-0 flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
        <span className="flex min-w-0 items-center gap-2 text-xs font-semibold text-[var(--text-muted)]">
          <BackendDot backend={backend} />
          <span className="truncate">
            {backend === "online"
              ? sessionApiReady === false
                ? "Kısmi"
                : "Sunucu Bağlı"
              : backend === "demo"
                ? "Çevrimdışı"
                : "Kontrol"}
          </span>
        </span>
        <span className="font-mono text-xs font-semibold text-[var(--text-faint)]">
          v{meta?.app.version ?? "—"}
        </span>
      </div>
    </nav>
  );

  return (
    <>
      <aside
        className={cn(
          "hidden w-[256px] shrink-0 border-r border-[var(--border)] bg-[color-mix(in_srgb,var(--surface-2)_76%,transparent)] px-3 py-3.5",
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
