# Megazeka-SVG Masaüstü Uygulaması (v0.1.0-beta)

> **Beta: model hedefe ulaşamadı.** Rengi ve konumu buluyor, biçimi her zaman tutturamıyor.
>
> - 50 test görselinde ön plan IoU 0,30; kalp ovale dönüşebiliyor, ok üçgen olabiliyor.
> - Model projesine daha fazla kaynak ayırmıyoruz. Uygulamayı ve modeli olduğu gibi paylaşıyoruz; geliştirmek isteyen için kod ve hazır bir eğitim planı [`pandakingpunc/megazeka-svg`](https://github.com/pandakingpunc/megazeka-svg) deposunda.

Görselleri (PNG, JPG, WebP) yerel bilgisayarınızda temiz `128×128` `<svg>` vektör koduna dönüştüren Windows masaüstü uygulamasıdır. Tüm çıkarım bilgisayarınızda yerel `llama.cpp` motoruyla çalışır; görselleriniz hiçbir sunucuya gönderilmez.

- **Ana özellik — Görselden SVG:** Sürükle-bırak, dosya seçme veya panodan yapıştırma (`Ctrl+V`) ile görselinizi verin; akışlı SVG çıktısını yan yana önizleyip kopyalayın veya `.svg` olarak kaydedin.
- **Beta özellik — Yazıdan SVG:** Varsayılan olarak kapalıdır. **Ayarlar → Beta özellikleri** seçeneği açıldığında etkinleşir; kısa Türkçe veya İngilizce açıklamalardan basit şekiller üretir.
- **Model deposu (GGUF + mmproj):** [`pandakingpunc/megazeka-svg-GGUF`](https://huggingface.co/pandakingpunc/megazeka-svg-GGUF)
- **Eğitim ve değerlendirme deposu:** [`pandakingpunc/megazeka-svg`](https://github.com/pandakingpunc/megazeka-svg)

![Görselden SVG ana ekranı](docs/ana-ekran-gorsel.png)

## Nasıl Çalışır?

1. **İlk açılış (Otomatik donanım algılama ve kurulum):**
   Uygulama ilk açılışta ekran kartı belleğini (`nvidia-smi` veya Windows DXGI; ekran kartı yoksa sistem RAM'i) algılar ve model + `mmproj` (0,92 GiB) + bağlam (~1 GiB) payını bırakarak sığan en yüksek kaliteyi otomatik seçer:
   - **≥ 12 GB VRAM:** `Q8_0` (7,45 GiB) + `mmproj` (0,92 GiB)
   - **8 GB VRAM:** `Q5_K_M` (5,36 GiB) + `mmproj` (0,92 GiB) — ör. `8 GB ekran kartı bulundu → Q5_K_M`
   - **4–6 GB VRAM:** `Q4_K_M` (4,97 GiB) + kısmi GPU katmanı
   - **GPU yok / yetersiz:** `Q4_K_M` (4,97 GiB) + CPU
   - **Çıkarım motoru:** `llama.cpp` `b13171` Windows Vulkan derlemesi (39 MB; NVIDIA, AMD ve Intel GPU'larda çalışır, Ayarlar'dan CUDA 12.4 seçilebilir).
   - Tüm dosyalar `%LOCALAPPDATA%\MegazekaSVG\` altına iner, yarıda kalan indirmeler kaldığı yerden devam eder ve **SHA-256** ile doğrulanır.
2. **Görsel ön işleme ve akışlı üretim:**
   Yüklenen görsel, modelin eğitimde gördüğü `128×128` beyaz zeminli RGB kareye getirilir. Üretim `llama-server` üzerinden akışla yapılır; **döngü kesici ve onarım** (`dongu_kesici.py`) akış sırasında olası tekrar döngülerini kesip yarım kalan `<svg>` etiketini onarır.
3. **SVG güvenliği:**
   Önizlemeden önce üretilen SVG kesin XML ayrıştırmasından geçirilir; `<script>`, `<foreignObject>`, `<iframe>`, `<image>`, `href`, `xlink:href`, `on*` olay işleyicileri ve dış bağlantılar (`http:`, `https:`, `javascript:`, `url(...)`) temizlenir.

## Beta: Yazıdan SVG

![Yazıdan SVG (Beta) sekmesi](docs/beta-metin.png)

Yazıdan SVG sekmesi varsayılan olarak gizlidir. **Ayarlar → Beta özellikleri** onay kutusuyla açılabilir. v1.2 modeli metin→SVG ölçümünde taban Gemma 4 E4B'nin gerisindedir (CLIP-B/32 `0,267` vs `0,288`); çıktılar basit şekillerle sınırlıdır ve tutarsız olabilir.

### Gerçek Uçtan Uca Örnekler (RTX 4060 8 GB, Q5_K_M, Vulkan)

![Uçtan uca 3 görsel ve 3 yazı örneği](docs/uc-uca-ornekler.png)

## Kurulum ve Çalıştırma

### Hazır Windows Paketi
[Sürümler (Releases)](https://github.com/pandakingpunc/megazeka-svg-app/releases) sayfasından Windows paketini (`MegazekaSVG-0.1.0-beta-win64.zip`) indirip açın ve `MegazekaSVG.exe` dosyasını çalıştırın. Modeller pakete dahil değildir; ilk açılışta otomatik indirilir.

> Exe imzasız olduğu için Windows SmartScreen uyarı verebilir: **Ek bilgi → Yine de çalıştır**.

### Kaynaktan Çalıştırma (Geliştirici)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m megazeka_svg_app            # Masaüstü arayüzü
.venv\Scripts\python -m megazeka_svg_app --kurulum  # Yalnız kurulum indirmeleri
.venv\Scripts\python -m megazeka_svg_app --gorsel ornek.png --gguf yol\model.gguf --mmproj yol\mmproj.gguf --cikti cikti.svg
.venv\Scripts\pytest -v                             # Ağsız birim testleri
```

### PyInstaller ile Windows Paketi Oluşturma

```powershell
.venv\Scripts\pyinstaller --noconfirm --distpath dist --workpath build paket\megazeka-svg.spec
```

Çıktı `dist/MegazekaSVG/` altında tek klasör (`onedir`) olarak oluşur (~192 MB, model dosyaları hariç).

## Sınırlamalar

- **Yalnız basit `<path>` vektörleri:** Model `128×128` tuvalde en fazla ~16 `<path>` ile eğitilmiştir; fotoğrafları, gradyanlı illüstrasyonları veya metin içeren görselleri birebir vektörleştiremez.
- **Yazıdan SVG (Beta):** Deneyseldir; karmaşık nesnelerde sonuçlar tanınmayabilir veya basit kalabilir.
- **İlk istek ısınması:** Vulkan gölgelendiricilerinin ilk derlenmesi nedeniyle ilk üretim birkaç saniye daha uzun sürebilir (sonraki üretimler RTX 4060'ta ~47–50 token/sn).
- **Kod imzalama yok:** Windows SmartScreen uyarısı gösterebilir.

## Lisans

Bu uygulama [MIT Lisansı](LICENSE) altındadır — © 2026 Mustafa Karatüm ([`pandakingpunc`](https://github.com/pandakingpunc)).
İndirilen bileşenler kendi lisanslarıyla kullanılır: `llama.cpp` (MIT), Megazeka-SVG v1.2 GGUF ağırlıkları (Apache 2.0, taban `google/gemma-4-E4B-it`).

---

## English Summary

**Megazeka-SVG Desktop App (v0.1.0-beta)** is a beta: the model gets colours and positions right but often misses the shape (foreground IoU 0.30 on 50 test images), and we are not developing it further. It is a local Windows desktop application (Python + PySide6 + `llama.cpp`) for converting images (PNG, JPG, WebP) into clean `128×128` `<path>`-only SVGs completely offline.

- **Auto quantization selection:** Detects GPU VRAM (`nvidia-smi` / Windows DXGI, or system RAM fallback) and downloads the highest-quality quantization that fits (`Q8_0` for ≥12 GB, `Q5_K_M` for 8 GB, `Q4_K_M` for ≤6 GB / CPU) plus `mmproj` from [`pandakingpunc/megazeka-svg-GGUF`](https://huggingface.co/pandakingpunc/megazeka-svg-GGUF) with SHA-256 verification.
- **Streaming + loop-breaker + SVG sanitizer:** Streams tokens from `llama-server`, detects and repairs repetition loops live, and strips scripts, `href`, and external links before previewing.
- **Beta Text-to-SVG:** Disabled by default; enable in Settings → Beta features. Results are simple and may be inconsistent (v1.2 trails base Gemma 4 E4B on text-to-SVG CLIP).
- **License:** MIT (app code) / Apache 2.0 (model weights). Author: Mustafa Karatüm (`pandakingpunc`).
