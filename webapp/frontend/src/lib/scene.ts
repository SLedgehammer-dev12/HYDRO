import { parseKpMeters } from "./kp";
import type {
  DraftSectionItem,
  MasterAlignmentPayload,
  PlanProfileScanResponse,
} from "./types";

export type ScenePoint = [number, number];
export type ScenePlanPoint = [number, number, number];

export type SceneStatus = "pending" | "pass" | "fail" | "warning";

export interface SceneSegment {
  id: string;
  session_id?: string | null;
  section_id?: string | null;
  section_no?: string;
  label: string;
  /** Start/end distance along the pipeline in metres. */
  start_m: number;
  end_m: number;
  /** Start/end elevation in metres. */
  start_elevation_m: number;
  end_elevation_m: number;
  outside_diameter_mm: number;
  wall_thickness_mm: number;
  grade?: string | null;
  smys_mpa?: number | null;
  pressure_at_100_smys_bar?: number | null;
  pressure_bar?: number;
  utilization?: number;
  status?: SceneStatus;
}

export type SceneEquipmentType =
  | "valve"
  | "pump"
  | "test-head"
  | "pig-launcher"
  | "pig-receiver"
  | "gauge";

export interface SceneEquipment {
  id: string;
  type: SceneEquipmentType;
  label: string;
  distance_m: number;
  elevation_m: number;
  status?: SceneStatus;
}

export interface ScenePig {
  distance_m: number;
  elevation_m?: number;
  progress?: number;
  speed_m_per_s?: number;
}

export interface SceneLandmark {
  id: string;
  distance_m: number;
  elevation_m: number;
  kp?: string;
  kind: string;
  label: string;
  protection_type?: string | null;
  span_m?: number | null;
}

export interface SceneData {
  segments: SceneSegment[];
  equipment: SceneEquipment[];
  pig?: ScenePig | null;
  flow_speed_m_per_s?: number;
  pressure_min_bar?: number;
  pressure_max_bar?: number;
  start_kp_m?: number | null;
  is_survey_profile?: boolean;
  is_custom_equipment?: boolean;
  master_alignment_preview?: boolean;
  master_alignment_overlay?: boolean;
  /** Optional real survey points: [distance_m, elevation_m]. */
  profile_points?: ScenePoint[];
  /** Optional 3D horizontal alignment points: [distance_m, plan_x_m, plan_z_m]. */
  plan_points?: ScenePlanPoint[];
  landmarks?: SceneLandmark[];
  warnings?: string[];
}

/**
 * Plan-profil taraması sonrası (veritabanına kaydetmeden önce bile)
 * anında 3D sahne önizlemesi üretir.
 */
export function buildScanPreviewSceneData(
  scanResult: PlanProfileScanResponse,
  drafts: DraftSectionItem[],
  masterAlignment: MasterAlignmentPayload | null,
  pipeOverride?: {
    outside_diameter_mm?: number | null;
    wall_thickness_mm?: number | null;
    smys_mpa?: number | null;
    material_grade?: string | null;
    design_pressure_bar?: number | null;
  } | null,
): SceneData {
  const minKpM = parseKpMeters(scanResult.min_kp) ?? masterAlignment?.min_kp_m ?? 0;
  const maxKpM = parseKpMeters(scanResult.max_kp) ?? masterAlignment?.max_kp_m ?? minKpM + (scanResult.total_length_m || 1000);
  const totalLengthM = Math.max(10, scanResult.total_length_m || maxKpM - minKpM);

  const rawMasterPts = masterAlignment?.profile_points ?? [];
  const rawScanPts = scanResult.profile_points ?? [];
  const profilePoints: ScenePoint[] = [];
  const planPoints: ScenePlanPoint[] = [];

  if (rawMasterPts.length >= 2) {
    for (const pt of rawMasterPts) {
      const dist = (pt.kp_m ?? minKpM) - minKpM;
      if (!Number.isFinite(dist) || !Number.isFinite(pt.elevation_m)) continue;
      const d = Math.max(0, Math.min(totalLengthM, dist));
      profilePoints.push([d, pt.elevation_m]);
      if (typeof pt.plan_x_m === "number" && typeof pt.plan_z_m === "number") {
        planPoints.push([d, pt.plan_x_m, pt.plan_z_m]);
      }
    }
  } else if (rawScanPts.length >= 2) {
    for (const pt of rawScanPts) {
      const kpFromLabel = parseKpMeters(pt.kp);
      const dist =
        kpFromLabel !== null
          ? kpFromLabel - minKpM
          : Number.isFinite(pt.station_m)
            ? pt.station_m >= minKpM - 1 && minKpM > 0
              ? pt.station_m - minKpM
              : pt.station_m
            : 0;
      if (Number.isFinite(dist) && Number.isFinite(pt.elevation_m)) {
        const d = Math.max(0, Math.min(totalLengthM, dist));
        profilePoints.push([d, pt.elevation_m]);
        if (typeof pt.plan_x_m === "number" && typeof pt.plan_z_m === "number") {
          planPoints.push([d, pt.plan_x_m, pt.plan_z_m]);
        }
      }
    }
  }

  profilePoints.sort((a, b) => a[0] - b[0]);
  planPoints.sort((a, b) => a[0] - b[0]);

  const odMm =
    pipeOverride?.outside_diameter_mm ??
    scanResult.pipe_meta?.outside_diameter_mm ??
    masterAlignment?.pipe_meta?.outside_diameter_mm ??
    1016;
  const wtMm =
    pipeOverride?.wall_thickness_mm ??
    scanResult.pipe_meta?.wall_thickness_mm ??
    masterAlignment?.pipe_meta?.wall_thickness_mm ??
    12.7;
  const smysMpa =
    pipeOverride?.smys_mpa ??
    scanResult.pipe_meta?.smys_mpa ??
    masterAlignment?.pipe_meta?.smys_mpa ??
    448;
  const grade =
    pipeOverride?.material_grade ??
    scanResult.pipe_meta?.material_grade ??
    masterAlignment?.pipe_meta?.material_grade ??
    "X65";
  const pressureBar =
    pipeOverride?.design_pressure_bar ??
    scanResult.pipe_meta?.design_pressure_bar ??
    masterAlignment?.pipe_meta?.design_pressure_bar ??
    undefined;

  const firstEl = profilePoints[0]?.[1] ?? 0;
  const lastEl = profilePoints[profilePoints.length - 1]?.[1] ?? firstEl;
  const segments: SceneSegment[] = [];

  if (drafts.length > 0) {
    drafts.forEach((d, idx) => {
      const sKp = parseKpMeters(d.start_kp);
      const eKp = parseKpMeters(d.end_kp);
      const sM = sKp !== null ? Math.max(0, sKp - minKpM) : 0;
      const eM =
        eKp !== null
          ? Math.max(sM + 10, eKp - minKpM)
          : Math.max(sM + 10, sM + (d.length_m || 1000));
      const dOd = d.outside_diameter_mm ?? odMm;
      const dWt = d.wall_thickness_mm ?? wtMm;
      const dSmys = d.smys_mpa ?? smysMpa;
      const p100 = dOd > 0 ? (20 * dSmys * dWt) / dOd : null;
      const util =
        typeof pressureBar === "number" && p100 && p100 > 0 ? pressureBar / p100 : undefined;
      segments.push({
        id: `preview-sec-${idx + 1}`,
        section_id: `preview-${idx + 1}`,
        section_no: d.section_no || `BÖLÜM ${idx + 1}`,
        label: `${d.section_no || `BÖLÜM ${idx + 1}`} · ${d.start_kp}–${d.end_kp}`,
        start_m: sM,
        end_m: eM,
        start_elevation_m: d.start_elevation_m ?? firstEl,
        end_elevation_m: d.end_elevation_m ?? lastEl,
        outside_diameter_mm: dOd,
        wall_thickness_mm: dWt,
        grade: d.material_grade ?? grade,
        smys_mpa: dSmys,
        pressure_at_100_smys_bar: p100,
        pressure_bar: pressureBar,
        utilization: util,
        status: util !== undefined && util > 1 ? "fail" : d.continuity_ok ? "pass" : "warning",
      });
    });
  } else {
    segments.push({
      id: "preview-master-1",
      section_id: "master-alignment",
      section_no: "Ana Güzergâh Önizleme",
      label: `Ana Güzergâh · ${scanResult.min_kp}–${scanResult.max_kp}`,
      start_m: 0,
      end_m: totalLengthM,
      start_elevation_m: firstEl,
      end_elevation_m: lastEl,
      outside_diameter_mm: odMm,
      wall_thickness_mm: wtMm,
      grade,
      smys_mpa: smysMpa,
      pressure_bar: pressureBar,
      status: "pending",
    });
  }

  const rawLms: Array<{
    kp_m?: number;
    station_m?: number;
    kp?: string;
    kind?: string;
    label?: string;
    elevation_m?: number | null;
    protection_type?: string | null;
    span_m?: number | null;
  }> = masterAlignment?.landmarks ?? scanResult.landmarks ?? [];
  const landmarks: SceneLandmark[] = rawLms.map((lm, i) => {
    const dist =
      typeof lm.kp_m === "number"
        ? Math.max(0, Math.min(totalLengthM, lm.kp_m - minKpM))
        : typeof lm.station_m === "number"
          ? Math.max(0, Math.min(totalLengthM, lm.station_m))
          : Math.max(0, Math.min(totalLengthM, (parseKpMeters(lm.kp) ?? minKpM) - minKpM));
    return {
      id: `preview-lm-${i + 1}`,
      distance_m: dist,
      elevation_m: lm.elevation_m ?? firstEl,
      kp: lm.kp ?? undefined,
      kind: lm.kind || "crossing",
      label: lm.label || "Geçiş",
      protection_type: lm.protection_type ?? null,
      span_m: lm.span_m ?? null,
    };
  });

  return {
    segments,
    equipment: [],
    start_kp_m: minKpM,
    is_survey_profile: profilePoints.length >= 2,
    is_custom_equipment: false,
    master_alignment_preview: drafts.length === 0,
    profile_points: profilePoints.length >= 2 ? profilePoints : undefined,
    plan_points: planPoints.length >= 2 ? planPoints : undefined,
    landmarks,
    warnings: scanResult.warnings ?? [],
  };
}
