import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { twMerge } from "tailwind-merge";
import type { SceneData } from "../../lib/scene";
import SceneCanvas from "./SceneCanvas";
import { SceneLabels } from "./SceneHtml";
import SceneFallback from "./SceneFallback";
import type { InspectedSegmentInfo } from "./PipeNetwork";
import type { TrenchMode } from "./terrain3d";
import {
  InspectBadge3D,
  PresetToolbar,
  SceneDataTable,
  SceneLegend,
  SectionFilterBar,
  SelectionCard,
  TelemetryHud11,
} from "./SceneOverlay";
import type { PigTelemetry } from "./PigAndFlow";
import {
  buildSceneLayout,
  focusEquipmentFor,
  formatDistance,
  numberFormat0,
  numberFormat1,
  pigStartDistance,
  resolveSceneData,
  type AxisMode,
  type CameraPreset,
  type ColorMode,
  type ScaleMode,
  type SceneViewMode,
  type VerticalScaleMode,
} from "./sceneModel";
import type { CameraRequest } from "./SceneCamera";
import {
  detectWebGL,
  useCompactViewport,
  useDocumentVisible,
  useReducedMotion,
} from "./useScenePreferences";

export type { PigTelemetry };

export interface ExternalPigControl {
  playing?: boolean;
  rate?: number;
  direction?: 1 | -1;
  seekDistance?: number | null;
  seekNonce?: number;
}

export interface PipelineSceneProps {
  data: SceneData;
  className?: string;
  heightClassName?: string;
  mode?: SceneViewMode;
  defaultTranslucent?: boolean;
  hideDataTable?: boolean;
  onOpenSession?: (sessionId: string) => void;
  onSelectSection?: (sessionId: string) => void;
  onPigTelemetry?: (telemetry: PigTelemetry) => void;
  externalPigControl?: ExternalPigControl;
  onPigPlayToggle?: () => void;
  onPigRateCycle?: () => void;
}

const PIG_RATES = [1, 4, 16];

/**
 * Birleşik 3D saha görünümü: gerçek hendek ve jeolojik katman kesiti,
 * bölüm/SMYS/basınç/WT renklendirmesi, 1:1 KP yürüyüşü, ekipman, pig ve akış.
 */
export default function PipelineScene({
  data,
  className,
  heightClassName = "h-[620px] sm:h-[600px]",
  mode = "detail",
  defaultTranslucent = false,
  hideDataTable = false,
  onOpenSession,
  onSelectSection,
  onPigTelemetry,
  externalPigControl,
  onPigPlayToggle,
  onPigRateCycle,
}: PipelineSceneProps) {
  const resolved = useMemo(() => resolveSceneData(data), [data]);
  const scene = resolved.data;

  const [verticalScale, setVerticalScale] = useState<VerticalScaleMode>("auto");
  const [axisMode, setAxisMode] = useState<AxisMode>("curved");
  const [scaleMode, setScaleMode] = useState<ScaleMode>("schematic");
  const [walkerDistanceM, setWalkerDistanceM] = useState(0);

  const layout = useMemo(
    () =>
      buildSceneLayout(scene, {
        mode,
        verticalScaleMode: verticalScale,
        axisMode,
        scaleMode,
        walkerDistanceM,
      }),
    [scene, mode, verticalScale, axisMode, scaleMode, walkerDistanceM],
  );

  useEffect(() => {
    setWalkerDistanceM((prev) =>
      prev <= 0 || prev > layout.totalLengthM ? Math.round(layout.totalLengthM * 0.5) : prev,
    );
  }, [layout.totalLengthM]);

  const [webglAvailable] = useState(detectWebGL);
  const reducedMotion = useReducedMotion();
  const compact = useCompactViewport();
  const documentVisible = useDocumentVisible();

  const [preset, setPreset] = useState<CameraPreset>("overview");
  const [cameraRequest, setCameraRequest] = useState<CameraRequest>({
    preset: "overview",
    nonce: 0,
  });
  const [trenchMode, setTrenchMode] = useState<TrenchMode>("open_trench");
  const [showTerrain, setShowTerrain] = useState(true);
  const [showProbes, setShowProbes] = useState(true);
  const [cutaway, setCutaway] = useState(false);
  const [translucentPipe, setTranslucentPipe] = useState(
    () => mode === "detail" && defaultTranslucent,
  );
  const [showFlow, setShowFlow] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showLandmarks, setShowLandmarks] = useState(true);
  const [colorMode, setColorMode] = useState<ColorMode>(() =>
    mode === "overview" ? "sections" : "utilization",
  );
  const [activeSectionFilter, setActiveSectionFilter] = useState<string>("all");
  const [hoveredInspect, setHoveredInspect] = useState<InspectedSegmentInfo | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pigPlaying, setPigPlaying] = useState(false);
  const [pigRate, setPigRate] = useState(1);
  const [tourPlaying, setTourPlaying] = useState(false);
  const [tableOpen, setTableOpen] = useState(false);

  const canvasElRef = useRef<HTMLCanvasElement | null>(null);

  const effectivePigPlaying = externalPigControl?.playing ?? pigPlaying;
  const effectivePigRate = externalPigControl?.rate ?? pigRate;
  const effectivePigDirection = externalPigControl?.direction ?? 1;
  const effectiveSeekDistance = externalPigControl?.seekDistance ?? null;
  const effectiveSeekNonce = externalPigControl?.seekNonce ?? 0;

  const rawTableId = useId();
  const tableId = `scene-table-${rawTableId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const tableWrapRef = useRef<HTMLDivElement>(null);

  const clipPlane = useMemo(
    () => new THREE.Plane(new THREE.Vector3(0, 0, -1), 0),
    [],
  );
  const clipPlanes = useMemo(
    () => (cutaway ? [clipPlane] : []),
    [cutaway, clipPlane],
  );

  const pigStart = useMemo(
    () => pigStartDistance(scene, layout.totalLengthM),
    [scene, layout.totalLengthM],
  );
  const pigPosition = useRef(new THREE.Vector3());

  const focusEquipment = useMemo(
    () => focusEquipmentFor(layout.equipment, selectedId),
    [layout.equipment, selectedId],
  );

  const selectedSegment = useMemo(
    () => scene.segments.find((segment) => segment.id === selectedId) ?? null,
    [scene.segments, selectedId],
  );
  const selectedEquipment = useMemo(
    () => scene.equipment.find((item) => item.id === selectedId) ?? null,
    [scene.equipment, selectedId],
  );

  useEffect(() => {
    if (scene.pig) {
      layout.sample(pigStart, pigPosition.current);
    } else {
      pigPosition.current.copy(layout.center);
    }
  }, [layout, pigStart, scene.pig]);

  useEffect(() => {
    if (reducedMotion) {
      setPigPlaying(false);
      setTourPlaying(false);
    }
  }, [reducedMotion]);

  useEffect(() => {
    if (compact) setShowLabels(false);
  }, [compact]);

  const requestPreset = useCallback(
    (next: CameraPreset) => {
      setTourPlaying(false);
      setPreset(next);
      setCameraRequest((previous) => ({ preset: next, nonce: previous.nonce + 1 }));
      if (next === "pig" && !translucentPipe) {
        setCutaway(true);
      }
    },
    [translucentPipe],
  );

  const handleScaleModeChange = useCallback((nextScale: ScaleMode) => {
    setScaleMode(nextScale);
    if (nextScale === "true_1_1") {
      setPreset("trench");
      setCameraRequest((prev) => ({ preset: "trench", nonce: prev.nonce + 1 }));
    } else {
      setPreset("overview");
      setCameraRequest((prev) => ({ preset: "overview", nonce: prev.nonce + 1 }));
    }
  }, []);

  const handleCapturePng = useCallback(() => {
    const canvas = canvasElRef.current;
    if (!canvas) return;
    try {
      const url = canvas.toDataURL("image/png");
      const link = document.createElement("a");
      link.href = url;
      link.download = `hydro_3d_sahne_${Date.now()}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } catch {
      /* ignore tainted/sandboxed canvas export */
    }
  }, []);

  const resetScene = useCallback(() => {
    setCutaway(false);
    setTrenchMode("open_trench");
    setShowTerrain(true);
    setShowProbes(true);
    setScaleMode("schematic");
    setTranslucentPipe(mode === "detail" && defaultTranslucent);
    setVerticalScale("auto");
    setAxisMode("curved");
    setShowFlow(true);
    setShowLabels(true);
    setShowLandmarks(true);
    setColorMode(mode === "overview" ? "sections" : "utilization");
    setActiveSectionFilter("all");
    setPigPlaying(false);
    setPigRate(1);
    setTourPlaying(false);
    setSelectedId(null);
    setPreset("overview");
    setCameraRequest((previous) => ({ preset: "overview", nonce: previous.nonce + 1 }));
  }, [mode, defaultTranslucent]);

  const cyclePigRate = useCallback(() => {
    setPigRate((current) => {
      const index = PIG_RATES.indexOf(current);
      return PIG_RATES[(index + 1) % PIG_RATES.length];
    });
  }, []);

  const openTable = useCallback(() => {
    setTableOpen(true);
    window.setTimeout(() => {
      tableWrapRef.current?.scrollIntoView({
        block: "start",
        behavior: reducedMotion ? "auto" : "smooth",
      });
    }, 0);
  }, [reducedMotion]);

  const isOverview = mode === "overview";
  const hasLandmarks = Boolean(scene.landmarks && scene.landmarks.length > 0);
  const sectionCount = useMemo(() => {
    const keys = new Set(
      scene.segments.map((seg) => seg.session_id || seg.section_no || seg.id),
    );
    return keys.size;
  }, [scene.segments]);
  const visibleWarnings = useMemo(() => {
    const raw = scene.warnings ?? [];
    if (!isOverview) return raw;
    return raw.filter((w) => !w.includes("ekipman") && !w.includes("equipment"));
  }, [scene.warnings, isOverview]);

  const fallback = (
    <SceneFallback scene={scene} message="3D bu cihazda kapalı" />
  );

  return (
    <section
      aria-label="Boru hattı 3D saha görünümü"
      className={twMerge(
        "viewport-3d-wrap-hydro relative isolate overflow-hidden rounded-2xl border border-[var(--border-strong)] shadow-md",
        className,
      )}
    >
      <div className={twMerge("relative w-full", heightClassName)}>
        <SceneLabels>
          {webglAvailable ? (
            <SceneCanvas
              scene={scene}
              layout={layout}
              mode={mode}
              trenchMode={trenchMode}
              showTerrain={showTerrain}
              showProbes={showProbes}
              activeSectionFilter={activeSectionFilter}
              translucentPipe={translucentPipe}
              showLandmarks={showLandmarks}
              clipPlane={clipPlane}
              clipPlanes={clipPlanes}
              colorMode={colorMode}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onSelectSection={onSelectSection}
              onHoverInspect={setHoveredInspect}
              onCanvasReady={(el) => {
                canvasElRef.current = el;
              }}
              showLabels={showLabels}
              showFlow={showFlow}
              cutaway={cutaway}
              cameraRequest={cameraRequest}
              focusEquipment={focusEquipment}
              pigPlaying={effectivePigPlaying}
              pigRate={effectivePigRate}
              pigDirection={effectivePigDirection}
              pigSeekDistance={effectiveSeekDistance}
              pigSeekNonce={effectiveSeekNonce}
              onPigProgress={onPigTelemetry}
              pigStart={pigStart}
              pigPositionRef={pigPosition}
              tourPlaying={tourPlaying}
              onTourStop={() => setTourPlaying(false)}
              reducedMotion={reducedMotion}
              compact={compact}
              visible={documentVisible}
              fallback={fallback}
            />
          ) : (
            fallback
          )}
        </SceneLabels>

        <div className="pointer-events-none absolute inset-0 z-30 flex flex-col justify-between gap-2 p-2.5 sm:p-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between">
            <div className="flex flex-col gap-1.5">
              {!isOverview && hideDataTable ? (
                <div className="pointer-events-auto inline-flex flex-wrap items-center gap-2 rounded-xl border border-slate-700/80 bg-slate-950/90 px-3 py-1.5 text-slate-100 shadow-lg">
                  <span className="inline-block h-2 w-2 rounded-full bg-sky-400" />
                  <span
                    className={
                      scene.is_survey_profile
                        ? "rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300"
                        : "rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300"
                    }
                  >
                    {scene.is_survey_profile ? "Gerçek Topoğrafya" : "Yaklaşık Kot"}
                  </span>
                  <span className="numeric text-xs text-slate-300">
                    Kot Δ{numberFormat0.format(layout.elevationRangeM)} m · Dikey ×
                    {numberFormat1.format(layout.verticalExaggeration)}
                  </span>
                </div>
              ) : (
                <div className="pointer-events-auto w-full rounded-xl border border-slate-700/80 bg-slate-950/90 px-3 py-2 text-slate-100 shadow-lg sm:max-w-[340px]">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="inline-block h-2 w-2 rounded-full bg-sky-400" />
                    <p className="text-xs font-bold text-white">
                      {scene.master_alignment_preview
                        ? "3D Ana Güzergâh Önizleme"
                        : isOverview
                          ? "3D Genel Hat Görünümü"
                          : "3D Kesit Detay Görünümü"}
                    </p>
                    {!resolved.isDemo ? (
                      <span
                        className={
                          scene.is_survey_profile
                            ? "rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300"
                            : "rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300"
                        }
                      >
                        {scene.is_survey_profile ? "Gerçek Topoğrafya" : "Yaklaşık Kot"}
                      </span>
                    ) : null}
                  </div>
                  <p className="numeric mt-0.5 text-[11px] text-slate-300">
                    {isOverview
                      ? `${numberFormat0.format(sectionCount)} kesit`
                      : `${numberFormat0.format(scene.segments.length)} kırılım`}{" "}
                    · {formatDistance(layout.totalLengthM)} · Kot Δ{numberFormat0.format(layout.elevationRangeM)} m · Dikey ×
                    {numberFormat1.format(layout.verticalExaggeration)}
                    {hasLandmarks ? ` · ${scene.landmarks!.length} geçiş` : ""}
                  </p>
                  {visibleWarnings.length > 0 ? (
                    <p
                      className="mt-1.5 rounded border border-amber-400/40 bg-amber-500/15 px-2 py-1 text-[10.5px] leading-snug text-amber-200"
                      title={visibleWarnings.join(" · ")}
                    >
                      {visibleWarnings[0]}
                    </p>
                  ) : null}
                  {!hideDataTable ? (
                    <a
                      href={`#${tableId}`}
                      onClick={(event) => {
                        event.preventDefault();
                        openTable();
                      }}
                      className="mt-1 inline-block text-[11px] font-medium text-sky-300 underline-offset-2 hover:underline"
                    >
                      3D&apos;yi atla → veri tablosu
                    </a>
                  ) : null}
                </div>
              )}

              <SectionFilterBar
                sections={layout.sectionEntries}
                activeFilter={activeSectionFilter}
                onSelectFilter={setActiveSectionFilter}
              />
            </div>

            <PresetToolbar
              mode={mode}
              preset={preset}
              onPreset={requestPreset}
              trenchMode={trenchMode}
              onTrenchMode={setTrenchMode}
              scaleMode={scaleMode}
              onScaleMode={handleScaleModeChange}
              verticalScale={verticalScale}
              onVerticalScale={setVerticalScale}
              hasPlanCoords={layout.hasPlanCoords}
              axisMode={layout.axisMode}
              onAxisModeChange={setAxisMode}
              tourPlaying={tourPlaying}
              onTourToggle={() => setTourPlaying((value) => !value)}
              showTerrain={showTerrain}
              onToggleTerrain={() => setShowTerrain((v) => !v)}
              showProbes={showProbes}
              onToggleProbes={() => setShowProbes((v) => !v)}
              translucentPipe={translucentPipe}
              onTranslucentPipe={() => setTranslucentPipe((value) => !value)}
              cutaway={cutaway}
              onCutaway={() => setCutaway((value) => !value)}
              flow={showFlow}
              onFlow={() => setShowFlow((value) => !value)}
              labels={showLabels}
              onLabels={() => setShowLabels((value) => !value)}
              hasLandmarks={hasLandmarks}
              landmarksVisible={showLandmarks}
              onLandmarks={() => setShowLandmarks((value) => !value)}
              hasPig={Boolean(scene.pig)}
              pigPlaying={effectivePigPlaying}
              onPigPlay={() => {
                if (onPigPlayToggle) {
                  onPigPlayToggle();
                } else {
                  setPigPlaying((value) => !value);
                }
                if (!translucentPipe) setCutaway(true);
              }}
              pigRate={effectivePigRate}
              onPigRate={onPigRateCycle ?? cyclePigRate}
              onCapturePng={handleCapturePng}
              onReset={resetScene}
              reducedMotion={reducedMotion}
            />
          </div>

          <div className="flex flex-col gap-2">
            {scaleMode === "true_1_1" ? (
              <TelemetryHud11
                layout={layout}
                startKpM={scene.start_kp_m ?? 0}
                walkerDistanceM={walkerDistanceM}
                onWalkerChange={setWalkerDistanceM}
              />
            ) : null}

            <div className="flex flex-wrap items-end justify-between gap-2">
              <SceneLegend
                mode={colorMode}
                onModeChange={setColorMode}
                ranges={layout.ranges}
                sectionEntries={layout.sectionEntries}
              />
              <InspectBadge3D info={hoveredInspect} />
              {!isOverview ? (
                <SelectionCard
                  segment={selectedSegment}
                  equipment={selectedEquipment}
                  onClose={() => setSelectedId(null)}
                  onOpenSession={onOpenSession}
                />
              ) : null}
            </div>
          </div>
        </div>
      </div>

      {!hideDataTable ? (
        <div ref={tableWrapRef}>
          <details
            open={tableOpen}
            onToggle={(event) => setTableOpen(event.currentTarget.open)}
            className="group bg-[var(--surface)]"
          >
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 border-t border-[var(--border)] px-3.5 py-2.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] transition-colors hover:text-[var(--text)]">
              <span>Veri tablosu · segmentler ve ekipman ({scene.segments.length} kesit · {scene.equipment.length} ekipman)</span>
              <span aria-hidden className="transition-transform group-open:rotate-180">
                ▾
              </span>
            </summary>
            <SceneDataTable
              id={tableId}
              scene={scene}
              mode={colorMode}
              ranges={layout.ranges}
            />
          </details>
        </div>
      ) : null}
    </section>
  );
}
