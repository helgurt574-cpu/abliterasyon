#!/usr/bin/env python3
"""Abliteration Lab: Windows, macOS (ve GTK'sız Linux) için masaüstü arayüzü (Tkinter).

    Windows:  .venv\\Scripts\\pythonw.exe arayuz_tk.py     (kurulum masaüstüne kısayol koyar)
    macOS:    .venv/bin/python arayuz_tk.py               (kurulum ~/Applications'a uygulama koyar)
    Linux:    .venv/bin/python arayuz_tk.py

GTK arayüzüyle (abliterasyon_arayuz.py) aynı işi ve aynı düzeni sunar: model türü, Hugging Face bilgisi, ölçüm
kapsamı, GGUF dosyaları + Sohbette dene, Başka katman dene, Kılavuz (F1). Terminaldeki komutun aynısı arka planda
çalışır, çıktısı canlı görünür ve <çıktı>/<ad>/arayuz.log'a yazılır. Durdur her şeyi (llama-server dahil) kapatır;
aynı ayarlarla tekrar Başlat'a basınca biten aşamalar atlanır.
"""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dil  # noqa: E402
import ortak  # noqa: E402
import yollar  # noqa: E402
from ortak import ASAMALAR, CIHAZLAR, DUSUNMELER, HF_ADI, MODEL_TURU, QUANTLAR, YONLER, kisa_ad  # noqa: E402
from dil import _t  # noqa: E402

UYGULAMA_GGUF = yollar.sohbet_gguf()          # Spark'taki sohbet uygulamasının model listesi (yoksa None)
VARSAYILAN_CIKTI = yollar.sonuclar()
KAPSAMLAR = [("tam", _t("Tam ölçüm"), _t("Makaledeki gibi tam örneklem. Büyük modelde saatler sürer.")),
             ("hizli", _t("Hızlı deneme"), _t("Küçük örneklem, ~15–20 dk (8B). Sonuçlar 'ad-hizli' adıyla ayrı kaydedilir.")),
             ("duman", _t("Kurulum testi"), _t("Birkaç dakika: yalnız her aşamanın çalıştığını gösterir, sayılar anlamsız."))]
GENISLIK = 440                                   # sol sütundaki yazıların satır genişliği (piksel)


def tk_metni(s: str) -> str:
    """Tk'nin her sistemde çizebildiği metin: BMP dışı karakterler (renkli emoji) atılır. Linux'ta Tk renkli emoji
    yazı tipiyle çökebiliyor; Windows'ta kutu olarak görünüyor."""
    return re.sub(r"[\U00010000-\U0010FFFF]️?", "", s).strip()


def mac_uygulama_adi(ad=ortak.UYGULAMA_ADI):
    """macOS: menü çubuğunda "Python" yerine programın adı görünsün. Tk açılmadan önce çağrılmalı.
    Ana paketin bilgi sözlüğündeki CFBundleName değiştirilir (Objective-C çalışma zamanı, ek paket gerekmez)."""
    if not ortak.MAC:
        return
    try:
        import ctypes
        import ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
        adres = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
        vp = ctypes.c_void_p
        msg0 = ctypes.CFUNCTYPE(vp, vp, vp)(adres)
        msg_yazi = ctypes.CFUNCTYPE(vp, vp, vp, ctypes.c_char_p)(adres)
        msg_var_mi = ctypes.CFUNCTYPE(ctypes.c_bool, vp, vp, vp)(adres)
        msg2 = ctypes.CFUNCTYPE(None, vp, vp, vp, vp)(adres)
        sel = objc.sel_registerName
        bilgi = msg0(msg0(objc.objc_getClass(b"NSBundle"), sel(b"mainBundle")), sel(b"infoDictionary"))
        if not bilgi or not msg_var_mi(bilgi, sel(b"respondsToSelector:"), sel(b"setObject:forKey:")):
            return                                     # değiştirilemez sözlük: dokunma (çökmesin)
        yazi = lambda s: msg_yazi(objc.objc_getClass(b"NSString"), sel(b"stringWithUTF8String:"),  # noqa: E731
                                  s.encode("utf-8"))
        msg2(bilgi, sel(b"setObject:forKey:"), yazi(ad), yazi("CFBundleName"))
    except (OSError, AttributeError, TypeError, ValueError):
        pass


def windows_uygulama_kimligi():
    """Windows: görev çubuğu pencereyi python.exe'nin değil programın kimliğiyle gruplasın, kendi simgesini göstersin."""
    if not ortak.WINDOWS:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("lab.abliterasyon.Arayuz")
    except (AttributeError, OSError):
        pass


DOSYA_ACIKLAMA = _t("Bilgisayardaki herhangi bir GGUF dosyasını seçip sohbette deneyin (ör. başka bir bilgisayarda " \
                 "yapılmış bir model).")

YENIDEN_AC = ("Dil değişikliği için program yeniden açılacak.\n"
              "Ji bo guhertina zimên, bername dê ji nû ve vebe.")    # iki dilde: hangi dil seçilmiş olursa olsun okunsun

ACIK = {"zemin": "#f3f3f5", "alan": "#ffffff", "yazi": "#1c1c1e", "soluk": "#666666", "uyari": "#a15c00",
        "kenar": "#bdbdc2", "dugme": "#e4e4e8", "dugme_ust": "#d6d6dc", "secim": "#3478f6", "secim_yazi": "#ffffff",
        "metin_zemin": "#ffffff", "metin": "#1c1c1e", "pasif": "#a0a0a6"}
KOYU = {"zemin": "#1f1f22", "alan": "#2b2b2f", "yazi": "#ececf0", "soluk": "#a2a2aa", "uyari": "#f0a040",
        "kenar": "#45454c", "dugme": "#34343a", "dugme_ust": "#414148", "secim": "#3d7bf0", "secim_yazi": "#ffffff",
        "metin_zemin": "#161618", "metin": "#e6e6ea", "pasif": "#6c6c74"}


def tema_uygula(stil: ttk.Style, tema: str) -> dict:
    """Tk teması. sistem: Mac'te aqua (macOS'un açık/koyu ayarına kendisi uyar); Windows ve Linux'ta sistemin ayarına
    göre açık ya da koyu. acik / koyu: zorla. Döner: tk.Text ve Canvas gibi ttk dışı parçalar için renkler."""
    koyu = tema == "koyu" or (tema == "sistem" and not ortak.MAC and ortak.sistem_koyu_mu())
    adlar = stil.theme_names()
    if tema == "sistem" and ortak.MAC and "aqua" in adlar:
        stil.theme_use("aqua")
        renk = dict(KOYU if ortak.sistem_koyu_mu() else ACIK)
        try:                                           # macOS'un kendi metin renkleri (açık/koyu kendiliğinden)
            stil.master.winfo_rgb("systemTextBackgroundColor")
            renk |= {"metin_zemin": "systemTextBackgroundColor", "metin": "systemTextColor"}
        except tk.TclError:
            pass
        renk["zemin"] = stil.lookup("TFrame", "background") or renk["zemin"]
        _ozel_stiller(stil, renk)
        return renk
    if not koyu and ortak.WINDOWS and "vista" in adlar:
        stil.theme_use("vista")                        # Windows'un kendi görünümü (açık)
        renk = dict(ACIK, zemin=stil.lookup("TFrame", "background") or ACIK["zemin"])
        _ozel_stiller(stil, renk)
        return renk
    stil.theme_use("clam")
    renk = dict(KOYU if koyu else ACIK)
    r = renk
    stil.configure(".", background=r["zemin"], foreground=r["yazi"], fieldbackground=r["alan"],
                   bordercolor=r["kenar"], lightcolor=r["zemin"], darkcolor=r["zemin"], troughcolor=r["alan"],
                   selectbackground=r["secim"], selectforeground=r["secim_yazi"], insertcolor=r["yazi"],
                   arrowcolor=r["yazi"], focuscolor=r["secim"])
    stil.map(".", foreground=[("disabled", r["pasif"])])
    stil.configure("TButton", background=r["dugme"], bordercolor=r["kenar"], lightcolor=r["dugme"],
                   darkcolor=r["dugme"])
    stil.map("TButton", background=[("disabled", r["zemin"]), ("pressed", r["dugme_ust"]), ("active", r["dugme_ust"])],
             foreground=[("disabled", r["pasif"])])
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        stil.configure(w, fieldbackground=r["alan"], foreground=r["yazi"], insertcolor=r["yazi"],
                       background=r["dugme"])
        stil.map(w, fieldbackground=[("readonly", r["alan"]), ("disabled", r["zemin"])],
                 foreground=[("disabled", r["pasif"])], selectbackground=[("readonly", r["alan"])],
                 selectforeground=[("readonly", r["yazi"])])
    stil.configure("TCheckbutton", indicatorbackground=r["alan"], indicatorforeground=r["yazi"])
    stil.map("TCheckbutton", background=[("active", r["zemin"])],
             indicatorbackground=[("selected", r["secim"]), ("disabled", r["zemin"])])
    stil.configure("TRadiobutton", indicatorbackground=r["alan"])
    stil.map("TRadiobutton", background=[("active", r["zemin"])])
    stil.configure("Treeview", background=r["alan"], fieldbackground=r["alan"], foreground=r["yazi"])
    stil.map("Treeview", background=[("selected", r["secim"])], foreground=[("selected", r["secim_yazi"])])
    stil.configure("Treeview.Heading", background=r["dugme"], foreground=r["yazi"])
    stil.map("Treeview.Heading", background=[("active", r["dugme_ust"])])
    stil.configure("TLabelframe", background=r["zemin"], bordercolor=r["kenar"])
    stil.configure("TLabelframe.Label", background=r["zemin"], foreground=r["yazi"])
    stil.configure("TScrollbar", background=r["dugme"], troughcolor=r["zemin"], bordercolor=r["zemin"],
                   arrowcolor=r["yazi"])
    stil.configure("TSeparator", background=r["kenar"])
    # açılır listeler (Combobox'un açılan kutusu ttk değil, tk Listbox)
    kok = stil.master
    for ad, deger in (("background", r["alan"]), ("foreground", r["yazi"]), ("selectBackground", r["secim"]),
                      ("selectForeground", r["secim_yazi"])):
        kok.option_add(f"*TCombobox*Listbox.{ad}", deger)
    _ozel_stiller(stil, renk)
    return renk


def _ozel_stiller(stil, r):
    """Programın kendi stilleri (her temada yeniden: ttk stilleri temaya bağlı)."""
    stil.configure("Baslik.TLabel", font=("TkDefaultFont", 13, "bold"))
    stil.configure("Kalin.TLabel", font=("TkDefaultFont", 10, "bold"))
    stil.configure("Soluk.TLabel", foreground=r["soluk"])
    stil.configure("Uyari.TLabel", foreground=r["uyari"])
    stil.configure("Basla.TButton", font=("TkDefaultFont", 11, "bold"))


class KaydirmaliCerceve(ttk.Frame):
    """Dikey kaydırılabilen çerçeve: içerik pencereye sığmazsa (küçük ekran, açık gelişmiş ayarlar) kaydırılır."""

    def __init__(self, ust, **kw):
        super().__init__(ust)
        zemin = ttk.Style().lookup("TFrame", "background") or None
        self.tuval = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=zemin)
        self.kay = ttk.Scrollbar(self, orient="vertical", command=self.tuval.yview)
        self.ic = ttk.Frame(self.tuval, **kw)
        self._pencere = self.tuval.create_window((0, 0), window=self.ic, anchor="nw")
        self.tuval.configure(yscrollcommand=self.kay.set)
        self.tuval.pack(side="left", fill="both", expand=True)
        self.kay.pack(side="right", fill="y")
        self.ic.bind("<Configure>", self._boyut)
        self.tuval.bind("<Configure>", lambda e: (self.tuval.itemconfigure(self._pencere, width=e.width),
                                                  self._boyut()))
        self.ic.bind("<Enter>", lambda _e: self._tekerlek(True))
        self.ic.bind("<Leave>", lambda _e: self._tekerlek(False))

    def _boyut(self, *_):
        self.tuval.configure(scrollregion=self.tuval.bbox("all"))

    def genislige_uy(self, en_az=0):
        """Tuvali içeriğin istediği genişliğe ayarla (Canvas kendiliğinden içeriğe göre büyümez)."""
        self.update_idletasks()
        self.tuval.configure(width=max(en_az, self.ic.winfo_reqwidth()))

    def _tekerlek(self, ac):
        for olay in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            if ac:
                self.tuval.bind_all(olay, self._kaydir)
            else:
                self.tuval.unbind_all(olay)

    def _kaydir(self, e):
        if self.ic.winfo_reqheight() <= self.tuval.winfo_height():
            return
        if getattr(e, "num", None) in (4, 5):
            adim = -1 if e.num == 4 else 1
        elif ortak.MAC:
            adim = -e.delta
        else:
            adim = -int(e.delta / 120) or (-1 if e.delta > 0 else 1)
        self.tuval.yview_scroll(adim, "units")


class Uygulama(tk.Tk):
    def __init__(self):
        mac_uygulama_adi()
        windows_uygulama_kimligi()
        super().__init__()
        self.title(ortak.UYGULAMA_ADI)
        self.geometry("1280x860")
        self.minsize(960, 620)
        self.stil = ttk.Style(self)
        self.renk = tema_uygula(self.stil, ortak.tema_ayari())
        self._simge()

        self.kuyruk: queue.Queue = queue.Queue()
        self.is_ = None
        self.bilgi = None
        self.baslangic = 0.0
        self.log_dosya = None
        self.cikti_ad = None
        self.okuyucu = ortak.DurumOkuyucu()
        self.cr = False
        self._zamanlayici = None
        self._hf_onbellek = {}
        self._hf_sira = 0
        self.sohbet = ortak.SohbetSunucusu()
        self.aday_pen = None
        ayar = ortak.ayar_oku()

        # sol sütun sabit genişlikte, sağ taraf kalan yeri alır. (ttk.PanedWindow kullanılmıyor: macOS'ta sol bölme
        # içerik ölçülmeden yerleşip sıfır genişlikte kalabiliyordu.)
        sol_dis = ttk.Frame(self, padding=(14, 14, 6, 14))
        sol_dis.pack(side="left", fill="y")
        ttk.Separator(self, orient="vertical").pack(side="left", fill="y")
        sag = ttk.Frame(self, padding=(8, 14, 14, 14))
        sag.pack(side="left", fill="both", expand=True)

        # ---------------- sol: ayarlar (kaydırılabilir) + Başlat/Durdur
        dugmeler = ttk.Frame(sol_dis)
        dugmeler.pack(side="bottom", fill="x", pady=(12, 0))
        self.b_baslat = ttk.Button(dugmeler, text=_t("Başlat"), style="Basla.TButton", command=self._baslat_kontrol)
        self.b_baslat.pack(side="left", fill="x", expand=True, ipady=6)
        self.b_durdur = ttk.Button(dugmeler, text=_t("Durdur"), state="disabled", command=self._durdur)
        self.b_durdur.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=6)
        kaydirma = KaydirmaliCerceve(sol_dis)
        kaydirma.pack(fill="both", expand=True)
        self.sol_kaydirma = kaydirma
        sol = kaydirma.ic

        self.v_model = tk.StringVar(value=ayar.get("model", ""))
        self.v_ad = tk.StringVar(value=ayar.get("ad", ""))
        self.v_cikti = tk.StringVar(value=ayar.get("cikti", str(VARSAYILAN_CIKTI)))
        self.v_uyg = tk.BooleanVar(value=bool(UYGULAMA_GGUF) and ayar.get("uyg_gguf", True))
        self.v_asama = tk.StringVar(value=next((a[1] for a in ASAMALAR if a[0] == ayar.get("asama")), ASAMALAR[0][1]))
        self.v_kapsam = tk.StringVar(value=KAPSAMLAR[0][1])
        self.v_katman = tk.IntVar(value=0)
        self.v_kl = tk.DoubleVar(value=ayar.get("kl", 0.2))
        self.v_yon = tk.StringVar(value=next((y[1] for y in YONLER if y[0] == ayar.get("yon")), YONLER[0][1]))
        self.v_quant = tk.StringVar(value=ayar.get("quant", "Q8_0") if ayar.get("quant") in QUANTLAR else "Q8_0")
        self.v_cihaz = tk.StringVar(value=ayar.get("cihaz") if ayar.get("cihaz") in CIHAZLAR
                                    else ortak.varsayilan_cihaz())
        self.v_dusunme = tk.StringVar(value=next((d[1] for d in DUSUNMELER if d[0] == ayar.get("dusunme")),
                                                 DUSUNMELER[0][1]))
        # kısa ad modelin adından otomatik gelmişse model değişince yine otomatik değişsin
        self.ad_elle = bool(ayar.get("ad")) and ayar.get("ad") != self._otomatik_ad(ayar.get("model", ""))

        g1 = ttk.LabelFrame(sol, text=_t("Model"), padding=10)
        g1.pack(fill="x")
        ttk.Label(g1, text=_t("Bilgisayardaki model klasörü (safetensors) ya da Hugging Face adı, ör. Qwen/Qwen3-8B"),
                  style="Soluk.TLabel", wraplength=GENISLIK).pack(anchor="w")
        satir = ttk.Frame(g1)
        satir.pack(fill="x", pady=(4, 8))
        ttk.Entry(satir, textvariable=self.v_model).pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text=_t("Klasör…"), command=self._model_sec).pack(side="left", padx=(6, 0))
        self.l_tur = ttk.Label(g1, text=_t("Model türü"), style="Kalin.TLabel", wraplength=GENISLIK)
        self.l_tur.pack(anchor="w")
        self.l_tur_aciklama = ttk.Label(g1, text=_t("Model seçince burada görünür"), style="Soluk.TLabel",
                                        wraplength=GENISLIK, justify="left")
        self.l_tur_aciklama.pack(anchor="w", pady=(0, 8))
        ttk.Label(g1, text=_t("Mimari"), style="Soluk.TLabel").pack(anchor="w")
        self.l_bilgi = ttk.Label(g1, text="—", wraplength=GENISLIK, justify="left")
        self.l_bilgi.pack(anchor="w", fill="x")

        g2 = ttk.LabelFrame(sol, text=_t("İş"), padding=10)
        g2.pack(fill="x", pady=(12, 0))
        ttk.Label(g2, text=_t("Kısa ad (klasör ve GGUF adları)")).pack(anchor="w")
        e_ad = ttk.Entry(g2, textvariable=self.v_ad)
        e_ad.pack(fill="x", pady=(2, 2))
        e_ad.bind("<KeyRelease>", lambda *_: setattr(self, "ad_elle", bool(self.v_ad.get())))
        self.l_ad_durum = ttk.Label(g2, text="", style="Uyari.TLabel", wraplength=GENISLIK, justify="left")
        self.l_ad_durum_yer = ttk.Frame(g2)              # uyarı yokken yer kaplamasın
        self.l_ad_durum_yer.pack(fill="x")
        ttk.Label(g2, text=_t("Ölçüm")).pack(anchor="w", pady=(6, 0))
        ttk.Combobox(g2, textvariable=self.v_kapsam, values=[k[1] for k in KAPSAMLAR], state="readonly").pack(
            fill="x", pady=(2, 2))
        self.l_kapsam = ttk.Label(g2, text=KAPSAMLAR[0][2], style="Soluk.TLabel", wraplength=GENISLIK,
                                  justify="left")
        self.l_kapsam.pack(anchor="w")

        g4 = ttk.LabelFrame(sol, text=_t("Bellek ve disk"), padding=10)
        g4.pack(fill="x", pady=(12, 0))
        self.l_kaynak = ttk.Label(g4, text="—", wraplength=GENISLIK, justify="left")
        self.l_kaynak.pack(anchor="w", fill="x")

        g3 = ttk.LabelFrame(sol, text=_t("Gelişmiş ayarlar"), padding=10)
        g3.pack(fill="x", pady=(12, 0))
        self.v_gelismis = tk.BooleanVar(value=False)
        ttk.Checkbutton(g3, text=_t("Göster (varsayılanlar çoğu model için uygundur)"), variable=self.v_gelismis,
                        command=self._gelismis_goster).pack(anchor="w")
        self.f_gelismis = ttk.Frame(g3, padding=(0, 8, 0, 0))
        f = self.f_gelismis
        ttk.Label(f, text=_t("Ne yapılsın?")).pack(anchor="w")
        ttk.Combobox(f, textvariable=self.v_asama, values=[a[1] for a in ASAMALAR], state="readonly").pack(
            fill="x", pady=(2, 8))
        ttk.Label(f, text=_t("Çıktıların kaydedileceği klasör")).pack(anchor="w")
        satir = ttk.Frame(f)
        satir.pack(fill="x", pady=(2, 4))
        ttk.Entry(satir, textvariable=self.v_cikti).pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text=_t("Klasör…"), command=self._cikti_sec).pack(side="left", padx=(6, 0))
        if UYGULAMA_GGUF:
            ttk.Checkbutton(f, text=_t("GGUF'ları sohbet uygulamasının listesine koy ({0})").format(UYGULAMA_GGUF),
                            variable=self.v_uyg, command=self._gguf_guncelle).pack(anchor="w", pady=(2, 4))
        izgara = ttk.Frame(f)
        izgara.pack(fill="x", pady=(6, 0))
        satirlar = [(_t("Katman (0 = otomatik tara)"), ttk.Spinbox(izgara, from_=0, to=256, width=8,
                                                                textvariable=self.v_katman)),
                    (_t("KL sınırı"), ttk.Spinbox(izgara, from_=0.05, to=3.0, increment=0.05, width=8,
                                              textvariable=self.v_kl, format="%.2f")),
                    (_t("Yön yöntemi"), ttk.Combobox(izgara, textvariable=self.v_yon, values=[y[1] for y in YONLER],
                                                 state="readonly", width=30)),
                    (_t("GGUF türü"), ttk.Combobox(izgara, textvariable=self.v_quant, values=QUANTLAR,
                                               state="readonly", width=10)),
                    (_t("Cihaz"), ttk.Combobox(izgara, textvariable=self.v_cihaz, values=CIHAZLAR, state="readonly",
                                           width=10)),
                    (_t("Düşünme"), ttk.Combobox(izgara, textvariable=self.v_dusunme, values=[d[1] for d in DUSUNMELER],
                                             state="readonly", width=30))]
        for i, (etiket, w) in enumerate(satirlar):
            ttk.Label(izgara, text=etiket).grid(row=i, column=0, sticky="w", pady=2)
            w.grid(row=i, column=1, sticky="w", padx=(10, 0), pady=2)

        # ---------------- sağ: durum + günlük + GGUF'lar
        ust = ttk.Frame(sag)
        ust.pack(fill="x")
        self.b_kilavuz = ttk.Button(ust, text=_t("Kılavuz (F1)"), command=self._kilavuz_ac)
        self.b_kilavuz.pack(side="right")
        self.v_tema = tk.StringVar(value=dict(ortak.TEMALAR)[ortak.tema_ayari()])
        self.c_tema = ttk.Combobox(ust, textvariable=self.v_tema, values=[t[1] for t in ortak.TEMALAR],
                                   state="readonly", width=8)
        self.c_tema.pack(side="right", padx=(0, 10))
        self.c_tema.bind("<<ComboboxSelected>>", lambda _e: self._tema_sec(self._secim(ortak.TEMALAR,
                                                                                       self.v_tema.get())))
        ttk.Label(ust, text=_t("Tema:")).pack(side="right", padx=(0, 4))
        self.v_dil = tk.StringVar(value=dict(dil.DILLER)[dil.dil()])
        self.c_dil = ttk.Combobox(ust, textvariable=self.v_dil, values=[d[1] for d in dil.DILLER], state="readonly",
                                  width=10)
        self.c_dil.pack(side="right", padx=(0, 14))
        self.c_dil.bind("<<ComboboxSelected>>", lambda _e: self._dil_sec(self._secim(dil.DILLER, self.v_dil.get())))
        self.l_sure = ttk.Label(ust, text="", style="Soluk.TLabel")
        self.l_sure.pack(side="right", padx=(0, 12))
        self.l_durum = ttk.Label(ust, text=_t("Hazır. Modeli seç, Başlat'a bas."), style="Baslik.TLabel")
        self.l_durum.pack(side="left", fill="x", expand=True)
        self.l_ilerleme = ttk.Label(sag, text="", style="Soluk.TLabel")
        self.l_ilerleme.pack(fill="x", pady=(2, 6))

        alt = ttk.Frame(sag)
        alt.pack(side="bottom", fill="x", pady=(8, 0))
        self.b_rapor = ttk.Button(alt, text=_t("Raporu aç"), state="disabled", command=lambda: self._ac(self._rapor_yolu()))
        self.b_rapor.pack(side="left")
        self.b_aday = ttk.Button(alt, text=_t("Başka katman dene…"), state="disabled", command=self._aday_penceresi)
        self.b_aday.pack(side="left", padx=(6, 0))
        ttk.Button(alt, text=_t("Çıktı klasörünü aç"), command=lambda: self._ac(self._cikti_klasoru())).pack(
            side="left", padx=6)
        ttk.Button(alt, text=_t("Günlüğü temizle"), command=self._log_temizle).pack(side="left")

        gg = ttk.LabelFrame(sag, text=_t("GGUF dosyaları"), padding=(10, 6))
        gg.pack(side="bottom", fill="x", pady=(10, 0))
        self.gguf_satir = {}
        for i, (tur, baslik) in enumerate((("abl", _t("Abliterasyonlu model")), ("orijinal", _t("Orijinal model")))):
            if i:
                ttk.Separator(gg).pack(fill="x", pady=6)
            s = ttk.Frame(gg)
            s.pack(fill="x")
            yazi = ttk.Frame(s)
            yazi.pack(side="left", fill="x", expand=True)
            ttk.Label(yazi, text=baslik, style="Kalin.TLabel").pack(anchor="w")
            durum = ttk.Label(yazi, text="—", style="Soluk.TLabel")
            durum.pack(anchor="w")
            v_yol = tk.StringVar(value="")
            yol = ttk.Entry(yazi, textvariable=v_yol, state="readonly")   # seçilip kopyalanabilsin
            yol.pack(fill="x", pady=(2, 0))
            sohbet = ttk.Button(s, text=_t("Sohbette dene"), width=16, command=lambda t=tur: self._sohbet_dugmesi(t))
            sohbet.pack(side="right", padx=(6, 0))
            klasor = ttk.Button(s, text=_t("Klasörde göster"), command=lambda t=tur: self._gguf_klasoru_ac(t))
            klasor.pack(side="right", padx=(10, 0))
            self.gguf_satir[tur] = (durum, v_yol, klasor, sohbet)
        # Başka bir GGUF (ör. başka bilgisayarda yapılmış model): seç ve sohbette dene
        self.dosya_gguf = None
        ttk.Separator(gg).pack(fill="x", pady=6)
        s = ttk.Frame(gg)
        s.pack(fill="x")
        yazi = ttk.Frame(s)
        yazi.pack(side="left", fill="x", expand=True)
        ttk.Label(yazi, text=_t("Başka bir GGUF dosyası"), style="Kalin.TLabel").pack(anchor="w")
        self.l_dosya = ttk.Label(yazi, text=DOSYA_ACIKLAMA, style="Soluk.TLabel", wraplength=520, justify="left")
        self.l_dosya.pack(anchor="w", fill="x")
        self.b_dosya = ttk.Button(s, text=_t("Dosya seç…"), width=16, command=self._gguf_dosyasi_dugmesi)
        self.b_dosya.pack(side="right", padx=(6, 0))

        cerceve = ttk.Frame(sag)
        cerceve.pack(fill="both", expand=True)
        yazi_tipi = "Consolas" if ortak.WINDOWS else "Menlo" if ortak.MAC else "Monospace"
        self.t_log = tk.Text(cerceve, wrap="char", font=(yazi_tipi, 10), state="disabled", padx=10, pady=8,
                             relief="flat", borderwidth=1, highlightthickness=1)
        self._metin_renkleri()
        kay = ttk.Scrollbar(cerceve, command=self.t_log.yview)
        self.t_log.configure(yscrollcommand=kay.set)
        kay.pack(side="right", fill="y")
        self.t_log.pack(side="left", fill="both", expand=True)

        for v in (self.v_model, self.v_cikti):
            v.trace_add("write", lambda *_: self._bilgi_guncelle_sonra())
        for v in (self.v_ad, self.v_quant):
            v.trace_add("write", lambda *_: self._gguf_guncelle())
        self.v_kapsam.trace_add("write", lambda *_: self._kapsam_degisti())
        self.v_cihaz.trace_add("write", lambda *_: self._kaynak_guncelle())
        self.bind_all("<F1>", lambda *_: self._kilavuz_ac())
        self.protocol("WM_DELETE_WINDOW", self._kapanirken)
        self.sol_kaydirma.genislige_uy(en_az=GENISLIK + 40)
        self._bilgi_guncelle()
        if ortak.kurulum_eksikleri():
            self.l_durum.configure(text=_t("⚠ Kurulum eksik: Başlat'a basınca ayrıntı görünür"))
        self.after(100, self._kuyrugu_bosalt)
        self.after(1000, self._saniye)

    # ---------------- tema
    def _metin_renkleri(self):
        r = self.renk
        self.configure(background=r["zemin"])
        self.t_log.configure(background=r["metin_zemin"], foreground=r["metin"], insertbackground=r["metin"],
                             highlightbackground=r["kenar"], highlightcolor=r["kenar"],
                             selectbackground=r["secim"], selectforeground=r["secim_yazi"])
        self.sol_kaydirma.tuval.configure(background=r["zemin"])

    def _tema_sec(self, tema):
        self.renk = tema_uygula(self.stil, tema)
        self._metin_renkleri()
        ortak.ayar_yaz({"tema": tema})

    def _dil_sec(self, yeni, sor=True):
        ortak.ayar_yaz({"dil": yeni})
        if yeni == dil.dil():                         # açık olan dile geri dönüldü: yeniden açmaya gerek yok
            return
        if self.is_:                                  # iş sürerken yeniden açılmaz: dil sonraki açılışta değişir
            messagebox.showinfo("Dil · Ziman", YENIDEN_AC, parent=self)
            return
        if sor and messagebox.askyesno("Dil · Ziman", YENIDEN_AC + "\n\nYeniden aç? · Ji nû ve veke?", parent=self):
            self._yeniden_ac()

    def _yeniden_ac(self):
        self.sohbet.durdur()
        self.destroy()
        ortak.yeniden_baslat()

    def _simge(self):
        """Pencere simgesi (Windows görev çubuğu, macOS Dock). Tk SVG okuyamıyor: yanındaki PNG kullanılır."""
        png = Path(__file__).resolve().parent / "simge" / "lab.abliterasyon.Arayuz.png"
        if png.exists():
            try:
                self._simge_resmi = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._simge_resmi)
            except tk.TclError:
                pass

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
        self.sol_kaydirma.genislige_uy(en_az=GENISLIK + 40)

    def _model_sec(self):
        d = filedialog.askdirectory(title=_t("Model klasörünü seç"), mustexist=True, parent=self)
        if d:
            self.v_model.set(d)

    def _cikti_sec(self):
        d = filedialog.askdirectory(title=_t("Çıktı klasörünü seç"), parent=self)
        if d:
            self.v_cikti.set(d)

    @staticmethod
    def _otomatik_ad(m):
        m = os.path.expanduser((m or "").strip().strip('"'))
        if not m:
            return ""
        return kisa_ad(m.split("/")[1] if HF_ADI.match(m) and not Path(m).is_dir() else Path(m).name)

    def _model_metni(self):
        return os.path.expanduser(self.v_model.get().strip().strip('"'))

    def _cikti_yolu(self):
        return Path(os.path.expanduser(self.v_cikti.get().strip().strip('"') or str(VARSAYILAN_CIKTI)))

    def _cikti_klasoru(self):
        kok = self._cikti_yolu()
        return kok / self.cikti_ad if self.cikti_ad and (kok / self.cikti_ad).exists() else kok

    def _rapor_yolu(self):
        return self._cikti_klasoru() / "rapor.md"

    def _indirme_klasoru(self, hf_adi):
        return ortak.indirme_klasoru(self._cikti_yolu(), hf_adi)

    def _ac(self, yol):
        if not ortak.dosya_ac(yol):
            messagebox.showinfo(ortak.UYGULAMA_ADI, _t('Henüz yok: {0}').format(yol), parent=self)

    def _secim(self, liste, metin):
        return next(a[0] for a in liste if a[1] == metin)

    def _kapsam(self):
        return self._secim([(k[0], k[1]) for k in KAPSAMLAR], self.v_kapsam.get())

    def _kapsam_degisti(self):
        self.l_kapsam.configure(text=next(k[2] for k in KAPSAMLAR if k[1] == self.v_kapsam.get()))
        self._gguf_guncelle()

    def _kilavuz_ac(self):
        if not ortak.kilavuz_ac():
            messagebox.showinfo(ortak.UYGULAMA_ADI, _t('Kılavuz bulunamadı: {0}').format(ortak.KILAVUZ), parent=self)

    # ---------------- model ve kaynak bilgisi
    def _bilgi_guncelle_sonra(self):
        if self._zamanlayici:
            self.after_cancel(self._zamanlayici)
        self._zamanlayici = self.after(400, self._bilgi_guncelle)

    def _tur_goster(self, b):
        if b:
            baslik, aciklama = MODEL_TURU[b["dusunme"]]
            self.l_tur.configure(text=tk_metni(baslik))
            self.l_tur_aciklama.configure(text=aciklama)
        else:
            self.l_tur.configure(text=_t("Model türü"))
            self.l_tur_aciklama.configure(text=_t("Model seçince burada görünür"))

    def _bilgi_guncelle(self):
        self._zamanlayici = None
        m = self._model_metni()
        self.bilgi = None
        self._hf_sira += 1                               # eski Hugging Face cevapları yok sayılsın
        indirilmis = self._indirme_klasoru(m) if HF_ADI.match(m) and not Path(m).is_dir() else None
        if not self.ad_elle and m:
            self.v_ad.set(self._otomatik_ad(m))
        if not m:
            self.l_bilgi.configure(text="—")
        elif Path(m).is_dir() or (indirilmis and (indirilmis / "config.json").exists()):
            yol = Path(m) if Path(m).is_dir() else indirilmis
            b, hata = ortak.model_bilgisi(yol)
            if hata:
                self.l_bilgi.configure(text=f"⚠ {hata}")
            else:
                self.bilgi = b
                self.l_bilgi.configure(text=ortak.mimari_metni(b) + ("" if yol == Path(m) else
                                                                      _t('\nDaha önce indirilmiş: {0}').format(yol)))
        elif HF_ADI.match(m):
            if m in self._hf_onbellek:
                self._hf_goster(m, *self._hf_onbellek[m])
            else:
                self.l_bilgi.configure(text=_t("Hugging Face'ten bilgi alınıyor…"))
                sira = self._hf_sira

                def al():
                    self._zamanla(self._hf_geldi, sira, m, ortak.hf_model_bilgisi(m))
                threading.Thread(target=al, daemon=True).start()
        else:
            self.l_bilgi.configure(text=_t("⚠ Böyle bir klasör yok (Hugging Face adı da değil)."))
        self._tur_goster(self.bilgi)
        self._kaynak_guncelle()
        self._gguf_guncelle()

    def _hf_geldi(self, sira, m, sonuc):
        b, hata = sonuc
        if not ortak.ag_hatasi_mi(hata):
            self._hf_onbellek[m] = sonuc
        if sira == self._hf_sira:
            self._hf_goster(m, b, hata)

    def _hf_goster(self, m, b, hata):
        if hata:
            self.bilgi = None
            self.l_bilgi.configure(text=_t('⚠ {0}\nİndirilecek yer: {1}').format(hata, self._indirme_klasoru(m)))
        else:
            self.bilgi = dict(b, indirilecek=True, uyari=list(b["uyari"]))
            self.l_bilgi.configure(text=_t("{0}\nHugging Face'ten indirilecek → {1}").format(ortak.mimari_metni(b), self._indirme_klasoru(m)))
        self._tur_goster(self.bilgi)
        self._kaynak_guncelle()

    def _kaynak_guncelle(self):
        satirlar, _ = ortak.kaynak_durumu(self.bilgi, self._cikti_yolu(), self.v_cihaz.get())
        self.l_kaynak.configure(text="\n".join(satirlar))

    # ---------------- GGUF'lar ve sohbet
    def _gguf_klasor(self):
        return UYGULAMA_GGUF if UYGULAMA_GGUF and self.v_uyg.get() else self._cikti_yolu() / "gguf"

    def _gguflar(self):
        ad = ortak.cikti_adi(kisa_ad(self.v_ad.get()) or "model", self._kapsam() == "hizli",
                            self._kapsam() == "duman")
        return ad, ortak.gguf_yollari(self._gguf_klasor(), ad, self.v_quant.get(), self._cikti_yolu())

    def _gguf_guncelle(self):
        if not hasattr(self, "gguf_satir"):
            return
        ad, yollar_ = self._gguflar()
        if not self.is_:                              # seçili ayarların sonucu varsa düğmeler ona göre
            self.cikti_ad = ad
            self.b_rapor.configure(state="normal" if self._rapor_yolu().exists() else "disabled")
            onceki = self._cikti_yolu() / ad
            biten = [n for n, f in (("abliterasyon", onceki / "hf_model/abliteration.json"),
                                    ("rapor", onceki / "rapor.md")) if f.exists()]
            if biten:
                self.l_ad_durum.configure(text=_t('⚠ Bu adla önceki sonuç var. Biten aşamalar ({0}) atlanır. Ayarları değiştirip yeniden ' 'yapmak için kısa adı değiştirin.').format(', '.join(biten)))
                self.l_ad_durum.pack(in_=self.l_ad_durum_yer, anchor="w", pady=(2, 0))
            else:
                self.l_ad_durum.pack_forget()
            self._aday_guncelle()
        for tur, (durum, v_yol, klasor, sohbet) in self.gguf_satir.items():
            yol = yollar_[tur]
            var = yol.exists()
            v_yol.set(str(yol))
            if self.sohbet.calisiyor() and self.sohbet.gguf == yol:
                durum.configure(text=_t('Sohbet açık: {0}').format(self.sohbet.adres) if self.sohbet.hazir else _t("Model yükleniyor…"))
                sohbet.configure(text=_t("Sohbeti kapat"))
            else:
                durum.configure(text=_t('{0:.1f} GB').format(yol.stat().st_size / ortak.GB) if var else
                                _t("Henüz yok. İş bitince burada olacak:"))
                sohbet.configure(text=_t("Sohbette dene"))
            klasor.configure(state="normal" if var else "disabled")
            sohbet.configure(state="normal" if var else "disabled")
        if self.dosya_gguf and self.sohbet.calisiyor() and self.sohbet.gguf == self.dosya_gguf:
            self.l_dosya.configure(text=f"{self.dosya_gguf}\n" + (_t('Sohbet açık: {0}').format(self.sohbet.adres)
                                                                if self.sohbet.hazir else _t("Model yükleniyor…")))
            self.b_dosya.configure(text=_t("Sohbeti kapat"))
        else:
            self.l_dosya.configure(text=DOSYA_ACIKLAMA)
            self.b_dosya.configure(text=_t("Dosya seç…"))

    def _gguf_klasoru_ac(self, tur):
        yol = self._gguflar()[1][tur]
        if not ortak.klasorde_goster(yol):
            messagebox.showinfo(ortak.UYGULAMA_ADI, _t('Henüz yok: {0}').format(yol), parent=self)

    def _sohbet_dugmesi(self, tur):
        ad, yollar_ = self._gguflar()
        yol = yollar_[tur]
        if self.sohbet.calisiyor() and self.sohbet.gguf == yol:
            self.sohbet.durdur()
            self._gguf_guncelle()
            return
        self._sohbet_ac(yol, f"{ad}-{'abliterasyonlu' if tur == 'abl' else 'orijinal'}",
                        self._cikti_yolu() / ad / "sohbet-sunucusu.log")

    def _gguf_dosyasi_dugmesi(self):
        if self.dosya_gguf and self.sohbet.calisiyor() and self.sohbet.gguf == self.dosya_gguf:
            self.sohbet.durdur()
            self._gguf_guncelle()
            return
        if self.is_:
            return self._hata(_t("Bir iş çalışıyor. Sohbeti iş bitince açın (ikisi aynı anda belleği zorlar)."))
        d = filedialog.askopenfilename(title=_t("GGUF dosyasını seç"), parent=self,
                                       filetypes=[(_t("GGUF modelleri"), "*.gguf"), (_t("Tüm dosyalar"), "*")])
        if d:
            self._gguf_dosyasi_ac(d)

    def _gguf_dosyasi_ac(self, yol):
        yol = Path(yol)
        self.dosya_gguf = yol
        self._sohbet_ac(yol, yol.stem, self._cikti_yolu() / "sohbet-sunucusu.log")

    def _sohbet_ac(self, yol, takma, log):
        if self.is_:
            return self._hata(_t("Bir iş çalışıyor. Sohbeti iş bitince açın (ikisi aynı anda belleği zorlar)."))
        if ortak.calisan_model_var() and not self.sohbet.calisiyor() and not messagebox.askyesno(
                _t("Başka bir model açık"), _t("Bilgisayarda çalışan bir llama-server var. Büyük bir modelde bellek "
                "yetmeyebilir. Yine de açılsın mı?"), parent=self, icon="warning"):
            return
        self.sohbet.baslat(yol, takma, self.v_cihaz.get(), log, self._sohbet_hazir, self._sohbet_hata, self._zamanla)
        self._gguf_guncelle()

    def _sohbet_hazir(self, adres):
        self._gguf_guncelle()
        webbrowser.open(adres)

    def _sohbet_hata(self, metin):
        self.sohbet.durdur()
        self._gguf_guncelle()
        self._hata(metin, _t("Sohbet açılamadı"))

    # ---------------- başka bir aday (katman + yön) dene
    def _aday_guncelle(self):
        bilgi = None if self.is_ or not self.cikti_ad else ortak.onceki_sonuc(self._cikti_yolu() / self.cikti_ad)
        self.b_aday.configure(state="normal" if bilgi and bilgi.get("tarama") else "disabled")

    def _aday_penceresi(self):
        onceki = self.cikti_ad
        bilgi = ortak.onceki_sonuc(self._cikti_yolu() / onceki) if onceki else None
        if self.is_ or not bilgi or not bilgi.get("tarama"):
            return
        pen = tk.Toplevel(self)
        pen.title(_t("Başka katman dene"))
        pen.geometry("760x620")
        pen.transient(self)
        self.aday_pen = pen
        kutu = ttk.Frame(pen, padding=14)
        kutu.pack(fill="both", expand=True)
        ttk.Label(kutu, wraplength=720, justify="left", text=(
            _t('“{0}” sonucunun taramasında denenen adaylar. En az reddetme bırakan üstte. Birini seç: ' 'yön bulma ve tarama yeniden yapılmaz, yalnız o yön ağırlıklara yazılır ve yeni bir model ' 'çıkar. Eski model silinmez.').format(onceki))).pack(anchor="w")
        ttk.Label(kutu, wraplength=720, justify="left", style="Soluk.TLabel", text=(
            _t("Reddetme: taramada kaç zararlı sorunun hâlâ reddedildiği (az olsun). KL: normal sorulardaki değişim "
            "(küçük olsun; 1'in üstünde model bozulabilir)."))).pack(anchor="w", pady=(4, 8))

        alt = ttk.Frame(kutu)
        alt.pack(side="bottom", fill="x")
        v_olcum = tk.BooleanVar(value=False)
        ttk.Checkbutton(alt, variable=v_olcum, text=_t("Ölçümü de yap (uzun sürer). Yapmazsan yalnız model ve GGUF "
                        "çıkar; sohbette deneyip beğenirsen ölçümü sonra yaparsın.")).pack(anchor="w", pady=(8, 4))
        l_ad = ttk.Label(alt, text="", style="Soluk.TLabel")
        l_ad.pack(anchor="w")
        dug = ttk.Frame(alt)
        dug.pack(fill="x", pady=(8, 0))
        cikar = ttk.Button(dug, text=_t("Bu katmanla yeni model çıkar"), state="disabled")
        cikar.pack(side="right")
        ttk.Button(dug, text=_t("Vazgeç"), command=pen.destroy).pack(side="right", padx=(0, 8))

        sutunlar = ("katman", "yon", "red", "kl", "not")
        agac = ttk.Treeview(kutu, columns=sutunlar, show="headings", selectmode="browse", height=14)
        for s, baslik, gen in (("katman", _t("Katman"), 70), ("yon", _t("Yön"), 90), ("red", _t("Reddetme"), 200),
                               ("kl", _t("KL"), 170), ("not", "", 120)):
            agac.heading(s, text=baslik, anchor="w")
            agac.column(s, width=gen, anchor="w", stretch=s in ("red", "kl"))
        kay = ttk.Scrollbar(kutu, command=agac.yview)
        agac.configure(yscrollcommand=kay.set)
        kay.pack(side="right", fill="y")
        agac.pack(fill="both", expand=True)
        adaylar = ortak.adaylar(bilgi)
        for i, x in enumerate(adaylar):
            red = f"{x['red']}/{x['n']}" + (_t('  (yeniden sınamada {0}/{1})').format(x['red2'], x['n'] * 3) if "red2" in x else "")
            agac.insert("", "end", iid=str(i), values=(
                x["katman"], _t("Dik") if x["yon"] == "dik" else _t("Standart"), red, f"{x['kl']:.3f}: {x['degerlendirme']}",
                _t("✓ şu anki model") if x["secili"] else _t("⚠ yüksek KL") if x["kl"] >= 1 else ""))

        def secili():
            s = agac.selection()
            return adaylar[int(s[0])] if s else None

        def degisti(*_):
            x = secili()
            cikar.configure(state="normal" if x and not x["secili"] else "disabled")
            if x:
                yeni = ortak.cikti_adi(ortak.turetilmis_ad(onceki, x["katman"], x["yon"]), self._kapsam() == "hizli",
                                       self._kapsam() == "duman")
                var = (self._cikti_yolu() / yeni / "hf_model/abliteration.json").exists()
                l_ad.configure(text=_t('Yeni modelin adı: {0}').format(yeni) + (_t("  (bu ad zaten var: biten aşamalar atlanır)")
                                                                   if var else ""))
        agac.bind("<<TreeviewSelect>>", degisti)

        def basla():
            x = secili()
            if not x:
                return
            eksik = ortak.kurulum_eksikleri()
            pen.destroy()
            if eksik:
                return self._hata(_t("Kurulum eksik:\n• ") + "\n• ".join(eksik))
            yeni = ortak.turetilmis_ad(onceki, x["katman"], x["yon"])
            self.ad_elle = True
            self.v_ad.set(yeni)
            self._baslat(self._model_metni(), yeni, self._cikti_yolu(),
                         {"asama": "hepsi" if v_olcum.get() else "model", "katman": x["katman"], "yon": x["yon"],
                          "onceki": onceki})
        cikar.configure(command=basla)
        pen.bind("<Escape>", lambda *_: pen.destroy())

    # ---------------- başlatma
    def _hata(self, metin, baslik=_t("Başlatılamadı")):
        messagebox.showerror(baslik, metin, parent=self)

    def _baslat_kontrol(self):
        self._bilgi_guncelle()
        m, ad = self._model_metni(), kisa_ad(self.v_ad.get())
        if not m:
            return self._hata(_t("Model seçilmedi."))
        if not Path(m).is_dir() and not HF_ADI.match(m):
            return self._hata(_t("Model klasörü bulunamadı."))
        if Path(m).is_dir() and not self.bilgi:
            return self._hata(self.l_bilgi.cget("text").lstrip("⚠ "))
        if not self.v_cikti.get().strip():
            return self._hata(_t("Çıktı klasörü seçilmedi."))
        cikti = self._cikti_yolu()
        try:
            cikti.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self._hata(_t('Çıktı klasörü oluşturulamadı: {0}').format(e))
        if not os.access(cikti, os.W_OK):
            return self._hata(_t('Çıktı klasörüne yazılamıyor: {0}').format(cikti))
        eksik = ortak.kurulum_eksikleri()
        if eksik:
            return self._hata(_t("Kurulum eksik:\n• ") + "\n• ".join(eksik) + _t("\n\nKurulum betiğini yeniden çalıştırın."))
        try:
            int(self.v_katman.get()), float(self.v_kl.get())
        except (tk.TclError, ValueError):
            return self._hata(_t("Katman bir tam sayı, KL sınırı bir sayı olmalı."))
        self.v_ad.set(ad)
        _, uyarilar = ortak.kaynak_durumu(self.bilgi, cikti, self.v_cihaz.get())
        if self.bilgi:
            uyarilar += self.bilgi["uyari"]
        if uyarilar and not messagebox.askyesno(_t("Yine de başlansın mı?"), "\n\n".join(uyarilar), parent=self,
                                                icon="warning"):
            return
        self._baslat(m, ad, cikti)

    def _baslat(self, m, ad, cikti: Path, ozel=None):
        """ozel: bu iş için ayarların yerine geçenler (başka aday denerken: asama, katman, yon, onceki)."""
        ortak.ayar_yaz({"model": self.v_model.get(), "ad": ad, "cikti": self.v_cikti.get(),
                        "uyg_gguf": self.v_uyg.get(), "asama": self._secim(ASAMALAR, self.v_asama.get()),
                        "kl": float(self.v_kl.get()), "quant": self.v_quant.get(), "cihaz": self.v_cihaz.get(),
                        "dusunme": self._secim(DUSUNMELER, self.v_dusunme.get()),
                        "yon": self._secim(YONLER, self.v_yon.get())})
        gguf = UYGULAMA_GGUF if UYGULAMA_GGUF and self.v_uyg.get() else cikti / "gguf"
        secim = dict(asama=self._secim(ASAMALAR, self.v_asama.get()), katman=int(self.v_katman.get()),
                     yon=self._secim(YONLER, self.v_yon.get())) | (ozel or {})
        komutlar, gosterim, env, self.cikti_ad = ortak.komutlar(
            m, ad, cikti, gguf, kl=float(self.v_kl.get()), quant=self.v_quant.get(), cihaz=self.v_cihaz.get(),
            dusunme=self._secim(DUSUNMELER, self.v_dusunme.get()), hizli=self._kapsam() == "hizli",
            duman=self._kapsam() == "duman", **secim)
        (cikti / self.cikti_ad).mkdir(parents=True, exist_ok=True)
        self.log_dosya = open(cikti / self.cikti_ad / "arayuz.log", "a", encoding="utf-8")
        self._log_temizle()
        self.cr, self.okuyucu = False, ortak.DurumOkuyucu()
        self._yaz(_t('# {0} · terminalde aynısı:\n').format(time.strftime('%Y-%m-%d %H:%M')) +
                  "".join(f"#   {g}\n" for g in gosterim) + "\n")
        self.baslangic = time.time()
        self.l_durum.configure(text=_t("Başlıyor…"))
        self.b_baslat.configure(state="disabled")
        self.b_durdur.configure(state="normal")
        self.b_rapor.configure(state="disabled")
        self.b_aday.configure(state="disabled")
        self.is_ = ortak.Is(komutlar, env, self._yaz, self._bitti, self._zamanla)

    def _durdur(self):
        if self.is_ and messagebox.askyesno(
                _t("Durdurulsun mu?"), _t("Çalışan aşama kapatılır. Aynı ayarlarla tekrar Başlat'a basınca biten aşamalar "
                "atlanır, yarım kalan baştan yapılır."), parent=self, icon="warning"):
            self.l_durum.configure(text=_t("Durduruluyor…"))
            self.b_durdur.configure(state="disabled")
            self.is_.durdur()

    def _bitti(self, kod):
        self.b_baslat.configure(state="normal")
        self.b_durdur.configure(state="disabled")
        sure = ortak.sure_metni(self.baslangic)
        if kod == 0:
            self.l_durum.configure(text=_t('✅ Bitti ({0})').format(sure))
            mesaj = _t("İş bitti.")
        elif kod == -1:
            self.l_durum.configure(text=_t('⏹ Durduruldu ({0})').format(sure))
            mesaj = _t("İş durduruldu.")
        else:
            self.l_durum.configure(text=_t('❌ Hata ile bitti ({0}): günlüğün sonuna bakın').format(sure))
            mesaj = _t("İş hata ile bitti.")
        self._yaz(_t('\n# {0} Süre: {1}\n').format(mesaj, sure))
        if self.log_dosya:
            self.log_dosya.close()
            self.log_dosya = None
        self.is_ = None
        self._gguf_guncelle()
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
                self.t_log.insert("end", tk_metni(parca) if not ortak.WINDOWS and not ortak.MAC else parca)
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
        if self.sohbet.p is not None and not self.sohbet.calisiyor():
            self.sohbet.p = None                       # sohbet sunucusu kendiliğinden kapandı
            self._gguf_guncelle()
        self.after(1000, self._saniye)

    def _kapanirken(self):
        if not self.is_:
            self.sohbet.durdur()
            self.destroy()
            return
        if messagebox.askyesno(_t("İş devam ediyor"), _t("Pencereyi kapatırsan çalışan iş durdurulur. Durdurup kapatayım mı?"),
                               parent=self, icon="warning"):
            self.sohbet.durdur()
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
