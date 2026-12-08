import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  PlanProfileQueueList,
  overallQueuePercent,
  sheetPercent,
  type PlanProfileQueueItem,
} from "./PlanProfileQueueList";

function makeFile(name: string, size = 4096): File {
  return new File([new Uint8Array(size)], name, { type: "application/pdf" });
}

describe("PlanProfileQueueList progress helpers", () => {
  it("computes per-file and overall percentages across queued states", () => {
    const items: PlanProfileQueueItem[] = [
      { id: "1", file: makeFile("a.pdf"), status: "done", sectionCount: 3 },
      {
        id: "2",
        file: makeFile("b.dwg"),
        status: "scanning",
        progress: {
          stage: "dxf_parse",
          percent: 50,
          detail: "DXF çizimi okunuyor",
          pages_done: 0,
          pages_total: 0,
          engine: "ezdxf",
          orientation_deg: null,
          elapsed_s: 4,
        },
      },
      { id: "3", file: makeFile("c.pdf"), status: "pending" },
      {
        id: "4",
        file: makeFile("d.dwg"),
        status: "error",
        error: "DWG okunamadı",
        progress: {
          stage: "failed",
          percent: 45,
          detail: "DWG okunamadı",
          pages_done: 0,
          pages_total: 0,
          engine: "libredwg",
          orientation_deg: null,
          elapsed_s: 12,
        },
      },
    ];

    expect(sheetPercent(items[0])).toBe(100);
    expect(sheetPercent(items[1])).toBe(50);
    expect(sheetPercent(items[2])).toBe(0);
    expect(sheetPercent(items[3])).toBe(45);
    // done(100) + scanning(50) + pending(0) + error(100) = 250 / 4 = 63
    expect(overallQueuePercent(items)).toBe(63);
  });

  it("renders overall progress bar and individual file progress bars", () => {
    const items: PlanProfileQueueItem[] = [
      { id: "1", file: makeFile("pafta-1.pdf"), status: "done", sectionCount: 11 },
      {
        id: "2",
        file: makeFile("pafta-2.dwg"),
        status: "scanning",
        progress: {
          stage: "ocr_extract",
          percent: 60,
          detail: "Sayfa 6 / 10 OCR okunuyor",
          pages_done: 6,
          pages_total: 10,
          engine: "macos_vision",
          orientation_deg: 90,
          elapsed_s: 10,
        },
      },
      { id: "3", file: makeFile("pafta-3.dwg"), status: "pending" },
    ];

    render(
      <PlanProfileQueueList
        items={items}
        isScanning={true}
        elapsedS={18}
        progressText="Taranıyor..."
        onRemove={vi.fn()}
      />,
    );

    const overallBar = screen.getByRole("progressbar", {
      name: "Toplam pafta tarama ilerlemesi",
    });
    expect(overallBar).toHaveAttribute("aria-valuenow", "53");

    const file1Bar = screen.getByRole("progressbar", { name: "pafta-1.pdf ilerlemesi" });
    const file2Bar = screen.getByRole("progressbar", { name: "pafta-2.dwg ilerlemesi" });
    const file3Bar = screen.getByRole("progressbar", { name: "pafta-3.dwg ilerlemesi" });

    expect(file1Bar).toHaveAttribute("aria-valuenow", "100");
    expect(file2Bar).toHaveAttribute("aria-valuenow", "60");
    expect(file3Bar).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByText(/Sayfa 6 \/ 10 OCR okunuyor/)).toBeInTheDocument();
    expect(screen.getByText(/macOS Vision/)).toBeInTheDocument();
  });
});
