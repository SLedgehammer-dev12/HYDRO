# Changelog

## 2.10.6 - 2026-12-11

### Added / Fixed

- **Taranmış Çizgi Grafikli Hidrostatik Test Profili OCR Desteği (`scanned_profile_ocr.py`, `plan_profile.py`)**:
  - Pozantı tarzı Excel/çizgi grafikli taranmış hidrostatik test profili PDF'leri (`BÖLÜM 1/2/5/6`, `SECTION N`) için grafik tespit, çoklu KP satırı/token ayırma, Y-ekseni doğrusal kot kalibrasyonu, mavi profil eğrisi renk yedeği, dipnot et kalınlığı (`NOT: Boru et kalınlığı ... mm`) okuma ve 4 yönlü özet çapraz doğrulama uyarıları eklendi.
  - Kiril homoglifi / virgül-braket OCR normalizasyonu ve Linux Tesseract kelime-satır birleştirme (`_merge_tesseract_word_tokens`) eklendi; saf raster PDF'lerin vektör CAD ayrıştırıcısına yanlış düşmesi engellendi.
- **Boru Kotu (`pipe_elev_m`) Önceliği ve Tek Kot Varsayımı (`scanned_profile_ocr.py`, `vector_profile_parser.py`, `profile_parsers.py`, `plan_profile.py`, `hydraulic_audit.py`)**:
  - Hem taranmış/vektör profil çıktılarında hem DXF (`BORU ÜST KOTU` / `BORU KOTU` / `PIPE TOP`) ve yapılandırılmış tablolarda boru kotu önceliklendirildi.
  - Yalnızca tek bir kot/elevation değeri veya bandı bulunan tüm profil kaynaklarında (taranmış OCR, vektör PDF, CSV/Excel/GeoJSON/KML/LandXML, DXF ve hidrolik denetim girişi) bu kot doğrudan `pipe_elev_m` olarak kabul edilir.
- **Linux/Docker RapidOCR & Çoklu Plan-Profil Paralel Tarama (`requirements-ocr.txt`, `PlanProfilePanel.tsx`, `PlanProfileScanModal.tsx`, `kp.ts`)**:
  - Web sunucusu (Linux `python:3.12-slim`) ortamında `rapidocr-onnxruntime` etkinleştirildi.
  - Çoklu plan-profil tarama kuyruğu sırayı koruyan 3 işçili paralel havuza alındı ve 50/50 sayfa türü beraberliğinde (`planKindCount > hydroKindCount`) taslakların yanlışlıkla silinmesi düzeltildi.

## 2.10.5 - 2026-12-10

### Fixed

- **Çift Formlu (`strength` + `pressurization`) Basınçlandırma Ayrımı & Ölçüm Noktası Penceresi (`dossier.py`, `form_details.py`, `MonitoringFormEditor.tsx`)**:
  - `pressurization` formu bulunduğunda Madde 14.2 (`%95 → %100`) kontrolü ve `v_added_m3` / kademe / P-V dökümü yalnızca `pressurization` formundan hesaplanır (`strength` ön kademe formu ile toplanmaz).
  - `st_window` (*Basınçlandırma Test Basıncı Penceresi*), `st_pv` ve `st_hold` bulguları `pressurization` formuna taşındı ve ölçüm noktasındaki minimum gereken basıncı (`p_min_bar`) kontrol edecek şekilde güncellendi; `strength` formunda ön kademe bilgi kartı (`st_prestage_info`) ve `Vp/VpA` kontrolü korundu.
  - `MonitoringFormEditor.tsx` içinde `strength` ön kademesi için sahte `"Sapma Aşıldı"` / `"Kontrol"` uyarıları kaldırılıp `"Ön Kademe"` rozeti ve Madde 14.2 `%95 → %100` kırılımı eklendi.
- **`Basınç Pompası Yeri` Eşleştirmesi & Hizan Raporları (`dossier.py`, `form_details.py`)**:
  - `Basınç Pompası Yeri` sayısal başlık KP/istasyonu veya başlık numarası üzerinden çözümlenerek bitiş noktasından basılan kesitlerde `END_PUMP_LOCATION` doğru seçilir.
  - Hizan `.xls` `BASINÇLANDIRMA` 6 sütunlu satırlarında kümülatif su hacminin `nums[3]` yerine sıcaklık sütunundan (`13.0`) okunması hatası giderildi.
  - Hizan 1, 3–9 `DENGELEME` raporlarındaki 2 problu 8 sütunlu satırlarda `Avg. Toprak` / `Avg. Boru` değerleri doğrudan okunur; eksikse aynı zaman damgalı boru prob ortalaması fallback olarak kullanılır.

## 2.10.4 - 2026-12-10

### Fixed

- **Şartname Madde 14.2 (`%95 → %100` SMYS/Hedef Basınç) Basınç-Hacim Kontrolü (`dossier.py`, `form_details.py`)**:
  - `dossier.py` içindeki `strength_eval` ve `pressurization_volume` kontrolü, dolum sayacı ile geometrik `Vt` farkını `%0,2` ile sınırlamak yerine `pressurization_monitor.evaluate_pressurization_ramp(...)` üzerinden `%95 → %100` aralığında basılan net su hacminin toplam dolum hacmine oranını (`≤ %0,20`) kontrol edecek şekilde güncellendi.
  - Çok kademeli basınçlandırmalarda kümülatif hacim sıfırlanmaları normalize edildi; ara satırında zaman damgası olmayan formlarda sahte rampa hızı ihlali üretilmesi engellendi.
  - `profile_eval` (`p_min_bar`, `p_max_bar`, `p_100_smys_bar`) ile `strength_eval` / `form_details.py` (`st_window`) arasındaki anahtar uyuşmazlığı giderildi.

## 2.10.3 - 2026-12-09

### Fixed

- **macOS `HydroWeb.app` CAD (`.dxf` / `.dwg`) & `numpy` Paketleme Hatası (`requirements.txt`, `requirements-dev.txt`, `HydroWeb.spec`, `plan_profile.py`, `desktop_launcher.py`)**:
  - `numpy` 2.5.x + `PyInstaller 6.12.0` birleşiminde macOS arm64 paketinde oluşan `ImportError: cannot load module more than once per process` hatasını önlemek için `numpy>=1.26.4,<2.5` ve `pyinstaller==6.20.0` sabitlendi.
  - `HydroWeb.spec` içinde `ezdxf`, `numpy` ve `scipy` paketleri macOS (`darwin`) için de `collect_all(...)` ile tam paketlenmeye alındı.
  - `plan_profile.py` içinde `ezdxf` dışı `ImportError` nedenlerinin yanlışlıkla `"ezdxf paketi gerekli"` şeklinde maskelenmesi giderildi; `desktop_launcher.py --self-test` içine `numpy` + `ezdxf` doğrulaması eklendi.

## 2.10.2 - 2026-12-09

### Added

- **Sadeleştirilmiş Arayüz, Gizlenebilir Sol Menü, Yeniden Boyutlandırılabilir Form Tabloları ve 1:1 3D Arazi Motoru**:
  - Sol menü 3 çizgili hamburger ikonu ile gizlenip açılabilir hale getirildi; üst çubuktaki tekrar eden test bölümü kısayolu kaldırıldı ve tipografi/buton kontrastları güçlendirildi.
  - Tüm BOTAŞ form tablolarına ekran çözünürlüğüne göre yükseklik/yoğunluk ayarlanabilen `ResizableFormTableShell` eklendi.
  - `Hydrostatik Test Section` 3D motoru (kesit renklendirme, arazi örgüsü, boru hattı, başlık/kuyu ve kamera önizlemeleri) hem Plan-Profil hem Hidrostatik Test Profili akışlarına birebir taşındı.
- **Mukavemet Test Raporu (Form 019) Adım Adım Hesap & Hata Analizi Paneli (`dossier.py`, `form_details.py`, `MonitoringFormEditor.tsx`)**:
  - `calculations["strength"]` ile çok kademeli basınçlandırma su toplamı, `V_dolum + V_ilave = V_toplam` vs Geometrik `Vt` sapma formülü, maksimum basınç penceresi ve gömülü `Vp / VpA` kontrolü 019 formunun üstünde canlı olarak gösterilir; P-V tablosuna `Not / Açıklama` sütunu eklendi.

### Fixed

- **Excel Özel KP Sayı Biçimi (`2. Başlık Yeri / KP`) (`report_ocr.py`, `form_details.py`)**: `##0\+000`, `0\+000`, `####\+###` gibi özel Excel sayı biçimlerindeki ham metre değerleri (`250750.6989`) artık `250+751` KP biçiminde doğru okunur.
- **Form 015 (`Hidrostatik Test Verileri`) `Form Tarihi` Yenileme (`SectionFormPage.tsx`, `dossier.py`)**: Form üzerinde düzenleme yapılmışken veya yerel taslak varken `Doküman Tara` çalıştırıldığında `form_date` ve taranan alanların ekrana anında yansıması sağlandı.
- **Form 020 (`Hava İçerik Testi`) Su Özelliği Backend Senkronizasyonu (`dossier.py`, `AirPage.tsx`, `queries.ts`, `AcceptanceFormEditor.tsx`)**: Detay hesaplayıcıda backend (`table_v1`, `coolprop`, `gail`, `institutional`) veya manuel `A` değiştirildiğinde oturuma anında kaydedilir ve Form 020 `Program Hesabı` + `air_a_match` karşılaştırması yeni `A` değeriyle canlı güncellenir.
- **Form 022 (`Basınç Testi Kabul Raporu`) Sıcaklık Aktarımı ve Şeffaflığı (`dossier.py`, `PressurePage.tsx`, `AcceptanceFormEditor.tsx`)**: Form 021'in son 24 saatlik penceresinden türetilen ortalama su sıcaklığı artık `session.inputs.pressure.temperature_c` alanına yazılır; `PressurePage` sessiz `20 °C / 80 bar` varsayımından arındırılarak kullanılan `T`, `P` ve kaynak bilgilerini açıkça gösterir.

## 2.10.1 - 2026-12-09

### Fixed

- **Excel Rapor Kontrolü Gerçek Değer Okuma & Form 020 `Vt` Önceliği (`report_ocr.py`, `dossier.py`, `form_details.py`)**:
  - **Tam `datetime` ve Mikrosaniye Yuvarlama (`DOLUM R`, `DENGELEME T`, `BASINÇ TESTİ`, `BOŞALTMA`)**: Excel'de tam tarih+saat (`YYYY-MM-DD HH:MM:SS.ffffff`) biçiminde saklanan satırlar artık mikrosaniye kayması yuvarlanarak tüm zaman serisi tablolarına ve tek satırlı pig kayıtlarına eksiksiz aktarılır.
  - **Hava İçerik Testi (Form 020) `Vt` Kaynağı & `+ 2TB = <toplam>` Ayrıştırma**: Form 020'de `Vt` değeri artık başlık satırı yerine öncelikli olarak **`2.Parametreler ve Veriler:`** bölümünden (`Geometrik Hacmi`) okunur; `611,16 + 2TB = 624,66` ve `472,55 + 2TB = 482,88` gibi bileşik toplam ifadelerinde `=` sonrası gerçek toplam değer alınır.
  - **Mukavemet Testi (Form 019) Sütun Hizalama & Devam Sayfaları**: `_detect_pressurization_schema` ile `İlk Basınç` (`-----`), `Son Basınç`, `Kullanılan/Toplam Su Hacmi` ve `Su Sıcaklığı` sütunları kaymadan okunur; boş devam sayfalarındaki `00:00:00` başlık satırları temizlenir ve `MUKAVEMET TEST 5` gibi şablon sayfaları doğru sınıflandırılır.
  - **Form 021/022 & `KUR-002` Hatalı Uyarı/Red Giderimi**: Form 021 başındaki 2 saatlik 15 dakikalık bekleme bloğu Madde 14.3 olarak doğrulanır; `PA = -0,05 bar` negatif basınç değişimi, `(PA-   P)=` biçimli fark etiketi, `4.Sonuç` + `"Test Kabul Edilmiştir"` kararı, `VERİ` sayfasındaki `bar` cinsinden SMYS basıncı, `0 m` kullanılmayan et kalınlığı satırları, tablo dışı `O43` yardımcı hücresi ve `ÇİĞLENME NOKTASI` başlığındaki `40"` boru çapının `40.0 °C` olarak yanlış okunması düzeltildi.

## 2.10.0 - 2026-12-09

### Added

- **Çoklu Test Bölümü NGTL 5007 Hidrolik Kontrol Motoru (`hidrostatik_test/domain/hydraulic_audit.py`, `webapp/backend/app/services/hydraulic_audit.py`)**:
  - `Hydrostatik Test Section` projesindeki NGTL 5007 / ASME B31.8 hidrolik kontrol hesapları (`Pmin/Pmax/Ps/Pe`, hidrostatik yük $\Delta P$, Barlow %100 SMYS, $\sigma_{\text{hoop}}$, muhafazakâr ve yerel KP SMYS, çoklu WT hacim dağılımı, $1.33\times P_{\max}$, $A/B$ katsayıları, $V_p$, $dP/dT$, $V_{0.2\%}$, Madde 10.4.3 sıcaklık probları, kaskad su yeniden kullanımı) HYDRO çekirdeğine adapte edildi.
  - `POST /api/projects/plan-profile/commit` ve `POST /api/projects/{id}/sections/batch` akışlarına test bölümü oluşturulduğunda otomatik (non-blocking) hidrolik kontrol kancası eklendi.
- **Profil Oluşturma, Çoklu Format Okuma ve DP Otomatik Bölümleme (`section_optimizer.py`, `profile_parsers.py`, `ProfileSectionerPanel.tsx`, `InteractiveProfileChart.tsx`)**:
  - Excel/CSV/TXT/NCN, KML/KMZ ve GeoJSON/GPX/LandXML profil okuyucuları `plan-profile/scan` boru hattına bağlandı.
  - Kayıtlı `master_alignment` veya sıfırdan manuel profil üzerinde NGTL 5007 DP otomatik bölümleme (`/sectioning/optimize`, `/sectioning/evaluate`, `/sectioning/commit`) ve sürüklenebilir/kilitlenebilir 2D SVG kot + basınç zarfı grafiği eklendi.
- **Manuel Boru & Malzeme Girişi (`PipeMaterialParamBar.tsx`)**:
  - OCR'da okunamayan OD, WT, SMYS, Malzeme Sınıfı, Tasarım Basıncı ($P_d$) ve Lokasyon Sınıfı için uyarı rozetleri, **ASME B36.10 6"–80"** (30 çap) ve **API 5L PSL2 Gr.B–X120** (12 kalite) hızlı seçimi ve **Canlı Hidrolik Basınç Penceresi** eklendi.
- **Kurumsal Hidrolik Rapor Merkezi (`hydraulic_report_export.py`, `HydraulicAuditPanel.tsx`, `ReportsPage.tsx`)**:
  - Detaylı Hidrolik PDF (A4 kapak + imza bloğu + %100 SMYS referans tablosu + özet + bölüm başına A4 hesap sayfası + A3 yatay 2D kot/basınç grafiği), A3 Genel Profil PDF ve formül-enjeksiyon korumalı 7 sekmeli canlı formüllü Excel dışa aktarımı eklendi.

## 2.9.7 - 2026-12-08

### Added & Changed

- **Kuyrukta Dosya Bazlı & Genel Yüzde İlerleme Barı (`plan_profile_queue.py`, `projects.py`, `api.ts`, `PlanProfileQueueList.tsx`, `PlanProfilePanel.tsx`, `PlanProfileScanModal.tsx`)**:
  - `PlanProfileScanQueue` (`max_workers=4`) çift disk kopyalamasını kaldırdı (`scan_plan_profile_staged_file`), `GET /api/projects/plan-profile/scan-jobs/{job_id}` `async def` yapıldı ve her iş için canlı monotonik `progress` (`stage`, `percent`, `detail`, `pages_done`, `pages_total`, `engine`, `orientation_deg`, `elapsed_s`) eklendi.
  - Tüm PDF/DWG/DXF/görsel yüklemeleri 700 ms polling + 3 geçici hata retry'ı + `AbortController` ile çalışır; kuyruk üstünde **genel ilerleme yüzdesi barı + geçen/kalan ETA**, her dosya satırında **canlı yüzde barı + aşama/sayfa/motor/yön** gösterilir.
- **Yerleşik LibreDWG (`dwg2dxf`) Paketleme (`HydroWeb.spec`, `release.yml`, `plan_profile.py`)**:
  - macOS (`@loader_path` dylib relocation + codesign) ve Windows (`dwg2dxf.exe` + companion DLLs) release derlemelerine yerleşik `bundled_bin` paketlemesi ve `_find_dwg2dxf` otomatik keşfi eklendi.

### Fixed

- **PDF OCR 2–10× Hızlandırma & Zaman Aşımı Düzeltmesi (`scanned_profile_ocr.py`, `report_ocr.py`, `plan_profile.py`, `vector_profile_parser.py`)**:
  - Dinamik preflight DPI (`160` dikey / `120` yatay, ≤ 24M px) ile A3 taranmış sayfaların `> 2800 px` sınırını aşıp sayfa başına 25–60+ karolu OCR'a patlaması giderildi (11 sayfalık Hizan PDF: 46–300+ sn → **19–23 sn**, 11/11 bölüm).
  - Tek geçişli metin katmanı kontrolü (`_pdf_has_embedded_text`), `tried_scanned_fallback` çift tarama koruması, `_classification_text` korunumu, kapak sayfası toleranslı erken çıkış, `pypdfium2`/`fitz`/`RapidOCR` thread kilidi, Quartz 36M-px tavanı ve macOS'ta Apple Vision önceliği eklendi.
- **DWG/DXF Hızlandırma & Bozuk Dosya Kurtarma (`plan_profile.py`)**:
  - Survey-cloud katman eleme (`Y_KOT_NOKTASI`, `NKOT`, `N_TAKEOMETRI`, `UCGEN_MODEL`, `EGRI_1M/2M`) ve `bisect` $O(\log K)$ KP/kot eşleştirmesiyle gerçek BOTAŞ DWG paftaları **4–7 sn**'ye indirildi.
  - İzole ASCII çalışma dizini (`input.dwg`), pozitif exit code'da `EOF` kontrollü DXF kabulü, tüm dönüşüm/timeout/parse hatalarında `-m` kurtarma yedeği ve `latin-1` + güvenli satır bölme (`0x85`/`∅` bozulmaz) + group code `5`/`105` desteği eklendi.

## 2.9.6 - 2026-12-08

### Fixed

- **Çok Sayfalı Taranmış Hidrostatik Test Profili PDF'lerinin Tek Bölüme Çökmesi (`scanned_profile_ocr.py`, `report_ocr.py`, `plan_profile.py`, `_pyinstaller_hook.py`, `HydroWeb.spec`)**:
  - **Apple Quartz 200-DPI Render Düzeltmesi (`report_ocr.py`)**: `CGPDFPageGetDrawingTransform` 72 DPI üzerine büyütme yapmadığı için Quartz yedek çiziminin neredeyse boş çıkması `CGContextScaleCTM(ctx, scale, scale)` eklenerek giderildi.
  - **OS Yerel Render & OCR Eşitlemesi (`scanned_profile_ocr.py`)**: `_iter_pdf_page_images` içine `fitz`/`pypdfium2` yokluğunda macOS Quartz / Windows WinRT PDF yedeği eklendi (`pypdfium2` `bitmap.close()` sızıntı düzeltmesiyle); Windows Python 3.13 paketleri için `_run_windows_winrt_tokens` (MTA/timeout korumalı `_run_winrt_coro` + `finally: close()`) ve macOS `ocrmac` dil-fallback retry eklendi.
  - **Sayfa Bazlı Hidrostatik Metin Yedeği (`plan_profile.py`)**: `scanned_profile_ocr` başarısız olsa bile `report_ocr.extract_text` çıktısı tek metne düzleştirilmeden önce `_parse_multipage_hydrotest_text_pages` (`safe_mode != "detailed_plan_profile"`) ile her sayfadan `SECTION`/`BÖLÜM`, `EM:` aralığı, `Hs/Hmax/Hmin/He` ve et kalınlığı kurtarılır; `_try_scanned_profile_fallback` hataları artık `logger.warning(..., exc_info=True)` ile loglanır.
  - **Parser & Paketleme İyileştirmeleri**: Birleşik `"5,20 mm / 1995,58 m"` WT+uzunluk token'ları, tireli `SECTION-13`, boşluklu `EM: 31 + 138,40`, alt antetli sayfalarda `_score_orientation` 180° rotasyon skoru, `numpy 2.x` (`numpy._core`) PyInstaller hook/spec yolları ve macOS `CoreFoundation` paketlemesi düzeltildi.

## 2.9.5 - 2026-12-06

### Added & Changed

- **Çok-Sinyalli Pafta Sınıflandırma & Detaylı Plan-Profil / Hidrostatik Test Profili Ayrımı (`plan_profile.py`, `kp.ts`, `PlanProfilePanel.tsx`, `PlanProfileScanModal.tsx`)**:
  - `Jeolojik Etüt`, `Kazı Sınıfı`, `Zemin Özgül Direnci`, `SOME / Yatay Kurp` ve çok bantlı profil tablosu sinyalleri ile `Hidrostatik Test Profili`, `Hs/He/Hmax/Hmin`, `Section N` ve `EM/YM` sinyallerini puanlayan `_score_sheet_kind` eklendi; manuel mod seçimi her zaman kesin öncelikli kılındı.
  - Detaylı Plan-Profil paftalarında dosya başına sahte test bölümü (`K-01..K-N`) üretimi kaldırıldı (`draft_sections = []`, `0` test bölümü, `1` tam Ana Güzergâh); çoklu dosya birleştirmede tek dosyalık sahte pozitifin tüm paketi `create_sections` moduna çevirmesi engellendi.
  - Hidrostatik Test Profili modunda `_auto_split_spans` devre dışı bırakıldı (gerçek KP sınırları korunur); vektör/CAD hidrostatik PDF'leri (Kağızman A0, Didim) önce vektör/CAD ayrıştırıcısından geçer.
- **2D/3D Hibrit Ana Güzergâh + Test Bölümü Overlay Sahnesi (`scene.py`)**:
  - Projede `master_alignment` kayıtlıyken test raporları/bölümleri geldikçe tam hat görünmeye devam eder (`_overlay_sections_on_master_alignment`); gelen bölümler gerçek KP aralıklarına işlenir, kalan kısımlar `"Test Bekliyor"` (`pending`) segmenti olarak gösterilir ve `master_coverage` ile başlangıç–bitiş KP kapsam kontrolü yapılır.

### Fixed

- **DXF/DWG `Eğik Mesafe (EM)` Önceliği ve `code 331` Kurtarma (`plan_profile.py`)**:
  - DXF KP bandı seçiminde `EĞİK MESAFE (EM)` bandı `YATAY MESAFE (YM)` bandına göre önceliklendirildi; bozuk sort handle (`code 331`) içeren DWG paftaları için `dwg2dxf --minimal` yedek dönüşümü eklendi (`BTE-TMK-KGZ-PL-MEC-DWG-0002.dwg`).
  - Düşey tablo başlığı (`HİDROSTATİK TEST BÖLÜM NO`) kaynaklı sahte `BÖLÜM 50/16/13` eşleşmeleri engellendi.

## 2.9.4 - 2026-12-05

### Added & Changed

- **2 Modlu Plan-Profil & Ana Güzergâh Referansı (`master_alignment`) Mimarisi (`plan_profile.py`, `dossier.py`, `scene.py`, `PlanProfilePanel.tsx`, `PlanProfileScanModal.tsx`)**:
  - Plan-profil taramasına `Pafta Tipi` seçicisi (`Otomatik` | `Detaylı Plan-Profil` | `Hidrostatik Test Profili`) ve otomatik Mod 1 / Mod 2 sınıflandırması (`_classify_sheet_kind`) eklendi.
  - **Mod 1 (`detailed_plan_profile`)**: Detaylı alignment paftaları `master_alignment_only` olarak proje geneli referansı (`project.defaults["master_alignment"]`) şeklinde kaydedilir (isteğe bağlı taslak kesit üretme kutucuğu ile); henüz kesit yokken `build_project_scene` 2D/3D önizleme sahnesi üretir (`_build_master_alignment_scene`). Test raporları / dosyalar yüklendikçe her kesitin 2D/3D kot noktaları, `wt_segments` segmentleri ve geçişleri KP aralığına göre otomatik dilimlenir; KP (`> 5 m` warning / `> 25 m` fail) ve kot (`> 2 m` warning / `> 10 m` fail) tutarlılığı doğrulanır.
  - **Mod 2 (`hydrotest_section_profile`)**: Çok sayfalı veya kesit bazlı test profil paftalarında tüm bölümler + kotlar + et kalınlığı segmentleri doğrudan oluşturulur ve aynı anda `master_alignment` referansı kaydedilir.

### Fixed

- **Paketli Uygulamada (`HydroWeb.app`) `fitz` Yokluğunda 2 Bölüm Çıkma Hatası (`scanned_profile_ocr.py`, `vector_profile_parser.py`, `plan_profile.py`)**:
  - Paketli masaüstü derlemesinde `fitz` (`PyMuPDF`) bulunmadığı için hem taranmış profil OCR'ının hem vektörel pafta ayrıştırıcısının `pypdfium2` yedek okuyucusuna (`_iter_pdf_page_images`, `_iter_vector_pdf_page_words`) geçmesi sağlandı ve `"ET KALINLI"` / `"ĞI"` font bölünmesi desteklendi.
  - `_build_scanned_profile_response` içinde bir sayfada `start_kp_m`/`end_kp_m` eksik olsa dahi tüm paftanın 2 bölümlük `auto_split` yedek yoluna düşmesi engellenip sayfa içi profil noktalarından sınır kurtarımı eklendi (`scan_gizem...pdf` → 11 tam `BÖLÜM` kesiti).

## 2.9.3 - 2026-12-05

### Added & Changed

- **Vektörel Plan-Profil Bandı, Et Kalınlığı & `SOME` Yatay Kurp Ayrıştırıcısı (`vector_profile_parser.py`, `plan_profile.py`, `schemas.py`)**:
  - BOTAŞ/benzeri vektörel alignment paftaları için X-hizalı KM/kot bantları, et kalınlığı geçişleri (`wt_segments`) ve `SOME` yatay kurp tablosu (`UTM` + `A` grad sapma açısı fallback'i ile `plan_x_m`, `plan_z_m`) ayrıştırma eklendi (`pdf-vector-band`).
  - Taslak kesit kaydında (`create_sections_from_drafts`) `wt_segments` verisi doğrudan çok segmentli `inputs["segments"]` olarak kaydedilir ve `plan_x_m`/`plan_z_m` sahne verisine aktarılır.
- **3D Kurplu Yatay Eksen, Et Kalınlığı Lejandı & Otomatik Kamera Turu (`scene.py`, `sceneModel.ts`, `SceneCrossings.tsx`, `SceneEquipment.tsx`, `SceneCamera.tsx`, `SceneOverlay.tsx`)**:
  - `plan_points` verisi bulunan hatlar için boru hattı, arazi şeridi, mesnetler, ekipmanlar ve 9 özel geçiş tipi yerel yatay teğete göre 3B eğrisel eksende (`3B Kurp` / `Düz Eksen` geçişi) çizilir.
  - Renk lejandına `Et Kalınlığı (mm)` modu ve araç çubuğuna hat boyunca otomatik `Kamera Turu (Tur)` eklendi.

### Fixed

- **Çok Sayfalı Taranmış Profil & `BÖLÜM 21` Kalibrasyon Düzeltmesi (`plan_profile.py`, `scanned_profile_ocr.py`, `api.ts`)**:
  - `_extract_sideways_cad_plan_profile` artık yalnızca tek sayfalık PDF'lerde ve en az 4 kot noktası bulunduğunda devreye girerek 11+ sayfalık taranmış hidrostatik test profil PDF'lerinin erken tek bölümle kesilmesini önler (`scan_gizem...pdf` → `BÖLÜM 13`–`BÖLÜM 23` tam `11` bölüm).
  - `_token_cleanliness` çok basamaklı `He/Hmin` etiketlerini kırpılmış token'lara göre tercih edecek şekilde düzeltildi; `2 MB` üzeri çok sayfalı PDF plan-profil taramaları frontend'de `90 s` senkron zaman aşımına takılmamak için `scan-jobs` asenkron kuyruğuna alındı.

## 2.9.2 - 2026-12-04

### Fixed

- **macOS & Windows Güncelleme Yönetimi (`updater.py`, `download_manager.py`, `web_updater.py`, `UpdateManagerModal.tsx`, `Sidebar.tsx`, `SettingsPage.tsx`)**:
  - Uzun süre açık kalan `HydroWeb.app` oturumlarında modal açılışında TTL-bilinçli otomatik yenileme, 30 dakikalık periyodik kontrol ve `visibilitychange` tetikleyicisi eklendi; paketli macOS salt okunur/App Translocation durumu için uyarı metinleri düzeltildi.
  - GitHub Releases API isteklerine `ETag` / `If-None-Match` (`HTTP 304`) önbelleği ve birincil repo (`HYDRO`) kısa devresi eklendi; macOS üzerinde doğrudan sistem `curl` TLS fallback'i (`_fetch_release_payload`, `_download_checksum`, `_download_signature`, `DownloadManager.download_file`) sağlandı.
  - macOS yerinde kurulumda `wait_pid` ile çıkış sonrası `open -n` yeniden başlatma, başarılı kurulum sonrası `*.app-backup-*` temizliği ve `/AppTranslocation/` koruması eklendi.
  - `HidrostatikTest.spec` ve `build_exe.ps1` içine `truststore`, `certifi` ve `cryptography` PyInstaller paketleme kuralları eklendi; Windows PowerShell fallback'inde TLS 1.2 ve `ConvertTo-Json -InputObject @($response)` dizi sarmalaması zorunlu kılındı.

## 2.9.1 - 2026-12-04

### Added & Changed

- **Taranmış Plan-Profil OCR Hattı (`scanned_profile_ocr.py`, `plan_profile.py`)**:
  - Token tabanlı OCR adaptörü (macOS Vision, opsiyonel Windows `rapidocr-onnxruntime`, `pytesseract`), 4 yönlü (`0°/90°/180°/270°`) otomatik sayfa yönü düzeltme, 2B karolu profil bandı OCR + RANSAC `X → KP` filtresi, grafiksel Hidrostatik Test Aktivitesi Profili okuma ve eğri sayısallaştırma eklendi; `scan_plan_profile_upload` metin/vektör çıkaramadığında bu hatta düşer (`ocr-hydrotest-profile`, `ocr-profile-band`).
  - Aynı paftada `EM` ve `YM` birlikte bulunduğunda Eğik Mesafe (`EM`) KP aralığı önceliklendirildi (`plan_profile.py`, `dossier.py`).
- **3D Özel Geçişler**: 9 geçiş sınıfı (`wet_stream`, `dry_stream`, `hdd`, `highway`, `road`, `railway`, `power_line`, `telecom`, `foreign_pipe`) ve koruma kodları (`CCW`, `LCW`, `CS`, `HDD`, `CASING`) landmark verisinde (`protection_type`, `span_m`) taşınır; sahnede DSİ kanalı, menderesli dere, HDD nehir, yol/demiryolu, ENH, telekom ve yabancı boru geçişleri çizilir (`SceneCrossings.tsx`).
- **OCR İlerleme Arayüzü**: Toplam yüzde, tahmini kalan süre, motor/yön satırı ve toplu kuyrukta dosya başına mini ilerleme çubukları eklendi; ilerleme yanıtına `engine` ve `orientation_deg` alanları eklendi.

### Fixed

- `button { color: inherit }` kuralı `@layer base` içine alındı; `.btn-primary` metin kontrastı axe (`color-contrast`) denetiminden geçiyor.

## 2.9.0 - 2026-12-02

### Added & Changed

- **74 Sayfalık `ERCİŞ` Taranmış PDF OCR Uç Vaka Düzeltmeleri (`dossier.py`, `test_scanned_pdf_ocr_accuracy.py`)**:
  - `|` ayraçlı tablo satırlarında bozuk OCR hücresi (`4€`) sonrası `slots.append(None)` eklenerek sağdaki sütunların sola kayması engellendi (`BÖLÜM 6` mukavemet formunda `p_min_bar=14.0`, `total_added_water_m3=0.109 m³` doğru okunuyor).
  - `"DOLUM TAMAMLANDI"` sonrasında boş `00:00` şablon satırının sahte 300 dk boşluk üretmesi, tek satırlık ortam sıcaklığı OCR sıçramasının (`12,0 -> 1,0 -> 10,0`) sahte `fl_temp` fail vermesi ve `022` formunda `PA : ΔP` hizalanmasında `PT` (`ΔP`) kurtarılması (`0,435 bar`) giderildi (`ERCİŞ` 74 sayfada `0 failed/error form`).
- **OCR Kuyruğu SLO Uyarıları & `db_restore` MFA Step-Up Koruması (`R19`, `R20`)**:
  - Yapılandırılabilir OCR kuyruğu SLO eşik uyarıları (`4523a81`) ve `db_restore` işlemi için isteğe bağlı `acr`/`amr` MFA step-up zorunluluğu (`122c68b`) eklendi.
- **Güvenlik Yaması & Bağımlılık Güncellemeleri**:
  - `cross-spawn` kritik güvenlik açığı yamalandı (`522d2b5`); `CoolProp 7.2.0`, `pint>=0.25.3`, `iapws>=1.5.5`, `recharts`, `vite`, `jsdom`, `typescript-eslint`, `@types/react` ve CI action sürümleri güncellendi.

## 2.8.0 - 2026-12-01

### Added & Changed

- **Asenkron Plan-Profil Tarama Kuyruğu & Frontend Polling (`plan_profile_queue.py`, `api/projects.py`, `main.py`, `api.ts`)**:
  - `POST /api/projects/plan-profile/scan` için `async_mode=true` form alanı veya `Prefer: respond-async` başlığıyla `202 Accepted` döndüren sınırlı süreç-içi iş kuyruğu (`PlanProfileScanQueue`) ve workspace yalıtımlı `GET /api/projects/plan-profile/scan-jobs/{job_id}` sorgu ucu eklendi.
  - `.dwg`, `.dxf` ve `> 10 MB` yüklemelerde `api.scanPlanProfile` şeffaf arka plan polling akışına geçirildi.
- **Plan-Profil Güvenlik & Saha Doğruluk Korumaları (`plan_profile.py`)**:
  - Eksik tasarım basıncı (`design_pressure_bar`) için sessiz `80.0 bar` varsayılanı kaldırılıp `None` + açık tarama uyarısına çekildi (`_warn_missing_design_pressure`).
  - MicroStation (`.dgn`) yüklemelerine `415 unsupported_format` ile PDF/DWG/DXF dışa aktarım yönlendirmesi ve standart ~4 km paftalarda komşu pafta KP taşması (`> 4200 m`) kırpımı (`_trim_neighbor_sheet_kp_overflow`) eklendi (`test_plan_profile_improvements.py`: 15 test; backend `328 passed`).
- **Rapor & Sözleşme Senkronu (`docs/analysis_report_v7.md`, `openapi.json`, `api_contract.md`, `DURUM.md`)**:
  - v7 analiz raporu canlı kod/test kanıtlarıyla uzlaştırıldı ve OpenAPI yüzeyi `100 path / 117 operation` olarak güncellendi.

## 2.7.0 - 2026-12-01

### Added & Changed

- **Taranmış PDF BOTAŞ Form OCR & Tablo Doğruluğu (`report_ocr.py`, `dossier.py`, `form_details.py`)**:
  - Yan taranmış yatay `018 Dengeleme` ve `021 Basınç Testi` sayfaları macOS Vision dikey kutu oranından (`_vision_blocks_look_sideways`, `_vision_upright_header_score`) otomatik algılanıp `-90°` / `-270°` doğrultularak başlık ve prob serileriyle eksiksiz okunuyor.
  - `_vision_blocks_to_text`, zaman serisi tablolarını (`017`, `018`, `019`, `021`) X-koordinatlarına göre kümeleyip (`tol=0.018`) boş hücre yuvalarını koruyan `|` ayraçlı satırlara dönüştürüyor; pig atılış/alış satırlarını (`016`, `023`, `KUR-001`) tek koşuda eşleştiriyor.
  - Kiril/glifi OCR düzeltmeleri (`ДР`→`dP`, `Дт`→`dT`, `РА`→`PA`, `1÷8,996`→`148,996`), `020`/`022` parantez içi hal bilgisinin katsayı `A` yerine okunmasının önlenmesi, `019` sıcaklık-hacim sızıntı koruması, `017` ilk satır sıcaklık eşlemesi, `018`/`021` `6–11` sütunlu değişken slot desteği ve boş saat `0,00 | 0,00` sıfırlarının `min_temp_c` hesabından ayıklanması, `015_1` `Test Başlığı` segmenti + ölçüm noktası notları ve 3 haneli kırpılmış tarih yılı reddi eklendi.
  - Gerçek PDF doğrulaması (`Malatya` 25 sayfa + `ERCİŞ` 15 sayfa) ve birim testleri (`tests/test_report_ocr.py` 91 passed; `webapp/backend/tests` 324 passed; masaüstü paketi 749 passed).
- **Plan-Profil Pafta Çıkarım Denetimi & İyileştirmeleri (`plan_profile.py`, `dossier.py`, `docs/plan_profile_drive_audit.md`)**:
  - Google Drive `iş/Plan Profil` 74-paftalık saha arşivi denetimi sonrasında Dalga 1–3 çıkarım iyileştirmeleri ve `test_plan_profile_improvements.py` regresyon testleri eklendi.
- **Yönetici Oturum Güvenliği, E2E Erişilebilirlik & Test Ayrımı (`a8477e3`)**:
  - Admin oturum sertleştirmesi, E2E `axe` erişilebilirlik doğrulaması ve `pytest` marker ayrımı uygulandı.

## 2.6.0 - 2026-11-30

### Added & Changed

- **Antigravity & OpenCode Ortak Beceri Paketi (`skills/`, `.agents/skills`, `.opencode/skills`, `AGENTS.md`)**:
  - `mattpocock/skills`, `obra/superpowers`, `nextlevelbuilder/ui-ux-pro-max-skill`, `Graphify-Labs/graphify` ve `blader/humanizer` becerileri tek merkez `skills/` altında kuruldu; OpenCode komut şablonları (`.opencode/command/`) ve [AGENTS.md](AGENTS.md) güncellendi.
  - `skills/graphify/scripts/graphify.py` içinde `skills/` / `.agents/` dizinleri ve `CREATE TABLE IF NOT EXISTS` `IF` sözcüğü false-positive eşleşmeleri dışlandı (`3.439` düğüm, `38.665` kenar, `16` tablo).
- **Veritabanı Yönetimi Kilit Güvenliği & Performans (`db_admin.py`, `api/system.py`, `ocr_queue.py`)**:
  - `OcrQueueManager.active_count()` / `has_active_jobs()` eklendi; `restore_db_backup()` ve `VACUUM` işlemi aktif OCR işi varken `409 ocr_jobs_active` ile korunuyor ve `update_job_progress()` geri yükleme sırasında erken çıkıyor.
  - `run_db_maintenance_standalone()` ile `VACUUM` açık `Depends(get_db)` oturumu tutmadan çalışıyor; `get_db_stats(..., force_integrity_check=False)` için 60 sn TTL önbelleği (`?check=true` isteğe bağlı) eklendi; `list_workspaces` ve `list_trash` N+1 döngü sorguları toplu sorgulara indirildi.
- **OCR Akış Bellek Tavanı, Atomik İşçi Kilidi & İzlenebilirlik (`report_ocr.py`, `services/ocr.py`, `worker/ocr.py`)**:
  - `_ocr_pdf_pages`, `_ocr_pdf_pages_with_vision` ve `_ocr_pdf_pages_with_windows_ocr` tüm sayfaları `list(...)` ile RAM'e almak yerine akış (generator) ve sınırlı kayan pencereyle işliyor; `_ocr_image_page` `cancel_event`/`deadline_monotonic` kontrolü ve hibrit `sparse_indices` yolu `progress_callback` bildirimi kazandı.
  - Harici OCR işçisi (`worker/ocr.py`) SQLite üzerinde koşullu `UPDATE ... WHERE status='queued'` atomik claim ve `resolve_stored_path(...)` yol korumasına geçti; inline/senkron OCR beklenmedik hataları `logger.exception` ile loglanıyor.
- **Web Arayüzü Tipografi, Dokunmatik Tablo Ergonomisi & Kontrast Doğrulaması**:
  - `styles.css` içinde `@media (pointer: coarse)` altında yoğun `table.data` içi kontroller `32px` korundu; `SettingsPage`, `ReportsPage`, `SectionFormPage`, `ProjectsPage`, `GeometryPage` ve `DatabaseAdminPanel` genelindeki `9.5px–10.5px` mikro metinler `11px–12px` seviyesine yükseltildi.
  - `a11y.test.tsx` token kontrast matrisi `--text-muted` / `--text-faint` yüzeyleri ve açık tema durum rozetlerini kapsayacak şekilde genişletildi.
- **Kapsamlı Doğrulama (`docs/deep_analysis_v6.md`)**:
  - `305 passed` backend pytest, `96 passed / 27 files` Vitest, `5 passed` masaüstü E2E, `48/48` tarayıcı E2E matrisi (`375x812`–`1440x900` × 12 rota + happy-path), `40` QA + gerçek saha raporu korpus doğrulaması ve `10/10` release gate PASS.

## 2.5.2 - 2026-11-30

### Fixed

- **Döndürülmüş / Yatay `018` ve `021` İzleme Tablosu OCR Kurtarma (`dossier.py`, `form_details.py`)**:
  - `_extract_landscape_monitoring_columns` ile başlık öncesi `[15..400]` bar basınç sütunları kurtarıldı, `15.800` gibi 3 ondalıklı nokta sıcaklıkların binlik okunması önlendi ve `104.500 -> 104500.0` şeklinde binlik ayracı sanılan basınçlar (`_normalize_monitoring_pressure`) `104.5` bar olarak normalize edildi.
  - Eksik saatlik zaman damgaları süre ve basınç sayısı eşleştiğinde (`len == dur_h + 1`) yeniden oluşturularak 12 slotlu yapıya bağlandı; alt bilgi (`PA = 0,4` vb.) kaynaklı `avg_pipe_c` / `avg_soil_c` aykırı değerleri prob ortalaması koruma kalkanıyla temizlendi.
- **`020` / `022` Kabul Parametreleri ve `017` Alt Bilgi Temizliği (`dossier.py`, `form_details.py`)**:
  - `020` Hava Testi Kabul formunda `vpa` ve `a_val` eşikleri (`0.0001` / `15.0`) güncellenip `016`/`017` üzerinden `vpa_m3` tamamlama eklendi; `022` Basınç Kabul formunda `B` etiketi açıklama satırının önüne alınarak `A` sızıntısı önlendi ve `_(°C)` / çift yazılmış `"su su sıcaklığında oluşan değişim"` `ΔT` kalıpları eklendi.
  - `_map_pressurization_rows` içinde `note` alanına sızan yüklenici/onay imza alt bilgileri temizlendi.
- **Kesit / Form Sınıflandırma Sağlamlaştırması (`dossier.py`, `test_dossier.py`)**:
  - Grafik OCR yazım hataları (`Test Bblin No`, `Test Balm Noi2`) için `_CHART_TYPO_SECTION_RE`, `BÖLÜM & -> BÖLÜM 8` dönüşümü, `start_elevation_m` / `end_elevation_m` etiket önceliği (`/Ps`/`/Pe` korumalı) ve `Hmax` bozulmuş `HİDROSTATİK TEST AKTİVETİSİ PROFİLİ` sayfaları için `calculation_sheet` sınıflandırması eklendi.
  - Malatya (`25` sayfa), Erciş (`74` sayfa) ve Hizan (`22` PDF) gerçek taranmış rapor dökümleri ve `100 passed` backend pytest paketiyle doğrulandı.

## 2.5.1 - 2026-11-30

### Added & Changed

- **Çoklu Proje Ölçeklenebilirliği & Sol Proje Rayı (`projects.py`, `api.ts`, `queries.ts`, `ProjectsPage.tsx`)**:
  - `GET /api/projects` üst sınırı `limit <= 500` olarak artırıldı; `status`, `sort` (`updated|name|sections`) parametreleri ve `q` aramasına `contractor` desteği eklendi; ön yüz `useProjects()` kancası `limit=200` ile en fazla `5` sayfa (`1000` proje) sayfalı çekim yapacak şekilde güncellendi.
  - Sol proje rayı `xl:sticky` ve kendi içinde kaydırılabilir hale getirildi; anlık arama + temizleme, durum chipleri (`Tümü`, `Aktif`, `Tamamlandı`, `Arşiv`), işveren/sıralama seçicileri, `localStorage` üzerinden **Sabitle (Pin)** ve **Son açılanlar** şeridi ile `25` kayıtlık sayfalama (**Daha fazla göster**) eklendi.
- **Portföy Tablosu, Proje Sağlık Özeti, Toplu İşlemler & Klonlama (`ProjectPortfolioTable.tsx`, `ProjectsPage.tsx`, `projects.py`)**:
  - Her proje için kesit bazlı `health` (`passed_sections`, `failed_sections`, `pending_sections`, `completed_sections`) özeti eklendi (`HydroSession.result_summary`, son `TestResult` ve başarısız `SectionForm` bulgularıyla birleşik).
  - **Portföy Tablosu** görünümü (`Çalışma Alanı` / `Portföy Tablosu` anahtarı), 4’lü **Portföy Özet KPI Triyaj Şeridi** (`Aktif Projeler`, `Tamamlanan`, `Başarısız Kesitli` filtresi, `Filtrelenen Hat`), UTF-8 BOM **CSV dışa aktarma**, `#/projects?...` **URL hash filtre senkronu**, tek tıkla şablon/tam **Proje Kopyalama** penceresi ve toplu durum güncelleme uç noktası (`POST /api/projects/bulk-status`) eklendi.
- **Komut Paleti (`Ctrl/⌘ + K`) & Üst Çubuk Oturum Seçici (`CommandPalette.tsx`, `TopBar.tsx`)**:
  - Komut Paletine doğrudan proje seçimi sağlayan **Projeler** grubu eklendi ve **Test Bölümleri** dilimi üst proje bağlamıyla `50` kayda çıkarıldı; üst çubuk oturum seçicisine anlık arama ve **Aktif Proje / Diğer Projeler** gruplaması eklendi.

### Fixed

- **021 / 022 Son 24 Saat Penceresi, 018 4 Saatlik Sıcaklık Kararlılığı & KUR-002 Çiğlenme Kontrolü (`time_series.py`, `dossier.py`, `form_details.py`)**:
  - `021` Basınç Testi ile `022` Basınç Kabul formlarının çapraz kontrolü 24 saatten uzun testlerde tüm test süresi yerine teknik şartnameye uygun olarak **son 24 saatlik pencere** (`pipe_24h_start_c` / `p_24h_start_bar`) üzerinden hizalandı.
  - `018` Dengeleme Testinde son iki **4 saatlik** ardışık sıcaklık ölçümü farkının `<= 0.5 °C` koşulu kontrol edildi; `KUR-002` çiğlenme noktası denetimindeki eksik kural ve test kapsamı kapatıldı.
- **Çalışma Alanı Görsel Düzen (`ProjectsPage.tsx`, `ProjectPortfolioTable.tsx`)**:
  - Dar sol rayda `<select>` taşması, seçili proje `5` sütunlu meta kart daralması (`xl:grid-cols-3` ile rahatlatıldı) ve portföy tablosu sabitleme sütun başlığı giderildi.

## 2.5.0 - 2026-11-28

### Added & Changed

- **3D Genel Hat Sadeleştirmesi & Kesit Detay Pop-Up Penceresi (`PipelineScene.tsx`, `SectionDetailModal.tsx`, `PipeNetwork.tsx`, `SceneEquipment.tsx`, `PigAndFlow.tsx`)**:
  - Birleşik proje 3D görünümü (`mode="overview"`) ekipman karmaşasından arındırıldı; kesit sınır halkaları, ortak `session_id` vurgusu, orta nokta kesit rozetleri ve isteğe bağlı **`Geçişler`** katmanı eklendi.
  - Genel görünümde bir kesite tıklandığında tam ekran destekli, önceki/sonraki kesit geçişli ve sağında **Mühendislik Bilgi Kartı** bulunan **3D Kesit Detay Pop-Up Modalı (`SectionDetailModal`)** açılır.
  - Detay penceresi varsayılan olarak yarı saydam boru duvarı (`Saydam`) ve kesit içi oynatılabilir **Pig Akış Simülasyonu** (`1×/4×/16×`, yön seçici, istasyon kaydırıcısı, canlı KP/kot/eğim/basınç telemetrisi) ile açılır; `LauncherModel` beton kaideli, eksantrik redüksiyon konili ve manometreli endüstriyel pig atıcı/alıcı olarak detaylandırıldı.
- **Kot Farkı / Boru Çapı Oranı & Arka Plan Rakım Izgarası (`sceneModel.ts`, `SceneEnvironment.tsx`)**:
  - Görsel boru yarıçapı genel görünümde `0.08–0.16`, detayda `0.12–0.22` aralığına inceltildi; dikey kot rölyefi artırıldı, **`Oto / 1× / 2× / 4×`** dikey ölçek seçici ve arka plan yatay rakım kılavuz çizgileri (`ElevationBackdropGrid`) eklendi.
- **Plan-Profil Profil Sadakati (`scene.py`, `mock.ts`, `plan_profile.py`)**:
  - Sabit indeks seyreltme yerine X-Y normalize **Ramer–Douglas–Peucker (RDP)** nokta seçimine geçildi (`build_project_scene` küresel `450`, kesit başı `6–48`, `buildSceneData` `96` nokta) ve `sections_summary` yanıtı çap/kot özetiyle zenginleştirildi.
  - Vektör CAD profil çıkarımına (`_filter_cad_vertical_spikes`) düşey antet/çerçeve çizgisi iğne sıçramalarını eleyen komşuluk filtresi eklendi.
- **Çoklu Dosya OCR Toplu Proje Aktarımı (`OcrPage.tsx`, `DossierPanel.tsx`, `ocrApi.ts`)**:
  - Çoklu dosya analizinde `DossierPanel` otomatik kayıt modalının ilk dosya biter bitmez ekranı kilitlemesi engellendi (`autoOpenModal`), **Toplu Analiz Kuyruğu** içine tek tıkla **"Tüm Bölümleri Projeye Kaydet"** akışı eklendi ve `Idempotency-Key` benzersizleştirildi.

### Fixed

- `OcrPage` çoklu dosya yüklemesinde arka arkaya gönderilen isteklerde hız sınırı (`60/dk`) ve `Idempotency-Key` çarpışma olasılığı giderildi; `DossierPanel` ilk render sırasında modal flash sorunu çözüldü.

## 2.4.0 - 2026-11-27

### Added & Changed

- **Test Raporu Çoklu Dosya Ekleme & Toplu Analiz Kuyruğu (`Dropzone.tsx`, `OcrPage.tsx`, `OcrPage.test.tsx`)**:
  - Test Raporu Kontrolü ekranına çoklu `.xlsx`/`.pdf`/görsel dosya seçimi, sürükle-bırak ekleme, dosya bazlı kaldırma ve toplam boyut özeti eklendi.
  - Yüklenen dosyalar mevcut `/api/ocr/analyze` akışı üzerinden sıralı kuyrukla analiz edilir; **Toplu Analiz Kuyruğu** (`ocr-batch-queue`) ile her dosyanın durumu izlenip tamamlanan bölümler arası tek tıkla geçiş yapılır.

### Fixed

- **Excel Form Okuma Doğruluğu & Bölüm Aktarımı (`report_ocr.py`, `dossier.py`, `form_details.py`)**:
  - Excel'de gece yarısı sonrasına sarkan (`1900-01-01 HH:MM:SS` / `1900-01-02 HH:MM:SS`) saat satırlarının tarih olarak kırpılıp düşmesi düzeltildi.
  - `DOLUM R`, `DENGELEME T` (`018`) ve `BASINÇ TESTİ` (`021`) tablolarında boş hücreler nedeniyle oluşan sütun kayması (ör. `Su Basıncı = 1`'in `Su Giriş Sıcaklığı = 1.0 °C` olarak okunması) ve 3–8 problu sayfalardaki `Avg. Toprak` / `Avg. Boru` eşleme hataları boru-ayraçlı sabit sütun şemasıyla giderildi.
  - `VERİ` (`015`) çoklu et kalınlığı/uzunluk segmentleri ve 4 kıyı kotu ölçüm noktası tam çıkarılır hale getirildi; `Boru Et Kalınlığı : 5,20 ve 6,4` ile KP zincirlerinin sayısal okunması ayrıştırıldı (`34.0 mm` hatası giderildi); `bar` birimli `P_SMYS` satırları yerine çelik kalitesi (`X60`) / `S = 60200 psi` üzerinden `415.0 MPa` SMYS hesaplandı ve `commit_dossier_to_project` çoklu segmentleri `Session.inputs.segments` içine aktaracak şekilde güncellendi.
  - Tek satırda atılış + alış saati olan pig satırları tek bir `pig_runs` kaydında eşleştirildi; ISO ve parantezli gün aralığı (`(27-28).08.2026`) form tarihleri tanındı; boş `BASINÇLANDIRMA (2)` / boş `HAVA KURUTMA` şablon sayfaları filtrelendi; `ÇİĞLENME NOKTASI` sayfaları `final_drying` (`KUR-002`) olarak sınıflandırıldı ve `DONE` içindeki düz metre `KmS`/`KmE` KP değerleri doğru yönde çözüldü.
- **Didim Revize Plan-Profil PDF Çıkarımı & Taranmış Dolum Logları (`plan_profile.py`, `dossier.py`)**:
  - Prosedür formüllerindeki `10"#` / `10".` font kodlamalarının `10"` (`273.1 mm`) boru çapı olarak eşlenmesi engellendi; `Dp : 16" (406,4 mm)` ve `75.0 bar` tasarım basıncı çıkarımı eklendi; bitişik KP değerlerinin kot olarak okunması düzeltildi ve `1-A/1-B`, `2-A/2-B` prosedür tabloları ayrı taslak kesitlere bölündü.
  - Taranmış PDF dolum loglarında `"1. Pig Gönderildi"` / `"2. Pig Gönderildi"` satırlarındaki sıra numaralarının (`1.`, `2.`) `water_inlet_temp_c` alanına sızması engellendi.

## 2.3.0 - 2026-11-27

### Added & Changed

- **Basınç Testi Mod Güvenliği & Mühendislik Ergonomisi (`PressurePage.tsx`, `FieldPage.tsx`, `ReportsPage.tsx`)**:
  - `"ΔT doğrudan gir"` modunda kullanılmayan `Tilk` / `Tson` alanları gizlenerek mod çelişkisi giderildi; `Pa` için isteğe bağlı **`Pilk − Pson ile türet`** seçeneği ve canlı işaret yönü geri bildirimi (`Basınç düşüşü` / `Basınç artışı`) eklendi.
  - `FieldPage` gömülü görünümüne doğrudan `Kot & Grafikler` sekmesine geçen **"Profil girdilerini düzenle"** düğmesi, `ReportsPage` `İçerik durumu` satırlarına ise ilgili sekmelere atlayan tıklanabilir bağlantılar eklendi.
- **Standart Laptop Bağlamı, Kısayol Hizalaması & Okunabilirlik (`RightPanel.tsx`, `Sidebar.tsx`, `constants.ts`, `HelpDialog.tsx`, `styles.css`)**:
  - `<1536px` ekranlar için sağdan açılan native `<dialog>` `Canlı Özet` çekmecesi (`RightPanel`) eklendi; `Alt + 1…9` sekme sırası yan menüdeki görsel sırayla eşitlendi; `HelpDialog` kısayollarına `Ctrl/Cmd + K` eklendi; çekirdek kabuktaki `8.5–10.5px` mikro-tipografi minimum `11px` tabanına yükseltildi.

### Fixed

- **CSS Token Bütünlüğü & WCAG AA Kontrastı (`styles.css`, `App.tsx`, `a11y.test.tsx`)**:
  - Tanımsız `--surface-1` (29 kullanım) `var(--surface)` ile, `--danger-text` (2 kullanım) `var(--danger)` ile değiştirildi; koyu/açık temalara `--primary-border` eklendi; açık temada okunmayan çevrimdışı uyarı bandı semantik `var(--warning*)` tokenlarına geçirildi.
  - `--text-faint` her iki temada `≥ 4.5:1` WCAG AA kontrastını sağlayacak şekilde güncellendi (`#7f95b2` koyu, `#596b84` açık) ve `a11y.test.tsx` içine otomatik token tanımlılık + `--text-faint` kontrast regresyon testleri eklendi.
- **Sessiz Veri Kaybı & Bayat Rapor Korumaları (`Field.tsx`, `GeometryPage.tsx`, `TopBar.tsx`, `ReportsPage.tsx`)**:
  - `NumberField` ve `SegmentNumberCell` odaktan çıkıldığında (`onBlur`) geçersiz metni sessizce eski değere döndürmek yerine kullanıcı metnini ve `aria-invalid` uyarısını korur.
  - `TopBar` bölüm seçicisine kaydedilmemiş (`dirty`) değişikliklerde `ConfirmDialog` onayı, `ReportsPage` PDF/Excel çıktısına ise indirme öncesi otomatik kaydetme koruması eklendi.
- **Erişilebilirlik & Native `<dialog>` Odak Yönetimi (`CommandPalette.tsx`, `PagePreviewDrawer.tsx`, `TopBar.tsx`, `App.tsx`, `styles.css`)**:
  - `CommandPalette` ve `PagePreviewDrawer` odak iadeli native `<dialog>` yapısına taşındı; `TopBar` seçicisi `role="dialog"` + iç `role="listbox"` + `Escape`/ok tuşlarıyla düzeltildi; `Ana içeriğe atla` skip-link eklendi ve `prefers-reduced-motion` kuralı spinner geri bildirimini koruyacak şekilde iyileştirildi.

## 2.2.0 - 2026-11-26

### Added & Changed

- **OCR Okuma Doğruluğu, Hızı & Telemetri (`report_ocr.py`, `worker/ocr.py`, `services/ocr.py`)**:
  - Düşük güvenli/seyrek Tesseract taramaları için Otsu adaptif ikili eşikleme (`_binarize_for_ocr`) ve tablo dostu `--psm 6` ikincil geçiş eklendi; `vision`/`windows_ocr` zayıf kaldığında sayfa bazlı Tesseract yedek motor geçişi eklendi.
  - Çok sayfalı PDF'lerde sınırlı paralel sayfa OCR (`ThreadPoolExecutor`) ve veritabanı şema değişikliği olmadan `job_payload` üzerinden canlı `Sayfa X / Y` ilerleme aktarımı eklendi.
  - `_UNIT_PATTERNS` birim gürültüsü normalize kuralları (`rn3`→`m³`, `har`/`b4r`→`bar`, `mrn`→`mm`, `°g`/`°0`→`°C`), `_BORDER_PIPE_EDGE_RE` tablo kenarlık pipe temizliği, sayfa `duration_ms`/`dpi_used` telemetrisi ve süresi dolmuş başarısız yüklemeler için `cleanup_stale_failed_uploads` eklendi.
- **OCR Doğrulama Arayüzü (`api/ocr.py`, `PagePreviewDrawer.tsx`, `FieldsTable.tsx`, `SummaryCard.tsx`, `Dropzone.tsx`)**:
  - Önbellekli sayfa görseli önizleme ucu (`GET /api/ocr/analyses/{id}/pages/{page_no}/preview`) ve zoom/90° döndürme/sayfa geçişli sağdan kayar `PagePreviewDrawer` eklendi.
  - Alan tablosuna hızlı filtre çipleri (`Tümü`, `Düşük Güven`, `Önerili`, `Düzenlenen`, `Zorunlu`), arama kutusu, tek tıkla **"Tüm Önerileri Uygula"**, **"Sonraki Düşük Güven"** atlama, satır klavye kısayolları (`Enter`/`E`, `Space`), özet kartında OCR telemetri şeridi, kuyruk durum rozeti ve panodan (`Ctrl/⌘+V`) görsel yapıştırma + önizleme eklendi.
- **Program Arayüzü Ergonomisi & Modülerlik (`CommandPalette.tsx`, `TopBar.tsx`, `DashboardPage.tsx`, `ApplyToSessionPanel.tsx`)**:
  - Sekmeler, BOTAŞ formları, test bölümleri ve hızlı eylemler için genel `Ctrl/⌘ + K` komut paleti eklendi.
  - `Dashboard` Adım 4 (`Resmî Rapor`) gerçek tamamlanma durumuna bağlandı ve eksik verilerde `OCR'dan İçe Aktar` kısayolu eklendi; `OcrPage` içinden `ApplyToSessionPanel` ve `ocrStages` ayrıştırıldı.
- **Backend Sağlık & Test Güvencesi (`services/system.py`, `services/db_admin.py`)**:
  - `/api/health` veri dizinine `free_mb` / `low_disk_space` telemetrisi ve terk edilmiş `DEMO-*` projeleri için `prune_stale_demo_projects` temizliği eklendi; OIDC/RBAC, iki kişi onayı, bozuk yedek/path traversal, migrasyon idempotency, `axe-core` ve sanal kaydırma testleri genişletildi.

## 2.1.1 - 2026-11-24

### Added & Changed

- **Kurumsal Kimlik Doğrulama, RBAC & İki Kişi Onayı (`R4`, `core/auth.py`, `api/auth.py`, `migrations/0005`, `TopBar.tsx`, `ApprovalsCard.tsx`)**:
  - OIDC Authorization Code + PKCE (`S256`), HMAC imzalı `HttpOnly; SameSite=Lax` oturum çerezi, idle timeout / sliding yenileme ve `operator < supervisor < admin` RBAC desteği eklendi; `auth_mode="none"` yerel tek kullanıcı kipi korundu.
  - Oturum nihai işaretleme (`status="final"`) ve veritabanı geri yükleme (`POST /api/system/db-restore`) için kendi isteğini onaylamayı engelleyen iki kişi onayı iş akışı ve `ApprovalsCard` yönetim paneli eklendi.
- **Kalıcı OCR Kuyruğu & Doküman Okuma İyileştirmeleri (`R3`, `OCR-1..4`, `report_ocr.py`, `worker/ocr.py`, `FieldsTable.tsx`)**:
  - Harici/çok-worker uyumlu veritabanı tabanlı kalıcı OCR worker (`migrations/0004`, lease/heartbeat/cancel polling) eklendi.
  - Sayfa bazlı hibrit PDF/OCR geri dönüşü, Pillow kontrast/keskinleştirme ve otomatik `90°`/`270°` yön denemesi, `pdfplumber` tablo hücresi çıkarımı ve arayüzde tek tıkla uygulanabilen alan kurallı ondalık hata önerileri (`suggested_fixes`) eklendi.
- **Sürüm Kapısı, Gözlemlenebilirlik & Mühendislik Kalitesi (`R1–R18`)**:
  - Tek komut sürüm kapısı (`scripts/release_gate.py`), Playwright viewport matrisi ve E2E akışları, otomatik form taslağı/kısayollar, LTTB grafik örnekleme, `axe-core` erişilebilirlik testleri, OpenAPI → TypeScript şema senkronu (`gen:api-types`), `api_contract.md` otomatik envanter üretimi ve yedek geri yükleme tatbikatı (`scripts/backup_drill.py`) eklendi.

### Fixed

- **Denetim v4 Bulguları (`F18–F29`) & CI Kapıları**:
  - Dar ekran demo turu fallback, sıkı şema doğrulama, hız sınırlama, arka plan OCR gösterge/iptal akışı, Tk teardown koruması, `mypy` SQLAlchemy tuple tipleri, CI masaüstü test `sys.path`, `hypothesis` bağımlılığı ve PostgreSQL `/api/health` (`db`) anahtar doğrulaması düzeltildi.

## 2.1.0 - 2026-11-24

### Added & Changed

- **Sadeleştirilmiş Çalışma Alanı (Faz 1–3, `PageHeader.tsx`, `TopBar.tsx`, `Sidebar.tsx`, `DashboardPage.tsx`, `GeometryPage.tsx`, `AirPage.tsx`, `PressurePage.tsx`, `ReportsPage.tsx`, `ProjectsPage.tsx`)**:
  - Üst başlık ve gezinme çubukları inceltildi, sol form ağacı varsayılan kapalı hale getirildi ve `Dashboard` 4 ana katmanla sadeleştirildi.
  - `Geometri & Saha` (`3` sekme) ve `Raporlar` (`2` sekme) sekmeli yapıya geçirildi; ikincil paneller `AirPage`, `PressurePage` ve `DashboardPage` üzerinde katlanabilir `<details>` alanlarına alındı; `ProjectsPage` başlık taşması giderildi.
- **Birleştirilmiş Su Özelliği Backendleri & Referans Tabloları (`domain_adapter.py`, `coefficients.py`, `system.py`, `snapshot.py`, `CoefficientsPage.tsx`, `AirPage.tsx`)**:
  - Otomatik su özelliği backend adlandırması `IAPWS-95` (`coolprop`) ve `IAPWS-IF97 Region 1` (`table_v1`) olarak güncellendi; A ve B referans tabloları (`BOTAŞ / Kurumsal Tablo`, `GAIL Referans Tablosu`) doğrudan `Otomatik` backend seçicisi altında seçilebilir ve hesaplanabilir hale getirildi.

### Fixed

- **020 / 022 Kabul Formlarında Bağımsız Hesap & Okunan/Hesaplanan Ayrımı (`dossier.py`, `form_details.py`, `AcceptanceFormEditor.tsx`)**:
  - `Hava İçerik Testi (020)` ve `Basınç Testi (022)` kabul formlarında `A`, `B`, `Vp` ve `PT` değerleri taratılan form katsayısını kopyalamak yerine `(T, P)` koşullarından bağımsız hesaplanacak şekilde düzeltildi; `air_a_match`, `air_vt_match`, `pa_a_match` ve `pa_b_match` sapma bulguları eklendi; editör `2a. Okunan Girdi Değerleri` ve `2b. Hesaplanan Değerler` olarak ayrıldı.

## 2.0.0 - 2026-11-23

### Added

- **Sadeleştirilmiş 3 Fazlı Arayüz & Kullanıcı Onaylı Rehberli Demo Turu (`App.tsx`, `Sidebar.tsx`, `DashboardPage.tsx`, `OnboardingWelcomeCard.tsx`, `GuidedTourOverlay.tsx`, `HelpDialog.tsx`)**:
  - Gezinme menüsü mühendislik akışına göre **Başlangıç**, **Denetim & Hesap** ve **Çıktı & Araçlar** olarak 3 faza düzenlendi; gelişmiş araçlar (`Katsayılar`, `Ayarlar`) katlanabilir `<details>` alanına taşındı.
  - Üst karar şeridi (`DecisionStrip`) yalnız hesap/form sekmelerinde gösterilerek çift sabit çubuk yığılması kaldırıldı, sağ özet paneli varsayılan kapalıya çekildi ve `Dashboard` üzerinde **4 adımlı canlı ilerleme çubuğu** eklendi.
  - İlk açılışta ekranı kilitlemeyen **İlk Kullanım Rehberi** (`Rehberli Demo Turunu Başlat`, `Kendi Projemle Başla`, `Şimdi değil`) ile `POST /api/projects/generate-sample` üzerinden örnek proje oluşturan 5 adımlı yerel `popover="manual"` + CSS Anchor Positioning destekli etkileşimli demo turu eklendi (`?` Yardım içinden istenildiği zaman yeniden başlatılabilir).

## 1.10.1 - 2026-11-23

### Fixed

- **Güncelleyici TLS Sertifika Doğrulama Düzeltmesi (`hidrostatik_test/services/tls.py`, `updater.py`, `download_manager.py`, `requirements.txt`, `HydroWeb.spec`, `HidrostatikTest.spec`)**:
  - Tüm güncelleme paketi, `.sha256.txt` ve Ed25519 `.sig` indirmelerinde Python `urlopen` çağrıları `truststore` (macOS Keychain, Windows Certificate Store / Schannel) ve `certifi` destekli sıkı `ssl.SSLContext` (`CERT_REQUIRED`) kullanacak şekilde güncellendi; paketli macOS ve kurumsal Windows ortamlarındaki `CERTIFICATE_VERIFY_FAILED` hatası giderildi.
  - Kurumsal Windows ağlarında Python TLS katmanının reddedildiği durumlar için `DownloadManager.download_file`, `_download_checksum` ve `_download_signature` akışlarına Windows PowerShell TLS fallback desteği eklendi.

## 1.10.0 - 2026-11-23

### Added

- **Şartname 12, 14.1–14.3, 15, 16 ve 17 Saha Operasyon Modelleri (`hidrostatik_test/domain/`, `OperationsPanel`, `TimeSeriesPanel`, `TimeSeriesChart`)**:
  - Ardışık 4 saatlik pencereler ve 24 saatlik termal dengeleme modeli (`evaluate_time_series`), %95 SMYS sonrası %0,2 ilave su durdurma ve 2 saatlik basınç tutma kontrolü (`pressurization_monitor.py`), basınç düşürme/boşaltma kontrolleri (`post_test_operations.py`) ve `Form 018` / `021` / `023` çift yönlü senkronizasyonu eklendi.
- **Segment Bazlı SMYS, Gerçek 3D Kot Profili & Masaüstü Snapshot İçe Aktarma (`PipeSection.smys_mpa`, `SiteSurveyPanel`, `RevisionConflictModal`)**:
  - Segment başına malzeme kalitesi/SMYS tanımlama, gerçek `profile_points[]` ve `equipment[]` sahne verisi, masaüstü JSON snapshot içe aktarma ve `409 revision_conflict` satır bazlı fark çözümleme modalı eklendi.
- **Makine Doğrulanabilir API Sözleşmesi & Rapor Ham OCR Eki (`webapp/docs/openapi.json`, `dump_openapi.py`, `check:api`, `ReportsPage.tsx`)**:
  - `87` yol / `101` HTTP operasyonluk `openapi.json` sözleşmesi, CI denetimi ve TXT/PDF/XLSX raporlarına (`OCR_Ham_Metin` Excel formül enjeksiyon korumalı) `include_raw_ocr` eki eklendi.
- **Alembic Şema Göçü (`0002` → `0003`), DB Yönetimi & Docker Yönetici Token Arayüzü (`DatabaseAdminPanel.tsx`, `X-Hydro-Admin-Token`)**:
  - Rollback güvenli `restore_db_backup`, `db_stats`, çöp kutusu geri yükleme ve Docker (`0.0.0.0`) ortamında `sessionStorage` tabanlı `X-Hydro-Admin-Token` desteği eklendi.

### Fixed & Hardened

- **Form Eşzamanlılık Koruması & İstek Sınırları (`sessions.py`, `dossier.py`, `schemas.py`, `rate_limit.py`, `config.py`)**:
  - `PUT /sessions/{id}/forms/{form_code}` uç noktasına `ETag` / `If-Match` revizyon kontrolü ve `409 revision_conflict` kurtarma akışı, yazma modellerine `StrictWriteModel` (`extra="forbid"`), liste üst sınırları, workspace bazlı hız sınırları ve fail-closed `HYDRO_AUTH_MODE` doğrulaması eklendi.
- **Çevrimdışı Düşme, Kota & OCR Yoklama Yaşam Döngüsü (`queries.ts`, `useAppStore.ts`, `OcrPage.tsx`, `ocrApi.ts`)**:
  - Tekil ağ okuma hatalarının uygulamayı kalıcı `demo` moduna alması engellendi; çevrimdışı kayıtlarda açık uyarı + `pendingServerSync` + `QuotaExceededError` yakalama ve `OcrPage` ayrılışında sunucu işini koruyarak istemci yoklamasını durdurma eklendi.
- **Akışlı Yüklemeler, Diskten Proje Arşivi & Canlı DB Restore Bariyeri (`security.py`, `project_archive.py`, `db.py`, `main.py`, `reports.py`, `run_web.py`)**:
  - Yüklemeler `stream_upload_to_tempfile` ile diske akışlandı; JSON gövde boyutu `32 MB` ile sınırlandı; eski export dosyaları 24 saat TTL ile temizlenir hale getirildi; proje arşivleri geçici `.zip` dosyası üzerinden akışlandı; canlı DB değişimi sırasında `503 db_restoring` (`Retry-After: 2`) bariyeri ve SQLite'ta `HYDRO_WEB_WORKERS=1` koruması eklendi.
- **OCR / PDF / CAD Doğruluğu & CI Kapsam Kapısı (`report_ocr.py`, `dossier.py`, `plan_profile.py`, `webapp/Dockerfile`, `.github/workflows/test.yml`)**:
  - PDF satır gruplama, noktalı ondalık ayrıştırma, CAD dış çap okuma ve BOTAŞ form bulgu kontrolleri iyileştirildi; Docker imajına `tesseract-ocr-tur/eng` eklendi; CI web pytest işine `--fail-under=80` kapsam kapısı eklendi.

## 1.9.1 - 2026-11-18

### Added

- **Süreç-içi Windows 10/11 WinRT OCR & PDF Motoru (`hidrostatik_test/services/report_ocr.py`, `requirements-ocr.txt`)**:
  - Harici `tesseract.exe` alt süreci başlatmadan çalışan Windows 10/11 `Windows.Media.Ocr` motoru (`tr-TR` öncelikli dil seçimi, `4096 px` güvenli ölçekleme ve çok sütunlu BOTAŞ form tablo satır eşlemesi) ile yerleşik `Windows.Data.Pdf` sayfa görüntüleme yedeği eklendi (`winrt-*~=3.2.1.0; sys_platform == "win32"`).
- **Yeni Program İkonu & Marka Sistemi (`tools/generate_icons.py`, `assets/icons/*`, `webapp/frontend/public/*`, `HydroLogo.tsx`)**:
  - Boru kesiti, hidrostatik su dalgası ve manometre temalı ikon seti (`.icns`, `.ico`, `favicon.svg`, `apple-touch-icon.png`, PWA `site.webmanifest`) masaüstü ve web sürümlerine entegre edildi.
- **BOTAŞ Form Ağacı Filtreleri, Yapışkan Tablolar & Excel TSV Yapıştırma (`Sidebar.tsx`, `DecisionStrip.tsx`, `RightPanel.tsx`, `FormBodyEditor.tsx`, `AcceptanceFormEditor.tsx`, `MonitoringFormEditor.tsx`, `pasteUtils.ts`)**:
  - Sol menüye `Tümü | Bulgulu | Eksik` filtre sekmeleri, üst karar şeridine `Formlar · Dolu/11` rozeti ve sağ panele `BOTAŞ Form Dosyası` ilerleme kartı eklendi.
  - Geniş form tablolarına sabit başlık/ilk sütun, `@container` düzeni, klavye kaydırma erişilebilirliği ve Excel/Sheets'ten (`TSV`) çoklu hücre/satır yapıştırma desteği eklendi.
- **Dashboard 3 Adımlı İş Akışı & Modüler Proje Modalları (`DashboardPage.tsx`, `ProjectsPage.tsx`, `PlanProfileScanModal.tsx`, `SectionFormsModal.tsx`)**:
  - `Dashboard` üzerinde adım çubuğu eklendi; `ProjectsPage.tsx` bileşenleri ayrıştırıldı.
- **Sürüm Yenilikleri Dokümanı (`WHATS_NEW.md`)**:
  - Hem GitHub Release sayfasında hem uygulama içi Güncelleme Yöneticisi (`UpdateManagerModal`) penceresinde doğrudan görüntülenecek Türkçe sürüm yenilikleri belgesi oluşturuldu.

### Changed

- **Kurumsal Windows Başlatıcı & Paketleme (`desktop_launcher.py`, `HydroWeb.spec`, `build_web_exe.ps1`, `build_exe.ps1`, `installer/hydro_web.iss`)**:
  - Varsayılan port aralığı `18790–18829` olarak güncellendi, başlatıcı penceresine **Küçült** düğmesi ve kapanış onay penceresi eklendi.
  - `build_web_exe.ps1` içinde harici taşınabilir `tesseract.exe` paketlemesi varsayılan olarak kapatıldı (isteğe bağlı `-BundleTesseract`), böylece harici `.exe` alt süreç tetiklemeleri azaltıldı ve Inno Setup'a `PrivilegesRequiredOverridesAllowed=dialog commandline` eklendi.
- **Erişilebilir Yerel `<dialog>` Pencereler & Form Koruması (`Dialog.tsx`, `Sidebar.tsx`, `SectionFormPage.tsx`, `styles.css`)**:
  - Modallar ve mobil çekmece `.showModal()` / `closedby="any"` ve Safari geri dönüşüyle yerel `<dialog>` üzerine taşındı; form sayfalarına kaydedilmemiş değişiklik onayı ve yükleme iskeleti eklendi.
- **Birleşik Release Notları (`.github/workflows/release.yml`)**:
  - `Create unified release notes` adımı `WHATS_NEW.md` içeriğini doğrudan `unified-notes.md` gövdesine yerleştirip sürüm eki olarak da ekleyecek şekilde güncellendi.

### Fixed

- **Kurumsal Ortamlarda `"Sunucuya ulaşılamadı"` & OCR Tanı Hatası (`OcrPage.tsx`, `StatusPanel.tsx`, `ocrApi.ts`, `ocr.py`, `db.py`)**:
  - `StatusPanel` bağlantı/zaman aşımı/HTTP hatalarını (`StatusErrorDetail`, `role="alert"`) açıkça ayıracak şekilde iyileştirildi ve sunucuya ulaşılamadığında sessizce sahte `DEMO_RESULT` gösterilmesi kaldırıldı.
  - Başlatıcı tarafında `HTTP_PROXY` atlatmalı `127.0.0.1` + `instance_id` doğrulaması, `SetErrorMode`, `stdin=os.devnull`, `SO_EXCLUSIVEADDRUSE` ve SQLite `WAL -> DELETE` yedeklemesi sağlandı.

### Security & Reliability

- **Zaman Aşımlı & Önbellekli OCR Yoklaması (`report_ocr.py`, `/api/ocr/status`)**:
  - `_probe_tesseract` alt süreç çağrıları `timeout=4.0`, `stdin=DEVNULL`, `CREATE_NO_WINDOW` ve TTL önbelleği ile korundu; `pypdfium2` yerel DLL hatalarında `OSError` yakalanarak süreç içi `Windows.Data.Pdf` / `Quartz` motoruna güvenli geçiş sağlandı.
  - `HydroWeb --self-test` hem `pypdfium2`/`Windows.Data.Pdf` rasterizer hem de WinRT modül yükleme ve kurulum sonrası duman testini doğrular hale getirildi.

## 1.9.0 - 2026-11-18

- **HYDRO Web Güncelleme Yöneticisi (`WebUpdateManager` & `/api/update/*`)**:
  - GitHub Releases (`SLedgehammer-dev12/HYDRO`) üzerinden `HydroWeb-v*-macos-arm64.dmg` (macOS M1+),
    `HydroWeb-v*-windows-x64-setup.exe` ve `HydroWeb-v*-windows-x64-portable.zip` paketlerini
    denetleme, sürüm notlarını görüntüleme ve ilerleme takibiyle indirme.
  - Zorunlu SHA-256 ve **fail-closed** Ed25519 `.sig` imza doğrulaması; doğrulanmayan dosyaların
    anında reddedilip silinmesi.
  - Paketli `HydroWeb` çalıştırmalarında tek tıkla yerinde kurulum (macOS `.dmg` / Windows
    Inno Setup `.exe` & portable `.zip`) ve yeniden başlatma; `TopBar`, `Sidebar`, `SettingsPage`
    ve `UpdateManagerModal` arayüzü.
- **BOTAŞ Test Bölümü Formları Ağacı & Sıralı Form Denetim Sayfaları (`Seçenek 1`)**:
  - Sol menüde (`Sidebar`) aktif **Proje & Test Bölümü** seçici kartı, 11 zorunlu form
    (`015`..`023`, `KUR-001`, `KUR-002`) ve katlanabilir 5 ek form (`EK-014`, `EK-SPL`,
    `001-027`, `EK-KRT`, `EK-KLP`) için canlı durum göstergeli gezinme ağacı.
  - `#/forms/{form_code}` rotasında (`SectionFormPage` & `FormBodyEditor`) resmî `BOT-FRM`
    başlık, imza, notlar ve çok satırlı tablo düzeni (`rows`, `pig_runs`, `drying`, `findings`),
    satır içi düzenleme (`PUT /api/sessions/{session_id}/forms/{form_code}`) ve form içinden tekil
    doküman OCR tarama (`POST /api/sessions/{session_id}/forms/{form_code}/scan`).
  - `020` (**Hava İçerik Testi Kabul**) ve `022` (**Basınç Testi Kabul**) formlarında isteğe bağlı
    **"Detay Hesaplamaları Göster"** bandı ile mevcut `Hava İçerik Testi` ve `Basınç Değişim Testi`
    hesaplama modüllerinin form içi açılır/kapanır entegrasyonu (`#/air` ve `#/pressure` doğrudan
    rotaları korundu).
  - `Projeler & Kesitler` sayfasında her test bölümü için bulgu özet sayacı, anahtar metrikler ve
    ilk bulgulu forma tek tıkla geçiş desteği.

## 1.8.1 - 2026-11-17

- **Taranmis PDF OCR Rasterizer & Paketli Tesseract Cozumu**:
  - `requirements-ocr.txt` icine Apache-2.0/BSD-3-Clause lisansli `pypdfium2>=4,<6` eklendi;
    `PyMuPDF`/`pdf2image` kurulu olmayan paketli dagitimlarda taranmis (metin katmani olmayan)
    PDF dosyalari artik dogrudan sayfalar halinde goruntuye donusturulup OCR ile okunuyor.
  - macOS uzerinde yerel `Quartz` (`CGPDFDocument`) yedek PDF rasterizer eklendi ve hem `report_ocr`
    hem dondurulmus CAD pafta (`ocr_pdf_page_rotated` / `plan_profile`) akisina baglandi.
  - Windows `HydroWeb` paketine taşınabilir Tesseract + `tur.traineddata` / `eng.traineddata`
    otomatik gomuluyor ve `_resolve_tesseract_cmd` paket icindeki binary/tessdata'yi otomatik buluyor.
  - `HydroWeb --self-test` artik gercek taranmis (yalnizca goruntu) PDF OCR dogrulamasini da iceriyor;
    klasik masaustu dagitimlarina da `requirements-ocr.txt` ve `pypdfium2` eklendi.

## 1.8.0 - 2026-11-17

- **OCR Dosya & Proje Eşleme + Otomatik Form/Hesap Hattı (`DOSSIER_SCHEMA_VERSION = 3`)**:
  - Çoklu BOTAŞ test dosyalarının, Hizan mühendislik hesap sayfalarının, `.xlsx`/`.xls`
    raporlarının ve tekil test raporlarının doğrudan proje/bölüm bazlı kaydı (`commit-dossier`).
  - Mevcut projelerde bulanık ad eşlemesi (`>= %70`), KP aralığı (`±5 m`) bazlı kesit eşlemesi,
    eşleşme yoksa otomatik yeni proje + test bölümleri + 11 zorunlu `BOT-FRM` form slotu oluşturma.
  - Kümülatif hesaplama (`profile`, `air`, `pressure`, `pig`), 11 operasyonel kontrol ve katı
    şartname sınırları (`Vpa < 1.06 * Vp`, `PL = 0.30 bar`, `%0.2` basınçlandırma sapması, `24.0 saat`).
  - Demo/örnek verilerin çevrimiçi boş oturumlara sızmasını engelleyen izole başlangıç (`createEmptyInputs`).
- **HYDRO Web Bağımsız Masaüstü Paketleme ve Dağıtım (macOS M1+ & Windows)**:
  - `webapp/desktop_launcher.py` ve `HydroWeb.spec`: gömülü FastAPI + derlenmiş React arayüzünü yerel
    olarak başlatıp varsayılan tarayıcıda açan, durum/durdurma kontrollü bağımsız masaüstü paketi.
  - macOS Apple Silicon (`arm64`, M1/M2/M3/M4+) için `build_web_dmg.sh` (`HydroWeb-v1.8.0-macos-arm64.dmg`).
  - Windows x64 için Inno Setup kurulum sihirbazı (`installer/hydro_web.iss`,
    `HydroWeb-v1.8.0-windows-x64-setup.exe`) ve taşınabilir `.zip` (`build_web_exe.ps1`).
  - `--self-test` canlı ikili dosya doğrulama kapısı, Ed25519 imza ve GitHub Actions `release.yml` entegrasyonu.
- **Kapsamli denetim remedasyonu (audit remediation)**:
  - Domain: negatif B kabulu, `nan/inf` dogrulamasi, tam `%6` sinirinda FAIL,
    termal denge icin ardışık 4 saatlik pencereler, tek tarafli `%0.2` kontrolu,
    bicubic ekstrapolasyonun kapatilmasi.
  - Veri: BOTAŞ = kurum ici workbook semantigi netlestirildi; olu
    `botas_reference_table_v1.*` dosyalari kaldirildi; A/B tablosu icin
    monotonluk/sureklilik denetimi ve 7 °C anomalisini yakalayan test eklendi.
  - Servisler: `DownloadManager` resume tek thread, katı artefakt/checksum
    sozlesmesi, guvenli zip cikarma, yedek + atomik kurulum + rollback + log,
    SQLite thread guvenligi ve UTC zaman damgalari, PDF/Excel escaping ve
    atomik yazma.
  - UI: rapor cokmesi giderildi; bayat katsayi kapisi, mod provenance temizligi,
    test bazli karar modeli, canli sonuc kaydi, banner durumu, alan araligi
    dogrulamasi, tek checklist kaynagi, ayri 10.1 ortam sicakligi alani,
    yenileme firsatlarinin azaltilmasi, gercek `DownloadManager` instance'i.
  - Paketleme/CI: `.zip` + cift checksum sozlesmesi, runtime hook, surum tek
    kaynagi, tag↔surum kapisi, Windows matrisi duzeltmesi, Xvfb'li release
    testi, ruff/mypy yapilandirmasi.
- **Domain: A/B fizik modeli**
  - B artik hacimsel olarak hesaplaniyor: varsayilan `B = beta - 3*alpha`;
    lineer ve sicakliga bagli `3*alpha(T)` opsiyonel.
  - B kaynagi secilebilir: kurum ici tablo (varsayilan), GAIL, otomatik.
  - A'nin `1/bar` ve formülde `micro/bar` oldugu boyut analiziyle dogrulandi
    (`docs/spec/ab_methods_and_units.md`).
- **Veri: A anomalisi onarimi**
  - 7 °C / 81-100 bar A anomalisi ham CSV degistirilmeden calisma zamaninda
    onariliyor (7/90: 45.515 -> 47.115); `repaired` / `repair_note` provenance.
- **Guvenlik: guncelleme imzasi varsayilan acik**
  - Ed25519 detached imza (`<artifact>.sig`) fail-closed zorunlu; public key
    `app_metadata` icinde gomulu, ozel anahtar repo disinda.
  - `tools/update_signing.py` (generate/sign/verify/fingerprint); CI secret'i
    `HYDRO_UPDATE_PRIVATE_KEY`; imzasiz/bozuk paket kurulmuyor.
- **Dokumantasyon**: A/B yontem ve birim arastirmasi, imza runbook'u,
  remediation raporu ve guncel test sayilari.
- **UI ergonomisi (Faz 2)**: her zaman gorunur karar seridi (kural + limit +
  marj), zorunlu alan kapisi ve gerekcesi, dinamik `*`, `Enter`/`Shift+Enter`/
  `Ctrl+Enter`/`F5`, hatali alana odak + kaydirma, panel bazli mousewheel,
  birim/terminoloji standardi (`°C`, `m³`, `m/s`, `10^-6/bar`), varsayilan
  gorunur akis listesi, kucuk ekranda otomatik detay paneli gizleme.
- **OCR rapor kontrolu**: PDF metin katmani + opsiyonel Tesseract, rapor semasi,
  alan/guven cikarimi, hesaplanan degerlerle toleransli karsilastirma, CLI
  (`tools/ocr_report.py`) ve `Rapor > Test Raporu Kontrol (OCR)...` arayuzu
  (ozet/alan/uyusmazlik/uyari sekmeleri, JSON kaydetme, insan onayi).
- **Web uygulamasi (Faz 3)**: FastAPI + SQLAlchemy backend, React 19 + Vite +
  Tailwind + Three.js frontend; 9 sekmeli arayuz, tam saha 3D sahnesi, oturum,
  rapor exportu, OCR yukleme/analiz ve Docker dagitimi. 87 backend testi,
  653 masaustu testi, 9/9 sekme smoke.
- **Graphify**: `skills/graphify/` ve `docs/codebase_map.md`
  (2.200+ dugum, 18.000+ kenar, web backend dahil).
- **Test ve E2E**: 550+ otomatik test; kaynak-only branch kapsami ~%79;
  geometri -> A/B -> hava + basinc -> karar -> txt/pdf/xlsx rapor -> SQLite
  oturum kaliciligi -> updater asset/imza sozlesmesi e2e akisi.

## 1.7.3 - 2026-06-08

- **Surum Tek Kaynaktan Yonetiliyor (Version Automation)**:
  - `HidrostatikTest.spec` artik surumu `hidrostatik_test/app_metadata.py` icindeki `APP_VERSION` degerinden okur; spec dosyasindaki sabit `1.7.0` kaldirildi.
  - `build_dmg.sh` spec dosyasini `sed` ile yamalamayi birakti; macOS `BUNDLE` icindeki `CFBundleShortVersionString` / `CFBundleVersion` degerleri ayni kaynaktan uretiliyor.
  - macOS icin `target_arch='universal2'` denemesi eklendi; evrensel olmayan Python'da yerel mimariye guvenli dusus yapiliyor.
- **Test ve CI Genisletmesi**:
  - Otomatik test paketi 291 teste cikarildi (domain, servis, veritabani ve UI akislari).
  - CI'a kaynak-only kapsam olcumu ve bloklayici domain mypy adimi eklendi.
  - Updater'a SHA-256 artefakt dogrulamasi eklendi.

## 1.7.2 - 2026-06-08

- **Refactor (davranis korunarak)**:
  - UI sabitleri `hidrostatik_test/ui/constants.py` altinda tek kaynakta toplandi.
  - A/B katsayi secim ve dogrulama mantigi `hidrostatik_test/domain/coefficient_manager.py` modulune tasindi.
  - Enum/string karsilastirmalarindaki tutarsizliklar ve birkac UI hatasi giderildi.
- Otomatik test paketi genisletilerek kapsam artirildi.

## 1.7.1 - 2026-06-08

- **PyInstaller Derleme Düzeltmeleri (Build & Packaging Fixes)**:
  - Windows `.exe`'de "Importing the numpy C-extensions failed" hatası giderildi.
  - macOS `.app`'in açılışta sessizce çökmesi engellendi.
  - `build_exe.ps1`'e `--collect-all numpy` ve `--collect-all scipy` parametreleri eklenerek C-extension modüllerinin paketlenmesi sağlandı.
  - `HidrostatikTest.spec`'e numpy/scipy hidden import'ları eklendi (`numpy.core._multiarray_umath`, `scipy.interpolate` vb.).
  - PyInstaller runtime hook (`_pyinstaller_hook.py`) oluşturuldu: Windows'ta `os.add_dll_directory()` ile DLL yolları, macOS'te `DYLD_LIBRARY_PATH` ile `.dylib` yolları ayarlanır.
  - Spec dosyasındaki versiyon `1.6.0` → `1.7.0` olarak güncellendi (önceden outdated'ti).
- **Import Esneklik İyileştirmeleri (Import Resilience)**:
  - `numpy`, `scipy`, `CoolProp` import'ları `try/except` bloklarına alındı. Eksik kütüphane durumunda uygulama çökmek yerine `table_v1` (bilinear) backend'i ile çalışmaya devam eder.
  - `bicubic` interpolasyon numpy/scipy yoksa otomatik olarak `bilinear` (saf Python) fallback'e düşer.
- **macOS İmzalama ve Hardened Runtime**:
  - `build_dmg.sh`'e ad-hoc code signing adımı eklendi (`codesign --deep --force --sign -`).
  - `runtime_entitlements.plist` oluşturuldu: `com.apple.security.cs.disable-library-validation`, `allow-unsigned-executable-memory`, `allow-dyld-environment-variables` exception'ları ile imzasız `.dylib` yüklenmesine izin verilir.
  - `Info.plist`'e `NSHighResolutionCapable`, `NSAppTransportSecurity` eklendi.

## 1.7.0 - 2026-06-08

- **Güncelleme Mekanizması Yeniden Tasarlandı (Update Manager Redesign)**:
  - `DownloadManager` servisi eklendi: chunked HTTP download, pause/resume, SHA-256 doğrulama, exponential backoff retry.
  - `DownloadDialog` UI widget eklendi: Toplevel progress bar, anlık hız/ETA gösterimi, duraklat/devam et/iptal kontrolleri.
  - Güncelleme akışı tarayıcı yönlendirme yerine uygulama içi indirme yöneticisi ile çalışacak şekilde yeniden tasarlandı.
  - macOS self-update desteği eklendi: DMG mount → kopyalama → xattr temizlik → yeni app açma.
- **Test ve Derleme Altyapısı**:
  - Windows ve macOS build doğrulama scriptleri eklendi (`tests/test_build_windows.ps1`, `tests/test_build_macos.sh`).
  - Release workflow'una build artifact boyut doğrulama adımı eklendi.
  - Otomatik test paketi 157 test ile korunmaya devam ediyor.

## 1.6.2 - 2026-06-06

- **Çalışma Zamanı Düzeltmeleri (Runtime Hotfixes)**:
  - macOS ve Linux sistemlerinde otomatik veya manuel güncelleme denetimi yapılırken powershell komut satırı aracının bulunmaması durumunda oluşan `FileNotFoundError` hatası giderildi (PowerShell yoksa düzgün bir şekilde hata yakalanıp atlanmaktadır).
  - Güncelleme denetimi hata geri bildirimi sırasında `Tkinter` callback'lerinde oluşan lambda değişken kapsamı hatası (`NameError: cannot access free variable 'exc'`) giderilerek arayüz kararlılığı artırıldı.
  - Bağımlılık paketleme spec'inde (`HidrostatikTest.spec`) ve betiklerinde (`build_exe.ps1`) `iapws` kütüphanesi hariç bırakılarak GPLv3 lisans uyumluluğu ve paketleme bütünlüğü sağlandı.

## 1.6.1 - 2026-06-02

- **Derleme Hata Düzeltmeleri (Hotfix)**:
  - PyInstaller excludes listesinden `scipy` kaldırıldı; böylece `WaterPropertyTableBackend` interpolasyon hesaplamasında kullanılan `scipy.interpolate` modülünün bulunamaması nedeniyle uygulamanın açılışta çökmesi kökünden engellendi.
  - PyInstaller excludes listesinden `openpyxl` kaldırıldı; böylece rapor dışa aktarma (Excel Export) adımında karşılaşılan Excel motoru yükleme hatası çözüme kavuşturuldu.
  - Windows (`.exe`) ve macOS (`.dmg`) paketleme spec ve betik dosyaları güncellenerek kararlı çalışma her iki platformda da garantiye alındı.

## 1.6.0 - 2026-06-01

- **Faz 4.1: İkinci Backend Doğrulama (IAPWS-95)**:
  - CoolProp dışı bağımsız IAPWS-95 su özellik hesaplama motoru geliştirici/development moduna özel olarak entegre edildi.
  - "Hesap" menüsü altına "Geliştirici Modu" menü seçeneği eklenerek bu modun aktif/deaktif edilebilmesi sağlandı.
  - IAPWS-95 seçildiğinde GPLv3 lisans uyumluluk uyarıları içeren görsel uyarı bandı dinamik hale getirildi.
  - Bağımlılıklar `requirements-dev.txt` içerisine izole edilerek standart dağıtımların lisans kapsamı dışında kalması sağlandı.
- **Faz 4.2: Çoklu Oturum Yönetimi**:
  - `TestSession` veri modeli oluşturularak tüm form elemanları, aktif checklist adımları, wizard ilerlemesi ve zaman serisi verileri oturum snapshot'ı olarak kaydedilebilir hale getirildi.
  - Arayüze "Yeni" oturum başlatma, "Kaydet" ve oturumlar arası hızlı geçiş sağlayan dinamik combobox araç çubuğu eklendi.
  - Kullanıcı girdilerinde ve form değişikliklerinde otomatik oturum kaydetme (auto-save) tetikleyicileri entegre edildi.
- **Faz 4.3: SQLite Veritabanı Entegrasyonu**:
  - `DatabaseManager` ile WAL modu ve yabancı anahtar (foreign key) kısıtlamalarını içeren SQLite tabanlı kalıcı veri katmanı eklendi.
  - JSON ve SQLite oturum kayıtları arasında birebir veri modeli eşitliği sağlandı.
  - Menüye "Dosya -> Oturum Geçmişi..." eklenerek kayıtlı oturumların Treeview üzerinden izlenmesi, silinmesi ve yüklenebilmesi sağlandı.
  - Oturum istatistikleri penceresi ile veritabanındaki test durumları, tipleri ve kayıt sayıları görsel özet rapor olarak sunuldu.
- **Faz 4.4: CI/CD Pipeline ve Çoklu Platform Derleme**:
  - Ruff (kod formatlama) ve MyPy (statik tip kontrolü) test otomasyonu Github Actions entegrasyonu tamamlandı.
  - Windows (`.exe`) ve macOS (`.dmg`) için otomatik çoklu platform derleme süreçleri kuruldu.
  - Otomatik test paketi 157 teste çıkarılarak kararlı çalışma garanti altına alındı.

## 1.5.9 - 2026-04-06

- Arayuz uc bolmeli ve yeniden boyutlandirilabilir hale getirildi; girdi paneli sola, aktif test sekmeleri ortaya, detay raporu saga tasindi.
- A/B secim akisi `Otomatik / Tablo / Manuel` olarak sadelelestirildi; tablo modunda `BOTAS referans tablosu` ile `GAIL referans tablosu` ayri secenekler olarak sunuluyor, su backend secimi ust menuden yonetiliyor.
- Test bolumu profilinde API 5L PSL2 malzeme secimi, otomatik SMYS atamasi, canli basinc penceresi, kot semasi ve `%100 SMYS` span kontrolu eklendi.
- NGTL 5007 tek kesit limitleri (`20 km` ve `12.500 m3`) geometri ve basinc kontrolu icine alindi; asim durumlari canli uyari olarak gosteriliyor.
- Girdiler icin genel canli dogrulama sistemi eklendi; hatali veya eksik alanlar renkli olarak vurgulaniyor ve kullaniciya aciklayici etiketler gosteriliyor.
- Dinamik hesap akisi guclendirildi; ilgili girdiler degistiginde katsayilar, basinc kontrolu ve nihai karar karti otomatik yenileniyor.
- Otomatik test paketi 120 teste cikarildi.

## 1.5.8 - 2026-04-03

- Aktif sekme icin canli `Detay Raporu` paneli eklendi; katsayi kaynagi, kullanici girdileri ve karar hesabinda kullanilan ara terimler arayuzde gorunur hale getirildi.
- Manuel A/B modlarinda katsayinin kullanici tarafindan girildigi ve degerlendirmede hangi degerin kullanildigi artik acikca ayirt ediliyor.
- `Katsayi Durumu` paneline kisa kaynak rozetleri eklendi; `HESAP / REFERANS / MANUEL / YENILE` durumu tek bakista gorulebiliyor.
- A ve B alanlarinin yanina da ayni kaynak rozetleri tasindi; kullanici formdan ayrilmadan aktif katsayi kaynagini gorebiliyor.
- Hesap ve degerlendirme butonlari renkli ilerleme geri bildirimi aldi; hesap sirasinda sari, tamamlandiginda yesil, uyari/hata durumunda turuncu-kirmizi durum kisa sureyle gosteriliyor.
- Guncelleme paketi hedef klasoru secim ekranindaki `farkli klasor sec / mevcut klasorle devam et / iptal` akisi testle koruma altina alindi.

## 1.5.7 - 2026-04-03

- `A ve B Katsayisi.xlsx` kaynagindan uretilen kurum ici `A/B` kontrol tablosu uygulamaya eklendi.
- Hava ve basinc testlerinde mevcut hesaplanan katsayilar ile kontrol tablosu degerleri ayni ekranda karsilastirilabilir hale getirildi.
- Kontrol tablosu ozeti rapor ve oturum kaydina da eklendi; resmi tablo kapsami `T=1-25 degC`, `P=30-120 bar` olarak korunuyor.

## 1.5.6 - 2026-04-03

- Updater uygulama adimi `cmd + .cmd` yerine Unicode yol adlarina daha dayanikli `PowerShell + .ps1` akisina tasindi.
- Guncelleme script'i `utf-8-sig` ile yazilarak Turkce karakter iceren klasor adlarinda gorulen bozulma riski azaltildi.
- Dosya kopyalama `Copy-Item -LiteralPath` ile yapilacak sekilde degistirildi; `robocopy/cmd` tabanli karakter sorunu ortadan kaldirildi.
- Updater testleri Turkce karakterli yol senaryosu ile genisletildi; otomatik test paketi 76 teste cikarildi.

## 1.5.5 - 2026-04-03

- `Yan Paneli Gizle/Goster` kontrolu eklendi; operator isterse sag yardimci alan kapatilarak calisma alani genisletilebiliyor.
- `Bilgi Notlarini Goster/Gizle` kontrolu eklendi; varsayilan ekranda statik aciklama bloklari gizlenerek daha kompakt bir akisa gecildi.
- Sag panel yerlesimi ve sash konumu daha tutarli hale getirildi; kapanista gorulen gereksiz Tk callback gurultusu temizlendi.
- UI regresyon testleri yan panel ve bilgi notu gorunurluk kontrolleriyle genisletildi; otomatik test paketi 75 teste cikarildi.

## 1.5.4 - 2026-04-03

- Manuel guncelleme kontrolunde yeni surum bulundugunda kurulum akisi artik dogrudan teklif ediliyor; sadece acilista degil, kullanici talebinde de `indir/uygula` akisi basliyor.
- Guncelleme paketi hedef klasoru icin `farkli klasor sec / mevcut klasorle devam / iptal` secenekleri netlestirildi; onceki sessiz varsayilan davranis kaldirildi.
- Sag yardimci alan `Rehber / Durum / Kayit` sekmelerine ayrildi; uzun tek kolon nedeniyle olusan dikey yigilma azaltildi.
- Hava, basinc ve saha sekmeleri genis ekranlarda yatay alani daha iyi kullanacak sekilde iki kolonlu duzene yaklastirildi.
- UI ve updater testleri genisletildi; otomatik test paketi 73 teste cikarildi.

## 1.5.3 - 2026-04-02

- Arayuz kok seviyede ve sekme seviyesinde kaydirilabilir hale getirildi; buyuk ama dikey olarak uzun ekranlarda tasma davranisi azaltildi.
- `Boru Kesiti` bolumu sikistirildi; `Hat uzunlugu` ust satira alindi ve segment tablosu varsayilan olarak gizlendi.
- Ayrik `Uygulama / Guncelleme` paneli kaldirildi; guncelleme akisi menu uzerinden korunarak ana ekran sadeletirildi.
- `Canli Sema` paneli aktif sekme, segment geometri, checklist ilerlemesi, katsayi durumu ve pig hizina gore dinamik guncellenir hale getirildi.
- Guncelleme paketi icin kullanici secimli indirme klasoru ve kurulum onayi eklendi; updater bu klasoru dogrudan kullanir hale getirildi.
- UI ve updater regresyon testleri genisletildi; otomatik test paketi 71 teste cikarildi.

## 1.5.1 - 2026-03-31

- `pipe_catalog.py` icindeki ASME B36.10 katalogu, Wermac uzerindeki `part-a`...`part-k` tablolarina gore NPS `1/8`-`80` araliginda yeniden uretildi.
- Daha once eksik kalan buyuk cap aileleri (`48`, `52`, `56`, `60`, `64`, `68`, `72`, `76`, `80`) ve ara et kalinliklari dropdown seceneklerine eklendi.
- Schedule adi olmayan ama B36.10 tablosunda bulunan ara et kalinliklari UI'de `WT ... mm (B36.10)` biciminde secilebilir hale getirildi.
- Katalog testleri buyutulerek buyuk cap kapsamasi ve unlabeled wall-thickness satirlari otomatik olarak dogrulanir hale getirildi.
- Otomatik test paketi 42 teste cikarildi.

## 1.5.0 - 2026-03-31

- `A` ve `B` katsayilari icin `referans - hazir dogrulanmis nokta` secenegi eklendi.
- Hava testi ve basinc testi ekranlarina referans nokta acilir listeleri baglandi.
- Referans modunda secilen noktanin `A` degeri dogrudan, `B` degeri ise secili su beta referansi ve celik alpha ile olusturulur.
- Alan ipuclari, durum mesajlari ve rapor icerigi secilen referans noktasini gosterecek sekilde genisletildi.
- Basinc testi icin `A referans` akisi da otomatik test kapsamına alindi.
- Otomatik test paketi 41 teste cikarildi.

## 1.4.0 - 2026-03-31

- A katsayisi icin hava testi ve basinc testi ekranlarina `otomatik` ve `manuel` secenekleri eklendi.
- B katsayisi icin secim modeli checkbox yerine daha acik `otomatik` ve `manuel` secenegine donusturuldu.
- A ve B alanlarinin kilitli/duzenlenebilir davranisi secilen moda gore dinamik hale getirildi.
- Alan mesajlari ve aciklayici bilgi satirlari, secilen katsayi kaynagina gore guncellenecek sekilde zenginlestirildi.
- Rapor metnine A/B secenekleri de eklendi.
- UI regresyon testleri manuel A ve manuel B akislari ile genisletildi.
- Otomatik test paketi 38 teste cikarildi.

## 1.3.1 - 2026-03-30

- `4-NGTL 0-GN-P-002-5007 R4` sartnamesindeki hava icerik ve basinc testi veri giris tanimlari arayuze acikca yansitildi.
- Hava icerik testi icin `P = 1.0 bar` kosulu cekirdek seviyede dogrulanir hale getirildi.
- Basinc testinde `dT = Tilk - Tson` ve `Pa = Pilk - Pson` isaret tanimi UI ve rapora eklendi.
- `A` ve `B` katsayilari icin IAPWS-95 capraz kontrol noktalarini koruyan yeni cekirdek testleri eklendi.
- GitHub updater modulu, Python TLS zinciri hata verdiginde Windows PowerShell fallback'i kullanacak sekilde guclendirildi.
- `NGTL_5007_Validation.md` ile sartname, katsayi ve updater ariza notlari proje icine kaydedildi.
- Otomatik test paketi 36 teste cikarildi.

## 1.3.0 - 2026-03-30

- UI form temizleme ve karar karti sifirlama davranisi duzeltildi.
- `K` ve celik preset geri yukleme davranislari tutarli hale getirildi.
- Canli validasyon aktif sekmeye gore daraltildi.
- Rapor metni surum ve giris ozetleriyle genisletildi.
- `0 bar` su ozellik hesaplari cekirdek seviyede reddedildi.
- ASME B36.10 tabanli cap ve schedule secim listesi eklendi.
- Farkli et kalinliklarina sahip segmentli geometri modeli eklendi.
- Ust menu yapisi `Dosya`, `Rapor`, `Guncelleme`, `Hakkinda` olarak duzenlendi.
- GitHub Releases tabanli updater modulu eklendi.
- Acilista otomatik guncelleme kontrolu ve manuel guncelleme kontrolu eklendi.
- Windows `.exe` icin indir ve uygula akisi eklendi.
- Repo-ozel `hidrostatik-test-v*` release tag duzeni eklendi.
- Otomatik test paketi 33 teste cikarildi.
- Windows manifest, uygulama metadata'si ve release build scripti iyilestirildi.
- GitHub release'e uygun zip, checksum ve release note uretimi eklendi.
- Monorepo ve bagimsiz repo icin GitHub Actions workflow dosyalari eklendi.
