import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { useAppStore } from "../../store/useAppStore";
import { ResizableFormTableShell } from "./FormTablePrimitives";

describe("ResizableFormTableShell", () => {
  beforeEach(() => {
    window.localStorage.clear();
    useAppStore.setState({ desktopSidebarOpen: true });
  });

  it("switches height presets, density modes, keyboard resize, and Tam Genişlik sidebar toggle", () => {
    render(
      <ResizableFormTableShell ariaLabel="Test İzleme Tablosu" storageKey="test-tbl" rowCount={12}>
        <table className="data">
          <tbody>
            <tr>
              <td>Örnek Satır</td>
            </tr>
          </tbody>
        </table>
      </ResizableFormTableShell>,
    );

    const region = screen.getByRole("region", { name: "Test İzleme Tablosu" });
    expect(region.style.maxHeight).toBe("clamp(260px, 50dvh, 720px)");
    expect(region.className).toContain("table-density-standard");

    fireEvent.click(screen.getByRole("button", { name: "L" }));
    expect(region).toHaveStyle({ maxHeight: "620px" });

    fireEvent.click(screen.getByRole("button", { name: "Geniş" }));
    expect(region.className).toContain("table-density-comfort");

    const fullBtn = screen.getByRole("button", { name: /Tam Genişlik/i });
    expect(useAppStore.getState().desktopSidebarOpen).toBe(true);
    fireEvent.click(fullBtn);
    expect(useAppStore.getState().desktopSidebarOpen).toBe(false);

    const handle = screen.getByRole("slider", { name: /yüksekliğini ayarla/i });
    fireEvent.keyDown(handle, { key: "ArrowDown" });
    expect(screen.getByText(/px$/)).toBeInTheDocument();
  });
});
