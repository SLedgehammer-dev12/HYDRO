import { useId } from "react";
import { AlertTriangle, Plus, Trash2 } from "lucide-react";
import { num } from "../../lib/format";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { InlineNotice } from "../../components/ui/State";
import {
  CellInput,
  PasteRowsTray,
  ResizableFormTableShell,
  numVal,
  strVal,
  toList,
  toRecord,
  useTableClipboardPaste,
  type DraftData,
} from "./FormTablePrimitives";
import {
  parseCellNum,
  parseFillingPaste,
  parseMonitoringPaste,
  parsePressurizationPaste,
} from "./pasteUtils";

export function MonitoringFormEditor({
  formCode,
  draft,
  onChange,
  setNestedKey,
  addRow,
  updateRow,
  removeRow,
  calculations,
  mergedHeader,
}: {
  formCode: "filling" | "leak_stabilization" | "pressure_test" | "strength" | "pressurization";
  draft: DraftData;
  onChange: (next: DraftData) => void;
  setNestedKey: (sectionKey: string, fieldKey: string, value: unknown) => void;
  addRow: (listKey: string, template: Record<string, unknown>, nestedParent?: string) => void;
  updateRow: (
    listKey: string,
    index: number,
    patch: Record<string, unknown>,
    nestedParent?: string,
  ) => void;
  removeRow: (listKey: string, index: number, nestedParent?: string) => void;
  calculations?: Record<string, Record<string, unknown>>;
  mergedHeader?: Record<string, unknown>;
}) {
  const monId = useId();
  const rows = toList(draft.rows);

  function applyPastedRows(newRows: Array<Record<string, unknown>>, replace: boolean) {
    onChange({
      ...draft,
      rows: replace ? newRows : [...rows, ...newRows],
    });
  }

  const onPasteFilling = useTableClipboardPaste(parseFillingPaste, (r) =>
    applyPastedRows(r, false),
  );
  const onPasteMonitoring = useTableClipboardPaste(parseMonitoringPaste, (r) =>
    applyPastedRows(r, false),
  );
  const onPastePressurization = useTableClipboardPaste(parsePressurizationPaste, (r) =>
    applyPastedRows(r, false),
  );

  /* ---------------------------------------------------------------- */
  /* 017 — SU DOLUM RAPORU                                             */
  /* ---------------------------------------------------------------- */
  if (formCode === "filling") {
    const filling = toRecord(draft.filling);
    const fillingCold = typeof filling.min_temp_c === "number" && filling.min_temp_c < 2;
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2 text-[11px]">
            <Badge tone="info">
              Toplam Dolum:{" "}
              {typeof filling.total_filled_m3 === "number"
                ? `${num(filling.total_filled_m3, 2)} m³`
                : "—"}
            </Badge>
            <Badge tone={fillingCold ? "fail" : "neutral"}>
              Su Sıcaklığı:{" "}
              {typeof filling.min_temp_c === "number"
                ? `${num(filling.min_temp_c, 1)}–${num(filling.max_temp_c as number, 1)} °C`
                : "—"}
            </Badge>
            <Badge tone="neutral">Satır: {rows.length}</Badge>
          </div>
          <Button
            size="sm"
            variant="ghost"
            icon={<Plus size={12} />}
            onClick={() =>
              addRow("rows", {
                time_str: "08:00",
                meter_reading_m3: null,
                delta_volume_m3: null,
                total_volume_m3: null,
                water_inlet_temp_c: null,
                water_pressure_bar: null,
                note: "",
              })
            }
          >
            Saat Satırı Ekle
          </Button>
        </div>

        {fillingCold ? (
          <InlineNotice tone="danger" title="Şartname 10.1 — +2 °C dolum kısıtı" icon={AlertTriangle}>
            Form 017 su dolum kayıtlarında minimum sıcaklık ({num(filling.min_temp_c as number, 1)} °C)
            +2 °C sınırının altında görünüyor. Dolum öncesi ortam ve su sıcaklığını doğrulayın.
          </InlineNotice>
        ) : null}

        <PasteRowsTray
          hint="Saat | Sayaç (m³) | Hacim Farkı (m³) | Toplam Hacim (m³) | Su Sıcaklığı (°C) | Su Basıncı (Bar)"
          parser={parseFillingPaste}
          hasExistingRows={rows.length > 0}
          onApplyRows={applyPastedRows}
        />

        <ResizableFormTableShell
          ariaLabel="Su Dolum Saatlik İzleme Tablosu"
          storageKey="filling"
          rowCount={rows.length}
          onPaste={onPasteFilling}
        >
          <table className="data">
            <thead>
              <tr>
                <th className="sticky-col">Okuma Saati</th>
                <th className="num">Sayaç Okuması (m³)</th>
                <th className="num">Hacim Değişimi (m³)</th>
                <th className="num">Toplam Hacim (m³)</th>
                <th className="num">Su Giriş Sıcaklığı (°C)</th>
                <th className="num">Su Basıncı (Bar)</th>
                <th>Not</th>
                <th className="num">Sil</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-4 text-center text-[11px] text-[var(--text-faint)]">
                    Saatlik su dolum satırı yok. Doküman tarayın, Excel&apos;den yapıştırın veya satır ekleyin.
                  </td>
                </tr>
              ) : (
                rows.map((row, idx) => (
                  <tr key={idx}>
                    <td className="sticky-col">
                      <CellInput
                        value={strVal(row, "time_str")}
                        onChange={(v) => updateRow("rows", idx, { time_str: v })}
                        ariaLabel={`Saat ${idx + 1}`}
                        align="left"
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "meter_reading_m3")}
                        onChange={(v) =>
                          updateRow("rows", idx, { meter_reading_m3: parseCellNum(v) })
                        }
                        ariaLabel={`Sayaç ${idx + 1}`}
                        className="w-24"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "delta_volume_m3")}
                        onChange={(v) =>
                          updateRow("rows", idx, { delta_volume_m3: parseCellNum(v) })
                        }
                        ariaLabel={`Hacim farkı ${idx + 1}`}
                        className="w-20"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "total_volume_m3")}
                        onChange={(v) =>
                          updateRow("rows", idx, { total_volume_m3: parseCellNum(v) })
                        }
                        ariaLabel={`Toplam ${idx + 1}`}
                        className="w-24"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "water_inlet_temp_c")}
                        onChange={(v) =>
                          updateRow("rows", idx, { water_inlet_temp_c: parseCellNum(v) })
                        }
                        ariaLabel={`Sıcaklık ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "water_pressure_bar")}
                        onChange={(v) =>
                          updateRow("rows", idx, { water_pressure_bar: parseCellNum(v) })
                        }
                        ariaLabel={`Basınç ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td>
                      <CellInput
                        value={strVal(row, "note")}
                        onChange={(v) => updateRow("rows", idx, { note: v })}
                        ariaLabel={`Not ${idx + 1}`}
                        align="left"
                        className="w-24"
                      />
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        onClick={() => removeRow("rows", idx)}
                        className="rounded p-1 text-[var(--text-faint)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger)]"
                        aria-label={`Satır ${idx + 1} sil`}
                      >
                        <Trash2 size={12} />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </ResizableFormTableShell>
      </div>
    );
  }

  /* ---------------------------------------------------------------- */
  /* 018 & 021 — DENGELEME KAÇAK / BASINÇ TESTİ (24 SAATLİK İZLEME)    */
  /* ---------------------------------------------------------------- */
  if (formCode === "leak_stabilization" || formCode === "pressure_test") {
    const mon = toRecord(draft.monitoring);
    const tlog = toRecord(draft.time_log);
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2 text-[11px]">
            <Badge tone="info">
              Süre:{" "}
              {typeof tlog.duration_hours === "number"
                ? `${num(tlog.duration_hours, 1)} sa`
                : `${rows.length} satır`}
            </Badge>
            <Badge tone="neutral">
              Basınç:{" "}
              {typeof mon.p_start_bar === "number"
                ? `${num(mon.p_start_bar, 2)} → ${num(mon.p_end_bar as number, 2)} Bar`
                : "—"}
            </Badge>
            <Badge
              tone={
                typeof mon.last_4h_delta_c === "number"
                  ? mon.last_4h_delta_c <= 0.5
                    ? "pass"
                    : "fail"
                  : "neutral"
              }
            >
              Son 4s ΔT:{" "}
              {typeof mon.last_4h_delta_c === "number"
                ? `${num(mon.last_4h_delta_c, 3)} °C`
                : "—"}
            </Badge>
          </div>
          <Button
            size="sm"
            variant="ghost"
            icon={<Plus size={12} />}
            onClick={() =>
              addRow("rows", {
                time_str: "08:00",
                pressure_bar: null,
                ambient_temp_c: null,
                soil_1_c: null,
                pipe_1_c: null,
                soil_2_c: null,
                pipe_2_c: null,
                avg_soil_c: null,
                avg_pipe_c: null,
              })
            }
          >
            Saat Satırı Ekle
          </Button>
        </div>

        <PasteRowsTray
          hint="Zaman | Basınç (Bar) | Çevre (°C) | Toprak 1 | Boru 1 | Toprak 2 | Boru 2 | Ort. Toprak | Ort. Boru"
          parser={parseMonitoringPaste}
          hasExistingRows={rows.length > 0}
          onApplyRows={applyPastedRows}
        />

        <ResizableFormTableShell
          tabIndex={0}
          ariaLabel="Saatlik Basınç ve Sıcaklık İzleme Tablosu"
          storageKey="monitoring"
          rowCount={rows.length}
          onPaste={onPasteMonitoring}
        >
          <table className="data">
            <caption className="sr-only">Saatlik Basınç ve Sıcaklık İzleme Tablosu</caption>
            <thead>
              <tr>
                <th scope="col" className="sticky-col">Zaman</th>
                <th scope="col" className="num">Basınç (Bar)</th>
                <th scope="col" className="num">Çevre (°C)</th>
                <th scope="col" className="num">Toprak 1 (°C)</th>
                <th scope="col" className="num">Boru 1 (°C)</th>
                <th scope="col" className="num">Toprak 2 (°C)</th>
                <th scope="col" className="num">Boru 2 (°C)</th>
                <th scope="col" className="num">Ort. Toprak</th>
                <th scope="col" className="num">Ort. Boru</th>
                <th scope="col" className="num">Sil</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-4 text-center text-[11px] text-[var(--text-faint)]">
                    Saatlik izleme kaydı yok. Özet: {rows.length} satır, P=
                    {strVal(mon, "p_start_bar") || "—"}→{strVal(mon, "p_end_bar") || "—"} bar.
                  </td>
                </tr>
              ) : (
                rows.map((row, idx) => (
                  <tr key={idx}>
                    <td className="sticky-col">
                      <CellInput
                        value={strVal(row, "time_str")}
                        onChange={(v) => updateRow("rows", idx, { time_str: v, timestamp: null })}
                        ariaLabel={`Saat ${idx + 1}`}
                        align="left"
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "pressure_bar")}
                        onChange={(v) =>
                          updateRow("rows", idx, { pressure_bar: parseCellNum(v) })
                        }
                        ariaLabel={`Basınç ${idx + 1}`}
                        className="w-20"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "ambient_temp_c")}
                        onChange={(v) =>
                          updateRow("rows", idx, { ambient_temp_c: parseCellNum(v) })
                        }
                        ariaLabel={`Çevre T ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "soil_1_c")}
                        onChange={(v) => updateRow("rows", idx, { soil_1_c: parseCellNum(v) })}
                        ariaLabel={`Toprak 1 ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "pipe_1_c")}
                        onChange={(v) => updateRow("rows", idx, { pipe_1_c: parseCellNum(v) })}
                        ariaLabel={`Boru 1 ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "soil_2_c")}
                        onChange={(v) => updateRow("rows", idx, { soil_2_c: parseCellNum(v) })}
                        ariaLabel={`Toprak 2 ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "pipe_2_c")}
                        onChange={(v) => updateRow("rows", idx, { pipe_2_c: parseCellNum(v) })}
                        ariaLabel={`Boru 2 ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "avg_soil_c")}
                        onChange={(v) => updateRow("rows", idx, { avg_soil_c: parseCellNum(v) })}
                        ariaLabel={`Ort toprak ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <CellInput
                        type="number"
                        value={numVal(row, "avg_pipe_c")}
                        onChange={(v) => updateRow("rows", idx, { avg_pipe_c: parseCellNum(v) })}
                        ariaLabel={`Ort boru ${idx + 1}`}
                        className="w-16"
                      />
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        onClick={() => removeRow("rows", idx)}
                        className="rounded p-1 text-[var(--text-faint)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger)]"
                        aria-label={`Satır ${idx + 1} sil`}
                      >
                        <Trash2 size={12} />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </ResizableFormTableShell>
      </div>
    );
  }

  /* ---------------------------------------------------------------- */
  /* 019 & EK-014 — MUKAVEMET / BASINÇLANDIRMA TEST RAPORU             */
  /* ---------------------------------------------------------------- */
  const pr = toRecord(draft.pressurization);
  const stCalc = (calculations?.strength ?? {}) as Record<string, unknown>;
  const numOpt = (obj: Record<string, unknown>, key: string): number | null => {
    const v = obj[key];
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  };
  const vFill = numOpt(stCalc, "v_fill_m3");
  const vAdded = numOpt(stCalc, "v_added_m3");
  const vAddedStepSum = numOpt(stCalc, "v_added_step_sum_m3");
  const vAddedMaxCum = numOpt(stCalc, "v_added_max_cum_m3");
  const stageCount = numOpt(stCalc, "stage_count");
  const vTotal = numOpt(stCalc, "v_total_m3");
  const vtGeom =
    numOpt(stCalc, "vt_m3") ??
    (mergedHeader && typeof mergedHeader.section_volume_m3 === "number"
      ? mergedHeader.section_volume_m3
      : null);
  const excessM3 = numOpt(stCalc, "excess_m3");
  const excessDevPct = numOpt(stCalc, "excess_dev_pct");
  const limitPct = numOpt(stCalc, "limit_pct") ?? 0.2;
  const volFormula = typeof stCalc.volume_formula === "string" ? stCalc.volume_formula : null;
  const v95M3 = numOpt(stCalc, "v_95_to_100_m3");
  const v95Pct = numOpt(stCalc, "v_95_to_100_pct");
  const p95Smys = numOpt(stCalc, "p_95_smys_bar");
  const reached95 = stCalc.reached_95_smys === true;
  const rampFormula = typeof stCalc.ramp_formula === "string" ? stCalc.ramp_formula : null;
  const hasSeparatePress = stCalc.has_separate_pressurization === true;
  const isPreStageStrength = formCode === "strength" && hasSeparatePress;
  const rowPMax = rows.reduce<number | null>((acc, r) => {
    const p = parseCellNum(numVal(r, "p_final_bar")) ?? parseCellNum(numVal(r, "p_initial_bar"));
    return p !== null && (acc === null || p > acc) ? p : acc;
  }, null);
  const formPMax =
    parseCellNum(numVal(pr, "p_max_bar")) ??
    rowPMax ??
    (formCode === "strength" ? numOpt(stCalc, "strength_p_max_obs_bar") : null) ??
    numOpt(stCalc, "p_max_obs_bar");
  const pMaxObs = formPMax;
  const pReqMin = numOpt(stCalc, "p_req_min_bar");
  const pReqMax = numOpt(stCalc, "p_req_max_bar");
  const p100Smys = numOpt(stCalc, "p_100_smys_bar");
  const dpSum = numOpt(stCalc, "dp_sum_bar");
  const vTheorPv = numOpt(stCalc, "v_theor_pv_m3");
  const pvRatio = numOpt(stCalc, "pv_ratio");
  const stVp = numOpt(stCalc, "vp_m3") ?? parseCellNum(numVal(pr, "vp_m3"));
  const stVpa = numOpt(stCalc, "vpa_m3") ?? parseCellNum(numVal(pr, "vpa_m3"));
  const stAirExcessPct =
    numOpt(stCalc, "air_excess_pct") ??
    (stVp && stVpa !== null && stVp > 0 ? ((stVpa / stVp) - 1) * 100 : null);
  const volOk = isPreStageStrength
    ? null
    : reached95 && v95Pct !== null
      ? v95Pct <= limitPct
      : excessDevPct !== null
        ? Math.abs(excessDevPct) <= limitPct
        : null;
  const pWinOk =
    !isPreStageStrength && pMaxObs !== null && pReqMin !== null
      ? pMaxObs >= pReqMin - 0.05 && (p100Smys === null || pMaxObs <= p100Smys + 0.05)
      : null;
  const airOk = stAirExcessPct !== null ? stAirExcessPct < 6.0 : null;
  const hasCalcBreakdown =
    excessDevPct !== null ||
    v95Pct !== null ||
    pMaxObs !== null ||
    stAirExcessPct !== null ||
    vAdded !== null;

  return (
    <div className="space-y-3">
      {hasCalcBreakdown ? (
        <div
          className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3 space-y-2.5"
          aria-label="Mukavemet Testi Hesaplama ve Doğrulama Özeti"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--primary)]">
              Program Hesabı &amp; Hata Analizi (Şartname 14 — Mukavemet / Basınçlandırma)
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              {volOk !== null ? (
                <Badge tone={volOk ? "pass" : "warning"}>
                  {reached95 && v95Pct !== null
                    ? `%95→%100 İlave Su: %${num(v95Pct, 3)} (${volOk ? "≤" : ">"} %${num(limitPct, 2)})`
                    : `Hacim Sapması: %${num(excessDevPct ?? 0, 2)} (${volOk ? "≤" : ">"} %${num(limitPct, 2)})`}
                </Badge>
              ) : isPreStageStrength ? (
                <Badge tone="neutral">Ön Kademe</Badge>
              ) : null}
              {pWinOk !== null ? (
                <Badge tone={pWinOk ? "pass" : "warning"}>
                  P_maks: {num(pMaxObs ?? 0, 2)} bar ({pWinOk ? "Ölçüm Min. Sağlandı" : "Min. Altı / Sınır Dışı"})
                </Badge>
              ) : null}
              {airOk !== null ? (
                <Badge tone={airOk ? "pass" : "fail"}>
                  Gömülü VpA/Vp: %{num(stAirExcessPct ?? 0, 2)} ({airOk ? "< %6" : "≥ %6"})
                </Badge>
              ) : null}
            </div>
          </div>

          <div className="grid gap-2.5 lg:grid-cols-3">
            {/* 1) Madde 14.2 Hacim Kontrolü */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold text-[var(--text)]">
                  1. Basınçlandırma Hacim Kontrolü (Md. 14.2)
                </span>
                {isPreStageStrength ? (
                  <Badge tone="neutral">Ön Kademe</Badge>
                ) : volOk !== null ? (
                  <Badge tone={volOk ? "pass" : "warning"}>
                    {volOk ? "Uygun" : "Sınır Aşıldı"}
                  </Badge>
                ) : (
                  <Badge tone="neutral">Eksik Veri</Badge>
                )}
              </div>
              {isPreStageStrength ? (
                <p className="text-[11px] text-[var(--text-soft)]">
                  Bu form dengeleme öncesi ön basınçlandırma kademesidir. Madde 14.2 (%95 → %100 aralığı ≤ %0,20 ilave su) kontrolü Basınçlandırma Test Raporu formunda değerlendirilir.
                </p>
              ) : reached95 && v95M3 !== null && v95Pct !== null ? (
                <div className="space-y-0.5 font-mono text-[10.5px] leading-relaxed text-[var(--text-soft)]">
                  <div>
                    %95 Eşiği:{" "}
                    <strong className="text-[var(--text)]">
                      {p95Smys !== null ? `${num(p95Smys, 2)} bar` : "—"}
                    </strong>
                  </div>
                  <div>
                    %95→%100 Basılan Su:{" "}
                    <strong className="text-[var(--text)]">{num(v95M3, 3)} m³</strong>
                  </div>
                  <div className="border-t border-[var(--border)] pt-1 text-[10.5px]">
                    Oran ={" "}
                    <strong className={volOk === false ? "text-[var(--warning)]" : "text-[var(--success)]"}>
                      %{num(v95Pct, 3)}
                    </strong>{" "}
                    <span className="text-[var(--text-faint)]">(Sınır ≤ %{num(limitPct, 2)})</span>
                  </div>
                  {rampFormula ? (
                    <div className="text-[9.5px] text-[var(--text-faint)]">{rampFormula}</div>
                  ) : null}
                  {vTotal !== null && vtGeom !== null && excessM3 !== null ? (
                    <div className="text-[9.5px] text-[var(--text-faint)]">
                      Bilgi (017+019 vs Vt): {num(vTotal, 2)} vs {num(vtGeom, 2)} m³ ({excessM3 >= 0 ? "+" : ""}
                      {num(excessM3, 2)} m³)
                    </div>
                  ) : null}
                </div>
              ) : vTotal !== null && vtGeom !== null ? (
                <div className="space-y-0.5 font-mono text-[10.5px] leading-relaxed text-[var(--text-soft)]">
                  <div>
                    V_dolum (017):{" "}
                    <strong className="text-[var(--text)]">
                      {vFill !== null ? `${num(vFill, 3)} m³` : "—"}
                    </strong>
                  </div>
                  <div>
                    V_ilave (019):{" "}
                    <strong className="text-[var(--text)]">
                      {vAdded !== null ? `${num(vAdded, 3)} m³` : "—"}
                    </strong>
                    {stageCount && stageCount > 1 ? (
                      <span className="ml-1 text-[10px] text-[var(--primary)]">
                        ({stageCount} kademe adım toplamı
                        {vAddedMaxCum !== null ? `; maks. kümülatif ${num(vAddedMaxCum, 3)} m³` : ""})
                      </span>
                    ) : vAddedStepSum !== null ? (
                      <span className="ml-1 text-[10px] text-[var(--text-faint)]">
                        (adım toplamı {num(vAddedStepSum, 3)} m³)
                      </span>
                    ) : null}
                  </div>
                  <div>
                    V_toplam = V_dolum + V_ilave ={" "}
                    <strong className="text-[var(--text)]">{num(vTotal, 3)} m³</strong>
                  </div>
                  <div>
                    Geometrik Vt ={" "}
                    <strong className="text-[var(--text)]">{num(vtGeom, 3)} m³</strong>
                  </div>
                  <div>
                    Fark = V_toplam − Vt ={" "}
                    <strong className={volOk === false ? "text-[var(--warning)]" : "text-[var(--text)]"}>
                      {excessM3 !== null ? `${excessM3 >= 0 ? "+" : ""}${num(excessM3, 3)} m³` : "—"}
                    </strong>
                  </div>
                  <div className="border-t border-[var(--border)] pt-1 text-[10.5px]">
                    Sapma = |Fark| / V_toplam × 100 ={" "}
                    <strong className={volOk === false ? "text-[var(--warning)]" : "text-[var(--success)]"}>
                      %{num(excessDevPct ?? 0, 2)}
                    </strong>{" "}
                    <span className="text-[var(--text-faint)]">(Sınır ≤ %{num(limitPct, 2)})</span>
                  </div>
                  {volFormula ? (
                    <div className="text-[9.5px] text-[var(--text-faint)]">{volFormula}</div>
                  ) : null}
                </div>
              ) : (
                <p className="text-[11px] text-[var(--text-faint)]">
                  Hacim kontrolü için 017 Su Dolum (V_dolum), adım P-V kayıtları ve Geometrik Vt gereklidir.
                </p>
              )}
            </div>

            {/* 2) Basınç Penceresi & P-V Doğrusallığı */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold text-[var(--text)]">
                  2. Maksimum Basınç &amp; P-V Eğrisi
                </span>
                {isPreStageStrength ? (
                  <Badge tone="neutral">Ön Kademe</Badge>
                ) : pWinOk !== null ? (
                  <Badge tone={pWinOk ? "pass" : "warning"}>
                    {pWinOk ? "Uygun" : "Kontrol"}
                  </Badge>
                ) : (
                  <Badge tone="neutral">Bilgi</Badge>
                )}
              </div>
              <div className="space-y-0.5 font-mono text-[10.5px] leading-relaxed text-[var(--text-soft)]">
                <div>
                  Gözlenen P_maks:{" "}
                  <strong className="text-[var(--text)]">
                    {pMaxObs !== null ? `${num(pMaxObs, 2)} bar` : "—"}
                  </strong>
                </div>
                {!isPreStageStrength && pReqMin !== null && pReqMax !== null ? (
                  <div>
                    Ölçüm Noktası Min.–Maks.:{" "}
                    <strong className="text-[var(--text)]">
                      {num(pReqMin, 2)} – {num(pReqMax, 2)} bar
                    </strong>
                  </div>
                ) : null}
                {isPreStageStrength ? (
                  <div className="text-[10px] font-sans text-[var(--text-faint)]">
                    Ölçüm noktası minimum test basıncı Basınçlandırma Test Raporu formunda doğrulanır.
                  </div>
                ) : null}
                {p100Smys !== null ? (
                  <div>
                    %100 SMYS Sınırı:{" "}
                    <strong className="text-[var(--text)]">{num(p100Smys, 2)} bar</strong>
                  </div>
                ) : null}
                {dpSum !== null ? (
                  <div className="border-t border-[var(--border)] pt-1">
                    ΣΔP = {num(dpSum, 2)} bar
                    {vTheorPv !== null ? ` · Teorik V = ${num(vTheorPv, 3)} m³` : ""}
                    {pvRatio !== null ? ` · Oran = ${num(pvRatio, 3)}×` : ""}
                  </div>
                ) : null}
              </div>
            </div>

            {/* 3) Gömülü Vp / VpA Kontrolü */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold text-[var(--text)]">
                  3. Gömülü Hava Testi (Vp / VpA)
                </span>
                {airOk !== null ? (
                  <Badge tone={airOk ? "pass" : "fail"}>
                    {airOk ? "Kabul" : "Red"}
                  </Badge>
                ) : (
                  <Badge tone="neutral">Opsiyonel</Badge>
                )}
              </div>
              {stVp !== null && stVpa !== null && stAirExcessPct !== null ? (
                <div className="space-y-0.5 font-mono text-[10.5px] leading-relaxed text-[var(--text-soft)]">
                  <div>
                    Teorik Vp: <strong className="text-[var(--text)]">{num(stVp, 5)} m³</strong>
                  </div>
                  <div>
                    Ölçülen VpA: <strong className="text-[var(--text)]">{num(stVpa, 5)} m³</strong>
                  </div>
                  <div className="border-t border-[var(--border)] pt-1">
                    (VpA / Vp) − 1 = ({num(stVpa, 5)} / {num(stVp, 5)}) − 1 ={" "}
                    <strong className={airOk ? "text-[var(--success)]" : "text-[var(--danger)]"}>
                      %{num(stAirExcessPct, 2)}
                    </strong>{" "}
                    <span className="text-[var(--text-faint)]">(Sınır &lt; %6,00)</span>
                  </div>
                </div>
              ) : (
                <p className="text-[11px] text-[var(--text-faint)]">
                  Formda Vp / VpA değerleri varsa (VpA/Vp) − 1 &lt; %6 kuralı burada hesaplanır.
                </p>
              )}
            </div>
          </div>
        </div>
      ) : null}

      <div className="grid gap-2 sm:grid-cols-3">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-2">
          <label
            htmlFor={`${monId}-vp`}
            className="block text-[10px] font-medium text-[var(--text-muted)]"
          >
            Hava Testi Teorik Vp (m³)
          </label>
          <CellInput
            id={`${monId}-vp`}
            type="number"
            value={numVal(pr, "vp_m3")}
            onChange={(v) => setNestedKey("pressurization", "vp_m3", parseCellNum(v))}
            ariaLabel="Vp (m3)"
            align="left"
            className="mt-1 w-full"
          />
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-2">
          <label
            htmlFor={`${monId}-vpa`}
            className="block text-[10px] font-medium text-[var(--text-muted)]"
          >
            Ölçülen VpA (m³)
          </label>
          <CellInput
            id={`${monId}-vpa`}
            type="number"
            value={numVal(pr, "vpa_m3")}
            onChange={(v) => setNestedKey("pressurization", "vpa_m3", parseCellNum(v))}
            ariaLabel="VpA (m3)"
            align="left"
            className="mt-1 w-full"
          />
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-2">
          <label
            htmlFor={`${monId}-water`}
            className="block text-[10px] font-medium text-[var(--text-muted)]"
          >
            İlave Test Suyu Toplam (m³)
          </label>
          <CellInput
            id={`${monId}-water`}
            type="number"
            value={numVal(pr, "total_added_water_m3")}
            onChange={(v) =>
              setNestedKey("pressurization", "total_added_water_m3", parseCellNum(v))
            }
            ariaLabel="İlave su (m3)"
            align="left"
            className="mt-1 w-full"
          />
        </div>
      </div>

      <div className="flex items-center justify-between">
        <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--primary)]">
          Basınç Artışı (P-V) Adımları
        </span>
        <Button
          size="sm"
          variant="ghost"
          icon={<Plus size={12} />}
          onClick={() =>
            addRow("rows", {
              time_str: "10:00",
              p_initial_bar: null,
              p_final_bar: null,
              step_water_m3: null,
              total_water_m3: null,
              water_temp_c: null,
              note: "",
            })
          }
        >
          Adım Ekle
        </Button>
      </div>

      <PasteRowsTray
        hint="Saat | İlk Basınç (Bar) | Son Basınç (Bar) | Kullanılan Su (m³) | Toplam Su (m³) | Su Sıcaklığı (°C)"
        parser={parsePressurizationPaste}
        hasExistingRows={rows.length > 0}
        onApplyRows={applyPastedRows}
      />

      <ResizableFormTableShell
        ariaLabel="Basınç Artışı P-V Adımları Tablosu"
        storageKey="pressurization"
        rowCount={rows.length}
        onPaste={onPastePressurization}
      >
        <table className="data">
          <thead>
            <tr>
              <th className="sticky-col">Saat</th>
              <th className="num">İlk Basınç (Bar)</th>
              <th className="num">Son Basınç (Bar)</th>
              <th className="num">Kullanılan Su (m³)</th>
              <th className="num">Toplam Su (m³)</th>
              <th className="num">Su Sıcaklığı (°C)</th>
              <th>Not / Açıklama</th>
              <th className="num">Sil</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={8} className="py-4 text-center text-[11px] text-[var(--text-faint)]">
                  P-V basınç adımı kaydı yok.
                </td>
              </tr>
            ) : (
              rows.map((row, idx) => (
                <tr key={idx}>
                  <td className="sticky-col">
                    <CellInput
                      value={strVal(row, "time_str")}
                      onChange={(v) => updateRow("rows", idx, { time_str: v })}
                      ariaLabel={`Saat ${idx + 1}`}
                      align="left"
                      className="w-16"
                    />
                  </td>
                  <td className="num">
                    <CellInput
                      type="number"
                      value={numVal(row, "p_initial_bar")}
                      onChange={(v) =>
                        updateRow("rows", idx, { p_initial_bar: parseCellNum(v) })
                      }
                      ariaLabel={`İlk basınç ${idx + 1}`}
                      className="w-20"
                    />
                  </td>
                  <td className="num">
                    <CellInput
                      type="number"
                      value={numVal(row, "p_final_bar")}
                      onChange={(v) => updateRow("rows", idx, { p_final_bar: parseCellNum(v) })}
                      ariaLabel={`Son basınç ${idx + 1}`}
                      className="w-20"
                    />
                  </td>
                  <td className="num">
                    <CellInput
                      type="number"
                      value={numVal(row, "step_water_m3")}
                      onChange={(v) =>
                        updateRow("rows", idx, { step_water_m3: parseCellNum(v) })
                      }
                      ariaLabel={`Adım su ${idx + 1}`}
                      className="w-20"
                    />
                  </td>
                  <td className="num">
                    <CellInput
                      type="number"
                      value={numVal(row, "total_water_m3")}
                      onChange={(v) =>
                        updateRow("rows", idx, { total_water_m3: parseCellNum(v) })
                      }
                      ariaLabel={`Toplam su ${idx + 1}`}
                      className="w-20"
                    />
                  </td>
                  <td className="num">
                    <CellInput
                      type="number"
                      value={numVal(row, "water_temp_c")}
                      onChange={(v) => updateRow("rows", idx, { water_temp_c: parseCellNum(v) })}
                      ariaLabel={`Su T ${idx + 1}`}
                      className="w-16"
                    />
                  </td>
                  <td>
                    <CellInput
                      value={strVal(row, "note")}
                      onChange={(v) => updateRow("rows", idx, { note: v })}
                      ariaLabel={`Not ${idx + 1}`}
                      align="left"
                      className="min-w-[140px] w-full"
                    />
                  </td>
                  <td className="num">
                    <button
                      type="button"
                      onClick={() => removeRow("rows", idx)}
                      className="rounded p-1 text-[var(--text-faint)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger)]"
                      aria-label={`Adım ${idx + 1} sil`}
                    >
                      <Trash2 size={12} />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </ResizableFormTableShell>
    </div>
  );
}
