import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUpCircle,
  Check,
  ChevronDown,
  HelpCircle,
  Loader2,
  LogIn,
  LogOut,
  Menu,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Save,
  Search,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "../../lib/api";
import { relativeTime } from "../../lib/format";
import {
  useAuthMe,
  useCreateSession,
  useProjects,
  useSaveSession,
  useSessions,
  useUpdateStatus,
} from "../../hooks/queries";
import { useAppStore } from "../../store/useAppStore";
import { toApiInputs } from "../../lib/normalize";
import { Button, IconButton } from "../ui/Button";
import { ConfirmDialog } from "../ui/Dialog";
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
  const projectId = useAppStore((state) => state.projectId);
  const sessionName = useAppStore((state) => state.sessionName);
  const sessionId = useAppStore((state) => state.sessionId);
  const projectCode = useAppStore((state) => state.projectCode);
  const setProject = useAppStore((state) => state.setProject);
  const dirty = useAppStore((state) => state.dirty);
  const theme = useAppStore((state) => state.theme);
  const backend = useAppStore((state) => state.backend);
  const sessionApiReady = useAppStore((state) => state.sessionApiReady);
  const rightPanelOpen = useAppStore((state) => state.rightPanelOpen);
  const rightDrawerOpen = useAppStore((state) => state.rightDrawerOpen);
  const desktopSidebarOpen = useAppStore((state) => state.desktopSidebarOpen);
  const setTheme = useAppStore((state) => state.setTheme);
  const toggleSidebar = useAppStore((state) => state.toggleSidebar);
  const toggleDesktopSidebar = useAppStore((state) => state.toggleDesktopSidebar);
  const toggleRightPanel = useAppStore((state) => state.toggleRightPanel);
  const toggleRightDrawer = useAppStore((state) => state.toggleRightDrawer);
  const setTab = useAppStore((state) => state.setTab);
  const setSessionMeta = useAppStore((state) => state.setSessionMeta);
  const setSessionName = useAppStore((state) => state.setSessionName);
  const markSaved = useAppStore((state) => state.markSaved);
  const setRevisionConflict = useAppStore((state) => state.setRevisionConflict);
  const applySessionInputs = useAppStore((state) => state.applySessionInputs);
  const resetSession = useAppStore((state) => state.resetSession);
  const setUpdateModalOpen = useAppStore((state) => state.setUpdateModalOpen);
  const tourSampleProjectId = useAppStore((state) => state.tourSampleProjectId);
  const activeOcrJob = useAppStore((state) => state.activeOcrJob);
  const setActiveOcrJob = useAppStore((state) => state.setActiveOcrJob);
  const pushToast = useAppStore((state) => state.pushToast);

  const isDemoProject = Boolean(
    (projectCode && projectCode.toUpperCase().startsWith("DEMO-")) ||
      (projectId && projectId === tourSampleProjectId),
  );

  const { data: sessions } = useSessions();
  const { data: projects } = useProjects();
  const { data: updateStatus } = useUpdateStatus();
  const { data: authMe } = useAuthMe();
  const saveSession = useSaveSession();
  const createSession = useCreateSession();
  const queryClient = useQueryClient();

  const [pickerOpen, setPickerOpen] = useState(false);
  const [sessionSearch, setSessionSearch] = useState("");
  const [confirmNew, setConfirmNew] = useState(false);
  const [pendingSwitchId, setPendingSwitchId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState(sessionName);
  const [switching, setSwitching] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);
  const pickerTriggerRef = useRef<HTMLButtonElement>(null);
  const listboxRef = useRef<HTMLDivElement>(null);

  const projectsById = useMemo(
    () => new Map((projects ?? []).map((p) => [p.id, p])),
    [projects],
  );

  const groupedSessions = useMemo(() => {
    const q = sessionSearch.trim().toLocaleLowerCase("tr-TR");
    const filtered = (sessions ?? []).filter((session) => {
      if (!q) return true;
      const parent = session.project_id ? projectsById.get(session.project_id) : undefined;
      const haystack = `${session.name} ${parent?.name ?? ""} ${parent?.code ?? ""}`.toLocaleLowerCase("tr-TR");
      return haystack.includes(q);
    });
    const active: typeof filtered = [];
    const others: typeof filtered = [];
    for (const s of filtered) {
      if (projectId && s.project_id === projectId) active.push(s);
      else others.push(s);
    }
    return { filtered, active, others };
  }, [sessions, sessionSearch, projectsById, projectId]);

  useEffect(() => {
    setDraftName(sessionName);
  }, [sessionName]);

  useEffect(() => {
    if (!pickerOpen) {
      setSessionSearch("");
      return;
    }
    const onClick = (event: MouseEvent) => {
      if (!pickerRef.current?.contains(event.target as Node)) setPickerOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setPickerOpen(false);
        pickerTriggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [pickerOpen]);

  async function selectSession(id: string, force = false) {
    setPickerOpen(false);
    if (!id) return;
    if (id === sessionId) return;
    if (!force && dirty) {
      setPendingSwitchId(id);
      return;
    }
    const item = sessions?.find((session) => session.id === id);
    if (!item) return;
    if (backend !== "online" || item.id.startsWith("demo-") || sessionApiReady === false) {
      setSessionMeta({ name: item.name, revision: item.revision, status: item.status });
      setRevisionConflict(null);
      pushToast(
        "info",
        "Yerel Test Bölümü görünümü",
        sessionApiReady === false
          ? "Bölüm servisi hazır değil; yerel bölüm verileri gösteriliyor."
          : "Sunucu bağlı olmadığı için yerel bölüm verileri gösteriliyor.",
      );
      return;
    }
    setSwitching(true);
    try {
      const session = await api.session(id);
      applySessionInputs(session.inputs);
      setSessionMeta({
        id: session.id,
        name: session.name,
        revision: session.revision,
        status: session.status,
      });
      markSaved(session.revision);
      setRevisionConflict(null);
      const project = projects?.find((item) => item.id === session.project_id);
      if (project) setProject(project);
      else if (session.project_id) setProject({ id: session.project_id, name: "" });
      else setProject(null);
      queryClient.setQueryData(["session", session.id], session);
      pushToast("success", "Test Bölümü açıldı", `${session.name} · revizyon ${session.revision}`);
    } catch (error) {
      pushToast("error", "Test Bölümü açılamadı", apiErrorMessage(error));
    } finally {
      setSwitching(false);
    }
  }

  function createNew() {
    const name = `Test Bölümü ${(sessions?.length ?? 0) + 1}`;
    resetSession(name);
    const inputs = toApiInputs(useAppStore.getState().inputs);
    createSession.mutate({ name, inputs, projectId });
  }

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[color-mix(in_srgb,var(--canvas)_82%,transparent)] px-3 py-1 backdrop-blur-xl sm:px-4">
        <div className="mx-auto flex max-w-[1500px] items-center gap-2.5">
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
              desktopSidebarOpen ? "hidden sm:inline-flex lg:hidden" : "hidden sm:inline-flex",
            )}
            onClick={() => setTab("dashboard")}
            aria-label="HYDRO Ana Sayfa"
          >
            <HydroLogo size={28} />
            <span className="hidden text-sm font-extrabold tracking-tight text-[var(--text)] sm:inline">
              HYDRO
            </span>
          </button>

          <div className="relative min-w-0" ref={pickerRef}>
            <button
              ref={pickerTriggerRef}
              type="button"
              className="flex h-9 min-w-0 max-w-[190px] items-center gap-2 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] px-2.5 py-1 text-left transition-colors hover:border-[var(--primary)] hover:bg-[var(--surface-3)] sm:max-w-[380px]"
              aria-haspopup="dialog"
              aria-expanded={pickerOpen}
              onClick={() => setPickerOpen((value) => !value)}
            >
              <div className="flex min-w-0 items-center gap-1.5">
                {isDemoProject ? (
                  <span
                    className="badge badge-info hidden shrink-0 sm:inline-flex"
                    data-testid="topbar-demo-badge"
                    title="Rehberli demo projesi"
                  >
                    DEMO
                  </span>
                ) : null}
                {projectCode ? (
                  <span className="hidden shrink-0 font-mono text-[11px] font-semibold text-[var(--primary)] sm:inline">
                    {projectCode}
                    <span className="ml-1.5 text-[var(--text-faint)]" aria-hidden>
                      ·
                    </span>
                  </span>
                ) : null}
                <span className="truncate text-[13.5px] font-bold tracking-[-0.01em] text-[var(--text)]">
                  {switching ? "Yükleniyor…" : sessionName}
                </span>
                {dirty ? (
                  <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold tone-warning">
                    <span className="size-1.5 rounded-full bg-current" aria-hidden />
                    <span className="hidden md:inline">Kaydedilmedi</span>
                  </span>
                ) : null}
              </div>
              <ChevronDown size={15} className="shrink-0 text-[var(--text-soft)]" aria-hidden />
            </button>

            {pickerOpen ? (
              <div
                className="absolute left-0 top-[calc(100%+8px)] z-50 w-[min(420px,calc(100vw-24px))] overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] shadow-2xl"
                role="dialog"
                aria-label="Test Bölümü seçici"
              >
                <div className="border-b border-[var(--border)] p-2.5">
                  <label className="field-label" htmlFor="session-rename">
                    Test Bölümü adı
                  </label>
                  <div className="mt-1 flex gap-1.5">
                    <input
                      id="session-rename"
                      className="input"
                      value={draftName}
                      maxLength={120}
                      onChange={(event) => setDraftName(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          setSessionName(draftName.trim() || sessionName);
                          setPickerOpen(false);
                        }
                      }}
                    />
                    <Button
                      size="sm"
                      variant="primary"
                      icon={<Check size={12} />}
                      onClick={() => {
                        setSessionName(draftName.trim() || sessionName);
                        setPickerOpen(false);
                      }}
                    >
                      Adlandır
                    </Button>
                  </div>
                </div>
                <div className="border-b border-[var(--border)] px-2.5 py-2">
                  <div className="relative">
                    <Search
                      size={13}
                      className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-faint)]"
                      aria-hidden
                    />
                    <input
                      type="search"
                      value={sessionSearch}
                      onChange={(event) => setSessionSearch(event.target.value)}
                      placeholder="Kesit veya proje ara…"
                      aria-label="Test bölümü veya proje ara"
                      className="input h-8 pl-8 pr-7 text-xs"
                    />
                    {sessionSearch ? (
                      <button
                        type="button"
                        aria-label="Aramayı temizle"
                        onClick={() => setSessionSearch("")}
                        className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-[var(--text-faint)] hover:text-[var(--text)]"
                      >
                        <X size={12} aria-hidden />
                      </button>
                    ) : null}
                  </div>
                </div>
                <div
                  ref={listboxRef}
                  role="listbox"
                  aria-label="Test Bölümleri"
                  tabIndex={-1}
                  className="max-h-[280px] overflow-y-auto scroll-thin p-1.5"
                  onKeyDown={(event) => {
                    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
                    const options = Array.from(
                      listboxRef.current?.querySelectorAll<HTMLButtonElement>('[role="option"]') ?? [],
                    );
                    if (!options.length) return;
                    event.preventDefault();
                    const currentIdx = options.indexOf(document.activeElement as HTMLButtonElement);
                    const nextIdx =
                      event.key === "ArrowDown"
                        ? (currentIdx + 1) % options.length
                        : (currentIdx - 1 + options.length) % options.length;
                    options[nextIdx]?.focus();
                  }}
                >
                  {groupedSessions.filtered.length === 0 ? (
                    <div className="px-2.5 py-4 text-center text-xs text-[var(--text-faint)]">
                      <p>Eşleşen test bölümü yok.</p>
                      {sessionSearch ? (
                        <button
                          type="button"
                          onClick={() => setSessionSearch("")}
                          className="mt-1.5 font-medium text-[var(--primary)] hover:underline"
                        >
                          Aramayı temizle
                        </button>
                      ) : null}
                    </div>
                  ) : (
                    <>
                      {[
                        { label: "Aktif Proje", items: groupedSessions.active },
                        {
                          label: groupedSessions.active.length > 0 ? "Diğer Projeler" : null,
                          items: groupedSessions.others,
                        },
                      ].map((group) =>
                        group.items.length === 0 ? null : (
                          <div key={group.label ?? "all"} className="mb-1 last:mb-0">
                            {group.label ? (
                              <p className="px-2.5 py-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">
                                {group.label}
                              </p>
                            ) : null}
                            {group.items.map((session) => {
                              const parent = session.project_id
                                ? projectsById.get(session.project_id)
                                : undefined;
                              const parentTag = parent ? `${parent.code || parent.name} · ` : "";
                              return (
                                <button
                                  key={session.id}
                                  type="button"
                                  role="option"
                                  aria-selected={session.id === sessionId}
                                  className={cn(
                                    "flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-[var(--surface-3)]",
                                    session.id === sessionId && "bg-[var(--primary-soft)]",
                                  )}
                                  onClick={() => void selectSession(session.id)}
                                >
                                  <span
                                    className={cn(
                                      "mt-1 status-dot",
                                      session.result_summary?.air?.status === "BASARILI"
                                        ? "tone-pass"
                                        : "tone-pending",
                                    )}
                                    aria-hidden
                                  />
                                  <span className="min-w-0 flex-1">
                                    <span className="flex items-center justify-between gap-2">
                                      <span className="truncate text-[12.5px] font-medium">
                                        {session.name}
                                      </span>
                                      {session.id === sessionId ? (
                                        <Check size={13} className="tone-pass" />
                                      ) : null}
                                    </span>
                                    <span className="mt-0.5 block truncate text-[11px] text-[var(--text-faint)]">
                                      {parentTag}
                                      {session.status} · rev. {session.revision} ·{" "}
                                      {relativeTime(session.updated_at)}
                                    </span>
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                        ),
                      )}
                    </>
                  )}
                </div>
                <div className="border-t border-[var(--border)] p-1.5">
                  <button
                    type="button"
                    className="nav-item"
                    onClick={() => {
                      setPickerOpen(false);
                      if (dirty) setConfirmNew(true);
                      else createNew();
                    }}
                  >
                    <Plus size={14} aria-hidden />
                    Yeni Bölüm
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          <div className="ml-auto flex items-center gap-2">
            {onOpenCommandPalette ? (
              <button
                type="button"
                onClick={onOpenCommandPalette}
                aria-keyshortcuts="Control+K Meta+K"
                title="Hızlı Geçiş ve Komutlar (Ctrl+K / ⌘K)"
                className="hidden items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-muted)] transition hover:border-[var(--border-strong)] hover:text-[var(--text)] md:inline-flex"
              >
                <Search size={12} aria-hidden />
                <span>Ara</span>
                <kbd className="rounded border border-[var(--border)] bg-[var(--surface)] px-1 font-mono text-[11px]">
                  ⌘K
                </kbd>
              </button>
            ) : null}
            {activeOcrJob && tab !== "ocr" ? (
              <div
                className="inline-flex items-center gap-1 rounded-full border border-[color-mix(in_srgb,var(--primary)_38%,var(--border))] bg-[color-mix(in_srgb,var(--primary)_12%,var(--surface-2))] py-0.5 pl-2.5 pr-1 text-[11px] font-semibold text-[var(--primary)]"
                data-testid="topbar-ocr-indicator"
              >
                <button
                  type="button"
                  className="inline-flex items-center gap-1.5 hover:underline"
                  title={`${activeOcrJob.fileName} — ${activeOcrJob.stage} (OCR sekmesine git)`}
                  onClick={() => setTab("ocr")}
                >
                  <Loader2 size={12} className="animate-spin" aria-hidden />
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
                  <X size={12} aria-hidden />
                </button>
              </div>
            ) : null}

            <Button
              size="sm"
              variant={dirty ? "primary" : "default"}
              className="hidden sm:inline-flex"
              icon={saveSession.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
              disabled={saveSession.isPending}
              onClick={() => {
                if (tab === "forms") window.dispatchEvent(new CustomEvent("hydro:save"));
                else saveSession.mutate();
              }}
            >
              {saveSession.isPending ? "Kaydediliyor" : "Kaydet"}
            </Button>
            <IconButton
              label="Kaydet"
              className="sm:hidden"
              disabled={saveSession.isPending}
              onClick={() => {
                if (tab === "forms") window.dispatchEvent(new CustomEvent("hydro:save"));
                else saveSession.mutate();
              }}
            >
              {saveSession.isPending ? <Loader2 size={18} className="animate-spin" /> : <Save size={18} />}
            </IconButton>

            {authMe?.enforced_auth ? (
              authMe.authenticated && authMe.user ? (
                <div
                  className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] py-0.5 pl-2.5 pr-1 text-[11px] font-medium text-[var(--text-soft)] md:inline-flex"
                  data-testid="topbar-auth-pill"
                >
                  <UserCheck size={12} aria-hidden />
                  <span className="max-w-[120px] truncate">
                    {authMe.user.name || authMe.user.sub}
                  </span>
                  <span className="rounded bg-[var(--surface-3)] px-1 text-[10px] uppercase">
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
                  className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-[11px] font-medium text-[var(--text)] hover:bg-[var(--surface-3)] md:inline-flex"
                >
                  <LogIn size={12} aria-hidden />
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
                <ArrowUpCircle size={12} aria-hidden />
                v{updateStatus.latest_version} Güncelle
              </button>
            ) : null}

            <IconButton
              label={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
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

      <ConfirmDialog
        open={confirmNew}
        title="Yeni Test Bölümü açılsın mı?"
        message={
          <span>
            Kaydedilmemiş değişiklikler var. Yeni Test Bölümü açarsanız sunucuya kaydedilmemiş
            mevcut değişiklikler kaybolur.
          </span>
        }
        confirmLabel="Yeni Bölüm Aç"
        onConfirm={createNew}
        onClose={() => setConfirmNew(false)}
      />

      <ConfirmDialog
        open={pendingSwitchId !== null}
        title="Kaydedilmemiş değişiklikler var"
        message={
          <span>
            Başka bir Test Bölümüne geçerseniz sunucuya kaydedilmemiş mevcut değişiklikler kaybolur.
          </span>
        }
        confirmLabel="Kaydetmeden geç"
        danger
        onConfirm={() => {
          const nextId = pendingSwitchId;
          setPendingSwitchId(null);
          if (nextId) void selectSession(nextId, true);
        }}
        onClose={() => setPendingSwitchId(null)}
      />
    </>
  );
}
