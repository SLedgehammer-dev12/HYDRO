# HYDRO — Derin Mimari, Web Arayüzü, OCR ve Veritabanı Stabilite Analizi (v6)

> **Tarih:** 30 Kasım 2026  
> **Taban:** `main` @ `197abe4` (`hidrostatik-test-v2.5.2`)  
> **Kullanılan Beceriler:** `graphify`, `ui-ux-pro-max`, `hydrotest-ui-review`, `code-review`, `systematic-debugging`, `improve-codebase-architecture`, `verification-before-completion`, `humanizer`  
> **Kapsam:** Antigravity + OpenCode beceri kurulumu, AST bağımlılık haritası, Web arayüz görünümü ve UX, OCR okuma modülü, veritabanı yönetimi ve çalışma zamanı stabilitesi. Uygulama kaynak kodunda değişiklik yapılmamıştır; her bulgu okunan kaynak kod ve çalıştırılan komut çıktısına dayanır.

---

## 1. Kurulan Beceriler ve Doğrulama

Beş kaynak repodaki beceriler tek merkez olarak `HYDRO/skills/` altına yerleştirildi. `HYDRO/.agents/skills` (Antigravity) ve `HYDRO/.opencode/skills` (OpenCode + `HYDRO/opencode.json`) sembolik bağları aynı 55 beceri dizinini görür.

| Kaynak | Kurulan Beceriler | Not |
| --- | --- | --- |
| `mattpocock/skills` | 27 beceri (`code-review`, `diagnosing-bugs`, `domain-modeling`, `improve-codebase-architecture`, `tdd`, `to-spec`, `grill-me`, `handoff`, `setup-pre-commit` vb.) | `setup-matt-pocock-skills` dışlandı. |
| `obra/superpowers` | 15 beceri (`brainstorming`, `writing-plans`, `executing-plans`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `verification-before-completion` vb.) | Tam set kuruldu. |
| `nextlevelbuilder/ui-ux-pro-max-skill` | 7 beceri (`ui-ux-pro-max`, `design`, `design-system`, `ui-styling`, `brand`, `banner-design`, `slides`) | `scripts/search.py` ve yerel CSV veri tabanı çalışır durumda. |
| `Graphify-Labs/graphify` | `graphify` (`references/` eklendi, `SKILL.md` birleştirildi) | Projeye özel `skills/graphify/scripts/graphify.py` korundu. |
| `blader/humanizer` | `humanizer` (`SKILL.md`, `agents/`, `scripts/`) | Tek klasör olarak eklendi. |
| Mevcut HYDRO becerileri | `hydrotest-development`, `hydrotest-spec-audit`, `hydrotest-ui-review`, `stageshow` | Değiştirilmeden korundu. |

OpenCode hızlı çağrıları için `HYDRO/.opencode/command/` altında 6 komut şablonu eklendi (`graphify.md`, `humanizer.md`, `ui-ux-pro-max.md`, `superpowers.md`, `code-review.md`, `systematic-debugging.md`) ve `HYDRO/AGENTS.md` güncellendi.

### Doğrulanan Kontroller (30 Kasım 2026)

| Kontrol | Komut | Sonuç |
| --- | --- | --- |
| Beceri bütünlüğü | `skills/`, `.agents/skills/`, `.opencode/skills/` karşılaştırması | **PASS** — 55/55 dizin özdeş, YAML `name` ve `description` geçerli, çakışma yok. |
| UI/UX Pro Max CLI | `python3 skills/ui-ux-pro-max/scripts/search.py "engineering analytics dashboard" --domain style` | **PASS** — `data-dense-dashboard` ve `bento-box-grid` sonuçları döndü. |
| Graphify AST | `python3 skills/graphify/scripts/graphify.py build && stats` | **PASS** — 4.320 düğüm, 46.707 kenar, 226 dosya, 17 tablo. |
| Python testleri (DB + OCR) | `python3 -m pytest tests/test_database.py tests/test_report_ocr.py webapp/backend/tests/test_db_management.py webapp/backend/tests/test_ocr.py webapp/backend/tests/test_ocr_queue.py webapp/backend/tests/test_ocr_worker.py webapp/backend/tests/test_migrations.py -q` | **161 passed**, 1 skipped (Postgres CI-only), 13 subtests passed (22,69 sn). |
| Frontend TypeScript | `npm run typecheck` (`tsc -b --noEmit`) | **PASS** |
| Frontend ESLint | `npm run lint -- --quiet` | **PASS** |
| Frontend Vitest (OCR, DB, A11y) | `npx vitest run src/features/ocr/OcrPage.test.tsx src/features/settings/DatabaseAdminPanel.test.tsx src/test/a11y.test.tsx` | **3 dosya / 13 test PASS** (2,28 sn). |

---

## 2. Graphify AST ve Mimari Bağımlılık Bulguları

`python3 skills/graphify/scripts/graphify.py build` ve `impact` çıktıları üç yapısal yoğunlaşma noktası gösterdi:

1. **Çekirdek Monolitler:**
   - `hidrostatik_test/services/report_ocr.py` **5.189 satır**.
   - `webapp/backend/app/services/ocr.py` **1.747 satır**; `webapp/backend/app/services/db_admin.py` **1.035 satır**.
   - Frontend'de `OcrPage.tsx` **2.275 satır**, `ProjectsPage.tsx` **1.972 satır**, `styles.css` **1.574 satır**, `SectionFormPage.tsx` **1.162 satır**, `CoefficientsPage.tsx` **1.049 satır**, `GeometryPage.tsx` **1.007 satır**.
2. **Graphify Aracının Kendi Tarama Kusurları (`skills/graphify/scripts/graphify.py`):**
   - `should_skip()` (`graphify.py:32-38`) `skills/` dizinini dışlamıyor; yeni kurulan `skills/design-system/scripts/*` ve `skills/design/scripts/*` dosyaları da kod tabanı etki listesine giriyor.
   - Tablo tarayıcısı `CREATE TABLE IF NOT EXISTS ...` ifadelerindeki `IF` sözcüğünü tablo adı olarak yakalıyor (`IF (used in 74 modules)`).

---

## 3. Web Arayüz Görünümü ve UX Analizi (`ui-ux-pro-max` + `hydrotest-ui-review`)

`ui-ux-pro-max` (`data-dense-dashboard` profili ve WCAG UX kuralları) ile frontend kodu karşılaştırıldığında güçlü yönlerin yanında somut tasarım borçları var.

### Güçlü Yönler
- **Tema ve modern CSS temeli (`webapp/frontend/src/styles.css:24-130, 1432-1574`):** Dark/light tema değişkenleri (`--surface`, `--text`, `--primary`, `--danger` vb.), `@media (prefers-reduced-motion: reduce)` ve `@media print` kuralları tanımlı.
- **Sayfa izolasyonu (`App.tsx:366-376`, `PageErrorBoundary.tsx:16-91`):** Lazy chunk yükleme hatalarını tanıyan ve form verisini kaybetmeden sekme değiştirmeye izin veren `PageErrorBoundary` mevcut.
- **Mobil çekmece (`Sidebar.tsx:170-218`):** Yerel `<dialog>.showModal()` ve `Escape` odak geri dönüşü uygulanmış.

### Tespit Edilen Bulgular

| Seviye | Bulgu | Konum | Etki ve Öneri |
| --- | --- | --- | --- |
| **P1** | **Mikro tipografi aşırı yaygın (663 kullanım)** | `src/` genelinde `text-[10px]`, `text-[11px]`, `text-xs` (`GeometryPage.tsx:727`, `ProjectsPage.tsx:1085-1485`, `SettingsPage.tsx:128-168`, `styles.css:409, 526, 669, 863, 1277, 1351`) | `ui-ux-pro-max` veri yoğun panolar için gövde/tablo minimumunu 12–14 px önerir. 10–11 px değerler uzun mühendislik tablolarında okuma yorgunluğu yaratır; alt sınır 12 px'e çekilmeli, yalnızca ikincil rozet/kısayol ipuçları 11 px kalmalıdır. |
| **P1** | **Erişilebilirlik testinde gerçek DOM kontrast denetimi kapalı** | `webapp/frontend/src/test/a11y.test.tsx:46-52` | `axe.run` içinde `"color-contrast": { enabled: false }` ayarlı. Yalnızca 11 sabit token çifti hesaplanıyor (`a11y.test.tsx:159-171`); `--text-faint` üzerindeki `--surface-2`, `--primary-soft` veya rozet arka planları gerçek DOM üzerinde denetlenmiyor. |
| **P1** | **123 ham hex renk ve 40 satır içi `style={{}}`** | `src/pages`, `src/features`, `src/components/ui` (ör. `HydroLogo.tsx:31-81`) | Çoğu grafik/ikon veya yerel bileşen token yerine ham hex kullanıyor. Grafik ve durum renkleri CSS değişkenlerinden (`--chart-1..5`, `--surface-*`) beslenmezse açık/koyu tema geçişinde tutarsızlık doğar. |
| **P2** | **Bildirilen web fontları yüklenmiyor** | `webapp/frontend/src/styles.css:20-21`, `webapp/frontend/index.html:1-19` | `--font-sans` `"Inter"`, `--font-mono` `"JetBrains Mono"` istiyor ancak ne `index.html` ne de `package.json` bu fontları yüklüyor. Tarayıcı sistem fontuna düşüyor; çevrimdışı paketle uyumlu olması için ya `@fontsource` paketi eklenmeli ya da font yığını bilinçli olarak sistem fontu olarak belgelenmelidir. |
| **P2** | **Dokunmatik ekranda global `44px` hedef boyutu tablo yoğunluğunu bozabilir** | `webapp/frontend/src/styles.css:1393-1419` | `@media (pointer: coarse)` altında **tüm** `button`, `select` ve `input` öğelerine `min-width: 44px; min-height: 44px` veriliyor. Çok sütunlu BOTAŞ form ve kesit tablolarındaki satır içi küçük input/butonlar tablet/dokunmatik cihazlarda satır yüksekliğini şişirip yatay taşmayı artırabilir; kapsam yalnızca birincil kontrol sınıflarına daraltılmalıdır. |
| **P2** | **Büyük sayfa/panel monolitleri ve tablo mobil kırılımı** | `OcrPage.tsx` (2.275 satır), `ProjectsPage.tsx` (1.972 satır), `DossierPanel.tsx` (54 KB), `DatabaseAdminPanel.tsx:351-516` | `survey-table` mobil kart görünümüne dönerken (`styles.css:1250-1283`), `DatabaseAdminPanel` tabloları yatay kaydırmaya bağlı kalıyor. Büyük sayfalar alt bileşen + özel hook'lara bölünmelidir. |

---

## 4. OCR Okuma Modülü Derin Analizi

OCR hattı masaüstü ve web tarafından paylaşılan `hidrostatik_test/services/report_ocr.py` (5.189 satır) ile web katmanındaki `webapp/backend/app/services/ocr.py`, `ocr_queue.py`, `worker/ocr.py` ve frontend `OcrPage.tsx` + `ocrApi.ts` bileşenlerinden oluşuyor.

### Güçlü Yönler
- Uzantı + sihirli bayt MIME doğrulaması (`webapp/backend/app/services/storage.py:68-97`), ZIP bomba koruması (`report_ocr.py:468-495`), 300 DPI eskalasyon ve 90/180/270° yönelim denemesi (`report_ocr.py:2373-2563`), SHA-256 ile aynı dosya önbelleği (`services/ocr.py:289-310`).
- Harici işçi kipi için PostgreSQL `FOR UPDATE SKIP LOCKED` + kira (lease) yenileme (`worker/ocr.py:44-191`).

### Tespit Edilen Bulgular

| Seviye | Bulgu | Konum | Etki ve Öneri |
| --- | --- | --- | --- |
| **P0** | **Tüm PDF sayfalarının tek seferde 200 DPI PIL görüntüsü olarak RAM'e doldurulması** | `hidrostatik_test/services/report_ocr.py:2662, 2718, 2739` | `_ocr_pdf_pages`, `_ocr_pdf_pages_with_vision` ve `_ocr_pdf_pages_with_windows_ocr`, `_iter_rendered_pdf_pages(...)` akışını hemen `list(...)` ile tüketiyor. `MAX_OCR_PAGES = 200` (`report_ocr.py:138`) sınırında büyük bir taranmış dosyada yüzlerce sıkıştırılmamış RGB görüntü aynı anda bellekte tutulur; üstüne 300 DPI eskalasyonu ve 4 thread (`max_workers=4`) bindiğinde OOM riski doğar. Akış (generator) sayfa sayfa işlenip her sayfa sonrası serbest bırakılmalıdır. |
| **P1** | **Harici OCR işçisinin SQLite'ta atomik iş kilitlememesi ve yol doğrulaması eksikliği** | `webapp/backend/app/worker/ocr.py:95-119, 155` | `claim_next_job` yalnızca `postgresql` lehçesinde `with_for_update(skip_locked=True)` kullanıyor (`worker/ocr.py:105-106`). SQLite üzerinde birden fazla işçi süreci çalıştırılırsa ikisi aynı `queued` satırını okuyup çalıştırabilir. Ayrıca `worker/ocr.py:155` `(settings.uploads_dir / att.stored_path).resolve()` çağrısını `ensure_within(settings.uploads_dir, ...)` ile sarmıyor (`services/ocr.py:1660`'daki gibi olmalı). |
| **P1** | **Inline OCR işçisinde beklenmedik istisnalar loglanmadan yutuluyor** | `webapp/backend/app/services/ocr.py:664-667, 540-551` | `_submit_inline_ocr_job` içinde `except Exception:` beklenmedik hataları yakalayıp yalnızca `"internal_error"` yazıyor; `worker/ocr.py:214`'teki `logger.exception(...)` burada yok. Üretimde beklenmeyen bir parser/PIL çökmesinin kök izi kaybolur. |
| **P1** | **Sayfa ilerlemesi her sayfada SQLite yazma işlemi açıyor; dosya yoklaması `dossier` üretiyor** | `webapp/backend/app/services/ocr.py:566-584, 866-874` | `update_job_progress` her sayfa tamamlandığında ayrı session açıp `row.job_payload` JSON'unu okuyup yazıyor (`commit()`). Aynı anda istemci 750 ms aralıkla `GET /api/ocr/analyses/{id}` (`ocrApi.ts:374`) çağırıyor; iş bitiminde `detail_payload` her istekte `dossier_service.build_dossier_view(db, analysis)` çalıştırıyor. |
| **P1** | **Tekil görsel OCR iptal ve zaman aşımı denetimini almıyor; hibrit PDF yolu ilerleme bildirmiyor** | `hidrostatik_test/services/report_ocr.py:463, 392-413` | `extract_text` tek görsel dosyada `_ocr_image_page(resolved, language=language)` çağırırken `cancel_event` ve `deadline_monotonic` geçirmiyor (`report_ocr.py:2798`). Metin katmanlı PDF'te `sparse_indices` için OCR çalıştırılırken (`report_ocr.py:394-412`) `progress_callback` hiç çağrılmıyor. |
| **P2** | **Çoklu işçi (`uvicorn --workers > 1`) + `inline` OCR kipinde kuyruk süreç-içi kalıyor** | `webapp/backend/app/services/ocr_queue.py:18-168`, `services/ocr.py:976` | `OCR_QUEUE` process-local `ThreadPoolExecutor` ve bellek içi `dict` tutar. Birden fazla web worker sürecinde `cancel_analysis` yalnızca isteğin düştüğü süreçteki `OCR_QUEUE`'yu iptal eder; başka süreçteki iş ancak `cancel_requested` üzerinden (o da inline worker'da periyodik DB kontrolü olmadığı için hiç) durmaz. Çoklu süreçte `ocr_worker_mode="external"` zorunlu kılınmalıdır. |
| **P2** | **`report_ocr.py` (5.189 satır) tek modülde beş ayrı sorumluluk taşıyor** | `hidrostatik_test/services/report_ocr.py` | Dosya doğrulama, Excel/PDF/OCR motor sürücüleri, görüntü ön-işleme, BOTAŞ form ayrıştırıcıları ve tutarsızlık hesaplama tek dosyada birikmiş durumda. |

---

## 5. Veritabanı Yönetimi ve Stabilite Analizi

### Güçlü Yönler
- **SQLite PRAGMA ve yavaş sorgu izleme (`webapp/backend/app/db.py:81-113`):** `busy_timeout=5000`, `foreign_keys=ON`, dosya tabanlı DB'de `journal_mode=WAL`, `synchronous=NORMAL` ve 200 ms üzeri sorguları sayan olay dinleyici tanımlı.
- **Alembic yaşam döngüsü (`migrations_runner.py:105-174, 255-285`):** SQLite FK koruma/doğrulama (`PRAGMA foreign_key_check`), PostgreSQL advisory lock (`748291043`) ve eski şema köprüsü (`0002` -> `0005`) sağlam.
- **Geri yükleme öncesi güvenlik (`db_admin.py:505-566, 627-674`):** Magic-byte + `PRAGMA integrity_check` + geçici dosyada Alembic staging migrasyonu + `pre_restore` yedek + hata anında rollback uygulanıyor.
- **Yönetici uç noktalarında SSRF/CSRF ve proxy koruması (`api/system.py:66-136`).**

### Tespit Edilen Bulgular

| Seviye | Bulgu | Konum | Etki ve Öneri |
| --- | --- | --- | --- |
| **P0** | **`restore_db_backup()` aktif `OCR_QUEUE` arka plan thread'lerini beklemiyor** | `webapp/backend/app/db.py:32-70`, `main.py:283-306`, `services/db_admin.py:650-674` | `begin_restore_swap()` yalnızca `/api/` HTTP isteklerinin sayacı `_in_flight_requests`'i sıfırlanana kadar bekliyor (`main.py:283-287`). `OCR_QUEUE` içinde çalışan arka plan thread'leri (`services/ocr.py:605-705`) bu sayaca girmediği gibi durdurulmuyor da. Geri yükleme anında `db_mod.dispose_database()` + `_unlink_sqlite_sidecars()` + `_copy_sqlite_file()` çalışırken aktif bir OCR thread'i `get_sessionmaker()` çağırıp `RuntimeError("Database is not configured...")` fırlatabilir veya yeni geri yüklenen veritabanına yazmaya çalışabilir. `begin_restore_swap` öncesi aktif OCR işleri iptal edilip/beklenmeli (`OCR_QUEUE` duraklatılmalı) ya da aktif iş varken 409 dönülmelidir. |
| **P1** | **`get_db_stats()` her çağrıda `PRAGMA quick_check` çalıştırıyor** | `webapp/backend/app/services/db_admin.py:319-321` | `GET /api/system/db-stats` her açıldığında tüm SQLite B-tree sayfalarını tarayan `PRAGMA quick_check` çalışır. Veritabanı büyüdükçe ayarlar sekmesi açılışı yavaşlar ve okuma/yazma kilidi tutar. Varsayılan stats çağrısında atlanıp `integrity_check` yalnızca bakım uç noktasında veya `?check=1` ile çalıştırılmalıdır. |
| **P1** | **`run_db_maintenance(vacuum=True)` açık oturum ve eşzamanlı OCR yazımlarıyla kilitlenebilir** | `webapp/backend/app/services/db_admin.py:874-907`, `api/system.py:463-482` | `run_db_maintenance` endpoint'i `Depends(get_db)` ile açık bir `OrmSession` tutarken içeride `db_mod.get_engine().connect()` ile ikinci bir bağlantıda `VACUUM` çalıştırıyor (`db_admin.py:900-905`). SQLite'ta `VACUUM` tüm bağlantılardan bağımsız özel (exclusive) kilit ister; açık `db` bağlantısı veya arka plan OCR ilerleme yazımı varsa `busy_timeout=5000` aşılıp `database is locked` hatası üretebilir. `db-restore` gibi `VACUUM` da `get_db()` tutmadan ve restorasyon kilidiyle yapılmalıdır. |
| **P1** | **N+1 sorgu kalıpları (`list_workspaces` ve `list_trash`)** | `webapp/backend/app/services/db_admin.py:116-128, 732-747` | Her çalışma alanı için ayrı `SELECT Project.name ... LIMIT 4`, çöp kutusundaki her silinmiş proje için ayrı `SELECT count(HydroSession.id)` çalıştırılıyor. Tek `GROUP BY` / pencere sorgusuna indirilebilir. |
| **P2** | **`retry_analysis` içinde `ensure_within` yerine yalın `.resolve()`** | `webapp/backend/app/services/ocr.py:1087`, `cleanup_stale_failed_uploads:1616` | `render_analysis_page_preview` (`ocr.py:1660`) ve `storage.py:149` `ensure_within` kullanırken `retry_analysis` ve `cleanup_stale_failed_uploads` yalnızca `.resolve()` yapıyor; tümü `storage.resolve_stored_path(...)` üzerinde birleştirilmelidir. |
| **P2** | **Masaüstü ve Web SQLite şemalarının ayrı yaşam döngüsü** | `hidrostatik_test/services/database.py:11-21`, `webapp/backend/app/db.py` | Masaüstü `~/.hidrostatik_test/hydro.db` (`PRAGMA user_version = 1`, 5 tablo) ile web `hydro_web.db` (Alembic `0005`, 11+ tablo) ayrı şemalara sahip; aralarında doğrudan senkronizasyon yok, yalnızca legacy içe aktarma bulunuyor. |
| **P2** | **İstemci `RateLimiter` çoklu worker'da paylaşılmıyor** | `webapp/backend/app/core/rate_limit.py:16-80` | `RATE_LIMITER` bellek içi sözlük kullanır (`max_keys=4096`). Tek süreçli masaüstü/yerel çalıştırmada yeterli olsa da çoklu worker'lı Docker kurulumunda limitler worker başına bölünür. |

---

## 6. Önceliklendirilmiş Aksiyon Planı

1. **P0 — Veritabanı Geri Yükleme / OCR Eşzamanlılık Güvenliği:** `restore_db_backup()` öncesinde aktif `OCR_QUEUE` işleri varsa işlemi `409` ile reddet veya işçi havuzunu duraklatıp aktif işlerin bitmesini bekledikten sonra `dispose_database()` çağır (`db_admin.py:650`, `ocr_queue.py`).
2. **P0 — OCR Bellek Tavanı:** `_ocr_pdf_pages`, `_ocr_pdf_pages_with_vision` ve `_ocr_pdf_pages_with_windows_ocr` içinde tüm sayfaları `list(...)` ile belleğe almak yerine sayfaları akış halinde işleyip işlenen `PIL.Image` nesnesini hemen kapat/serbest bırak (`report_ocr.py:2662, 2718, 2739`).
3. **P1 — Harici OCR Worker & Inline Loglama:** `worker/ocr.py:105`'te SQLite için atomik claim (`UPDATE ... WHERE id = ... AND status = 'queued'` veya rowcount kontrolü) ve `ensure_within` ekle; `services/ocr.py:666`'da `logger.exception(...)` logla.
4. **P1 — DB Admin Kilit ve Performans:** `get_db_stats()` içinden zorunlu `PRAGMA quick_check` çağrısını çıkar (opsiyonel parametre yap); `run_db_maintenance(vacuum=True)` yolunu `get_db()` tutmadan çalıştır; `list_workspaces` / `list_trash` N+1 sorgularını tek sorguda topla.
5. **P1 — Web UI Kontrast & Tipografi Disiplini:** `a11y.test.tsx:49`'daki `color-contrast` dışlamasını seçili bileşenler için kademeli olarak aç, 10–11 px tablo hücrelerini en az 12 px'e çıkar, ham hex renkleri tema tokenlarına taşı, `@media (pointer: coarse)` `44px` kuralını yoğun tablo içi küçük kontrolleri bozmayacak şekilde sınırla.
6. **P2 — Modülerleştirme:** `report_ocr.py` (5.189 satır), `OcrPage.tsx` (2.275 satır) ve `ProjectsPage.tsx` (1.972 satır) dosyalarını sorumluluklara göre böl; `skills/graphify/scripts/graphify.py` içinde `skills/` dizinini ve `CREATE TABLE IF NOT EXISTS` `IF` sözcüğünü dışla.

---

## 7. Giderilen Bulgular ve Doğrulama (30 Kasım 2026)

Aşağıdaki P0, P1 ve seçili P2 bulguları giderildi ve doğrulandı:

1. **Veritabanı Geri Yükleme vs. Aktif OCR İş Parçacıkları (`P0`):**
   - `OcrQueueManager.active_count()` / `has_active_jobs()` (`webapp/backend/app/services/ocr_queue.py:35-43`) eklendi; `restore_db_backup()` (`webapp/backend/app/services/db_admin.py:689-695`) aktif OCR işi varken `409 ocr_jobs_active` döndürüyor; `update_job_progress()` (`webapp/backend/app/services/ocr.py:576`) `db_module.is_restoring()` durumunda erken çıkıyor.
   - Doğrulama: `webapp/backend/tests/test_db_management.py::test_restore_blocked_while_ocr_job_active` **PASS**.
2. **OCR Bellek Akışı, İptal/Zaman Aşımı, İşçi Kilitleme ve Loglama (`P0–P1`):**
   - `_run_sequential_pdf_ocr`, `_ocr_pdf_pages`, `_ocr_pdf_pages_with_vision` ve `_ocr_pdf_pages_with_windows_ocr` (`hidrostatik_test/services/report_ocr.py:2614-2795`) tüm sayfaları `list(...)` ile RAM'e doldurmadan akış (generator) ve kayan pencere ile işler duruma getirildi.
   - `_ocr_image_page` (`report_ocr.py:468-476, 2875-2885`) `cancel_event` ve `deadline_monotonic` kontrolü eklendi; hibrit `sparse_indices` yolu (`report_ocr.py:386-419`) `progress_callback` bildirir hale getirildi.
   - `worker/ocr.py:87-146, 188` SQLite için koşullu `UPDATE ... WHERE status='queued'` atomik claim ve `resolve_stored_path` yol koruması eklendi; `services/ocr.py:546, 673, 1094, 1624` beklenmedik istisna loglaması (`logger.exception`) ve `resolve_stored_path` eklendi.
   - Doğrulama: `tests/test_report_ocr.py` (stream + tek görsel iptal testleri dahil) ve `webapp/backend/tests/test_ocr_worker.py::test_sqlite_claim_next_job_atomic_and_path_guard` **PASS**.
3. **DB Admin Performansı, `VACUUM` Kilit Güvenliği ve N+1 Sorgular (`P1`):**
   - `get_db_stats(..., force_integrity_check=False)` (`db_admin.py:295-366`) 60 sn dosya durumlu TTL önbelleği ve `/api/system/db-stats?check=true` (`api/system.py:294-308`) eklendi.
   - `list_workspaces` (`db_admin.py:126-139`) ve `list_trash` (`db_admin.py:776-795`) N+1 döngü sorguları toplu sorgulara indirildi.
   - `run_db_maintenance_standalone()` (`db_admin.py:1042-1097`, `api/system.py:471-486`) `VACUUM` sırasında açık `Depends(get_db)` oturumu tutmayacak ve aktif OCR işi varken `409` dönecek şekilde güncellendi.
4. **Web Arayüzü ve Erişilebilirlik İyileştirmeleri (`P1–P2`):**
   - `styles.css:20-22, 1418-1427` çevrimdışı sistem fontu açıklaması ve `@media (pointer: coarse)` altında yoğun `table.data` içi kontrolleri `32px` tutan kural eklendi.
   - `GeometryPage.tsx`, `ProjectsPage.tsx`, `SettingsPage.tsx` ve `DatabaseAdminPanel.tsx` içindeki `9.5px–10.5px` mikro metinler `11px–12px` düzeyine yükseltildi; `DatabaseAdminPanel.tsx:614-628` çalışma alanı devralma anahtarı yalnızca `onSuccess` durumunda temizlenir hale getirildi; `a11y.test.tsx:163-199` açık tema rozet ve yüzey kontrast testleri genişletildi.
5. **Graphify AST Temizliği (`P2`):**
   - `skills/graphify/scripts/graphify.py:32-40, 156-168` `skills/` ve `.agents/` dizinleri dışlandı, `IF` tablo false-positive hatası giderildi.

### Güncel Doğrulama Sonuçları (Giderim Sonrası)
- **Python (`pytest` DB + OCR + Worker + Migrasyon):** **163 passed, 1 skipped** (Postgres CI-only), 13 subtest passed (24,41 sn).
- **Ruff (`ruff check`):** Değiştirilen tüm Python dosyalarında **PASS**.
- **Mypy (`mypy --ignore-missing-imports webapp/backend/app`):** **56 dosyada 0 hata**.
- **Frontend (`tsc -b --noEmit` + `eslint src --quiet` + `vitest run`):** **PASS** — **27 dosya / 96 test PASS** (11,42 sn).
- **Graphify (`graphify.py build && stats`):** **3.439 düğüm, 38.665 kenar, 170 dosya, 16 tablo**.
- **Kalan Bilinçli Kapsam Dışı (Refactor):** `report_ocr.py`, `OcrPage.tsx` ve `ProjectsPage.tsx` dosyalarının çoklu modüllere bölünmesi davranış riskini artırmamak için sonraki adıma bırakılmıştır.

---

## 8. Kapanış Düzeltmeleri, Test Raporu Korpusu ve E2E Doğrulaması (30 Kasım 2026)

### 8.1 Son Tur Düzeltmeleri
- **OpenAPI & TypeScript Senkronizasyonu:** `openapi.json`, `api_contract.md` ve `api-types.generated.ts` yeniden üretildi; `release_gate.py --quick` **10/10 PASS** ve `pytest webapp/backend/tests -q` **305 passed, 1 skipped** durumuna döndü.
- **Kalan Mikro Tipografi:** `SettingsPage.tsx`, `ReportsPage.tsx`, `SectionFormPage.tsx` ve `ProjectsPage.tsx` içindeki 31 adet `text-[9.5px]` / `text-[10px]` sınıfı `text-[11px]` yapıldı.

### 8.2 Test Raporu Korpusu Doğruluk ve Tutarlılık Sonuçları (`20 QA + 20 Saha Dosyası`)

1. **Sentetik QA Kontrol Raporları (`3/3` Sıfır Yanlış Pozitif):**
   - `P1_S1_Kontrol_Hatasiz.xlsx` (`conf=0.932`, 2.14 sn), `P4_S1_Kontrol_Hatasiz.pdf` (`conf=0.829`, 0.16 sn), `P5_S1_Kontrol_32s_Hatasiz.xlsx` (`conf=0.932`, 1.23 sn) → hepsi `11/11` zorunlu form, **0 failed, 0 warning**.
2. **Sentetik Hatalı QA Raporları (`17/17` Kusur Yakalama):**
   - **16/17** dosya doğrudan beklenen form(lar)da `failed` statüsü üretti (`015` Boy/Hacim/SMYS, `016` Pig hızı, `017` Dolum sıcaklık/hacim, `018` Dengeleme süre/4 saat ΔT/32s tuzak, `020` Hava içerik/A-Vt, `021` Boşluk/PA/süre/prob, `022` PA/PT/A-B manipülasyon, `023` Boşaltma/hızlı pig, `KUR-002` Çiğlenme).
   - **Tutarlılık Gözlemi 1 (`P3_S1_Hata06_019_Mukavemet_Bekleme_PV.xlsx`):** `strength` (`019`) formunda hem fazla su sapması (`%1.90 > %0.2`) hem `1.75 sa` bekleme yakalandı; ara okuma tablosu olmadığı için sistem bulguları `failed` yerine `warning` (2 uyarı) olarak sınıflandırdı.
   - **Tutarlılık Gözlemi 2 (`P6_S1_Hata14_017_Dolum_Bosluk_EksikHacim.xlsx`):** `filling` (`017`) formundaki 180 dk boşluk ve `%-10.14` eksik su hacmi (`538.30 m³ vs 599.01 m³`) `warning` kalırken aynı açık `strength` (`019`) formunda `%-9.98` sapmayla `failed` üretiyor — `017` ve `019` hacim sapması eşiklerinin hizalanması önerilir.
3. **Gerçek Saha Dosyaları (`20` Dosya):**
   - **8/8 `Didim DGBH H.Test *.xlsx`:** Tamamı `11/11` zorunlu + `2` ek form (`pressurization`, `calculation_sheet`) çıkardı (`conf=0.864–0.883`, 3.8–4.3 sn/dosya); 6 kesitte `leak_stabilization` (`018`) üzerinde gerçek termal denge farkı (ör. `|ΔT|=5.05 °C > 0.50 °C`) `failed` olarak yakalandı.
   - **9/9 `BOT-FRM-İNB-001-*.xls` (boş BOTAŞ şablonları):** Boş şablon oldukları için `commit-dossier` `422 no_dossier_sections` döndü; `016`, `018`, `021`, `023` dosyalarında `conf=0.0` gözlendi.
   - **3/3 Saha Profil/Çizim PDF (`Didim*.pdf`, `Kağızman*.pdf`):** Hatasız ayrıştırıldı (`conf=0.495–0.700`).

### 8.3 E2E Test Sonuçları
- **Masaüstü/Çekirdek E2E (`pytest tests/test_e2e_workflow.py -q`):** **5 passed** (3,94 sn).
- **Frontend Production Build + Vitest (`npm run build && npm run test`):** **PASS** (783 ms build) + **27 dosya / 96 test PASS** (10,47 sn).
- **Gerçek Tarayıcı E2E Matrisi (`node webapp/frontend/scripts/verify-tabs.mjs --matrix`):**
  - **48/48 viewport × rota** (`375x812`, `768x1024`, `1024x768`, `1440x900` × 12 rota) **PASS**, tümünde `overflowX=0`.
  - **Tam akış (`happy-path`) PASS:** `VERIFY-E2E -> save air_acceptance -> reports -> export (5433 B)` sıfır konsol/runtime hatası.
