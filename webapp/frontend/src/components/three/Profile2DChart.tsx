import { useMemo, useRef, useState } from "react";
import { formatKp } from "../../lib/kp";
import type { SceneData } from "../../lib/scene";
import type { InspectedSegmentInfo } from "./PipeNetwork";
import {
  colorForSegment,
  formatPressure,
  formatUtilization,
  numberFormat0,
  numberFormat1,
  type ColorMode,
  type ScaleMode,
  type SceneLayout,
} from "./sceneModel";

interface Profile2DChartProps {
  scene: SceneData;
  layout: SceneLayout;
  colorMode: ColorMode;
  scaleMode: ScaleMode;
  walkerDistanceM: number;
  activeSectionFilter: string;
  selectedId: string | null;
  showLandmarks: boolean;
  onSelectSegment: (segmentId: string, sessionId?: string) => void;
  onHoverInspect?: (info: InspectedSegmentInfo | null) => void;
  className?: string;
}

export function Profile2DChart({
  scene,
  layout,
  colorMode,
  scaleMode,
  walkerDistanceM,
  activeSectionFilter,
  selectedId,
  showLandmarks,
  onSelectSegment,
  onHoverInspect,
  className = "",
}: Profile2DChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [hoverDist, setHoverDist] = useState<number | null>(null);

  const width = 760;
  const height = 340;
  const padL = 56;
  const padR = 20;
  const padT = 22;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const startKpM = scene.start_kp_m ?? 0;
  const totalLen = Math.max(10, layout.totalLengthM);

  const { minZ, maxZ } = useMemo(() => {
    const rawMin = layout.minElevationM;
    const rawMax = layout.maxElevationM;
    const span = Math.max(1, rawMax - rawMin);
    const pad = Math.max(4, span * 0.1);
    return { minZ: rawMin - pad, maxZ: rawMax + pad };
  }, [layout.minElevationM, layout.maxElevationM]);

  const spanZ = Math.max(1, maxZ - minZ);
  const xOf = (d: number) => padL + (Math.max(0, Math.min(totalLen, d)) / totalLen) * plotW;
  const yOf = (z: number) => padT + plotH - ((z - minZ) / spanZ) * plotH;

  const samples = useMemo(() => {
    if (layout.profile.length >= 2) {
      return layout.profile.map((p) => ({ d: p.distance, z: p.elevation }));
    }
    const pts: Array<{ d: number; z: number }> = [];
    for (const ls of layout.segments) {
      pts.push({ d: ls.distanceStart, z: ls.segment.start_elevation_m });
      pts.push({ d: ls.distanceEnd, z: ls.segment.end_elevation_m });
    }
    return pts;
  }, [layout.profile, layout.segments]);

  const fullPathD = useMemo(() => {
    if (samples.length < 2) return "";
    return samples
      .map((p, idx) => `${idx === 0 ? "M" : "L"} ${xOf(p.d).toFixed(1)} ${yOf(p.z).toFixed(1)}`)
      .join(" ");
  }, [samples, totalLen, minZ, spanZ]);

  const areaPathD = useMemo(() => {
    if (samples.length < 2) return "";
    const first = samples[0];
    const last = samples[samples.length - 1];
    const baseY = (padT + plotH).toFixed(1);
    return `${fullPathD} L ${xOf(last.d).toFixed(1)} ${baseY} L ${xOf(first.d).toFixed(1)} ${baseY} Z`;
  }, [fullPathD, samples, totalLen]);

  const yTicks = useMemo(() => {
    const count = 5;
    return Array.from({ length: count }, (_, i) => minZ + (spanZ * i) / (count - 1));
  }, [minZ, spanZ]);

  const xTicks = useMemo(() => {
    const count = 5;
    return Array.from({ length: count }, (_, i) => (totalLen * i) / (count - 1));
  }, [totalLen]);

  const sectionBlocks = useMemo(() => {
    const seen = new Map<
      string,
      {
        key: string;
        label: string;
        startM: number;
        endM: number;
        color: string;
        segmentId: string;
        sessionId?: string;
        firstSegIdx: number;
      }
    >();
    for (const ls of layout.segments) {
      const seg = ls.segment;
      const key = layout.sectionKeyForSegment(seg);
      const color = colorForSegment(
        seg,
        colorMode,
        layout.ranges,
        ls.index,
      ).getStyle();
      const existing = seen.get(key);
      if (!existing) {
        seen.set(key, {
          key,
          label: seg.section_no || seg.label,
          startM: ls.distanceStart,
          endM: ls.distanceEnd,
          color,
          segmentId: seg.id,
          sessionId: seg.session_id ?? undefined,
          firstSegIdx: ls.index,
        });
      } else {
        existing.startM = Math.min(existing.startM, ls.distanceStart);
        existing.endM = Math.max(existing.endM, ls.distanceEnd);
      }
    }
    return Array.from(seen.values());
  }, [layout, colorMode]);

  const hoverInfo = useMemo(() => {
    if (hoverDist === null || layout.segments.length === 0) return null;
    const ls = layout.segmentAt(hoverDist);
    const elev = layout.elevationAt(hoverDist);
    const color = colorForSegment(
      ls.segment,
      colorMode,
      layout.ranges,
      ls.index,
    ).getStyle();
    return { dist: hoverDist, elev, segment: ls.segment, color };
  }, [hoverDist, layout, colorMode]);

  function handlePointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0) return;
    const svgX = ((e.clientX - rect.left) / rect.width) * width;
    const ratio = Math.max(0, Math.min(1, (svgX - padL) / plotW));
    const dist = ratio * totalLen;
    setHoverDist(dist);
    if (onHoverInspect && layout.segments.length > 0) {
      const ls = layout.segmentAt(dist);
      const color = colorForSegment(
        ls.segment,
        colorMode,
        layout.ranges,
        ls.index,
      ).getStyle();
      onHoverInspect({ segment: ls.segment, color });
    }
  }

  function handlePointerLeave() {
    setHoverDist(null);
    if (onHoverInspect) onHoverInspect(null);
  }

  return (
    <div
      className={`flex flex-col justify-between bg-[var(--surface-2)] p-2.5 sm:p-3 ${className}`}
      aria-label="2D Boy Kesit (Kot) Profili"
    >
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
          <span className="text-xs font-bold text-[var(--text)]">
            2D Kot &amp; Kesit Profili
          </span>
          <span className="rounded bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[10.5px] text-[var(--text-muted)]">
            {formatKp(startKpM)} → {formatKp(startKpM + totalLen)}
          </span>
        </div>
        {hoverInfo ? (
          <div className="numeric flex flex-wrap items-center gap-2 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[11px] text-[var(--text)]">
            <span className="font-mono font-semibold text-[var(--primary)]">
              KP {formatKp(startKpM + hoverInfo.dist)}
            </span>
            <span>Kot {numberFormat1.format(hoverInfo.elev)} m</span>
            <span className="truncate max-w-[140px] text-[var(--text-muted)]">
              {hoverInfo.segment.section_no || hoverInfo.segment.label}
            </span>
            {typeof hoverInfo.segment.pressure_bar === "number" ? (
              <span>{formatPressure(hoverInfo.segment.pressure_bar)}</span>
            ) : null}
            {typeof hoverInfo.segment.utilization === "number" ? (
              <span>%SMYS {formatUtilization(hoverInfo.segment.utilization)}</span>
            ) : null}
          </div>
        ) : (
          <span className="text-[11px] text-[var(--text-faint)]">
            Kot: {numberFormat0.format(layout.minElevationM)} – {numberFormat0.format(layout.maxElevationM)} m
          </span>
        )}
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="h-full w-full flex-1 select-none"
        role="img"
        aria-label="2D boru hattı boy kesit kot profili grafiği"
        onPointerMove={handlePointerMove}
        onPointerLeave={handlePointerLeave}
      >
        <defs>
          <linearGradient id="profile2d-area-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgb(56, 189, 248)" stopOpacity="0.24" />
            <stop offset="100%" stopColor="rgb(56, 189, 248)" stopOpacity="0.03" />
          </linearGradient>
        </defs>

        {/* Horizontal elevation grid */}
        {yTicks.map((z, i) => {
          const y = yOf(z);
          return (
            <g key={`y-${i}`}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="currentColor"
                strokeOpacity={0.12}
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 3.5}
                textAnchor="end"
                className="fill-[var(--text-muted)] font-mono text-[10px]"
              >
                {numberFormat0.format(z)} m
              </text>
            </g>
          );
        })}

        {/* Vertical KP ticks */}
        {xTicks.map((d, i) => {
          const x = xOf(d);
          return (
            <g key={`x-${i}`}>
              <line
                x1={x}
                y1={padT}
                x2={x}
                y2={padT + plotH}
                stroke="currentColor"
                strokeOpacity={0.1}
                strokeDasharray="3 3"
              />
              <text
                x={x}
                y={height - 10}
                textAnchor={i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle"}
                className="fill-[var(--text-muted)] font-mono text-[10px]"
              >
                {formatKp(startKpM + d)}
              </text>
            </g>
          );
        })}

        {/* Section background bands */}
        {sectionBlocks.map((blk) => {
          const x1 = xOf(blk.startM);
          const x2 = xOf(blk.endM);
          const w = Math.max(2, x2 - x1);
          const dimmed = activeSectionFilter !== "all" && activeSectionFilter !== blk.key;
          return (
            <g
              key={`band-${blk.key}`}
              className="cursor-pointer"
              onClick={() => onSelectSegment(blk.segmentId, blk.sessionId)}
            >
              <rect
                x={x1}
                y={padT}
                width={w}
                height={plotH}
                fill={blk.color}
                fillOpacity={dimmed ? 0.04 : 0.14}
              />
              {w >= 34 ? (
                <text
                  x={x1 + w / 2}
                  y={padT + 12}
                  textAnchor="middle"
                  className="fill-[var(--text)] font-sans text-[10px] font-semibold"
                  opacity={dimmed ? 0.35 : 0.9}
                >
                  {blk.label}
                </text>
              ) : null}
            </g>
          );
        })}

        {/* Area fill under profile */}
        {areaPathD ? <path d={areaPathD} fill="url(#profile2d-area-grad)" /> : null}

        {/* Base terrain/pipe curve */}
        {fullPathD ? (
          <path
            d={fullPathD}
            fill="none"
            stroke="rgba(148, 163, 184, 0.45)"
            strokeWidth={1.5}
          />
        ) : null}

        {/* Per-segment colored elevation overlays */}
        {layout.segments.map((ls) => {
          const seg = ls.segment;
          const key = layout.sectionKeyForSegment(seg);
          const dimmed = activeSectionFilter !== "all" && activeSectionFilter !== key;
          const isSelected = selectedId === seg.id;
          const color = colorForSegment(
            seg,
            colorMode,
            layout.ranges,
            ls.index,
          ).getStyle();

          const segPts = samples.filter(
            (p) => p.d >= ls.distanceStart - 0.5 && p.d <= ls.distanceEnd + 0.5,
          );
          const pts =
            segPts.length >= 2
              ? segPts
              : [
                  { d: ls.distanceStart, z: seg.start_elevation_m },
                  { d: ls.distanceEnd, z: seg.end_elevation_m },
                ];
          const dStr = pts
            .map((p, idx) => `${idx === 0 ? "M" : "L"} ${xOf(p.d).toFixed(1)} ${yOf(p.z).toFixed(1)}`)
            .join(" ");

          return (
            <path
              key={seg.id}
              d={dStr}
              fill="none"
              stroke={color}
              strokeWidth={isSelected ? 4.5 : 3}
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity={dimmed ? 0.22 : 1}
              className="cursor-pointer"
              onClick={() => onSelectSegment(seg.id, seg.session_id ?? undefined)}
            />
          );
        })}

        {/* Section boundary dividers */}
        {layout.sectionBoundaries.map((b, i) => {
          const x = xOf(b.distanceM);
          return (
            <line
              key={`bnd-${i}`}
              x1={x}
              y1={padT}
              x2={x}
              y2={padT + plotH}
              stroke="rgba(226, 232, 240, 0.55)"
              strokeWidth={1}
              strokeDasharray="4 3"
            />
          );
        })}

        {/* Landmarks */}
        {showLandmarks &&
          (scene.landmarks ?? []).map((lm, i) => {
            const x = xOf(lm.distance_m);
            const z = Number.isFinite(lm.elevation_m)
              ? lm.elevation_m
              : layout.elevationAt(lm.distance_m);
            const y = yOf(z);
            return (
              <g key={`lm-${lm.id || i}`}>
                <title>{`${lm.label || lm.kind} (${formatKp(startKpM + lm.distance_m)})`}</title>
                <circle
                  cx={x}
                  cy={y}
                  r={3.5}
                  fill="#f59e0b"
                  stroke="#0f172a"
                  strokeWidth={1}
                />
              </g>
            );
          })}

        {/* 1:1 KP walker cursor */}
        {scaleMode === "true_1_1" ? (
          <line
            x1={xOf(walkerDistanceM)}
            y1={padT}
            x2={xOf(walkerDistanceM)}
            y2={padT + plotH}
            stroke="#38bdf8"
            strokeWidth={2}
          />
        ) : null}

        {/* Hover crosshair */}
        {hoverInfo ? (
          <g pointerEvents="none">
            <line
              x1={xOf(hoverInfo.dist)}
              y1={padT}
              x2={xOf(hoverInfo.dist)}
              y2={padT + plotH}
              stroke="rgba(56, 189, 248, 0.75)"
              strokeWidth={1.2}
              strokeDasharray="3 2"
            />
            <circle
              cx={xOf(hoverInfo.dist)}
              cy={yOf(hoverInfo.elev)}
              r={4.5}
              fill={hoverInfo.color}
              stroke="#ffffff"
              strokeWidth={1.5}
            />
          </g>
        ) : null}

        {/* Plot border */}
        <rect
          x={padL}
          y={padT}
          width={plotW}
          height={plotH}
          fill="none"
          stroke="currentColor"
          strokeOpacity={0.22}
        />
      </svg>
    </div>
  );
}
