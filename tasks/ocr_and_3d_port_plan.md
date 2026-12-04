# Uygulama Planı: `Hydrostatik Test Section` OCR & 3D Özel Geçiş Entegrasyonu

> **Kaynak Repo:** `/Users/macbook/Documents/Kodlama/Hydrostatik Test Section` (`v1.5.0`)
> **Hedef Repo:** `/Users/macbook/Documents/Kodlama/HYDRO/HYDRO`

## Faz A: OCR İyileştirmeleri (Task 1–6)

- [x] **Task 1:** Normalize Token-Seviyesi OCR Adaptörü (`hidrostatik_test/services/scanned_profile_ocr.py` + Windows opsiyonel `rapidocr-onnxruntime`)
- [x] **Task 2:** 4-Yönlü (`0° / 90° / 180° / 270°`) Otomatik Sayfa Yönü Düzeltme (`auto_orient_scanned_page`)
- [x] **Task 3:** 2B Karolu & Yön-Duyarlı (`0° / +90° CCW`) Profil Bandı OCR + RANSAC `X → KP` Uzlaşı Filtresi
- [x] **Task 4:** Grafiksel Hidrostatik Test Aktivitesi Profili OCR & Sürekli Eğri Sayısallaştırma (`2×` ROI, `WT` Kapanış)
- [x] **Task 5:** Eğik Mesafe (`EM`) KP Önceliği (`plan_profile.py` & `dossier.py`)
- [x] **Task 6:** `scan_plan_profile_upload` Entegrasyonu, Regresyon Testleri & Gerçek Pafta Doğrulaması (`Hizan`, `BTE-LVYS`)

## Faz B: 3D Özel Geçişler (Task 7–11)

- [x] **Task 7:** Backend Geçiş Sınıfları (9 sınıf), Koruma Kodları (`CCW`/`LCW`/`CS`/`HDD`/`CASING`) & `scene.py` Genişletmesi
- [x] **Task 8:** Frontend Sözleşme (`scene.ts`, `sceneModel.ts`) & `waterCrossingGeometry.ts` + Vitest
- [x] **Task 9:** 3D Su Geçişleri & Boru Koruma Yapıları (DSİ Kanal, Menderesli Dere, HDD Nehir, `CCW`/`LCW`)
- [x] **Task 10:** 3D Yol/Demiryolu (`CS`/`CASING`) & Altyapı Geçişleri (`ENH`, Telekom/Fiber, Yabancı Boru)
- [x] **Task 11:** `SceneEnvironment.tsx` / `PipelineScene.tsx` Entegrasyonu & `release_gate.py` Doğrulaması
