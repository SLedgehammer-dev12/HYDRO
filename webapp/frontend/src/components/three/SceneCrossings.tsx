import { useEffect, useMemo, useRef } from "react";
import { Line } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { SceneHtml } from "./SceneHtml";
import { TERRAIN_HALF_WIDTH, type LayoutLandmark, type SceneLayout } from "./sceneModel";
import {
  classifyWaterCrossingVisual,
  createMeanderParams,
  sampleMeanderPoint,
  type MeanderParams,
} from "./waterCrossingGeometry";

const CORRIDOR_Z = TERRAIN_HALF_WIDTH * 0.96;

export const SPECIAL_CROSSING_KINDS = new Set([
  "wet_stream",
  "river",
  "dry_stream",
  "hdd",
  "highway",
  "road",
  "railway",
  "power_line",
  "telecom",
  "foreign_pipe",
]);

export function isSpecialCrossingKind(kind: string): boolean {
  return SPECIAL_CROSSING_KINDS.has(kind);
}

/** Matches `buildTerrain` falloff in `sceneModel.ts` so strips hug the terrain contours cleanly. */
function terrainYAt(ridgeY: number, z: number): number {
  const lane = Math.min(1, Math.abs(z) / TERRAIN_HALF_WIDTH);
  const falloff = Math.pow(lane, 1.35);
  return ridgeY * (1 - falloff) + 0.02 * falloff;
}

function buildTerrainStripGeometry(
  centerX: number,
  ridgeY: number,
  widthX: number,
  zMin: number,
  zMax: number,
  yOffset: number,
  xOffsetFn?: (z: number) => { dx: number; halfW: number },
  steps = 28,
): THREE.BufferGeometry {
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];
  const lenZ = Math.max(0.1, zMax - zMin);

  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    const z = zMin + lenZ * t;
    const y = terrainYAt(ridgeY, z) + yOffset;
    const shape = xOffsetFn ? xOffsetFn(z) : { dx: 0, halfW: widthX * 0.5 };
    const cx = centerX + shape.dx;
    positions.push(cx - shape.halfW, y, z, cx + shape.halfW, y, z);
    uvs.push(0, t * 4, 1, t * 4);
    if (i < steps) {
      const a = i * 2;
      indices.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function CrossingLabel({
  item,
  yHeight,
  showLabels,
}: {
  item: LayoutLandmark;
  yHeight: number;
  showLabels: boolean;
}) {
  if (!showLabels) return null;
  const prot = item.protectionType;
  return (
    <SceneHtml position={[0, yHeight, 0]} center zIndexRange={[10, 0]}>
      <span
        className="inline-flex items-center gap-1 whitespace-nowrap rounded border border-line/65 bg-ink-950/88 px-1.5 py-0.5 text-[9.5px] font-medium text-mist-100 shadow-sm"
        style={{ borderLeftColor: item.color, borderLeftWidth: 2 }}
      >
        <span>{item.landmark.label}</span>
        {prot ? (
          <span className="rounded bg-white/10 px-1 py-px text-[8.5px] font-semibold text-cyan-200">
            {prot}
          </span>
        ) : null}
        {item.landmark.kp ? (
          <span className="numeric text-mist-400">· KP {item.landmark.kp}</span>
        ) : null}
      </span>
    </SceneHtml>
  );
}

function PipeProtectionOverlay({ item, spanX }: { item: LayoutLandmark; spanX: number }) {
  const prot = item.protectionType;
  const { pipePoint, groundPoint, pipeRadius, pipePitchRad } = item;
  const localPipeY = pipePoint.y;
  const localGroundY = groundPoint.y;
  const collarOffsets = useMemo(() => [-0.4, 0, 0.4], []);

  if (!prot) return null;

  if (prot === "CCW") {
    const jacketW = Math.max(spanX * 0.9, 0.72);
    const jacketSize = pipeRadius * 2.45;
    return (
      <group>
        <mesh position={[0, localPipeY, 0]} rotation={[0, 0, pipePitchRad]}>
          <boxGeometry args={[jacketW, jacketSize, jacketSize]} />
          <meshStandardMaterial color="#94a3b8" roughness={0.86} metalness={0.08} />
        </mesh>
        {[-0.38, 0, 0.38].map((frac) => (
          <mesh
            key={frac}
            position={[
              frac * jacketW,
              localPipeY + Math.sin(pipePitchRad) * (frac * jacketW),
              0,
            ]}
            rotation={[0, 0, pipePitchRad]}
          >
            <boxGeometry args={[0.07, jacketSize * 1.06, jacketSize * 1.06]} />
            <meshStandardMaterial color="#475569" roughness={0.75} />
          </mesh>
        ))}
      </group>
    );
  }

  if (prot === "LCW") {
    const spread = Math.max(spanX * 0.85, 0.65);
    return (
      <group>
        {collarOffsets.map((frac) => {
          const dx = frac * spread;
          return (
            <mesh
              key={frac}
              position={[dx, localPipeY + Math.sin(pipePitchRad) * dx, 0]}
              rotation={[0, 0, pipePitchRad]}
            >
              <boxGeometry args={[0.14, pipeRadius * 2.25, pipeRadius * 2.45]} />
              <meshStandardMaterial color="#cbd5e1" roughness={0.84} />
            </mesh>
          );
        })}
      </group>
    );
  }

  if (prot === "CASING" || prot === "HDD") {
    const sleeveLen = Math.max(spanX * 0.95, 0.85);
    const sleeveColor = prot === "HDD" ? "#0284c7" : "#475569";
    return (
      <group>
        <mesh position={[0, localPipeY, 0]} rotation={[0, 0, Math.PI / 2 + pipePitchRad]}>
          <cylinderGeometry
            args={[pipeRadius * 1.48, pipeRadius * 1.48, sleeveLen, 16, 1, true]}
          />
          <meshStandardMaterial
            color={sleeveColor}
            metalness={0.55}
            roughness={0.36}
            transparent
            opacity={0.78}
            side={THREE.DoubleSide}
          />
        </mesh>
        {prot === "HDD"
          ? [-1, 1].map((side) => (
              <mesh
                key={side}
                position={[
                  side * sleeveLen * 0.52,
                  localGroundY + 0.04,
                  0,
                ]}
              >
                <boxGeometry args={[0.24, 0.14, 0.56]} />
                <meshStandardMaterial color="#0369a1" roughness={0.7} />
              </mesh>
            ))
          : null}
      </group>
    );
  }

  if (prot === "CS") {
    const slabW = Math.max(spanX * 0.92, 0.78);
    const slabY = Math.min(localGroundY + 0.02, localPipeY + pipeRadius * 1.48);
    return (
      <mesh position={[0, slabY, 0]} rotation={[0, 0, pipePitchRad * 0.5]}>
        <boxGeometry args={[slabW, 0.09, 0.78]} />
        <meshStandardMaterial color="#cbd5e1" roughness={0.78} />
      </mesh>
    );
  }

  return null;
}

function WaterCrossingItem({
  item,
  showLabels,
  reducedMotion,
}: {
  item: LayoutLandmark;
  showLabels: boolean;
  reducedMotion: boolean;
}) {
  const waterMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const visualKind = useMemo(
    () => classifyWaterCrossingVisual(item.landmark) ?? "meander_stream",
    [item.landmark],
  );
  const isCanal = visualKind === "canal" || visualKind === "dry_canal";
  const isWet =
    visualKind === "canal" || visualKind === "meander_stream" || visualKind === "river_hdd";
  const baseWidth =
    visualKind === "river_hdd"
      ? 1.55
      : isCanal
        ? 0.95
        : visualKind === "meander_dry_stream"
          ? 0.75
          : 0.95;

  const meander: MeanderParams | null = useMemo(
    () => (isCanal ? null : createMeanderParams(item.landmark.distance_m, baseWidth, CORRIDOR_Z)),
    [baseWidth, isCanal, item.landmark.distance_m],
  );

  const { bedGeo, surfaceGeo, bankGeos, stones } = useMemo(() => {
    const cx = 0;
    const ry = item.groundPoint.y;

    const offsetFn = meander
      ? (z: number) => {
          const s = sampleMeanderPoint(z, meander);
          return { dx: s.x, halfW: s.halfW * 1.18 };
        }
      : undefined;

    const surfaceFn = meander
      ? (z: number) => {
          const s = sampleMeanderPoint(z, meander);
          return { dx: s.x, halfW: s.halfW };
        }
      : undefined;

    const bed = buildTerrainStripGeometry(
      cx,
      ry,
      baseWidth * 1.24,
      -CORRIDOR_Z,
      CORRIDOR_Z,
      0.014,
      offsetFn,
      30,
    );
    const surface = buildTerrainStripGeometry(
      cx,
      ry,
      baseWidth * 0.92,
      -CORRIDOR_Z,
      CORRIDOR_Z,
      0.032,
      surfaceFn,
      30,
    );

    const banks: THREE.BufferGeometry[] = [];
    if (isCanal) {
      for (const side of [-1, 1]) {
        const edge = side * baseWidth * 0.56;
        banks.push(
          buildTerrainStripGeometry(
            cx + edge,
            ry,
            0.16,
            -CORRIDOR_Z,
            CORRIDOR_Z,
            0.055,
            undefined,
            18,
          ),
        );
      }
    }

    const stoneList: Array<{ pos: [number, number, number]; scale: number }> = [];
    if (meander) {
      for (let z = -CORRIDOR_Z * 0.84; z <= CORRIDOR_Z * 0.84; z += 1.85) {
        const s = sampleMeanderPoint(z, meander);
        const side = s.d2xDz2 >= 0 ? 1 : -1;
        const lat = side * (s.halfW + 0.16);
        const sx = cx + s.x + s.nx * lat;
        const sz = z + s.nz * lat;
        stoneList.push({
          pos: [sx, terrainYAt(ry, sz) + 0.045, sz],
          scale: visualKind === "river_hdd" ? 0.12 : 0.085,
        });
      }
    }

    return { bedGeo: bed, surfaceGeo: surface, bankGeos: banks, stones: stoneList };
  }, [baseWidth, isCanal, item.groundPoint.y, meander, visualKind]);

  useEffect(() => {
    return () => {
      bedGeo.dispose();
      surfaceGeo.dispose();
      bankGeos.forEach((g) => g.dispose());
    };
  }, [bedGeo, surfaceGeo, bankGeos]);

  useFrame(({ clock }) => {
    if (!isWet || reducedMotion || !waterMatRef.current) return;
    waterMatRef.current.opacity =
      0.78 + 0.1 * Math.sin(clock.elapsedTime * 2.2 + item.landmark.distance_m * 0.01);
  });

  const bedColor = isCanal ? "#94a3b8" : "#6b5e4e";
  const waterColor = visualKind === "river_hdd" ? "#0284c7" : "#0ea5e9";

  return (
    <group position={[item.groundPoint.x, 0, item.groundPoint.z]} rotation={[0, item.yawRad, 0]}>
      <mesh geometry={bedGeo} receiveShadow>
        <meshStandardMaterial color={bedColor} roughness={0.92} side={THREE.DoubleSide} />
      </mesh>
      {isWet ? (
        <mesh geometry={surfaceGeo}>
          <meshStandardMaterial
            ref={waterMatRef}
            color={waterColor}
            emissive="#075985"
            emissiveIntensity={0.35}
            roughness={0.22}
            metalness={0.18}
            transparent
            opacity={0.82}
            side={THREE.DoubleSide}
          />
        </mesh>
      ) : (
        <mesh geometry={surfaceGeo} receiveShadow>
          <meshStandardMaterial color="#8c7f6e" roughness={0.96} side={THREE.DoubleSide} />
        </mesh>
      )}
      {bankGeos.map((bg, idx) => (
        <mesh key={idx} geometry={bg}>
          <meshStandardMaterial color="#cbd5e1" roughness={0.85} side={THREE.DoubleSide} />
        </mesh>
      ))}
      {stones.map((st, idx) => (
        <mesh key={idx} position={st.pos} scale={[st.scale * 1.2, st.scale * 0.75, st.scale]}>
          <dodecahedronGeometry args={[1, 0]} />
          <meshStandardMaterial color="#78716c" roughness={0.94} />
        </mesh>
      ))}
      <PipeProtectionOverlay item={item} spanX={baseWidth} />
      <CrossingLabel item={item} yHeight={item.groundPoint.y + 0.92} showLabels={showLabels} />
    </group>
  );
}

function RoadOrRailCrossingItem({
  item,
  showLabels,
}: {
  item: LayoutLandmark;
  showLabels: boolean;
}) {
  const kind = item.landmark.kind;
  const isHighway = kind === "highway";
  const isRail = kind === "railway";
  const deckW = isHighway ? 1.15 : isRail ? 0.95 : 0.78;

  const { deckGeo, centerLinePts, sleepers } = useMemo(() => {
    const cx = 0;
    const ry = item.groundPoint.y;
    const deck = buildTerrainStripGeometry(
      cx,
      ry,
      deckW,
      -CORRIDOR_Z,
      CORRIDOR_Z,
      0.022,
      undefined,
      24,
    );
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= 24; i += 1) {
      const z = -CORRIDOR_Z + (2 * CORRIDOR_Z * i) / 24;
      pts.push(new THREE.Vector3(cx, terrainYAt(ry, z) + 0.036, z));
    }
    const sleeperZs: Array<{ z: number; y: number }> = [];
    if (isRail) {
      for (let z = -CORRIDOR_Z + 0.4; z <= CORRIDOR_Z - 0.4; z += 0.55) {
        sleeperZs.push({ z, y: terrainYAt(ry, z) + 0.038 });
      }
    }
    return { deckGeo: deck, centerLinePts: pts, sleepers: sleeperZs };
  }, [deckW, isRail, item.groundPoint.y]);

  useEffect(() => {
    return () => {
      deckGeo.dispose();
    };
  }, [deckGeo]);

  const deckColor = isHighway ? "#1e293b" : isRail ? "#57534e" : "#78716c";

  return (
    <group position={[item.groundPoint.x, 0, item.groundPoint.z]} rotation={[0, item.yawRad, 0]}>
      <mesh geometry={deckGeo} receiveShadow>
        <meshStandardMaterial color={deckColor} roughness={0.88} side={THREE.DoubleSide} />
      </mesh>
      {isHighway ? (
        <Line
          points={centerLinePts}
          color="#facc15"
          lineWidth={1.6}
          dashed
          dashSize={0.45}
          gapSize={0.35}
        />
      ) : null}
      {isRail ? (
        <>
          {sleepers.map((sl, idx) => (
            <mesh key={idx} position={[0, sl.y, sl.z]}>
              <boxGeometry args={[0.62, 0.03, 0.14]} />
              <meshStandardMaterial color="#44403c" roughness={0.92} />
            </mesh>
          ))}
          {[-0.2, 0.2].map((dx) => (
            <Line
              key={dx}
              points={centerLinePts.map(
                (p) => new THREE.Vector3(p.x + dx, p.y + 0.022, p.z),
              )}
              color="#cbd5e1"
              lineWidth={2.2}
            />
          ))}
        </>
      ) : null}
      <PipeProtectionOverlay item={item} spanX={deckW} />
      <CrossingLabel item={item} yHeight={item.groundPoint.y + 0.96} showLabels={showLabels} />
    </group>
  );
}

function PowerLineCrossingItem({
  item,
  showLabels,
}: {
  item: LayoutLandmark;
  showLabels: boolean;
}) {
  const ry = item.groundPoint.y;
  const pylonZ = TERRAIN_HALF_WIDTH * 0.72;
  const pylonH = 1.65;
  const armW = 0.75;

  const { cables, poleTopY } = useMemo(() => {
    const leftBase = terrainYAt(ry, -pylonZ);
    const rightBase = terrainYAt(ry, pylonZ);
    const topL = leftBase + pylonH;
    const topR = rightBase + pylonH;
    const midSag = Math.max(topL, topR) - 0.34;
    const wireOffsets = [-armW * 0.45, 0, armW * 0.45];

    const list = wireOffsets.map((dx) => {
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= 18; i += 1) {
        const t = i / 18;
        const z = -pylonZ + 2 * pylonZ * t;
        const sag = 4 * t * (1 - t);
        const yLin = topL * (1 - t) + topR * t;
        const y = yLin * (1 - 0.22 * sag) + midSag * 0.22 * sag - 0.24 * sag;
        pts.push(new THREE.Vector3(dx, y, z));
      }
      return pts;
    });
    return { cables: list, poleTopY: Math.max(topL, topR) };
  }, [armW, pylonH, pylonZ, ry]);

  return (
    <group position={[item.groundPoint.x, 0, item.groundPoint.z]} rotation={[0, item.yawRad, 0]}>
      {[-1, 1].map((side) => {
        const z = side * pylonZ;
        const baseY = terrainYAt(ry, z);
        return (
          <group key={side} position={[0, baseY, z]}>
            <mesh position={[0, pylonH * 0.5, 0]}>
              <cylinderGeometry args={[0.045, 0.085, pylonH, 8]} />
              <meshStandardMaterial color="#94a3b8" metalness={0.65} roughness={0.35} />
            </mesh>
            <mesh position={[0, pylonH - 0.08, 0]}>
              <boxGeometry args={[armW, 0.05, 0.06]} />
              <meshStandardMaterial color="#cbd5e1" metalness={0.55} roughness={0.4} />
            </mesh>
          </group>
        );
      })}
      {cables.map((pts, idx) => (
        <Line key={idx} points={pts} color="#f87171" lineWidth={1.3} transparent opacity={0.85} />
      ))}
      <CrossingLabel item={item} yHeight={poleTopY + 0.35} showLabels={showLabels} />
    </group>
  );
}

function TelecomOrForeignPipeItem({
  item,
  showLabels,
}: {
  item: LayoutLandmark;
  showLabels: boolean;
}) {
  const isTelecom = item.landmark.kind === "telecom";
  const ry = item.groundPoint.y;

  const conduitPts = useMemo(() => {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= 20; i += 1) {
      const z = -CORRIDOR_Z + (2 * CORRIDOR_Z * i) / 20;
      pts.push(new THREE.Vector3(0, terrainYAt(ry, z) + (isTelecom ? 0.035 : 0.075), z));
    }
    return pts;
  }, [isTelecom, ry]);

  return (
    <group position={[item.groundPoint.x, 0, item.groundPoint.z]} rotation={[0, item.yawRad, 0]}>
      <Line
        points={conduitPts}
        color={isTelecom ? "#f97316" : "#14b8a6"}
        lineWidth={isTelecom ? 2.6 : 4.2}
      />
      {[-1, 1].map((side) => {
        const z = side * (TERRAIN_HALF_WIDTH * 0.52);
        const by = terrainYAt(ry, z);
        return isTelecom ? (
          <mesh key={side} position={[0, by + 0.24, z]}>
            <cylinderGeometry args={[0.035, 0.035, 0.48, 8]} />
            <meshStandardMaterial color="#f97316" roughness={0.55} />
          </mesh>
        ) : (
          <mesh key={side} position={[0, by + 0.09, z]} rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.09, 0.09, 0.14, 12]} />
            <meshStandardMaterial color="#0f766e" metalness={0.5} roughness={0.4} />
          </mesh>
        );
      })}
      <PipeProtectionOverlay item={item} spanX={0.55} />
      <CrossingLabel item={item} yHeight={ry + 0.88} showLabels={showLabels} />
    </group>
  );
}

export default function SceneCrossings({
  layout,
  showLabels,
  reducedMotion,
}: {
  layout: SceneLayout;
  showLabels: boolean;
  reducedMotion: boolean;
}) {
  const crossings = useMemo(
    () => layout.landmarks.filter((item) => isSpecialCrossingKind(item.landmark.kind)),
    [layout.landmarks],
  );

  if (crossings.length === 0) return null;

  return (
    <group>
      {crossings.map((item) => {
        const kind = item.landmark.kind;
        if (
          kind === "wet_stream" ||
          kind === "river" ||
          kind === "dry_stream" ||
          kind === "hdd"
        ) {
          return (
            <WaterCrossingItem
              key={item.landmark.id}
              item={item}
              showLabels={showLabels}
              reducedMotion={reducedMotion}
            />
          );
        }
        if (kind === "highway" || kind === "road" || kind === "railway") {
          return (
            <RoadOrRailCrossingItem key={item.landmark.id} item={item} showLabels={showLabels} />
          );
        }
        if (kind === "power_line") {
          return (
            <PowerLineCrossingItem key={item.landmark.id} item={item} showLabels={showLabels} />
          );
        }
        return (
          <TelecomOrForeignPipeItem key={item.landmark.id} item={item} showLabels={showLabels} />
        );
      })}
    </group>
  );
}
