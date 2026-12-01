# Google Drive Plan-Profil (`iş/Plan Profil`) Tam Tarama ve Hata Teşhis Raporu (74 Pafta)

Bu rapor, Google Drive'daki `iş/Plan Profil` klasöründe yer alan **9 pafta ailesine ait tüm 74 desteklenen paftanın** (**59 `.dwg`** + **15 `.pdf`**) güncel `HYDRO` plan-profil tarayıcısı ([plan_profile.py](file:///Users/macbook/Documents/Kodlama/HYDRO/HYDRO/webapp/backend/app/services/plan_profile.py) -> `scan_plan_profile_upload`) üzerinden geçirilmesiyle tespit edilen tüm hata ve anomalileri belgelemektedir.

---

## 1. Yönetici Özeti ve Kapsam

- **Klasör toplamı (94 dosya):** `59 .dwg` + `15 .pdf` (**74 desteklenen pafta**), `16 .dgn` (desteklenmiyor: 15 Kağızman + 1 Dörtyol), 4 yardımcı dosya (`.bak`, `.ctb`, `.dwl`, `.dwl2`, `.log` dahil toplam uzantı sayımı: `{.dwg: 59, .pdf: 15, .dgn: 16, .dwl: 1, .dwl2: 1, .ctb: 1, .log: 1, .bak: 1}`).
- **Genel tarama sonucu (74 pafta):** **73 OK / 1 HATA** (`BTE-TMK-KGZ-PL-MEC-DWG-0002.dwg`).
- **Tasarım basıncı (`design_pressure_bar`):** **0 / 74 (%0)** — İncelenen 9 pafta ailesinin hiçbirinde metin katmanında basınç değeri yer almadığından sistem kesit kaydında sessizce `80.0 bar` varsayılanını kullanır ([plan_profile.py#L2715](file:///Users/macbook/Documents/Kodlama/HYDRO/HYDRO/webapp/backend/app/services/plan_profile.py#L2715)).
- **İyi çalışan gruplar:**
  - **Silifke `BTE-SLF-CVL-PPL-DWG-1602_01..12.DWG` (12/12):** Tamamında `273.1 mm (10")`, `8.7 mm`, `X46 / L320` ve `1495 -> 101.9 m` süreklilik içinde doğru kotlar çıkarıldı (`_07.DWG` `30+000` bindirmesi ve `_01` karakter kodlaması hariç).
  - **Batı Karadeniz `9_Plan Profil Paftaları` (23/23):** `1219.2 mm (48")` ve segmentlere göre `14.3 / 17.5 / 20.6 mm` et kalınlıkları ile kotlar eksiksiz okundu (`24_28.DWG` hariç; metinde `Grade` ve `DP` bulunmuyor).
  - **Kağızman PDF'ler `Plan Profil/Pdf` (15/15):** Tamamında `273.1 mm`, `5.2 / 8.7 mm`, `X46 / L320` ve doğru arazi kotları okundu; ancak 4 dosyada `pypdf` sütun birleşmesinden sahte `BÖLÜM 50/16/13` etiketi ve 7 dosyada komşu pafta KP taşması oluştu.

---

## 2. Pafta Ailesi Bazında Özet

| Klasör / Aile | Adet | OK / Hata | KP=0 / Kot=0 | Çap (`OD`) mm | Et Kalınlığı (`WT`) mm | Malzeme (`Grade`) | Tespit Edilen Ana Hatalar / Anomaliler |
|---|---:|---:|---:|---|---|---|---|
| `3-PLAN PROFİLLER` (`BTE-EPG1-1731`) | 1 | 1 / 0 | 1 (`pts=0`) | `None` | `7.1` | Yok | Anahtar Plan / İndeks paftası (17 pafta aralığı, profil kotu yok — uyarı üretildi) |
| `5- PLAN PROFİLLER` (`0+4000..16163`) | 5 | 5 / 0 | 0 | `219.1` | `5.2` | `X42` | `0+4000`: yalnız `2+709..3+969`; `8000+12000`: yanlış kot bandı (`10.1..20.0 m`); `16000+16163`: yabancı `0+786,3`; proje=`BORU HATTI İŞARETLERİ` |
| `5-PLAN PROFİLLER` (`PLAN_PROFIL_PAFTALARI`) | 1 | 1 / 0 | 0 | `406.4` | `5.2` | `X52` | Çoklu pafta yığını (214,2 sn); `K-01/02` boşluktan dolayı `197.4 m` düz; proje=`BORU HATTI İŞARETLERİ` |
| `5_PLAN PROFİLLER` (`BTE-ALİ-SUR-0001-8`) | 1 | 1 / 0 | 0 | `1016.0` | **`None`** | **Yok** | Paftada `"ÇAP : 40''  API X65M"` yazılı olduğu hâlde `X65M` sondaki `M` yüzünden kaçırıldı; `WT=None`; proje=`MEVCUT DGBH` |
| `9_Plan Profil Paftaları` (`00_04..88_92`) | 23 | 23 / 0 | 0 | `1219.2` | `14.3 / 17.5 / 20.6` | Yok *(metinde yok)* | `24_28.DWG`: `24+000..28+000` yerine eğik KP satırı (`24+648,7..28+781`) seçildi |
| `PLAN PROFİLLER` (`DORTYOL`) | 1 | 1 / 0 | 0 | `762.0` | `11.1` | `X65` | `K-01` (`0+000..12+000`) boşluktan dolayı `254.6 m` düz (`PP-05..10` yalnızca `PP-06/10` PaperSpace'i taşındı) |
| `Plan Profil/Dwg` (`KGZ 0001..0015`) | 15 | **14 / 1** | **1** (`0010.dwg`) | `273.1` | `5.2 / 8.7` | `X46 / X42` | **`0002.dwg` çöktü (`code 331`)**; `0006.dwg` `12.1..20.0 m` (`ARA MESAFE`); `0007.dwg` `16` nokta; `0010.dwg` XREF yüzünden `0` KP/kot; `0001` proje=`MEVCUT 8" PT1` |
| `Plan Profil/Pdf` (`KGZ 0001..0015`) | 15 | 15 / 0 | 0 | `273.1` | `5.2 / 8.7` | `X46` | 4 dosyada sahte `BÖLÜM 50/16/13` (`0003/0008/0011/0014`); 7 dosyada komşu pafta KP taşması (`11+900..16+315`, `39+800..44+700`); `0001` proje=`MEVCUT 8" PT1` |
| `_ROOT` (`BTE-SLF-1602_01..12`) | 12 | 12 / 0 | 0 | `273.1` | `8.7` | `X46` | `_07.DWG` `24+000..30+000` (`6.000 m`, `_08` ile 2 km bindirme); `_05` `16+155..20+184`; `_01` proje adında `SÝLÝFKE ÝLÇESÝ` kodlama hatası |

---

## 3. Tüm 74 Paftada Tespit Edilen Hata ve Anomali Kök Nedenleri

### 3.1. `KGZ-0002.dwg` Çökmesi: `Invalid sort handle code 331, expected 5` (`1 / 74` Hata)
- **Etkilenen:** `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0002.dwg`.
- **Kök neden:** LibreDWG (`dwg2dxf`) çıktıdaki `_Dot` `BLOCK_RECORD` kaydında `102={BLKREFS | 331=190 | 102=}` bloğunu bozuk yazdığı için `ezdxf` `Invalid sort handle code 331, expected 5` fırlatıyor. Mevcut `_read_dxf_document` yalnız grup `5 = 0` (`Invalid handle 0.`) temizliği yapıyor, `{BLKREFS` / `SORTENTSTABLE` grup `331` tutarsızlıklarını temizlemiyor.

### 3.2. XREF Bağımlı Paftada Tüm KP Ekseni Kaybı (`KGZ-0010.dwg`)
- **Etkilenen:** `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0010.dwg`.
- **Kök neden:** Dosya içinde `9.875` adet `MTEXT` (`2270.69..2277.24` kotları, `API 5L X42`, `ÇAP: 10''` dahil) olmasına rağmen KP ekseni harici bir DGN/XREF bloğuna (`INSERT: BTE-TMK-KGZ-PL-MEC-DGN-0003`, `virtual_entities=0`) bağlanmış. Tekil DWG yüklemesinde XREF dosyası diskte olmadığı için `st=0, pts=0` dönüyor (oysa PDF eşleniği `0010.pdf` 446 istasyon ve 287 kotla eksiksiz). Ayrıca `KGZ-0007.dwg` XREF/blok ayrımı nedeniyle 149 yerine yalnız **16** kot noktası yakaladı.

### 3.3. DXF Kot Bandı Seçim Hatası: `ARA MESAFE` (`10–20 m`) Satırının Zemin Kotu Sanılması
- **Etkilenenler:** `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0006.dwg` (`el=12.1..20.0 m`, gerçek kotlar `y~2487140` bandında `2025.3..2071.8 m`!) ve `5- PLAN PROFİLLER/8000+12000.dwg` (`el=10.1..20.0 m`).
- **Kök neden ([plan_profile.py#L2040-L2070](file:///Users/macbook/Documents/Kodlama/HYDRO/HYDRO/webapp/backend/app/services/plan_profile.py#L2040-L2070)):**
  - `KGZ-0006.dwg`'de `'ZEMİN'` (`y=2484531.7`) etiketi alt tablo başlığında yer alırken, sayısal kotlar üst blokta (`y=2487140`, 223 nokta) kalmış; `zemin_y_hints` Y mesafesine baktığı için arada duran **`ARA MESAFE`** (`y=2484960.2` -> `12.06..20.00 m`) bandı `ZEMİN` etiketine daha yakın sayıldı.
  - `8000+12000.dwg`'de `'ARA MESAFE'` (`y=-3487.0`) altında 69 sayı çıkarken gerçek zemin kotları KP `x` koordinatlarıyla `<= 5.0` penceresi içine düşmediği için yalnız `ARA MESAFE` bandı (`10.08..20.00`) aday kaldı.

### 3.4. Eğik/Kademeli ve Çift Satırlı DXF KP Bandı Seçim Hataları
- **`0+4000.dwg` (`kp=2+709,9..3+969,7`, `9` nokta):** Eğimli çizim nedeniyle KP etiketleri `y=-1350`, `-1375`, `-1050`, `-1075` merdiven basamaklarına bölünmüş (`9`ar KP). Tek Y-bandı seçimi (`max(by_y.values(), key=len)`) yalnız en alttaki son 1,26 km parçayı aldı.
- **`9_Plan Profil Paftaları/24_28.DWG` (`kp=24+648,7..28+781`):** Aynı paftada iki komşu KP bandı bulunuyor: `y=23700` gerçek `24+020..28+000` (`200` etiket), `y=23550` ise eğik/kaydırılmış `24+648.7..28+781.0` (`201` etiket). Tek adet sayı fazlalığı nedeniyle yanlış bant seçildi.
- **`BTE-SLF-CVL-PPL-DWG-1602_07.DWG` (`kp=24+000..30+000`, 6 km):** `y=1075` bandında sonraki paftaya ait `30+000` etiketi bulunduğu için `28+000..30+000` bölgesi `_08.DWG` ile 2 km bindirme yaptı.
- **`16000+16163.19.dwg` (`kp=0+786,3..16+193,2`):** `0+786.26` detay etiketi tam KP satırı (`y=-3565`) hizasında bulunduğu için elenemedi ve 12 km'lik düz (`46.8 m`) hayalet kesit üretti.
- **`PLAN_PROFIL_PAFTALARI.dwg` & `DORTYOL`:** Birden fazla pafta tek DWG'de birleştirilmiş olduğundan ilk `0+000..12+000` (Dörtyol `254.6 m`) ve `12+114..36+114` (197.4 m) aralıklarında kot verisi olmayan kısımlar düz interpolasyonla doldu.

### 3.5. `BTE-ALİ-SUR-PPL-ALS-0001-8.DWG` Üstveri ve Proje Adı Kaybı
- **Etkilenen:** `5_PLAN PROFİLLER/BTE-ALİ-SUR-PPL-ALS-0001-8.DWG` (42,74 MB).
- **Bulgular:**
  - Çizimde açıkça **`"ÇAP : 40''  API X65M"`** yazılı olmasına karşın `_GRADE_RE` sonundaki `\b` sınırı `X65M` sonundaki `M` harfi nedeniyle eşleşmedi (`material_grade = ''`).
  - Et kalınlığı tablo hücreleri başlık (`ET KALINLIĞI (mm)`) altında birimsiz yazıldığı için `WT = None` kaldı.
  - Başlık seçicisi pafta notundaki `'MEVCUT DGBH'` metnini proje adı olarak aldı (`'ALİAĞA - ÜÇPINAR DOĞAL GAZ BORU HATTI (40")'` yerine). Benzer şekilde `KGZ-0001` (`DWG` ve `PDF`) `'MEVCUT 8" PT1 DGBH'`, `5-PLAN PROFİLLER` ailesi ise `'BORU HATTI İŞARETLERİ'` döndü; `BTE-SLF_01.DWG` dosyası DXF kodlaması kaynaklı `'SÝLÝFKE ÝLÇESÝ'` içeriyor.

### 3.6. Kağızman PDF'lerinde Sahte `"BÖLÜM 50/16/13"` Etiketleri ve Komşu Pafta KP Taşması
- **Sahte `explicit` kesitler:** `0003.pdf` ve `0014.pdf` -> `BÖLÜM 50`, `0008.pdf` -> `BÖLÜM 16`, `0011.pdf` -> `BÖLÜM 13`. Bunlar `fitz` metninde hiç bulunmayıp, kot kurtarma amacıyla düşülen `pypdf` metninde `"HİDROSTATİK TEST BÖLÜM NO"` başlığının alttaki sütun sayılarıyla birleşmesinden üretildi (`_SINGLE_SECTION_TEXT_RE` düşey tablo hücresi korumasına sahip değil; ayrıca birleşme testinde iki ayrı pafta `BÖLÜM 50` adıyla çakışır!).
- **Komşu pafta KP taşması:** `0004.pdf` (`11+900..16+315`), `0007.pdf` (`23+800..28+220,9`), `0008.pdf` (`27+900..32+357,7`), `0009.pdf` (`31+737,6..36+158,7`), `0011.pdf` (`39+800..44+700`), `0013.pdf` (`47+700..52+283,3`), `0014.pdf` (`51+825,3..56+360,3`) PDF'leri devam çizgisi dışındaki 200–700 m'lik komşu KP etiketlerini de kapsama kattı.

---

## 4. Tüm 74 Paftanın Tam Tarama Tablosu

> Kısaltmalar: `İst/Kot = station_count / elevation_point_count`, `OD/WT = mm`, `Süre = ms`. Tüm paftalarda `DP = Yok`.

| # | Pafta Dosyası | Boyut (MB) | Durum / Yöntem | Strateji (Taslak) | KP Aralığı (Uzunluk) | İst/Kot | Kot Min–Max (m) | OD | WT | Grade | Tespit Edilen Proje | Süre (ms) |
|---:|---|---:|---|---|---|---:|---|---:|---:|---|---|---:|
| 1 | `3-PLAN PROFİLLER/BTE-EPG1-CVL-PPL-DWG-1731.dwg` | 28.42 | OK (`dwg-libredwg-ezdxf`) | `explicit` (17) | `0+000..12+000` (66783.0m) | 0/0 | Yok | Yok | 7.1 | Yok | Yok | 7964 |
| 2 | `5- PLAN PROFİLLER/0+4000.dwg` | 25.24 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `2+709,9..3+969,7` (1259.76m) | 9/9 | 34.6..190.1 | 219.1 | 5.2 | X42 / L290 | BORU HATTI İŞARETLERİ | 4372 |
| 3 | `5- PLAN PROFİLLER/12000+16000.dwg` | 15.08 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `12+000..16+000` (4000.0m) | 217/202 | 18.4..214.0 | 219.1 | 5.2 | X42 / L290 | BORU HATTI İŞARETLERİ | 1414 |
| 4 | `5- PLAN PROFİLLER/16000+16163.19.dwg` | 8.82 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (2) | `0+786,3..16+193,2` (15406.93m) | 111/9 | 13.0..46.8 | 219.1 | 5.2 | X42 / L290 | BESIKDÜZÜ OSB DGBH | 1019 |
| 5 | `5- PLAN PROFİLLER/4000+8000.dwg` | 21.46 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `4+000..8+000` (4000.0m) | 412/316 | 52.4..404.7 | 219.1 | 5.2 | X42 / L290 | BORU HATTI İŞARETLERİ | 1541 |
| 6 | `5- PLAN PROFİLLER/8000+12000.dwg` | 18.79 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `8+000..12+000` (4000.0m) | 363/69 | 10.1..20.0 | 219.1 | 5.2 | X42 / L290 | BORU HATTI İŞARETLERİ | 3348 |
| 7 | `5-PLAN PROFİLLER/PLAN_PROFIL_PAFTALARI.dwg` | 194.28 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (7) | `12+114..97+527,2` (85413.14m) | 3227/1129 | 83.4..418.7 | 406.4 | 5.2 | X52 / L360 | BORU HATTI İŞARETLERİ | 214193 |
| 8 | `5_PLAN PROFİLLER/BTE-ALİ-SUR-PPL-ALS-0001-8.DWG` | 42.74 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (3) | `0+000..32+795,3` (32795.3m) | 1631/1222 | 31.3..396.6 | 1016.0 | Yok | Yok | MEVCUT DGBH | 47468 |
| 9 | `9_Plan Profil Paftaları/00_04.DWG` | 1.63 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `0+000..4+097,3` (4097.34m) | 201/201 | 444.6..642.9 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1958 |
| 10 | `9_Plan Profil Paftaları/04_08.DWG` | 1.69 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `4+000..8+000` (4000.0m) | 201/199 | 485.2..640.1 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2123 |
| 11 | `9_Plan Profil Paftaları/08_12.DWG` | 1.53 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `8+000..12+000` (4000.0m) | 201/199 | 396.0..656.2 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2140 |
| 12 | `9_Plan Profil Paftaları/12_16.DWG` | 1.44 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `12+000..16+000` (4000.0m) | 201/199 | 398.5..612.7 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2132 |
| 13 | `9_Plan Profil Paftaları/16_20.DWG` | 3.13 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `16+000..20+000` (4000.0m) | 201/199 | 334.5..607.1 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 3708 |
| 14 | `9_Plan Profil Paftaları/20_24.DWG` | 1.14 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `20+000..24+000` (4000.0m) | 201/199 | 211.0..593.6 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1502 |
| 15 | `9_Plan Profil Paftaları/24_28.DWG` | 2.75 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `24+648,7..28+781` (4132.29m) | 201/201 | 122.6..364.9 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 3367 |
| 16 | `9_Plan Profil Paftaları/28_32.DWG` | 1.77 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `28+000..32+000` (4000.0m) | 201/199 | 125.3..431.9 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2613 |
| 17 | `9_Plan Profil Paftaları/32_36.DWG` | 1.22 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `32+000..36+000` (4000.0m) | 201/199 | 133.9..356.6 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1672 |
| 18 | `9_Plan Profil Paftaları/36_40.DWG` | 1.61 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `36+000..40+000` (4000.0m) | 201/199 | 121.1..352.6 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2211 |
| 19 | `9_Plan Profil Paftaları/40_44.DWG` | 0.98 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `40+000..44+000` (4000.0m) | 201/199 | 164.3..278.8 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1650 |
| 20 | `9_Plan Profil Paftaları/44_48.DWG` | 2.36 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `44+000..48+000` (4000.0m) | 201/199 | 131.2..291.5 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 3139 |
| 21 | `9_Plan Profil Paftaları/48_52.DWG` | 1.08 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `48+000..52+000` (4000.0m) | 201/200 | 53.0..174.8 | 1219.2 | 20.6 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1565 |
| 22 | `9_Plan Profil Paftaları/52_56.DWG` | 1.50 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `52+000..56+000` (4000.0m) | 201/199 | 91.2..342.1 | 1219.2 | 20.6 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2178 |
| 23 | `9_Plan Profil Paftaları/56_60.DWG` | 1.57 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `56+000..60+000` (4000.0m) | 201/199 | 49.4..373.9 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2360 |
| 24 | `9_Plan Profil Paftaları/60_64.DWG` | 1.14 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `60+000..64+000` (4000.0m) | 201/199 | 100.9..495.2 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1364 |
| 25 | `9_Plan Profil Paftaları/64_68.DWG` | 0.64 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `64+000..68+000` (4000.0m) | 201/199 | 283.8..653.4 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1061 |
| 26 | `9_Plan Profil Paftaları/68_72.DWG` | 0.73 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `68+000..72+000` (4000.0m) | 201/200 | 537.8..700.9 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1385 |
| 27 | `9_Plan Profil Paftaları/72_76.DWG` | 0.63 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `72+000..76+000` (4000.0m) | 201/200 | 427.9..628.3 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1423 |
| 28 | `9_Plan Profil Paftaları/76_80.DWG` | 0.88 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `76+000..80+000` (4000.0m) | 201/200 | 121.4..429.1 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1602 |
| 29 | `9_Plan Profil Paftaları/80_84.DWG` | 1.58 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `80+000..84+000` (4000.0m) | 201/189 | 112.9..378.0 | 1219.2 | 17.5 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 2311 |
| 30 | `9_Plan Profil Paftaları/84_88.DWG` | 0.97 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `84+000..88+000` (4000.0m) | 201/200 | 274.6..426.6 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1696 |
| 31 | `9_Plan Profil Paftaları/88_92.DWG` | 0.87 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `88+000..92+000` (4000.0m) | 201/200 | 280.5..953.8 | 1219.2 | 14.3 | Yok | BATI KARADENİZ DOĞAL GAZ BORU HAT... | 1576 |
| 32 | `PLAN PROFİLLER/DORTYOL_FAZ2_PP_5_6_7_8_9_10_MCK.dwg` | 49.72 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (3) | `0+000..35+584,2` (35584.21m) | 713/454 | 39.8..343.3 | 762.0 | 11.1 | X65 / L450 | DÖRTYOL FSRU 30" DOĞAL GAZ BORU H... | 53819 |
| 33 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0001.dwg` | 3.15 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `0+000..4+002,3` (4002.3m) | 210/205 | 1858.8..1908.1 | 273.1 | 8.7 | X46 / L320 | MEVCUT 8" PT1 DGBH | 3027 |
| 34 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0002.dwg` | 3.14 | **HATA** (`cad_parse_error`) | — | — | — | — | — | — | — | — | 6522 |
| 35 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0003.dwg` | 3.26 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `8+003,1..12+006,5` (4003.35m) | 208/202 | 1884.0..1950.8 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 3315 |
| 36 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0004.dwg` | 4.49 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `12+006,5..16+014,2` (4007.67m) | 207/199 | 1943.5..1974.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5070 |
| 37 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0005.dwg` | 5.51 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `16+000..20+000` (4000.0m) | 207/200 | 1973.5..2036.2 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 7676 |
| 38 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0006.dwg` | 3.82 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `20+026..24+031,4` (4005.41m) | 208/198 | **12.1..20.0** | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 3671 |
| 39 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0007.dwg` | 5.79 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `24+031,4..28+058,1` (4026.63m) | 212/16 | 2028.4..2104.6 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5527 |
| 40 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0008.dwg` | 6.98 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `28+000..32+000` (4000.0m) | 207/202 | 2081.6..2203.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5584 |
| 41 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0009.dwg` | 8.55 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `32+100,9..36+158,7` (4057.74m) | 209/190 | 2136.1..2428.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 7270 |
| 42 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0010.dwg` | 5.11 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `0+000..12+000` (12000.0m) | **0/0** | Yok | 273.1 | Yok | X42 / L290 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5947 |
| 43 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0011.dwg` | 5.82 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `40+000..44+000` (4000.0m) | 216/201 | 2118.9..2214.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5159 |
| 44 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0012.dwg` | 11.09 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `44+207,4..48+226,9` (4019.54m) | 210/199 | 2149.1..2247.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 7836 |
| 45 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0013.dwg` | 12.22 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `48+226,9..52+283,3` (4056.33m) | 218/196 | 1705.6..2143.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 10387 |
| 46 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0014.dwg` | 17.62 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `52+283,3..56+360,3` (4077.04m) | 241/212 | 1270.1..1740.4 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 11847 |
| 47 | `Plan Profil/Dwg/BTE-TMK-KGZ-PL-MEC-DWG-0015.dwg` | 3.47 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `56+360,3..57+934,2` (1573.9m) | 89/77 | 1197.5..1265.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 3016 |
| 48 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0001.pdf` | 1.05 | OK (`text-layer`) | `auto_split` (1) | `0+000..4+002,3` (4002.3m) | 434/161 | 1858.9..1908.1 | 273.1 | 8.7 | X46 / L320 | MEVCUT 8" PT1 DGBH | 6138 |
| 49 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0002.pdf` | 0.68 | OK (`text-layer`) | `auto_split` (1) | `3+986,1..8+003,1` (4017.0m) | 430/166 | 1858.5..1898.2 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5301 |
| 50 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0003.pdf` | 1.01 | OK (`text-layer`) | `explicit` (1) | `8+000..12+006,5` (4006.5m) | 437/154 | 1884.2..1950.8 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 3611 |
| 51 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0004.pdf` | 1.14 | OK (`text-layer`) | `auto_split` (1) | `11+900..16+315` (4415.0m) | 439/161 | 1947.4..1974.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5929 |
| 52 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0005.pdf` | 1.35 | OK (`text-layer`) | `auto_split` (1) | `16+000..20+100` (4100.0m) | 434/137 | 1974.8..2035.9 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 6975 |
| 53 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0006.pdf` | 0.79 | OK (`text-layer`) | `auto_split` (1) | `20+000..24+031,4` (4031.4m) | 439/140 | 2022.1..2071.7 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 5432 |
| 54 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0007.pdf` | 1.02 | OK (`text-layer`) | `auto_split` (1) | `23+800..28+220,9` (4420.9m) | 467/149 | 2033.8..2107.6 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 6182 |
| 55 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0008.pdf` | 1.49 | OK (`text-layer`) | `explicit` (1) | `27+900..32+357,7` (4457.7m) | 444/161 | 2079.2..2203.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 7845 |
| 56 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0009.pdf` | 1.62 | OK (`text-layer`) | `auto_split` (1) | `31+737,6..36+158,7` (4421.1m) | 455/158 | 2098.1..2428.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 8703 |
| 57 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0010.pdf` | 1.34 | OK (`text-layer`) | `auto_split` (1) | `36+000..40+189,8` (4189.8m) | 446/287 | 2197.5..2375.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 6267 |
| 58 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0011.pdf` | 1.57 | OK (`text-layer`) | `explicit` (1) | `39+800..44+700` (4900.0m) | 468/237 | 2125.6..2214.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 8416 |
| 59 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0012.pdf` | 1.99 | OK (`text-layer`) | `auto_split` (1) | `44+000..48+226,9` (4226.9m) | 453/168 | 2143.3..2246.9 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 10635 |
| 60 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0013.pdf` | 2.31 | OK (`text-layer`) | `auto_split` (1) | `47+700..52+283,3` (4583.3m) | 484/143 | 1705.6..2143.3 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 11863 |
| 61 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0014.pdf` | 2.83 | OK (`text-layer`) | `explicit` (1) | `51+825,3..56+360,3` (4535.0m) | 545/243 | 1265.0..1740.4 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 13701 |
| 62 | `Plan Profil/Pdf/BTE-TMK-KGZ-PL-MEC-DWG-0015.pdf` | 0.96 | OK (`text-layer`) | `auto_split` (1) | `56+000..57+934,2` (1934.2m) | 197/58 | 1198.4..1265.0 | 273.1 | 5.2 | X46 / L320 | KAĞIZMAN İLÇESİ DOĞAL GAZ BORU HA... | 4751 |
| 63 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_01.DWG` | 7.67 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `0+000..4+034,4` (4034.39m) | 265/265 | 1407.0..1495.0 | 273.1 | 8.7 | X46 / L320 | SÝLÝFKE ÝLÇESÝ DOGAL GAZ BORU HAT... | 11296 |
| 64 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_02.DWG` | 8.08 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `4+034,4..8+055,1` (4020.73m) | 296/294 | 1409.1..1473.0 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HATTI | 11794 |
| 65 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_03.DWG` | 7.54 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `8+000..12+000` (4000.0m) | 277/276 | 1391.1..1510.9 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HATTI | 12513 |
| 66 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_04.DWG` | 10.95 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `12+000..16+000` (4000.0m) | 310/307 | 1305.0..1465.4 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HATTI | 18678 |
| 67 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_05.DWG` | 8.54 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `16+155,2..20+184,5` (4029.33m) | 330/328 | 1067.3..1305.0 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 13375 |
| 68 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_06.DWG` | 13.32 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `20+000..24+000` (4000.0m) | 302/302 | 1041.5..1120.4 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 21893 |
| 69 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_07.DWG` | 13.80 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `24+000..30+000` (6000.0m) | 335/333 | 893.2..1041.6 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 21238 |
| 70 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_08.DWG` | 11.74 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `28+000..32+000` (4000.0m) | 316/316 | 793.1..910.4 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 22236 |
| 71 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_09.DWG` | 6.48 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `32+000..36+000` (4000.0m) | 297/296 | 701.4..794.0 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 10792 |
| 72 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_10.DWG` | 6.40 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `36+000..40+000` (4000.0m) | 250/250 | 530.3..710.6 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HAT... | 10970 |
| 73 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_11.DWG` | 5.67 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `40+000..44+000` (4000.0m) | 275/275 | 302.6..530.3 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HATTI | 10676 |
| 74 | `_ROOT/BTE-SLF-CVL-PPL-DWG-1602_12.DWG` | 5.24 | OK (`dwg-libredwg-ezdxf`) | `auto_split` (1) | `44+000..46+245,8` (2245.83m) | 150/93 | 101.9..304.4 | 273.1 | 8.7 | X46 / L320 | SİLİFKE İLÇESİ DOGAL GAZ BORU HATTI | 9951 |

---

## 5. Sonraki Düzeltme Aksiyon Listesi (`P0 / P1`)

1. **DXF `331` / `{BLKREFS` Kurtarma (`KGZ-0002.dwg`):** `_sanitize_dxf_zero_handles` akışına `BLOCK_RECORD` içindeki bozuk `{BLKREFS` / `331` / `SORTENTSTABLE` temizliği veya ham DXF metin yedek okuyucusu ekle.
2. **DXF Zemin Kotu Bandı Seçimini `ARA MESAFE` Satırından Kurtar (`KGZ-0006.dwg`, `8000+12000.dwg`):** `ARA MESAFE` / `TOPLAM MESAFE` / `YATAY MESAFE` etiketli Y bantlarını aday kümesinden hariç tut; `zemin_y_hints` uzaklığı yerine gerçek kot aralığı / eğri tutarlılığını skorla ve `x` eşleştirme toleransını (`<= 5.0 -> <= 12.0`) genişlet.
3. **Eğik / Kademeli ve Çift Satırlı DXF KP Şeridi Seçimi (`0+4000.dwg`, `24_28.DWG`, `16000+16163`, `1602_07`):**
   - Eğimli paftalarda birden çok Y bandını birleştirme desteği (`0+4000.dwg`) ekle.
   - `24_28.DWG` ve `1602_07.DWG` için düzgün artan / yuvarlak (`+000`) ana KP şeridini, eğik/ara mesafe (`+648.7`) şeridine tercih et.
4. **Malzeme Sınıfında `X65M` ve Proje Adı / Kodlama İyileştirmeleri (`BTE-ALİ`, `KGZ-0001`, `SLF-01`):**
   - `_GRADE_RE`'ye opsiyonel `M` soneki (`X65M`, `X70M`, `L450M`) ve `BTE-ALİ` için birimsiz `ET KALINLIĞI` hücre okuma ekle.
   - `MEVCUT ... DGBH` ve `BORU HATTI İŞARETLERİ` başlıklarını proje adı seçiminden düşür; Windows-1254 (`Ý` -> `İ`) normalizasyonu ekle.
5. **Kağızman PDF'lerde Sahte `BÖLÜM 50/16/13` Önleme (`0003/0008/0011/0014.pdf`):** `pypdf` düşey sütun birleşmesiyle gelen sahte tekil bölüm etiketlerini kapat (`fitz` metninde doğrulanmayan `single_lbl`'yi kabul etme) ve komşu pafta KP sınır taşmalarını (`> 4200 m`) kırp.
6. **XREF Eksikliği Uyarısı (`KGZ-0010.dwg`) & DGN Kapsamı (16 dosya):** Harici XREF `INSERT`'i 0 entity döndürüp `st == 0` olduğunda kullanıcıya açık `"Harici XREF eksikliği; lütfen PDF paftasını yükleyin"` uyarısı ver; `.dgn` dosyaları için dönüştürme veya kullanıcı yönlendirmesi ekle.
