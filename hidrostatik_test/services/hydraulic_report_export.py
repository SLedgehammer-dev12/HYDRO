"""Corporate Hydraulic Control PDF (A4+A3), A3 Overview PDF, and 7-Sheet Excel exporters.

Adapted from Hydrostatik Test Section (`detailed_report_exporter.py`,
`pdf_exporter.py`, `excel_exporter.py`) for HYDRO, reusing HYDRO's Unicode font
loader and Excel formula-injection protection.
"""

from __future__ import annotations

import io
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from hidrostatik_test.domain.hydraulic_audit import (
    format_kp,
    generate_ab_table,
    hydraulic_head_bar,
    pipe_internal_volume_m3,
    smys_pressure_bar,
)
from hidrostatik_test.services.report_export import _FORMULA_PREFIXES, _report_fonts

# Palette (corporate engineering navy + teal/crimson status)
NAVY = colors.HexColor("#0F2942")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BORDER_GRAY = colors.HexColor("#CBD5E1")
LIGHT_BG = colors.HexColor("#F8FAFC")
TEAL = colors.HexColor("#0D9488")
TEAL_BG = colors.HexColor("#CCFBF1")
RED = colors.HexColor("#DC2626")
RED_BG = colors.HexColor("#FEE2E2")
AMBER = colors.HexColor("#D97706")
TERRAIN_FILL = colors.HexColor("#E2E8F0")

SECTION_BAND_COLORS = (
    colors.HexColor("#DBEAFE"),
    colors.HexColor("#DCFCE7"),
    colors.HexColor("#FEF3C7"),
    colors.HexColor("#E0E7FF"),
    colors.HexColor("#FCE7F3"),
    colors.HexColor("#CCFBF1"),
)


def _safe_excel(value: Any) -> Any:
    """Neutralize leading Excel formula characters on free-text cells."""
    if not isinstance(value, str):
        return value
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def _draw_header_footer(
    c: pdf_canvas.Canvas,
    page_w: float,
    page_h: float,
    title: str,
    meta: dict[str, str],
    page_num: int,
    reg_font: str,
    bold_font: str,
) -> None:
    margin = 14 * mm
    # Top bar
    c.setFillColor(NAVY)
    c.rect(margin, page_h - margin - 11 * mm, page_w - 2 * margin, 11 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(bold_font, 9.5)
    c.drawString(margin + 4 * mm, page_h - margin - 7.5 * mm, title[:95])
    c.setFont(reg_font, 8)
    right_txt = f"{meta.get('client_name', 'BOTAŞ')} · {meta.get('revision', 'Rev.0')} · {meta.get('report_date', '')}"
    c.drawRightString(page_w - margin - 4 * mm, page_h - margin - 7.5 * mm, right_txt)

    # Bottom footer
    c.setStrokeColor(BORDER_GRAY)
    c.setLineWidth(0.5)
    c.line(margin, margin + 6 * mm, page_w - margin, margin + 6 * mm)
    c.setFillColor(MUTED)
    c.setFont(reg_font, 7.5)
    c.drawString(
        margin,
        margin + 2 * mm,
        f"HYDRO · NGTL 5007 Hidrolik Kontrol Raporu · {meta.get('contractor_name', '')}",
    )
    c.drawRightString(page_w - margin, margin + 2 * mm, f"Sayfa {page_num}")


def _draw_table(
    c: pdf_canvas.Canvas,
    x: float,
    y_top: float,
    col_widths: list[float],
    headers: list[str],
    rows: list[list[Any]],
    reg_font: str,
    bold_font: str,
    row_h: float = 6.2 * mm,
    font_size: float = 7.4,
    status_col: int | None = None,
) -> float:
    total_w = sum(col_widths)
    # Header row
    c.setFillColor(NAVY)
    c.rect(x, y_top - row_h, total_w, row_h, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(bold_font, font_size)
    cx = x
    for w, h in zip(col_widths, headers):
        c.drawString(cx + 2 * mm, y_top - row_h + 2 * mm, str(h)[:30])
        cx += w

    y = y_top - row_h
    c.setFont(reg_font, font_size)
    for r_idx, row in enumerate(rows):
        y -= row_h
        if r_idx % 2 == 1:
            c.setFillColor(LIGHT_BG)
            c.rect(x, y, total_w, row_h, fill=1, stroke=0)
        c.setStrokeColor(BORDER_GRAY)
        c.setLineWidth(0.35)
        c.rect(x, y, total_w, row_h, fill=0, stroke=1)
        cx = x
        for c_idx, (w, val) in enumerate(zip(col_widths, row)):
            txt = str(val)
            if status_col is not None and c_idx == status_col:
                is_ok = txt.upper() == "UYGUN"
                c.setFillColor(TEAL_BG if is_ok else RED_BG)
                c.rect(cx + 0.5, y + 0.5, w - 1, row_h - 1, fill=1, stroke=0)
                c.setFillColor(TEAL if is_ok else RED)
                c.setFont(bold_font, font_size)
                c.drawString(cx + 2 * mm, y + 2 * mm, txt[:28])
                c.setFont(reg_font, font_size)
            else:
                c.setFillColor(SLATE)
                c.drawString(cx + 2 * mm, y + 2 * mm, txt[:34])
            cx += w
    return y


def _draw_section_2d_plots(
    c: pdf_canvas.Canvas,
    profile_dict: dict[str, Any],
    sec: dict[str, Any],
    policy: dict[str, Any],
    meta: dict[str, str],
    page_num: int,
    reg_font: str,
    bold_font: str,
) -> None:
    """Draw A3 Landscape 2D Elevation & Continuous Hydrostatic Pressure Envelope plots for one section."""
    page_w, page_h = landscape(A3)
    c.setPageSize((page_w, page_h))
    _draw_header_footer(
        c,
        page_w,
        page_h,
        f"{sec.get('section_name') or sec['label']} — 2D Kot ve Hidrostatik Basınç Profili ({sec['start_kp_formatted']} – {sec['end_kp_formatted']})",
        meta,
        page_num,
        reg_font,
        bold_font,
    )

    margin = 16 * mm
    plot_x = margin + 14 * mm
    plot_w = page_w - 2 * margin - 18 * mm

    s_kp = float(sec["start_kp_m"])
    e_kp = float(sec["end_kp_m"])
    span_kp = max(e_kp - s_kp, 1.0)
    raw_pts = [
        (
            float(p["kp_m"]),
            float(p["pipe_elev_m"] if p.get("pipe_elev_m") is not None else p["ground_elev_m"]),
        )
        for p in (profile_dict.get("points") or [])
        if s_kp - 1.0 <= float(p["kp_m"]) <= e_kp + 1.0
    ]
    if len(raw_pts) < 2:
        raw_pts = [
            (s_kp, float(sec["start_elevation_m"])),
            (float(sec["max_elevation_kp_m"]), float(sec["max_elevation_m"])),
            (float(sec["min_elevation_kp_m"]), float(sec["min_elevation_m"])),
            (e_kp, float(sec["end_elevation_m"])),
        ]
    raw_pts.sort(key=lambda pair: pair[0])

    # ---- TOP PLOT: Elevation Profile ----
    top_y = page_h - margin - 20 * mm
    top_h = 102 * mm
    top_bottom = top_y - top_h

    elevs = [z for _, z in raw_pts]
    z_min = min(elevs) - max(5.0, (max(elevs) - min(elevs)) * 0.12)
    z_max = max(elevs) + max(5.0, (max(elevs) - min(elevs)) * 0.15)
    z_span = max(z_max - z_min, 1.0)

    c.setFillColor(colors.white)
    c.setStrokeColor(BORDER_GRAY)
    c.setLineWidth(0.7)
    c.rect(plot_x, top_bottom, plot_w, top_h, fill=1, stroke=1)
    c.setFillColor(NAVY)
    c.setFont(bold_font, 9)
    c.drawString(plot_x, top_y + 2.5 * mm, "1) Boyuna Kot Profili (KP – Rakım [m])")

    # Grid lines
    c.setFont(reg_font, 7)
    for g in range(5):
        frac = g / 4.0
        gy = top_bottom + frac * top_h
        gz = z_min + frac * z_span
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.setLineWidth(0.4)
        c.line(plot_x, gy, plot_x + plot_w, gy)
        c.setFillColor(MUTED)
        c.drawRightString(plot_x - 2 * mm, gy - 2, f"{gz:.1f} m")

    # Shaded terrain polygon
    path = c.beginPath()
    first_x = plot_x + ((raw_pts[0][0] - s_kp) / span_kp) * plot_w
    path.moveTo(first_x, top_bottom)
    for kp, z in raw_pts:
        px = plot_x + ((kp - s_kp) / span_kp) * plot_w
        py = top_bottom + ((z - z_min) / z_span) * top_h
        path.lineTo(px, py)
    last_x = plot_x + ((raw_pts[-1][0] - s_kp) / span_kp) * plot_w
    path.lineTo(last_x, top_bottom)
    path.close()
    c.setFillColor(TERRAIN_FILL)
    c.drawPath(path, fill=1, stroke=0)

    # Pipe elevation polyline
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.6)
    for (k0, z0), (k1, z1) in zip(raw_pts, raw_pts[1:]):
        x0 = plot_x + ((k0 - s_kp) / span_kp) * plot_w
        y0 = top_bottom + ((z0 - z_min) / z_span) * top_h
        x1 = plot_x + ((k1 - s_kp) / span_kp) * plot_w
        y1 = top_bottom + ((z1 - z_min) / z_span) * top_h
        c.line(x0, y0, x1, y1)

    # Probe ticks along bottom
    c.setStrokeColor(AMBER)
    c.setLineWidth(1.0)
    for probe in sec.get("probes") or []:
        pkp = float(probe["kp_m"])
        px = plot_x + ((pkp - s_kp) / span_kp) * plot_w
        c.line(px, top_bottom, px, top_bottom + 4 * mm)

    # Callouts: Hs, He, Hmax, Hmin
    callouts = [
        ("Hs", s_kp, float(sec["start_elevation_m"])),
        ("He", e_kp, float(sec["end_elevation_m"])),
        ("Hmax", float(sec["max_elevation_kp_m"]), float(sec["max_elevation_m"])),
        ("Hmin", float(sec["min_elevation_kp_m"]), float(sec["min_elevation_m"])),
    ]
    c.setFont(bold_font, 7)
    for idx_c, (lbl, ckp, cz) in enumerate(callouts):
        px = plot_x + ((ckp - s_kp) / span_kp) * plot_w
        py = top_bottom + ((cz - z_min) / z_span) * top_h
        c.setFillColor(RED if lbl == "Hmin" else TEAL if lbl == "Hmax" else NAVY)
        c.circle(px, py, 2.2, fill=1, stroke=0)
        dy = 5 if idx_c % 2 == 0 else -10
        c.drawString(
            min(px + 2, plot_x + plot_w - 30 * mm),
            max(top_bottom + 4, min(top_y - 8, py + dy)),
            f"{lbl}={cz:.1f}m",
        )

    # ---- BOTTOM PLOT: Hydrostatic Pressure Envelope ----
    bot_y = top_bottom - 16 * mm
    bot_h = 98 * mm
    bot_bottom = bot_y - bot_h

    p_min = float(sec["p_min_bar"])
    p_allow = float(sec["allowable_p_max_bar"])
    p_100 = float(sec["limiting_p_100_smys_bar"])
    max_elev = float(sec["max_elevation_m"])
    water_temp = float(policy.get("water_temp_c", 15.0))

    p_curve = [(kp, p_min + hydraulic_head_bar(max_elev - z, water_temp)) for kp, z in raw_pts]
    all_p_vals = [p for _, p in p_curve] + [p_min, p_allow, p_100]
    p_lo = max(0.0, min(all_p_vals) - 10.0)
    p_hi = max(all_p_vals) + 12.0
    p_span = max(p_hi - p_lo, 1.0)

    c.setFillColor(colors.white)
    c.setStrokeColor(BORDER_GRAY)
    c.setLineWidth(0.7)
    c.rect(plot_x, bot_bottom, plot_w, bot_h, fill=1, stroke=1)
    c.setFillColor(NAVY)
    c.setFont(bold_font, 9)
    c.drawString(
        plot_x, bot_y + 2.5 * mm, "2) Sürekli Hidrostatik Basınç Zarfı P(x) ve SMYS Limitleri [bar]"
    )

    c.setFont(reg_font, 7)
    for g in range(5):
        frac = g / 4.0
        gy = bot_bottom + frac * bot_h
        gp = p_lo + frac * p_span
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.setLineWidth(0.4)
        c.line(plot_x, gy, plot_x + plot_w, gy)
        c.setFillColor(MUTED)
        c.drawRightString(plot_x - 2 * mm, gy - 2, f"{gp:.1f} bar")

    # Limit reference lines
    for lbl, val, col in (
        ("%100 SMYS", p_100, RED),
        ("İzin Verilen Üst", p_allow, AMBER),
        ("Pmin", p_min, SLATE),
    ):
        ly = bot_bottom + ((val - p_lo) / p_span) * bot_h
        c.saveState()
        c.setDash(4, 3)
        c.setStrokeColor(col)
        c.setLineWidth(0.9)
        c.line(plot_x, ly, plot_x + plot_w, ly)
        c.restoreState()
        c.setFillColor(col)
        c.setFont(bold_font, 7)
        c.drawRightString(plot_x + plot_w - 2 * mm, ly + 2, f"{lbl}: {val:.2f} bar")

    # Pressure curve
    curve_color = TEAL if sec["feasible"] else RED
    c.setStrokeColor(curve_color)
    c.setLineWidth(1.8)
    for (k0, p0), (k1, p1) in zip(p_curve, p_curve[1:]):
        x0 = plot_x + ((k0 - s_kp) / span_kp) * plot_w
        y0 = bot_bottom + ((p0 - p_lo) / p_span) * bot_h
        x1 = plot_x + ((k1 - s_kp) / span_kp) * plot_w
        y1 = bot_bottom + ((p1 - p_lo) / p_span) * bot_h
        c.line(x0, y0, x1, y1)

    # X-axis KP ticks
    c.setFillColor(MUTED)
    c.setFont(reg_font, 7)
    for t in range(7):
        frac = t / 6.0
        tx = plot_x + frac * plot_w
        tkp = s_kp + frac * span_kp
        c.drawCentredString(tx, bot_bottom - 4.5 * mm, format_kp(tkp))


def build_detailed_hydraulic_pdf_bytes(
    profile_dict: dict[str, Any],
    plan_dict: dict[str, Any],
    report_meta: dict[str, str] | None = None,
) -> bytes:
    """Build corporate multi-page A4 + A3 Landscape Hydraulic Control Calculation & 2D Profile PDF."""
    reg_font, bold_font = _report_fonts()
    meta = {
        "contractor_name": (report_meta or {}).get("contractor_name") or "",
        "client_name": (report_meta or {}).get("client_name") or "BOTAŞ",
        "document_title": (report_meta or {}).get("document_title")
        or "HİDROSTATİK TEST HİDROLİK KONTROL RAPORU",
        "revision": (report_meta or {}).get("revision") or "Rev.0",
        "report_date": (report_meta or {}).get("report_date") or date.today().isoformat(),
    }

    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=A4)
    a4_w, a4_h = A4
    margin = 14 * mm
    page_num = 1
    policy = plan_dict.get("policy") or {}
    sections = plan_dict.get("sections") or []

    # ---- PAGE 1: COVER & PROJECT SUMMARY ----
    _draw_header_footer(c, a4_w, a4_h, meta["document_title"], meta, page_num, reg_font, bold_font)
    c.setFillColor(NAVY)
    c.setFont(bold_font, 17)
    c.drawCentredString(a4_w / 2, a4_h - 46 * mm, meta["document_title"])
    c.setFont(bold_font, 12)
    c.setFillColor(TEAL)
    c.drawCentredString(a4_w / 2, a4_h - 55 * mm, str(plan_dict.get("project_name") or ""))
    c.setFont(reg_font, 9)
    c.setFillColor(MUTED)
    c.drawCentredString(
        a4_w / 2,
        a4_h - 62 * mm,
        "BOTAŞ 4-NGTL 0-GN-P-002-5007 R4 & ASME B31.8 Hidrolik Kontrol ve Test Bölümü Hesabı",
    )

    pass_cnt = sum(1 for s in sections if s["feasible"])
    fail_cnt = len(sections) - pass_cnt
    summary_rows = [
        ["Proje Adı", plan_dict.get("project_name", "")],
        ["İşveren / Yüklenici", f"{meta['client_name']} / {meta['contractor_name'] or '-'}"],
        [
            "Dış Çap (OD) / Varsayılan WT",
            f"{profile_dict.get('od_mm', 0):.1f} mm / {profile_dict.get('default_wall_thickness_mm', 0):.2f} mm",
        ],
        [
            "Malzeme Sınıfı / SMYS",
            f"{profile_dict.get('material_grade', '')} / {profile_dict.get('smys_mpa', 0):.1f} MPa",
        ],
        [
            "Tasarım Basıncı (Pd) / Sınıf",
            f"{profile_dict.get('design_pressure_bar', 0):.1f} bar / Class {profile_dict.get('default_location_class', 1)}",
        ],
        [
            "Politika (SMYS % / Marj / Su T)",
            f"%{policy.get('smys_limit_pct', 100):.1f} / {policy.get('pressure_margin_bar', 0):.1f} bar / {policy.get('water_temp_c', 15):.1f} °C",
        ],
        [
            "SMYS Kontrol Modu",
            "Yerel KP SMYS"
            if policy.get("local_smys_check")
            else "Muhafazakâr (En Zayıf WT × Pmax)",
        ],
        [
            "Toplam Bölüm / Uzunluk",
            f"{len(sections)} bölüm / {plan_dict.get('total_length_m', 0) / 1000.0:.3f} km",
        ],
        [
            "Toplam Hacim / Net Su İhtiyacı",
            f"{plan_dict.get('total_volume_m3', 0):,.1f} m³ / {plan_dict.get('net_water_demand_m3', 0):,.1f} m³ (Kaskad: {plan_dict.get('cascade_reusable_m3', 0):,.1f} m³)",
        ],
        [
            "Genel Uygunluk Durumu",
            f"{'UYGUN' if plan_dict.get('feasible_all') else 'AŞIM VAR'} ({pass_cnt} Uygun, {fail_cnt} Aşım)",
        ],
    ]
    y_after = _draw_table(
        c,
        margin,
        a4_h - 74 * mm,
        [68 * mm, a4_w - 2 * margin - 68 * mm],
        ["Parametre", "Değer"],
        summary_rows,
        reg_font,
        bold_font,
        row_h=7.5 * mm,
        font_size=8.5,
    )

    # Signature block
    sig_y = min(y_after - 18 * mm, 64 * mm)
    sig_w = (a4_w - 2 * margin) / 3.0
    for idx_s, lbl in enumerate(("HAZIRLAYAN", "KONTROL EDEN", "ONAYLAYAN")):
        sx = margin + idx_s * sig_w
        c.setStrokeColor(BORDER_GRAY)
        c.rect(sx, sig_y - 26 * mm, sig_w - 2 * mm, 26 * mm, fill=0, stroke=1)
        c.setFillColor(LIGHT_BG)
        c.rect(sx, sig_y - 7 * mm, sig_w - 2 * mm, 7 * mm, fill=1, stroke=1)
        c.setFillColor(NAVY)
        c.setFont(bold_font, 8)
        c.drawCentredString(sx + (sig_w - 2 * mm) / 2, sig_y - 5 * mm, lbl)
        c.setFillColor(MUTED)
        c.setFont(reg_font, 7.5)
        c.drawString(sx + 3 * mm, sig_y - 14 * mm, "Ad Soyad:")
        c.drawString(sx + 3 * mm, sig_y - 22 * mm, "İmza / Tarih:")

    c.showPage()
    page_num += 1

    # ---- PAGE 2: PIPE STRENGTH REFERENCE TABLE & ACCEPTANCE CRITERIA ----
    _draw_header_footer(
        c,
        a4_w,
        a4_h,
        "Boru Mukavemet Referans Tablosu (%100 SMYS) ve Kabul Kriterleri",
        meta,
        page_num,
        reg_font,
        bold_font,
    )
    distinct_wts = sorted(
        {
            (
                float(item["od_mm"]),
                float(item["wall_thickness_mm"]),
                float(item["smys_mpa"]),
                str(item["material_grade"]),
            )
            for s in sections
            for item in (s.get("wt_breakdown") or [])
        }
    ) or [
        (
            float(profile_dict.get("od_mm", 406.4)),
            float(profile_dict.get("default_wall_thickness_mm", 6.4)),
            float(profile_dict.get("smys_mpa", 415.0)),
            str(profile_dict.get("material_grade", "API 5L")),
        )
    ]
    ref_rows = []
    smys_lim_f = float(policy.get("smys_limit_pct", 100.0)) / 100.0
    margin_b = float(policy.get("pressure_margin_bar", 0.0))
    for od, wt, smys, grade in distinct_wts:
        p100 = smys_pressure_bar(od, wt, smys)
        p_allow = max(p100 * smys_lim_f - margin_b, 0.0)
        di_mm = max(od - 2 * wt, 0.0)
        vol_km = pipe_internal_volume_m3(od, wt, 1000.0)
        ref_rows.append(
            [
                grade or "-",
                f"{od:.1f}",
                f"{wt:.2f}",
                f"{di_mm:.2f}",
                f"{smys:.0f} ({smys * 145.038:,.0f})",
                f"{p100:.2f}",
                f"{p_allow:.2f}",
                f"{vol_km:.2f}",
            ]
        )
    y_ref = _draw_table(
        c,
        margin,
        a4_h - 32 * mm,
        [28 * mm, 17 * mm, 16 * mm, 18 * mm, 32 * mm, 24 * mm, 24 * mm, 23 * mm],
        [
            "Malzeme",
            "OD (mm)",
            "WT (mm)",
            "Di (mm)",
            "SMYS MPa (psi)",
            "P100% (bar)",
            "Pizin (bar)",
            "V (m³/km)",
        ],
        ref_rows,
        reg_font,
        bold_font,
        row_h=6.8 * mm,
        font_size=7.4,
    )
    criteria_rows = [
        [
            "Min. Test Basıncı (Class 1–2 / 3–4)",
            "Pmin = 1.25 × Pd (Class 1–2) | 1.50 × Pd (Class 3–4) — NGTL 5007 §4.2",
        ],
        ["Hidrostatik Yük (ΔP)", "ΔP = ρ(T) · Δh · 9.80665 / 100000 [bar] — NGTL 5007 §5.6"],
        ["Maksimum Test Basıncı", "Pmax = Pmin + ΔP(Hmax − Hmin) ≤ %SMYS · P100% − Marj"],
        [
            "Uzunluk / Hacim Limiti",
            f"L ≤ {policy.get('max_length_m', 20000):.0f} m  |  V ≤ {policy.get('max_volume_m3', 12500):.0f} m³",
        ],
        ["Test Başlığı Derecesi", "Pbaşlık = 1.33 × Pmax — NGTL 5007 §6"],
        [
            "Sıcaklık Probu Yerleşimi",
            "Baş/Son +1 m gömülü ofset, ara problar ≤ 2500 m — NGTL 5007 §10.4.3",
        ],
    ]
    _draw_table(
        c,
        margin,
        y_ref - 10 * mm,
        [58 * mm, a4_w - 2 * margin - 58 * mm],
        ["NGTL 5007 Kriteri", "Formül / Kabul Şartı"],
        criteria_rows,
        reg_font,
        bold_font,
        row_h=7.0 * mm,
        font_size=7.8,
    )
    c.showPage()
    page_num += 1

    # ---- MASTER SUMMARY PAGES (A4 PORTRAIT, PAGINATED) ----
    rows_per_page = 26
    for start_idx in range(0, max(1, len(sections)), rows_per_page):
        chunk = sections[start_idx : start_idx + rows_per_page]
        _draw_header_footer(
            c,
            a4_w,
            a4_h,
            "Test Bölümleri Hidrolik Kontrol Özet Tablosu",
            meta,
            page_num,
            reg_font,
            bold_font,
        )
        tbl_rows = []
        for s in chunk:
            tbl_rows.append(
                [
                    s.get("section_name") or s["label"],
                    f"{s['start_kp_formatted']}–{s['end_kp_formatted']}",
                    f"{s['length_m']:,.0f}",
                    f"{s['volume_m3']:,.1f}",
                    f"{s['p_min_bar']:.1f}",
                    f"{s['p_max_bar']:.1f}",
                    f"{s['allowable_p_max_bar']:.1f}",
                    f"%{s['smys_utilization_pct']:.1f}",
                    "UYGUN" if s["feasible"] else "AŞIM",
                ]
            )
        _draw_table(
            c,
            margin,
            a4_h - 32 * mm,
            [26 * mm, 34 * mm, 17 * mm, 18 * mm, 16 * mm, 16 * mm, 17 * mm, 18 * mm, 20 * mm],
            ["Bölüm", "KP Aralığı", "L (m)", "V (m³)", "Pmin", "Pmax", "Limit", "%SMYS", "Durum"],
            tbl_rows,
            reg_font,
            bold_font,
            row_h=6.6 * mm,
            font_size=7.2,
            status_col=8,
        )
        c.showPage()
        page_num += 1

    # ---- PER-SECTION PAIR: A4 CALCULATION SHEET + A3 2D PROFILE ----
    for s in sections:
        c.setPageSize(A4)
        sec_title = f"{s.get('section_name') or s['label']} — Hidrolik Hesap Sayfası ({s['start_kp_formatted']} – {s['end_kp_formatted']})"
        _draw_header_footer(c, a4_w, a4_h, sec_title, meta, page_num, reg_font, bold_font)

        y = a4_h - 30 * mm
        # Block 1: Kot & Geometri
        b1_rows = [
            [
                "KP Aralığı / Uzunluk",
                f"{s['start_kp_formatted']} – {s['end_kp_formatted']} ({s['length_m']:,.1f} m)",
            ],
            [
                "Kotlar (Hs / He / Hmax / Hmin)",
                f"{s['start_elevation_m']:.2f} / {s['end_elevation_m']:.2f} / {s['max_elevation_m']:.2f} / {s['min_elevation_m']:.2f} m",
            ],
            [
                "Kot Farkı (ΔH) / İç Hacim",
                f"{s['max_elevation_m'] - s['min_elevation_m']:.2f} m / {s['volume_m3']:,.2f} m³",
            ],
            [
                "İnşaat Sınıfı / Min. Katsayı",
                f"Class {s['governing_class']} (×{s['min_test_factor']:.2f}) · Tasarım Basıncı Pd = {s['design_pressure_bar']:.1f} bar",
            ],
        ]
        y = _draw_table(
            c,
            margin,
            y,
            [58 * mm, a4_w - 2 * margin - 58 * mm],
            ["1. Kot ve Geometri", "Değer"],
            b1_rows,
            reg_font,
            bold_font,
            row_h=6.0 * mm,
            font_size=7.5,
        )

        # Block 2: Hidrostatik Basınç Formülleri
        b2_rows = [
            [
                "Pmin (Hmax noktasında)",
                f"{s['design_pressure_bar']:.1f} × {s['min_test_factor']:.2f} = {s['p_min_bar']:.2f} bar",
            ],
            [
                "Hidrostatik Yük (ΔP)",
                f"ρ·g·({s['max_elevation_m']:.2f} − {s['min_elevation_m']:.2f})/10⁵ = {s['hydraulic_span_bar']:.2f} bar",
            ],
            [
                "Pmax (Hmin noktasında)",
                f"{s['p_min_bar']:.2f} + {s['hydraulic_span_bar']:.2f} = {s['p_max_bar']:.2f} bar",
            ],
            [
                "Başlangıç / Bitiş Basıncı (Ps / Pe)",
                f"{s['p_start_bar']:.2f} bar / {s['p_end_bar']:.2f} bar",
            ],
        ]
        y = _draw_table(
            c,
            margin,
            y - 4 * mm,
            [58 * mm, a4_w - 2 * margin - 58 * mm],
            ["2. Hidrostatik Basınç Hesabı", "Formül & Sonuç"],
            b2_rows,
            reg_font,
            bold_font,
            row_h=6.0 * mm,
            font_size=7.5,
        )

        # Block 3: Hoop Stress & SMYS Doğrulaması
        b3_rows = [
            [
                "Kritik Boru (OD / WT / SMYS)",
                f"{s['limiting_od_mm']:.1f} mm / {s['limiting_wt_mm']:.2f} mm / {s['limiting_smys_mpa']:.1f} MPa",
            ],
            [
                "%100 SMYS / İzin Verilen Üst",
                f"{s['limiting_p_100_smys_bar']:.2f} bar / {s['allowable_p_max_bar']:.2f} bar",
            ],
            [
                "Çevresel Gerilme (σmin / σmax)",
                f"{s.get('hoop_stress_min_mpa', 0):.1f} MPa / {s.get('hoop_stress_max_mpa', 0):.1f} MPa",
            ],
            [
                "SMYS Kullanımı / Kontrol Sonucu",
                f"%{s['smys_utilization_pct']:.2f}  —  {'UYGUN' if s['feasible'] else 'AŞIM'}",
            ],
        ]
        y = _draw_table(
            c,
            margin,
            y - 4 * mm,
            [58 * mm, a4_w - 2 * margin - 58 * mm],
            ["3. Gerilme ve SMYS Kontrolü", "Değer"],
            b3_rows,
            reg_font,
            bold_font,
            row_h=6.0 * mm,
            font_size=7.5,
        )

        # Block 4: WT Segment Breakdown
        wt_rows = [
            [
                f"{format_kp(w['start_kp_m'])}–{format_kp(w['end_kp_m'])}",
                f"{w['length_m']:,.0f} m",
                f"{w['wall_thickness_mm']:.2f} mm",
                f"{w['volume_m3']:,.1f} m³",
                f"{w['p_100_smys_bar']:.2f} bar",
            ]
            for w in (s.get("wt_breakdown") or [])[:5]
        ]
        y = _draw_table(
            c,
            margin,
            y - 4 * mm,
            [44 * mm, 28 * mm, 28 * mm, 38 * mm, 44 * mm],
            ["4. Et Kalınlığı Segmenti", "Uzunluk", "WT", "Hacim", "P100% SMYS"],
            wt_rows,
            reg_font,
            bold_font,
            row_h=5.8 * mm,
            font_size=7.3,
        )

        # Block 5: Saha Parametreleri
        b5_rows = [
            ["Test Başlığı Derecesi (1.33×Pmax)", f"{s['header_rating_bar']:.2f} bar"],
            [
                "Basınçlandırma Hacmi (Vp) / dP/dT",
                f"{s['vp_m3_per_bar']:.4f} m³/bar  |  {s['dp_dt_bar_per_c']:.3f} bar/°C",
            ],
            [
                "%0.2 Akma Hacmi / Dolum Yönü",
                f"{s['yield_volume_02pct_m3']:.3f} m³  |  {s['fill_direction']}",
            ],
            [
                "Sıcaklık Probları (Madde 10.4.3)",
                f"{len(s.get('probes') or [])} adet: "
                + ", ".join(p["kp_formatted"] for p in (s.get("probes") or [])[:8]),
            ],
        ]
        if s.get("infeasible_reasons"):
            b5_rows.append(["İhlal Nedenleri", " ; ".join(s["infeasible_reasons"])[:110]])
        _draw_table(
            c,
            margin,
            y - 4 * mm,
            [58 * mm, a4_w - 2 * margin - 58 * mm],
            ["5. Saha Parametreleri ve Problar", "Değer"],
            b5_rows,
            reg_font,
            bold_font,
            row_h=6.0 * mm,
            font_size=7.4,
        )

        c.showPage()
        page_num += 1

        # Paired A3 Landscape 2D Profile Sheet
        _draw_section_2d_plots(c, profile_dict, s, policy, meta, page_num, reg_font, bold_font)
        c.showPage()
        page_num += 1

    c.save()
    return buf.getvalue()


def build_overview_pdf_bytes(
    profile_dict: dict[str, Any],
    plan_dict: dict[str, Any],
    report_meta: dict[str, str] | None = None,
) -> bytes:
    """Build A3 Landscape Full-Route Overview Profile PDF with section bands + summary table."""
    reg_font, bold_font = _report_fonts()
    meta = {
        "contractor_name": (report_meta or {}).get("contractor_name") or "",
        "client_name": (report_meta or {}).get("client_name") or "BOTAŞ",
        "document_title": (report_meta or {}).get("document_title")
        or "GENEL GÜZERGÂH VE TEST BÖLÜMLERİ PROFİLİ (A3)",
        "revision": (report_meta or {}).get("revision") or "Rev.0",
        "report_date": (report_meta or {}).get("report_date") or date.today().isoformat(),
    }

    buf = io.BytesIO()
    page_w, page_h = landscape(A3)
    c = pdf_canvas.Canvas(buf, pagesize=(page_w, page_h))
    _draw_header_footer(
        c,
        page_w,
        page_h,
        f"{plan_dict.get('project_name', '')} — {meta['document_title']}",
        meta,
        1,
        reg_font,
        bold_font,
    )

    margin = 16 * mm
    plot_x = margin + 14 * mm
    plot_w = page_w - 2 * margin - 18 * mm
    plot_top = page_h - margin - 20 * mm
    plot_h = 120 * mm
    plot_bottom = plot_top - plot_h

    raw_pts = [
        (
            float(p["kp_m"]),
            float(p["pipe_elev_m"] if p.get("pipe_elev_m") is not None else p["ground_elev_m"]),
        )
        for p in (profile_dict.get("points") or [])
    ]
    raw_pts.sort(key=lambda pair: pair[0])
    sections = plan_dict.get("sections") or []
    if len(raw_pts) >= 2:
        min_kp, max_kp = raw_pts[0][0], raw_pts[-1][0]
        span_kp = max(max_kp - min_kp, 1.0)
        z_vals = [z for _, z in raw_pts]
        z_lo = min(z_vals) - 10.0
        z_hi = max(z_vals) + 15.0
        z_span = max(z_hi - z_lo, 1.0)

        # Section color bands
        for idx, s in enumerate(sections):
            x0 = plot_x + ((float(s["start_kp_m"]) - min_kp) / span_kp) * plot_w
            x1 = plot_x + ((float(s["end_kp_m"]) - min_kp) / span_kp) * plot_w
            c.setFillColor(
                SECTION_BAND_COLORS[idx % len(SECTION_BAND_COLORS)] if s["feasible"] else RED_BG
            )
            c.rect(x0, plot_bottom, max(x1 - x0, 1.0), plot_h, fill=1, stroke=0)
            c.setStrokeColor(BORDER_GRAY)
            c.line(x0, plot_bottom, x0, plot_top)
            c.setFillColor(NAVY)
            c.setFont(bold_font, 7)
            c.drawCentredString(
                (x0 + x1) / 2,
                plot_top - 5 * mm,
                (s.get("section_name") or f"B{s['section_no']}")[:12],
            )

        c.setStrokeColor(NAVY)
        c.setLineWidth(1.5)
        for (k0, z0), (k1, z1) in zip(raw_pts, raw_pts[1:]):
            x0 = plot_x + ((k0 - min_kp) / span_kp) * plot_w
            y0 = plot_bottom + ((z0 - z_lo) / z_span) * plot_h
            x1 = plot_x + ((k1 - min_kp) / span_kp) * plot_w
            y1 = plot_bottom + ((z1 - z_lo) / z_span) * plot_h
            c.line(x0, y0, x1, y1)

    c.setStrokeColor(BORDER_GRAY)
    c.rect(plot_x, plot_bottom, plot_w, plot_h, fill=0, stroke=1)

    # Compact summary table below profile
    tbl_rows = [
        [
            s.get("section_name") or s["label"],
            f"{s['start_kp_formatted']} – {s['end_kp_formatted']}",
            f"{s['length_m']:,.0f} m",
            f"{s['volume_m3']:,.1f} m³",
            f"{s['p_min_bar']:.1f} / {s['p_max_bar']:.1f} bar",
            f"{s['allowable_p_max_bar']:.1f} bar",
            f"%{s['smys_utilization_pct']:.1f}",
            f"{s['header_rating_bar']:.1f} bar",
            "UYGUN" if s["feasible"] else "AŞIM",
        ]
        for s in sections[:14]
    ]
    _draw_table(
        c,
        margin,
        plot_bottom - 10 * mm,
        [34 * mm, 48 * mm, 26 * mm, 28 * mm, 44 * mm, 28 * mm, 24 * mm, 28 * mm, 24 * mm],
        [
            "Bölüm",
            "KP Aralığı",
            "Uzunluk",
            "Hacim",
            "Pmin / Pmax",
            "Limit",
            "%SMYS",
            "1.33×Pmax",
            "Durum",
        ],
        tbl_rows,
        reg_font,
        bold_font,
        row_h=6.2 * mm,
        font_size=7.4,
        status_col=8,
    )

    c.showPage()
    c.save()
    return buf.getvalue()


def build_hydraulic_excel_bytes(
    profile_dict: dict[str, Any],
    plan_dict: dict[str, Any],
    report_meta: dict[str, str] | None = None,
) -> bytes:
    """Build 7-Sheet Formula-Enabled NGTL 5007 Hydraulic Engineering Workbook (.xlsx)."""
    wb = Workbook()
    navy_fill = PatternFill("solid", fgColor="0F2942")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    ok_fill = PatternFill("solid", fgColor="CCFBF1")
    fail_fill = PatternFill("solid", fgColor="FEE2E2")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    bold_font = Font(name="Calibri", size=10, bold=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_header(ws, row_idx: int, headers: list[str]) -> None:
        for col_idx, text in enumerate(headers, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=_safe_excel(text))
            cell.fill = navy_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border

    def _autosize(ws) -> None:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or "")
                if val.startswith("="):
                    max_len = max(max_len, 12)
                else:
                    max_len = max(max_len, min(len(val), 36))
            ws.column_dimensions[col_letter].width = max(11, max_len + 3)

    sections = plan_dict.get("sections") or []

    # ---- Sheet 1: Test Bölümleri Özeti ----
    ws1 = wb.active
    ws1.title = "Test Bölümleri Özeti"
    ws1["A1"] = _safe_excel(
        f"{plan_dict.get('project_name', '')} — NGTL 5007 Hidrolik Kontrol Özeti"
    )
    ws1["A1"].font = Font(name="Calibri", size=13, bold=True, color="0F2942")
    ws1["A2"] = _safe_excel(
        f"İşveren: {(report_meta or {}).get('client_name', 'BOTAŞ')} | Yüklenici: {(report_meta or {}).get('contractor_name', '-')} | Tarih: {(report_meta or {}).get('report_date') or date.today().isoformat()}"
    )
    s1_headers = [
        "No",
        "Bölüm Adı",
        "Başlangıç KP",
        "Bitiş KP",
        "Uzunluk (m)",
        "Hacim (m³)",
        "Hs (m)",
        "He (m)",
        "Hmin (m)",
        "Hmax (m)",
        "ΔH (m)",
        "Sınıf",
        "Katsayı",
        "Pd (bar)",
        "Pmin (bar)",
        "ΔP (bar)",
        "Pmax (bar)",
        "Pbaş (bar)",
        "Pbit (bar)",
        "Kritik WT (mm)",
        "P100% SMYS (bar)",
        "İzin Verilen (bar)",
        "%SMYS",
        "σ_hoop max (MPa)",
        "1.33×Pmax (bar)",
        "Vp (m³/bar)",
        "dP/dT (bar/°C)",
        "V0.2% (m³)",
        "Prob Adedi",
        "Dolum Yönü",
        "Durum",
        "İhlal Nedenleri",
    ]
    _style_header(ws1, 4, s1_headers)
    for idx, s in enumerate(sections, start=5):
        vals = [
            s["section_no"],
            _safe_excel(s.get("section_name") or s["label"]),
            _safe_excel(s["start_kp_formatted"]),
            _safe_excel(s["end_kp_formatted"]),
            s["length_m"],
            s["volume_m3"],
            s["start_elevation_m"],
            s["end_elevation_m"],
            s["min_elevation_m"],
            s["max_elevation_m"],
            round(s["max_elevation_m"] - s["min_elevation_m"], 3),
            s["governing_class"],
            s["min_test_factor"],
            s["design_pressure_bar"],
            s["p_min_bar"],
            s["hydraulic_span_bar"],
            s["p_max_bar"],
            s["p_start_bar"],
            s["p_end_bar"],
            s["limiting_wt_mm"],
            s["limiting_p_100_smys_bar"],
            s["allowable_p_max_bar"],
            s["smys_utilization_pct"],
            s.get("hoop_stress_max_mpa", 0.0),
            s["header_rating_bar"],
            s["vp_m3_per_bar"],
            s["dp_dt_bar_per_c"],
            s["yield_volume_02pct_m3"],
            len(s.get("probes") or []),
            _safe_excel(s["fill_direction"]),
            "UYGUN" if s["feasible"] else "AŞIM",
            _safe_excel("; ".join(s.get("infeasible_reasons") or [])),
        ]
        for c_idx, v in enumerate(vals, start=1):
            cell = ws1.cell(row=idx, column=c_idx, value=v)
            cell.border = border
            if c_idx == 31:
                cell.fill = ok_fill if s["feasible"] else fail_fill
                cell.font = bold_font

    if sections:
        tot_r = 5 + len(sections)
        ws1.cell(row=tot_r, column=2, value="TOPLAM / ÖZET").font = bold_font
        ws1.cell(row=tot_r, column=5, value=f"=SUM(E5:E{tot_r - 1})").font = bold_font
        ws1.cell(row=tot_r, column=6, value=f"=SUM(F5:F{tot_r - 1})").font = bold_font
        ws1.cell(row=tot_r, column=9, value=f"=MIN(I5:I{tot_r - 1})").font = bold_font
        ws1.cell(row=tot_r, column=10, value=f"=MAX(J5:J{tot_r - 1})").font = bold_font
        ws1.cell(row=tot_r, column=17, value=f"=MAX(Q5:Q{tot_r - 1})").font = bold_font
        ws1.cell(row=tot_r, column=23, value=f"=MAX(W5:W{tot_r - 1})").font = bold_font
        for c_idx in range(1, len(s1_headers) + 1):
            ws1.cell(row=tot_r, column=c_idx).fill = sub_fill
            ws1.cell(row=tot_r, column=c_idx).border = border
    _autosize(ws1)

    # ---- Sheet 2: Et Kalınlığı Dağılımı ----
    ws2 = wb.create_sheet("Et Kalınlığı Dağılımı")
    _style_header(
        ws2,
        1,
        [
            "Bölüm",
            "Başlangıç KP (m)",
            "Bitiş KP (m)",
            "Uzunluk (m)",
            "OD (mm)",
            "WT (mm)",
            "SMYS (MPa)",
            "Malzeme",
            "Hacim (m³)",
            "P100% SMYS (bar)",
        ],
    )
    r2 = 2
    for s in sections:
        for w in s.get("wt_breakdown") or []:
            row_vals = [
                _safe_excel(s.get("section_name") or s["label"]),
                w["start_kp_m"],
                w["end_kp_m"],
                w["length_m"],
                w["od_mm"],
                w["wall_thickness_mm"],
                w["smys_mpa"],
                _safe_excel(w["material_grade"]),
                w["volume_m3"],
                f"=(2*G{r2}*F{r2}/E{r2})*10",
            ]
            for c_idx, v in enumerate(row_vals, start=1):
                cell = ws2.cell(row=r2, column=c_idx, value=v)
                cell.border = border
            r2 += 1
    _autosize(ws2)

    # ---- Sheet 3: Sıcaklık Probları (10.4.3) ----
    ws3 = wb.create_sheet("Sıcaklık Probları (10.4.3)")
    _style_header(
        ws3,
        1,
        [
            "Bölüm",
            "Prob No",
            "KP",
            "KP (m)",
            "Başlangıçtan Mesafe (m)",
            "Rol",
            "Toprak Probu Ofseti (cm)",
        ],
    )
    r3 = 2
    for s in sections:
        for p in s.get("probes") or []:
            for c_idx, v in enumerate(
                [
                    _safe_excel(s.get("section_name") or s["label"]),
                    p["index"],
                    _safe_excel(p["kp_formatted"]),
                    p["kp_m"],
                    p["distance_from_start_m"],
                    _safe_excel(p["role"]),
                    p["soil_probe_offset_cm"],
                ],
                start=1,
            ):
                ws3.cell(row=r3, column=c_idx, value=v).border = border
            r3 += 1
    _autosize(ws3)

    # ---- Sheet 4: Özel Geçişler ve Su Kaynakları ----
    ws4 = wb.create_sheet("Özel Geçişler ve Su Kaynakları")
    _style_header(
        ws4,
        1,
        ["Kategori", "Ad / Açıklama", "Başlangıç KP (m)", "Bitiş KP (m)", "Tür", "Not / Koruma"],
    )
    r4 = 2
    for f in profile_dict.get("features") or []:
        for c_idx, v in enumerate(
            [
                "Özel Geçiş",
                _safe_excel(f.get("name", "")),
                f.get("kp_start_m", 0),
                f.get("kp_end_m", 0),
                _safe_excel(f.get("feature_type", "")),
                _safe_excel(f.get("protection_type", "")),
            ],
            start=1,
        ):
            ws4.cell(row=r4, column=c_idx, value=v).border = border
        r4 += 1
    for ws_pt in profile_dict.get("water_sources") or []:
        for c_idx, v in enumerate(
            [
                "Su Kaynağı",
                _safe_excel(ws_pt.get("name", "")),
                ws_pt.get("kp_m", 0),
                ws_pt.get("kp_m", 0),
                _safe_excel(ws_pt.get("purpose", "supply")),
                _safe_excel(ws_pt.get("notes", "")),
            ],
            start=1,
        ):
            ws4.cell(row=r4, column=c_idx, value=v).border = border
        r4 += 1
    _autosize(ws4)

    # ---- Sheet 5: Yatay Kurplar (SOME) ----
    ws5 = wb.create_sheet("Yatay Kurplar (SOME)")
    _style_header(
        ws5,
        1,
        [
            "SOME No",
            "KP (m)",
            "TO KP (m)",
            "TF KP (m)",
            "Yarıçap R (m)",
            "Açı (grad)",
            "Teğet (m)",
            "Yay (m)",
        ],
    )
    for r5, hc in enumerate(profile_dict.get("horizontal_curves") or [], start=2):
        for c_idx, v in enumerate(
            [
                _safe_excel(hc.get("some_no", "")),
                hc.get("kp_m", 0),
                hc.get("to_kp_m"),
                hc.get("tf_kp_m"),
                hc.get("radius_m", 0),
                hc.get("angle_grad", 0),
                hc.get("tangent_m", 0),
                hc.get("arc_length_m", 0),
            ],
            start=1,
        ):
            ws5.cell(row=r5, column=c_idx, value=v).border = border
    _autosize(ws5)

    # ---- Sheet 6: NGTL 5.5 A-B Tablosu ----
    ws6 = wb.create_sheet("NGTL 5.5 A-B Tablosu")
    _style_header(ws6, 1, ["Sıcaklık (°C)", "Basınç (bar)", "A (10⁻⁶ / bar)", "B (10⁻⁶ / °C)"])
    for r6, row in enumerate(generate_ab_table(5, 30, (50, 75, 100, 125, 150)), start=2):
        for c_idx, v in enumerate(
            [row["temp_c"], row["pressure_bar"], row["a_1e6_per_bar"], row["b_1e6_per_c"]],
            start=1,
        ):
            ws6.cell(row=r6, column=c_idx, value=v).border = border
    _autosize(ws6)

    # ---- Sheet 7: Birleştirilmiş Profil ----
    ws7 = wb.create_sheet("Birleştirilmiş Profil")
    _style_header(
        ws7,
        1,
        [
            "KP (m)",
            "KP Format",
            "Zemin Kotu (m)",
            "Boru Kotu (m)",
            "Plan X (m)",
            "Plan Z (m)",
            "Kaynak",
        ],
    )
    for r7, pt in enumerate(profile_dict.get("points") or [], start=2):
        kp = float(pt.get("kp_m", 0.0))
        for c_idx, v in enumerate(
            [
                kp,
                _safe_excel(format_kp(kp)),
                pt.get("ground_elev_m"),
                pt.get("pipe_elev_m"),
                pt.get("plan_x_m"),
                pt.get("plan_z_m"),
                _safe_excel(pt.get("source_file", "")),
            ],
            start=1,
        ):
            ws7.cell(row=r7, column=c_idx, value=v).border = border
    _autosize(ws7)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
