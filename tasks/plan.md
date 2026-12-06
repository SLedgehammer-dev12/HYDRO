# Uygulama Planı: Plan-Profil vs Hidrostatik Test Profili (v2.9.5)

Referans Spesifikasyon: `docs/spec/plan_profile_vs_hydrotest_profile.md`

## Dilim 1 — Backend Sınıflandırıcı, Mod Kuralları ve EM Önceliği
- **Dosyalar:** `webapp/backend/app/services/plan_profile.py`
- **Değişiklikler:**
  1. `_score_sheet_kind(parsed, raw_text, file_name)` ve `_classify_sheet_kind(parsed, profile_mode, ...)` çok-sinyalli karar motorunu ekle (`JEOLOJİK ETÜT`, `KAZI SINIFI`, `ÖZGÜL DİRENÇ`, `SOME/KURP`, `ZEMİN KOTU + BORU ÜST KOTU + ARA MESAFE` vs `HİDROSTATİK TEST PROFİLİ`, `Hs/He/Hmax/Hmin`, gerçek çoklu `SECTION/BÖLÜM` + KP, `cad_profile`).
  2. `_extract_single_section_label` içinde düşey tablo başlığı (`HİDROSTATİK TEST BÖLÜM NO`) sahte pozitif korumasını ekle.
  3. `detailed_plan_profile` tespit edildiğinde veya manuel seçildiğinde `draft_sections = []` ve `recommended_commit_mode = "master_alignment_only"` döndür (dosya başına sahte `K-01` üretimini kes).
  4. `hydrotest_section_profile` modunda:
     - `_auto_split_spans` asla çalışmasın (KP sınırlarına müdahale yok).
     - PDF'lerde önce vektör metin + CAD profil/bölüm ayrımı dene; vektör metin `< 40` karakterse veya bölüm çıkmadıysa taranmış çok-sayfalı hidrostatik OCR'a düş (vektör A0 hidrostatik PDF'lerini bozma).
  5. DXF/DWG okuyucuda (`_extract_dxf_plan_profile`) `EĞİK MESAFE (EM)` bandını `YATAY MESAFE (YM)` bandına göre önceliklendir, `profile_mode` bilgisini aktar ve `code 331` sort handle temizliğini ekle.
- **Doğrulama:** Yeni birim testleri + gerçek DWG/PDF örnekleriyle CLI smoke testi.

## Dilim 2 — Frontend Çoklu Dosya Birleştirme (`kp.ts`) ve UI Akışı
- **Dosyalar:** `webapp/frontend/src/lib/kp.ts`, `webapp/frontend/src/features/ocr/components/PlanProfilePanel.tsx`, `webapp/frontend/src/features/projects/PlanProfileScanModal.tsx`
- **Değişiklikler:**
  1. `mergePlanProfileScans(scans, existingSessions, requestedMode?)` içinde manuel mod önceliğini koru; `auto` modda tek dosyalık sahte pozitifin tüm batch'i `create_sections`'a çevirmesini kaldır (çoğunluk/ağırlıklı karar + karışık batch uyarısı).
  2. `detailed_plan_profile` sonucundaysa `drafts = []`, `recommended_commit_mode = "master_alignment_only"`.
  3. `PlanProfilePanel.tsx` ve `PlanProfileScanModal.tsx`: `master_alignment_only` modunda sahte taslak bölüm tablosunu ve `"N Bölümü Oluştur"` buton metnini kaldır; `"Ana Güzergâh (1 Tam Hat) · 0 Test Bölümü"` ve `"Projeyi + Ana Güzergâhı Oluştur"` / `"Ana Güzergâhı Kaydet"` göster.
- **Doğrulama:** `cd webapp/frontend && npm run build`.

## Dilim 3 — 2D/3D Hibrit Sahne (Ana Güzergâh İskeleti + Üstüne İşlenen Test Bölümleri)
- **Dosyalar:** `webapp/backend/app/services/scene.py`, `webapp/frontend/src/components/three/sceneModel.ts` (ve gerekirse 2D profil bileşeni)
- **Değişiklikler:**
  1. `build_project_scene` içinde `master_alignment` varsa ve `>= 1` `HydroSession` kayıtlıysa `master_alignment` iskeletini koru; gelen test bölümlerini kendi KP aralıklarıyla bu tam hattın üzerine işle, boşta kalan aralıkları `status="pending"` ("Test Bekliyor") segmenti olarak ekle ve toplam başlangıç–bitiş KP kapsam doğrulaması (`master_coverage`) döndür.
  2. Frontend 2D/3D sahnenin `pending` ("Test Bekliyor") segmentlerini ve aktif test bölümlerini temiz şekilde çizdiğini doğrula.
- **Doğrulama:** Entegrasyon testi (`tests/test_plan_profile_modes_and_scene.py`) + `npm run build`.

## Dilim 4 — Gerçek Pafta Doğrulaması (`HYDRO` + `Hydrostatik Test Section/test_sheets`) ve Regresyon
- **Doğrulama:**
  - `pytest` (tüm test paketi)
  - `ruff check`
  - `cd webapp/frontend && npm run build`
  - Gerçek pafta doğrulama raporu (Kağızman A0, Didim H.Test, Hizan çok sayfalı taranmış PDF, Batı Karadeniz `00_04..20_24.DWG`, `Hydrostatik Test Section/test_sheets` içindeki diğer PDF/DWG projeleri).
