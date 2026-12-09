import {
  Component,
  useMemo,
  type ReactNode,
} from "react";
import { Canvas } from "@react-three/fiber";
import { PerspectiveCamera } from "@react-three/drei";
import * as THREE from "three";
import type { SceneData } from "../../lib/scene";
import SceneEnvironment from "./SceneEnvironment";
import PipeNetwork, { type InspectedSegmentInfo } from "./PipeNetwork";
import SceneEquipment from "./SceneEquipment";
import PipelinePig, {
  FlowParticles,
  type PigHandle,
  type PigTelemetry,
} from "./PigAndFlow";
import SceneCamera, { type CameraRequest } from "./SceneCamera";
import type { TrenchMode } from "./terrain3d";
import type {
  ColorMode,
  LayoutEquipment,
  SceneLayout,
  SceneViewMode,
} from "./sceneModel";

interface SceneCanvasProps {
  scene: SceneData;
  layout: SceneLayout;
  mode?: SceneViewMode;
  trenchMode: TrenchMode;
  showTerrain: boolean;
  showProbes: boolean;
  activeSectionFilter: string;
  translucentPipe?: boolean;
  showLandmarks: boolean;
  clipPlane: THREE.Plane;
  clipPlanes: THREE.Plane[];
  colorMode: ColorMode;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onSelectSection?: (sessionId: string) => void;
  onHoverInspect?: (info: InspectedSegmentInfo | null) => void;
  onCanvasReady?: (canvas: HTMLCanvasElement | null) => void;
  showLabels: boolean;
  showFlow: boolean;
  cutaway: boolean;
  cameraRequest: CameraRequest;
  focusEquipment: LayoutEquipment | null;
  pigPlaying: boolean;
  pigRate: number;
  pigDirection?: 1 | -1;
  pigSeekDistance?: number | null;
  pigSeekNonce?: number;
  onPigProgress?: (sample: PigTelemetry) => void;
  pigStart: number;
  pigPositionRef: PigHandle;
  tourPlaying?: boolean;
  onTourStop?: () => void;
  reducedMotion: boolean;
  compact: boolean;
  visible: boolean;
  fallback: ReactNode;
}

interface SceneErrorBoundaryState {
  failed: boolean;
}

class SceneErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  SceneErrorBoundaryState
> {
  state: SceneErrorBoundaryState = { failed: false };

  static getDerivedStateFromError(): SceneErrorBoundaryState {
    return { failed: true };
  }

  render() {
    if (this.state.failed) return this.props.fallback;
    return this.props.children;
  }
}

const CAMERA_FOV = 38;
const CAMERA_FOV_COMPACT = 44;

export default function SceneCanvas({
  scene,
  layout,
  mode = "detail",
  trenchMode,
  showTerrain,
  showProbes,
  activeSectionFilter,
  translucentPipe = false,
  showLandmarks,
  clipPlane,
  clipPlanes,
  colorMode,
  selectedId,
  onSelect,
  onSelectSection,
  onHoverInspect,
  onCanvasReady,
  showLabels,
  showFlow,
  cutaway,
  cameraRequest,
  focusEquipment,
  pigPlaying,
  pigRate,
  pigDirection = 1,
  pigSeekDistance = null,
  pigSeekNonce = 0,
  onPigProgress,
  pigStart,
  pigPositionRef,
  tourPlaying = false,
  onTourStop,
  reducedMotion,
  compact,
  visible,
  fallback,
}: SceneCanvasProps) {
  const dpr: number | [number, number] = compact ? 1.4 : [1, 2];
  const gl = useMemo(
    () => ({
      antialias: !compact,
      alpha: false,
      stencil: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance" as const,
    }),
    [compact],
  );
  const overview = layout.views.overview.position;

  return (
    <SceneErrorBoundary fallback={fallback}>
      <Canvas
        className="h-full w-full"
        dpr={dpr}
        shadows={compact ? false : "percentage"}
        gl={gl}
        frameloop={visible ? "always" : "never"}
        camera={{ fov: CAMERA_FOV, near: 0.08, far: layout.span * 9 }}
        onPointerMissed={() => onSelect(null)}
        onCreated={({ gl: renderer }) => {
          renderer.localClippingEnabled = true;
          renderer.toneMappingExposure = 1.02;
          onCanvasReady?.(renderer.domElement);
        }}
      >
        <PerspectiveCamera
          makeDefault
          fov={compact ? CAMERA_FOV_COMPACT : CAMERA_FOV}
          near={0.08}
          far={layout.span * 9}
          position={[overview.x, overview.y, overview.z]}
        />
        <color attach="background" args={["#dbeafe"]} />
        <fog attach="fog" args={["#dbeafe", layout.span * 1.45, layout.span * 4.2]} />

        <SceneEnvironment
          layout={layout}
          trenchMode={trenchMode}
          showTerrain={showTerrain}
          showLabels={showLabels}
          showLandmarks={showLandmarks}
          highQuality={!compact}
          reducedMotion={reducedMotion}
        />

        <PipeNetwork
          layout={layout}
          mode={mode}
          translucentPipe={translucentPipe}
          clipPlanes={clipPlanes}
          colorMode={colorMode}
          activeSectionFilter={activeSectionFilter}
          selectedId={selectedId}
          onSelect={onSelect}
          onSelectSection={onSelectSection}
          onHoverInspect={onHoverInspect}
          showLabels={showLabels}
          showProbes={showProbes}
        />

        {mode === "detail" ? (
          <>
            <SceneEquipment
              layout={layout}
              selectedId={selectedId}
              onSelect={onSelect}
              showLabels={showLabels}
            />

            <PipelinePig
              layout={layout}
              startDistance={pigStart}
              speedMps={scene.pig?.speed_m_per_s ?? null}
              playing={pigPlaying}
              rate={pigRate}
              direction={pigDirection}
              seekDistance={pigSeekDistance}
              seekNonce={pigSeekNonce}
              onProgress={onPigProgress}
              visible={Boolean(scene.pig)}
              showLabels={showLabels}
              reducedMotion={reducedMotion}
              positionRef={pigPositionRef}
            />

            <FlowParticles
              layout={layout}
              speedMps={scene.flow_speed_m_per_s}
              direction={pigDirection}
              enabled={showFlow}
              reducedMotion={reducedMotion}
              compact={compact}
            />
          </>
        ) : null}

        <SceneCamera
          layout={layout}
          request={cameraRequest}
          focusEquipment={focusEquipment}
          pigHandle={pigPositionRef}
          tourPlaying={tourPlaying}
          onTourStop={onTourStop}
          reducedMotion={reducedMotion}
          clipPlane={clipPlane}
          cutaway={cutaway}
        />
      </Canvas>
    </SceneErrorBoundary>
  );
}
