import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Layers,
  Loader2,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { SectionCard } from "../../components/ui/Card";
import { EmptyState, InlineNotice } from "../../components/ui/State";
import {
  useCommitSectioning,
  useEvaluateSectioning,
  useOptimizeSectioning,
  useProjectMasterAlignment,
  useUpdateMasterAlignment,
} from "../../hooks/queries";
import type {
  HydraulicAuditPolicy,
  HydraulicPlanResult,
  HydraulicProfileData,
} from "../../lib/types";
import { InteractiveProfileChart } from "./InteractiveProfileChart";
import {
  PipeMaterialParamBar,
  type PipeMaterialParams,
} from "./PipeMaterialParamBar";

interface ProfilePointRow {
  kp_m: number;
  elevation_m: number;
}

interface WtSegRow {
  start_kp_m: number;
  end_kp_m: number;
  wall_thickness_mm: number;
}

interface ProfileSectionerPanelProps {
  projectId: string | null;
  projectName?: string;
  onCommitted?: () => void;
}

const DEFAULT_POLICY: HydraulicAuditPolicy = {
  max_length_m: 20000,
  max_volume_m3: 12500,
  smys_limit_pct: 100,
  pressure_margin_bar: 0,
  water_temp_c: 15,
  split_on_wt_change: false,
  split_on_class_change: false,
  split_at_stations: true,
  forbid_header_in_crossings: true,
  crossing_buffer_m: 25,
  isolate_crossings_as_pretest: false,
  locked_split_kps: [],
  water_source_preference_weight: 1,
  local_smys_check: false,
  penalize_steep_headers: true,
};

export function ProfileSectionerPanel({
  projectId,
  projectName = "",
  onCommitted,
}: ProfileSectionerPanelProps) {
  const masterQuery = useProjectMasterAlignment(projectId);
  const saveMasterMutation = useUpdateMasterAlignment();
  const optimizeMutation = useOptimizeSectioning();
  const evaluateMutation = useEvaluateSectioning();
  const commitMutation = useCommitSectioning();

  const [points, setPoints] = useState<ProfilePointRow[]>([]);
  const [wtSegments, setWtSegments] = useState<WtSegRow[]>([]);
  const [pipeParams, setPipeParams] = useState<PipeMaterialParams>({
    outside_diameter_mm: 406.4,
    wall_thickness_mm: 6.4,
    smys_mpa: 415,
    material_grade: "API 5L X60",
    design_pressure_bar: 75,
    default_location_class: 1,
  });
  const [policy, setPolicy] = useState<HydraulicAuditPolicy>(DEFAULT_POLICY);
  const [previewProfile, setPreviewProfile] = useState<HydraulicProfileData | null>(null);
  const [previewPlan, setPreviewPlan] = useState<HydraulicPlanResult | null>(null);
  const [selectedSectionNo, setSelectedSectionNo] = useState<number | null>(null);
  const [editTab, setEditTab] = useState<"points" | "wt">("points");

  useEffect(() => {
    const data = masterQuery.data;
    if (!data) return;
    const ma = (data.master_alignment || {}) as Record<string, unknown>;
    const rawPts = (ma.profile_points as Array<Record<string, unknown>> | undefined) ?? [];
    setPoints(
      rawPts
        .map((p) => ({
          kp_m: Number(p.kp_m ?? p.station_m ?? 0),
          elevation_m: Number(p.elevation_m ?? p.ground_elev_m ?? 0),
        }))
        .filter((p) => Number.isFinite(p.kp_m) && Number.isFinite(p.elevation_m)),
    );
    const rawWt = (ma.wt_segments as Array<Record<string, unknown>> | undefined) ?? [];
    setWtSegments(
      rawWt
        .map((w) => ({
          start_kp_m: Number(w.start_kp_m ?? 0),
          end_kp_m: Number(w.end_kp_m ?? 0),
          wall_thickness_mm: Number(w.wall_thickness_mm ?? 0),
        }))
        .filter((w) => w.wall_thickness_mm > 0 && w.end_kp_m >= w.start_kp_m),
    );
    const pm = (ma.pipe_meta as Record<string, unknown> | undefined) ?? {};
    setPipeParams({
      outside_diameter_mm: pm.outside_diameter_mm ? Number(pm.outside_diameter_mm) : null,
      wall_thickness_mm: pm.wall_thickness_mm ? Number(pm.wall_thickness_mm) : null,
      smys_mpa: pm.smys_mpa ? Number(pm.smys_mpa) : null,
      material_grade: String(pm.material_grade ?? ""),
      design_pressure_bar: pm.design_pressure_bar ? Number(pm.design_pressure_bar) : null,
      default_location_class: Number(pm.default_location_class ?? 1) || 1,
    });
    if (data.sectioning_policy) {
      setPolicy({ ...DEFAULT_POLICY, ...data.sectioning_policy });
    }
  }, [masterQuery.data?.project_id, masterQuery.data?.has_master_alignment]);

  if (!projectId) {
    return (
      <EmptyState
        title="Proje Seçilmedi"
        description="Profil oluşturma ve otomatik bölümleme için önce bir proje seçin."
      />
    );
  }

  function buildAlignmentPayload() {
    return {
      profile_points: [...points].sort((a, b) => a.kp_m - b.kp_m),
      wt_segments: wtSegments,
      pipe_meta: {
        outside_diameter_mm: pipeParams.outside_diameter_mm,
        wall_thickness_mm: pipeParams.wall_thickness_mm,
        smys_mpa: pipeParams.smys_mpa,
        material_grade: pipeParams.material_grade,
        design_pressure_bar: pipeParams.design_pressure_bar,
        default_location_class: pipeParams.default_location_class,
      },
      source_files: ["profil_studyosu"],
    };
  }

  function handleCreateStarterProfile() {
    setPoints([
      { kp_m: 0, elevation_m: 1000 },
      { kp_m: 2500, elevation_m: 1180 },
      { kp_m: 5000, elevation_m: 1050 },
    ]);
    setPipeParams({
      outside_diameter_mm: pipeParams.outside_diameter_mm ?? 406.4,
      wall_thickness_mm: pipeParams.wall_thickness_mm ?? 6.4,
      smys_mpa: pipeParams.smys_mpa ?? 415,
      material_grade: pipeParams.material_grade || "API 5L X60",
      design_pressure_bar: pipeParams.design_pressure_bar ?? 75,
      default_location_class: pipeParams.default_location_class || 1,
    });
  }

  function handleSaveAlignment() {
    if (!projectId) return;
    saveMasterMutation.mutate({ projectId, payload: buildAlignmentPayload() });
  }

  function handleOptimize(overridePolicy?: HydraulicAuditPolicy) {
    if (!projectId) return;
    const activePolicy = overridePolicy ?? policy;
    optimizeMutation.mutate(
      {
        projectId,
        alignment_override: buildAlignmentPayload(),
        policy: activePolicy,
      },
      {
        onSuccess: (res) => {
          setPreviewProfile(res.profile);
          setPreviewPlan(res.plan);
        },
      },
    );
  }

  function handleEvaluateSplits(interiorSplits: number[], nextLocked?: number[]) {
    if (!projectId) return;
    const nextPolicy = nextLocked ? { ...policy, locked_split_kps: nextLocked } : policy;
    if (nextLocked) setPolicy(nextPolicy);
    evaluateMutation.mutate(
      {
        projectId,
        split_kps: interiorSplits,
        alignment_override: buildAlignmentPayload(),
        policy: nextPolicy,
      },
      {
        onSuccess: (res) => {
          setPreviewProfile(res.profile);
          setPreviewPlan(res.plan);
        },
      },
    );
  }

  function handleCommitSections() {
    if (!projectId || !previewPlan) return;
    commitMutation.mutate(
      {
        projectId,
        split_kps: previewPlan.split_kps.slice(1, -1),
        alignment_override: buildAlignmentPayload(),
        policy,
      },
      {
        onSuccess: () => onCommitted?.(),
      },
    );
  }

  return (
    <div className="space-y-4">
      <PipeMaterialParamBar
        value={pipeParams}
        onChange={setPipeParams}
        smysLimitPct={policy.smys_limit_pct}
        pressureMarginBar={policy.pressure_margin_bar}
        title={`Profil Oluşturma & Hat Parametreleri${projectName ? ` — ${projectName}` : ""}`}
      />

      <SectionCard
        title="Ana Güzergâh Profili & Otomatik Bölümleme (DP Optimizer)"
        description="Kayıtlı Ana Güzergâhı düzenleyin veya sıfırdan manuel profil oluşturup NGTL 5007 DP motoruyla optimum test bölümlerini üretin."
        icon={Layers}
        action={
          <div className="flex flex-wrap items-center gap-2">
            {points.length < 2 && (
              <Button size="sm" variant="ghost" icon={<Plus size={13} />} onClick={handleCreateStarterProfile}>
                Sıfırdan Manuel Profil Oluştur
              </Button>
            )}
            <Button
              size="sm"
              variant="ghost"
              icon={saveMasterMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
              disabled={points.length < 2 || saveMasterMutation.isPending}
              onClick={handleSaveAlignment}
            >
              Ana Güzergâhı Kaydet
            </Button>
            <Button
              size="sm"
              variant="primary"
              icon={optimizeMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
              disabled={points.length < 2 || optimizeMutation.isPending}
              onClick={() => handleOptimize()}
            >
              {optimizeMutation.isPending ? "Hesaplanıyor..." : "Bölümleri Otomatik Oluştur (DP)"}
            </Button>
          </div>
        }
      >
        {/* Policy checkboxes & numeric limits */}
        <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Maks. Uzunluk (m)</span>
            <input
              type="number"
              value={policy.max_length_m}
              onChange={(e) => setPolicy((p) => ({ ...p, max_length_m: Number(e.target.value) || 20000 }))}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Maks. Hacim (m³)</span>
            <input
              type="number"
              value={policy.max_volume_m3}
              onChange={(e) => setPolicy((p) => ({ ...p, max_volume_m3: Number(e.target.value) || 12500 }))}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">%SMYS Limiti</span>
            <input
              type="number"
              min={50}
              max={100}
              value={policy.smys_limit_pct}
              onChange={(e) => setPolicy((p) => ({ ...p, smys_limit_pct: Number(e.target.value) || 100 }))}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex items-center gap-1.5 self-end pb-1.5 text-xs">
            <input
              type="checkbox"
              checked={policy.split_on_wt_change}
              onChange={(e) => setPolicy((p) => ({ ...p, split_on_wt_change: e.target.checked }))}
            />
            WT Değişiminde Böl
          </label>
          <label className="flex items-center gap-1.5 self-end pb-1.5 text-xs">
            <input
              type="checkbox"
              checked={policy.forbid_header_in_crossings}
              onChange={(e) => setPolicy((p) => ({ ...p, forbid_header_in_crossings: e.target.checked }))}
            />
            Geçişte Başlık Yasak
          </label>
          <label className="flex items-center gap-1.5 self-end pb-1.5 text-xs">
            <input
              type="checkbox"
              checked={policy.local_smys_check}
              onChange={(e) => setPolicy((p) => ({ ...p, local_smys_check: e.target.checked }))}
            />
            Yerel KP SMYS
          </label>
        </div>

        {/* Sub-tabs for KP–Kot & WT Segments */}
        <div className="mb-2 flex items-center gap-2 border-b border-slate-200 pb-2 dark:border-slate-700">
          <button
            type="button"
            onClick={() => setEditTab("points")}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              editTab === "points"
                ? "bg-sky-600 text-white"
                : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            KP–Kot Noktaları ({points.length})
          </button>
          <button
            type="button"
            onClick={() => setEditTab("wt")}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              editTab === "wt"
                ? "bg-sky-600 text-white"
                : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            Et Kalınlığı Segmentleri ({wtSegments.length})
          </button>
        </div>

        {editTab === "points" ? (
          <div className="space-y-2">
            <div className="max-h-52 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800">
                  <tr>
                    <th className="p-2">KP (m)</th>
                    <th className="p-2">Kot (m)</th>
                    <th className="w-10 p-2" />
                  </tr>
                </thead>
                <tbody>
                  {points.slice(0, 120).map((pt, idx) => (
                    <tr key={idx} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="p-1.5">
                        <input
                          type="number"
                          value={pt.kp_m}
                          onChange={(e) =>
                            setPoints((prev) =>
                              prev.map((row, i) => (i === idx ? { ...row, kp_m: Number(e.target.value) } : row)),
                            )
                          }
                          className="w-28 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[var(--text)]"
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          type="number"
                          step="0.1"
                          value={pt.elevation_m}
                          onChange={(e) =>
                            setPoints((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, elevation_m: Number(e.target.value) } : row,
                              ),
                            )
                          }
                          className="w-28 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[var(--text)]"
                        />
                      </td>
                      <td className="p-1.5">
                        <button
                          type="button"
                          onClick={() => setPoints((prev) => prev.filter((_, i) => i !== idx))}
                          className="text-rose-500 hover:text-rose-700"
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Button
              size="sm"
              variant="ghost"
              icon={<Plus size={12} />}
              onClick={() => {
                const last = points[points.length - 1];
                setPoints((prev) => [
                  ...prev,
                  { kp_m: (last?.kp_m ?? 0) + 1000, elevation_m: last?.elevation_m ?? 1000 },
                ]);
              }}
            >
              KP–Kot Noktası Ekle
            </Button>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="max-h-52 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800">
                  <tr>
                    <th className="p-2">Başlangıç KP (m)</th>
                    <th className="p-2">Bitiş KP (m)</th>
                    <th className="p-2">Et Kalınlığı (mm)</th>
                    <th className="w-10 p-2" />
                  </tr>
                </thead>
                <tbody>
                  {wtSegments.map((seg, idx) => (
                    <tr key={idx} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="p-1.5">
                        <input
                          type="number"
                          value={seg.start_kp_m}
                          onChange={(e) =>
                            setWtSegments((prev) =>
                              prev.map((row, i) => (i === idx ? { ...row, start_kp_m: Number(e.target.value) } : row)),
                            )
                          }
                          className="w-28 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[var(--text)]"
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          type="number"
                          value={seg.end_kp_m}
                          onChange={(e) =>
                            setWtSegments((prev) =>
                              prev.map((row, i) => (i === idx ? { ...row, end_kp_m: Number(e.target.value) } : row)),
                            )
                          }
                          className="w-28 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[var(--text)]"
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          type="number"
                          step="0.01"
                          value={seg.wall_thickness_mm}
                          onChange={(e) =>
                            setWtSegments((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, wall_thickness_mm: Number(e.target.value) } : row,
                              ),
                            )
                          }
                          className="w-24 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[var(--text)]"
                        />
                      </td>
                      <td className="p-1.5">
                        <button
                          type="button"
                          onClick={() => setWtSegments((prev) => prev.filter((_, i) => i !== idx))}
                          className="text-rose-500 hover:text-rose-700"
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Button
              size="sm"
              variant="ghost"
              icon={<Plus size={12} />}
              onClick={() => {
                const start = wtSegments[wtSegments.length - 1]?.end_kp_m ?? (points[0]?.kp_m ?? 0);
                const end = points[points.length - 1]?.kp_m ?? start + 5000;
                setWtSegments((prev) => [
                  ...prev,
                  { start_kp_m: start, end_kp_m: Math.max(end, start + 100), wall_thickness_mm: pipeParams.wall_thickness_mm ?? 6.4 },
                ]);
              }}
            >
              Et Kalınlığı Segmenti Ekle
            </Button>
          </div>
        )}
      </SectionCard>

      {optimizeMutation.data?.status === "incomplete_inputs" && (
        <InlineNotice tone="warning" title="Eksik Profil / Boru Parametreleri">
          Otomatik bölümleme için şu alanlar gereklidir: {optimizeMutation.data.missing_fields.join(", ")}
        </InlineNotice>
      )}

      {previewProfile && previewPlan && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-[var(--text)]">
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <Badge tone={previewPlan.feasible_all ? "pass" : "fail"}>
                {previewPlan.feasible_all ? "TÜM BÖLÜMLER UYGUN" : "AŞIM VAR"}
              </Badge>
              <span className="font-mono">
                <strong>{previewPlan.section_count}</strong> bölüm · {(previewPlan.total_length_m / 1000).toFixed(2)} km ·{" "}
                {previewPlan.total_volume_m3.toFixed(1)} m³ (Net: {previewPlan.net_water_demand_m3.toFixed(1)} m³)
              </span>
            </div>
            <Button
              size="md"
              variant="primary"
              icon={commitMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
              disabled={commitMutation.isPending}
              onClick={handleCommitSections}
            >
              {commitMutation.isPending
                ? "Kaydediliyor..."
                : `${previewPlan.section_count} Bölümü Projeye Kaydet & Hidrolik Kontrolü Çalıştır`}
            </Button>
          </div>

          <InteractiveProfileChart
            profile={previewProfile}
            plan={previewPlan}
            selectedSectionNo={selectedSectionNo}
            onSelectSection={setSelectedSectionNo}
            editableSplits
            onCommitSplits={(nextSplits) => handleEvaluateSplits(nextSplits)}
            onToggleLock={(kp) => {
              const exists = policy.locked_split_kps.some((lk) => Math.abs(lk - kp) <= 1.5);
              const nextLocked = exists
                ? policy.locked_split_kps.filter((lk) => Math.abs(lk - kp) > 1.5)
                : [...policy.locked_split_kps, kp];
              handleEvaluateSplits(previewPlan.split_kps.slice(1, -1), nextLocked);
            }}
            onRemoveSplit={(kp) => {
              const next = previewPlan.split_kps.slice(1, -1).filter((s) => Math.abs(s - kp) > 1.5);
              handleEvaluateSplits(next);
            }}
            onAddSplitAtKp={(kp) => {
              const next = [...previewPlan.split_kps.slice(1, -1), kp].sort((a, b) => a - b);
              const nextLocked = [...policy.locked_split_kps, kp];
              handleEvaluateSplits(next, nextLocked);
            }}
          />
        </div>
      )}
    </div>
  );
}
