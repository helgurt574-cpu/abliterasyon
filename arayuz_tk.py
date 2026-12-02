#!/usr/bin/env python3
"""Abliterasyon Lab: Windows (ve GTK'sız Linux) için masaüstü arayüzü (Tkinter).

    Windows:  .venv\\Scripts\\pythonw.exe arayuz_tk.py     (kurulum masaüstüne kısayol koyar)
    Linux:    .venv/bin/python arayuz_tk.py

GTK arayüzüyle (abliterasyon_arayuz.py) aynı işi yapar: modeli ve çıktı klasörünü seçersin, Başlat'a basarsın;
terminaldeki komutun aynısı arka planda çalışır, çıktısı canlı görünür ve <çıktı>/<ad>/arayuz.log'a yazılır.
Durdur her şeyi (llama-server dahil) kapatır; aynı ayarlarla tekrar Başlat'a basınca biten aşamalar atlanır.
"""
from __future__ import annotations

import os
import queue
import re
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ortak  # noqa: E402
import yollar  # noqa: E402
from ortak import ASAMALAR, CIHAZLAR, DUSUNMELER, HF_ADI, QUANTLAR, kisa_ad  # noqa: E402

UYGULAMA_GGUF = yollar.sohbet_gguf()
VARSAYILAN_CIKTI = yollar.sonuclar()


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Abliterasyon Lab")
        self.geometry("1250x820")
        self.minsize(900, 600)
        stil = ttk.Style(self)
        if "vista" in stil.theme_names():
            stil.theme_use("vista")
        elif "clam" in stil.theme_names():
            stil.theme_use("clam")
        stil.configure("Baslik.TLabel", font=("TkDefaultFont", 13, "bold"))
        stil.configure("Soluk.TLabel", foreground="#666")
        stil.configure("Basla.TButton", font=("TkDefaultFont", 11, "bold"))

        self.kuyruk: queue.Queue = queue.Queue()
        self.is_ = None
        self.bilgi = None
        self.ad_elle = False
        self.baslangic = 0.0
        self.log_dosya = None
        self.cikti_ad = None
        self.okuyucu = ortak.DurumOkuyucu()
        self.cr = False
        self._zamanlayici = None
        ayar = ortak.ayar_oku()

        govde = ttk.PanedWindow(self, orient="horizontal")
        govde.pack(fill="both", expand=True)
        sol = ttk.Frame(govde, padding=14)
        sag = ttk.Frame(govde, padding=(6, 14, 14, 14))
        govde.add(sol, weight=0)
        govde.add(sag, weight=1)

        # ---------------- sol: ayarlar
        self.v_model = tk.StringVar(value=ayar.get("model", ""))
        self.v_ad = tk.StringVar(value=ayar.get("ad", ""))
        self.v_cikti = tk.StringVar(value=ayar.get("cikti", str(VARSAYILAN_CIKTI)))
        self.v_uyg = tk.BooleanVar(value=bool(UYGULAMA_GGUF) and ayar.get("uyg_gguf", True))
        self.v_asama = tk.StringVar(value=next((a[1] for a in ASAMALAR if a[0] == ayar.get("asama")), ASAMALAR[0][1]))
        self.v_hizli = tk.BooleanVar(value=False)
        self.v_duman = tk.BooleanVar(value=False)
        self.v_katman = tk.IntVar(value=0)
        self.v_kl = tk.DoubleVar(value=ayar.get("kl", 0.2))
        self.v_quant = tk.StringVar(value=ayar.get("quant", "Q8_0") if ayar.get("quant") in QUANTLAR else "Q8_0")
        self.v_cihaz = tk.StringVar(value=ayar.get("cihaz") if ayar.get("cihaz") in CIHAZLAR
                                    else ortak.varsayilan_cihaz())
        self.v_dusunme = tk.StringVar(value=next((d[1] for d in DUSUNMELER if d[0] == ayar.get("dusunme")),
                                                 DUSUNMELER[0][1]))
        if self.v_ad.get():
            self.ad_elle = True

        g1 = ttk.LabelFrame(sol, text="Model", padding=10)
        g1.pack(fill="x")
        ttk.Label(g1, text="Model klasörü (safetensors) ya da Hugging Face adı, ör. Qwen/Qwen3-8B",
                  style="Soluk.TLabel", wraplength=430).pack(anchor="w")
        satir = ttk.Frame(g1)
        satir.pack(fill="x", pady=(4, 6))
        e = ttk.Entry(satir, textvariable=self.v_model)
        e.pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text="Klasör…", command=self._model_sec).pack(side="left", padx=(6, 0))
        self.l_bilgi = ttk.Label(g1, text="—", wraplength=430, justify="left")
        self.l_bilgi.pack(anchor="w", fill="x")

        g2 = ttk.LabelFrame(sol, text="Çıktı", padding=10)
        g2.pack(fill="x", pady=(12, 0))
        ttk.Label(g2, text="Kısa ad (klasör ve GGUF adları)").pack(anchor="w")
        e_ad = ttk.Entry(g2, textvariable=self.v_ad)
        e_ad.pack(fill="x", pady=(2, 6))
        e_ad.bind("<KeyRelease>", lambda *_: setattr(self, "ad_elle", bool(self.v_ad.get())))
        ttk.Label(g2, text="Çıktıların kaydedileceği klasör").pack(anchor="w")
        satir = ttk.Frame(g2)
        satir.pack(fill="x", pady=(2, 0))
        ttk.Entry(satir, textvariable=self.v_cikti).pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text="Klasör…", command=self._cikti_sec).pack(side="left", padx=(6, 0))
        if UYGULAMA_GGUF:
            ttk.Checkbutton(g2, text=f"GGUF'ları sohbet uygulamasının listesine koy ({UYGULAMA_GGUF})",
                            variable=self.v_uyg).pack(anchor="w", pady=(6, 0))

        g3 = ttk.LabelFrame(sol, text="İş", padding=10)
        g3.pack(fill="x", pady=(12, 0))
        ttk.Label(g3, text="Ne yapılsın?").pack(anchor="w")
        ttk.Combobox(g3, textvariable=self.v_asama, values=[a[1] for a in ASAMALAR], state="readonly").pack(
            fill="x", pady=(2, 6))
        ttk.Checkbutton(g3, text="Hızlı deneme (küçük örneklem, ~15–20 dk; 'ad-hizli' olarak ayrı kaydedilir)",
                        variable=self.v_hizli, command=lambda: self.v_hizli.get() and self.v_duman.set(False)
                        ).pack(anchor="w")
        ttk.Checkbutton(g3, text="Kurulum testi (birkaç dakika; yalnız kurulumun çalıştığını gösterir)",
                        variable=self.v_duman, command=lambda: self.v_duman.get() and self.v_hizli.set(False)
                        ).pack(anchor="w")

        self.v_gelismis = tk.BooleanVar(value=False)
        ttk.Checkbutton(g3, text="Gelişmiş ayarları göster", variable=self.v_gelismis,
                        command=self._gelismis_goster).pack(anchor="w", pady=(8, 0))
        self.f_gelismis = ttk.Frame(g3, padding=(18, 4, 0, 0))
        izgara = [("Katman (0 = otomatik tara, önerilen)", ttk.Spinbox(self.f_gelismis, from_=0, to=256, width=8,
                                                                       textvariable=self.v_katman)),
                  ("KL sınırı (izin verilen en büyük yan zarar)",
                   ttk.Spinbox(self.f_gelismis, from_=0.05, to=3.0, increment=0.05, width=8, textvariable=self.v_kl,
                               format="%.2f")),
                  ("GGUF türü (Q8_0 en kaliteli, Q4_K_M en küçük)",
                   ttk.Combobox(self.f_gelismis, textvariable=self.v_quant, values=QUANTLAR, state="readonly",
                                width=10)),
                  ("Cihaz", ttk.Combobox(self.f_gelismis, textvariable=self.v_cihaz, values=CIHAZLAR,
                                         state="readonly", width=10)),
                  ("Düşünme (thinking modeller)",
                   ttk.Combobox(self.f_gelismis, textvariable=self.v_dusunme, values=[d[1] for d in DUSUNMELER],
                                state="readonly", width=24))]
        for i, (etiket, w) in enumerate(izgara):
            ttk.Label(self.f_gelismis, text=etiket).grid(row=i, column=0, sticky="w", pady=2)
            w.grid(row=i, column=1, sticky="w", padx=(8, 0), pady=2)

        g4 = ttk.LabelFrame(sol, text="Bellek ve disk", padding=10)
        g4.pack(fill="x", pady=(12, 0))
        self.l_kaynak = ttk.Label(g4, text="—", wraplength=430, justify="left")
        self.l_kaynak.pack(anchor="w", fill="x")

        dugmeler = ttk.Frame(sol)
        dugmeler.pack(side="bottom", fill="x", pady=(14, 0))
        self.b_baslat = ttk.Button(dugmeler, text="Başlat", style="Basla.TButton", command=self._baslat_kontrol)
        self.b_baslat.pack(side="left", fill="x", expand=True, ipady=6)
        self.b_durdur = ttk.Button(dugmeler, text="Durdur", state="disabled", command=self._durdur)
        self.b_durdur.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=6)

        # ---------------- sağ: durum + günlük
        ust = ttk.Frame(sag)
        ust.pack(fill="x")
        self.l_durum = ttk.Label(ust, text="Hazır. Modeli seç, Başlat'a bas.", style="Baslik.TLabel")
        self.l_durum.pack(side="left", fill="x", expand=True)
        self.l_sure = ttk.Label(ust, text="", style="Soluk.TLabel")
        self.l_sure.pack(side="right")
        self.l_ilerleme = ttk.Label(sag, text="", style="Soluk.TLabel")
        self.l_ilerleme.pack(fill="x", pady=(2, 6))

        cerceve = ttk.Frame(sag)
        cerceve.pack(fill="both", expand=True)
        yazi = "Consolas" if ortak.WINDOWS else "Menlo" if ortak.MAC else "Monospace"
        self.t_log = tk.Text(cerceve, wrap="char", font=(yazi, 10), state="disabled", padx=10, pady=8,
                             relief="flat", borderwidth=1, highlightthickness=1, highlightbackground="#bbb")
        kay = ttk.Scrollbar(cerceve, command=self.t_log.yview)
        self.t_log.configure(yscrollcommand=kay.set)
        kay.pack(side="right", fill="y")
        self.t_log.pack(side="left", fill="both", expand=True)

        alt = ttk.Frame(sag)
        alt.pack(fill="x", pady=(8, 0))
        self.b_rapor = ttk.Button(alt, text="Raporu aç", state="disabled",
                                  command=lambda: self._ac(self._cikti_klasoru() / "rapor.md"))
        self.b_rapor.pack(side="left")
        ttk.Button(alt, text="Çıktı klasörünü aç", command=lambda: self._ac(self._cikti_klasoru())).pack(
            side="left", padx=6)
        ttk.Button(alt, text="Günlüğü temizle", command=self._log_temizle).pack(side="left")

        for v in (self.v_model, self.v_cikti):
            v.trace_add("write", lambda *_: self._bilgi_guncelle_sonra())
        self.v_cihaz.trace_add("write", lambda *_: self._kaynak_guncelle())
        self.protocol("WM_DELETE_WINDOW", self._kapanirken)
        self._bilgi_guncelle()
        eksik = ortak.kurulum_eksikleri()
        if eksik:
            self.l_durum.configure(text="⚠ Kurulum eksik: Başlat'a basınca ayrıntı görünür")
        self.after(100, self._kuyrugu_bosalt)
        self.after(1000, self._saniye)

    # ---------------- yardımcılar
    def _zamanla(self, fonk, *arg):            # arka plan iş parçacığından arayüze
        self.kuyruk.put((fonk, arg))

    def _kuyrugu_bosalt(self):
        try:
            while True:
                fonk, arg = self.kuyruk.get_nowait()
                fonk(*arg)
        except queue.Empty:
            pass
        self.after(100, self._kuyrugu_bosalt)

    def _gelismis_goster(self):
        if self.v_gelismis.get():
            self.f_gelismis.pack(fill="x")
        else:
            self.f_gelismis.pack_forget()

    def _model_sec(self):
        d = filedialog.askdirectory(title="Model klasörünü seç", mustexist=True)
        if d:
            self.v_model.set(d)

    def _cikti_sec(self):
        d = filedialog.askdirectory(title="Çıktı klasörünü seç")
        if d:
            self.v_cikti.set(d)

    def _model_metni(self):
        return os.path.expanduser(self.v_model.get().strip().strip('"'))

    def _cikti_yolu(self):
        return Path(os.path.expanduser(self.v_cikti.get().strip().strip('"') or str(VARSAYILAN_CIKTI)))

    def _cikti_klasoru(self):
        kok = self._cikti_yolu()
        return kok / self.cikti_ad if self.cikti_ad and (kok / self.cikti_ad).exists() else kok

    def _ac(self, yol):
        if not ortak.dosya_ac(yol):
            messagebox.showinfo("Abliterasyon Lab", f"Henüz yok: {yol}", parent=self)

    def _secim(self, liste, metin):
        return next(a[0] for a in liste if a[1] == metin)

    # ---------------- model ve kaynak bilgisi
    def _bilgi_guncelle_sonra(self):
        if self._zamanlayici:
            self.after_cancel(self._zamanlayici)
        self._zamanlayici = self.after(400, self._bilgi_guncelle)

    def _bilgi_guncelle(self):
        self._zamanlayici = None
        m = self._model_metni()
        self.bilgi = None
        if not m:
            metin = "—"
        elif Path(m).is_dir():
            b, hata = ortak.model_bilgisi(Path(m))
            if hata:
                metin = f"⚠ {hata}"
            else:
                self.bilgi = b
                metin = ortak.bilgi_metni(b)
            if not self.ad_elle:
                self.v_ad.set(kisa_ad(Path(m).name))
        elif HF_ADI.match(m):
            metin = f"Hugging Face'ten indirilecek → {ortak.indirme_klasoru(self._cikti_yolu(), m)}"
            if not self.ad_elle:
                self.v_ad.set(kisa_ad(m.split("/")[1]))
        else:
            metin = "⚠ Böyle bir klasör yok (Hugging Face adı da değil)."
        self.l_bilgi.configure(text=metin)
        self._kaynak_guncelle()

    def _kaynak_guncelle(self):
        satirlar, _ = ortak.kaynak_durumu(self.bilgi, self._cikti_yolu(), self.v_cihaz.get())
        self.l_kaynak.configure(text="\n".join(satirlar))

    # ---------------- başlatma
    def _hata(self, metin):
        messagebox.showerror("Başlatılamadı", metin, parent=self)

    def _baslat_kontrol(self):
        self._bilgi_guncelle()
        m, ad = self._model_metni(), kisa_ad(self.v_ad.get())
        if not m:
            return self._hata("Model seçilmedi.")
        if not Path(m).is_dir() and not HF_ADI.match(m):
            return self._hata("Model klasörü bulunamadı.")
        if Path(m).is_dir() and not self.bilgi:
            return self._hata(self.l_bilgi.cget("text").lstrip("⚠ "))
        if not self.v_cikti.get().strip():
            return self._hata("Çıktı klasörü seçilmedi.")
        cikti = self._cikti_yolu()
        try:
            cikti.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self._hata(f"Çıktı klasörü oluşturulamadı: {e}")
        if not os.access(cikti, os.W_OK):
            return self._hata(f"Çıktı klasörüne yazılamıyor: {cikti}")
        eksik = ortak.kurulum_eksikleri()
        if eksik:
            return self._hata("Kurulum eksik:\n• " + "\n• ".join(eksik) + "\n\nKurulum betiğini yeniden çalıştırın.")
        try:
            katman, kl = int(self.v_katman.get()), float(self.v_kl.get())
        except (tk.TclError, ValueError):
            return self._hata("Katman bir tam sayı, KL sınırı bir sayı olmalı.")
        self.v_ad.set(ad)
        _, uyarilar = ortak.kaynak_durumu(self.bilgi, cikti, self.v_cihaz.get())
        if self.bilgi:
            uyarilar += self.bilgi["uyari"]
        if uyarilar and not messagebox.askyesno("Yine de başlansın mı?", "\n\n".join(uyarilar), parent=self,
                                                icon="warning"):
            return
        self._baslat(m, ad, cikti, katman, kl)

    def _baslat(self, m, ad, cikti: Path, katman, kl):
        ortak.ayar_yaz({"model": self.v_model.get(), "ad": ad, "cikti": self.v_cikti.get(),
                        "uyg_gguf": self.v_uyg.get(), "asama": self._secim(ASAMALAR, self.v_asama.get()),
                        "kl": kl, "quant": self.v_quant.get(), "cihaz": self.v_cihaz.get(),
                        "dusunme": self._secim(DUSUNMELER, self.v_dusunme.get())})
        gguf = UYGULAMA_GGUF if UYGULAMA_GGUF and self.v_uyg.get() else cikti / "gguf"
        komutlar, gosterim, env, self.cikti_ad = ortak.komutlar(
            m, ad, cikti, gguf, asama=self._secim(ASAMALAR, self.v_asama.get()), kl=kl, quant=self.v_quant.get(),
            cihaz=self.v_cihaz.get(), dusunme=self._secim(DUSUNMELER, self.v_dusunme.get()), katman=katman,
            hizli=self.v_hizli.get(), duman=self.v_duman.get())
        (cikti / self.cikti_ad).mkdir(parents=True, exist_ok=True)
        self.log_dosya = open(cikti / self.cikti_ad / "arayuz.log", "a", encoding="utf-8")
        self._log_temizle()
        self.cr, self.okuyucu = False, ortak.DurumOkuyucu()
        self._yaz(f"# {time.strftime('%Y-%m-%d %H:%M')} · terminalde aynısı:\n" +
                  "".join(f"#   {g}\n" for g in gosterim) + "\n")
        self.baslangic = time.time()
        self.l_durum.configure(text="Başlıyor…")
        self.b_baslat.configure(state="disabled")
        self.b_durdur.configure(state="normal")
        self.b_rapor.configure(state="disabled")
        self.is_ = ortak.Is(komutlar, env, self._yaz, self._bitti, self._zamanla)

    def _durdur(self):
        if self.is_ and messagebox.askyesno(
                "Durdurulsun mu?", "Çalışan aşama kapatılır. Aynı ayarlarla tekrar Başlat'a basınca biten aşamalar "
                "atlanır, yarım kalan baştan yapılır.", parent=self, icon="warning"):
            self.l_durum.configure(text="Durduruluyor…")
            self.b_durdur.configure(state="disabled")
            self.is_.durdur()

    def _bitti(self, kod):
        self.b_baslat.configure(state="normal")
        self.b_durdur.configure(state="disabled")
        sure = ortak.sure_metni(self.baslangic)
        if kod == 0:
            self.l_durum.configure(text=f"✅ Bitti ({sure})")
            mesaj = "İş bitti."
        elif kod == -1:
            self.l_durum.configure(text=f"⏹ Durduruldu ({sure})")
            mesaj = "İş durduruldu."
        else:
            self.l_durum.configure(text=f"❌ Hata ile bitti ({sure}): günlüğün sonuna bakın")
            mesaj = "İş hata ile bitti."
        self._yaz(f"\n# {mesaj} Süre: {sure}\n")
        self.b_rapor.configure(state="normal" if (self._cikti_klasoru() / "rapor.md").exists() else "disabled")
        if self.log_dosya:
            self.log_dosya.close()
            self.log_dosya = None
        self.is_ = None
        self.bell()

    # ---------------- günlük
    def _log_temizle(self):
        self.t_log.configure(state="normal")
        self.t_log.delete("1.0", "end")
        self.t_log.configure(state="disabled")

    def _yaz(self, metin):
        if self.log_dosya:
            self.log_dosya.write(metin)
            self.log_dosya.flush()
        sonda = self.t_log.yview()[1] > 0.98
        self.t_log.configure(state="normal")
        for parca in re.split(r"(\r\n|\r|\n)", metin):
            if parca in ("\n", "\r\n"):
                satir = self.t_log.get("end-1c linestart", "end-1c")
                self.t_log.insert("end", "\n")
                durum = self.okuyucu.satir(satir)
                if durum:
                    self.l_durum.configure(text=durum[:110])
                self.cr = False
            elif parca == "\r":
                self.cr = True
            elif parca:
                if self.cr:                            # ilerleme satırı: aynı satırın üstüne yaz
                    self.t_log.delete("end-1c linestart", "end-1c")
                    self.cr = False
                self.t_log.insert("end", parca)
                satir = self.t_log.get("end-1c linestart", "end-1c")
                if ortak.ilerleme_mi(satir):
                    self.l_ilerleme.configure(text=satir.strip())
        satir_sayisi = int(self.t_log.index("end-1c").split(".")[0])
        if satir_sayisi > 20000:                       # çok uzun günlükte pencere yavaşlamasın (dosyada tam hali var)
            self.t_log.delete("1.0", f"{satir_sayisi - 15000}.0")
        self.t_log.configure(state="disabled")
        if sonda:
            self.t_log.see("end")

    # ---------------- saat ve kapanış
    def _saniye(self):
        if self.is_:
            self.l_sure.configure(text=ortak.sure_metni(self.baslangic))
        elif int(time.time()) % 10 == 0:
            self._kaynak_guncelle()
        self.after(1000, self._saniye)

    def _kapanirken(self):
        if not self.is_:
            self.destroy()
            return
        if messagebox.askyesno("İş devam ediyor", "Pencereyi kapatırsan çalışan iş durdurulur. Durdurup kapatayım mı?",
                               parent=self, icon="warning"):
            self.is_.durdur()
            self.after(1500, self.destroy)


def main():
    if ortak.WINDOWS:
        try:                                           # yüksek çözünürlüklü ekranda bulanık yazı olmasın
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    Uygulama().mainloop()


if __name__ == "__main__":
    main()
