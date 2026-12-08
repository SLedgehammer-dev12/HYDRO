import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileSpreadsheet,
  FileText,
  Layers,
  Loader2,
  Map as MapIcon,
  RefreshCw,
} from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { KpiCard, SectionCard } from "../../components/ui/Card";
import { EmptyState, InlineNotice } from "../../components/ui/State";
import {
  useEvaluateHydraulicAudit,
  useProjectHydraulicAudit,
} from "../../hooks/queries";
import { api } from "../../lib/api";
import { useAppStore } from "../../store/useAppStore";
import type { HydraulicAuditPolicy } from "../../lib/types";
import { InteractiveProfileChart } from "./InteractiveProfileChart";
import {
  PipeMaterialParamBar,
  type PipeMaterialParams,
} from "./PipeMaterialParamBar";

interface HydraulicAuditPanelProps {
  projectId: string | null;
  projectName?: string;
  clientName?: string;
  contractorName?: string;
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

export function HydraulicAuditPanel({
  projectId,
  projectName = "",
  clientName = "BOTAŞ",
  contractorName = "",
}: HydraulicAuditPanelProps) {
  const pushToast = useAppStore((s) => s.pushToast);
  const auditQuery = useProjectHydraulicAudit(projectId);
  const evaluateMutation = useEvaluateHydraulicAudit();

  const [policy, setPolicy] = useState<HydraulicAuditPolicy>(DEFAULT_POLICY);
  const [pipeParams, setPipeParams] = useState<PipeMaterialParams>({
    outside_diameter_mm: null,
    wall_thickness_mm: null,
    smys_mpa: null,
    material_grade: "",
    design_pressure_bar: null,
    default_location_class: 1,
  });
  const [stale, setStale] = useState(false);
  const [expandedNo, setExpandedNo] = useState<number | null>(null);
  const [selectedSectionNo, setSelectedSectionNo] = useState<number | null>(null);
  const [exportBusy, setExportBusy] = useState<"pdf" | "overview" | "xlsx" | null>(null);

  const [reportMeta, setReportMeta] = useState({
    contractor_name: contractorName,
    client_name: clientName || "BOTAŞ",
    document_title: "HİDROSTATİK TEST HİDROLİK KONTROL RAPORU",
    revision: "Rev.0",
    report_date: new Date().toISOString().slice(0, 10),
  });

  const audit = auditQuery.data;

  useEffect(() => {
    if (!audit) return;
    if (audit.policy) setPolicy({ ...DEFAULT_POLICY, ...audit.policy });
    if (audit.pipe_spec) {
      setPipeParams({
        outside_diameter_mm: audit.pipe_spec.od_mm ?? null,
        wall_thickness_mm: audit.pipe_spec.default_wall_thickness_mm ?? null,
        smys_mpa: audit.pipe_spec.smys_mpa ?? null,
        material_grade: audit.pipe_spec.material_grade ?? "",
        design_pressure_bar: audit.pipe_spec.design_pressure_bar ?? null,
        default_location_class: audit.pipe_spec.default_location_class ?? 1,
      });
    }
    setStale(false);
  }, [audit?.evaluated_at, audit?.project_id]);

  const peakSmys = useMemo(() => {
    const secs = audit?.plan?.sections ?? [];
    return secs.length ? Math.max(...secs.map((s) => s.smys_utilization_pct)) : 0;
  }, [audit?.plan?.sections]);

  const passFail = useMemo(() => {
    const secs = audit?.plan?.sections ?? [];
    const pass = secs.filter((s) => s.feasible).length;
    return { pass, fail: secs.length - pass };
  }, [audit?.plan?.sections]);

  if (!projectId) {
    return (
      <EmptyState
        title="Proje Seçilmedi"
        description="Hidrolik kontrol hesabı ve kurumsal raporlama için önce bir proje seçin."
      />
    );
  }

  function handleCalculate() {
    if (!projectId) return;
    const pipeOverride: Record<string, unknown> = {};
    if (pipeParams.outside_diameter_mm) pipeOverride.od_mm = pipeParams.outside_diameter_mm;
    if (pipeParams.wall_thickness_mm) pipeOverride.default_wall_thickness_mm = pipeParams.wall_thickness_mm;
    if (pipeParams.smys_mpa) pipeOverride.smys_mpa = pipeParams.smys_mpa;
    if (pipeParams.material_grade) pipeOverride.material_grade = pipeParams.material_grade;
    if (pipeParams.design_pressure_bar) pipeOverride.design_pressure_bar = pipeParams.design_pressure_bar;
    pipeOverride.default_location_class = pipeParams.default_location_class;

    evaluateMutation.mutate(
      {
        projectId,
        policy,
        pipe_override: pipeOverride,
        persist: true,
      },
      {
        onSuccess: () => setStale(false),
      },
    );
  }

  async function handleExport(kind: "pdf" | "overview" | "xlsx") {
    if (!projectId) return;
    setExportBusy(kind);
    try {
      const payload = { ...reportMeta };
      const dl =
        kind === "pdf"
          ? await api.exportHydraulicDetailedPdf(projectId, payload)
          : kind === "overview"
            ? await api.exportHydraulicOverviewPdf(projectId, payload)
            : await api.exportHydraulicExcel(projectId, payload);
      const url = URL.createObjectURL(dl.blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = dl.filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      pushToast("error", "Rapor oluşturulamadı", err instanceof Error ? err.message : "Bilinmeyen hata");
    } finally {
      setExportBusy(null);
    }
  }

  const plan = audit?.plan;
  const profile = audit?.profile;

  return (
    <div className="space-y-4">
      <PipeMaterialParamBar
        value={pipeParams}
        onChange={(next) => {
          setPipeParams(next);
          setStale(true);
        }}
        smysLimitPct={policy.smys_limit_pct}
        pressureMarginBar={policy.pressure_margin_bar}
        title={`Hat & Boru Parametreleri${projectName ? ` — ${projectName}` : ""} (Eksik OCR Alanlarını Doldurun)`}
      />

      {/* NGTL 5007 Policy & Calculate Action */}
      <SectionCard
        title="NGTL 5007 Hidrolik Kontrol Politikası"
        description="SMYS üst limiti, basınç marjı, su sıcaklığı ve yerel KP kontrolünü ayarlayıp tüm test bölümleri için hidrolik hesabı çalıştırın."
        icon={Calculator}
        action={
          <Button
            size="md"
            variant="primary"
            icon={
              evaluateMutation.isPending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Calculator size={14} />
              )
            }
            disabled={evaluateMutation.isPending}
            onClick={handleCalculate}
          >
            {evaluateMutation.isPending ? "Hesaplanıyor..." : "Hidrolik Kontrolü Hesapla"}
          </Button>
        }
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">%SMYS Üst Limiti (%)</span>
            <input
              type="number"
              min={50}
              max={100}
              step={1}
              value={policy.smys_limit_pct}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, smys_limit_pct: Number(e.target.value) || 100 }));
                setStale(true);
              }}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Basınç Marjı (bar)</span>
            <input
              type="number"
              min={0}
              step={0.5}
              value={policy.pressure_margin_bar}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, pressure_margin_bar: Math.max(0, Number(e.target.value) || 0) }));
                setStale(true);
              }}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Su Sıcaklığı (°C)</span>
            <input
              type="number"
              min={0}
              max={40}
              step={1}
              value={policy.water_temp_c}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, water_temp_c: Number(e.target.value) || 15 }));
                setStale(true);
              }}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Maks. Uzunluk (m)</span>
            <input
              type="number"
              min={1000}
              step={500}
              value={policy.max_length_m}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, max_length_m: Number(e.target.value) || 20000 }));
                setStale(true);
              }}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[var(--text-muted)]">Maks. Hacim (m³)</span>
            <input
              type="number"
              min={500}
              step={500}
              value={policy.max_volume_m3}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, max_volume_m3: Number(e.target.value) || 12500 }));
                setStale(true);
              }}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[var(--text)]"
            />
          </label>
          <label className="flex items-center gap-2 self-end pb-2 text-xs text-[var(--text)]">
            <input
              type="checkbox"
              checked={policy.local_smys_check}
              onChange={(e) => {
                setPolicy((p) => ({ ...p, local_smys_check: e.target.checked }));
                setStale(true);
              }}
            />
            Yerel KP SMYS Kontrolü
          </label>
        </div>

        {stale && (
          <div className="mt-3">
            <InlineNotice tone="warning" title="Parametreler Değişti — Yeniden Hesaplama Gerekli">
              Güncel parametrelerle sonuçları yenilemek için <strong>Hidrolik Kontrolü Hesapla</strong> butonuna tıklayın.
            </InlineNotice>
          </div>
        )}
      </SectionCard>

      {audit?.missing_sections && audit.missing_sections.length > 0 && (
        <InlineNotice tone="warning" title="Eksik Girdili Test Bölümleri">
          <ul className="list-disc pl-4 text-xs">
            {audit.missing_sections.map((m) => (
              <li key={m.session_id}>
                <strong>{m.section_name}:</strong> Eksik alanlar — {m.missing_fields.join(", ")}
              </li>
            ))}
          </ul>
        </InlineNotice>
      )}

      {plan && profile ? (
        <>
          {/* 5 KPI Cards */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <KpiCard label="Test Bölümü" value={String(plan.section_count)} unit="bölüm" icon={Layers} />
            <KpiCard
              label="Uygun / Aşım"
              value={`${passFail.pass} / ${passFail.fail}`}
              icon={passFail.fail === 0 ? CheckCircle2 : AlertTriangle}
              tone={passFail.fail === 0 ? "pass" : "fail"}
            />
            <KpiCard
              label="Toplam Uzunluk"
              value={(plan.total_length_m / 1000).toFixed(2)}
              unit="km"
              icon={MapIcon}
            />
            <KpiCard
              label="Toplam / Net Su"
              value={plan.total_volume_m3.toFixed(0)}
              unit="m³"
              hint={`Net: ${plan.net_water_demand_m3.toFixed(0)} m³ (Kaskad: ${plan.cascade_reusable_m3.toFixed(0)} m³)`}
              icon={RefreshCw}
            />
            <KpiCard
              label="Tepe %SMYS"
              value={`%${peakSmys.toFixed(1)}`}
              tone={peakSmys <= policy.smys_limit_pct ? "pass" : "fail"}
              icon={Calculator}
            />
          </div>

          {/* 2D Elevation + Hydrostatic Pressure Envelope */}
          <InteractiveProfileChart
            profile={profile}
            plan={plan}
            selectedSectionNo={selectedSectionNo}
            onSelectSection={setSelectedSectionNo}
          />

          {/* 16-Column Hydraulic Results Table */}
          <SectionCard
            title="Test Bölümleri Hidrolik Hesap Tablosu (NGTL 5007)"
            description="Satıra tıklayarak ihlal detaylarını ve saha parametrelerini (1.33×Pmax, Vp, dP/dT, %0.2 akma hacmi, sıcaklık probları) inceleyin."
            icon={Layers}
          >
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-600 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300">
                    <th className="p-2" />
                    <th className="p-2">Bölüm</th>
                    <th className="p-2">KP Aralığı</th>
                    <th className="p-2 text-right">L (m)</th>
                    <th className="p-2 text-right">V (m³)</th>
                    <th className="p-2 text-right">ΔH (m)</th>
                    <th className="p-2 text-right">Pmin (bar)</th>
                    <th className="p-2 text-right">Pmax (bar)</th>
                    <th className="p-2 text-right">Limit (bar)</th>
                    <th className="p-2 text-right">WT (mm)</th>
                    <th className="p-2 text-right">%SMYS</th>
                    <th className="p-2 text-right">σmax (MPa)</th>
                    <th className="p-2 text-right">Vp (m³/bar)</th>
                    <th className="p-2 text-right">dP/dT</th>
                    <th className="p-2 text-right">Prob</th>
                    <th className="p-2 text-center">Durum</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.sections.map((s) => {
                    const isOpen = expandedNo === s.section_no;
                    return (
                      <>
                        <tr
                          key={s.section_no}
                          onClick={() => {
                            setExpandedNo(isOpen ? null : s.section_no);
                            setSelectedSectionNo(s.section_no);
                          }}
                          className={`cursor-pointer border-b border-slate-100 hover:bg-sky-50/50 dark:border-slate-800 dark:hover:bg-slate-800/40 ${
                            selectedSectionNo === s.section_no ? "bg-sky-50/70 dark:bg-sky-950/30" : ""
                          }`}
                        >
                          <td className="p-2 text-slate-400">
                            {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                          </td>
                          <td className="p-2 font-semibold">{s.section_name || s.label}</td>
                          <td className="p-2 font-mono">{s.start_kp_formatted} – {s.end_kp_formatted}</td>
                          <td className="p-2 text-right font-mono">{s.length_m.toLocaleString("tr-TR")}</td>
                          <td className="p-2 text-right font-mono">{s.volume_m3.toFixed(1)}</td>
                          <td className="p-2 text-right font-mono">{(s.max_elevation_m - s.min_elevation_m).toFixed(1)}</td>
                          <td className="p-2 text-right font-mono">{s.p_min_bar.toFixed(2)}</td>
                          <td className="p-2 text-right font-mono font-semibold">{s.p_max_bar.toFixed(2)}</td>
                          <td className="p-2 text-right font-mono">{s.allowable_p_max_bar.toFixed(2)}</td>
                          <td className="p-2 text-right font-mono">{s.limiting_wt_mm.toFixed(2)}</td>
                          <td className="p-2 text-right font-mono font-semibold">%{s.smys_utilization_pct.toFixed(1)}</td>
                          <td className="p-2 text-right font-mono">{s.hoop_stress_max_mpa.toFixed(1)}</td>
                          <td className="p-2 text-right font-mono">{s.vp_m3_per_bar.toFixed(3)}</td>
                          <td className="p-2 text-right font-mono">{s.dp_dt_bar_per_c.toFixed(2)}</td>
                          <td className="p-2 text-right font-mono">{s.probes.length}</td>
                          <td className="p-2 text-center">
                            <Badge tone={s.feasible ? "pass" : "fail"}>
                              {s.feasible ? "UYGUN" : "AŞIM"}
                            </Badge>
                          </td>
                        </tr>
                        {isOpen && (
                          <tr key={`${s.section_no}-detail`} className="bg-slate-50/80 dark:bg-slate-800/40">
                            <td colSpan={16} className="p-3 text-[11.5px]">
                              <div className="grid gap-2 sm:grid-cols-3">
                                <div>
                                  <strong>Baş/Son Basınç:</strong> {s.p_start_bar.toFixed(2)} / {s.p_end_bar.toFixed(2)} bar
                                  <br />
                                  <strong>Test Başlığı (1.33×Pmax):</strong> {s.header_rating_bar.toFixed(2)} bar
                                </div>
                                <div>
                                  <strong>%0.2 Akma Hacmi:</strong> {s.yield_volume_02pct_m3.toFixed(3)} m³
                                  <br />
                                  <strong>Dolum Yönü:</strong> {s.fill_direction}
                                </div>
                                <div>
                                  <strong>Sıcaklık Probları (10.4.3):</strong>{" "}
                                  {s.probes.map((p) => p.kp_formatted).join(", ")}
                                </div>
                              </div>
                              {s.infeasibility_causes.length > 0 && (
                                <div className="mt-2 rounded-md bg-rose-50 p-2 text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
                                  <strong>İhlal / Öneri:</strong> {s.infeasibility_causes.join(" · ")}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </SectionCard>

          {/* Corporate Report Center */}
          <SectionCard
            title="Kurumsal Hidrolik Rapor Merkezi"
            description="Kapak bilgilerini düzenleyip A4+A3 Detaylı Hesap PDF, A3 Genel Bakış PDF veya 7 Sekmeli Formüllü Excel çıktısı üretin."
            icon={FileText}
          >
            <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <label className="flex flex-col gap-1 text-xs">
                <span className="text-[var(--text-muted)]">İşveren</span>
                <input
                  type="text"
                  value={reportMeta.client_name}
                  onChange={(e) => setReportMeta((m) => ({ ...m, client_name: e.target.value }))}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-[var(--text)]"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="text-[var(--text-muted)]">Yüklenici</span>
                <input
                  type="text"
                  value={reportMeta.contractor_name}
                  onChange={(e) => setReportMeta((m) => ({ ...m, contractor_name: e.target.value }))}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-[var(--text)]"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs lg:col-span-2">
                <span className="text-[var(--text-muted)]">Belge Başlığı</span>
                <input
                  type="text"
                  value={reportMeta.document_title}
                  onChange={(e) => setReportMeta((m) => ({ ...m, document_title: e.target.value }))}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-[var(--text)]"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="text-[var(--text-muted)]">Revizyon / Tarih</span>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    value={reportMeta.revision}
                    onChange={(e) => setReportMeta((m) => ({ ...m, revision: e.target.value }))}
                    className="w-20 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1.5 text-[var(--text)]"
                  />
                  <input
                    type="date"
                    value={reportMeta.report_date}
                    onChange={(e) => setReportMeta((m) => ({ ...m, report_date: e.target.value }))}
                    className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1.5 text-[var(--text)]"
                  />
                </div>
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="primary"
                icon={exportBusy === "pdf" ? <Loader2 size={14} className="animate-spin" /> : <FileText size={14} />}
                disabled={exportBusy !== null}
                onClick={() => void handleExport("pdf")}
              >
                Detaylı Hidrolik PDF (A4 + A3)
              </Button>
              <Button
                variant="ghost"
                icon={exportBusy === "overview" ? <Loader2 size={14} className="animate-spin" /> : <MapIcon size={14} />}
                disabled={exportBusy !== null}
                onClick={() => void handleExport("overview")}
              >
                A3 Genel Profil PDF
              </Button>
              <Button
                variant="ghost"
                icon={exportBusy === "xlsx" ? <Loader2 size={14} className="animate-spin" /> : <FileSpreadsheet size={14} />}
                disabled={exportBusy !== null}
                onClick={() => void handleExport("xlsx")}
              >
                7 Sekmeli Formüllü Excel (.xlsx)
              </Button>
            </div>
          </SectionCard>
        </>
      ) : (
        <EmptyState
          title="Henüz Hidrolik Kontrol Sonucu Yok"
          description="Boru & Malzeme parametrelerini doldurup 'Hidrolik Kontrolü Hesapla' butonuna tıklayın veya OCR / Profil Stüdyosu üzerinden test bölümleri oluşturun."
        />
      )}
    </div>
  );
}
