# Neler Yeni — HYDRO v2.10.6 (What's New)

**Sürüm:** `v2.10.6` (`hidrostatik-test-v2.10.6`)  
**Tarih:** 2026-12-11

---

### v2.10.6 Öne Çıkanlar
- **Taranmış Çizgi Grafikli Hidrostatik Test Profili OCR (`Pozantı` / Excel Grafik PDF'leri):** `1./2./5./6. BÖLÜM` gibi taranmış çizgi grafikli profil PDF'lerinden bölüm numarası, çap/et kalınlığı (`NOT: Boru et kalınlığı ...`), çoklu KP ekseni, Y-ekseni kalibrasyonlu/mavi eğri yedekli kot noktaları ve özet bloğu tutarsızlık uyarıları otomatik çıkarılıyor.
- **Boru Kotu Önceliği & Tek Kot Varsayımı:** Tüm profil tarayıcılarında (taranmış OCR, vektör PDF, DXF `BORU KOTU`, CSV/Excel/KML/GeoJSON ve hidrolik denetim) boru kotu önceliklendirildi; yalnızca tek kot/elevation verisi bulunan profillerde bu değer doğrudan boru kotu (`pipe_elev_m`) kabul ediliyor.
- **Linux/Docker RapidOCR & Paralel Çoklu Tarama:** Web sunucusunda `rapidocr-onnxruntime` etkinleştirildi; çoklu plan-profil taraması 3 paralel işçi havuzuyla hızlandırıldı ve sayfa türü beraberliğinde taslak silinmesi düzeltildi.

---

### v2.10.5 Öne Çıkanlar
- **Çift Formlu Basınçlandırma & Ölçüm Noktası Kontrolü:** Hem Mukavemet (`019`) hem Basınçlandırma formu bulunan dosyalarda Madde 14.2 `%95 → %100` kontrolü, `v_added_m3` ve ölçüm noktası minimum basınç penceresi yalnızca Basınçlandırma formunda değerlendiriliyor; ön kademedeki sahte alarmlar kaldırıldı.
- **Hizan & Didim Saha Raporu Uyumluluğu:** Bitiş noktasından pompa basılan kesitlerde `Basınç Pompası Yeri` otomatik algılanıyor; 6 sütunlu basınçlandırma satırları ve 2 problu `Avg. Boru` / aynı zaman prob ortalaması fallback'i ile termal dengeleme kontrolleri doğru çalışıyor.

---

### v2.10.4 Öne Çıkanlar
- **Şartname Madde 14.2 (`%95 → %100` Basınç-Hacim) Düzeltmesi:** Form 019 basınçlandırma kontrolünde artık dolum sayacı–geometrik `Vt` farkı yerine yalnızca `%95 → %100` SMYS/hedef basınç aralığında basılan net su hacmi `%0,20` sınırıyla kıyaslanıyor; çok kademeli basınçlandırmalar ve profil basınç anahtarları (`p_100_smys_bar`) doğru eşleştiriliyor.

---

### v2.10.3 Öne Çıkanlar
- **macOS CAD (`.dxf` / `.dwg`) Okuma Düzeltmesi:** `HydroWeb.app` macOS paketinde `numpy` 2.5.x + PyInstaller 6.12 kaynaklı C-uzantısı çift yükleme (`cannot load module more than once per process`) hatasının `ezdxf paketi gerekli` uyarısına yol açması giderildi; `numpy<2.5`, `PyInstaller 6.20.0` ve macOS `collect_all` paketlemesi ile CAD taraması doğrudan çalışır hale getirildi.

---

### v2.10.2 Öne Çıkanlar
- **Sadeleştirilmiş Arayüz, Gizlenebilir Sol Menü & Boyutlandırılabilir Form Tabloları:** Sol menü 3 çizgili butonla açılıp kapanabilir; tüm BOTAŞ form tabloları ekran çözünürlüğüne göre yeniden boyutlandırılabilir.
- **1:1 3D Arazi & Test Bölümü Motoru:** Plan-Profil ve Hidrostatik Test Profili paftalarından doğrudan 3D kesit ve arazi görselleştirmesi oluşturma motoru yenilendi.
- **Form 015 / 019 / 020 / 022 Doğruluk & Şeffaflık İyileştirmeleri:**
  - Excel özel KP biçimlerindeki `2. Başlık Yeri / KP` ve `Form 015` `Form Tarihi` okumaları düzeltildi.
  - `Form 019` (Mukavemet Test Raporu) çok kademeli basınçlandırma su toplamını doğru hesaplar ve tespit edilen hacim sapması/basınç/hava kontrollerinin adım adım formül dökümünü ekranda gösterir.
  - `Form 020` (Hava İçerik Testi) detay hesaplayıcıda seçilen su özelliği backend'i ve yeni `A` değeri `Program Hesabı` ve karşılaştırma bulgularına anında yansır.
  - `Form 022` (Basınç Testi Kabul Raporu) için 021 24s ortalama sıcaklığı artık `Su sıcaklığı` alanına otomatik aktarılır ve `A`/`B` hesabında kullanılan `T`, `P` ve kaynak bilgisi açıkça gösterilir.

---

### v2.10.1 Öne Çıkanlar
- **Excel Test Raporlarında Gerçek Değer Okuma İyileştirmeleri (`report_ocr.py`, `dossier.py`, `form_details.py`):**
  - `DOLUM R` (017), `DENGELEME T` (018), `BASINÇ TESTİ` (021) ve `BOŞALTMA` (023) sayfalarındaki tam `datetime` ve mikrosaniye kaymalı zaman serileri eksiksiz okunur; Form 021 başındaki 2 saatlik 15 dk bekleme bloğu Madde 14.3 kapsamında otomatik doğrulanır.
  - **Hava İçerik Testi (Form 020) `Vt` Önceliği:** `Vt` değeri artık doğrudan **`2.Parametreler ve Veriler:`** bölümünden okunur; `611,16 + 2TB = 624,66` ve `472,55 + 2TB = 482,88` gibi `+ 2TB =` toplam ifadeleri doğru ayrıştırılır.
  - `MUKAVEMET TEST` (019) sütun kayması, `TEST KABUL` (022) negatif `PA` / `(PA- P)=` / `4.Sonuç` karar okuması, `VERİ` sayfasındaki `bar` cinsinden SMYS uyarısı ve `ÇİĞLENME NOKTASI` (KUR-002) başlığındaki `40"` çapının `40.0 °C` olarak yanlış reddetmesi giderildi.

---

### v2.10.0 Öne Çıkanlar
- **Çoklu Test Bölümü NGTL 5007 Hidrolik Kontrol Motoru (`Hidrolik Kontrolü Hesapla`):** OCR Plan-Profil veya Hidrostatik Test Profili akışından proje ve test bölümleri oluşturulduğunda tüm bölümler için otomatik olarak $P_{\min}/P_{\max}$, hidrostatik yük $\Delta P$, Barlow %100 SMYS, çevresel gerilme ($\sigma_{\text{hoop}}$), muhafazakâr ve yerel KP SMYS kontrolü, çoklu WT hacim dağılımı, $1.33\times P_{\max}$ başlık derecesi, $V_p$, $dP/dT$, %0.2 akma hacmi, Madde 10.4.3 sıcaklık probları ve kaskad su yeniden kullanımı hesaplanır.
- **Profil & Bölümleme Stüdyosu (DP Otomatik Bölümleme + 2D Etkileşimli Grafik):** Kayıtlı Ana Güzergâh veya sıfırdan manuel profil üzerinde NGTL 5007 Dinamik Programlama (DP) motoruyla optimum test bölümleri üretilir; 2D SVG kot + sürekli hidrostatik basınç zarfı grafiğinde sınırlar sürüklenebilir, kilitlenebilir ve tek tıkla projeye kaydedilebilir.
- **Çoklu Format Profil Okuma & Manuel Boru/Malzeme Girişi:** Excel/CSV/TXT/NCN, KML/KMZ ve GeoJSON/GPX/LandXML profil desteği eklendi; OCR'da okunamayan alanlar için **ASME B36.10 (6"–80")** tüm çaplar, **API 5L PSL2 (Gr.B/L245 – X120/L830)** tüm kaliteler ve **Canlı Hidrolik Basınç Penceresi** eklendi.
- **Kurumsal Hidrolik Rapor Merkezi (PDF A4+A3 & 7 Sekmeli Excel):** Kapak + imza bloğu + %100 SMYS referans tablosu + bölüm başına 6 bloklu hesap sayfası ve A3 yatay 2D kot/basınç grafiği içeren Detaylı PDF, A3 Genel Profil PDF ve canlı formüllü 7 sekmeli Excel çıktıları eklendi.

---

### v2.9.7 Öne Çıkanlar
- **Kuyrukta Canlı Dosya Bazlı & Genel Yüzde İlerleme Barları:** Plan-Profil tarama kuyruğundaki her dosya için ayrı canlı yüzde barı + aşama/sayfa/motor/yön bilgisi ve üstte genel ilerleme yüzdesi + tahmini kalan süre (`ETA`) eklendi.
- **PDF & DWG Okuma Hızında Büyük Sıçrama (HydroSection Mimarisi):** Dinamik preflight DPI (`160/120`, ≤ 24M px) ve tek geçişli tarama ile 11 sayfalık taranmış hidrostatik profil PDF'leri ~19–23 saniyede 11/11 bölüm çıkarır; DWG paftaları katman eleme + `bisect` $O(\log K)$ ve dayanıklı `-m` kurtarma ile 4–7 saniyede tamamlanır.
- **Yerleşik LibreDWG (`dwg2dxf`) Paketlemesi:** macOS ve Windows kurulum paketlerine `dwg2dxf` doğrudan dahil edildi; harici kurulum gerekmeden `.dwg` paftaları okunabilir.

---

### v2.9.6 Öne Çıkanlar
- **Çok Sayfalı Taranmış Hidrostatik Test Profillerinde Kesin Bölüm Kurtarma:** Paketli macOS/Windows uygulamalarında `scanned_profile_ocr` yedek motoru (macOS Quartz 200-DPI ölçekleme + Windows WinRT OCR) ve sayfa bazlı hidrostatik metin ayrıştırıcısı eklendi; çok sayfalı `SECTION 13..23` gibi taranmış PDF'ler artık hem `Otomatik` hem `Hidrostatik Test Profili` modunda tek bölüme çökmeden tüm test bölümleriyle çıkarılır.
- **Birleşik Et Kalınlığı + Uzunluk & Alt Antet Rotasyon İyileştirmesi:** `"5,20 mm / 1995,58 m"` biçimindeki birleşik OCR etiketleri, tireli `SECTION-13` başlıkları, alt antetli 90° yatık paftalar ve `numpy 2.x` / `CoreFoundation` PyInstaller paketlemesi düzeltildi.

---

### v2.9.5 Öne Çıkanlar
- **Detaylı Plan-Profil vs Hidrostatik Test Profili Kesin Ayrımı:** Jeolojik Etüt, Kazı Sınıfı, Özdirenç ve SOME kurp sinyalleriyle Detaylı Plan-Profil paftaları artık çoklu yüklemede dosya başına ayrı test bölümü üretmez; `0` test bölümü + `1` tam Ana Güzergâh kaydedilir. Hidrostatik Test Profili paftalarında ise bölüm KP sınırlarına dokunulmadan gerçek test bölümleri çıkarılır.
- **2D/3D Hibrit Güzergâh Görünümü:** Test raporları geldikçe tam boru hattı 2D/3D sahnede görünmeye devam eder; gelen bölümler gerçek KP konumlarına işlenir, test edilmeyen kısımlar "Test Bekliyor" olarak gösterilir ve toplam başlangıç–bitiş KP kapsamı kontrol edilir.
- **DWG `Eğik Mesafe (EM)` Önceliği & `code 331` Düzeltmesi:** DXF/DWG paftalarda Eğik Mesafe önceliklendirildi ve bozuk sort handle içeren DWG dosyaları için `--minimal` kurtarma eklendi.

---

### v2.9.4 Öne Çıkanlar
- **Paketli macOS / Windows Uygulamasında Tam Pafta Okuma (`pypdfium2`):** Kurulumlu `HydroWeb` uygulamasında `fitz` olmaması nedeniyle çok sayfalı taranmış profillerin 2 bölüme düşmesi giderildi; `scan_gizem...pdf` artık paketli uygulamada da 11 bölümü (`BÖLÜM 13`–`BÖLÜM 23`) eksiksiz çıkarır.
- **2 Modlu Plan-Profil & Ana Güzergâh Referansı (`Mod 1` / `Mod 2`):** Detaylı plan-profil paftaları (`Mod 1`) proje geneli Ana Güzergâh Referansı olarak kaydedilir, boş projede 2D/3D önizlenir ve raporlar yüklendikçe kesit bazlı 2D/3D profil dilimleme + KP (±5 m / ±25 m) ve kot (±2 m / ±10 m) kontrolü otomatik yapılır.

---

### v2.9.3 Öne Çıkanlar
- **Çok Sayfalı Taranmış Paftalarda Tam Kesit Çıkarma:** Çok sayfalı taranmış hidrostatik test profil PDF'lerinin tek kesit olarak erken sonlanması ve `He/Hmin` OCR kırpılma hatası giderildi; `2 MB` üzeri PDF'ler asenkron tarama kuyruğu (`scan-jobs`) ile zaman aşımına uğramadan tüm `BÖLÜM` kesitlerini çıkarır.
- **Vektörel Plan-Profil & `SOME` Yatay Kurp Desteği:** Vektörel paftalardan X-hizalı KM/kot bantları, et kalınlığı geçişleri (`wt_segments`) ve `SOME` yatay kurp koordinatları otomatik ayrıştırılır.
- **3B Kurplu 3D Görünüm, Et Kalınlığı Lejandı & Kamera Turu:** Boru hattı, arazi ve özel geçişler yatay kurp geometrisiyle (`3B Kurp` / `Düz Eksen`) görüntülenir; `Et Kalınlığı (mm)` renk modu ve hat boyunca otomatik `Tur` kamerası eklendi.

---

### v2.9.2 Öne Çıkanlar
- **macOS & Windows Güncelleme Güvenilirliği:** Uzun açık kalan `HydroWeb.app` oturumlarında otomatik periyodik/sekme-görünürlük güncelleme yenilemesi, `ETag` (`HTTP 304`) önbelleği ve macOS `curl` TLS fallback'i eklendi.
- **macOS Yerinde Kurulum & Paketleme:** App Translocation koruması, çıkış sonrası `open -n` ile temiz yeniden başlatma, yedek klasör temizliği ve `truststore`/`cryptography` PyInstaller paketlemesi düzeltildi.
- **Windows Güncelleme Sertleştirmesi:** `build_exe.ps1` paketlemesine `certifi`/`truststore`/`cryptography` eklendi; PowerShell fallback'i TLS 1.2 ve tekil release dizi korumasıyla güncellendi.

---

### v2.9.1 Öne Çıkanlar
- **Taranmış Paftalarda Daha Güçlü OCR:** Otomatik sayfa yönü düzeltme, profil bandı OCR, grafiksel test profili okuma ve `EM` KP önceliği eklendi; Windows için opsiyonel `rapidocr-onnxruntime` yedek motoru desteklenir.
- **3D Özel Geçişler:** Kanal, dere, HDD nehir, karayolu, demiryolu, ENH, telekom ve yabancı boru geçişleri koruma kodlarıyla (`CCW`/`LCW`/`CS`/`HDD`/`CASING`) 3D sahnede görünür.
- **OCR İlerleme Görünümü:** Toplam yüzde, tahmini kalan süre, motor/yön bilgisi ve toplu kuyrukta dosya başına ilerleme çubuğu.
- **Erişilebilirlik:** Birincil düğme metin kontrastı düzeltildi.

---

### v2.9.0 Öne Çıkanlar
- **74 Sayfalık `ERCİŞ` PDF OCR Sağlamlaştırması:** Bozuk tablo hücrelerinde (`4€`) sütun kaymasını önleme, dolum sonrası boş `00:00` satırını temizleme, tekil ortam sıcaklığı OCR sıçrama filtresi ve `022` `PT` (`ΔP`) kurtarma eklendi (`74/74` sayfada `0 failed` form).
- **OCR Kuyruk SLO Uyarıları & `db_restore` MFA Step-Up:** Kuyruk gecikme uyarı eşikleri (`R19`) ve `db_restore` için isteğe bağlı `acr`/`amr` MFA doğrulaması (`R20`) eklendi.
- **Güvenlik & Bağımlılık Güncellemeleri:** `cross-spawn` güvenlik yaması ve Python/Frontend/CI bağımlılık güncellemeleri uygulandı.

---

### v2.8.0 Öne Çıkanlar
- **Asenkron Plan-Profil Tarama Kuyruğu & Frontend Polling:** Ağır `.dwg`/`.dxf` ve `> 10 MB` pafta taramaları artık arka plan iş kuyruğunda (`202 Accepted` + `/plan-profile/scan-jobs/{job_id}`) yürütülüp arayüzde şeffaf şekilde bekleniyor.
- **Tasarım Basıncı Güvenlik Koruması:** Paftada tasarım basıncı bulunamadığında sessizce `80.0 bar` atanması kaldırıldı; kesit kaydı `None` ile açılıp tarama uyarısı veriliyor.
- **`.dgn` Yönlendirmesi & Komşu Pafta KP Kırpımı:** `.dgn` dosyaları için açık PDF/DWG/DXF dışa aktarım yönlendirmesi ve ~4 km paftalarda komşu pafta KP taşması (`> 4200 m`) kırpımı eklendi.

---

### v2.7.0 Öne Çıkanlar
- **Taranmış PDF Form OCR & Tablo Doğruluğu:** Yan taranmış yatay `018`/`021` sayfalarının otomatik dikeyleştirilmesi, zaman serisi ve pig tablolarının X-hizalı sütun yuvalarıyla okunması, Kiril/karakter OCR onarımları (`B : 148,996`), ve `015_1`–`023` formlarında boş hücre / `0,00` formül sıfırı korumaları eklendi (`Malatya` & `ERCİŞ` PDF'leri doğrulandı).
- **Plan-Profil Pafta Okuma İyileştirmeleri:** Google Drive 74-paftalık arşiv denetimiyle pafta kilometraj, kot ve başlık çıkarım doğruluğu artırıldı.
- **Güvenlik & Erişilebilirlik:** Admin oturum sertleştirmesi ve E2E `axe` erişilebilirlik kontrolleri eklendi.

---

### v2.6.0 Öne Çıkanlar
- **Veritabanı Geri Yükleme & Bakım Kilit Güvenliği:** Aktif OCR işi çalışırken `db-restore` ve `VACUUM` işlemleri `409 ocr_jobs_active` ile korunuyor; `VACUUM` artık açık istek oturumu tutmadan çalışıyor, `db-stats` 60 sn bütünlük önbelleği kullanıyor ve `list_workspaces` / `list_trash` N+1 sorguları kaldırıldı.
- **OCR Bellek Akışı & Atomik İşçi Koruması:** Çok sayfalı taranmış PDF'ler tüm sayfaları RAM'e yüklemeden akışla işleniyor; tekil görsel OCR iptal/zaman aşımı ve SQLite harici işçi atomik iş alma (`UPDATE ... WHERE status='queued'`) eklendi.
- **Web Arayüzü Okunabilirlik & E2E Doğrulama:** `9.5px–10.5px` mikro metinler `11px–12px` düzeyine çıkarıldı, dokunmatik tabloların yatay taşması engellendi ve `48/48` tarayıcı E2E matrisi + `40` QA/saha raporu doğrulaması tamamlandı.
- **Antigravity & OpenCode Beceri Paketi:** `skills/` altında 55 beceri (Superpowers, UI/UX Pro Max, Graphify, Humanizer, Engineering) ve OpenCode komutları projeye eklendi.

---

### v2.5.2 Öne Çıkanlar
- **Malatya, Erciş & Hizan Gerçek PDF OCR İyileştirmeleri (`018`, `021`, `020`, `022`, `017`):** Yatay/döndürülmüş `018`/`021` izleme tablolarında başlık öncesi basınçların kurtarılması, `104.500` / `15.800` gibi 3 ondalıklı nokta değerlerin binlik ayracı olarak yanlış okunmasının önlenmesi, eksik saatlik satırların tamamlanması ve `PA = 0,4` alt bilgi sızıntılarına karşı prob ortalaması koruması eklendi.
- **Kabul Parametreleri & Bölüm Eşleştirme Dayanıklılığı:** `020` (`VpA`, `A`) ve `022` (`ΔT`, `B`, `A`) parametre çıkarımı güçlendirildi (`_(°C)` ve `"su su sıcaklığında"` kalıpları dahil); grafik OCR yazım hataları, `BÖLÜM & -> BÖLÜM 8`, başlangıç/bitiş kotları ve `Hmax` bozuk Hizan aktivite profillerinin `calculation_sheet` olarak sınıflandırılması tamamlandı.

---

### v2.5.1 Öne Çıkanlar
- **100+ Proje Ölçeklenebilirliği & Portföy Tablosu:** Sayfalı proje çekimi (`1000` projeye kadar), sabit/kaydırılabilir sol ray arama ve filtreleri, üstteki **4’lü KPI Triyaj Şeridi** (`Başarısız Kesitli` hızlı filtresi dahil), trafik ışığı proje sağlık rozetleri, UTF-8 BOM CSV dışa aktarma, toplu arşivleme/durum güncelleme (`POST /api/projects/bulk-status`), tek tıkla proje şablon kopyalama ve URL hash filtre senkronu eklendi.
- **Daha Akıllı Gezinme (`Ctrl/⌘ + K` & Oturum Seçici):** Komut Paletine doğrudan proje arama ve geçişi sağlayan **Projeler** grubu eklendi; Üst Çubuk oturum seçicisine arama kutusu ve **Aktif Proje / Diğer Projeler** gruplaması getirildi.
- **021/022 Son 24 Saat, 018 4 Saatlik Isıl Denge & KUR-002 Denetimi:** 24 saati aşan basınç testlerinde `021` ve `022` karşılaştırması ile `B`/`Pt` su referans seçimi son 24 saat penceresine hizalandı; `018` son iki 4 saatlik sıcaklık farkı (`<= 0.5 °C`) ve `KUR-002` çiğlenme noktası denetimi tamamlandı.

---

### v2.5.0 Öne Çıkanlar
- **Sadeleştirilmiş Genel 3D Hat & Kesit Detay Pop-Up Penceresi:** Genel 3D projede kalabalık ekipmanlar gizlendi ve kesite tıklayınca tam ekran destekli **Kesit 3D Detay & Mühendislik Bilgi Kartı** penceresi açılır hale getirildi; `Geçişler` katmanı isteğe bağlı açılıp kapatılabilir.
- **Yarı Saydam Boru, Kesit İçi Pig Akışı & Gerçekçi Kot Ölçeği:** Detay penceresi yarı saydam boru (`Saydam`) ve canlı telemetrili (KP, kot, eğim %, basınç) **Pig Akış Simülasyonu** ile açılır; ince boru çapı, güçlendirilmiş dikey kot rölyefi (`Oto/1×/2×/4×`), rakım kılavuz çizgileri ve RDP profil sadakati + CAD çerçeve sıçrama filtresi eklendi.
- **Çoklu Dosya OCR Tek Tıkla Toplu Proje Kaydı:** Birden fazla test raporu analiz edilirken ilk dosyanın otomatik kayıt penceresinin ekranı kilitlemesi kaldırıldı; **Toplu Analiz Kuyruğu** üzerinden tamamlanan tüm dosya ve bölümler tek tıkla hedef projeye kaydedilir.

---

### v2.4.0 Öne Çıkanlar
- **Test Raporu Çoklu Dosya Ekleme & Toplu Analiz Kuyruğu:** Test Raporu Kontrolü ekranında birden fazla `.xlsx`/`.pdf`/görsel dosya aynı anda yüklenip sıralı kuyrukla analiz edilir; tamamlanan tüm test bölümleri kuyruk kartından seçilip incelenebilir.
- **Excel Test Raporu Okuma Doğruluğu (`8` Düzeltme):** Gece yarısı sonrası saat satırları, `DOLUM R` / `018` / `021` boş hücre ve çoklu sıcaklık probu sütun hizaları, `VERİ` çoklu segment/ölçüm aktarımı, `X60` SMYS (`415 MPa`), `KmS`/`KmE` KP'leri, `ÇİĞLENME NOKTASI` (`KUR-002`) ve boş `(2/2)` şablon filtresi düzeltildi.
- **Didim Revize Paftaları & Taranmış PDF Dolum Logları:** Revize prosedür PDF'lerinden `406.4 mm` çap, `75 bar` tasarım basıncı ve `1-A/1-B`, `2-A/2-B` alt kesit kotları doğru çıkarılır; taranmış PDF dolum tablolarında `"1. Pig Gönderildi"` sıra numarası artık sıcaklık olarak okunmaz.

---

### v2.3.0 Öne Çıkanlar
- **Veri Kaybı & Bayat Rapor Koruması:** Sayısal alanlarda (`NumberField`, segment tablosu) hatalı girişler odaktan çıkınca sessizce geri alınmaz; bölüm değiştirirken kaydedilmemiş değişiklik uyarısı ve PDF/Excel indirmeden önce otomatik kaydetme çalışır.
- **Basınç Testinde `Pilk − Pson` Türetme & İşaret Netliği:** Doğrudan `ΔT` modunda yanıltıcı `Tilk`/`Tson` alanları gizlenir; `Pa` için isteğe bağlı `Pilk − Pson ile türet` modu ve canlı basınç düşüşü/artışı yön etiketi eklendi.
- **WCAG AA Kontrast, CSS Token Bütünlüğü & `<1536px` Canlı Özet:** Şeffaf açılan `⌘K` komut paleti/önizleme çekmecesi ve açık tema uyarı bandı düzeltildi, `--text-faint` kontrastı `≥4.5:1` seviyesine taşındı, `<1536px` ekranlara açılır `Canlı Özet` çekmecesi ve klavye odak iadeli native `<dialog>` desteği eklendi.

---

### v2.2.0 Öne Çıkanlar
- **Daha İsabetli & Hızlı OCR Okuma:** Düşük güvenli taramalarda Otsu adaptif eşikleme + `--psm 6` ikinci geçiş, tablo kenarlığı `|` temizliği, zayıf `vision`/`windows_ocr` sayfalarında Tesseract yedeği, çok sayfalı PDF'lerde paralel OCR ve canlı `Sayfa X / Y` ilerleme çubuğu.
- **Yan Yana Belge Doğrulama:** Alan tablosundaki sayfa numarasına tıklayarak kaynak sayfanın önizlemesini açma (`PagePreviewDrawer`, yakınlaştırma ve `90°` döndürme), filtre çipleri, anlık arama, tek tıkla **"Tüm Önerileri Uygula"** ve klavye kısayolları (`Enter`/`E`, `Space`).
- **Arayüz Ergonomisi (`Ctrl/⌘ + K`):** Tüm sekmeler, 16 BOTAŞ formu ve Test Bölümleri arasında tek tuşla geçiş yapan Komut Paleti, panodan (`Ctrl/⌘+V`) görsel yapıştırma ve Dashboard üzerinden tek tıkla `OCR'dan İçe Aktar`.

---

### v2.1.1 Öne Çıkanlar (`R1–R18` + `OCR-1..4`)
- **Kurumsal Kimlik Doğrulama & İki Kişi Onayı (`R4`):** OIDC PKCE + `HttpOnly` oturum, RBAC rolleri (`operator`/`supervisor`/`admin`) ve oturum finalleştirme / `db-restore` için iki kişi onayı paneli (`ApprovalsCard`).
- **Gelişmiş Doküman & OCR Okuma (`OCR-1..4`):** Sayfa düzeyinde hibrit PDF/OCR, Pillow ön işleme + otomatik `90°`/`270°` yön düzeltme, `pdfplumber` tablo çıkarımı ve inceleme tablosunda tek tıkla ondalık hata önerileri.
- **Süreklilik & Sürüm Güvencesi (`R1–R3`, `R5–R18`):** Kalıcı DB tabanlı OCR worker, form otomatik taslak, LTTB büyük veri grafiği, `axe-core` erişilebilirlik doğrulaması, OpenAPI → TypeScript senkronu ve otomatik yedek kurtarma tatbikatı.

---

### v2.1.0 Temel Yenilikler
### 1. Faz 1–3 Arayüz Sadeleştirmesi
- **Daha Temiz Kabuk & Dashboard:** Üst barlar inceltildi, sol form ağacı varsayılan kapalı hale getirildi ve `Dashboard` 4 katmana indirildi.
- **Sekmeli Sayfalar & Katlanabilir Detaylar:** `Geometri & Saha` (`3` sekme) ve `Raporlar` (`2` sekme) düzenlendi; `Hava Testi` ve `Basınç Testi` sayfalarındaki ikincil bloklar katlanabilir alanlara taşındı; `Projeler` başlık taşması düzeltildi.

### 2. 020 / 022 Kabul Formlarında Bağımsız Program Hesabı
- `Hava İçerik Testi (020)` ve `Basınç Testi (022)` formlarında `A`, `B`, `Vp` ve `PT` değerleri formdan okunan katsayıları yansıtmak yerine `(T, P)` girdilerinden bağımsız hesaplanır.
- Değerlendirme paneli **2a. Okunan Girdi Değerleri** ve **2b. Hesaplanan Değerler** olarak ikiye ayrıldı; taranan form değerleriyle karşılaştırma bulguları (`air_a_match`, `air_vt_match`, `pa_a_match`, `pa_b_match`) eklendi.

### 3. Birleşik Su Özelliği Backendleri (`IAPWS-95` / `IAPWS-IF97 Region 1` / Referans Tabloları)
- `CoolProp EOS` → **`IAPWS-95`**, `Table Interpolation v1` → **`IAPWS-IF97 Region 1`** olarak adlandırıldı.
- `BOTAŞ / Kurumsal Tablo` ve `GAIL Referans Tablosu` hem A hem B katsayıları için doğrudan `Otomatik` backend seçimi altında hesaplama motoru olarak çalıştırılabilir hale getirildi.
