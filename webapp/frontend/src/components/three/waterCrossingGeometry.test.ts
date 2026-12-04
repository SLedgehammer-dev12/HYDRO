import { describe, expect, it } from "vitest";
import {
  classifyWaterCrossingVisual,
  createMeanderParams,
  resolveCrossingProtection,
  sampleMeanderPoint,
} from "./waterCrossingGeometry";

describe("classifyWaterCrossingVisual", () => {
  it("classifies DSI irrigation and drainage canals straight", () => {
    expect(
      classifyWaterCrossingVisual({
        kind: "wet_stream",
        label: "DSİ SULAMA KANALI GEÇİŞİ (CCW)",
      }),
    ).toBe("canal");

    expect(
      classifyWaterCrossingVisual({
        kind: "dry_stream",
        label: "DSİ DRENAJ KANALI",
      }),
    ).toBe("dry_canal");
  });

  it("classifies regular wet and dry streams as meandering creeks", () => {
    expect(
      classifyWaterCrossingVisual({
        kind: "wet_stream",
        label: "DERE GEÇİŞİ (CCW)",
        protection_type: "CCW",
      }),
    ).toBe("meander_stream");

    expect(
      classifyWaterCrossingVisual({
        kind: "dry_stream",
        label: "KURU DERE GEÇİŞİ",
      }),
    ).toBe("meander_dry_stream");
  });

  it("classifies HDD and wide rivers as river_hdd without overriding explicit CCW/LCW", () => {
    expect(
      classifyWaterCrossingVisual({
        kind: "hdd",
        label: "YATAY SONDAJ",
      }),
    ).toBe("river_hdd");

    expect(
      classifyWaterCrossingVisual({
        kind: "wet_stream",
        label: "ARAS NEHRİ GEÇİŞİ",
        span_m: 120,
      }),
    ).toBe("river_hdd");

    // Explicit CCW protection must stay meander_stream even with wide span
    expect(
      classifyWaterCrossingVisual({
        kind: "wet_stream",
        label: "BÜYÜK DERE (CCW)",
        protection_type: "CCW",
        span_m: 60,
      }),
    ).toBe("meander_stream");
  });

  it("returns null for road, railway, and utility crossings", () => {
    expect(classifyWaterCrossingVisual({ kind: "highway", label: "KGM YOL" })).toBeNull();
    expect(classifyWaterCrossingVisual({ kind: "railway", label: "TCDD" })).toBeNull();
    expect(classifyWaterCrossingVisual({ kind: "power_line", label: "380 kV ENH" })).toBeNull();
  });
});

describe("resolveCrossingProtection", () => {
  it("resolves explicit codes, inline label tags, and defaults per crossing type", () => {
    expect(
      resolveCrossingProtection({ kind: "wet_stream", protection_type: "ccw" }, "canal"),
    ).toBe("CCW");
    expect(
      resolveCrossingProtection({ kind: "highway", label: "DEVLET YOLU CS" }, null),
    ).toBe("CS");
    expect(resolveCrossingProtection({ kind: "railway", label: "TCDD" }, null)).toBe("CASING");
    expect(resolveCrossingProtection({ kind: "dry_stream", label: "KURU DERE" }, "meander_dry_stream")).toBe("LCW");
    expect(resolveCrossingProtection({ kind: "hdd", label: "NEHİR" }, "river_hdd")).toBe("HDD");
  });
});

describe("createMeanderParams & sampleMeanderPoint", () => {
  it("is deterministic for a given KP and passes through pipe centerline x=0 at z=0", () => {
    const p1 = createMeanderParams(1450.25, 2.2, 7.0);
    const p2 = createMeanderParams(1450.25, 2.2, 7.0);
    expect(p1).toEqual(p2);

    const mid = sampleMeanderPoint(0, p1);
    expect(mid.x).toBe(0);
    expect(mid.z).toBe(0);
    expect(Math.hypot(mid.nx, mid.nz)).toBeCloseTo(1, 5);
    expect(mid.halfW).toBeGreaterThan(0);

    const wing = sampleMeanderPoint(4.5, p1);
    expect(Math.abs(wing.x)).toBeGreaterThan(0);
  });
});
