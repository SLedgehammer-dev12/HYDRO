/**
 * Pure classification and deterministic meandering centerline math
 * for 3D pipeline water crossings (DSİ canals, meandering creeks, and HDD rivers).
 */

export type WaterCrossingVisualKind =
  | "canal"
  | "dry_canal"
  | "meander_stream"
  | "meander_dry_stream"
  | "river_hdd";

export interface CrossingFeatureInput {
  kind?: string | null;
  feature_type?: string | null;
  label?: string | null;
  name?: string | null;
  protection_type?: string | null;
  typical_ref?: string | null;
  span_m?: number | null;
  kp_start_m?: number | null;
  kp_end_m?: number | null;
}

export interface MeanderParams {
  sign: 1 | -1;
  skew: number;
  amp: number;
  freq: number;
  widthPhase: number;
  baseWidth: number;
}

export interface MeanderSample {
  x: number;
  z: number;
  dxDz: number;
  nx: number;
  nz: number;
  d2xDz2: number;
  halfW: number;
}

function getKind(feat: CrossingFeatureInput | null | undefined): string {
  const raw = String(feat?.feature_type || feat?.kind || "").trim().toLowerCase();
  return raw === "river" ? "wet_stream" : raw;
}

function getSpanM(feat: CrossingFeatureInput | null | undefined): number {
  if (typeof feat?.span_m === "number" && Number.isFinite(feat.span_m)) {
    return Math.abs(feat.span_m);
  }
  const s = Number(feat?.kp_start_m);
  const e = Number(feat?.kp_end_m);
  if (Number.isFinite(s) && Number.isFinite(e)) {
    return Math.abs(e - s);
  }
  return 0;
}

/**
 * Determine which 3D visual archetype to render for a water/HDD crossing feature.
 * Roads, highways, railways, and utility crossings return null.
 */
export function classifyWaterCrossingVisual(
  feat: CrossingFeatureInput | null | undefined,
): WaterCrossingVisualKind | null {
  const ftype = getKind(feat);
  const name = String(feat?.name || feat?.label || "").toLocaleLowerCase("tr-TR");
  const prot = String(feat?.protection_type || feat?.typical_ref || "")
    .toUpperCase()
    .trim();
  const spanM = getSpanM(feat);

  if (ftype === "hdd" || prot === "HDD") {
    return "river_hdd";
  }
  if (ftype === "wet_stream") {
    if (/\b(?:ds[iı]|sulama|kanal\w*|canal)\b/i.test(name)) {
      return "canal";
    }
    // Never override explicit CCW/LCW concrete protection with HDD
    if (prot === "CCW" || prot === "LCW") {
      return "meander_stream";
    }
    if (/\b(?:nehir|nehr\w*|ırmak|irmak|river|büyük\s+çay|hdd)\b/i.test(name) || spanM >= 40.0) {
      return "river_hdd";
    }
    return "meander_stream";
  }
  if (ftype === "dry_stream") {
    if (/\b(?:ds[iı]|sulama|kanal\w*|canal|drenaj)\b/i.test(name)) {
      return "dry_canal";
    }
    return "meander_dry_stream";
  }
  return null;
}

/**
 * Resolve crossing protection code (`CCW`, `LCW`, `CS`, `HDD`, `CASING`) from feature metadata or defaults.
 */
export function resolveCrossingProtection(
  feat: CrossingFeatureInput | null | undefined,
  visualKind: WaterCrossingVisualKind | null = null,
): string {
  const explicit = String(feat?.protection_type || "").toUpperCase().trim();
  if (explicit) return explicit;
  const typ = String(feat?.typical_ref || "").toUpperCase().trim();
  if (/^(CCW|LCW|CS|HDD|CASING)$/.test(typ)) return typ;
  const label = String(feat?.label || feat?.name || "").toUpperCase();
  const inlineMatch = label.match(/\b(CCW|LCW|CS|HDD|CASING)\b/);
  if (inlineMatch) return inlineMatch[1];

  const ftype = getKind(feat);
  if (visualKind === "canal" || visualKind === "meander_stream") return "CCW";
  if (visualKind === "meander_dry_stream") return "LCW";
  if (visualKind === "river_hdd" || ftype === "hdd") return "HDD";
  if (ftype === "railway") return "CASING";
  if (ftype === "highway") return "CS";
  return "";
}

function seededUnit(seed: number): number {
  const s = Math.sin(seed) * 43758.5453123;
  return s - Math.floor(s);
}

/**
 * Compute deterministic S-bend meandering parameters from crossing distance/KP so
 * the channel path never jitters across camera/mode updates.
 */
export function createMeanderParams(
  kpStartM: number,
  baseWidth: number,
  outerExtent: number,
): MeanderParams {
  const kp = Number.isFinite(kpStartM) ? kpStartM : 0;
  const r1 = seededUnit(kp * 0.0137 + 1.7);
  const r2 = seededUnit(kp * 0.0293 + 5.1);
  const r3 = seededUnit(kp * 0.0471 + 9.4);

  const sign: 1 | -1 = r1 >= 0.5 ? 1 : -1;
  const skew = sign * (0.22 + r2 * 0.16);
  const amp = Math.min(baseWidth * 0.45 + 1.5, outerExtent * 0.22) * (0.82 + r3 * 0.36);
  const freq = Math.PI / Math.max(outerExtent * 0.62, 6.0);
  const widthPhase = r2 * Math.PI * 2;

  return { sign, skew, amp, freq, widthPhase, baseWidth };
}

/**
 * Sample the meandering channel centerline, local unit normal, curvature sign,
 * and modulated half-width at lateral coordinate `z`.
 * Guarantees `x === 0` at `z === 0` so the crossing meets the pipe KP accurately.
 */
export function sampleMeanderPoint(z: number, params: MeanderParams): MeanderSample {
  const { skew, amp, freq, widthPhase, baseWidth } = params;
  const x = amp * Math.sin(z * freq) + skew * z;
  const dxDz = amp * freq * Math.cos(z * freq) + skew;
  const len = Math.hypot(dxDz, 1) || 1;
  const nx = 1 / len;
  const nz = -dxDz / len;
  const d2xDz2 = -amp * freq * freq * Math.sin(z * freq);
  const halfW = baseWidth * 0.5 * (1 + 0.13 * Math.cos(z * freq * 1.25 + widthPhase));

  return { x, z, dxDz, nx, nz, d2xDz2, halfW };
}
