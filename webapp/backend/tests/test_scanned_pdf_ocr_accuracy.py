from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import dossier, form_details  # noqa: E402


def test_019_pressurization_slots_and_temperature_leakage_guard() -> None:
    # Missing total water column + present 13.0 temp must not leak 13.0 into total_added_water_m3
    text = (
        "MUKAVEMET TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "10:30:00 | 60,000 | 61,000 | 0,133560 | 0,13356 | 13,0\n"
        "10:40:00 | 61,000 | 62,000 | 0,133560 | 0,26712 | \n"
        "10:50:00 100,000 0,133560 0,40068 13,0\n"
    )
    ext = dossier._extract_form_specific_data("pressurization", text)
    pr = ext["pressurization"]
    assert pr["p_min_bar"] == 60.0
    assert pr["p_max_bar"] == 100.0
    assert abs(pr["total_added_water_m3"] - 0.40068) < 1e-5
    assert pr["temp_c"] == 13.0

    rows = ext["rows"]
    assert rows[0]["total_water_m3"] == 0.13356
    assert rows[0]["water_temp_c"] == 13.0
    assert rows[1]["water_temp_c"] is None
    assert rows[2]["p_initial_bar"] is None
    assert rows[2]["p_final_bar"] == 100.0
    assert abs(rows[2]["total_water_m3"] - 0.40068) < 1e-5
    assert rows[2]["water_temp_c"] == 13.0


def test_017_filling_sparse_initial_row_maps_temperature() -> None:
    text = (
        "SU DOLUM RAPORU\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "08:00 5.587 13 Dolum Başladı\n"
        "09:00 5.657 70 70 13 20 1. Pig Gönderildi\n"
    )
    ext = dossier._extract_form_specific_data("filling", text)
    rows = ext["rows"]
    assert rows[0]["meter_reading_m3"] == 5587.0
    assert rows[0]["delta_volume_m3"] is None
    assert rows[0]["water_inlet_temp_c"] == 13.0
    assert ext["filling"]["min_temp_c"] == 13.0


def test_022_pressure_acceptance_cyrillic_and_division_glyph_repairs() -> None:
    text = (
        "BASINÇ TESTİ KABUL RAPORU\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "Tarih : 9.06.2026\n"
        "2. Parametreler ve Veriler:\n"
        "PA = Ölçülen Basınç Değişimi : 0,30 (Bar)\n"
        "ДР : 0,060 = Sıcaklık Değişiminden Kaynaklanan Basınç Değişimi (Bar)\n"
        "Дт : 0,03 = Testin Başı ve Sonunda su sıcaklığında oluşan değişim (°C)\n"
        "B : 1÷8,996 = Su ve Çeliğin Isıl Genleşme Katsayıları Arasındaki Fark (1/K)\n"
        "= Suyun İzotermal Sıkıştırılabilirlik Katsayısı (116,33 BAR--21,563°C) : 45,088 (1/Bar)\n"
        "PL : 0,3 (Bar)\n"
        "(РА-ДР) = : 0,240\n"
    )
    ext = dossier._extract_form_specific_data("pressure_acceptance", text)
    pa = ext["pressure_acceptance"]
    assert pa["pa_bar"] == 0.30
    assert pa["pt_bar"] == 0.06
    assert pa["delta_t_c"] == 0.03
    assert pa["b_micro_per_c"] == 148.996
    assert pa["a_micro_per_bar"] == 45.088
    assert pa["pa_minus_pt_bar"] == 0.24


def test_015_test_head_segment_and_point_notes_and_invalid_year_rejection() -> None:
    text = (
        "HİDROSTATİK TEST VERİLERİ\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "Tarih : 13.10.206\n"
        "1.Test Bölümü Hacmi:\n"
        "Et Kalınlığı (mm) : 7,10\n"
        "Uzunluk (m) : 5.339,61\n"
        "Hacim (m3) : 1.485,925\n"
        "Test Başlığı\n"
        "(mm) : 11,90\n"
        "Uzunluk (m) : 3,55\n"
        "Hacim (m3) : 0,96\n"
        "3.Test Ölçümleri:\n"
        "Başlangıç Noktası : 962,04 0+000 93,75 0,894\n"
    )
    ext = dossier._extract_form_specific_data("test_data", text)
    assert ext["form_date"] == ""
    segs = ext["test_data"]["volume_segments"]
    assert len(segs) == 2
    assert segs[1] == {"wall_thickness_mm": 11.9, "length_m": 3.55, "volume_m3": 0.96}
    meas = ext["test_data"]["test_measurements"]
    assert len(meas) == 1
    assert "Başlangıç Noktası" in meas[0]["note"]


def test_018_monitoring_8_slot_sparse_columns_and_formula_zeros() -> None:
    # Case 1: 8-slot rotated scan (like Malatya P06/P14) with sparse probes + Avg. Boru in last slot
    text_8 = (
        "DENGELEME İÇİN KAÇAK TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 2\n"
        "18:00 | 84 | 18 | 7,8 | 8,6 |  |  |  | 8,13\n"
        "19:00 | 84 | 18 |  |  |  |  |  | \n"
        "10:00 | 83,8 | 17 | 8,5 |  |  |  |  | 7,97\n"
        "14:00 | 84,3 | 25 |  | 8,7 |  |  | 8,17 | 8,40\n"
        "18:00 | 84,5 | 24 |  | 8,8 |  |  |  | 8,57\n"
    )
    ext_8 = dossier._extract_form_specific_data("leak_stabilization", text_8)
    mon_8 = ext_8["monitoring"]
    assert mon_8["block_avg_count"] == 4
    assert mon_8["last_4h_delta_c"] == 0.17
    assert ext_8["rows"][-1]["avg_pipe_c"] == 8.57

    # Case 2: 12-slot table where blank hourly rows have 0,00 | 0,00 formula zeros
    text_12 = (
        "DENGELEME İÇİN KAÇAK TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 5\n"
        "11:00 | 84,0 | 18,0 | 17,2 | 18,0 | 16,5 | 16,9 | 17,2 | 17,5 | 16,3 | 17,0 | 16,80 | 17,20\n"
        "12:00 | 84,0 | 19,0 | 17,2 | 17,9 |  |  |  |  |  |  | 0,00 | 0,00\n"
        "15:00 | 83,9 | 21,0 | 17,2 | 17,6 | 16,6 | 16,8 | 17,1 | 17,4 | 16,4 | 16,9 | 16,83 | 17,18\n"
    )
    ext_12 = dossier._extract_form_specific_data("leak_stabilization", text_12)
    mon_12 = ext_12["monitoring"]
    assert mon_12["min_temp_c"] >= 16.0
    assert mon_12["block_avg_count"] == 2
    assert ext_12["rows"][1]["avg_soil_c"] is None
    assert ext_12["rows"][1]["avg_pipe_c"] is None

