import { useEffect, useMemo, useState } from "react";
import { SceneHtml } from "./SceneHtml";
import * as THREE from "three";
import type { SceneSegment } from "../../lib/scene";
import {
  SECTION_COLORS,
  clamp,
  colorForSegment,
  formatDiameter,
  formatDistance,
  formatPressure,
  formatUtilization,
  numberFormat1,
  smysColorForPct,
  statusMeta,
  type ColorMode,
  type LayoutSegment,
  type SceneLayout,
  type SceneViewMode,
} from "./sceneModel";

export interface InspectedSegmentInfo {
  segment: SceneSegment;
  color: string;
}

interface PipeNetworkProps {
  layout: SceneLayout;
  mode?: SceneViewMode;
  translucentPipe?: boolean;
  clipPlanes: THREE.Plane[];
  colorMode: ColorMode;
  activeSectionFilter?: string;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onSelectSection?: (sessionId: string) => void;
  onHoverInspect?: (info: InspectedSegmentInfo | null) => void;
  showLabels: boolean;
  showProbes?: boolean;
}

interface PipeSegmentProps {
  item: LayoutSegment;
  index: number;
  totalSegments: number;
  mode: SceneViewMode;
  translucentPipe: boolean;
  isSectionLabelPivot: boolean;
  isSectionBoundaryStart: boolean;
  prevOd?: number;
  colorMode: ColorMode;
  sectionIndex: number;
  dimmed: boolean;
  layout: SceneLayout;
  clipPlanes: THREE.Plane[];
  selected: boolean;
  sectionHovered: boolean;
  onHoverChange: (hovered: boolean, segment: SceneSegment, hexColor: string) => void;
  showLabels: boolean;
  onSelect: (id: string | null) => void;
  onSelectSection?: (sessionId: string) => void;
}

function SegmentTooltip({
  segment,
  isOverview,
}: {
  segment: SceneSegment;
  isOverview: boolean;
}) {
  return (
    <div className="w-[216px] rounded-lg border border-[var(--border-strong)] bg-slate-950/95 px-2.5 py-2 text-slate-100 shadow-xl">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-[11px] font-bold text-white">
          {isOverview && segment.section_no ? segment.section_no : segment.label}
        </span>
        <span className="numeric shrink-0 text-[10px] text-slate-400">
          {formatDistance(segment.start_m)}–{formatDistance(segment.end_m)}
        </span>
      </div>
      <dl className="mt-1.5 grid grid-cols-2 gap-x-2 gap-y-1 text-[10.5px]">
        <dt className="text-slate-400">Basınç</dt>
        <dd className="numeric text-right text-slate-100">{formatPressure(segment.pressure_bar)}</dd>
        <dt className="text-slate-400">%SMYS</dt>
        <dd className="numeric text-right text-slate-100">
          {formatUtilization(segment.utilization)}
        </dd>
        <dt className="text-slate-400">Kot</dt>
        <dd className="numeric text-right text-slate-100">
          {numberFormat1.format(segment.start_elevation_m)} →{" "}
          {numberFormat1.format(segment.end_elevation_m)} m
        </dd>
        <dt className="col-span-2 mt-0.5 text-slate-400">{formatDiameter(segment)}</dt>
      </dl>
      {isOverview && segment.session_id ? (
        <p className="mt-1.5 border-t border-slate-800 pt-1 text-[10px] font-semibold text-sky-400">
          Kesit detayını açmak için tıklayın →
        </p>
      ) : null}
    </div>
  );
}

function estimateLocalSmysPct(
  segment: SceneSegment,
  distanceM: number,
  layout: SceneLayout,
): number {
  const elev = layout.elevationAt(distanceM);
  const midElev = 0.5 * (segment.start_elevation_m + segment.end_elevation_m);
  if (typeof segment.pressure_bar === "number" && Number.isFinite(segment.pressure_bar)) {
    const pLocal = Math.max(0, segment.pressure_bar + 0.0980665 * (midElev - elev));
    const od = segment.outside_diameter_mm;
    const wt = segment.wall_thickness_mm;
    const smys = segment.smys_mpa;
    if (
      typeof smys === "number" &&
      smys > 0 &&
      typeof wt === "number" &&
      wt > 0 &&
      typeof od === "number" &&
      od > 0
    ) {
      const hoopMpa = (0.1 * pLocal * od) / Math.max(2 * wt, 0.2);
      return (hoopMpa / smys) * 100;
    }
    if (typeof segment.pressure_at_100_smys_bar === "number" && segment.pressure_at_100_smys_bar > 0) {
      return (pLocal / segment.pressure_at_100_smys_bar) * 100;
    }
  }
  if (typeof segment.utilization === "number" && Number.isFinite(segment.utilization)) {
    return segment.utilization * 100;
  }
  return 50;
}

function PipeSegment({
  item,
  index,
  totalSegments,
  mode,
  translucentPipe,
  isSectionLabelPivot,
  isSectionBoundaryStart,
  prevOd,
  colorMode,
  sectionIndex,
  dimmed,
  layout,
  clipPlanes,
  selected,
  sectionHovered,
  onHoverChange,
  showLabels,
  onSelect,
  onSelectSection,
}: PipeSegmentProps) {
  const { segment, radius, innerRadius, distanceStart, distanceEnd } = item;
  const [hovered, setHovered] = useState(false);

  const visibleStart = Math.max(distanceStart, layout.windowStartM);
  const visibleEnd = Math.min(distanceEnd, layout.windowEndM);
  const visibleSpan = visibleEnd - visibleStart;

  const baseColor = useMemo(() => {
    if (colorMode === "wall_thickness") {
      const wtKey = Number((segment.wall_thickness_mm || 0).toFixed(2));
      const mapped = layout.wtColorMap.get(wtKey);
      if (mapped && layout.wtColorMap.size > 1) return new THREE.Color(mapped);
    }
    return colorForSegment(segment, colorMode, layout.ranges, sectionIndex);
  }, [segment, colorMode, layout.ranges, layout.wtColorMap, sectionIndex]);

  const hexColor = useMemo(() => `#${baseColor.getHexString()}`, [baseColor]);
  const innerColor = useMemo(() => baseColor.clone().multiplyScalar(0.55), [baseColor]);
  const meta = statusMeta(segment.status);
  const isHighlighted = selected || sectionHovered || hovered;
  const emissiveIntensity = selected ? 0.5 : sectionHovered || hovered ? 0.28 : 0.04;
  const isOverview = mode === "overview";
  const showStartFlange = isOverview
    ? isSectionBoundaryStart
    : index === 0 ||
      (typeof prevOd === "number" && Math.abs(prevOd - segment.outside_diameter_mm) > 0.1);
  const showSegmentLabel = isOverview
    ? showLabels && !hovered && !dimmed && isSectionLabelPivot
    : showLabels && !hovered && !dimmed && totalSegments <= 8;
  const overviewLabelText =
    segment.section_no || segment.label.split("·")[0]?.trim() || segment.label;

  const useVertexColors =
    colorMode === "utilization" &&
    (typeof segment.utilization === "number" || typeof segment.pressure_bar === "number");

  const { tubeGeo, innerGeo, startPos, startQuat, midPos } = useMemo(() => {
    if (visibleSpan <= 0.1) {
      return {
        tubeGeo: null,
        innerGeo: null,
        startPos: item.start.clone(),
        startQuat: item.ringQuaternion.clone(),
        midPos: item.mid.clone(),
      };
    }

    const segDistList: number[] = [visibleStart];
    for (const pt of layout.profile) {
      if (pt.distance > visibleStart + 0.5 && pt.distance < visibleEnd - 0.5) {
        segDistList.push(pt.distance);
      }
    }
    const minSub = Math.max(8, Math.ceil((visibleSpan / Math.max(layout.totalLengthM, 1)) * 120));
    if (segDistList.length < minSub) {
      for (let i = 1; i < minSub; i += 1) {
        segDistList.push(visibleStart + (i / minSub) * visibleSpan);
      }
    }
    segDistList.push(visibleEnd);
    segDistList.sort((a, b) => a - b);

    const uniqueDists: number[] = [];
    for (const d of segDistList) {
      if (!uniqueDists.length || d - uniqueDists[uniqueDists.length - 1] > 0.25) {
        uniqueDists.push(d);
      }
    }
    if (uniqueDists.length < 2) {
      uniqueDists.push(visibleEnd);
    }

    const pts = uniqueDists.map((d) => layout.sample(d, new THREE.Vector3()));
    const curvePath = new THREE.CurvePath<THREE.Vector3>();
    for (let i = 0; i < pts.length - 1; i += 1) {
      if (pts[i].distanceToSquared(pts[i + 1]) > 1e-8) {
        curvePath.add(new THREE.LineCurve3(pts[i], pts[i + 1]));
      }
    }
    if (curvePath.curves.length === 0) {
      return {
        tubeGeo: null,
        innerGeo: null,
        startPos: pts[0] ?? item.start.clone(),
        startQuat: item.ringQuaternion.clone(),
        midPos: pts[Math.floor(pts.length / 2)] ?? item.mid.clone(),
      };
    }

    const tubularSegments = clamp(pts.length * 2, 16, 260);
    const radialSegments = 14;
    const outer = new THREE.TubeGeometry(curvePath, tubularSegments, radius, radialSegments, false);
    const inner = new THREE.TubeGeometry(
      curvePath,
      Math.max(12, Math.floor(tubularSegments / 2)),
      innerRadius,
      10,
      false,
    );

    if (useVertexColors) {
      const posAttr = outer.attributes.position;
      const colors = new Float32Array(posAttr.count * 3);
      const vertsPerRing = radialSegments + 1;
      for (let ring = 0; ring <= tubularSegments; ring += 1) {
        const frac = ring / Math.max(1, tubularSegments);
        const dist = visibleStart + frac * visibleSpan;
        const pct = estimateLocalSmysPct(segment, dist, layout);
        const c = smysColorForPct(pct);
        for (let v = 0; v < vertsPerRing; v += 1) {
          const idx3 = (ring * vertsPerRing + v) * 3;
          if (idx3 + 2 < colors.length) {
            colors[idx3] = c.r;
            colors[idx3 + 1] = c.g;
            colors[idx3 + 2] = c.b;
          }
        }
      }
      outer.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    }

    const dir = pts.length >= 2 ? pts[1].clone().sub(pts[0]).normalize() : item.direction;
    const ringQuat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir);
    const midDistance = visibleStart + visibleSpan * 0.5;
    const midPt = layout.sample(midDistance, new THREE.Vector3());

    return {
      tubeGeo: outer,
      innerGeo: inner,
      startPos: pts[0].clone(),
      startQuat: ringQuat,
      midPos: midPt,
    };
  }, [
    visibleSpan,
    visibleStart,
    visibleEnd,
    layout,
    radius,
    innerRadius,
    useVertexColors,
    segment,
    item.start,
    item.mid,
    item.ringQuaternion,
    item.direction,
  ]);

  useEffect(() => {
    return () => {
      tubeGeo?.dispose();
      innerGeo?.dispose();
    };
  }, [tubeGeo, innerGeo]);

  useEffect(() => {
    return () => {
      document.body.style.cursor = "";
    };
  }, []);

  if (!tubeGeo || visibleSpan <= 0.1) return null;

  const effectiveOpacity = dimmed ? 0.2 : translucentPipe ? 0.34 : 1.0;
  const isTransparent = dimmed || translucentPipe;

  const handleOver = (event: { stopPropagation: () => void }) => {
    event.stopPropagation();
    setHovered(true);
    onHoverChange(true, segment, hexColor);
    document.body.style.cursor = "pointer";
  };
  const handleOut = () => {
    setHovered(false);
    onHoverChange(false, segment, hexColor);
    document.body.style.cursor = "";
  };

  return (
    <group>
      <mesh
        geometry={tubeGeo}
        castShadow={!isTransparent}
        receiveShadow={!isTransparent}
        renderOrder={isTransparent ? 4 : 0}
        onPointerOver={handleOver}
        onPointerOut={handleOut}
        onClick={(event) => {
          event.stopPropagation();
          if (isOverview && segment.session_id && onSelectSection) {
            onSelectSection(segment.session_id);
            return;
          }
          onSelect(selected ? null : segment.id);
        }}
      >
        <meshStandardMaterial
          color={useVertexColors ? "#ffffff" : baseColor}
          vertexColors={useVertexColors}
          metalness={isTransparent ? 0.22 : 0.35}
          roughness={isTransparent ? 0.2 : 0.42}
          emissive={isHighlighted ? "#22d3ee" : useVertexColors ? "#000000" : baseColor}
          emissiveIntensity={emissiveIntensity}
          transparent={isTransparent}
          opacity={effectiveOpacity}
          depthWrite={!isTransparent}
          clippingPlanes={clipPlanes}
          clipShadows={!isTransparent}
        />
      </mesh>

      {innerGeo ? (
        <mesh geometry={innerGeo} renderOrder={isTransparent ? 3 : 0}>
          <meshStandardMaterial
            color={innerColor}
            metalness={0.55}
            roughness={0.45}
            side={THREE.BackSide}
            transparent={isTransparent}
            opacity={isTransparent ? 0.16 : 1}
            depthWrite={!isTransparent}
            clippingPlanes={clipPlanes}
          />
        </mesh>
      ) : null}

      {showStartFlange && !dimmed ? (
        <group position={startPos} quaternion={startQuat}>
          <mesh castShadow={!isTransparent}>
            <torusGeometry args={[radius * 1.24, Math.max(0.018, radius * 0.16), 8, 24]} />
            <meshStandardMaterial
              color={
                segment.section_id === "master-pending"
                  ? "#64748b"
                  : isSectionBoundaryStart && isOverview
                    ? "#0284c7"
                    : "#94a3b8"
              }
              metalness={0.72}
              roughness={0.3}
              clippingPlanes={clipPlanes}
            />
          </mesh>
        </group>
      ) : null}

      {showSegmentLabel ? (
        <SceneHtml
          position={[midPos.x, midPos.y + radius + 0.42, midPos.z]}
          center
          zIndexRange={[12, 0]}
        >
          <span
            className="numeric whitespace-nowrap rounded-md border border-slate-700/80 bg-slate-950/90 px-2 py-0.5 text-[10.5px] font-semibold text-white shadow-md"
            style={{
              borderLeftColor:
                colorMode === "sections" ? SECTION_COLORS[Math.max(0, sectionIndex) % SECTION_COLORS.length] : meta.color,
              borderLeftWidth: 3,
            }}
          >
            {isOverview ? overviewLabelText : segment.label}
          </span>
        </SceneHtml>
      ) : null}

      {hovered ? (
        <SceneHtml
          position={[midPos.x, midPos.y + radius + 0.68, midPos.z]}
          center
          zIndexRange={[24, 12]}
        >
          <SegmentTooltip segment={segment} isOverview={isOverview} />
        </SceneHtml>
      ) : null}
    </group>
  );
}

function ExtremaMarkers({ layout, showLabels }: { layout: SceneLayout; showLabels: boolean }) {
  if (!layout.extrema.length) return null;
  return (
    <group>
      {layout.extrema.map((ext) => {
        if (ext.distanceM < layout.windowStartM || ext.distanceM > layout.windowEndM) return null;
        const isPeak = ext.kind === "peak";
        const color = isPeak ? "#0ea5e9" : "#ef4444";
        const yOff = isPeak ? 0.55 : 0.45;
        return (
          <group key={ext.kind} position={[ext.position.x, ext.position.y + yOff, ext.position.z]}>
            <mesh>
              <octahedronGeometry args={[0.14, 0]} />
              <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.4} roughness={0.25} />
            </mesh>
            {showLabels ? (
              <SceneHtml position={[0, 0.28, 0]} center zIndexRange={[11, 0]}>
                <span
                  className="numeric whitespace-nowrap rounded border px-1.5 py-0.5 text-[10px] font-bold text-white shadow"
                  style={{
                    backgroundColor: isPeak ? "rgba(2, 132, 199, 0.92)" : "rgba(220, 38, 38, 0.92)",
                    borderColor: color,
                  }}
                >
                  {ext.label}
                </span>
              </SceneHtml>
            ) : null}
          </group>
        );
      })}
    </group>
  );
}

function TemperatureProbes({
  layout,
  showProbes,
}: {
  layout: SceneLayout;
  showProbes: boolean;
}) {
  const probes = useMemo(() => {
    if (!showProbes) return [];
    const list: Array<{ key: string; pos: THREE.Vector3; radius: number }> = [];
    for (const sec of layout.sectionEntries) {
      if (sec.sessionId === null && sec.key.includes("master")) continue;
      const midD = clamp(0.5 * (sec.startM + sec.endM), layout.windowStartM, layout.windowEndM);
      if (midD < layout.windowStartM || midD > layout.windowEndM) continue;
      const pos = layout.sample(midD, new THREE.Vector3());
      const seg = layout.segmentAt(midD);
      list.push({ key: `probe-${sec.key}`, pos, radius: seg.radius });
    }
    return list;
  }, [layout, showProbes]);

  if (!probes.length) return null;

  return (
    <group>
      {probes.map((p) => (
        <group key={p.key} position={[p.pos.x, p.pos.y + p.radius, p.pos.z]}>
          <mesh position={[0, 0.22, 0]} castShadow>
            <cylinderGeometry args={[0.02, 0.02, 0.44, 8]} />
            <meshStandardMaterial color="#22c55e" roughness={0.35} />
          </mesh>
          <mesh position={[0, 0.46, 0]}>
            <sphereGeometry args={[0.055, 10, 8]} />
            <meshStandardMaterial color="#86efac" emissive="#16a34a" emissiveIntensity={0.45} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

export default function PipeNetwork({
  layout,
  mode = "detail",
  translucentPipe = false,
  clipPlanes,
  colorMode,
  activeSectionFilter = "all",
  selectedId,
  onSelect,
  onSelectSection,
  onHoverInspect,
  showLabels,
  showProbes = true,
}: PipeNetworkProps) {
  const [hoveredSessionId, setHoveredSessionId] = useState<string | null>(null);

  const sectionMeta = useMemo(() => {
    const counts = new Map<string, number>();
    const seen = new Map<string, number>();
    const pivots = new Set<number>();
    const boundaries = new Set<number>();

    layout.segments.forEach((item, idx) => {
      const key = layout.sectionKeyForSegment(item.segment);
      counts.set(key, (counts.get(key) ?? 0) + 1);
      const prevKey =
        idx > 0 ? layout.sectionKeyForSegment(layout.segments[idx - 1].segment) : null;
      if (idx === 0 || prevKey !== key) {
        boundaries.add(idx);
      }
    });

    layout.segments.forEach((item, idx) => {
      const key = layout.sectionKeyForSegment(item.segment);
      const cur = seen.get(key) ?? 0;
      seen.set(key, cur + 1);
      const total = counts.get(key) ?? 1;
      if (cur === Math.floor(total / 2)) {
        pivots.add(idx);
      }
    });

    return { pivots, boundaries };
  }, [layout]);

  const handleHoverChange = (hovered: boolean, seg: SceneSegment, hexColor: string) => {
    onHoverInspect?.(hovered ? { segment: seg, color: hexColor } : null);
    if (!seg.session_id) {
      if (!hovered) setHoveredSessionId(null);
      return;
    }
    setHoveredSessionId(hovered ? seg.session_id : null);
  };

  return (
    <group>
      {layout.segments.map((item, idx) => {
        const key = layout.sectionKeyForSegment(item.segment);
        const secIdx = layout.sectionIndexMap.get(key) ?? idx;
        const dimmed = activeSectionFilter !== "all" && key !== activeSectionFilter;
        return (
          <PipeSegment
            key={item.segment.id}
            item={item}
            index={idx}
            totalSegments={layout.segments.length}
            mode={mode}
            translucentPipe={translucentPipe}
            isSectionLabelPivot={sectionMeta.pivots.has(idx)}
            isSectionBoundaryStart={sectionMeta.boundaries.has(idx)}
            prevOd={idx > 0 ? layout.segments[idx - 1].segment.outside_diameter_mm : undefined}
            colorMode={colorMode}
            sectionIndex={secIdx}
            dimmed={dimmed}
            layout={layout}
            clipPlanes={clipPlanes}
            selected={selectedId === item.segment.id}
            sectionHovered={
              Boolean(hoveredSessionId) && item.segment.session_id === hoveredSessionId
            }
            onHoverChange={handleHoverChange}
            showLabels={showLabels}
            onSelect={onSelect}
            onSelectSection={onSelectSection}
          />
        );
      })}
      <ExtremaMarkers layout={layout} showLabels={showLabels} />
      <TemperatureProbes layout={layout} showProbes={showProbes} />
    </group>
  );
}
