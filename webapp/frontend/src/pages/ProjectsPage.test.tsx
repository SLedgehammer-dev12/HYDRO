import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Project } from "../lib/types";
import { useAppStore } from "../store/useAppStore";
import { ProjectsPage } from "./ProjectsPage";

function makeProjects(count: number): Project[] {
  return Array.from({ length: count }, (_, idx) => {
    const n = idx + 1;
    const status = idx < 3 ? "archived" : idx < 8 ? "completed" : "active";
    return {
      id: `proj-${n}`,
      code: `PRJ-${String(n).padStart(3, "0")}`,
      name: `Proje Hattı ${String(n).padStart(3, "0")}`,
      client: idx % 2 === 0 ? "BOTAŞ" : "Bölge Müdürlüğü",
      contractor: idx === 54 ? "ÖzelYüklenici" : "AnaYüklenici",
      supervisor: null,
      pipeline_length_m: 12000,
      status,
      defaults: {},
      description: null,
      section_count: count - idx,
      health: {
        passed_sections: idx === 1 ? 5 : 0,
        failed_sections: idx === 0 ? 2 : 0,
        pending_sections: Math.max(0, count - idx - (idx === 0 ? 2 : idx === 1 ? 5 : 0)),
        completed_sections: idx === 1 ? 5 : 0,
      },
      created_at: "2026-10-01T10:00:00Z",
      updated_at: new Date(Date.UTC(2026, 10, 28, 12, 0, count - idx)).toISOString(),
    };
  });
}

const mockProjects = makeProjects(65);
const mockBulkStatusMutate = vi.fn();
const mockCloneProjectMutate = vi.fn();

vi.mock("../hooks/queries", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../hooks/queries")>();
  return {
    ...actual,
    useProjects: () => ({ data: mockProjects, isLoading: false, error: null }),
    useSessions: () => ({ data: [], isLoading: false, error: null }),
    useProjectScene: () => ({ data: null, isLoading: false, error: null }),
    useCreateProject: () => ({ mutate: vi.fn(), isPending: false }),
    useUpdateProject: () => ({ mutate: vi.fn(), isPending: false }),
    useBulkUpdateProjectStatus: () => ({ mutate: mockBulkStatusMutate, isPending: false }),
    useCloneProject: () => ({ mutate: mockCloneProjectMutate, isPending: false }),
    useDeleteProject: () => ({ mutate: vi.fn(), isPending: false }),
    useCreateSession: () => ({ mutate: vi.fn(), isPending: false }),
    useDuplicateSession: () => ({ mutate: vi.fn(), isPending: false }),
    useDeleteSection: () => ({ mutate: vi.fn(), isPending: false }),
    useOpenSession: () => ({ mutate: vi.fn(), isPending: false }),
  };
});

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ProjectsPage />
    </QueryClientProvider>,
  );
}

describe("ProjectsPage multi-project scale UX (65+ projects)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.location.hash = "#/projects";
    if (!HTMLDialogElement.prototype.showModal) {
      HTMLDialogElement.prototype.showModal = function showModalMock() {
        this.open = true;
      };
    }
    if (!HTMLDialogElement.prototype.close) {
      HTMLDialogElement.prototype.close = function closeMock() {
        this.open = false;
      };
    }
    mockBulkStatusMutate.mockReset();
    mockCloneProjectMutate.mockReset();
    useAppStore.setState({ tab: "projects", projectId: "proj-1" });
  });

  it("paginates initial 25 rows, searches across all 65 projects, filters by status, and pins to top", () => {
    renderPage();

    const list = screen.getByRole("list", { name: /Kayıtlı projeler listesi/i });
    expect(within(list).getAllByRole("listitem")).toHaveLength(25);

    const loadMoreBtn = screen.getByRole("button", { name: /Daha fazla göster \(40 kaldı\)/i });
    fireEvent.click(loadMoreBtn);
    expect(within(list).getAllByRole("listitem")).toHaveLength(50);

    const searchInput = screen.getByRole("searchbox", { name: /Proje ara/i });
    fireEvent.change(searchInput, { target: { value: "ÖzelYüklenici" } });
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByText(/Proje Hattı 055/i)).toBeInTheDocument();

    fireEvent.change(searchInput, { target: { value: "OLMAYAN-XYZ" } });
    expect(screen.getByText(/eşleşen proje yok/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Filtreleri temizle/i }));

    fireEvent.click(screen.getByRole("button", { name: "Arşiv" }));
    expect(within(screen.getByRole("list", { name: /Kayıtlı projeler listesi/i })).getAllByRole("listitem")).toHaveLength(3);

    fireEvent.click(screen.getByRole("button", { name: "Tümü" }));
    const pinTarget = screen.getByRole("button", { name: /Proje Hattı 010 projesini sabitle/i });
    fireEvent.click(pinTarget);
    const itemsAfterPin = within(screen.getByRole("list", { name: /Kayıtlı projeler listesi/i })).getAllByRole("listitem");
    expect(itemsAfterPin[0]).toHaveTextContent("Proje Hattı 010");
  });

  it("switches to Portfolio Table view, displays health badges, runs bulk archive, and opens a project back in workspace", () => {
    renderPage();

    fireEvent.click(screen.getByRole("button", { name: /Portföy Tablosu/i }));

    const table = screen.getByRole("table", { name: /Proje portföy tablosu/i });
    expect(table).toBeInTheDocument();
    expect(within(table).getByText("2 başarısız")).toBeInTheDocument();
    expect(within(table).getByText("5/64 uygun")).toBeInTheDocument();

    fireEvent.click(within(table).getByRole("checkbox", { name: /Proje Hattı 001 projesini seç/i }));
    fireEvent.click(within(table).getByRole("checkbox", { name: /Proje Hattı 002 projesini seç/i }));

    const bulkRegion = screen.getByRole("region", { name: /Toplu proje işlemleri/i });
    expect(bulkRegion).toHaveTextContent("2 proje seçildi");
    fireEvent.click(within(bulkRegion).getByRole("button", { name: /Arşivle/i }));

    expect(mockBulkStatusMutate).toHaveBeenCalledTimes(1);
    expect(mockBulkStatusMutate).toHaveBeenCalledWith({
      projectIds: ["proj-1", "proj-2"],
      status: "archived",
    });

    fireEvent.click(within(table).getByRole("button", { name: /Proje Hattı 002 projesini aç/i }));
    expect(screen.getByRole("list", { name: /Kayıtlı projeler listesi/i })).toBeInTheDocument();
    expect(useAppStore.getState().projectId).toBe("proj-2");
  });

  it("filters by failing health KPI chip and clones a project from Portfolio Table", () => {
    renderPage();

    fireEvent.click(screen.getByRole("button", { name: /Portföy Tablosu/i }));

    const kpiRegion = screen.getByRole("region", { name: /Portföy özet metrikleri/i });
    fireEvent.click(within(kpiRegion).getByRole("button", { name: /Başarısız Kesitli/i }));

    const table = screen.getByRole("table", { name: /Proje portföy tablosu/i });
    const rows = within(table).getAllByRole("row");
    // 1 header row + 1 matching failing project row
    expect(rows).toHaveLength(2);
    expect(table).toHaveTextContent("Proje Hattı 001");
    expect(window.location.hash).toContain("failed=1");

    fireEvent.click(
      within(table).getByRole("button", { name: /Proje Hattı 001 projesini şablon olarak kopyala/i }),
    );
    fireEvent.click(screen.getByRole("button", { name: /Kopyayı oluştur/i }));

    expect(mockCloneProjectMutate).toHaveBeenCalledTimes(1);
    expect(mockCloneProjectMutate.mock.calls[0][0]).toEqual({
      projectId: "proj-1",
      payload: {
        name: "Proje Hattı 001 (Kopya)",
        code: "PRJ-001-K",
        mode: "template",
      },
    });
  });
});
