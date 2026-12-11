from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hidrostatik_test.services.profile_parsers import (
    parse_kp_value,
    parse_structured_profile_file,
)


class ProfileParsersTests(unittest.TestCase):
    def test_parse_kp_value_variants(self) -> None:
        self.assertEqual(parse_kp_value("0+000"), 0.0)
        self.assertEqual(parse_kp_value("12+345,50"), 12345.5)
        self.assertEqual(parse_kp_value("12+345.25"), 12345.25)
        self.assertEqual(parse_kp_value(5400), 5400.0)

    def test_parse_csv_profile_with_wt_and_class(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "hat_profili.csv"
            csv_path.write_text(
                "KP;Zemin Kotu;Et Kalınlığı;İnşaat Sınıfı;Geçiş\n"
                "0+000;1000.0;6.4;1;\n"
                "2+500;1120.5;6.4;1;Dere Geçişi\n"
                "5+000;1050.0;8.74;3;\n"
                "7+500;1090.0;8.74;3;\n",
                encoding="utf-8",
            )
            res = parse_structured_profile_file(csv_path, "hat_profili.csv")
            self.assertEqual(res["recommended_commit_mode"], "master_alignment_only")
            self.assertEqual(len(res["profile_points"]), 4)
            self.assertEqual(res["total_length_m"], 7500.0)
            self.assertEqual(len(res["wt_segments"]), 2)
            self.assertEqual(len(res["class_zones"]), 2)
            self.assertEqual(len(res["landmarks"]), 1)
            self.assertIn("outside_diameter_mm", res["pipe_meta_missing"])
            self.assertIn("design_pressure_bar", res["pipe_meta_missing"])
            for pt in res["profile_points"]:
                self.assertEqual(pt["pipe_elev_m"], pt["elevation_m"])
                self.assertEqual(pt["pipe_elev_m"], pt["ground_elev_m"])

    def test_parse_csv_dual_ground_and_pipe_elevation_keeps_both(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "dual_kot.csv"
            csv_path.write_text(
                "KP;Zemin Kotu;Boru Kotu\n"
                "0+000;1000.0;998.4\n"
                "1+000;1020.0;1018.2\n"
                "2+000;1010.0;1008.5\n",
                encoding="utf-8",
            )
            res = parse_structured_profile_file(csv_path, "dual_kot.csv")
            self.assertEqual(len(res["profile_points"]), 3)
            self.assertEqual(res["profile_points"][0]["ground_elev_m"], 1000.0)
            self.assertEqual(res["profile_points"][0]["pipe_elev_m"], 998.4)
            self.assertEqual(res["profile_points"][0]["elevation_m"], 998.4)

    def test_parse_geojson_profile(self) -> None:
        gj = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [32.85, 39.92, 950.0],
                            [32.86, 39.92, 1020.0],
                            [32.87, 39.92, 980.0],
                        ],
                    },
                    "properties": {"name": "Hat"},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            gj_path = Path(tmp) / "guzergah.geojson"
            gj_path.write_text(json.dumps(gj), encoding="utf-8")
            res = parse_structured_profile_file(gj_path, "guzergah.geojson")
            self.assertEqual(len(res["profile_points"]), 3)
            self.assertGreater(res["total_length_m"], 1000.0)
            self.assertIsNotNone(res["profile_points"][1]["plan_x_m"])
            self.assertEqual(res["profile_points"][0]["pipe_elev_m"], 950.0)

    def test_parse_kml_profile(self) -> None:
        kml = """<?xml version="1.0" encoding="UTF-8"?>
        <kml xmlns="http://www.opengis.net/kml/2.2">
          <Document><Placemark><LineString>
            <coordinates>32.85,39.92,900 32.86,39.92,960</coordinates>
          </LineString></Placemark></Document>
        </kml>"""
        with tempfile.TemporaryDirectory() as tmp:
            kml_path = Path(tmp) / "route.kml"
            kml_path.write_text(kml, encoding="utf-8")
            res = parse_structured_profile_file(kml_path, "route.kml")
            self.assertEqual(len(res["profile_points"]), 2)
            self.assertEqual(res["profile_points"][0]["elevation_m"], 900.0)
            self.assertEqual(res["profile_points"][0]["pipe_elev_m"], 900.0)
            self.assertEqual(res["profile_points"][1]["elevation_m"], 960.0)
            self.assertEqual(res["profile_points"][1]["pipe_elev_m"], 960.0)
