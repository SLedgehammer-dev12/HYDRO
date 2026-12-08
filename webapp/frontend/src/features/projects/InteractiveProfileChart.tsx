import { useMemo, useRef, useState } from "react";
import { Lock, Unlock } from "lucide-react";
import { formatKp } from "../../lib/kp";
import type {
  HydraulicPlanResult,
  HydraulicProfileData,
} from "../../lib/types";

interface InteractiveProfileChartProps {
  profile: HydraulicProfileData;
  plan: HydraulicPlanResult;
  selectedSectionNo?: number | null;
  onSelectSection?: (sectionNo: number | null) => void;
  editableSplits?: boolean;
  onCommitSplits?: (nextSplits: number[]) => void;
  onToggleLock?: (kp: number) => void;
  onRemoveSplit?: (kp: number) => void;
  onAddSplitAtKp?: (kp: number) => void;
}

const BAND_FILLS = [
  "rgba(59, 130, 246, 0.12)",
  "rgba(16, 185, 129, 0.12)",
  "rgba(245, 158, 11, 0.12)",
  "rgba(99, 102, 241, 0.12)",
  "rgba(236, 72, 153, 0.12)",
  "rgba(20, 184, 166, 0.12)",
];

export function InteractiveProfileChart({
  profile,
  plan,
  selectedSectionNo = null,
  onSelectSection,
  editableSplits = false,
  onCommitSplits,
  onToggleLock,
  onRemoveSplit,
  onAddSplitAtKp,
}: InteractiveProfileChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [dragKp, setDragKp] = useState<number | null>(null);
  const [addMode, setAddMode] = useState(false);

  const width = 960;
  const padL = 62;
  const padR = 26;
  const plotW = width - padL - padR;

  const topY = 24;
  const topH = 185;
  const botY = 245;
  const botH = 175;
  const totalH = 448;

  const points = useMemo(
    () => [...profile.points].sort((a, b) => a.kp_m - b.kp_m),
    [profile.points],
  );

  const minKp = points[0]?.kp_m ?? 0;
  const maxKp = points[points.length - 1]?.kp_m ?? 1000;
  const spanKp = Math.max(maxKp - minKp, 1);

  const elevs = points.map((p) => p.pipe_elev_m ?? p.ground_elev_m);
  const minZ = (elevs.length ? Math.min(...elevs) : 0) - 10;
  const maxZ = (elevs.length ? Math.max(...elevs) : 100) + 15;
  const spanZ = Math.max(maxZ - minZ, 1);

  const xOf = (kp: number) => padL + ((kp - minKp) / spanKp) * plotW;
  const yElev = (z: number) => topY + topH - ((z - minZ) / spanZ) * topH;

  // Build per-section continuous hydrostatic pressure curves
  const pressureData = useMemo(() => {
    const curves: Array<{
      sectionNo: number;
      feasible: boolean;
      pMin: number;
      pAllow: number;
      p100: number;
      pts: Array<{ kp: number; p: number }>;
    }> = [];
    let pLo = Number.POSITIVE_INFINITY;
    let pHi = 0;

    for (const sec of plan.sections) {
      const interior = points
        .filter((p) => p.kp_m > sec.start_kp_m + 0.5 && p.kp_m < sec.end_kp_m - 0.5)
        .map((p) => ({ kp: p.kp_m, z: p.pipe_elev_m ?? p.ground_elev_m }));
      const sample = [
        { kp: sec.start_kp_m, z: sec.start_elevation_m },
        ...interior,
        { kp: sec.end_kp_m, z: sec.end_elevation_m },
      ].sort((a, b) => a.kp - b.kp);
      const pts = sample.map((pt) => {
        const p = sec.p_min_bar + (sec.max_elevation_m - pt.z) * 0.0980665;
        pLo = Math.min(pLo, p, sec.p_min_bar);
        pHi = Math.max(pHi, p, sec.allowable_p_max_bar, sec.limiting_p_100_smys_bar);
        return { kp: pt.kp, p };
      });
      curves.push({
        sectionNo: sec.section_no,
        feasible: sec.feasible,
        pMin: sec.p_min_bar,
        pAllow: sec.allowable_p_max_bar,
        p100: sec.limiting_p_100_smys_bar,
        pts,
      });
    }
    if (!Number.isFinite(pLo)) pLo = 0;
    if (pHi <= pLo) pHi = pLo + 100;
    return { curves, pLo: Math.max(0, pLo - 10), pHi: pHi + 10 };
  }, [plan.sections, points]);

  const spanP = Math.max(pressureData.pHi - pressureData.pLo, 1);
  const yPress = (p: number) => botY + botH - ((p - pressureData.pLo) / spanP) * botH;

  const elevPolyline = points
    .map((p) => `${xOf(p.kp_m).toFixed(1)},${yElev(p.pipe_elev_m ?? p.ground_elev_m).toFixed(1)}`)
    .join(" ");

  const interiorSplits = plan.split_kps.slice(1, -1);

  function clientXToKp(clientX: number): number {
    const svg = svgRef.current;
    if (!svg) return minKp;
    const rect = svg.getBoundingClientRect();
    const relX = ((clientX - rect.left) / rect.width) * width;
    const frac = Math.max(0, Math.min(1, (relX - padL) / plotW));
    return Math.round(minKp + frac * spanKp);
  }

  function handlePointerMove(e: React.PointerEvent<SVGSVGElement>) {
    if (dragIdx === null) return;
    const lo = (plan.split_kps[dragIdx] ?? minKp) + 50;
    const hi = (plan.split_kps[dragIdx + 2] ?? maxKp) - 50;
    const kp = Math.max(lo, Math.min(hi, clientXToKp(e.clientX)));
    setDragKp(kp);
  }

  function handlePointerUp() {
    if (dragIdx !== null && dragKp !== null && onCommitSplits) {
      const next = [...interiorSplits];
      next[dragIdx] = dragKp;
      onCommitSplits(next);
    }
    setDragIdx(null);
    setDragKp(null);
  }

  return (
    <div className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 text-[var(--text)]">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="font-semibold text-[var(--text)]">
          2D Boyuna Kot Profili & Sürekli Hidrostatik Basınç Zarfı (KP – Kot [m] / Basınç [bar])
        </div>
        {editableSplits && onAddSplitAtKp && (
          <button
            type="button"
            onClick={() => setAddMode((v) => !v)}
            className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
              addMode
                ? "bg-sky-600 text-white"
                : "border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text)] hover:bg-[var(--surface-3)]"
            }`}
          >
            {addMode ? "Grafiğe Tıklayarak Sınır Ekle (Aktif)" : "+ Grafikten Sınır Ekle"}
          </button>
        )}
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${totalH}`}
        className={`w-full select-none ${addMode ? "cursor-crosshair" : ""}`}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onClick={(e) => {
          if (addMode && onAddSplitAtKp) {
            const kp = clientXToKp(e.clientX);
            if (kp > minKp + 50 && kp < maxKp - 50) {
              onAddSplitAtKp(kp);
              setAddMode(false);
            }
          }
        }}
      >
        {/* Top Plot Background */}
        <rect x={padL} y={topY} width={plotW} height={topH} fill="#f8fafc" stroke="#cbd5e1" />
        {/* Bottom Plot Background */}
        <rect x={padL} y={botY} width={plotW} height={botH} fill="#f8fafc" stroke="#cbd5e1" />

        {/* Section Color Bands */}
        {plan.sections.map((sec, idx) => {
          const x0 = xOf(sec.start_kp_m);
          const x1 = xOf(sec.end_kp_m);
          const selected = selectedSectionNo === sec.section_no;
          const fill = !sec.feasible
            ? "rgba(220, 38, 38, 0.14)"
            : BAND_FILLS[idx % BAND_FILLS.length];
          return (
            <g
              key={sec.section_no}
              className="cursor-pointer"
              onClick={(e) => {
                if (addMode) return;
                e.stopPropagation();
                onSelectSection?.(selected ? null : sec.section_no);
              }}
            >
              <rect
                x={x0}
                y={topY}
                width={Math.max(x1 - x0, 1)}
                height={topH}
                fill={fill}
                stroke={selected ? "#0284c7" : "none"}
                strokeWidth={selected ? 2 : 0}
              />
              <rect
                x={x0}
                y={botY}
                width={Math.max(x1 - x0, 1)}
                height={botH}
                fill={selected ? "rgba(2, 132, 199, 0.08)" : "transparent"}
              />
              <text
                x={(x0 + x1) / 2}
                y={topY + 13}
                textAnchor="middle"
                fontSize={10}
                fontWeight={600}
                fill={sec.feasible ? "#0f2942" : "#b91c1c"}
              >
                {sec.section_name || `B${sec.section_no}`}
              </text>
            </g>
          );
        })}

        {/* Forbidden Crossing Intervals */}
        {plan.forbidden_intervals.map(([lo, hi], idx) => (
          <rect
            key={idx}
            x={xOf(Math.max(minKp, lo))}
            y={topY}
            width={Math.max(xOf(Math.min(maxKp, hi)) - xOf(Math.max(minKp, lo)), 2)}
            height={topH}
            fill="rgba(239, 68, 68, 0.25)"
          />
        ))}

        {/* Elevation Grid & Polyline */}
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const z = minZ + f * spanZ;
          const y = yElev(z);
          return (
            <g key={`ez-${f}`}>
              <line x1={padL} x2={padL + plotW} y1={y} y2={y} stroke="#e2e8f0" strokeWidth={0.7} />
              <text x={padL - 6} y={y + 3} textAnchor="end" fontSize={9.5} fill="#64748b">
                {z.toFixed(0)}m
              </text>
            </g>
          );
        })}
        {elevPolyline && (
          <polyline fill="none" stroke="#0f2942" strokeWidth={2} points={elevPolyline} />
        )}

        {/* Pressure Grid & Envelopes */}
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const p = pressureData.pLo + f * spanP;
          const y = yPress(p);
          return (
            <g key={`ep-${f}`}>
              <line x1={padL} x2={padL + plotW} y1={y} y2={y} stroke="#e2e8f0" strokeWidth={0.7} />
              <text x={padL - 6} y={y + 3} textAnchor="end" fontSize={9.5} fill="#64748b">
                {p.toFixed(0)}b
              </text>
            </g>
          );
        })}

        {pressureData.curves.map((curve) => {
          const x0 = xOf(curve.pts[0]?.kp ?? minKp);
          const x1 = xOf(curve.pts[curve.pts.length - 1]?.kp ?? maxKp);
          const ptsStr = curve.pts
            .map((pt) => `${xOf(pt.kp).toFixed(1)},${yPress(pt.p).toFixed(1)}`)
            .join(" ");
          return (
            <g key={`pc-${curve.sectionNo}`}>
              <line
                x1={x0}
                x2={x1}
                y1={yPress(curve.pAllow)}
                y2={yPress(curve.pAllow)}
                stroke="#d97706"
                strokeDasharray="4 3"
                strokeWidth={1.1}
              />
              <line
                x1={x0}
                x2={x1}
                y1={yPress(curve.p100)}
                y2={yPress(curve.p100)}
                stroke="#dc2626"
                strokeDasharray="2 2"
                strokeWidth={1}
              />
              <polyline
                fill="none"
                stroke={curve.feasible ? "#0d9488" : "#dc2626"}
                strokeWidth={2}
                points={ptsStr}
              />
            </g>
          );
        })}

        {/* Interior Split Handles */}
        {interiorSplits.map((kp, idx) => {
          const activeKp = dragIdx === idx && dragKp !== null ? dragKp : kp;
          const x = xOf(activeKp);
          const locked = plan.locked_split_kps.some((lk) => Math.abs(lk - kp) <= 1.5);
          return (
            <g key={`sp-${idx}`}>
              <line
                x1={x}
                x2={x}
                y1={topY}
                y2={botY + botH}
                stroke={locked ? "#d97706" : "#0284c7"}
                strokeWidth={editableSplits ? 2 : 1.2}
                strokeDasharray={locked ? undefined : "4 2"}
              />
              {editableSplits && (
                <circle
                  cx={x}
                  cy={topY + topH + 14}
                  r={6}
                  fill={locked ? "#d97706" : "#0284c7"}
                  className="cursor-ew-resize"
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    setDragIdx(idx);
                    setDragKp(kp);
                  }}
                />
              )}
            </g>
          );
        })}

        {/* KP X-Axis Ticks */}
        {[0, 0.2, 0.4, 0.6, 0.8, 1].map((f) => {
          const kp = minKp + f * spanKp;
          const x = xOf(kp);
          return (
            <text
              key={`kp-${f}`}
              x={x}
              y={botY + botH + 18}
              textAnchor="middle"
              fontSize={9.5}
              fill="#475569"
            >
              {formatKp(kp)}
            </text>
          );
        })}
      </svg>

      {/* Split Chips Bar for Editable Mode */}
      {editableSplits && interiorSplits.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-[11px] font-medium text-slate-500">Bölüm Sınırları:</span>
          {interiorSplits.map((kp, idx) => {
            const locked = plan.locked_split_kps.some((lk) => Math.abs(lk - kp) <= 1.5);
            return (
              <div
                key={`chip-${idx}`}
                className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 text-[11px] font-mono text-[var(--text)]"
              >
                <span>KP {formatKp(kp)}</span>
                {onCommitSplits && (
                  <>
                    <button
                      type="button"
                      className="px-1 text-slate-500 hover:text-sky-600"
                      onClick={() => {
                        const next = [...interiorSplits];
                        next[idx] = Math.max(minKp + 50, kp - 100);
                        onCommitSplits(next);
                      }}
                    >
                      -100
                    </button>
                    <button
                      type="button"
                      className="px-1 text-slate-500 hover:text-sky-600"
                      onClick={() => {
                        const next = [...interiorSplits];
                        next[idx] = Math.min(maxKp - 50, kp + 100);
                        onCommitSplits(next);
                      }}
                    >
                      +100
                    </button>
                  </>
                )}
                {onToggleLock && (
                  <button
                    type="button"
                    title={locked ? "Kilidi Aç" : "Sınırı Kilitle"}
                    onClick={() => onToggleLock(kp)}
                    className={locked ? "text-amber-600" : "text-slate-400 hover:text-slate-700"}
                  >
                    {locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}
                  </button>
                )}
                {onRemoveSplit && (
                  <button
                    type="button"
                    title="Sınırı Sil"
                    onClick={() => onRemoveSplit(kp)}
                    className="ml-0.5 text-rose-500 hover:text-rose-700"
                  >
                    ×
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
