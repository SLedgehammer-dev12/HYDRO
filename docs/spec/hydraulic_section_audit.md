# Spesifikasyon: Çoklu Test Bölümü Hidrolik Kontrolü ve Otomatik Bölümleme (NGTL 5007)

**Standart Referans:** BOTAŞ `4-NGTL 0-GN-P-002-5007 R4` (Hidrostatik Test ve İçten Denetleme Şartnamesi) & ASME B31.8  
**Modüller:**
- `hidrostatik_test/domain/hydraulic_audit.py`
- `hidrostatik_test/domain/section_optimizer.py`
- `hidrostatik_test/services/hydraulic_report_export.py`

## 1. Sabitler ve Birim Konvansiyonları

| Parametre | Değer | Birim | Referans |
|---|---|---|---|
| Yerçekimi ivmesi $g$ | `9.80665` | $\text{m/s}^2$ | NGTL 5007 §5.6 |
| Basınç dönüşümü | `100000.0` | $\text{Pa/bar}$ | SI |
| Lokasyon Sınıfı 1–2 minimum test katsayısı $f_{\min}$ | `1.25` | — | NGTL 5007 §4.2, ASME B31.8 |
| Lokasyon Sınıfı 3–4 minimum test katsayısı $f_{\min}$ | `1.50` | — | NGTL 5007 §4.2, ASME B31.8 |
| Varsayılan maksimum test bölümü uzunluğu $L_{\max}$ | `20000.0` | m | NGTL 5007 |
| Varsayılan maksimum test bölümü hacmi $V_{\max}$ | `12500.0` | $\text{m}^3$ | NGTL 5007 |
| Maksimum sıcaklık prob aralığı | `2500.0` | m | NGTL 5007 §10.4.3 |
| Gömülü uç ofseti | `1.0` | m | NGTL 5007 §10.4.3 |
| Toprak probu yanal mesafesi | `30.0` | cm | NGTL 5007 §10.4.3 |

## 2. Mühendislik Formülleri

1. **Su Yoğunluğu $\rho(T)$:** `hidrostatik_test.domain.water_properties.calculate_water_density` (CoolProp IAPWS-95 öncelikli, analitik Kell/IAPWS polinom yedekli).
2. **Hidrostatik Yük $\Delta P$ (§5.6):**
   $$\Delta P = \frac{\rho(T) \cdot \Delta h \cdot g}{100{,}000} \quad [\text{bar}]$$
3. **Bölüm Basınçları (§4.2):**
   - $P_{\min} = P_d \cdot f_{\min}$ (en yüksek nokta $H_{\max}$'ta)
   - $\Delta P_{\text{span}} = \Delta P(H_{\max} - H_{\min})$
   - $P_{\max} = P_{\min} + \Delta P_{\text{span}}$ (en düşük nokta $H_{\min}$'de)
   - $P_{\text{start}} = P_{\min} + \Delta P(H_{\max} - H_s)$, $P_{\text{end}} = P_{\min} + \Delta P(H_{\max} - H_e)$
4. **Barlow %100 SMYS ve Çevresel Gerilme (Hoop Stress):**
   - $P_{100\%\text{SMYS}} = \left(\frac{2 \cdot \text{SMYS}_{\text{MPa}} \cdot t_{\text{mm}}}{D_{\text{mm}}}\right) \times 10 \quad [\text{bar}]$
   - $P_{\text{allow}} = \max\!\left(P_{100\%\text{SMYS}} \cdot \frac{\%\text{SMYS}_{\text{limit}}}{100} - P_{\text{margin}},\ 0\right)$
   - $\sigma_{\text{hoop}} = \frac{P \cdot D}{2 \cdot t \cdot 10} \quad [\text{MPa}]$
   - **Muhafazakâr Kontrol (`local_smys_check=False`):** Bölüm içindeki en zayıf et kalınlığı segmenti, bölümün en yüksek basıncı $P_{\max}$ ile kıyaslanır.
   - **Yerel KP Kontrolü (`local_smys_check=True`):** Her profil noktası ve WT geçiş sınırında yerel basınç $P_{\text{loc}}(\text{KP})$ yerel WT segmentinin $P_{\text{allow}}$ değeri ile kıyaslanır.
5. **İç Su Hacmi (Parçalı Çoklu-WT):**
   $$D_i = \frac{D - 2t}{1000}, \quad V = \sum_i \frac{\pi}{4} D_{i}^2 L_i \quad [\text{m}^3]$$
6. **Genişletilmiş Saha Parametreleri (§5.5, §6, §13, §14.2, §15.2):**
   - Test Başlığı Derecesi (§6): $P_{\text{header}} = 1.33 \times P_{\max}\ [\text{bar}]$
   - Basınçlandırma Hacmi (§13): $V_p = \sum_i \left(\left(\frac{0.884 r_i}{t_i} + A\right) \times 10^{-6}\right) V_i \cdot 1.02 \quad [\text{m}^3/\text{bar}]$
   - Basınç-Sıcaklık Hassasiyeti (§15.2): $\frac{dP}{dT} = \frac{B}{\overline{\text{pipe\_term}} + A} \quad [\text{bar}/^\circ\text{C}]$
   - %0.2 Akma Ofset Hacmi (§14.2): $V_{0.2\%} = 0.002 \cdot V_{\text{total}} \quad [\text{m}^3]$
   - Kaskad Su Yeniden Kullanımı (ardışık bölümler arası boşluk $\le 50\text{ m}$): $V_{\text{cascade}} = 0.8 \sum \min(V_k, V_{k+1})$, $V_{\text{net}} = \max(\sum V_k - V_{\text{cascade}}, \max_k V_k)$.

## 3. Kabul Kriterleri

Bir test bölümü `feasible = True` (UYGUN) sayılması için **üç koşulu birden** sağlamalıdır:
1. `within_length_limit`: $L \le L_{\max}$
2. `within_volume_limit`: $V \le V_{\max}$
3. `within_pressure_limit`: Muhafazakâr modda $P_{\max} \le P_{\text{allow}}$; yerel modda her KP'de $P_{\text{loc}}(\text{KP}) \le P_{\text{allow}}(\text{KP})$.

## 4. Otomatik Bölümleme (DP Optimizer)

- Zorunlu sınırlar: başlangıç/bitiş KP, kilitli KP'ler (`locked_split_kps`), istasyonlar (`split_at_stations`), isteğe bağlı WT/sınıf değişimleri (`split_on_wt_change`, `split_on_class_change`), isteğe bağlı ön-test geçiş izolasyonu (`isolate_crossings_as_pretest`).
- Yasak başlık bölgeleri: geçişler $\pm \text{crossing\_buffer\_m}$.
- Amaç fonksiyonu (leksikografik minimum): `(bölüm_sayısı, toplam_sınır_cezası)`; sınır cezası su kaynağı uzaklığı, dik eğim ($>\%12$), yatay kurp içi ve kısa parça ($<200\text{ m}$) cezalarını içerir.
