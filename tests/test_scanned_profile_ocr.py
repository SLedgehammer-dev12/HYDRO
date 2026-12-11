from __future__ import annotations

import unittest
from unittest import mock

from PIL import Image, ImageDraw

from hidrostatik_test.services import scanned_profile_ocr as sp


def _tok(
    text: str,
    x0: float,
    y0: float,
    w: float = 80.0,
    h: float = 14.0,
    conf: float = 0.95,
) -> sp.OcrToken:
    return sp.OcrToken(
        text=text,
        confidence=conf,
        x0=x0,
        y0=y0,
        x1=x0 + w,
        y1=y0 + h,
    )


class TestTokenNormalizationAndKp(unittest.TestCase):
    def test_kp_to_m_variants(self) -> None:
        self.assertAlmostEqual(sp.parse_kp_to_m("31+200") or 0.0, 31200.0)
        self.assertAlmostEqual(sp.parse_kp_to_m("31+200,50") or 0.0, 31200.5)
        self.assertEqual(sp.parse_kp_to_m("0+000.00"), 0.0)
        self.assertAlmostEqual(sp.parse_kp_to_m("-1+100") or 0.0, -1100.0)

    def test_dedupe_tokens_keeps_highest_confidence(self) -> None:
        toks = [
            _tok("31+200", 100.0, 200.0, conf=0.60),
            _tok("31+200", 104.0, 202.0, conf=0.95),
            _tok("1245.50", 100.0, 240.0, conf=0.90),
        ]
        deduped = sp._dedupe_tokens(toks)
        self.assertEqual(len(deduped), 2)
        self.assertAlmostEqual(deduped[0].confidence, 0.95)

    def test_tokens_to_lines_groups_by_y(self) -> None:
        toks = [
            _tok("SECTION-1", 300.0, 40.0),
            _tok("BOTAS", 100.0, 42.0),
            _tok("EM:10+000.00", 110.0, 120.0),
        ]
        lines = sp.tokens_to_lines(toks).splitlines()
        self.assertEqual(lines, ["BOTAS SECTION-1", "EM:10+000.00"])


class TestAutoOrientation(unittest.TestCase):
    def test_auto_orient_picks_upright_quarter_turn(self) -> None:
        img = Image.new("RGB", (800, 600), "white")
        upright_tokens = [
            _tok("BOTAS HIDROSTATIK TEST AKTIVITESI PROFILI", 100, 50),
            _tok("SECTION-3", 100, 80),
            _tok("EM: 10+000.00", 120, 120),
            _tok("Hmax: 1420.50", 300, 150),
            _tok("Hmin: 1310.25", 500, 180),
        ]
        rotated_noise = [_tok("1/0", 40, 40, conf=0.25)]

        def fake_ocr(
            pil_img: Image.Image,
            _tmp_dir=None,
            _ox: float = 0.0,
            _oy: float = 0.0,
        ) -> tuple[list[sp.OcrToken], str, str | None]:
            # Rotating 270 deg CCW (90 CW) moves bottom-left pixel (10, 589) to (10, 10)
            pix = pil_img.getpixel((10, 10))
            if pix == (10, 10, 10):
                return (upright_tokens, "mock", None)
            return (rotated_noise, "mock", None)

        img.putpixel((10, 589), (10, 10, 10))
        with mock.patch.object(sp, "_run_tokens_single_image", side_effect=fake_ocr):
            oriented, rot_deg, tokens, engine, warn = sp.auto_orient_scanned_page(img)

        self.assertIsNone(warn)
        self.assertEqual(engine, "mock")
        self.assertEqual(rot_deg, 270)
        self.assertEqual(oriented.size, (600, 800))
        self.assertTrue(sp.is_hydrotest_section_profile(tokens))


class TestExtractProfileAndRansac(unittest.TestCase):
    def test_ransac_rejects_outlier_kp_and_prefers_em_over_ym(self) -> None:
        tokens = [
            # Station band: KP along X plus one outlier KP
            _tok("10+000", 100.0, 620.0),
            _tok("10+500", 300.0, 620.0),
            _tok("11+000", 500.0, 620.0),
            _tok("99+999", 700.0, 620.0),  # Outlier KP
            _tok("11+500", 700.0, 620.0),
            # Ground elevations aligned with X
            _tok("1200.50", 100.0, 560.0),
            _tok("1230:40", 300.0, 560.0),  # Colon OCR typo -> 1230.40
            _tok("1260.00", 500.0, 560.0),
            _tok("1290.25", 700.0, 560.0),
            # YM noise row
            _tok("YM", 30.0, 600.0),
            _tok("10+005", 100.0, 600.0),
            # ARA MESAFE noise row
            _tok("ARA MESAFE", 30.0, 650.0),
            _tok("25.00", 300.0, 650.0),
            # EM indicator row
            _tok("EM", 30.0, 620.0),
        ]

        points, conf = sp.extract_profile_from_tokens(tokens, "sheet1.pdf")
        self.assertGreater(conf, 0.0)
        kps = [round(p.kp_m, 1) for p in points]
        elevs = [round(p.ground_elev_m, 2) for p in points]
        self.assertNotIn(99999.0, kps)
        self.assertEqual(kps, [10000.0, 10500.0, 11000.0, 11500.0])
        self.assertEqual(elevs, [1200.50, 1230.40, 1260.00, 1290.25])

    def test_sanitize_profile_points_drops_spike_and_preserves_valid_slope(self) -> None:
        raw = [
            sp.ProfilePoint(1000.0, 500.0, source_file="s.pdf"),
            sp.ProfilePoint(1100.0, 510.0, source_file="s.pdf"),
            sp.ProfilePoint(1200.0, 9950.0, source_file="s.pdf"),  # Extreme spike
            sp.ProfilePoint(1300.0, 525.0, source_file="s.pdf"),
            sp.ProfilePoint(1400.0, 535.0, source_file="s.pdf"),
            sp.ProfilePoint(1500.0, 540.0, source_file="s.pdf"),
        ]
        cleaned, warnings = sp.sanitize_profile_points(raw, "s.pdf")
        kps = [p.kp_m for p in cleaned]
        self.assertEqual(kps, [1000.0, 1100.0, 1300.0, 1400.0, 1500.0])
        self.assertTrue(any("aykiri" in w.lower() for w in warnings))


class TestGraphicalHydrotestProfile(unittest.TestCase):
    def _make_synthetic_sheet(self) -> tuple[Image.Image, list[sp.OcrToken]]:
        w, h = 1200, 850
        img = Image.new("RGB", (w, h), "white")
        draw = ImageDraw.Draw(img)

        x_start, x_end = 150, 1050
        y_base = int(0.68 * h)  # 578

        draw.line([(x_start, y_base), (x_end, y_base)], fill="black", width=3)

        poly = [
            (x_start, y_base),
            (x_start, 470),
            (510, 260),
            (780, 498),
            (x_end, 400),
            (x_end, y_base),
        ]
        draw.polygon(poly, fill="black")

        tokens = [
            _tok("BOTAS HIDROSTATIK TEST AKTIVITESI PROFILI SECTION-2", 260, 45, 500, 18),
            _tok("EM: 10+000.00 - EM: 11+200.00", 350, 72, 320, 16),
            _tok('PIPE OD: 16" API 5L X65 MOP: 80 BAR HAT SINIFI 2', 200, 760, 500, 16),
            _tok("Hs: 1200.00", 140, 200, 90, 14),
            _tok("EM: 10+000.00", 140, 218, 100, 14),
            _tok("Hmax: 1350.00", 480, 140, 100, 14),
            _tok("EM: 10+480.00", 480, 158, 100, 14),
            _tok("Hmin: 1180.00", 750, 190, 100, 14),
            _tok("EM: 10+840.00", 750, 208, 100, 14),
            _tok("He: 1250.00", 1000, 180, 90, 14),
            _tok("EM: 11+200.00", 1000, 198, 100, 14),
            _tok("DERE GECISI CCW", 745, 226, 120, 14),
            _tok("9.53 mm", 330, 615, 70, 14),
            _tok("800.00 m", 330, 634, 70, 14),
            _tok("12.70 mm", 840, 615, 70, 14),
            _tok("400.00 m", 840, 634, 70, 14),
        ]
        return img, tokens

    def test_parse_hydrotest_section_profile_digitizes_curve_and_wt(self) -> None:
        img, tokens = self._make_synthetic_sheet()
        with mock.patch.object(sp, "ocr_pil_image", return_value=(tokens, "mock", None)):
            res = sp.parse_hydrotest_section_profile_image(
                img, "hizan_p2.pdf", page_idx=1, initial_tokens=tokens
            )

        self.assertEqual(res.parser_mode, "ocr_hydrotest_profile")
        self.assertEqual(res.section_name, "BÖLÜM 2")
        self.assertAlmostEqual(res.start_kp_m or 0.0, 10000.0)
        self.assertAlmostEqual(res.end_kp_m or 0.0, 11200.0)
        self.assertAlmostEqual(res.od_mm or 0.0, 406.4, places=1)
        self.assertEqual(res.material_grade, "API 5L X65")
        self.assertAlmostEqual(res.design_pressure_bar or 0.0, 80.0)
        self.assertEqual(res.default_location_class, 2)

        self.assertEqual(len(res.wt_segments), 2)
        self.assertAlmostEqual(res.wt_segments[0].start_kp_m, 10000.0)
        self.assertAlmostEqual(res.wt_segments[0].end_kp_m, 10800.0)
        self.assertAlmostEqual(res.wt_segments[0].wall_thickness_mm, 9.53)
        self.assertAlmostEqual(res.wt_segments[1].start_kp_m, 10800.0)
        self.assertAlmostEqual(res.wt_segments[1].end_kp_m, 11200.0)
        self.assertAlmostEqual(res.wt_segments[1].wall_thickness_mm, 12.70)

        self.assertGreaterEqual(len(res.points), 20)
        zs = [p.ground_elev_m for p in res.points]
        self.assertGreaterEqual(max(zs), 1340.0)
        self.assertLessEqual(min(zs), 1190.0)

        self.assertTrue(
            any(f.feature_type == "dry_stream" and f.protection_type == "CCW" for f in res.features)
        )

    def test_wt_closure_warning_when_lengths_mismatch(self) -> None:
        img, tokens = self._make_synthetic_sheet()
        bad_tokens = [
            _tok("200.00 m", t.x0, t.y0, 70, 14) if t.text == "400.00 m" else t for t in tokens
        ]
        with mock.patch.object(sp, "ocr_pil_image", return_value=(bad_tokens, "mock", None)):
            res = sp.parse_hydrotest_section_profile_image(
                img, "hizan_bad_wt.pdf", page_idx=0, initial_tokens=bad_tokens
            )
        self.assertTrue(any("Et kalinligi" in w for w in res.warnings))


class TestBandProfileParser(unittest.TestCase):
    def test_parse_scanned_profile_band_image_extracts_points_and_metadata(self) -> None:
        img = Image.new("RGB", (1000, 700), "white")
        band_tokens = [
            _tok("KP", 20, 620),
            _tok("0+000", 100, 620),
            _tok("0+500", 500, 620),
            _tok("1+000", 900, 620),
            _tok("100.00", 100, 560),
            _tok("115.50", 500, 560),
            _tok("108.20", 900, 560),
            _tok('PIPE OD: 12" X52 SINIF 1', 120, 650, 260, 16),
        ]
        with mock.patch.object(
            sp, "ocr_profile_band_image", return_value=(band_tokens, "mock", None)
        ):
            res = sp.parse_scanned_profile_band_image(img, "band.png")

        self.assertEqual(res.parser_mode, "ocr_profile_band")
        self.assertEqual(len(res.points), 3)
        self.assertAlmostEqual(res.points[1].kp_m, 500.0)
        self.assertAlmostEqual(res.points[1].ground_elev_m, 115.50)
        self.assertAlmostEqual(res.od_mm or 0.0, 323.9, places=1)
        self.assertEqual(res.material_grade, "X52")
        self.assertEqual(sp.extract_protection_code("KARAYOLU GECISI CASING"), "CASING")
        cls_hit = sp.classify_feature_text("KARAYOLU GECISI CASING")
        self.assertIsNotNone(cls_hit)
        assert cls_hit is not None
        self.assertEqual(cls_hit[0], "highway")


class TestScannedProfileOcrHardening(unittest.TestCase):
    def test_clean_wt_length_tokens_extracts_combined_wt_and_length(self) -> None:
        toks = [_tok("5,20 mm / 1995,58 m", 320, 620, 180, 16)]
        wt_cands, len_cands = sp._clean_wt_length_tokens(toks, 1200, 800)
        self.assertEqual(len(wt_cands), 1)
        self.assertAlmostEqual(wt_cands[0][0], 5.20, places=2)
        self.assertEqual(len(len_cands), 1)
        self.assertAlmostEqual(len_cands[0][0], 1995.58, places=2)

    def test_is_hydrotest_section_profile_accepts_hyphen_and_spaced_em(self) -> None:
        toks = [
            _tok("DWG BORU PROFILI", 100, 740, 200, 16),
            _tok("SECTION-13", 320, 740, 120, 16),
            _tok("EM: 31 + 138,40", 120, 200, 140, 16),
            _tok("YM: 31 + 138,40", 120, 220, 140, 16),
        ]
        self.assertTrue(sp.is_hydrotest_section_profile(toks))

    def test_score_orientation_does_not_penalize_bottom_title_block(self) -> None:
        # Upright sheet where title block (SECTION / HIDROSTATIK / BOTAS / SETYOL) is at the bottom
        upright = [
            _tok("Hmax: 2.104,516", 500, 120, 160, 16),
            _tok("Hs: 2.037,330", 150, 180, 150, 16),
            _tok("HİDROSTATİK TEST AKTİVİTESİ PROFİLİ", 400, 700, 320, 16),
            _tok("SECTION 13", 450, 725, 110, 16),
            _tok("BOTAŞ SETYOL DWG BORU", 150, 740, 220, 16),
        ]
        upside_down = [
            sp.OcrToken(
                text=t.text,
                confidence=t.confidence,
                x0=1200 - t.x1,
                y0=800 - t.y1,
                x1=1200 - t.x0,
                y1=800 - t.y0,
            )
            for t in upright
        ]
        self.assertGreater(
            sp._score_orientation(upright, 1200, 800),
            sp._score_orientation(upside_down, 1200, 800),
        )

    def test_iter_pdf_page_images_uses_report_ocr_fallback_without_fitz_or_pypdfium2(self) -> None:
        import sys
        from pathlib import Path

        fake_page = Image.new("RGB", (600, 400), "white")
        with (
            mock.patch.dict(sys.modules, {"fitz": None, "pypdfium2": None}),
            mock.patch(
                "hidrostatik_test.services.report_ocr._iter_rendered_pdf_pages",
                return_value=iter([fake_page]),
            ) as mock_render,
        ):
            pages = list(sp._iter_pdf_page_images(Path("dummy.pdf"), dpi=200, max_pages=5))
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0][0], 0)
        self.assertEqual(pages[0][1].size, (600, 400))
        mock_render.assert_called_once()

    def test_is_hydrotest_section_profile_accepts_excel_chart_without_em_ym(self) -> None:
        toks = [
            _tok('16" POZANTI İLÇESİ DGBH YAPIM İŞİ PROJESİ', 200, 120, 450, 22),
            _tok("HİDROSTATİK TEST PROFİLİ", 260, 150, 320, 22),
            _tok("1. BÖLÜM", 360, 180, 120, 22),
            _tok("НеHmax=42,86", 420, 210, 140, 20),
            _tok("Hmin=32,46", 520, 340, 120, 20),
            _tok("0+000", 220, 680, 60, 16),
            _tok("3+006", 450, 680, 60, 16),
            _tok("7+722", 780, 680, 60, 16),
            _tok("UZUNLUK :", 200, 900, 110, 18),
            _tok("7722,00", 350, 900, 90, 18),
        ]
        self.assertTrue(sp.is_hydrotest_section_profile(toks))

    def test_excel_line_chart_extracts_split_kps_scalar_wt_od_and_discrepancy_warnings(
        self,
    ) -> None:
        img = Image.new("RGB", (1200, 900), "white")
        toks = [
            _tok('16" POZANTI İLÇESİ DGBH YAPIM İŞİ PROJESİ', 220, 80, 450, 20),
            _tok("HİDROSTATİK TEST PROFİLİ", 260, 110, 300, 20),
            _tok("2. BÖLÜM", 360, 140, 110, 20),
            _tok("NOT: Boru et kalınlığı 5.20 mm dir.", 220, 840, 320, 18),
            # Y-axis ticks (linear: z = 150 at cy=150, z = 0 at cy=600 -> slope = -1/3)
            _tok("150,00", 120, 142, 60, 16),
            _tok("100,00", 120, 292, 60, 16),
            _tok("50,00", 120, 442, 60, 16),
            _tok("0,00", 120, 592, 60, 16),
            # X-axis KP ticks (including merged multi-KP token)
            _tok("7+722", 220, 615, 60, 16),
            _tok("16+597", 450, 615, 60, 16),
            _tok("22+158 23+058 24+994", 660, 615, 340, 16),
            # Callout box with deliberate discrepancy (HsHmin=37,89 vs chart 42,86)
            _tok("HsHmin =37,89", 230, 220, 130, 18),
            # Chart point labels matching KP X positions and Y-axis heights
            _tok("42,86", 230, 464, 48, 16),
            _tok("84,27", 460, 340, 48, 16),
            _tok("100,88", 690, 290, 56, 16),
            _tok("87,21", 805, 331, 48, 16),
            _tok("130,50", 920, 201, 56, 16),
            # Summary table below KP axis
            _tok("H s", 220, 700, 40, 16),
            _tok("42,86", 340, 700, 55, 16),
            _tok("H max", 220, 725, 55, 16),
            _tok("130,50", 340, 725, 60, 16),
            _tok("H min", 220, 750, 55, 16),
            _tok("42,86", 340, 750, 55, 16),
            _tok("H e", 220, 775, 40, 16),
            _tok("130,50", 340, 775, 60, 16),
            _tok("UZUNLUK :", 220, 800, 90, 16),
            _tok("17.272,00", 340, 800, 80, 16),
        ]
        res = sp.parse_hydrotest_section_profile_image(
            img,
            "pozanti_2.pdf",
            page_idx=0,
            initial_tokens=toks,
            orientation_deg=270,
        )
        self.assertEqual(res.section_name, "BÖLÜM 2")
        self.assertAlmostEqual(res.start_kp_m or 0.0, 7722.0, places=1)
        self.assertAlmostEqual(res.end_kp_m or 0.0, 24994.0, places=1)
        self.assertAlmostEqual(res.od_mm or 0.0, 406.4, places=1)
        self.assertAlmostEqual(res.wall_thickness_mm or 0.0, 5.20, places=2)
        self.assertEqual(len(res.points), 5)
        self.assertAlmostEqual(res.points[0].ground_elev_m, 42.86, places=2)
        self.assertAlmostEqual(res.points[0].pipe_elev_m or 0.0, 42.86, places=2)
        self.assertAlmostEqual(res.points[-1].ground_elev_m, 130.50, places=2)
        self.assertAlmostEqual(res.points[-1].pipe_elev_m or 0.0, 130.50, places=2)
        self.assertTrue(any("uyuşmuyor" in w for w in res.warnings))

    def test_merge_tesseract_word_tokens_groups_phrase_on_same_line(self) -> None:
        words = [
            _tok("1.", 100, 200, 20, 18),
            _tok("BÖLÜM", 128, 200, 72, 18),
            _tok("Hs", 300, 200, 24, 18),
            _tok("=", 330, 200, 12, 18),
            _tok("35,14", 348, 200, 46, 18),
        ]
        merged = sp._merge_tesseract_word_tokens(words)
        texts = [t.text for t in merged]
        self.assertIn("1. BÖLÜM", texts)
        self.assertIn("Hs = 35,14", texts)

    def test_extract_profile_from_tokens_single_elevation_populates_pipe_elev_m(self) -> None:
        toks = [
            _tok("0+000", 100, 100, 45, 16),
            _tok("0+500", 250, 100, 45, 16),
            _tok("1+000", 400, 100, 45, 16),
            _tok("1+500", 550, 100, 45, 16),
            _tok("2+000", 700, 100, 45, 16),
            _tok("105.4", 100, 180, 40, 16),
            _tok("112.8", 250, 180, 40, 16),
            _tok("120.2", 400, 180, 40, 16),
            _tok("118.6", 550, 180, 40, 16),
            _tok("125.0", 700, 180, 40, 16),
        ]
        pts, _conf = sp.extract_profile_from_tokens(toks, "single_band.pdf")
        self.assertEqual(len(pts), 5)
        for pt in pts:
            self.assertIsNotNone(pt.pipe_elev_m)
            self.assertEqual(pt.pipe_elev_m, pt.ground_elev_m)


if __name__ == "__main__":
    unittest.main()
