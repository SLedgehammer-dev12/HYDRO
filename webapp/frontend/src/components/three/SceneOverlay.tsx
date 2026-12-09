import {
  Camera,
  Droplets,
  Eye,
  Layers,
  MapPin,
  Mountain,
  Navigation,
  Pause,
  Play,
  RotateCcw,
  Route,
  Ruler,
  Scissors,
  Tag,
  Thermometer,
} from "lucide-react";
import { formatKp } from "../../lib/kp";
import type {
  SceneData,
  SceneEquipment,
  SceneSegment,
} from "../../lib/scene";
import type { InspectedSegmentInfo } from "./PipeNetwork";
import type { TrenchMode } from "./terrain3d";
import {
  EQUIPMENT_LABEL,
  colorForSegment,
  formatDiameter,
  formatDistance,
  formatPressure,
  formatUtilization,
  legendGradient,
  numberFormat0,
  numberFormat1,
  percentFormat,
  statusMeta,
  type AxisMode,
  type CameraPreset,
  type ColorMode,
  type ScaleMode,
  type SceneLayout,
  type SceneRanges,
  type SceneViewMode,
  type SectionLegendEntry,
  type VerticalScaleMode,
} from "./sceneModel";

const PRESETS: Array<{ preset: CameraPreset; label: string; detailOnly?: boolean }> = [
  { preset: "overview", label: "Genel" },
  { preset: "trench", label: "Hendek Kesiti" },
  { preset: "profile", label: "Kot Profili" },
  { preset: "pig", label: "Pig", detailOnly: true },
  { preset: "equipment", label: "Vana/Pompa", detailOnly: true },
  { preset: "top", label: "Kuş Bakışı" },
];

const TRENCH_MODES: Array<{ value: TrenchMode; label: string }> = [
  { value: "open_trench", label: "Açık Hendek" },
  { value: "cutaway", label: "Geolojik Kesit" },
  { value: "xray", label: "X-Ray" },
];

const VERTICAL_SCALES: Array<{ value: VerticalScaleMode; label: string }> = [
  { value: "auto", label: "Oto" },
  { value: "1x", label: "1×" },
  { value: "2x", label: "2×" },
  { value: "4x", label: "4×" },
];

const BUTTON_BASE =
  "inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 text-xs font-semibold transition-colors " +
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500";

const BUTTON_IDLE =
  "border-slate-700/80 bg-slate-900/85 text-slate-100 hover:border-sky-400/70 hover:bg-slate-800";
const BUTTON_ACTIVE = "border-sky-400 bg-sky-500/20 text-sky-200 shadow-sm";

interface PresetToolbarProps {
  mode: SceneViewMode;
  preset: CameraPreset;
  onPreset: (preset: CameraPreset) => void;
  trenchMode: TrenchMode;
  onTrenchMode: (mode: TrenchMode) => void;
  scaleMode: ScaleMode;
  onScaleMode: (mode: ScaleMode) => void;
  verticalScale: VerticalScaleMode;
  onVerticalScale: (scale: VerticalScaleMode) => void;
  hasPlanCoords: boolean;
  axisMode: AxisMode;
  onAxisModeChange: (mode: AxisMode) => void;
  tourPlaying: boolean;
  onTourToggle: () => void;
  showTerrain: boolean;
  onToggleTerrain: () => void;
  showProbes: boolean;
  onToggleProbes: () => void;
  translucentPipe: boolean;
  onTranslucentPipe: () => void;
  cutaway: boolean;
  onCutaway: () => void;
  flow: boolean;
  onFlow: () => void;
  labels: boolean;
  onLabels: () => void;
  hasLandmarks: boolean;
  landmarksVisible: boolean;
  onLandmarks: () => void;
  hasPig: boolean;
  pigPlaying: boolean;
  onPigPlay: () => void;
  pigRate: number;
  onPigRate: () => void;
  onCapturePng: () => void;
  onReset: () => void;
  reducedMotion: boolean;
}

export function PresetToolbar({
  mode,
  preset,
  onPreset,
  trenchMode,
  onTrenchMode,
  scaleMode,
  onScaleMode,
  verticalScale,
  onVerticalScale,
  hasPlanCoords,
  axisMode,
  onAxisModeChange,
  tourPlaying,
  onTourToggle,
  showTerrain,
  onToggleTerrain,
  showProbes,
  onToggleProbes,
  translucentPipe,
  onTranslucentPipe,
  cutaway,
  onCutaway,
  flow,
  onFlow,
  labels,
  onLabels,
  hasLandmarks,
  landmarksVisible,
  onLandmarks,
  hasPig,
  pigPlaying,
  onPigPlay,
  pigRate,
  onPigRate,
  onCapturePng,
  onReset,
  reducedMotion,
}: PresetToolbarProps) {
  const isOverview = mode === "overview";
  const visiblePresets = PRESETS.filter((item) => !isOverview || !item.detailOnly);

  return (
    <div className="pointer-events-auto flex w-full max-w-full flex-col gap-1.5 rounded-xl border border-slate-700/80 bg-slate-950/90 p-2 text-slate-100 shadow-lg backdrop-blur-sm sm:w-auto sm:max-w-[calc(100vw-2rem)]">
      <div
        role="group"
        aria-label="Kamera ve ölçek ön ayarları"
        className="flex flex-wrap items-center gap-1"
      >
        <span className="hidden px-1 text-[10px] font-bold uppercase tracking-wider text-slate-400 sm:inline">
          Kamera
        </span>
        {visiblePresets.map((item) => (
          <button
            key={item.preset}
            type="button"
            aria-label={`Kamera ön ayarı: ${item.label}`}
            aria-pressed={preset === item.preset}
            className={`${BUTTON_BASE} ${preset === item.preset ? BUTTON_ACTIVE : BUTTON_IDLE}`}
            onClick={() => onPreset(item.preset)}
          >
            {item.label}
          </button>
        ))}

        <span className="ml-1 hidden px-1 text-[10px] font-bold uppercase tracking-wider text-slate-400 md:inline">
          Ölçek
        </span>
        <div role="group" aria-label="Ölçek modu" className="inline-flex gap-0.5">
          <button
            type="button"
            aria-pressed={scaleMode === "schematic"}
            className={`h-8 rounded-lg border px-2 text-xs font-semibold transition-colors ${
              scaleMode === "schematic" ? BUTTON_ACTIVE : BUTTON_IDLE
            }`}
            onClick={() => onScaleMode("schematic")}
          >
            Şematik
          </button>
          <button
            type="button"
            aria-pressed={scaleMode === "true_1_1"}
            className={`inline-flex h-8 items-center gap-1 rounded-lg border px-2 text-xs font-semibold transition-colors ${
              scaleMode === "true_1_1" ? BUTTON_ACTIVE : BUTTON_IDLE
            }`}
            onClick={() => onScaleMode("true_1_1")}
            title="1:1 Gerçek Ölçek KP Yürüyüşü"
          >
            <Ruler size={12} aria-hidden />
            1:1
          </button>
        </div>

        <div role="group" aria-label="Dikey kot ölçeği" className="inline-flex gap-0.5">
          {VERTICAL_SCALES.map((item) => (
            <button
              key={item.value}
              type="button"
              disabled={scaleMode === "true_1_1"}
              aria-label={`Dikey kot abartması: ${item.label}`}
              aria-pressed={scaleMode === "schematic" && verticalScale === item.value}
              className={`h-8 rounded-lg border px-2 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                scaleMode === "schematic" && verticalScale === item.value ? BUTTON_ACTIVE : BUTTON_IDLE
              }`}
              onClick={() => onVerticalScale(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1 border-t border-slate-800 pt-1.5">
        <div role="group" aria-label="Hendek kesit modu" className="inline-flex flex-wrap gap-1">
          {TRENCH_MODES.map((tm) => (
            <button
              key={tm.value}
              type="button"
              aria-pressed={trenchMode === tm.value}
              className={`${BUTTON_BASE} ${trenchMode === tm.value ? BUTTON_ACTIVE : BUTTON_IDLE}`}
              onClick={() => onTrenchMode(tm.value)}
            >
              <Layers size={12} aria-hidden />
              {tm.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          aria-pressed={showTerrain}
          className={`${BUTTON_BASE} ${showTerrain ? BUTTON_ACTIVE : BUTTON_IDLE}`}
          onClick={onToggleTerrain}
        >
          <Mountain size={12} aria-hidden />
          Arazi
        </button>

        <button
          type="button"
          aria-pressed={showProbes}
          className={`${BUTTON_BASE} ${showProbes ? BUTTON_ACTIVE : BUTTON_IDLE}`}
          onClick={onToggleProbes}
        >
          <Thermometer size={12} aria-hidden />
          Problar
        </button>

        {!isOverview ? (
          <>
            <button
              type="button"
              aria-label="Yarı saydam boru duvarını aç veya kapat"
              aria-pressed={translucentPipe}
              className={`${BUTTON_BASE} ${translucentPipe ? BUTTON_ACTIVE : BUTTON_IDLE}`}
              onClick={onTranslucentPipe}
            >
              <Eye size={13} aria-hidden />
              Saydam
            </button>
            <button
              type="button"
              aria-label="Kesit görünümünü aç veya kapat"
              aria-pressed={cutaway}
              className={`${BUTTON_BASE} ${cutaway ? BUTTON_ACTIVE : BUTTON_IDLE}`}
              onClick={onCutaway}
            >
              <Scissors size={13} aria-hidden />
              Kesit
            </button>
            <button
              type="button"
              aria-label="Akış animasyonunu aç veya kapat"
              aria-pressed={flow}
              className={`${BUTTON_BASE} ${flow ? BUTTON_ACTIVE : BUTTON_IDLE}`}
              onClick={onFlow}
            >
              <Droplets size={13} aria-hidden />
              Akış
            </button>
          </>
        ) : null}

        {hasLandmarks ? (
          <button
            type="button"
            aria-label="Pafta saha geçiş noktalarını aç veya kapat"
            aria-pressed={landmarksVisible}
            className={`${BUTTON_BASE} ${landmarksVisible ? BUTTON_ACTIVE : BUTTON_IDLE}`}
            onClick={onLandmarks}
          >
            <MapPin size={13} aria-hidden />
            Geçişler
          </button>
        ) : null}

        <button
          type="button"
          aria-label="Sahne etiketlerini aç veya kapat"
          aria-pressed={labels}
          className={`${BUTTON_BASE} ${labels ? BUTTON_ACTIVE : BUTTON_IDLE}`}
          onClick={onLabels}
        >
          <Tag size={13} aria-hidden />
          Etiket
        </button>

        {!isOverview && hasPig ? (
          <>
            <button
              type="button"
              aria-label={pigPlaying ? "Pig animasyonunu duraklat" : "Pig animasyonunu oynat"}
              aria-pressed={pigPlaying}
              disabled={reducedMotion}
              className={`${BUTTON_BASE} ${
                pigPlaying ? BUTTON_ACTIVE : BUTTON_IDLE
              } disabled:cursor-not-allowed disabled:opacity-50`}
              onClick={onPigPlay}
            >
              {pigPlaying ? <Pause size={13} aria-hidden /> : <Play size={13} aria-hidden />}
              Pig
            </button>
            <button
              type="button"
              aria-label={`Pig animasyon hızı: ${pigRate}×. Değiştirmek için tıkla.`}
              disabled={reducedMotion}
              className={`${BUTTON_BASE} ${BUTTON_IDLE} numeric disabled:cursor-not-allowed disabled:opacity-50`}
              onClick={onPigRate}
            >
              {pigRate}×
            </button>
          </>
        ) : null}

        {hasPlanCoords ? (
          <button
            type="button"
            aria-label={
              axisMode === "curved"
                ? "Düz eksen görünümüne geç"
                : "Yatay kurplu 3B eksen görünümüne geç"
            }
            aria-pressed={axisMode === "curved"}
            className={`${BUTTON_BASE} ${axisMode === "curved" ? BUTTON_ACTIVE : BUTTON_IDLE}`}
            onClick={() => onAxisModeChange(axisMode === "curved" ? "straight" : "curved")}
          >
            <Route size={13} aria-hidden />
            {axisMode === "curved" ? "3B Kurp" : "Düz Eksen"}
          </button>
        ) : null}

        <button
          type="button"
          aria-label={tourPlaying ? "Kamera turunu durdur" : "Hat boyunca kamera turunu başlat"}
          aria-pressed={tourPlaying}
          disabled={reducedMotion}
          className={`${BUTTON_BASE} ${
            tourPlaying ? BUTTON_ACTIVE : BUTTON_IDLE
          } disabled:cursor-not-allowed disabled:opacity-50`}
          onClick={onTourToggle}
        >
          <Navigation size={13} aria-hidden />
          {tourPlaying ? "Turu Durdur" : "Tur"}
        </button>

        <button
          type="button"
          aria-label="3D sahneyi PNG olarak indir"
          className={`${BUTTON_BASE} ${BUTTON_IDLE}`}
          onClick={onCapturePng}
        >
          <Camera size={13} aria-hidden />
          PNG
        </button>

        <button
          type="button"
          aria-label="Sahneyi sıfırla: kamera, kesit ve katmanlar varsayılana döner"
          className={`${BUTTON_BASE} ${BUTTON_IDLE}`}
          onClick={onReset}
        >
          <RotateCcw size={13} aria-hidden />
          Sıfırla
        </button>
      </div>
    </div>
  );
}

export function SectionFilterBar({
  sections,
  activeFilter,
  onSelectFilter,
}: {
  sections: SectionLegendEntry[];
  activeFilter: string;
  onSelectFilter: (key: string) => void;
}) {
  if (sections.length <= 1) return null;
  return (
    <div
      role="group"
      aria-label="Bölüm filtresi"
      className="pointer-events-auto flex max-w-full flex-wrap items-center gap-1.5 rounded-xl border border-slate-700/80 bg-slate-950/90 px-2.5 py-1.5 text-slate-100 shadow-lg"
    >
      <button
        type="button"
        aria-pressed={activeFilter === "all"}
        onClick={() => onSelectFilter("all")}
        className={`inline-flex h-7 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-semibold transition-colors ${
          activeFilter === "all" ? BUTTON_ACTIVE : BUTTON_IDLE
        }`}
      >
        Tümü ({sections.length})
      </button>
      {sections.map((sec) => {
        const active = activeFilter === sec.key;
        return (
          <button
            key={sec.key}
            type="button"
            aria-pressed={active}
            onClick={() => onSelectFilter(active ? "all" : sec.key)}
            className={`inline-flex h-7 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-semibold transition-colors ${
              active ? BUTTON_ACTIVE : BUTTON_IDLE
            }`}
          >
            <span
              className="inline-block h-2.5 w-2.5 rounded-full border border-white/40"
              style={{ backgroundColor: sec.color }}
              aria-hidden
            />
            <span className="max-w-[140px] truncate">{sec.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function TelemetryHud11({
  layout,
  startKpM,
  walkerDistanceM,
  onWalkerChange,
}: {
  layout: SceneLayout;
  startKpM: number;
  walkerDistanceM: number;
  onWalkerChange: (d: number) => void;
}) {
  const elev = layout.elevationAt(walkerDistanceM);
  const seg = layout.segmentAt(walkerDistanceM);
  const kpText = formatKp(startKpM + walkerDistanceM);

  return (
    <div className="telemetry-hud-1-1 pointer-events-auto flex flex-wrap items-center gap-3 rounded-xl px-3.5 py-2 shadow-lg">
      <span className="rounded-md bg-sky-500/20 px-2 py-0.5 font-mono text-xs font-bold text-sky-300">
        1:1 Gerçek Ölçek KP Yürüyüşü
      </span>
      <label className="flex min-w-[200px] flex-1 items-center gap-2 text-xs">
        <span className="font-mono font-semibold text-white">KP {kpText}</span>
        <input
          type="range"
          min={0}
          max={Math.max(10, Math.round(layout.totalLengthM))}
          step={Math.max(1, Math.round(layout.totalLengthM / 400))}
          value={Math.round(walkerDistanceM)}
          onChange={(e) => onWalkerChange(Number(e.target.value))}
          aria-label="1:1 KP konumu"
          className="h-1.5 flex-1 accent-sky-400"
        />
      </label>
      <div className="numeric flex flex-wrap items-center gap-3 text-xs text-slate-300">
        <span>
          Kot: <strong className="text-white">{numberFormat1.format(elev)} m</strong>
        </span>
        <span>
          Çap: <strong className="text-white">{numberFormat0.format(seg.segment.outside_diameter_mm)}×{numberFormat1.format(seg.segment.wall_thickness_mm)}</strong> mm
        </span>
      </div>
    </div>
  );
}

export function InspectBadge3D({ info }: { info: InspectedSegmentInfo | null }) {
  if (!info) return null;
  const { segment, color } = info;
  return (
    <div className="inspect-badge-3d pointer-events-none max-w-[300px] rounded-xl px-3 py-2 text-xs shadow-lg">
      <div className="flex items-center gap-2">
        <span
          className="h-2.5 w-2.5 shrink-0 rounded-full"
          style={{ backgroundColor: color }}
        />
        <span className="truncate font-bold text-white">
          {segment.section_no || segment.label}
        </span>
      </div>
      <div className="numeric mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-300">
        <span>{formatDistance(segment.start_m)} – {formatDistance(segment.end_m)}</span>
        <span>{formatPressure(segment.pressure_bar)}</span>
        <span>%SMYS: {formatUtilization(segment.utilization)}</span>
      </div>
    </div>
  );
}

interface SceneLegendProps {
  mode: ColorMode;
  onModeChange: (mode: ColorMode) => void;
  ranges: SceneRanges;
  sectionEntries?: SectionLegendEntry[];
}

export function SceneLegend({
  mode,
  onModeChange,
  ranges,
  sectionEntries = [],
}: SceneLegendProps) {
  const min =
    mode === "pressure"
      ? ranges.pressure.min
      : mode === "wall_thickness"
        ? ranges.wallThickness.min
        : 0;
  const max =
    mode === "pressure"
      ? ranges.pressure.max
      : mode === "wall_thickness"
        ? ranges.wallThickness.max
        : 1;
  const mid = (min + max) / 2;
  const format = (value: number) =>
    mode === "pressure"
      ? `${numberFormat1.format(value)} bar`
      : mode === "wall_thickness"
        ? `${numberFormat1.format(value)} mm`
        : percentFormat.format(value);

  return (
    <div className="pointer-events-auto w-[330px] max-w-full rounded-xl border border-slate-700/80 bg-slate-950/90 p-2.5 text-slate-100 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Renk Modu</span>
        <div role="group" aria-label="Renk modu" className="flex flex-wrap gap-1">
          {(
            [
              { key: "sections", label: "Bölümler", aria: "Bölümlere göre renklendir" },
              { key: "utilization", label: "%SMYS", aria: "Kullanım oranına göre renklendir" },
              { key: "pressure", label: "Basınç", aria: "Basınca göre renklendir" },
              { key: "wall_thickness", label: "Et Kal.", aria: "Et kalınlığına göre renklendir" },
            ] as const
          ).map((item) => (
            <button
              key={item.key}
              type="button"
              aria-label={item.aria}
              aria-pressed={mode === item.key}
              className={`rounded-md px-2 py-0.5 text-xs font-semibold transition-colors ${
                mode === item.key
                  ? "bg-sky-500/25 text-sky-200 ring-1 ring-sky-400/60"
                  : "text-slate-400 hover:text-white"
              }`}
              onClick={() => onModeChange(item.key)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {mode === "sections" && sectionEntries.length > 0 ? (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {sectionEntries.slice(0, 8).map((sec) => (
            <span
              key={sec.key}
              className="inline-flex items-center gap-1 rounded bg-slate-900 px-1.5 py-0.5 text-[10.5px] font-medium text-slate-200"
            >
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: sec.color }}
              />
              {sec.label}
            </span>
          ))}
        </div>
      ) : mode === "utilization" ? (
        <div className="smys-colorbar mt-2">
          <div className="smys-bar-track" />
          <div className="smys-bar-labels numeric">
            <span>&lt;50%</span>
            <span>70%</span>
            <span>85%</span>
            <span>95%</span>
            <span>100%</span>
            <span>&gt;100%</span>
          </div>
        </div>
      ) : (
        <>
          <div
            className="mt-2 h-2.5 rounded-full border border-slate-700"
            style={{ backgroundImage: legendGradient(mode) }}
            role="presentation"
          />
          <div className="numeric mt-1 flex justify-between text-[10px] text-slate-400">
            <span>{format(min)}</span>
            <span>{format(mid)}</span>
            <span>{format(max)}</span>
          </div>
        </>
      )}
    </div>
  );
}

interface SelectionCardProps {
  segment: SceneSegment | null;
  equipment: SceneEquipment | null;
  onClose: () => void;
  onOpenSession?: (sessionId: string) => void;
}

export function SelectionCard({ segment, equipment, onClose, onOpenSession }: SelectionCardProps) {
  if (!segment && !equipment) return null;
  const meta = statusMeta(segment?.status ?? equipment?.status);
  const title = segment?.label ?? equipment?.label ?? "";

  return (
    <div className="pointer-events-auto w-[264px] max-w-full rounded-xl border border-slate-700/80 bg-slate-950/92 p-3 text-slate-100 shadow-lg">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[10px] uppercase tracking-wider text-slate-400">
            {segment ? "Segment" : equipment ? EQUIPMENT_LABEL[equipment.type] : ""}
          </p>
          <p className="text-xs font-bold text-white">{title}</p>
        </div>
        <button
          type="button"
          aria-label="Seçimi kapat"
          className="-mr-1 -mt-1 grid h-6 w-6 place-items-center rounded text-slate-400 hover:bg-slate-800 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-sky-500"
          onClick={onClose}
        >
          ×
        </button>
      </div>

      {segment ? (
        <dl className="numeric mt-2 grid grid-cols-2 gap-x-2 gap-y-1 text-[11px]">
          <dt className="text-slate-400">İstasyon</dt>
          <dd className="text-right text-slate-100">
            {formatDistance(segment.start_m)} – {formatDistance(segment.end_m)}
          </dd>
          <dt className="text-slate-400">Kot</dt>
          <dd className="text-right text-slate-100">
            {numberFormat1.format(segment.start_elevation_m)} →{" "}
            {numberFormat1.format(segment.end_elevation_m)} m
          </dd>
          <dt className="text-slate-400">Basınç</dt>
          <dd className="text-right text-slate-100">{formatPressure(segment.pressure_bar)}</dd>
          <dt className="text-slate-400">%SMYS</dt>
          <dd className="text-right text-slate-100">{formatUtilization(segment.utilization)}</dd>
          {segment.grade ? (
            <>
              <dt className="text-slate-400">Kalite</dt>
              <dd className="truncate text-right text-slate-100" title={segment.grade}>
                {segment.grade}
              </dd>
            </>
          ) : null}
          {typeof segment.smys_mpa === "number" && Number.isFinite(segment.smys_mpa) ? (
            <>
              <dt className="text-slate-400">SMYS</dt>
              <dd className="text-right text-slate-100">
                {numberFormat1.format(segment.smys_mpa)} MPa
              </dd>
            </>
          ) : null}
          <dt className="col-span-2 mt-1 text-slate-400">{formatDiameter(segment)}</dt>
        </dl>
      ) : null}

      {equipment ? (
        <dl className="numeric mt-2 grid grid-cols-2 gap-x-2 gap-y-1 text-[11px]">
          <dt className="text-slate-400">İstasyon</dt>
          <dd className="text-right text-slate-100">{formatDistance(equipment.distance_m)}</dd>
          <dt className="text-slate-400">Kot</dt>
          <dd className="text-right text-slate-100">
            {numberFormat1.format(equipment.elevation_m)} m
          </dd>
        </dl>
      ) : null}

      <p className="mt-2 flex items-center gap-1.5 border-t border-slate-800 pt-1.5 text-[11px] text-slate-300">
        <span className={`inline-block h-2 w-2 rounded-full ${meta.dot}`} />
        {meta.label}
      </p>
      {segment?.session_id && onOpenSession ? (
        <button
          type="button"
          onClick={() => onOpenSession(segment.session_id!)}
          className="mt-2 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-400/60 bg-sky-500/20 px-2.5 py-1.5 text-xs font-semibold text-sky-200 transition-colors hover:bg-sky-500/30"
        >
          Bu Test Bölümünü Aç
        </button>
      ) : null}
    </div>
  );
}

interface SceneDataTableProps {
  id: string;
  scene: SceneData;
  mode: ColorMode;
  ranges: SceneRanges;
}

export function SceneDataTable({ id, scene, mode, ranges }: SceneDataTableProps) {
  return (
    <div className="border-t border-[var(--border)] bg-[var(--surface)]">
      <div className="max-h-[260px] overflow-auto">
        <table id={id} tabIndex={-1} className="w-full min-w-[760px] border-collapse text-left text-xs">
          <caption className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            Saha verisi (3D sahnenin erişilebilir alternatifi)
          </caption>
          <thead className="sticky top-0 bg-[var(--surface-2)] text-[11px] uppercase tracking-wide text-[var(--text-muted)]">
            <tr>
              <th scope="col" className="px-3 py-2 font-semibold">Segment</th>
              <th scope="col" className="px-3 py-2 font-semibold">İstasyon</th>
              <th scope="col" className="px-3 py-2 font-semibold">Kot (m)</th>
              <th scope="col" className="px-3 py-2 font-semibold">OD / WT (mm)</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">Basınç</th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">%SMYS</th>
              <th scope="col" className="px-3 py-2 font-semibold">Durum</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)] text-[var(--text)]">
            {scene.segments.map((segment, idx) => {
              const meta = statusMeta(segment.status);
              const swatch = colorForSegment(segment, mode, ranges, idx).getStyle();
              return (
                <tr key={segment.id} className="hover:bg-[var(--surface-2)]">
                  <th scope="row" className="px-3 py-2 font-medium">
                    <span
                      className="mr-1.5 inline-block h-2.5 w-2.5 rounded-sm align-middle"
                      style={{ backgroundColor: swatch }}
                    />
                    {segment.label}
                  </th>
                  <td className="numeric px-3 py-2">
                    {formatDistance(segment.start_m)} – {formatDistance(segment.end_m)}
                  </td>
                  <td className="numeric px-3 py-2">
                    {numberFormat1.format(segment.start_elevation_m)} →{" "}
                    {numberFormat1.format(segment.end_elevation_m)}
                  </td>
                  <td className="numeric px-3 py-2">
                    {numberFormat1.format(segment.outside_diameter_mm)} /{" "}
                    {numberFormat1.format(segment.wall_thickness_mm)}
                  </td>
                  <td className="numeric px-3 py-2 text-right">
                    {formatPressure(segment.pressure_bar)}
                  </td>
                  <td className="numeric px-3 py-2 text-right">
                    {formatUtilization(segment.utilization)}
                  </td>
                  <td className="px-3 py-2">
                    <span className="inline-flex items-center gap-1.5">
                      <span className={`inline-block h-2 w-2 rounded-full ${meta.dot}`} />
                      {meta.label}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {scene.equipment.length > 0 ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--border)] px-3 py-2 text-xs text-[var(--text-muted)]">
          <span className="font-semibold uppercase tracking-wider">Ekipman:</span>
          {scene.equipment.map((item) => (
            <span key={item.id} className="inline-flex items-center gap-1">
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: statusMeta(item.status).color }}
              />
              {item.label}
              <span className="numeric text-[var(--text-faint)]">· {formatDistance(item.distance_m)}</span>
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}
