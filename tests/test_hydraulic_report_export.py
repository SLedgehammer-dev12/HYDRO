from __future__ import annotations

import io
import unittest

import openpyxl

from hidrostatik_test.domain.hydraulic_audit import (
    ExistingSectionInput,
    SectioningPolicy,
    evaluate_existing_sections,
)
from hidrostatik_test.services.hydraulic_report_export import (
    build_detailed_hydraulic_pdf_bytes,
    build_hydraulic_excel_bytes,
    build_overview_pdf_bytes,
)


def _sample_audit():
    sections = [
        ExistingSectionInput(
            section_no=1,
            name="=Bölüm 1",
            start_kp_m=0.0,
            end_kp_m=5000.0,
            hs_m=1000.0,
            he_m=1080.0,
            hmax_m=1120.0,
            hmin_m=990.0,
        ),
        ExistingSectionInput(
            section_no=2,
            name="Bölüm 2 (Aşım)",
            start_kp_m=5000.0,
            end_kp_m=10000.0,
            hs_m=1080.0,
            he_m=1490.0,
            hmax_m=1500.0,
            hmin_m=1000.0,
        ),
    ]
    pipe_spec = {
        "project_name": "Kağızman DGBH",
        "od_mm": 406.4,
        "default_wall_thickness_mm": 6.4,
        "smys_mpa": 415.0,
        "material_grade": "API 5L X60",
        "design_pressure_bar": 75.0,
        "default_location_class": 1,
    }
    merged, plan = evaluate_existing_sections(pipe_spec, sections, SectioningPolicy())
    return merged.to_dict(), plan.to_dict()


class HydraulicReportExportTests(unittest.TestCase):
    def test_detailed_and_overview_pdf_generation(self) -> None:
        profile_d, plan_d = _sample_audit()
        meta = {"contractor_name": "Test A.Ş.", "client_name": "BOTAŞ", "revision": "Rev.1"}

        detailed = build_detailed_hydraulic_pdf_bytes(profile_d, plan_d, meta)
        self.assertTrue(detailed.startswith(b"%PDF-"))
        self.assertTrue(detailed.rstrip().endswith(b"%%EOF"))
        self.assertGreater(len(detailed), 4_000)

        overview = build_overview_pdf_bytes(profile_d, plan_d, meta)
        self.assertTrue(overview.startswith(b"%PDF-"))
        self.assertTrue(overview.rstrip().endswith(b"%%EOF"))
        self.assertGreater(len(overview), 1_500)

    def test_hydraulic_excel_7_sheets_formulas_and_sanitization(self) -> None:
        profile_d, plan_d = _sample_audit()
        xlsx = build_hydraulic_excel_bytes(profile_d, plan_d, {"client_name": "BOTAŞ"})
        wb = openpyxl.load_workbook(io.BytesIO(xlsx), data_only=False)
        try:
            self.assertEqual(
                wb.sheetnames,
                [
                    "Test Bölümleri Özeti",
                    "Et Kalınlığı Dağılımı",
                    "Sıcaklık Probları (10.4.3)",
                    "Özel Geçişler ve Su Kaynakları",
                    "Yatay Kurplar (SOME)",
                    "NGTL 5.5 A-B Tablosu",
                    "Birleştirilmiş Profil",
                ],
            )
            ws1 = wb["Test Bölümleri Özeti"]
            self.assertEqual(ws1["B5"].value, "'=Bölüm 1")
            self.assertEqual(ws1["E7"].value, "=SUM(E5:E6)")
            self.assertEqual(ws1["AE5"].value, "UYGUN")
            self.assertEqual(ws1["AE6"].value, "AŞIM")

            ws2 = wb["Et Kalınlığı Dağılımı"]
            self.assertEqual(ws2["J2"].value, "=(2*G2*F2/E2)*10")
        finally:
            wb.close()
