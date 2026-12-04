import { describe, expect, it } from "vitest";
import {
  batchPercent,
  engineLabel,
  estimateRemainingSeconds,
  formatDuration,
  isIndeterminate,
  orientationLabel,
  overallPercent,
  rowPercent,
} from "./ocrProgress";

describe("overallPercent", () => {
  it("maps stages to weighted ranges", () => {
    expect(overallPercent("upload")).toBe(0);
    expect(overallPercent("parse")).toBe(75);
    expect(overallPercent("compare")).toBe(90);
  });

  it("scales the OCR stage by page progress", () => {
    expect(overallPercent("extract", { done: 0, total: 10 })).toBe(5);
    expect(overallPercent("extract", { done: 5, total: 10 })).toBe(40);
    expect(overallPercent("extract", { done: 10, total: 10 })).toBe(75);
    expect(overallPercent("extract", { done: 99, total: 10 })).toBe(75);
  });

  it("is indeterminate only while OCR page count is unknown", () => {
    expect(isIndeterminate("extract", null)).toBe(true);
    expect(isIndeterminate("extract", { done: 1, total: 4 })).toBe(false);
    expect(isIndeterminate("parse", null)).toBe(false);
  });
});

describe("estimateRemainingSeconds", () => {
  it("hides unreliable early estimates", () => {
    expect(estimateRemainingSeconds(3, 50)).toBeNull();
    expect(estimateRemainingSeconds(30, 5)).toBeNull();
    expect(estimateRemainingSeconds(30, 100)).toBeNull();
  });

  it("extrapolates from elapsed time and percent", () => {
    expect(estimateRemainingSeconds(30, 50)).toBe(30);
    expect(estimateRemainingSeconds(34, 62)).toBe(21);
  });
});

describe("labels", () => {
  it("formats durations", () => {
    expect(formatDuration(21)).toBe("21 sn");
    expect(formatDuration(60)).toBe("1 dk");
    expect(formatDuration(72)).toBe("1 dk 12 sn");
  });

  it("labels known engines and normalizes orientation", () => {
    expect(engineLabel("vision")).toBe("macOS Vision");
    expect(engineLabel("windows_ocr")).toBe("Windows OCR");
    expect(engineLabel("custom")).toBe("custom");
    expect(engineLabel("")).toBeNull();
    expect(engineLabel(null)).toBeNull();
    expect(orientationLabel(90)).toBe("90°");
    expect(orientationLabel(-90)).toBe("270°");
    expect(orientationLabel(null)).toBeNull();
  });
});

describe("queue percentages", () => {
  it("computes per-row and batch percentages", () => {
    const items = [
      { status: "succeeded" as const },
      { status: "analyzing" as const, progress: { percent: 40 } },
      { status: "pending" as const },
      { status: "failed" as const, progress: { percent: 35 } },
    ];
    expect(rowPercent(items[0])).toBe(100);
    expect(rowPercent(items[1])).toBe(40);
    expect(rowPercent(items[2])).toBe(0);
    expect(rowPercent(items[3])).toBe(35);
    expect(batchPercent(items)).toBe(60);
    expect(batchPercent([])).toBe(0);
  });
});
