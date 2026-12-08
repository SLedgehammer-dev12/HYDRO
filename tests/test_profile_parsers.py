from __future__ import annotations

import json
from pathlib import Path

from hidrostatik_test.services.profile_parsers import (
    parse_kp_value,
    parse_structured_profile_file,
)


def test_parse_kp_value_variants() -> None:
    assert parse_kp_value("0+000") == 0.0
    assert parse_kp_value("12+345,50") == 12345.5
    assert parse_kp_value("12+345.25") == 12345.25
    assert parse_kp_value(5400) == 5400.0


def test_parse_csv_profile_with_wt_and_class(tmp_path: Path) -> None:
    csv_path = tmp_path / "hat_profili.csv"
    csv_path.write_text(
        "KP;Zemin Kotu;Et Kalınlığı;İnşaat Sınıfı;Geçiş\n"
        "0+000;1000.0;6.4;1;\n"
        "2+500;1120.5;6.4;1;Dere Geçişi\n"
        "5+000;1050.0;8.74;3;\n"
        "7+500;1090.0;8.74;3;\n",
        encoding="utf-8",
    )
    res = parse_structured_profile_file(csv_path, "hat_profili.csv")
    assert res["recommended_commit_mode"] == "master_alignment_only"
    assert len(res["profile_points"]) == 4
    assert res["total_length_m"] == 7500.0
    assert len(res["wt_segments"]) == 2
    assert len(res["class_zones"]) == 2
    assert len(res["landmarks"]) == 1
    assert "outside_diameter_mm" in res["pipe_meta_missing"]
    assert "design_pressure_bar" in res["pipe_meta_missing"]


def test_parse_geojson_profile(tmp_path: Path) -> None:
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
    gj_path = tmp_path / "guzergah.geojson"
    gj_path.write_text(json.dumps(gj), encoding="utf-8")
    res = parse_structured_profile_file(gj_path, "guzergah.geojson")
    assert len(res["profile_points"]) == 3
    assert res["total_length_m"] > 1000.0
    assert res["profile_points"][1]["plan_x_m"] is not None


def test_parse_kml_profile(tmp_path: Path) -> None:
    kml = """<?xml version="1.0" encoding="UTF-8"?>
    <kml xmlns="http://www.opengis.net/kml/2.2">
      <Document><Placemark><LineString>
        <coordinates>32.85,39.92,900 32.86,39.92,960</coordinates>
      </LineString></Placemark></Document>
    </kml>"""
    kml_path = tmp_path / "route.kml"
    kml_path.write_text(kml, encoding="utf-8")
    res = parse_structured_profile_file(kml_path, "route.kml")
    assert len(res["profile_points"]) == 2
    assert res["profile_points"][0]["elevation_m"] == 900.0
    assert res["profile_points"][1]["elevation_m"] == 960.0
