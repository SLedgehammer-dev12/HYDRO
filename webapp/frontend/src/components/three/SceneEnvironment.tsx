import { useEffect, useMemo } from "react";
import { ContactShadows, Line } from "@react-three/drei";
import * as THREE from "three";
import SceneCrossings, { isSpecialCrossingKind } from "./SceneCrossings";
import { SceneHtml } from "./SceneHtml";
import { TERRAIN_HALF_WIDTH, type SceneLayout } from "./sceneModel";
import {
  buildTerrainAndTrench,
  createEarthTextures,
  disposeEarthTextures,
  type TerrainSamplePoint,
  type TrenchMode,
} from "./terrain3d";

interface SceneEnvironmentProps {
  layout: SceneLayout;
  trenchMode: TrenchMode;
  showTerrain: boolean;
  showLabels: boolean;
  showLandmarks: boolean;
  highQuality: boolean;
  reducedMotion: boolean;
}

function SceneLights({ layout, highQuality }: { layout: SceneLayout; highQuality: boolean }) {
  const span = layout.span;

  return (
    <>
      <hemisphereLight args={["#f0f9ff", "#8a6e4b", 0.92]} />
      <ambientLight intensity={0.32} color="#ffffff" />
      <directionalLight
        position={[span * 0.45, span * 0.95, span * 0.6]}
        intensity={1.4}
        color="#fff7ed"
        castShadow={highQuality}
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-bias={-0.0005}
        shadow-camera-near={1}
        shadow-camera-far={span * 3.2}
        shadow-camera-left={-span * 0.85}
        shadow-camera-right={span * 0.85}
        shadow-camera-top={span * 0.85}
        shadow-camera-bottom={-span * 0.85}
      />
      <directionalLight
        position={[-span * 0.5, span * 0.35, -span * 0.45]}
        intensity={0.5}
        color="#bae6fd"
      />
    </>
  );
}

function ExcavatedTerrain({
  layout,
  trenchMode,
}: {
  layout: SceneLayout;
  trenchMode: TrenchMode;
}) {
  const textures = useMemo(() => {
    const texScale = layout.scaleMode === "true_1_1" ? 1.8 : 1.25;
    return createEarthTextures(texScale);
  }, [layout.scaleMode]);

  useEffect(() => {
    return () => {
      disposeEarthTextures(textures);
    };
  }, [textures]);

  const terrainObj = useMemo(() => {
    const winStart = layout.windowStartM;
    const winEnd = layout.windowEndM;
    const steps = layout.isSurveyProfile ? 190 : 110;
    const sampledPoints: TerrainSamplePoint[] = [];
    const tmp = new THREE.Vector3();

    for (let i = 0; i <= steps; i += 1) {
      const dist = winStart + (i / steps) * (winEnd - winStart);
      layout.sample(dist, tmp);
      const groundY = layout.groundYAt(dist);
      const el = layout.elevationAt(dist);
      sampledPoints.push({
        kp_m: dist,
        x: tmp.x,
        z: tmp.z,
        groundY,
        pipeY: tmp.y,
        ground_elev_m: el,
        pipe_elev_m: el,
      });
    }

    const crossingKps = (layout.landmarks ?? []).map((lm) => lm.landmark.distance_m);
    const pipeRadius = layout.segments[0]?.radius ?? 0.14;

    return buildTerrainAndTrench({
      sampledPoints,
      pipeRadius,
      minElev: layout.minElevationM,
      maxElev: layout.maxElevationM,
      spanKp: Math.max(10, winEnd - winStart),
      corridorHalfWidth: layout.corridorHalfWidth,
      trenchMode,
      textures,
      crossingKps,
      isTrueScale: layout.scaleMode === "true_1_1",
      isCurved: layout.axisMode === "curved",
    });
  }, [layout, trenchMode, textures]);

  useEffect(() => {
    return () => {
      terrainObj.dispose();
    };
  }, [terrainObj]);

  return <primitive object={terrainObj.group} />;
}

function StationRuler({ layout, showLabels }: { layout: SceneLayout; showLabels: boolean }) {
  const y = 0.02;
  const isCurved = layout.axisMode === "curved";
  const z = layout.corridorHalfWidth + 1.2;
  const points = useMemo(() => {
    if (isCurved && layout.ticks.length >= 2) {
      return layout.ticks.map((tick) => new THREE.Vector3(tick.position.x, y, tick.position.z));
    }
    return [new THREE.Vector3(-layout.span / 2, y, z), new THREE.Vector3(layout.span / 2, y, z)];
  }, [isCurved, layout.span, layout.ticks, z]);

  return (
    <group>
      <Line points={points} color="#475569" lineWidth={1.2} transparent opacity={0.7} />
      {layout.ticks.map((tick) => {
        if (tick.distance < layout.windowStartM || tick.distance > layout.windowEndM) return null;
        return (
          <group
            key={tick.distance}
            position={[tick.position.x, y, isCurved ? tick.position.z : z]}
          >
            <mesh>
              <boxGeometry args={[0.03, 0.015, 0.24]} />
              <meshBasicMaterial color="#334155" />
            </mesh>
            {showLabels ? (
              <SceneHtml position={[0, 0.08, 0.36]} center zIndexRange={[8, 0]}>
                <span className="numeric whitespace-nowrap rounded bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-white shadow-sm">
                  {tick.label}
                </span>
              </SceneHtml>
            ) : null}
          </group>
        );
      })}
    </group>
  );
}

function LandmarkPins({ layout, showLabels }: { layout: SceneLayout; showLabels: boolean }) {
  const pins = useMemo(
    () =>
      (layout.landmarks ?? []).filter(
        (item) =>
          !isSpecialCrossingKind(item.landmark.kind) &&
          item.landmark.distance_m >= layout.windowStartM &&
          item.landmark.distance_m <= layout.windowEndM,
      ),
    [layout.landmarks, layout.windowStartM, layout.windowEndM],
  );
  if (pins.length === 0) return null;
  return (
    <group>
      {pins.map((item) => {
        const { x, y, z } = item.position;
        return (
          <group key={item.landmark.id} position={[x, y, z]}>
            <Line
              points={[new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 0.9, 0)]}
              color={item.color}
              lineWidth={1.5}
              transparent
              opacity={0.85}
            />
            <mesh position={[0, 0.95, 0]}>
              <sphereGeometry args={[0.075, 10, 8]} />
              <meshBasicMaterial color={item.color} toneMapped={false} />
            </mesh>
            {showLabels ? (
              <SceneHtml position={[0, 1.24, 0]} center zIndexRange={[10, 0]}>
                <span
                  className="whitespace-nowrap rounded border border-slate-700 bg-slate-900/90 px-1.5 py-0.5 text-[10px] font-medium text-white shadow"
                  style={{ borderLeftColor: item.color, borderLeftWidth: 3 }}
                >
                  {item.landmark.label}
                  {item.landmark.kp ? ` · KP ${item.landmark.kp}` : ""}
                </span>
              </SceneHtml>
            ) : null}
          </group>
        );
      })}
    </group>
  );
}

function ElevationBackdropGrid({
  layout,
  showLabels,
}: {
  layout: SceneLayout;
  showLabels: boolean;
}) {
  if (!layout.elevationTicks.length) return null;
  const halfX = layout.span / 2;
  const z = Math.min(-layout.corridorHalfWidth - 0.8, layout.minZ - TERRAIN_HALF_WIDTH - 0.8);

  return (
    <group>
      {layout.elevationTicks.map((tick) => (
        <group key={tick.elevation} position={[0, tick.y, z]}>
          <Line
            points={[new THREE.Vector3(-halfX, 0, 0), new THREE.Vector3(halfX, 0, 0)]}
            color="#64748b"
            lineWidth={1}
            transparent
            opacity={0.4}
          />
          {showLabels ? (
            <SceneHtml position={[-halfX - 0.55, 0, 0]} center zIndexRange={[6, 0]}>
              <span className="numeric whitespace-nowrap rounded bg-slate-900/75 px-1.5 py-0.5 text-[9.5px] font-semibold text-slate-100">
                {tick.label}
              </span>
            </SceneHtml>
          ) : null}
        </group>
      ))}
    </group>
  );
}

export default function SceneEnvironment({
  layout,
  trenchMode,
  showTerrain,
  showLabels,
  showLandmarks,
  highQuality,
  reducedMotion,
}: SceneEnvironmentProps) {
  return (
    <group>
      <SceneLights layout={layout} highQuality={highQuality} />
      {showTerrain ? <ExcavatedTerrain layout={layout} trenchMode={trenchMode} /> : null}
      <ElevationBackdropGrid layout={layout} showLabels={showLabels} />
      {showLandmarks ? (
        <>
          <SceneCrossings
            layout={layout}
            showLabels={showLabels}
            reducedMotion={reducedMotion}
          />
          <LandmarkPins layout={layout} showLabels={showLabels} />
        </>
      ) : null}
      <StationRuler layout={layout} showLabels={showLabels} />
      {highQuality && !reducedMotion && showTerrain ? (
        <ContactShadows
          position={[0, 0.012, 0]}
          scale={layout.span * 1.7}
          resolution={512}
          blur={2.4}
          opacity={0.28}
          far={layout.span * 0.45}
          frames={1}
          color="#1e293b"
        />
      ) : null}
    </group>
  );
}
