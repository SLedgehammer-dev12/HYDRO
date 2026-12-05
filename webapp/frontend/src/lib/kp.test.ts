import { describe, expect, it } from "vitest";
import {
  evaluateProjectKpContinuity,
  evaluateSegmentConsistency,
  extractKpFromLocation,
  formatKp,
  mergePlanProfileScans,
  normalizeKpText,
  parseKpMeters,
} from "./kp";
import type { PlanProfileScanResponse, SegmentRow, SessionListItem } from "./types";

function makeSession(
  id: string,
  name: string,
  sectionNo: string,
  startKp: string,
  endKp: string,
): SessionListItem {
  return {
    id,
    project_id: "proj-1",
    name,
    status: "active",
    revision: 1,
    updated_at: "2026-11-19T00:00:00Z",
    section_meta: {
      section_no: sectionNo,
      description: "",
      location: "",
      start_kp: startKp,
      end_kp: endKp,
      test_date: "",
      test_type: "Hidrostatik test",
      notes: "",
    },
  };
}

describe("KP parsers & formatters", () => {
  it("parses chainage, km, m and numeric values", () => {
    expect(parseKpMeters("0+000")).toBe(0);
    expect(parseKpMeters("12+350")).toBe(12350);
    expect(parseKpMeters("KP 12+345,5")).toBe(12345.5);
    expect(parseKpMeters("12.5 km")).toBe(12500);
    expect(parseKpMeters("12000 m")).toBe(12000);
    expect(parseKpMeters("gecersiz")).toBeNull();
    expect(parseKpMeters(-5)).toBeNull();
  });

  it("formats and extracts KP ranges", () => {
    expect(formatKp(12000)).toBe("12+000");
    expect(formatKp(12345.5)).toBe("12+345,5");
    expect(normalizeKpText("kp 5.5 km")).toBe("5+500");
    expect(extractKpFromLocation("KP 0+000 - 12+000")).toEqual({
      start_kp: "0+000",
      end_kp: "12+000",
    });
  });
});

describe("KP continuity and segment checks", () => {
  it("passes when consecutive sections align cleanly without gaps or overlaps", () => {
    const res = evaluateProjectKpContinuity([
      makeSession("s1", "Kesit 1", "K-01", "0+000", "5+000"),
      makeSession("s2", "Kesit 2", "K-02", "5+000", "12+000"),
    ]);
    expect(res.status).toBe("pass");
    expect(res.sumMatchesPipeline).toBe(true);
    expect(res.totalSectionsLengthM).toBe(12000);
    expect(res.issues).toHaveLength(0);
  });

  it("fails and reports gaps or overlaps between sections", () => {
    const gapped = evaluateProjectKpContinuity([
      makeSession("s1", "Kesit 1", "K-01", "0+000", "5+000"),
      makeSession("s2", "Kesit 2", "K-02", "5+500", "12+000"),
    ]);
    expect(gapped.status).toBe("fail");
    expect(gapped.issues.some((msg) => msg.includes("boşluk"))).toBe(true);

    const overlapped = evaluateProjectKpContinuity([
      makeSession("s1", "Kesit 1", "K-01", "0+000", "5+200"),
      makeSession("s2", "Kesit 2", "K-02", "5+000", "12+000"),
    ]);
    expect(overlapped.status).toBe("fail");
    expect(overlapped.issues.some((msg) => msg.includes("bindirme"))).toBe(true);
  });

  it("evaluates segment total length against section bounds", () => {
    const segments: SegmentRow[] = [
      {
        id: "seg-1",
        outside_diameter_mm: 609.6,
        wall_thickness_mm: 7.1,
        length_m: 1000,
        start_station_m: 0,
        nps_label: "24 in",
        schedule_label: "STD",
      },
      {
        id: "seg-2",
        outside_diameter_mm: 609.6,
        wall_thickness_mm: 9.5,
        length_m: 2000,
        start_station_m: 1000,
        nps_label: "24 in",
        schedule_label: "XS",
      },
    ];
    const meta = makeSession("s1", "Kesit 1", "K-01", "0+000", "3+000").section_meta!;
    const ok = evaluateSegmentConsistency({ segments, sectionMeta: meta, fallbackLengthM: 3000 });
    expect(ok.status).toBe("pass");
    expect(ok.lengthMatchesSection).toBe(true);

    const mismatch = evaluateSegmentConsistency({
      segments: segments.slice(0, 1),
      sectionMeta: meta,
      fallbackLengthM: 3000,
    });
    expect(mismatch.status).toBe("fail");
    expect(mismatch.lengthMatchesSection).toBe(false);
  });

  it("merges detailed plan-profile scans into masterAlignment with WT, landmarks, and 3D plan coords", () => {
    const scan1: PlanProfileScanResponse = {
      file_name: "0-4000.pdf",
      page_count: 1,
      extraction_method: "pdf-vector-band",
      strategy: "auto_split",
      detected_sheet_kind: "detailed_plan_profile",
      recommended_commit_mode: "master_alignment_only",
      station_count: 2,
      elevation_point_count: 2,
      min_kp: "0+000",
      max_kp: "2+000",
      total_length_m: 2000,
      pipe_meta: {
        outside_diameter_mm: 609.6,
        wall_thickness_mm: 7.92,
        design_pressure_bar: 75,
        material_grade: "API-5L X60",
        smys_mpa: 415,
      },
      profile_points: [
        { kp: "0+000", station_m: 0, elevation_m: 100, plan_x_m: 0, plan_z_m: 0 },
        { kp: "2+000", station_m: 2000, elevation_m: 140, plan_x_m: 1950, plan_z_m: 180 },
      ],
      wt_segments: [{ start_kp_m: 0, end_kp_m: 2000, wall_thickness_mm: 7.92 }],
      landmarks: [
        {
          station_m: 1500,
          kp_m: 1500,
          kp: "1+500",
          kind: "crossing",
          label: "Karayolu Geçişi",
          elevation_m: 130,
        },
      ],
      draft_sections: [
        {
          section_no: "K-01",
          start_kp: "0+000",
          end_kp: "2+000",
          start_m: 0,
          end_m: 2000,
          length_m: 2000,
          description: "Oto",
          start_elevation_m: 100,
          end_elevation_m: 140,
          highest_elevation_m: 140,
          lowest_elevation_m: 100,
          outside_diameter_mm: 609.6,
          wall_thickness_mm: 7.92,
          design_pressure_bar: 75,
          material_grade: "API-5L X60",
          smys_mpa: 415,
          prev_end_kp: null,
          continuity_ok: true,
          continuity_note: "Başlangıç",
        },
      ],
      continuity_ok: true,
      continuity_issues: [],
      warnings: [],
    };

    const { mergedScan, masterAlignment } = mergePlanProfileScans([scan1]);
    expect(mergedScan.detected_sheet_kind).toBe("detailed_plan_profile");
    expect(mergedScan.recommended_commit_mode).toBe("master_alignment_only");
    expect(mergedScan.profile_points[1].plan_z_m).toBe(180);
    expect(mergedScan.wt_segments).toHaveLength(1);
    expect(mergedScan.landmarks).toHaveLength(1);
    expect(masterAlignment).not.toBeNull();
    expect(masterAlignment?.sheet_kind).toBe("detailed_plan_profile");
    expect(masterAlignment?.profile_points[1].plan_x_m).toBe(1950);
    expect(masterAlignment?.wt_segments[0].wall_thickness_mm).toBe(7.92);
    expect(masterAlignment?.landmarks[0].label).toBe("Karayolu Geçişi");
  });
});
