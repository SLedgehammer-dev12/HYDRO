import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useProjects, useSaveSession } from "../../hooks/queries";
import { DEMO_META } from "../../lib/mock";
import { useAppStore } from "../../store/useAppStore";
import { DatabaseAdminPanel } from "./DatabaseAdminPanel";

describe("Slice 2: Docker Admin Token UI (F4) & Offline Fallback Hardening (F3)", () => {
  beforeEach(() => {
    sessionStorage.clear();
    useAppStore.setState({
      backend: "online",
      sessionApiReady: true,
      toasts: [],
      dirty: true,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    sessionStorage.clear();
  });

  it("F4/R25: exchanges the admin token for an HttpOnly session cookie and never stores it in JS", async () => {
    let sessionActive = false;
    let postedToken = "";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/meta")) {
        return new Response(
          JSON.stringify({
            ...DEMO_META,
            features: {
              ...DEMO_META.features,
              admin_token_configured: true,
              is_loopback_host: false,
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/system/admin/session") && method === "GET") {
        return new Response(
          JSON.stringify({ required: true, authenticated: sessionActive, expires_in_s: 1800 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/system/admin/session") && method === "POST") {
        postedToken = String(JSON.parse(String(init?.body ?? "{}")).token ?? "");
        if (postedToken !== "docker-secret-42") {
          return new Response(
            JSON.stringify({ code: "admin_token_required", message: "Gecersiz yonetici jetonu." }),
            { status: 403, headers: { "Content-Type": "application/json" } },
          );
        }
        sessionActive = true;
        return new Response(
          JSON.stringify({ authenticated: true, expires_in_s: 1800 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/system/admin/session") && method === "DELETE") {
        sessionActive = false;
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/system/db-stats")) {
        if (!sessionActive) {
          return new Response(
            JSON.stringify({
              code: "admin_token_required",
              message: "Veritabani yonetim islemleri icin gecerli yonetici oturumu gereklidir.",
            }),
            { status: 403, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({
            dialect: "sqlite",
            is_sqlite: true,
            schema_migration: "0003",
            integrity_status: "ok",
            journal_mode: "wal",
            db_size_bytes: 4096,
            wal_size_bytes: 0,
            workspace_count: 1,
            storage: {
              uploads_bytes: 0,
              uploads_files: 0,
              exports_bytes: 0,
              exports_files: 0,
              backups_bytes: 0,
              backups_count: 0,
            },
            table_counts: { projects: 2, sessions: 4, section_forms: 16 },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <DatabaseAdminPanel />
      </QueryClientProvider>,
    );

    const tokenInput = await screen.findByPlaceholderText(/Yerel yönetici anahtarını girin/i);
    fireEvent.change(tokenInput, { target: { value: "docker-secret-42" } });
    fireEvent.click(screen.getByRole("button", { name: /Oturum Aç/i }));

    await waitFor(() => {
      expect(postedToken).toBe("docker-secret-42");
      expect(screen.getByText(/Bütünlük OK/i)).toBeTruthy();
    });
    expect(sessionStorage.getItem("hydro.admin_token")).toBeNull();
    expect((tokenInput as HTMLInputElement).value).toBe("");

    fireEvent.click(screen.getByRole("button", { name: /Oturumu Kapat/i }));
    await waitFor(() => {
      expect(sessionActive).toBe(false);
    });
    expect(fetchSpy).toHaveBeenCalled();
  });

  it("F3: transient read failure does not flip global backend to demo, and offline save warns + tracks pendingServerSync", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={qc}>{children}</QueryClientProvider>
    );

    const { result: projHook } = renderHook(() => useProjects(), { wrapper });
    await waitFor(() => {
      expect(projHook.current.isFetched).toBe(true);
    });
    // Global backend must remain "online" after a single transient query error
    expect(useAppStore.getState().backend).toBe("online");

    // When genuinely in demo/offline mode, saving pushes a warning toast and sets pendingServerSync
    useAppStore.setState({ backend: "demo", toasts: [], dirty: true, pendingServerSync: false });
    const { result: saveHook } = renderHook(() => useSaveSession(), { wrapper });
    await saveHook.current.mutateAsync();

    const st = useAppStore.getState();
    expect(st.pendingServerSync).toBe(true);
    expect(st.toasts.some((t) => t.tone === "warning")).toBe(true);
    expect(st.toasts.some((t) => t.tone === "success")).toBe(false);
  });
});
