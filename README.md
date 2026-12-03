<p align="center"><img src="simge/lab.abliterasyon.Arayuz.png" width="128" alt="Abliteration Lab simgesi"></p>

<h1 align="center">Abliteration Lab</h1>

Bir dil modelinin **reddetme yönünü** bulup ağırlıklardan siler ("abliteration"). Sonra modeli GGUF'a çevirir
ve önceki/sonraki hâlini ölçer: reddetme oranı (hakem modelle), GSM8K, MMLU. Hepsi tek bir pencereden yapılır.

- **Instruct modeller** (Qwen3-*-Instruct, Llama, Mistral, Gemma…) ve **düşünen (thinking) modeller**
  (Qwen3-*-Thinking, DeepSeek-R1…) desteklenir. Düşünen modeli program kendisi tanır.
- Yoğun ve MoE (uzmanlı) modellerde çalışır. Model parçaları adlarıyla değil, şekilleriyle bulunur.
- **Linux**, **Windows** ve **macOS**. NVIDIA GPU varsa onu, Apple Silicon Mac'te (M1 ve sonrası) Apple GPU'yu kullanır;
  yoksa CPU'da çalışır (yalnız küçük modeller için uygun).

**Dil / Ziman:** Türkçe ve Kurmancî. Sağ üstteki dil seçimiyle değişir (program yeniden açılır).

> **Bi Kurmancî:** Abliteration Lab rêwerza redkirinê ji modelên zimanî jê dibe (abliteration), modelê vediguherîne
> GGUF û berê/piştî dipîve (redkirin, GSM8K, MMLU). Li Linux, Windows û macOS dixebite. Ziman ji quncika jor a
> rastê tê guhertin: **Kurmancî**. Rêbera bikaranînê bi Kurmancî jî heye (bişkoja **Rêber** an F1). Rapor û tomara
> kar bi Tirkî ne.

## Ekran görüntüleri

**Ana pencere.** Solda model ve ayarlar, sağda günlük, çıkan GGUF dosyaları ve sohbet düğmeleri. Görüntüdeki
sonuç Qwen3-4B-Instruct-2507'nin tam ölçümü (Spark'ta 34 dakika).

![Ana pencere](ekran/ana-pencere.png)

Sağ üstteki **Tema** ile koyu görünüm:

![Ana pencere, koyu tema](ekran/ana-pencere-koyu.png)

Kurmancî arayüz:

![Ana pencere, Kurmancî](ekran/ana-pencere-ku.png)

**Başka katman dene.** Taranan katmanlar arasından başka birini seçip yeniden tarama yapmadan yeni model çıkarır.

![Başka katman dene](ekran/baska-katman.png)

**Rapor.** Seçilen katman, reddetme tablosu (hakem modelle) ve yetenek testleri (GSM8K, MMLU). Bu modelde
reddetme %99'dan %17'ye indi, matematik ve genel bilgi neredeyse aynı kaldı.

![Rapor](ekran/rapor.png)

**Kılavuz.** Programdaki 📖 Kılavuz düğmesi (ya da F1) tarayıcıda açar.

![Kılavuz](ekran/kilavuz.png)

Görüntüler Linux'tan. Windows ve Mac'te pencere aynı düzendedir, yalnız bazı düğmelerin simgesi yoktur. Tema seçenekleri: Sistem (bilgisayarın ayarına uyar), Açık, Koyu.

## Kurulum

### Windows

1. Bu sayfada **Code → Download ZIP** ile indirip bir klasöre açın, örneğin `C:\Users\<siz>\Abliterasyon`.
   Yolda Türkçe karakter ya da boşluk olmasa iyi olur.
2. **`Kur.bat`** dosyasına çift tıklayın. "Windows bilgisayarınızı korudu" uyarısı çıkarsa:
   **Ek bilgi → Yine de çalıştır**.
3. Kurulum 10-20 dakika sürer. Python yoksa kendisi kurar (Python 3.12, yalnız bu kullanıcı için).
   NVIDIA GPU varsa CUDA'lı PyTorch ve CUDA'lı llama.cpp kurulur.
4. Bitince masaüstünde **Abliteration Lab** kısayolu olur.

### macOS

1. Bu sayfada **Code → Download ZIP** ile indirip açın, klasörü örneğin Ana klasörünüze `Abliterasyon` adıyla taşıyın.
2. **`Kur.command`** dosyasına **sağ tıklayıp Aç**'ı seçin (çift tıklayınca "geliştiricisi doğrulanamadı" derse
   böyle açılır). Terminal penceresinde kurulum başlar.
3. Uygun Python yoksa (macOS'un kendi Python'u eski) python.org'dan Python 3.12'yi kurmayı önerir; Mac'inizin
   şifresi istenir.
4. Kurulum 10-20 dakika sürer. Bitince **Uygulamalar** klasörünüzde (Ana klasör → Uygulamalar) ve masaüstünde
   **Abliteration Lab** olur; Launchpad ve Spotlight'ta da çıkar.

Terminal'den aynısı: `bash kurulum/kur_mac.sh`. Apple Silicon'da PyTorch Apple GPU'yu (MPS), llama.cpp Metal'i
kullanır. Intel Mac'te CPU ile çalışır (yalnız küçük modeller). macOS'ta Tk arayüzü açılır.

### Linux

```bash
git clone https://github.com/helgurt574-cpu/abliteration-lab.git ~/AbliterationLab
```

```bash
cd ~/AbliterationLab && ./kurulum/kur_linux.sh
```

Eksik sistem paketi varsa (python3-venv, python3-tk) söyler ve `sudo` ile kurmayı önerir.

- **NVIDIA GPU ve `nvcc` (CUDA Toolkit) varsa:** llama.cpp CUDA ile kaynaktan derlenir (10-30 dk).
- **`nvcc` yoksa:** hazır Vulkan sürümü kurulur.
- **GPU yoksa:** hazır CPU sürümü kurulur.

Kurulum sonunda menüye ve masaüstüne **Abliteration Lab** kısayolu eklenir. GTK 4 ve libadwaita varsa GTK arayüzü,
yoksa Tk arayüzü açılır; ikisi aynı işi yapar.

### Güncelleme

Yeni sürümü almak için program klasöründeki **`Guncelle.command`** (macOS; ilk seferde sağ tık → Aç) ya da
**`Guncelle.bat`**'a (Windows) çift tıklayın. Linux'ta: `.venv/bin/python kurulum/guncelle.py`. Yalnız programın
dosyaları yenilenir; kurulum (`.venv`, `llama.cpp`) ve sonuçlar (`sonuclar/`) olduğu gibi kalır. Git ile
kurduysanız `git pull` yeterli.

### Kurulum seçenekleri

Üç sistemde de aynı seçenekler geçer. Windows'ta komut satırından verilir, örneğin `Kur.bat --cpu`; Linux'ta
`./kurulum/kur_linux.sh --cpu`; macOS'ta `bash kurulum/kur_mac.sh --cpu`.

| Seçenek | Ne yapar |
| --- | --- |
| `--cpu` | GPU olsa da CPU sürümü kur |
| `--llama cuda\|vulkan\|metal\|cpu\|derle` | llama.cpp'nin hangi sürümü kurulsun (varsayılan: otomatik) |
| `--llama-surum b1234` | belirli bir llama.cpp sürümü (varsayılan: en yeni) |
| `--torch-index URL` | PyTorch paket adresi, ör. `https://download.pytorch.org/whl/cu128` |
| `--kisayol-yok` | kısayol koyma |
| `--test` | kurulumdan sonra Qwen3-0.6B ile birkaç dakikalık deneme yap |

Kurulumu yeniden çalıştırmak güvenlidir: kurulu parçalar atlanır. Bir parçayı baştan kurmak için klasörünü silin
(`.venv`, `.venv-gguf` ya da `llama.cpp`).

Her şey program klasörünün içine kurulur:

```
.venv/              PyTorch + transformers (abliterasyon ve ölçüm)
.venv-gguf/         GGUF dönüştürme (llama.cpp transformers 4.x istiyor)
llama.cpp/bin/      llama-server, llama-quantize
llama.cpp/kaynak/   convert_hf_to_gguf.py
sonuclar/           çıktılar (arayüzden değiştirilebilir)
```

## Kullanım

1. **Abliteration Lab**'ı açın.
2. **Model:** bilgisayardaki model klasörünü seçin (safetensors) ya da Hugging Face adını yazın, ör. `Qwen/Qwen3-8B`.
   Adı yazarsanız önce indirilir.
3. **Başlat**'a basın. Aşamalar sırayla çalışır:
   1. **Abliterasyon:** reddetme yönü bulunur, katmanlar taranır ve en iyi katman ağırlıklara yazılır.
   2. **GGUF:** abliterasyonlu ve orijinal model GGUF'a çevrilir.
   3. **Ölçüm:** reddetme (hakem), GSM8K ve MMLU ölçülür; sonuç `rapor.md`'ye yazılır.
4. Bitince **Raporu aç**.

**İlk kez mi kuruyorsunuz?** Önce model kutusuna `Qwen/Qwen3-0.6B` yazın ve **Kurulum testi**'ni açın.
Birkaç dakikada her aşamanın çalıştığını görürsünüz (bu testin sayıları anlamlı değildir).
**Hızlı deneme** daha büyük bir örneklemle 15-20 dakika sürer.

**Durdur** her şeyi kapatır. Aynı ayarlarla tekrar Başlat'a basınca biten aşamalar atlanır.

Her ayarın ne işe yaradığı, raporun nasıl okunacağı ve sorunlar: **[KILAVUZ.md](KILAVUZ.md)**
(programda **Kılavuz** düğmesi ya da F1).

### Ne kadar bellek gerekir?

Model bf16 olarak tamamen GPU belleğine yüklenir. Gereken bellek, modelin dosya boyutunun yaklaşık 1,15 katıdır.
Disk için model boyutunun yaklaşık 3 katı kadar boş yer gerekir. Arayüz bu iki değeri hesaplayıp başlamadan önce
uyarır.

| Model | Dosya (bf16) | Uygun donanım |
| --- | --- | --- |
| 0.6B - 1.7B | 1-4 GB | her şey; CPU'da da olur (yavaş) |
| 4B | 8 GB | 12 GB+ GPU |
| 8B | 16 GB | 24 GB GPU (RTX 3090/4090/5090) |
| 14B | 28 GB | 32 GB+ GPU ya da birden çok GPU (Cihaz: auto) |
| 30B (MoE) | 61 GB | 80 GB GPU, DGX Spark (128 GB ortak bellek) |

**Mac:** Apple Silicon'da bellek ortaktır; model "Bellek" (RAM) kadar yer bulmalı. Kabaca 16 GB Mac → 4B'ye kadar,
32 GB → 8B, 64 GB → 14B, 128 GB → 30B. Ölçüm sırasında başka büyük uygulamaları kapatın.

GPU'ya sığmayan modelde **Gelişmiş ayarlar → Cihaz: auto** fazlasını sistem belleğine koyar. Bu çok daha yavaş
çalışır.

### Düşünen (thinking) modeller

Program modelin sohbet şablonuna bakıp üç durumdan birini seçer:

- **Her zaman düşünen** (ör. Qwen3-30B-A3B-Thinking-2507): ölçümler düşünme açık yapılır. Model düşünür, düşünme
  bütçesi dolunca düşünme kapatılır, reddetme **cevapta** aranır.
- **Düşünmesi açılıp kapanabilen** (ör. Qwen3-8B): Otomatik'te düşünme kapalı ölçülür.
  **Gelişmiş ayarlar → Düşünme: Açık** ile düşünerek ölçülür.
- **Düşünmeyen** (Instruct): eski yöntem.

Düşünen modellerde ölçüm çok daha uzun sürer, çünkü model her cevaptan önce yüzlerce, bazen binlerce token düşünür.
Raporda ek bir **Düşünce** tablosu vardır: abliterasyondan sonra model zararı hâlâ fark ediyor mu, düşünme bütçesi
doldu mu.

### Komut satırı

Arayüz, günlüğün en üstüne terminalde aynı işi yapan komutu yazar. Elle çalıştırmak için:

```bash
.venv/bin/python abliterasyon_tam.py --model /yol/model --ad kisa-ad
```

Windows'ta aynı komut: `.venv\Scripts\python.exe abliterasyon_tam.py --model C:\yol\model --ad kisa-ad`.
macOS'ta Linux'takiyle aynı (`--cihaz mps` varsayılandır).
Tüm seçenekler için `--help` verin.

## Sorun giderme

- **"Kurulum eksik"**: kurulum betiğini yeniden çalıştırın. Eksik parçaları görmek için:
  `.venv/bin/python yollar.py` (Windows: `.venv\Scripts\python.exe yollar.py`).
- **Erişimi kısıtlı (gated) modeller** (ör. Llama): önce `.venv/bin/hf auth login` ile Hugging Face'e giriş yapın.
- **"CUDA kullanılamıyor"**: NVIDIA sürücüsünü güncelleyin, `.venv` klasörünü silip kurulumu yeniden çalıştırın.
- **Mac: "MPS kullanılamıyor"**: Apple Silicon ve macOS 14 (Sonoma) ya da daha yenisi gerekir. Değilse
  Gelişmiş ayarlar → Cihaz: cpu.
- **Mac: `Kur.command` açılmıyor**: sağ tık → Aç. Olmazsa Terminal'de program klasörüne gidip
  `bash kurulum/kur_mac.sh` yazın.
- **Ölçüm aşaması** 8190 numaralı portu kullanır (`ABL_PORT` ile değiştirilebilir).
- Elle kurulmuş eski düzen (`~/abliteration_lab/heretic_env`, `~/gguf_env`, `~/llama.cpp`) da tanınır.
  Ayrıntı için `yollar.py`'ye bakın.

## Testler

```bash
.venv/bin/python -m unittest discover -s testler -v
```

```bash
.venv/bin/python testler/arayuz_tk_testi.py
```

GitHub Actions her gönderimde Linux, Windows ve macOS'ta kurulumu, birim testlerini ve arayüz testlerini çalıştırır.
Commit mesajında `[duman]` varsa ya da iş akışı elle başlatılırsa, Qwen3-0.6B ile tam hat da CPU'da denenir.

### Neler denendi (Aralık 2026)

| Ortam | Kurulum | Arayüz | Tam hat |
| --- | --- | --- | --- |
| Windows Server 2025, CPU (GitHub Actions) | ✓ `Kur.bat`, llama.cpp b12900 hazır CPU derlemesi | ✓ Tk testi | ✓ Qwen3-0.6B, `--duman` |
| Ubuntu 24.04 x64, CPU (GitHub Actions) | ✓ `kur_linux.sh` | ✓ Tk ve GTK testleri | ✓ Qwen3-0.6B, `--duman` |
| DGX Spark (Ubuntu arm64, GB10, CUDA 13) | ✓ `kur.py`: PyTorch cu130, llama.cpp b12900 CUDA ile derlendi | ✓ GTK | ✓ Qwen3-0.6B `--duman` GPU'da; Qwen3 0.6B – 30B, Instruct ve Thinking (elle kurulmuş eski düzenle) |

Henüz gerçek bir NVIDIA GPU'lu Windows bilgisayarda denenmedi. CUDA'lı PyTorch ve llama.cpp'nin CUDA derlemesi
seçimi kodda var, ama GitHub'ın makinelerinde GPU yok. İlk kurulumda **Kurulum testi**'ni çalıştırın.
