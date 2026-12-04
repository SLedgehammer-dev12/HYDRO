import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import dossier  # noqa: E402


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


def test_ercis_74p_garbled_cell_trailing_00_ambient_spike_and_022_pt() -> None:
    # 1) Garbled OCR token ("4€") inside piped row keeps slot positions aligned
    st_text = (
        "MUKAVEMET TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 6\n"
        "10:55:00 | 43 | 44 | 0,003 | 0,003 | 17,0\n"
        "10:56:00 | 14 | 45 | 0,003 | 0,007 | 17,0\n"
        "10:57:00 | 45 | 4€ | 0,003 | 0,010 | 17,0\n"
        "11:27:00 | 75 | 76 | 0,003 | 0,109 | 17,0\n"
    )
    ext_st = dossier._extract_form_specific_data("pressurization", st_text)
    assert ext_st["pressurization"]["p_min_bar"] == 14.0
    assert ext_st["pressurization"]["p_max_bar"] == 76.0
    assert abs(ext_st["pressurization"]["total_added_water_m3"] - 0.109) < 1e-6

    # 2) Trailing empty "00:00" row after "DOLUM TAMAMLANDI" is dropped (no 300-min gap)
    fl_text = (
        "SU DOLUM RAPORU\n"
        "Test Bölüm No : BÖLÜM 9\n"
        "13:00 | 0,0 | 0,0 | 0,0 | 18,5 | 0,0\n"
        "19:00 | 220,0 | 45,0 | 180,0 | 18,5 | 11,0 | DOLUM TAMAMLANDI\n"
        "00:00\n"
    )
    ext_fl = dossier._extract_form_specific_data("filling", fl_text)
    assert ext_fl["time_log"]["row_count"] == 2
    assert ext_fl["time_log"]["last_time"] == "19:00"
    assert ext_fl["time_log"]["max_gap_min"] == 360.0

    # 3) Isolated single-row ambient OCR spike (12,0 -> 1,0 -> 10,0) is excluded from min_temp_c
    lk_text = (
        "DENGELEME İÇİN KAÇAK TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 7\n"
        "14:30 | 83,400 | 12,0 | 15,6 | 15,9 |  |  |  |  |  |  | 0,00 | 0,00\n"
        "15:30 | 83,400 | 1,0 | 15,5 | 15,8 |  |  |  |  |  |  | 0,00 | 0,00\n"
        "16:30 | 83,400 | 10,0 | 15,5 | 15,8 | 15,3 | 15,6 | 15,5 | 15,7 | 15,1 | 15,3 | 15,35 | 15,60\n"
    )
    ext_lk = dossier._extract_form_specific_data("leak_stabilization", lk_text)
    assert ext_lk["monitoring"]["min_temp_c"] == 10.0

    # 4) 022 pressure_acceptance recovers PT from (PA - dP) when Vision mis-pairs PA : 0,435
    pa_text = (
        "BASINÇ TESTİ KABUL RAPORU\n"
        "Test Bölüm No : BÖLÜM 5\n"
        "2. Parametreler ve Veriler:\n"
        "Olçülen Basınç Değişimi : 0,400\n"
        "PA : 0,435\n"
        "ДР\n"
        "Testin Başı ve Sonunda su sıcaklığında oluşan değişim : 0,200\n"
        "(PA-AP) = : -0,035\n"
    )
    ext_pa = dossier._extract_form_specific_data("pressure_acceptance", pa_text)
    assert ext_pa["pressure_acceptance"]["pa_bar"] == 0.4
    assert ext_pa["pressure_acceptance"]["pt_bar"] == 0.435
    assert ext_pa["pressure_acceptance"]["pa_minus_pt_bar"] == -0.035


def test_geometry_cross_derivation_stacked_unit_col_and_020_vpa_recovery() -> None:
    # 1) Stacked `num + unit : right_col` (`7,10 mm : 08W01`) + OD+WT -> ID cross-derivation
    pr_text = (
        "BASINÇLANDIRMA TEST RAPORU\n"
        "Test Bölüm No : BÖLÜM 2\n"
        "Boru Dış Çapı : 609,60 mm\n"
        "Boru İç Çapı\n"
        "Boru Et Kalınlığı\n"
        "7,10 mm : 08W01\n"
    )
    ext_pr = dossier._extract_form_specific_data("pressurization", pr_text)
    assert ext_pr["header"]["outside_diameter_mm"] == 609.6
    assert ext_pr["header"]["wall_thickness_mm"] == 7.1
    assert ext_pr["header"]["inside_diameter_mm"] == 595.4

    # 2) OD + ID -> WT cross-derivation
    td_text = (
        "HİDROSTATİK TEST VERİLERİ\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "Boru Dış Çapı : 355,60 mm\n"
        "Boru İç Çapı : 345,20 mm\n"
    )
    ext_td = dossier._extract_form_specific_data("test_data", td_text)
    assert ext_td["header"]["wall_thickness_mm"] == 5.2

    # 3) 020 air_acceptance recovers VpA from Vp and (VpA/Vp) - 1 when VpA is garbled ("C,:35551")
    air_text = (
        "HAVA İÇERİK TESTI KABUL RAPORU\n"
        "Test Bölüm No : BÖLÜM 1\n"
        "2.Parametreler ve Veriler:\n"
        "Vp\n"
        "Basıncı 1 Bar Değiştirmek İçin Gerekli Teorik Su Miktarı\n"
        "(m3) = : 0,126940\n"
        "VpA\n"
        "Basıncı 1 Bar Değiştirmek İçin Kullanılan Su Miktarı\n"
        "(m3) = : C,:35551\n"
        "(Vpa/Vp)-1= : 0,0522\n"
    )
    ext_air = dossier._extract_form_specific_data("air_acceptance", air_text)
    assert ext_air["air_acceptance"]["vp_m3"] == 0.12694
    assert abs(ext_air["air_acceptance"]["vpa_m3"] - 0.133566) < 1e-5
