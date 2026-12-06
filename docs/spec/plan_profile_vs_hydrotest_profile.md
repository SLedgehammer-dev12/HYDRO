# Spec: Detaylı Plan-Profil vs Hidrostatik Test Profili Ayrımı, Sınıflandırma ve 2D/3D Güzergâh Senkronizasyonu

**Hedef Sürüm:** HYDRO v2.9.5+ (Mevcut baz: v2.9.4)
**Referans Mimari:** `Hydrostatik Test Section` (`section_engine/parsers/*`, `section_engine/domain/optimizer.py`)

---

## 1. Objective (Amaç ve Kullanıcı İş Akışı)

HYDRO uygulamasında pafta tarama ekranı üç mod sunar: **Otomatik (`auto`)**, **Detaylı Plan-Profil (`detailed_plan_profile`)** ve **Hidrostatik Test Profili (`hydrotest_section_profile`)**. Mevcut v2.9.4 sürümünde iki farklı mühendislik pafta tipinin veri modeli, çoklu dosya birleştirme mantığı ve 2D/3D sahne davranışı birbirine karışmaktadır.

Bu spesifikasyon aşağıdaki iki temel iş akışını kesin sınırlarla ayırır:

1. **Detaylı Plan-Profil Paftaları (Güzergâh / Master Alignment Akışı):**
   - Pafta üzerinde açık ve gerçek test bölümü sınırları okunmadığı sürece **test bölümü üretilmez** (birden fazla pafta yüklense bile dosya başına ayrı bölüm oluşturulmaz).
   - Tüm paftalardan **Eğik Mesafe (EM) KP** ekseni, başlangıç/bitiş KP'leri, zemin/boru kotları, et kalınlığı segmentleri, SOME yatay kurpları ve geçiş noktaları birleştirilerek **1 tam boru hattı (Ana Güzergâh / Master Alignment)** oluşturulur.
   - 2D ve 3D görünüm bu tam boru hattı üzerinden çizilir.
   - Kullanıcı isterse test bölümlerini manuel ekleyebilir **veya** sahadan test raporları geldikçe raporlardaki bölüm numarası ve başlangıç/bitiş KP'leri otomatik olarak bu tam 2D/3D hattın üzerine işlenir.
   - Testler tamamlandıkça tüm bölümler aynı 2D/3D hat üzerinde görünür ve hattın toplam başlangıç–bitiş KP sınırlarıyla süreklilik/kapsam kontrolü yapılır.

2. **Hidrostatik Test Profili Paftaları (Önceden Tanımlı Test Bölümleri Akışı):**
   - Bütün test bölümleri pafta üzerinde zaten tanımlıdır.
   - İster tek bir PDF içinde birden fazla sayfa/bölüm olsun, ister her test bölümü ayrı PDF/DWG/DXF/Excel/görsel dosyası olsun, her biri kendi **gerçek test bölümü** olarak alınır.
   - Program bölüm KP'leriyle **kesinlikle oynamaz** (`_auto_split_spans` devre dışı); okunan gerçek KP aralıkları, ekstrem kotlar (`Hs`, `He`, `Hmax`, `Hmin`) ve et kalınlığı segmentleriyle doğrudan bölüm listesini, 2D ve 3D görüntüyü oluşturur.
   - Test raporları sonradan yüklendikçe rapor KP'leri ve kotları, profildeki bölüm KP/kotlarıyla karşılaştırılır; uyumsuzluk varsa kullanıcıya net uyarı/hata bildirilir.

3. **Akıllı Sınıflandırma (Otomatik Mod) + Manuel Seçim Önceliği:**
   - Manuel seçim (`Detaylı Plan-Profil` veya `Hidrostatik Test Profili`) her zaman korunur ve otomatik sınıflandırıcıyı **kesin olarak geçersiz kılar**.
   - `Otomatik` modda program, pafta üzerindeki somut mühendislik işaretlerine (Jeolojik Etüt, Kazı Sınıfı, Özdirenç, SOME kurp tablosu vs. `HİDROSTATİK TEST PROFİLİ`, `Hs/He/Hmax/Hmin`, `Section N`, dikey bölüm ayırıcıları) bakarak puanlı karar verir.

---

## 2. İki Profil Çeşidi Arasındaki Farklar

| Özellik / Boyut | Detaylı Plan-Profil Paftası | Hidrostatik Test Profili Paftası |
|---|---|---|
| **Mühendislik Amacı** | Boru hattı inşaat/güzergâh tasarım paftası | Onaylı hidrostatik test bölümleme ve basınç/kot profili |
| **Test Bölümü Bilgisi** | Yok (veya yalnızca referans tablo başlığı — gerçek test bölümü içermez) | Var — her bölümün numarası, başlangıç/bitiş EM KP'si ve kotları tanımlı |
| **Jeolojik / Zemin Etüt Bantları** | **Var:** Jeolojik Etüt, Kazı Sınıfı, Zemin Özgül Direnci (Özdirenç), Zemin Formasyonu, Katodik Koruma / İstimlak | **Yok** |
| **Üst Plan / Yatay Geometri** | **Var:** Üst yarıda plan görünümü, SOME (PI) yatay kurp tablosu, UTM/açı koordinatları | **Yok** (veya sadece şematik profil eğrisi) |
| **Alt Bant Yapısı** | Çok satırlı mühendislik tablosu: Zemin Kotu, Boru Üst Kotu, Ara Mesafe, Yatay Mesafe (YM), **Eğik Mesafe (EM)**, Et Kalınlığı, Kazı Sınıfı, Jeoloji | Test odaklı özet bant/callout: `Hs`, `He`, `Hmax`, `Hmin`, `EM` / `YM` başlangıç-bitiş, `Section N`, test basıncı (`Pmin/Pmax`), alt et kalınlığı ölçü çubuğu |
| **KP Eksen Önceliği** | **Eğik Mesafe (EM) KP** (boru hattı gerçek başlangıç–bitiş uzunluğu) | **Eğik Mesafe (EM) KP** (bölüm gerçek başlangıç–bitiş uzunluğu, YM hariç) |
| **Çoklu Dosya Davranışı** | Tüm dosyalar KP sırasıyla birleşir → **1 tam güzergâh (0 otomatik test bölümü)** | Tek PDF'te N sayfa/bölüm veya N ayrı dosya → **N adet ayrı test bölümü** |
| **KP Sınırlarına Müdahale** | Bölüm üretilmez; sadece toplam `min_kp .. max_kp` ve süreklilik/boşluk kontrolü | **Asla değiştirilmez** — otomatik bölme/birleştirme yapılmaz |
| **2D / 3D Görünüm** | Tek parça tam boru hattı; test raporları geldikçe bölümler bu hattın üzerine işlenir | Tüm test bölümleri sınırlarıyla birlikte baştan 2D ve 3D olarak çizilir |
| **Sonradan Rapor Yükleme** | Raporun bölüm no + KP aralığı 2D/3D tam hatta otomatik işlenir, hat başlangıç/bitişi ile kontrol edilir | Raporun KP ve kotları mevcut test bölümünün KP/kotları ile kıyaslanır, sapmada kullanıcı uyarılır |

---

## 3. Pafta İçeriğine Göre Karar Matrisi (Otomatik Mod + Manuel Mod)

### 3.1. Manuel Seçim Kuralları (Kesin Öncelik)
- **`profile_mode = "detailed_plan_profile"`:**
  - Sınıflandırıcı sonucu her zaman `detailed_plan_profile`, `commit_mode = "master_alignment_only"`.
  - Backend `draft_sections = []` döner (veya bölüm üretimi kapalıdır); hiçbir zaman dosya başına sahte `K-01..K-N` bölümü üretilmez.
  - Yalnızca istisna: Kullanıcı arayüzde açıkça manuel bölüm eklemek isterse proje kaydedildikten sonra (veya manuel bölüm ekleme aracıyla) kendisi tanımlar.
- **`profile_mode = "hydrotest_section_profile"`:**
  - Sınıflandırıcı sonucu her zaman `hydrotest_section_profile`, `commit_mode = "create_sections"`.
  - `_auto_split_spans` **asla** çağrılmaz.
  - Çok sayfalı PDF → her sayfa ayrı bölüm adayı (`parse_pdf_to_section_sheets` yaklaşımı); tek sayfada birden fazla bölüm varsa (örn. dikey ayırıcı + `BÖLÜM 1..N` / `SECTION 1..N` başlıkları) her biri kendi KP sınırıyla ayrı bölüm olarak çıkarılır.
  - Vektörel PDF'ler de (sadece taranmış OCR değil) önce vektör/metin + ayırıcı analiziyle, başarısızsa taranmış profil OCR ile okunur.

### 3.2. Otomatik Mod (`profile_mode = "auto"`) Çok-Sinyalli Karar Kuralları

Her pafta için **Detaylı Plan-Profil Skoru (`S_plan`)** ve **Hidrostatik Test Profili Skoru (`S_hydro`)** hesaplanır:

**Detaylı Plan-Profil Sinyalleri (`S_plan`):**
- `+4`: Jeolojik Etüt / `JEOLOJİK ETÜT` / `JEOLOJİ` / `KAZI SINIFI` / `ÖZGÜL DİRENÇ` / `ÖZDİRENÇ` / `ZEMİN SINIFI` / `FORMASYON` etiketlerinden en az biri
- `+3`: Yatay kurp / `SOME` / `KURP TABLOSU` / `SAPMA AÇISI` / `YARIÇAP (R)` / `UTM` koordinat bandı
- `+2`: Standart plan-profil çoklu alt bantları (`ZEMİN KOTU` + `BORU ÜST KOTU` + `ARA MESAFE` + `EĞİK MESAFE` / `YATAY MESAFE` birlikte)
- `+2`: Pafta adı / antet `PLAN-PROFİL`, `PLAN VE PROFİL`, `-PPL-`, `00_04`, `4000-8000` gibi seri pafta kalıbı
- `+1`: `İSTİMLAK` / `KAMULAŞTIRMA` / `KATODİK KORUMA` / `KORUMA BANDI`

**Hidrostatik Test Profili Sinyalleri (`S_hydro`):**
- `+5`: Açık başlık/antet: `HİDROSTATİK TEST PROFİLİ`, `HİDROSTATİK TEST AKTİVİTESİ PROFİLİ`, `HYDROSTATIC TEST PROFILE`, `TEST SECTION PROFILE`
- `+4`: Test ekstrem callout grubu: aynı paftada `Hs`, `He`, `Hmax`, `Hmin` (en az 2 tanesi değerle birlikte)
- `+4`: Gerçek çoklu bölüm yapısı: paftada ≥ 2 adet açık `SECTION N` / `BÖLÜM N` / `TEST BÖLÜMÜ N` + karşılık gelen KP aralığı veya CAD dikey bölüm ayırıcı çizgileri (`cad_profile`)
- `+3`: Tekil bölüm test anteti: `SECTION \d+` + `EM: X+XXX & EM: Y+YYY` + `YM:` çifti veya `Pmin / Pmax / Test Basıncı` callout'ları
- `-5` (Sahte Pozitif Koruması): Düşey tablo başlığı `"HİDROSTATİK TEST BÖLÜM NO"` veya tekil dağınık `"BÖLÜM 50"` gibi eşleşmeler **tek başına** `S_hydro` artırmaz; yanında geçerli başlangıç–bitiş KP çifti veya callout bulunmalıdır.

**Karar Kuralı:**
- `S_hydro >= 5` ve `S_hydro > S_plan` → `hydrotest_section_profile` (`create_sections`)
- `S_plan >= 3` ve `S_plan >= S_hydro` → `detailed_plan_profile` (`master_alignment_only`)
- Belirsiz / Eşit durum → güvenli varsayılan `detailed_plan_profile` (`master_alignment_only`) + kullanıcıya uyarı ("Pafta türü kesinleştirilemedi; Detaylı Plan-Profil olarak işlendi, Hidrostatik Test Profili ise manuel seçin").

**Çoklu Dosya (Batch) Karar Kuralı (`kp.ts` düzeltmesi):**
- Mevcut `kp.ts:958` hatası ("1 dosya bile `hydrotest_section_profile` olursa tüm batch'i `create_sections` yap") **kaldırılır**.
- `profile_mode` manuel seçilmişse tüm batch o moddadır.
- `auto` modda çoğunluk / ağırlıklı karar uygulanır; eğer aynı batch içinde hem `detailed_plan_profile` hem `hydrotest_section_profile` paftaları karışık tespit edilirse sessizce zorlamak yerine kullanıcıya **karışık pafta uyarısı** gösterilir ve mod seçimi netleştirilir.

---

## 4. `Hydrostatik Test Section` İncelemesi ve `HYDRO v2.9.4` Eksik Noktaları

| # | Alan | `Hydrostatik Test Section` Davranışı (İyi Çalışan) | `HYDRO v2.9.4` Mevcut Durum / Eksik |
|---|---|---|---|
| 1 | **Detaylı Plan-Profil Çoklu Dosya** | `parse_and_merge_files` tüm paftaları tek sürekli `PipelineProfile` olarak birleştirir, bölüm uydurmaz | Her dosya için `_auto_split_spans` ile `K-01` üretiliyor; `kp.ts` hepsini `K-01..K-N` diye dosya başına ayrı bölüme çeviriyor; UI'da "N Bölümü Oluştur" butonu ve taslak bölüm tablosu açık kalıyor |
| 2 | **Otomatik Mod Batch Sınıflandırması** | Plan-Profil ve Mevcut Test Bölümü uçları tamamen ayrı (`POST /api/parse` vs `POST /api/audit/parse-sections`) | `kp.ts:958` tek bir sahte pozitif dosyada (`BÖLÜM 50` / `ocr-profile-band`) tüm 15 paftalık batch'i `hydrotest_section_profile` + `create_sections`'a çeviriyor |
| 3 | **2D/3D Tam Hat + Rapor Birleşimi** | Hem plan-profil hem audit görünümünde 2D (`InteractiveProfileChart`) ve 3D (`Pipeline3DViewer`) tüm hattı ve bölümleri birlikte gösterir | `scene.py:974` — 0 bölüm varken tam `master_alignment` görünüyor; **ilk 1 test raporu/bölüm geldiğinde `master_alignment` tamamen kayboluyor**, sadece o 1 bölüm çiziliyor |
| 4 | **Çok Sayfalı Hidrostatik Test PDF'i** | `parse_pdf_to_section_sheets()` her sayfayı ayrı `ParsedSheet` / `ExistingSectionInput` olarak ayırır | `plan_profile.py:3307-3327` `hydrotest_section_profile` modunda tüm PDF'leri direkt raster OCR'a zorluyor; vektör metinli çok bölümlü PDF'ler (örn. A0 tek sayfa çoklu bölüm veya çok sayfalı vektör PDF) sağlıklı ayrıştırılamıyor |
| 5 | **Bölüm KP Korunumu** | `evaluate_existing_sections()` pafta KP'lerine dokunmaz, yeniden bölmez | Bazı yollarda `_auto_split_spans` (12 km) devreye girerek bölüm KP'lerini bölebiliyor veya yeniden numaralandırabiliyor |
| 6 | **DWG / DXF `Eğik Mesafe (EM)` Önceliği ve Mod Farkındalığı** | `dwg_dxf_parser.py` BOTAŞ bant ayrıştırıcısı + `dwg2dxf minimal=True` fallback; EM öncelikli | `plan_profile.py:3230` DWG'de `profile_mode`'u yok sayıyor; DXF KP bandında `EĞİK MESAFE` vs `YATAY MESAFE` öncelik skoru yok; `KGZ-0002.dwg` (`code 331`) çöküyor |
| 7 | **Taranmış Test Profili OCR Kalitesi** | 2x ROI eksik callout kurtarma, kapalı devre WT doğrulaması (`\|ΣL - ΔEM\| <= 0.5 m`), `ocrmac`/`rapidocr`/`tesseract` 3 katmanlı fallback, morfolojik eğri sayısallaştırma | Temel `scanned_profile_ocr.py` var ancak çok sayfalı vektör+taranmış hibrit ayrımı, 2x ROI kurtarma ve WT kapalı devre doğrulaması senkronize edilmeli |
| 8 | **Jeolojik Etüt & Bant Sinyalleri** | Plan-profil bant etiketleri ayrıştırılıyor | `plan_profile.py`'de jeolojik etüt / kazı sınıfı / özdirenç yalnızca eleme listesinde; sınıflandırma sinyali olarak kullanılmıyor |

---

## 5. Tech Stack, Commands & Project Structure

- **Tech Stack:**
  - Backend: Python 3.11+, FastAPI, SQLAlchemy, PyMuPDF (`fitz`), `ezdxf`, LibreDWG (`dwg2dxf`), `ocrmac`/`rapidocr_onnxruntime`/`pytesseract`
  - Frontend: React 18+, TypeScript, Vite, Three.js (`sceneModel.ts`), TanStack Query
- **Commands:**
  - Backend tests: `pytest tests/` (veya `python -m unittest discover -s tests -p "test_*.py"`)
  - Frontend typecheck & build: `cd webapp/frontend && npm run build`
  - Lint: `ruff check hidrostatik_test webapp/backend`
- **Project Structure (Etkilenecek Ana Dosyalar):**
  - `webapp/backend/app/services/plan_profile.py` — Pafta sınıflandırma, DWG/PDF ayrıştırma, `detailed_plan_profile` vs `hydrotest_section_profile` ayrımı
  - `hidrostatik_test/services/scanned_profile_ocr.py` & `vector_profile_parser.py` — Çok sayfalı hidrostatik PDF/görsel ve EM KP önceliği
  - `webapp/backend/app/services/scene.py` — Hibrit 2D/3D sahne (tam `master_alignment` iskeleti + üstüne işlenen test bölümleri ve kapsam kontrolü)
  - `webapp/backend/app/services/dossier.py` — Rapor yüklendikçe KP/kot doğrulama ve mevcut `master_alignment` üzerine otomatik bölüm eşleme/uyarı
  - `webapp/frontend/src/lib/kp.ts` — Çoklu dosya birleştirme (`mergePlanProfileScans`) ve batch mod kararı
  - `webapp/frontend/src/features/ocr/components/PlanProfilePanel.tsx` & `webapp/frontend/src/features/projects/PlanProfileScanModal.tsx` — Mod 1'de sahte taslak bölüm tablosunun/butonunun gizlenmesi, Mod 2'de bölüm listesinin korunması
  - `webapp/frontend/src/components/three/sceneModel.ts` (ve ilgili 2D/3D bileşenleri) — Tam güzergâh arka planı + tamamlanan/devam eden test bölümlerinin görselleştirilmesi

---

## 6. Code Style & Testing Strategy

- **Code Style:** Mevcut `hidrostatik_test` ve `webapp/backend` Python tip anotasyonlarına (`from __future__ import annotations`, `dict[str, Any]`, `ruff` uyumu) ve `webapp/frontend` strict TypeScript standartlarına uyulur.
- **Testing Strategy:**
  - **Birim Testleri (`tests/test_plan_profile_classification.py`):**
    - Jeolojik etüt / SOME kurplu çoklu Detaylı Plan-Profil paftaları → `auto` ve `detailed_plan_profile` modlarında `0` otomatik test bölümü, tek `master_alignment` (doğru `min_kp..max_kp` EM aralığı).
    - Sahte `"BÖLÜM 50"` içeren 1 PDF + 14 normal Plan-Profil batch'i → `auto` modda `detailed_plan_profile` kalmalı.
    - Çok sayfalı Hidrostatik Test Profili PDF'i ve çoklu ayrı dosya → `hydrotest_section_profile` ve `auto` modlarında her bölüm kendi gerçek KP'siyle korunmalı (`_auto_split_spans` çalışmamalı).
    - DWG/DXF'te `EĞİK MESAFE` vs `YATAY MESAFE` önceliği testi.
  - **Entegrasyon / Sahne Testleri (`tests/test_scene_master_alignment_overlay.py`):**
    - Sadece `master_alignment` varken 2D/3D tam hat döner.
    - 1. ve 2. test raporları yüklendiğinde tam hat kaybolmaz; gelen bölümler doğru KP aralığına işlenir, kalan kısımlar "test edilmedi" olarak görünür, tüm bölümler bitince başlangıç–bitiş KP kapsam kontrolü `OK` döner.
    - Hidrostatik Test Profili ile oluşturulmuş bölüme uyumsuz KP'li rapor geldiğinde kullanıcıya `alignment_kp_mismatch` uyarısı/hatası üretilir.
  - **Frontend Build & Typecheck:** `npm run build` sıfır hata.

---

## 7. Boundaries

- **Always:**
  - NGTL 5007 basınç/hacim hesap formüllerine dokunma; tüm değişikliklerden sonra `pytest` ve `npm run build` çalıştır.
  - Manuel seçilen `profile_mode` değerine %100 sadık kal.
  - Eğik Mesafe (EM) KP değerini Yatay Mesafe (YM) KP'ye göre önceliklendir.
- **Ask First:**
  - Veritabanı şemasında (`HydroSession`, `Project`) yeni kolon eklenmesi gerekirse (mevcut `project.defaults["master_alignment"]` ve `inputs["alignment_check"]` yeterli görünüyor).
  - Mevcut kayıtlı projelerin geri dönük migrasyonu gerekecekse.
- **Never:**
  - `Hydrostatik Test Section` projesindeki dosyaları değiştirme (sadece referans olarak oku).
  - Hidrostatik Test Profili modunda okunan bölüm KP sınırlarını otomatik bölme/yuvarlama ile değiştirme.
  - Mevcut geçen testleri silme veya susturma.

---

## 8. Success Criteria (Kabul Kriterleri)

1. Birden fazla Detaylı Plan-Profil paftası (DWG/PDF) hem **Otomatik** hem **Detaylı Plan-Profil** modunda okutulduğunda, sistem **0 adet otomatik test bölümü** ve **1 adet birleşik tam boru hattı (`master_alignment`)** oluşturur; UI "N Bölüm Oluştur" yerine "Ana Güzergâhı (1 Tam Hat) Kaydet" akışını sunar.
2. Projede tam güzergâh kayıtlıyken 1 veya daha fazla test raporu yüklendiğinde, 2D ve 3D görünümde **tüm hat görünmeye devam eder**; gelen test bölümleri kendi bölüm numarası ve KP aralığıyla bu hattın üzerine işlenir ve hattın başlangıç–bitiş KP'leri ile kapsam/uyum kontrolü yapılır.
3. Hidrostatik Test Profili modunda (veya otomatik algılandığında) ister tek çok-sayfalı PDF, ister çok-bölümlü vektör PDF/DWG, ister her bölüm ayrı dosya olsun, her bölüm kendi **orijinal EM KP sınırlarıyla (hiç oynanmadan)** liste + 2D + 3D olarak oluşturulur.
4. Hidrostatik Test Profili bölümlerine sonradan test raporu yüklendiğinde KP veya kot uyumsuzluğu varsa kullanıcıya açık uyarı/bildirim gösterilir.
5. Jeolojik Etüt / Kazı Sınıfı / Özdirenç / SOME içeren Detaylı Plan-Profil paftaları ile `Hs/He/Hmax/Hmin` / `HİDROSTATİK TEST PROFİLİ` / `Section N` içeren Hidrostatik Test Profili paftaları `Otomatik` modda yüksek doğrulukla ayrışır; manuel seçim her zaman çalışır.

---

## 9. Onaylanan Kararlar (Kullanıcı Onayı)

1. **Detaylı Plan-Profil başlangıç durumu:** Veritabanında başlangıçta **0 test bölümü** bulunur; 2D/3D'de 1 tam Ana Güzergâh (`master_alignment`) iskeleti eksiksiz görünür. Test raporları geldikçe veya kullanıcı manuel ekledikçe bölümler oluşur.
2. **2D/3D Hibrit Görünüm:** Raporlar geldikçe tüm boru hattı arka planda görünmeye devam eder; gelen bölümler kendi KP aralığında renkli/aktif, kalan kısımlar **"Test Bekliyor"** olarak gösterilir ve hattın başlangıç–bitiş KP sınırlarıyla kontrol edilir.
3. **Altın Doğrulama Seti:** Workspace dosyaları (`Kağızman DGBH Hidrostatik Test Profili-Model A0.pdf`, `Didim DGBH H.Test-revize.pdf`, `00_04..20_24.DWG`) + `Hydrostatik Test Section/test_sheets/` içindeki diğer gerçek projeler (`scan_gizem.yildizhan_2026-12-03-10-17-42.pdf`, `0-4000.pdf`, `BTE-SLF`, `BTE-TMK-KGZ`, `BTE-HOPA`, `BTE-LVYS`, `BTE-ESME` vb.) ile doğrulama yapılacaktır.
