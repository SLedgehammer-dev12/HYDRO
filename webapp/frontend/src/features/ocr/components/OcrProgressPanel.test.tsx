import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import OcrProgressPanel from "./OcrProgressPanel";

describe("OcrProgressPanel", () => {
  it("shows percent, ETA, engine, orientation and page progress", () => {
    render(
      <OcrProgressPanel
        stage="extract"
        pageProgress={{ done: 7, total: 12 }}
        elapsedS={34}
        stageNote={null}
        engine="vision"
        orientationDeg={90}
        fileName="hizan.pdf"
      />,
    );
    // 5 + 70 * 7/12 = 45.83 -> 46
    expect(screen.getByText("46%")).toBeInTheDocument();
    expect(screen.getByText(/Motor: macOS Vision/)).toBeInTheDocument();
    expect(screen.getByText(/Yön: 90°/)).toBeInTheDocument();
    expect(screen.getByText(/tahmini kalan ≈ 40 sn/)).toBeInTheDocument();
    const overall = screen.getByRole("progressbar", { name: "Toplam OCR ilerlemesi" });
    expect(overall).toHaveAttribute("aria-valuenow", "46");
    const pages = screen.getByRole("progressbar", { name: "OCR sayfa ilerlemesi" });
    expect(pages).toHaveAttribute("aria-valuenow", "7");
    expect(pages).toHaveAttribute("aria-valuemax", "12");
  });

  it("is indeterminate with no ETA or engine rows when data is not available yet", () => {
    render(
      <OcrProgressPanel stage="extract" pageProgress={null} elapsedS={2} stageNote="Sunucu analizi başlattı." />,
    );
    const overall = screen.getByRole("progressbar", { name: "Toplam OCR ilerlemesi" });
    expect(overall).not.toHaveAttribute("aria-valuenow");
    expect(screen.queryByText(/tahmini kalan/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Motor:/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Yön:/)).not.toBeInTheDocument();
    expect(screen.getByText("Sunucu analizi başlattı.")).toBeInTheDocument();
  });
});
