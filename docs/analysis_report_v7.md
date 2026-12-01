# HYDRO — v2.7.0 Durum ve Kapanış Raporu (v7)

> **Tarih:** 1 Aralık 2026
> **Baseline:** `main` @ `3fb4dd9` (`hidrostatik-test-v2.7.0`)
> **Kapsam:** Web backend (FastAPI), web frontend (React/Vite), OCR/rapor hattı, plan-profil pafta çıkarımı, masaüstü test/CI, erişilebilirlik, güvenlik ve operasyon.
> **Yöntem:** Kalite kapılarının HEAD'de yeniden çalıştırılması, kaynak kod okuma, gerçek tarayıcı smoke + 4 viewport matrisi, `axe-core` E2E taraması, release gate ve doküman metrik kontrolü.
> **Kanıt standardı:** Her sonuç komut çıktısı, `dosya:satır` veya commit ile desteklenir. Doğrulanamayanlar açıkça "doğrulanmadı" olarak işaretlenir.
> **Önceki rapor:** [`analysis_report_v6.md`](analysis_report_v6.md) v2.6.0 (`a8477e3`) durum/kapanış kaydıdır; v2.7.0 bazında tarihsel kalır.
> **Derin analiz:** [`deep_analysis_v6.md`](deep_analysis_v6.md) mimari/UX/OCR/DB bulgularını içerir; bu rapor uygulama ve kapanış durumunu ölçer.
> **Pafta denetimi:** [`plan_profile_drive_audit.md`](plan_profile_drive_audit.md) 74 paftalık saha arşivinin hata ve kök neden dökümüdür.
> **Aktif plan:** [`improvement_recommendations_v2.md`](improvement_recommendations_v2.md).

---

## 1. Yönetici Özeti

v2.7.0, v2.6.0'ın güvenlik/erişilebilirlik/test kapanışının üzerine **taranmış PDF form OCR doğruluğunu** ve **plan-profil pafta çıkarımını** taşıdı. HEAD `3fb4dd9` üzerinde çalıştırılan kapılar yeşil:

- **324 backend pytest** (1 skipped: Postgres CI-only), **%84** kapsam (15.017 statement / 1.930 miss).
- **96 Vitest / 27 dosya**, lint/typecheck/build/bundle PASS.
- **91 OCR unittest** (1 skipped), **749 masaüstü unittest OK** (1 skipped).
- **99 OpenAPI path / 116 operation**, sözleşme envanteri ve istemci sözleşmesi PASS.
- **4 viewport × 12 rota = 48/48** gerçek tarayıcı smoke PASS; **5/5 axe** taraması serious/critical=0; derin E2E happy-path PASS (toplam **54 PASS**).
- `release_gate.py --quick` **10/10 PASS**, sürüm 7 dosyada `2.7.0`.

Bu dalgada öne çıkanlar:

1. **Yatay taranmış `018`/`021` sayfaları otomatik dikeyleştiriliyor (v2.7.0).** Vision kutu oranı ve başlık skoru ile `-90°`/`-270°` düzeltme; prob serileri ve başlık alanları eksiksiz okunuyor.
2. **Zaman serisi ve pig tabloları X-hizalı sütun yuvalarıyla okunuyor.** `017`–`021` tablolarında boş hücreler korunuyor, `016`/`023`/`KUR-001` pig satırları tek koşuda eşleşiyor.
3. **Plan-profil çıkarımı 74 paftalık gerçek arşivle denetlendi.** 73 OK / 1 hata; kök nedenler ve P0/P1 düzeltme listesi `plan_profile_drive_audit.md` içinde belgelendi.
4. **Regresyon yüzeyi büyüdü.** Backend 308 → **324**, OCR 89 → **91**, masaüstü 747 → **749**; plan-profil için 11, taranmış PDF doğruluğu için 5 yeni backend testi eklendi.

**Kalan riskler** değişmedi: MFA/step-up yok, CSP `style-src 'unsafe-inline'` sürüyor, R23'te paralel/sharded koşu ve 20 ardışık flake ölçümü yok, R26'da zamanlanmış yedek/çok-worker Postgres/restore tatbikatı yok. Buna ek olarak plan-profil hattında XREF'siz DWG, `.dgn` kapsamı ve sahte `BÖLÜM` etiketleri gibi saha kaynaklı P1 açıklar duruyor.

---

## 2. Ölçümler (1 Aralık 2026, `3fb4dd9`)

| Kapı | Komut | Sonuç |
| --- | --- | --- |
| Ruff lint | `python3 -m ruff check .` | **PASS** |
| Ruff format | `python3 -m ruff format --check .` | **PASS** |
| Mypy (domain) | `python3 -m mypy hidrostatik_test/domain/` | **PASS** — 14 dosya |
| Mypy (web) | `python3 -m mypy --ignore-missing-imports webapp/backend/app` | **PASS** — 56 dosya |
| Backend test | `python3 -m coverage run --source=webapp/backend/app -m pytest webapp/backend/tests -q` | **324 passed**, 1 skipped (Postgres CI-only), 72,0 sn |
| Web kapsam | `python3 -m coverage report --fail-under=80` | **%84** — 15.017 statement, 1.930 miss |
| OCR unittest | `python3 -m unittest tests.test_report_ocr` | **91 OK** (skipped=1), 15,9 sn |
| Masaüstü paket | `python3 -m unittest discover -s tests -p "test_*.py"` | **749 OK** (skipped=1), 50,4 sn |
| Hızlı alt küme (R23) | `python3 -m pytest tests -m "domain and not ui" -q` | **485 passed**, 1 skipped, 263 deselected, 23,3 sn |
| OpenAPI | `dump_openapi --check` | **PASS** — 99 path / 116 operation |
| Sözleşme envanteri | `sync_api_inventory.py --check` | **PASS** — `api_contract.md` güncel |
| Frontend lint / typecheck / build | `npm run lint`, `npm run typecheck`, `npm run build` | **PASS** |
| Frontend test | `npm test` | **96 Vitest / 27 dosya** |
| Bundle bütçesi | `npm run check:bundle` | **155,2 kB** ilk JS + **16,3 kB** CSS gzip (≤ 200 kB) |
| İstemci sözleşmesi | `npm run check:api` | **PASS** |
| Üretilen tipler | `npm run check:api-types` | **PASS** |
| Sekme smoke | `verify-tabs.mjs` (1440×900) | **12/12 rota + E2E PASS** |
| Viewport matrisi | `verify-tabs.mjs --matrix` | **48/48 PASS** (375×812, 768×1024, 1024×768, 1440×900) |
| E2E axe | `verify-tabs.mjs --matrix` | **5/5 rota serious/critical=0** (Dashboard, Projeler, Form, OCR, Raporlar) |
| Sürüm kapısı | `scripts/release_gate.py --quick` | **10/10 PASS** (doc-metrics dahil) |
| Sürüm eşitliği | `scripts/release_gate.py --version-only` | **PASS** — 7 dosyada `2.7.0` |
| Doküman metrikleri | `python3 scripts/sync_doc_metrics.py --check` | **PASS** — DURUM.md canlı kaynaklarla eşit |
| Postgres runtime | `test_postgres_runtime.py` | Yerelde **skip**; CI `postgres:16-alpine` işi mevcut |

> Not: Postgres runtime testi yerel ortamda `psycopg`/`HYDRO_TEST_POSTGRES_URL` yokluğu nedeniyle bilinçli olarak atlanıyor; üretim davranışı yalnız CI'da doğrulanır.

> Not: v6 raporundaki 308 pytest / 89 OCR / 747 masaüstü / 483 hızlı alt küme sayıları v2.6.0 anlık görüntüsüdür; bu tablo v2.7.0 HEAD'ini ölçer.

---

## 3. Bu Dalgada Kapananlar (v2.7.0 OCR & Plan-Profil)

### 3.1 Taranmış PDF form OCR doğruluğu

| Değişiklik | Kanıt |
| --- | --- |
| Yatay sayfa algılama ve dikeyleştirme | `hidrostatik_test/services/report_ocr.py:3185` (`_vision_blocks_look_sideways`), `:3209` (`_vision_upright_header_score`), `:3450-3469` |
| X-hizalı tablo yuvaları ve `|` ayraçlı satırlar | `report_ocr.py:3308` (`_vision_blocks_to_text`) |
| Kiril/glif OCR onarımları (`ДР`, `Дт`, `РА`, `1÷8,996`) | `report_ocr.py` + `webapp/backend/app/services/dossier.py`, `form_details.py` |
| `015_1`–`023` boş hücre / `0,00` formül sıfırı korumaları | `dossier.py`, `form_details.py`; `tests/test_report_ocr.py` |
| Regresyon testleri | `webapp/backend/tests/test_scanned_pdf_ocr_accuracy.py` (5 test), `tests/test_report_ocr.py` (+66 satır) |
| Gerçek PDF doğrulaması | `Malatya` 25 sayfa + `ERCİŞ` 15 sayfa (CHANGELOG 2.7.0) |

### 3.2 Plan-profil pafta çıkarımı

| Değişiklik | Kanıt |
| --- | --- |
| 74 paftalık saha arşivi taraması | `docs/plan_profile_drive_audit.md` — 59 `.dwg` + 15 `.pdf`, 9 pafta ailesi |
| Tarama sonucu | **73 OK / 1 HATA** (`BTE-TMK-KGZ-PL-MEC-DWG-0002.dwg`, `Invalid sort handle code 331`) |
| Dalga 1–3 çıkarım iyileştirmeleri | `webapp/backend/app/services/plan_profile.py`; `docs/plan_profile_drive_audit.md` §5 |
| Regresyon testleri | `webapp/backend/tests/test_plan_profile_improvements.py` (11 test) |
| XREF / DGN görünürlüğü | `plan_profile.py` XREF `INSERT` ve `auto_split` yolları; denetim raporu §3.2, §5.6 |

### 3.3 Sürüm ve kalite hijyeni

| Değişiklik | Kanıt |
| --- | --- |
| Ruff/mypy düzeltmeleri | `676db0c` — `report_ocr.py`, `form_details.py`, `plan_profile.py` ve testler |
| Sürüm yükseltmesi | `3fb4dd9` — `hidrostatik_test/app_metadata.py`, `webapp/frontend/package.json` vb. 7 artefakt |
| Sürüm notları | `WHATS_NEW.md`, `CHANGELOG.md` — v2.7.0 girişi |

---

## 4. Plan-Profil Denetiminin Kalan P0/P1 Listesi

`plan_profile_drive_audit.md` §5, saha arşivinde tespit edilen açıkları altı başlıkta topluyor:

1. **DXF `331` / `{BLKREFS` kurtarma** — `KGZ-0002.dwg` çökmesi (`1/74`). `_sanitize_dxf_zero_handles` akışına `BLOCK_RECORD` / `SORTENTSTABLE` temizliği veya ham DXF yedek okuyucusu gerekiyor.
2. **`ARA MESAFE` bandını zemin kotu sanma** — `KGZ-0006.dwg`, `8000+12000.dwg`. Aday Y bantlarından `ARA MESAFE` / `TOPLAM MESAFE` / `YATAY MESAFE` dışlanmalı; `x` toleransı `<= 5.0` → `<= 12.0` genişletilmeli.
3. **Eğik/kademeli ve çift satırlı KP şeridi seçimi** — `0+4000.dwg`, `24_28.DWG`, `16000+16163`, `1602_07.DWG`. Düzgün artan `+000` ana şeridi, eğik `+648.7` şeridine tercih edilmeli; eğimli paftalarda çoklu Y bandı birleştirilmeli.
4. **`X65M` malzeme sınıfı ve proje adı/kodlama** — `BTE-ALİ`, `KGZ-0001`, `SLF-01`. `_GRADE_RE`'ye opsiyonel `M` soneki, birimsiz `ET KALINLIĞI` okuma, `MEVCUT ... DGBH` / `BORU HATTI İŞARETLERİ` başlık filtresi ve Windows-1254 (`Ý` → `İ`) normalizasyonu.
5. **Kağızman PDF'lerinde sahte `BÖLÜM 50/16/13`** — `0003/0008/0011/0014.pdf`. `fitz` metninde doğrulanmayan `single_lbl` kabul edilmemeli; komşu pafta KP taşmaları (`> 4200 m`) kırpılmalı.
6. **XREF eksikliği uyarısı ve DGN kapsamı** — `KGZ-0010.dwg` ve 16 `.dgn` dosyası. `st == 0` durumunda açık "harici XREF eksik; PDF paftasını yükleyin" uyarısı verilmeli; `.dgn` için dönüştürme veya kullanıcı yönlendirmesi eklenmeli.

Bunlar ürün regresyonu değil, saha verisi çeşitliliğinden kaynaklanan çıkarım boşluklarıdır; v2.7.0'ın 73/74 OK sonucu bu listenin kapanmadığını gösterir.

---

## 5. R19–R26 Durumu

| ID | Konu | Durum | Kalan iş |
| --- | --- | --- | --- |
| R19 | OCR worker üretim operasyonları | **Büyük ölçüde tamam** | Compose `ocr` profili, healthcheck, mem/pids limiti, kuyruk/DLQ ve retry uçları var. Kuyruk yaşı eşik alarmı ve sayfa başına maliyet ölçümü yok |
| R20 | OIDC/RBAC üretim operasyonları | **Kısmi** | Rol eşlemesi, oturum iptali, idle timeout, onay sayfalama ve audit var. MFA/step-up ve onay bildirimi yok |
| R21 | CI viewport matrisi + derin E2E + required check | **Büyük ölçüde tamam** | 4 viewport × 12 rota + E2E + axe PASS. GitHub required-check ayarı ve 20 koşuluk flake ölçümü repodan doğrulanamıyor |
| R22 | Kontrast + E2E axe + odak tuzağı | **Tamam** | 5 kritik rotada gerçek tarayıcı axe serious/critical=0; odak tuzağı ve reduced-motion testleri mevcut |
| R23 | Test süresi/izolasyon/flake | **Kısmi** | `ui`/`domain`/`web` marker ayrımı ve hızlı alt küme tamam (485 passed / 23,3 sn). `-n auto`/sharding ve 20 ardışık flake ölçümü yok |
| R24 | Doküman tek kaynak + rapor | **Tamam** | `sync_doc_metrics.py` sürüm/şema/OpenAPI bloğunu üretiyor; DURUM/README/implementation_status test-bundle sayıları senkron; bu rapor eklendi |
| R25 | Tedarik zinciri + admin token | **Kısmi** | `pip-audit`, `gitleaks`, `npm audit` CI'da; admin token `HttpOnly` oturuma taşındı. CSP `style-src 'unsafe-inline'` sürüyor |
| R26 | Postgres/ölçek + yedek otomasyonu | **Kısmi** | `backup_drill.py` saklama ve Postgres doğrulama destekliyor. Zamanlanmış yedek, iki worker'lı Postgres smoke ve RPO/RTO tatbikat kaydı yok |

**Tamam:** R22, R24. **Büyük ölçüde tamam:** R19, R21. **Kısmi:** R20, R23, R25, R26.

> R19–R26 durumu v2.7.0'da değişmedi; bu dalga OCR/plan-profil doğruluğuna odaklandı. v2.6.0 kapanış kanıtları için [`analysis_report_v6.md`](analysis_report_v6.md) §3 kullanılmalıdır.

---

## 6. v6 Derin Analiz Bulgularının Durumu

`deep_analysis_v6.md` uygulama kaynağı değiştirmeden yeni borçları listeliyor. v2.7.0 sonrası güncel durum:

| Bulgu | Seviye | Durum |
| --- | --- | --- |
| Bileşen testinde `color-contrast` / `region` kapalı | P1 | **Kısmen kapandı** — gerçek tarayıcı E2E axe kontrastı açık; jsdom bileşen testinde kurallar hâlâ kapalı (`webapp/frontend/src/test/a11y.test.tsx:49-50`) |
| Mikro tipografi (`text-[10px]`/`text-[11px]`) | P1 | **Kısmen kapandı** — 11 px altı kullanım **261**, 11 px kullanım **338**, 12 px **36**. v2.6.0'da 9,5–10,5 px aralığı 11–12 px'e çekildi; alt sınır/token çalışması sürüyor |
| Ham hex renk ve satır içi stil | P1 | **Açık** — `src` altında **129** ham hex, **40** `style={{...}}` kullanımı |
| Web fontları yüklenmiyor | P2 | **Açık** — `@fontsource` veya bilinçli sistem fontu kararı |
| Global 44 px dokunma hedefi tablo yoğunluğunu bozuyor | P2 | **Açık** — kapsam birincil kontrollere daraltılmalı |
| Büyük sayfa/panel monolitleri | P2 | **Açık** — `OcrPage`, `ProjectsPage`, `DatabaseAdminPanel` bölünmeli |

Bu maddeler ürün regresyonu değil, ayrı UX borcu olarak izlenmeli; R22'nin kapanışı yalnız serious/critical erişilebilirlik ihlallerini kapsar.

---

## 7. Kalan Üretim Riskleri (öncelik sırası)

1. **MFA/step-up yok (R20).** Yönetici ve `db_restore` gibi yüksek etkili işlemler yalnız rol + iki kişi onayına dayanıyor; `acr`/`amr` claim kontrolü eklenmeli.
2. **CSP `style-src 'unsafe-inline'` (R25).** Admin oturumu sertleşti, ancak CSP nonce/hash geçişi yapılmadı.
3. **R23 paralel/sharded koşu ve flake kanıtı.** Marker ayrımı ve 485 testlik hızlı alt küme var; `-n auto`/sharding ve 20 ardışık koşu ölçülmedi.
4. **R26 ölçek ve restore tatbikatı.** Zamanlanmış yedek, iki web worker + bir OCR worker'lı Postgres smoke ve RPO/RTO kaydı yok.
5. **R19 kuyruk SLO alarmı.** Kuyruk yaşı/DLQ görünür, eşik aşımında alarm yok.
6. **R21 required-check doğrulaması.** Dal koruması/required-check GitHub ayarı repodan doğrulanamıyor.
7. **Plan-profil saha açıkları.** XREF'siz DWG, `.dgn` kapsamı, sahte `BÖLÜM` etiketleri ve eğik KP şeridi seçimi (`plan_profile_drive_audit.md` §5).
8. **v6 UX borcu.** Mikro tipografi, ham hex, font yüklemesi, dokunma hedefi ve monolit sayfalar açık.

---

## 8. Doğrulama Komutları (bu raporda çalıştırıldı)

```bash
# Python kalite kapıları
python3 -m ruff check .
python3 -m ruff format --check .
python3 -m mypy hidrostatik_test/domain/
python3 -m mypy --ignore-missing-imports webapp/backend/app

# Web backend + kapsam
python3 -m coverage run --source=webapp/backend/app -m pytest webapp/backend/tests -q
python3 -m coverage report --fail-under=80

# OCR ve masaüstü
python3 -m unittest tests.test_report_ocr
python3 -m unittest discover -s tests -p "test_*.py"

# Hızlı alt küme (R23)
python3 -m pytest tests -m "domain and not ui" -q
python3 -m pytest webapp/backend/tests -m "web and not slow" -q

# Sözleşme, sürüm ve doküman
python3 scripts/release_gate.py --quick
python3 scripts/sync_doc_metrics.py --check

# Frontend
cd webapp/frontend
npm run lint && npm run typecheck && npm test && npm run build && npm run check:bundle

# Gerçek tarayıcı matrisi + E2E + axe
HYDRO_APP_URL=http://127.0.0.1:8099 node scripts/verify-tabs.mjs --matrix
```

---

## 9. Doküman Senkronu

Bu raporla birlikte güncel ölçümler `DURUM.md`, `README.md`, `webapp/docs/implementation_status.md` ve `docs/improvement_recommendations_v2.md` içinde v2.7.0'a hizalanmalıdır. Sürüm/şema/OpenAPI bloğu `sync_doc_metrics.py` tarafından üretilmeye devam eder; test-bundle sayıları elle senkronlanır ve `release_gate.py --quick` içindeki `doc-metrics` kapısıyla doğrulanır.
