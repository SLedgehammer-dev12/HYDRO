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

**Kalan riskler:** MFA/step-up yok, CSP `style-src 'unsafe-inline'` sürüyor, R23'te paralel/sharded koşu ve 20 ardışık flake ölçümü yok, R26'da zamanlanmış yedek/çok-worker Postgres/restore tatbikatı, paylaşımlı rate-limit doğrulaması ve rollback tatbikatı yok. Ağır CAD/büyük pafta taramaları için `POST /plan-profile/scan` sınırlı asenkron kuyruk + `GET /plan-profile/scan-jobs/{job_id}` yoluna taşındı (çok-worker süreçler arası paylaşımlı kuyruk R26 kapsamındadır); plan-profil hattında ise `.dgn` yönlendirmesi ve komşu pafta KP taşması kırpımı eklendikten sonra 74 paftalık arşivde düzeltme sonrası yeniden ölçüm açık duruyor.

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
| 74 paftalık saha arşivi taraması (düzeltme öncesi baz) | `docs/plan_profile_drive_audit.md` — 59 `.dwg` + 15 `.pdf`, 9 pafta ailesi (**73 OK / 1 HATA** anlık görüntüsü) |
| `SORTENTSTABLE` / `{BLKREFS` kurtarma ve XREF uyarısı (`28635de`) | `webapp/backend/app/services/plan_profile.py:1899-1921`, `:2500`; `test_plan_profile_improvements.py:180` |
| `ARA MESAFE` dışlama, yuvarlak KP seçimi ve kademeli çoklu-Y KP birleştirme (`28635de`) | `plan_profile.py`; `test_plan_profile_improvements.py:212`, `:244` |
| `X65M`, Windows-1254 mojibake, `MEVCUT` proje filtresi, birimsiz ET kalınlığı (`28635de`) | `plan_profile.py`; `test_plan_profile_improvements.py:271`, `:296` |
| `fitz` metninde doğrulanmayan sahte `BÖLÜM` etiketi koruması (`28635de`) | `plan_profile.py:2754-2770` |
| Sessiz `80.0 bar` tasarım basıncı (DP) varsayılanının kaldırılması + tarama uyarısı | `plan_profile.py` (`_warn_missing_design_pressure`, `create_sections_from_drafts` -> `None`); `test_plan_profile_improvements.py` |
| `.dgn` açık dönüştürme yönlendirmesi ve komşu pafta KP taşması (`> 4200 m`) kırpımı | `plan_profile.py` (`_trim_neighbor_sheet_kp_overflow`, `scan_plan_profile_upload`); `test_plan_profile_improvements.py` |
| Sınırlı asenkron CAD/büyük pafta tarama kuyruğu (`202` + polling) | `plan_profile_queue.py` (`PlanProfileScanQueue`), `projects.py` (`async_mode` / `Prefer: respond-async`, `GET /plan-profile/scan-jobs/{job_id}`), `webapp/frontend/src/lib/api.ts`; `test_plan_profile_improvements.py` |
| Regresyon testleri | `webapp/backend/tests/test_plan_profile_improvements.py` (15 test) |

### 3.3 Sürüm ve kalite hijyeni

| Değişiklik | Kanıt |
| --- | --- |
| Ruff/mypy düzeltmeleri | `676db0c` — `report_ocr.py`, `form_details.py`, `plan_profile.py` ve testler |
| Sürüm yükseltmesi | `3fb4dd9` — `hidrostatik_test/app_metadata.py`, `webapp/frontend/package.json` vb. 7 artefakt |
| Sürüm notları | `WHATS_NEW.md`, `CHANGELOG.md` — v2.7.0 girişi |

---

## 4. Plan-Profil Denetiminin Durumu ve Kalan Açıklar

[`plan_profile_drive_audit.md`](plan_profile_drive_audit.md) §5'teki **73 OK / 1 HATA** tarama sonucu commit `28635de` öncesi saha arşivi anlık görüntüsüdür. Söz konusu listedeki maddeler `28635de` (`SORTENTSTABLE`/`{BLKREFS` kurtarma, `ARA MESAFE` dışlama, kademeli çoklu-Y KP birleştirme, `X65M`/mojibake/`MEVCUT` filtresi/birimsiz ET kalınlığı, `fitz`-doğrulamasız sahte `BÖLÜM` koruması ve eksik XREF uyarısı) ve bu çalışma turunda yapılan eklemelerle (sessiz `80.0 bar` DP varsayılanının kaldırılması, `.dgn` yüklemelerinde `415 unsupported_format` + PDF/DWG/DXF dışa aktarım yönlendirmesi ve komşu pafta PDF KP taşması kırpımı) birim testlerle kapatılmıştır.

**Plan-profil hattında kalan tek açık madde:**

1. **74 paftalık arşivde HEAD doğrulaması:** `28635de` ve sonrası düzeltmelerin ardından saha arşivi üzerinde tam yeniden koşum henüz yapılmadı (`73/74` sonrası güncel geçme oranı ve `.dgn`/komşu KP davranışları gerçek arşivle doğrulanmalı; yerel MicroStation `.dgn` dönüştürücü entegrasyonu gerekirse ayrı özellik olarak ele alınmalıdır).

---

## 5. R19–R26 Durumu

| ID | Konu | Durum | Kalan iş |
| --- | --- | --- | --- |
| R19 | OCR worker üretim operasyonları | **Büyük ölçüde tamam** | Compose `ocr` profili, healthcheck, mem/pids limiti, kuyruk/DLQ, retry uçları ve yapılandırılabilir SLO eşik alarmları (`oldest_queued_age_s`, `dead_letter_count`, `queued` derinliği -> `slo_status`/`alerts` + `logger.warning`) var. Yalnızca isteğe bağlı sayfa başına maliyet ölçümü yok |
| R20 | OIDC/RBAC üretim operasyonları | **Büyük ölçüde tamam** | Rol eşlemesi, oturum iptali, idle timeout, onay sayfalama, audit ve `db_restore` için opt-in `acr`/`amr` MFA/step-up (`HYDRO_AUTH_REQUIRE_MFA_FOR_HIGH_IMPACT`) var. Yalnız onay bildirimi (webhook/e-posta) yok |
| R21 | CI viewport matrisi + derin E2E + required check | **Büyük ölçüde tamam** | 4 viewport × 12 rota + E2E + axe PASS. GitHub required-check ayarı ve 20 koşuluk flake ölçümü repodan doğrulanamıyor |
| R22 | Kontrast + E2E axe + odak tuzağı | **Tamam** | 5 kritik rotada gerçek tarayıcı axe serious/critical=0; odak tuzağı ve reduced-motion testleri mevcut |
| R23 | Test süresi/izolasyon/flake | **Kısmi** | `ui`/`domain`/`web` marker ayrımı ve hızlı alt küme tamam (485 passed / 23,3 sn). `-n auto`/sharding ve 20 ardışık flake ölçümü yok |
| R24 | Doküman tek kaynak + rapor | **Tamam** | `sync_doc_metrics.py` sürüm/şema/OpenAPI bloğunu üretiyor; DURUM/README/implementation_status test-bundle sayıları senkron; bu rapor eklendi |
| R25 | Tedarik zinciri + admin token | **Kısmi** | `pip-audit`, `gitleaks`, `npm audit` CI'da; admin token `HttpOnly` oturuma taşındı. CSP `style-src 'unsafe-inline'` sürüyor |
| R26 | Postgres/ölçek + yedek otomasyonu | **Kısmi** | `backup_drill.py` saklama ve Postgres doğrulama destekliyor. Zamanlanmış yedek, iki worker'lı Postgres smoke ve RPO/RTO tatbikat kaydı yok |

**Tamam:** R22, R24. **Büyük ölçüde tamam:** R19, R20, R21. **Kısmi:** R23, R25, R26.

> R19–R26 durumu v2.7.0'da değişmedi; bu dalga OCR/plan-profil doğruluğuna odaklandı. v2.6.0 kapanış kanıtları için [`analysis_report_v6.md`](analysis_report_v6.md) §3 kullanılmalıdır.

---

## 6. v6 Derin Analiz Bulgularının Durumu

`deep_analysis_v6.md` uygulama kaynağı değiştirmeden yeni borçları listeliyor. v2.7.0 sonrası güncel durum:

| Bulgu | Seviye | Durum |
| --- | --- | --- |
| Bileşen testinde `color-contrast` / `region` kapalı | P1 | **Kısmen kapandı** — gerçek tarayıcı E2E axe kontrastı açık; jsdom bileşen testinde kurallar hâlâ kapalı (`webapp/frontend/src/test/a11y.test.tsx:49-50`) |
| Mikro tipografi (`text-[10px]`/`text-[11px]`) | P1 | **Kısmen kapandı** — `.tsx` dosyalarında 11 px altı kullanım canlı taramada **277** (önceki raporda 261), 11 px kullanım **338**, 12 px **36**. v2.6.0'da 9,5–10,5 px aralığı 11–12 px'e çekildi; alt sınır/token çalışması sürüyor |
| Ham hex renk ve satır içi stil | P1 | **Açık** — `src` altında **129** ham hex (`.tsx` içinde 111), **40** `style={{...}}` kullanımı |
| Web fontları yüklenmiyor | P2 | **Açık** — `@fontsource` veya bilinçli sistem fontu kararı |
| Global 44 px dokunma hedefi tablo yoğunluğunu bozuyor | P2 | **Açık** — kapsam birincil kontrollere daraltılmalı |
| Büyük sayfa/panel monolitleri (Frontend) | P2 | **Açık** — `OcrPage`, `ProjectsPage`, `DatabaseAdminPanel` bölünmeli |
| Büyük servis monolitleri (Backend) | P1 | **Açık** — 4 ana servis dosyası toplam **17.642 satır**: `dossier.py` (**6.673**), `report_ocr.py` (**5.469**), `plan_profile.py` (**3.062**+), `form_details.py` (**2.438**) |

Bu maddeler ürün regresyonu değil, ayrı UX borcu olarak izlenmeli; R22'nin kapanışı yalnız serious/critical erişilebilirlik ihlallerini kapsar.

---

## 7. Kalan Üretim Riskleri (öncelik sırası)

1. **MFA/step-up (`R20` — `db_restore` için opt-in kapatıldı).** `HYDRO_AUTH_REQUIRE_MFA_FOR_HIGH_IMPACT=true` ile `db_restore` onayı ve çalıştırması `oidc_mfa_amr_values` / `oidc_mfa_acr_values` üzerinden doğrulanıyor; üretim ortamında bayrağın etkinleştirilmesi ve istenirse onay bildirimi (webhook/e-posta) eklenmesi kalıyor.
2. **CSP `style-src 'unsafe-inline'` (R25).** Admin oturumu sertleşti, ancak CSP nonce/hash geçişi yapılmadı.
3. **Çok-worker paylaşımlı CAD tarama kuyruğu (`POST /plan-profile/scan`).** Sınırlı süreç-içi asenkron kuyruk (`async_mode=true` / `Prefer: respond-async` + `GET /plan-profile/scan-jobs/{job_id}`) ve CAD/büyük dosyalar (`>10 MB`) için otomatik frontend polling eklendi; ancak çok-worker üretimde (R26) süreçler arası paylaşımlı kuyruk (Redis/DB) yerine süreç-içi `PlanProfileScanQueue` kullanıldığı için iş durumu tek worker belleğinde tutulur.
4. **R26 ölçek, paylaşımlı rate limit ve restore/rollback tatbikatı.** Zamanlanmış yedek, iki web worker + bir OCR worker'lı Postgres smoke, RPO/RTO + migration rollback doğrulaması ve çok-worker ortamda `enforce_rate_limit` için paylaşımlı depo (Redis/Postgres) kontrolü yok.
5. **R23 paralel/sharded koşu ve flake kanıtı.** Marker ayrımı ve 485 testlik hızlı alt küme var; `-n auto`/sharding ve 20 ardışık koşu ölçülmedi.
6. **R19 kuyruk SLO alarmı (kapandı — opsiyonel maliyet metriği hariç).** `GET /api/ocr/queue` uç noktası `HYDRO_OCR_SLO_MAX_QUEUE_AGE_S` / `_MAX_DEAD_LETTER` / `_MAX_QUEUED_DEPTH` eşiklerine göre `slo_status`, `alerts` ve yapılandırılmış `logger.warning` üretiyor; yalnızca sayfa başına maliyet ölçümü opsiyonel olarak açık.
7. **R21 required-check doğrulaması.** Dal koruması/required-check GitHub ayarı repodan doğrulanamıyor.
8. **Plan-profil kalan saha doğrulaması.** `.dgn` yönlendirmesi ve komşu pafta KP taşması kırpımı eklendikten sonra `28635de`+ düzeltmelerinin 74 paftalık saha arşivinde yeniden koşum doğrulaması (`plan_profile_drive_audit.md`); yerel `.dgn` dönüştürme gerekirse ayrı kapsam olarak planlanmalı.
9. **Mimari ve UX borcu.** Backend 17.642 satırlık 4 servis monoliti (`dossier.py`, `report_ocr.py`, `plan_profile.py`, `form_details.py`) + frontend mikro tipografi/ham hex/font yüklemesi/dokunma hedefi/monolit sayfalar.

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
