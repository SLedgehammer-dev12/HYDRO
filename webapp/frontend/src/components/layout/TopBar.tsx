import {
  ArrowUpCircle,
  HelpCircle,
  Loader2,
  LogIn,
  LogOut,
  Menu,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Save,
  Search,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useAuthMe, useSaveSession, useUpdateStatus } from "../../hooks/queries";
import { useAppStore } from "../../store/useAppStore";
import { Button, IconButton } from "../ui/Button";
import { HydroLogo } from "../ui/HydroLogo";
import { cn } from "../../lib/utils";

export function TopBar({
  onOpenHelp,
  onOpenCommandPalette,
}: {
  onOpenHelp: () => void;
  onOpenCommandPalette?: () => void;
}) {
  const tab = useAppStore((state) => state.tab);
  const dirty = useAppStore((state) => state.dirty);
  const theme = useAppStore((state) => state.theme);
  const rightPanelOpen = useAppStore((state) => state.rightPanelOpen);
  const rightDrawerOpen = useAppStore((state) => state.rightDrawerOpen);
  const desktopSidebarOpen = useAppStore((state) => state.desktopSidebarOpen);
  const setTheme = useAppStore((state) => state.setTheme);
  const toggleSidebar = useAppStore((state) => state.toggleSidebar);
  const toggleDesktopSidebar = useAppStore((state) => state.toggleDesktopSidebar);
  const toggleRightPanel = useAppStore((state) => state.toggleRightPanel);
  const toggleRightDrawer = useAppStore((state) => state.toggleRightDrawer);
  const setTab = useAppStore((state) => state.setTab);
  const setUpdateModalOpen = useAppStore((state) => state.setUpdateModalOpen);
  const activeOcrJob = useAppStore((state) => state.activeOcrJob);
  const setActiveOcrJob = useAppStore((state) => state.setActiveOcrJob);
  const projectId = useAppStore((state) => state.projectId);
  const projectCode = useAppStore((state) => state.projectCode);
  const tourSampleProjectId = useAppStore((state) => state.tourSampleProjectId);
  const isDemoProject = Boolean(
    (projectCode && projectCode.toUpperCase().startsWith("DEMO-")) ||
      (projectId && tourSampleProjectId && projectId === tourSampleProjectId),
  );

  const { data: updateStatus } = useUpdateStatus();
  const { data: authMe } = useAuthMe();
  const saveSession = useSaveSession();
  const queryClient = useQueryClient();

  function triggerContextualSave() {
    if (tab === "forms") window.dispatchEvent(new CustomEvent("hydro:save"));
    else saveSession.mutate();
  }

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[color-mix(in_srgb,var(--canvas)_88%,transparent)] px-3 py-1.5 backdrop-blur-xl sm:px-4">
      <div className="mx-auto flex max-w-[1600px] items-center gap-2.5">
        <IconButton
          label={
            desktopSidebarOpen
              ? "Sol gezinme menüsünü gizle / aç"
              : "Sol gezinme menüsünü göster"
          }
          onClick={() => {
            if (typeof window !== "undefined" && window.innerWidth < 1024) {
              toggleSidebar();
            } else {
              toggleDesktopSidebar();
            }
          }}
        >
          <Menu size={20} />
        </IconButton>

        <button
          type="button"
          className={cn(
            "items-center gap-2 rounded-lg px-1 py-0.5 text-left transition-opacity hover:opacity-85",
            desktopSidebarOpen ? "inline-flex lg:hidden" : "inline-flex",
          )}
          onClick={() => setTab("dashboard")}
          aria-label="HYDRO Ana Sayfa"
        >
          <HydroLogo size={30} />
          <span className="text-base font-black tracking-tight text-[var(--text)]">
            HYDRO
          </span>
        </button>

        <div className="ml-auto flex items-center gap-2">
          {isDemoProject ? (
            <span
              data-testid="topbar-demo-badge"
              className="rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 font-mono text-[11px] font-bold tracking-wide text-[var(--warning)]"
            >
              DEMO
            </span>
          ) : null}
          {onOpenCommandPalette ? (
            <button
              type="button"
              onClick={onOpenCommandPalette}
              aria-keyshortcuts="Control+K Meta+K"
              title="Hızlı Geçiş ve Komutlar (Ctrl+K / ⌘K)"
              className="hidden h-9 items-center gap-1.5 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] px-3 text-xs font-semibold text-[var(--text-muted)] transition hover:border-[var(--primary)] hover:text-[var(--text)] md:inline-flex"
            >
              <Search size={14} aria-hidden />
              <span>Ara</span>
              <kbd className="rounded border border-[var(--border)] bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[11px]">
                ⌘K
              </kbd>
            </button>
          ) : null}

          {activeOcrJob && tab !== "ocr" ? (
            <div
              className="inline-flex items-center gap-1 rounded-full border border-[color-mix(in_srgb,var(--primary)_38%,var(--border))] bg-[color-mix(in_srgb,var(--primary)_12%,var(--surface-2))] py-1 pl-2.5 pr-1.5 text-xs font-semibold text-[var(--primary)]"
              data-testid="topbar-ocr-indicator"
            >
              <button
                type="button"
                className="inline-flex items-center gap-1.5 hover:underline"
                title={`${activeOcrJob.fileName} — ${activeOcrJob.stage} (OCR sekmesine git)`}
                onClick={() => setTab("ocr")}
              >
                <Loader2 size={13} className="animate-spin" aria-hidden />
                <span>OCR çalışıyor</span>
              </button>
              <button
                type="button"
                aria-label="Arka plan OCR analizini iptal et"
                className="rounded-full p-0.5 text-[var(--primary)] hover:bg-[var(--surface-3)]"
                onClick={() => {
                  const jobId = activeOcrJob.id;
                  setActiveOcrJob(null);
                  void import("../../features/ocr/ocrApi")
                    .then(({ cancelOcrAnalysis }) => cancelOcrAnalysis(jobId))
                    .catch(() => undefined);
                }}
              >
                <X size={13} aria-hidden />
              </button>
            </div>
          ) : null}

          <Button
            size="sm"
            variant={dirty ? "primary" : "default"}
            className="hidden sm:inline-flex"
            icon={saveSession.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
            disabled={saveSession.isPending}
            onClick={triggerContextualSave}
          >
            {saveSession.isPending ? "Kaydediliyor" : "Kaydet"}
          </Button>
          <IconButton
            label="Kaydet"
            className="sm:hidden"
            disabled={saveSession.isPending}
            onClick={triggerContextualSave}
          >
            {saveSession.isPending ? <Loader2 size={18} className="animate-spin" /> : <Save size={18} />}
          </IconButton>

          {authMe?.enforced_auth ? (
            authMe.authenticated && authMe.user ? (
              <div
                className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] py-0.5 pl-2.5 pr-1 text-xs font-medium text-[var(--text-soft)] md:inline-flex"
                data-testid="topbar-auth-pill"
              >
                <UserCheck size={13} aria-hidden />
                <span className="max-w-[120px] truncate">
                  {authMe.user.name || authMe.user.sub}
                </span>
                <span className="rounded bg-[var(--surface-3)] px-1 text-[11px] uppercase">
                  {authMe.user.role}
                </span>
                <button
                  type="button"
                  aria-label="Oturumu kapat"
                  title="Çıkış"
                  className="rounded-full p-0.5 text-[var(--text-faint)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]"
                  onClick={() => {
                    void api
                      .authLogout()
                      .then(() => queryClient.invalidateQueries({ queryKey: ["auth", "me"] }))
                      .catch(() => undefined);
                  }}
                >
                  <LogOut size={12} aria-hidden />
                </button>
              </div>
            ) : (
              <a
                href="/api/auth/login"
                className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-3)] md:inline-flex"
              >
                <LogIn size={13} aria-hidden />
                <span>Giriş</span>
              </a>
            )
          ) : null}

          {updateStatus?.update_available && updateStatus.latest_version ? (
            <button
              type="button"
              className="badge badge-pass hidden md:inline-flex"
              title={`Yeni sürüm v${updateStatus.latest_version} mevcut — Güncelleme Yöneticisini aç`}
              onClick={() => setUpdateModalOpen(true)}
            >
              <ArrowUpCircle size={13} aria-hidden />
              v{updateStatus.latest_version} Güncelle
            </button>
          ) : null}

          <Button
            size="sm"
            variant="ghost"
            className="hidden md:inline-flex"
            aria-label={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
            title={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
            icon={theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? "Açık" : "Koyu"}
          </Button>
          <IconButton
            label={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
            className="md:hidden"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>

          <IconButton label="Kısayollar ve yardım" className="hidden sm:grid" onClick={onOpenHelp}>
            <HelpCircle size={18} />
          </IconButton>

          <IconButton
            label={
              (typeof window !== "undefined" && window.innerWidth < 1536 ? rightDrawerOpen : rightPanelOpen)
                ? "Canlı özet panelini gizle"
                : "Canlı özet panelini göster"
            }
            className={
              tab === "forms" || tab === "ocr" || tab === "projects" ? "hidden" : "grid"
            }
            onClick={() => {
              if (typeof window !== "undefined" && window.innerWidth < 1536) {
                toggleRightDrawer();
              } else {
                toggleRightPanel();
              }
            }}
          >
            {(typeof window !== "undefined" && window.innerWidth < 1536 ? rightDrawerOpen : rightPanelOpen) ? (
              <PanelRightClose size={18} />
            ) : (
              <PanelRightOpen size={18} />
            )}
          </IconButton>
        </div>
      </div>
    </header>
  );
}
