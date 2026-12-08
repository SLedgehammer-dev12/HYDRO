import { useMemo } from "react";
import { AlertTriangle, CheckCircle2, Gauge } from "lucide-react";
import { Badge } from "../../components/ui/Badge";

export interface PipeMaterialParams {
  outside_diameter_mm: number | null;
  wall_thickness_mm: number | null;
  smys_mpa: number | null;
  material_grade: string;
  design_pressure_bar: number | null;
  default_location_class: number;
}

export const PIPE_INCH_PRESETS: Array<{ label: string; odMm: number }> = [
  { label: '8"', odMm: 219.1 },
  { label: '10"', odMm: 273.1 },
  { label: '12"', odMm: 323.9 },
  { label: '16"', odMm: 406.4 },
  { label: '20"', odMm: 508.0 },
  { label: '24"', odMm: 609.6 },
  { label: '30"', odMm: 762.0 },
  { label: '36"', odMm: 914.4 },
  { label: '40"', odMm: 1016.0 },
  { label: '48"', odMm: 1219.2 },
];

export const API_GRADE_PRESETS: Array<{ label: string; grade: string; smysMpa: number }> = [
  { label: "Gr.B", grade: "API 5L Gr.B", smysMpa: 245 },
  { label: "X42", grade: "API 5L X42", smysMpa: 290 },
  { label: "X52", grade: "API 5L X52", smysMpa: 359 },
  { label: "X60", grade: "API 5L X60", smysMpa: 415 },
  { label: "X65", grade: "API 5L X65", smysMpa: 450 },
  { label: "X70", grade: "API 5L X70", smysMpa: 485 },
  { label: "X80", grade: "API 5L X80", smysMpa: 555 },
];

interface PipeMaterialParamBarProps {
  value: PipeMaterialParams;
  onChange: (next: PipeMaterialParams) => void;
  smysLimitPct?: number;
  pressureMarginBar?: number;
  title?: string;
  compact?: boolean;
}

function parsePos(raw: string): number | null {
  const n = Number(raw.replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : null;
}

export function PipeMaterialParamBar({
  value,
  onChange,
  smysLimitPct = 100,
  pressureMarginBar = 0,
  title = "Boru & Malzeme Parametreleri (OCR Eksikse Manuel Giriş)",
  compact = false,
}: PipeMaterialParamBarProps) {
  const missingFields = useMemo(() => {
    const out: string[] = [];
    if (!value.outside_diameter_mm || value.outside_diameter_mm <= 0) out.push("Dış Çap (OD)");
    if (!value.wall_thickness_mm || value.wall_thickness_mm <= 0) out.push("Et Kalınlığı (WT)");
    if (!value.smys_mpa || value.smys_mpa <= 0) out.push("SMYS");
    if (!value.design_pressure_bar || value.design_pressure_bar <= 0) out.push("Tasarım Basıncı (Pd)");
    return out;
  }, [value]);

  const windowInfo = useMemo(() => {
    const { outside_diameter_mm: od, wall_thickness_mm: wt, smys_mpa: smys, design_pressure_bar: pd, default_location_class: cls } = value;
    if (!od || !wt || !smys || !pd || od <= 0 || wt <= 0 || smys <= 0 || pd <= 0) {
      return null;
    }
    const factor = cls >= 3 ? 1.5 : 1.25;
    const pMin = pd * factor;
    const p100 = ((2 * smys * wt) / od) * 10;
    const pAllow = Math.max(p100 * (smysLimitPct / 100) - pressureMarginBar, 0);
    const spanBar = pAllow - pMin;
    const dzMax = spanBar / 0.09806;
    const state =
      spanBar <= 0 ? "closed" : dzMax < 60 ? "narrow" : "open";
    return { factor, pMin, p100, pAllow, spanBar, dzMax, state };
  }, [value, smysLimitPct, pressureMarginBar]);

  const patch = (partial: Partial<PipeMaterialParams>) => onChange({ ...value, ...partial });

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 text-[var(--text)] shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Gauge className="h-4 w-4 text-[var(--primary)]" />
          <h4 className="text-sm font-semibold text-[var(--text)]">{title}</h4>
        </div>
        {missingFields.length > 0 ? (
          <Badge tone="warning">
            <AlertTriangle className="mr-1 inline h-3 w-3" />
            Eksik: {missingFields.join(", ")}
          </Badge>
        ) : (
          <Badge tone="pass">
            <CheckCircle2 className="mr-1 inline h-3 w-3" />
            Parametreler Tamam
          </Badge>
        )}
      </div>

      {/* Quick OD & Grade Presets */}
      {!compact && (
        <div className="mb-3 flex flex-wrap items-center gap-4 border-b border-[var(--border)] pb-3">
          <div className="flex flex-wrap items-center gap-1">
            <span className="mr-1 text-[11px] font-medium text-[var(--text-muted)]">Çap:</span>
            {PIPE_INCH_PRESETS.map((p) => {
              const active = value.outside_diameter_mm != null && Math.abs(value.outside_diameter_mm - p.odMm) < 0.5;
              return (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => patch({ outside_diameter_mm: p.odMm })}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                    active
                      ? "bg-sky-600 text-white"
                      : "border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text)] hover:bg-[var(--surface-3)]"
                  }`}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
          <div className="flex flex-wrap items-center gap-1">
            <span className="mr-1 text-[11px] font-medium text-[var(--text-muted)]">API 5L:</span>
            {API_GRADE_PRESETS.map((g) => {
              const active = value.smys_mpa != null && Math.abs(value.smys_mpa - g.smysMpa) < 1;
              return (
                <button
                  key={g.label}
                  type="button"
                  onClick={() => patch({ material_grade: g.grade, smys_mpa: g.smysMpa })}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                    active
                      ? "bg-teal-600 text-white"
                      : "border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text)] hover:bg-[var(--surface-3)]"
                  }`}
                >
                  {g.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Numeric & Select Inputs */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            Dış Çap OD (mm) {!value.outside_diameter_mm && <span className="text-amber-600">*</span>}
          </span>
          <input
            type="number"
            step="0.1"
            min="1"
            value={value.outside_diameter_mm ?? ""}
            placeholder="ör. 406.4"
            onChange={(e) => patch({ outside_diameter_mm: parsePos(e.target.value) })}
            className={`rounded-lg border px-2.5 py-1.5 text-xs font-mono text-[var(--text)] ${
              !value.outside_diameter_mm
                ? "border-amber-500 bg-amber-500/10"
                : "border-[var(--border)] bg-[var(--surface-2)]"
            }`}
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            Et Kalınlığı WT (mm) {!value.wall_thickness_mm && <span className="text-amber-600">*</span>}
          </span>
          <input
            type="number"
            step="0.01"
            min="0.5"
            value={value.wall_thickness_mm ?? ""}
            placeholder="ör. 6.40"
            onChange={(e) => patch({ wall_thickness_mm: parsePos(e.target.value) })}
            className={`rounded-lg border px-2.5 py-1.5 text-xs font-mono text-[var(--text)] ${
              !value.wall_thickness_mm
                ? "border-amber-500 bg-amber-500/10"
                : "border-[var(--border)] bg-[var(--surface-2)]"
            }`}
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            Malzeme Sınıfı
          </span>
          <input
            type="text"
            value={value.material_grade}
            placeholder="API 5L X60"
            onChange={(e) => patch({ material_grade: e.target.value })}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-xs text-[var(--text)]"
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            SMYS (MPa) {!value.smys_mpa && <span className="text-amber-600">*</span>}
          </span>
          <input
            type="number"
            step="1"
            min="100"
            value={value.smys_mpa ?? ""}
            placeholder="ör. 415"
            onChange={(e) => patch({ smys_mpa: parsePos(e.target.value) })}
            className={`rounded-lg border px-2.5 py-1.5 text-xs font-mono text-[var(--text)] ${
              !value.smys_mpa
                ? "border-amber-500 bg-amber-500/10"
                : "border-[var(--border)] bg-[var(--surface-2)]"
            }`}
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            Tasarım Basıncı Pd (bar) {!value.design_pressure_bar && <span className="text-amber-600">*</span>}
          </span>
          <input
            type="number"
            step="0.5"
            min="1"
            value={value.design_pressure_bar ?? ""}
            placeholder="ör. 75.0"
            onChange={(e) => patch({ design_pressure_bar: parsePos(e.target.value) })}
            className={`rounded-lg border px-2.5 py-1.5 text-xs font-mono text-[var(--text)] ${
              !value.design_pressure_bar
                ? "border-amber-500 bg-amber-500/10"
                : "border-[var(--border)] bg-[var(--surface-2)]"
            }`}
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[11px] font-medium text-[var(--text-muted)]">
            Lokasyon Sınıfı
          </span>
          <select
            value={value.default_location_class}
            onChange={(e) => patch({ default_location_class: Number(e.target.value) || 1 })}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-xs text-[var(--text)]"
          >
            <option value={1}>Class 1 (1.25×Pd)</option>
            <option value={2}>Class 2 (1.25×Pd)</option>
            <option value={3}>Class 3 (1.50×Pd)</option>
            <option value={4}>Class 4 (1.50×Pd)</option>
          </select>
        </label>
      </div>

      {/* Live Hydraulic Pressure Window Preview */}
      {windowInfo && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs">
          <div className="flex flex-wrap items-center gap-4 font-mono text-[var(--text)]">
            <span>
              <strong>Pmin:</strong> {windowInfo.pMin.toFixed(2)} bar ({windowInfo.factor}×Pd)
            </span>
            <span>
              <strong>%100 SMYS:</strong> {windowInfo.p100.toFixed(2)} bar
            </span>
            <span>
              <strong>İzin Verilen Üst:</strong> {windowInfo.pAllow.toFixed(2)} bar
            </span>
            <span>
              <strong>Maks. Kot Farkı (ΔZ):</strong>{" "}
              {windowInfo.dzMax > 0 ? `${windowInfo.dzMax.toFixed(1)} m` : "0 m (Kapalı)"}
            </span>
          </div>
          <Badge
            tone={
              windowInfo.state === "open"
                ? "pass"
                : windowInfo.state === "narrow"
                  ? "warning"
                  : "fail"
            }
          >
            {windowInfo.state === "open"
              ? "Basınç Penceresi Açık"
              : windowInfo.state === "narrow"
                ? "Dar Basınç Penceresi"
                : "Pencere Kapalı (Pmin ≥ Limit)"}
          </Badge>
        </div>
      )}
    </div>
  );
}
