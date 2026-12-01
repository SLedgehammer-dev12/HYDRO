# HYDRO — v2.6.0 Durum ve Kapanış Raporu (v6)

> **Tarih:** 30 Kasım 2026
> **Baseline:** `main` @ `a8477e3` (`hidrostatik-test-v2.6.0`)
> **Kapsam:** Web backend (FastAPI), web frontend (React/Vite), OCR/rapor hattı, masaüstü test/CI, erişilebilirlik, güvenlik ve operasyon.
> **Yöntem:** Kalite kapılarının HEAD'de yeniden çalıştırılması, kaynak kod okuma, gerçek tarayıcı smoke + 4 viewport matrisi, `axe-core` E2E taraması, release gate ve doküman metrik kontrolü.
> **Kanıt standardı:** Her sonuç komut çıktısı, `dosya:satır` veya commit ile desteklenir. Doğrulanamayanlar açıkça "doğrulanmadı" olarak işaretlenir.
> **Önceki rapor:** [`analysis_report_v5.md`](analysis_report_v5.md) v2.1.1 (`d99ff9d`) tarihsel kaydıdır.
> **Sonraki rapor:** [`analysis_report_v7.md`](analysis_report_v7.md) v2.7.0 (`3fb4dd9`) güncel durum/kapanış raporudur; bu dosya v2.6.0 anlık görüntüsü olarak korunur.
> **Derin analiz:** [`deep_analysis_v6.md`](deep_analysis_v6.md) mimari/UX/OCR/DB bulgularını içerir; bu rapor uygulama ve kapanış durumunu ölçer.
> **Aktif plan:** [`improvement_recommendations_v2.md`](improvement_recommendations_v2.md).

---

## 1. Yönetici Özeti

v2.6.0, v2 planındaki **R22'yi kapatmış**, **R23'te marker ayrımını** ve **R25'te admin oturumunu** uygulamış durumda. HEAD `a8477e3` üzerinde çalıştırılan kapılar yeşil:

- **308 backend pytest** (1 skipped: Postgres CI-only), **%84** kapsam.
- **96 Vitest / 27 dosya**, lint/typecheck/build/bundle PASS.
- **89 OCR unittest** (1 skipped), **747 masaüstü unittest OK** (1 skipped).
- **99 OpenAPI path / 116 operation**, sözleşme envanteri ve istemci sözleşmesi PASS.
- **4 viewport × 12 rota** gerçek tarayıcı smoke PASS; derin E2E örnek proje → 020 formu doldur/kaydet → rapor önizleme → TXT dışa aktarma → proje silme akışını doğruluyor.
- **5 kritik rotada gerçek tarayıcı axe taraması**: serious/critical ihlal **0**.
- `release_gate.py --quick` **10/10 PASS**, sürüm 7 dosyada `2.6.0`.

Bu dalgada kapanan başlıca boşluklar:

1. **Admin token artık JS'ten okunamıyor (R25).** `sessionStorage` kaldırıldı; 30 dakikalık, HMAC imzalı, `HttpOnly`, `SameSite=Strict` çerez kullanılıyor.
2. **E2E axe taraması var (R22).** Dashboard, Projeler, Form, OCR ve Raporlar rotaları `color-contrast` + `region` dahil taranıyor.
3. **Test yüzeyi ayrıldı (R23).** `domain`, `ui`, `web` marker'ları otomatik atanıyor; hızlı alt küme 21 sn'de tamamlanıyor.

**Kalan riskler** üretim işletimi ve UX borcu etrafında: MFA/step-up yok, CSP `style-src 'unsafe-inline'` sürüyor, R23'te paralel/sharded koşu ve 20 ardışık flake ölçümü yok, R26'da zamanlanmış yedek/çok-worker Postgres/restore tatbikatı yok, v6 derin analizindeki mikro tipografi/ham hex/font/touch-target borçları açık.

---

## 2. Ölçümler (30 Kasım 2026, `a8477e3`)

| Kapı | Komut | Sonuç |
| --- | --- | --- |
| Ruff lint | `python3 -m ruff check .` | **PASS** |
| Ruff format | `python3 -m ruff format --check .` | **PASS** |
| Mypy (domain) | `python3 -m mypy hidrostatik_test/domain/` | **PASS** — 14 dosya |
| Mypy (web) | `python3 -m mypy --ignore-missing-imports webapp/backend/app` | **PASS** — 56 dosya |
| Backend test | `python3 -m coverage run --source=webapp/backend/app -m pytest webapp/backend/tests -q` | **308 passed**, 1 skipped (Postgres CI-only), 46,1 sn |
| Web kapsam | `python3 -m coverage report --fail-under=80` | **%84** — 14.610 statement, 1.880 miss |
| OCR unittest | `python3 -m unittest tests.test_report_ocr` | **89 OK** (skipped=1) |
| Masaüstü paket | `python3 -m unittest discover -s tests -p "test_*.py"` | **747 OK** (skipped=1), 42,2 sn |
| Hızlı alt küme (R23) | `python3 -m pytest tests -m "domain and not ui" -q` | **483 passed**, 1 skipped, 263 deselected, 21,3 sn |
| OpenAPI | `dump_openapi --check` | **PASS** — 99 path / 116 operation |
| Sözleşme envanteri | `sync_api_inventory.py --check` | **PASS** — `api_contract.md` güncel |
| Frontend lint / typecheck / build | `npm run lint`, `npm run typecheck`, `npm run build` | **PASS** |
| Frontend test | `npm test` | **96 Vitest / 27 dosya** |
| Bundle bütçesi | `npm run check:bundle` | **155,2 kB** ilk JS + **16,3 kB** CSS gzip (≤ 200 kB) |
| İstemci sözleşmesi | `npm run check:api` | **PASS** |
| Üretilen tipler | `npm run check:api-types` | **PASS** |
| Sekme smoke | `verify-tabs.mjs` (1440×900) | **12/12 rota + E2E PASS** |
| Viewport matrisi | `verify-tabs.mjs --matrix` | **48/48 PASS** (375×812, 768×1024, 1024×768, 1440×900) + E2E |
| E2E axe | `verify-tabs.mjs --matrix` | **5/5 rota serious/critical=0** (Dashboard, Projeler, Form, OCR, Raporlar) |
| Sürüm kapısı | `scripts/release_gate.py --quick` | **10/10 PASS** (doc-metrics dahil) |
| Sürüm eşitliği | `scripts/release_gate.py --version-only` | **PASS** — 7 dosyada `2.6.0` |
| Doküman metrikleri | `python3 scripts/sync_doc_metrics.py --check` | **PASS** — DURUM.md canlı kaynaklarla eşit |
| Postgres runtime | `test_postgres_runtime.py` | Yerelde **skip**; CI `postgres:16-alpine` işi mevcut |

> Not: Postgres runtime testi yerel ortamda `psycopg`/`HYDRO_TEST_POSTGRES_URL` yokluğu nedeniyle bilinçli olarak atlanıyor; üretim davranışı yalnız CI'da doğrulanır.

---

## 3. Bu Dalgada Kapananlar (R22 / R23 / R25)

### R25 — Admin token sertleştirmesi

| Değişiklik | Kanıt |
| --- | --- |
| İmzalı, 30 dakikalık `HttpOnly` oturum çerezi | `webapp/backend/app/core/auth.py:235-299` (`ADMIN_SESSION_COOKIE_NAME`, `issue_admin_session_cookie`, `has_valid_admin_session`, `clear_admin_session_cookie`) |
| Oturum açma / durum / çıkış uçları | `webapp/backend/app/api/system.py:152-198` (`GET/POST/DELETE /api/system/admin/session`) |
| Eski başlık korunuyor | `webapp/backend/app/api/system.py:109-121` — önce `X-Hydro-Admin-Token`, yoksa çerez |
| Token rotasyonu eski çerezleri geçersiz kılıyor | Çerez HMAC anahtarı `local_admin_token`dan türetiliyor; `webapp/backend/tests/test_admin_session.py` |
| Frontend `sessionStorage` deposu kaldırıldı | `webapp/frontend/src/lib/api.ts:356-371`, `DatabaseAdminPanel.tsx:69-160` |
| Regresyon testleri | `webapp/backend/tests/test_admin_session.py` — roundtrip, yanlış token, logout, rotasyon (3 test) |

Çerez özellikleri: `HttpOnly`, `SameSite=Strict`, `path=/`, loopback dışında `Secure`, 1800 sn TTL. POST ucu aynı-köken kontrolü ve 10/60 sn rate limit ile korunuyor.

### R22 — E2E erişilebilirlik taraması

| Değişiklik | Kanıt |
| --- | --- |
| `axe-core` gerçek Chrome CDP oturumuna enjekte ediliyor | `webapp/frontend/scripts/verify-tabs.mjs:30-39, 246-248` |
| 5 kritik rota taranıyor | `verify-tabs.mjs:30` — `dashboard`, `projects`, `forms/test_data`, `ocr`, `reports` |
| Kontrast ve bölge kuralları açık | `verify-tabs.mjs:306-330` — `color-contrast` + `region` |
| Sonuç | **5/5 rota serious/critical=0** (matris çıktısı) |

Odak tuzağı, `Esc` ile tetikleyiciye dönüş ve `prefers-reduced-motion` mevcut bileşen testleriyle korunuyor; E2E taraması bunları tam sayfa düzeyinde tamamlıyor.

### R23 — Test yüzeyi marker ayrımı

| Değişiklik | Kanıt |
| --- | --- |
| `domain` / `ui` / `web` marker'ları | `pyproject.toml:76-84` |
| Otomatik sınıflandırma | `conftest.py:33-46` — `tests/` → `domain`, gerçek `tk.Tk()` → ayrıca `ui`, `webapp/backend/tests/` → `web` |
| Hızlı alt küme | `docs/release.md` — `pytest tests -m "domain and not ui"` + `pytest webapp/backend/tests -m "web and not slow"` |
| Ölçüm | **483 passed**, 1 skipped, 263 deselected, 21,3 sn |

`-n auto`/sharding ve 20 ardışık flake ölçümü henüz yapılmadı; R23 bu nedenle "kısmi" kalıyor.

---

## 4. R19–R26 Durumu

| ID | Konu | Durum | Kalan iş |
| --- | --- | --- | --- |
| R19 | OCR worker üretim operasyonları | **Büyük ölçüde tamam** | Compose `ocr` profili, healthcheck, mem/pids limiti, kuyruk/DLQ ve retry uçları var. Kuyruk yaşı eşik alarmı ve sayfa başına maliyet ölçümü yok |
| R20 | OIDC/RBAC üretim operasyonları | **Kısmi** | Rol eşlemesi, oturum iptali, idle timeout, onay sayfalama ve audit var. MFA/step-up ve onay bildirimi yok |
| R21 | CI viewport matrisi + derin E2E + required check | **Büyük ölçüde tamam** | 4 viewport × 12 rota + E2E + axe PASS. GitHub required-check ayarı ve 20 koşuluk flake ölçümü repodan doğrulanamıyor |
| R22 | Kontrast + E2E axe + odak tuzağı | **Tamam** | 5 kritik rotada gerçek tarayıcı axe serious/critical=0; odak tuzağı ve reduced-motion testleri mevcut |
| R23 | Test süresi/izolasyon/flake | **Kısmi** | `ui`/`domain`/`web` marker ayrımı ve hızlı alt küme tamam. `-n auto`/sharding ve 20 ardışık flake ölçümü yok |
| R24 | Doküman tek kaynak + rapor | **Tamam** | `sync_doc_metrics.py` sürüm/şema/OpenAPI bloğunu üretiyor; DURUM/README/implementation_status test-bundle sayıları senkron; bu rapor eklendi |
| R25 | Tedarik zinciri + admin token | **Kısmi** | `pip-audit`, `gitleaks`, `npm audit` CI'da; admin token `HttpOnly` oturuma taşındı. CSP `style-src 'unsafe-inline'` sürüyor |
| R26 | Postgres/ölçek + yedek otomasyonu | **Kısmi** | `backup_drill.py` saklama ve Postgres doğrulama destekliyor. Zamanlanmış yedek, iki worker'lı Postgres smoke ve RPO/RTO tatbikat kaydı yok |

**Tamam:** R22, R24. **Büyük ölçüde tamam:** R19, R21. **Kısmi:** R20, R23, R25, R26.

---

## 5. v6 Derin Analiz Bulgularının Durumu

`deep_analysis_v6.md` uygulama kaynağı değiştirmeden yeni borçları listeliyor. Bu dalgada kapatılanlar ve açık kalanlar:

| Bulgu | Seviye | Durum |
| --- | --- | --- |
| Bileşen testinde `color-contrast` kapalı | P1 | **Kısmen kapandı** — gerçek tarayıcı E2E axe kontrastı açık; jsdom bileşen testinde kural hâlâ kapalı (hesaplanmış stil yok) |
| 663 mikro tipografi kullanımı (`text-[10px]`/`text-[11px]`) | P1 | **Açık** — tasarım token'ı/alt sınır çalışması gerekli |
| 123 ham hex renk ve 40 satır içi stil | P1 | **Açık** — grafik/ikon renkleri token'lara taşınmalı |
| Web fontları yüklenmiyor | P2 | **Açık** — `@fontsource` veya bilinçli sistem fontu kararı |
| Global 44 px dokunma hedefi tablo yoğunluğunu bozuyor | P2 | **Açık** — kapsam birincil kontrollere daraltılmalı |
| Büyük sayfa/panel monolitleri | P2 | **Açık** — `OcrPage`, `ProjectsPage`, `DatabaseAdminPanel` bölünmeli |

Bu maddeler ürün regresyonu değil, ayrı UX borcu olarak izlenmeli; R22'nin kapanışı yalnız serious/critical erişilebilirlik ihlallerini kapsar.

---

## 6. Kalan Üretim Riskleri (öncelik sırası)

1. **MFA/step-up yok (R20).** Yönetici ve `db_restore` gibi yüksek etkili işlemler yalnız rol + iki kişi onayına dayanıyor; `acr`/`amr` claim kontrolü eklenmeli.
2. **CSP `style-src 'unsafe-inline'` (R25).** Admin oturumu sertleşti, ancak CSP nonce/hash geçişi yapılmadı.
3. **R23 paralel/sharded koşu ve flake kanıtı.** Marker ayrımı var; `-n auto`/sharding ve 20 ardışık koşu ölçülmedi.
4. **R26 ölçek ve restore tatbikatı.** Zamanlanmış yedek, iki web worker + bir OCR worker'lı Postgres smoke ve RPO/RTO kaydı yok.
5. **R19 kuyruk SLO alarmı.** Kuyruk yaşı/DLQ görünür, eşik aşımında alarm yok.
6. **R21 required-check doğrulaması.** Dal koruması/required-check GitHub ayarı repodan doğrulanamıyor.
7. **v6 UX borcu.** Mikro tipografi, ham hex, font yüklemesi, dokunma hedefi ve monolit sayfalar açık.

---

## 7. Doğrulama Komutları (bu raporda çalıştırıldı)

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
npm run check:api && npm run check:api-types

# Gerçek tarayıcı smoke + matris + axe (ayrı terminalde sunucu 8099'da)
HYDRO_DATA_DIR="$(mktemp -d)" python3 webapp/run_web.py --host 127.0.0.1 --port 8099
HYDRO_APP_URL=http://127.0.0.1:8099 node webapp/frontend/scripts/verify-tabs.mjs --matrix
```

---

## 8. Sonuç

v2.6.0, v2 planının erişilebilirlik (R22), test yüzeyi (R23 marker) ve admin oturumu (R25) başlıklarında somut ilerleme sağladı. Ürün, sözleşme ve tarayıcı kapıları yeşil; admin token artık JavaScript tarafından okunamıyor ve beş kritik ekranda gerçek tarayıcı axe ihlali bulunmuyor.

Kalan işler yeni özellik değil, üretim işletimi ve UX borcu: MFA/step-up, CSP nonce, paralel/sharded test koşusu ve flake ölçümü, Postgres çok-worker + zamanlanmış yedek/restore tatbikatı, kuyruk SLO alarmı ve v6 derin analizindeki tasarım borçları. Bu başlıklar [`improvement_recommendations_v2.md`](improvement_recommendations_v2.md) içindeki R19, R20, R23, R25 ve R26 ile izlenmeye devam etmelidir.
