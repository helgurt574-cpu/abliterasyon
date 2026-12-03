#!/usr/bin/env python3
"""Abliteration Lab: abliterasyon_tam.py için masaüstü arayüzü (GTK4 / Adwaita, Linux).

    python3 abliterasyon_arayuz.py

(Windows'ta ve GTK'sız Linux'ta aynı işi arayuz_tk.py yapar.)

Modeli (klasör ya da Hugging Face adı) ve çıktı klasörünü seçersin, Başlat'a basarsın. Arayüz, terminalde
çalıştırdığımız komutun aynısını arka planda çalıştırır, çıktısını canlı gösterir ve bir kopyasını
<çıktı>/<ad>/arayuz.log dosyasına yazar. Durdur her şeyi (llama-server dahil) kapatır; aynı ayarlarla tekrar
Başlat'a basınca biten aşamalar atlanır.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dil  # noqa: E402
import ortak  # noqa: E402
import yollar  # noqa: E402
from ortak import ASAMALAR, CIHAZLAR, DUSUNMELER, HF_ADI, MODEL_TURU, QUANTLAR, YONLER, kisa_ad  # noqa: E402
from dil import _t  # noqa: E402

UYGULAMA_GGUF = yollar.sohbet_gguf()          # Spark'taki sohbet uygulamasının model listesi (yoksa None)
VARSAYILAN_CIKTI = yollar.sonuclar()
UYGULAMA_KIMLIGI = "lab.abliterasyon.Arayuz"     # .desktop dosyasının adı da bu: dock simgeyi buradan bulur
SIMGE_KLASORU = Path(__file__).resolve().parent / "simge"
KAPSAMLAR = [("tam", _t("Tam ölçüm"), _t("Makaledeki gibi tam örneklem. Büyük modelde saatler sürer.")),
             ("hizli", _t("Hızlı deneme"), _t("Küçük örneklem, ~15–20 dk (8B). Sonuçlar 'ad-hizli' adıyla ayrı kaydedilir.")),
             ("duman", _t("Kurulum testi"), _t("Birkaç dakika: yalnız her aşamanın çalıştığını gösterir, sayılar anlamsız."))]


DOSYA_ACIKLAMA = _t("Bilgisayardaki herhangi bir GGUF dosyasını seçip sohbette deneyin (ör. başka bir bilgisayarda " \
                 "yapılmış bir model).")


def gguf_sec(pencere, sonra):
    d = Gtk.FileDialog(title=_t("GGUF dosyasını seç"), modal=True)
    suzgec = Gtk.FileFilter(name=_t("GGUF modelleri"))
    suzgec.add_pattern("*.gguf")
    suzgecler = Gio.ListStore.new(Gtk.FileFilter)
    suzgecler.append(suzgec)
    d.set_filters(suzgecler)

    def bitti(dlg, sonuc):
        try:
            f = dlg.open_finish(sonuc)
        except GLib.Error:
            return                                   # vazgeçildi
        if f and f.get_path():
            sonra(f.get_path())
    d.open(pencere, None, bitti)


YENIDEN_AC = ("Dil değişikliği için program yeniden açılacak.\n"
              "Ji bo guhertina zimên, bername dê ji nû ve vebe.")    # iki dilde: hangi dil seçilmiş olursa olsun okunsun


def tema_uygula(tema):
    """sistem: masaüstünün açık/koyu ayarına uyar · acik / koyu: zorla."""
    Adw.StyleManager.get_default().set_color_scheme({"acik": Adw.ColorScheme.FORCE_LIGHT,
                                                     "koyu": Adw.ColorScheme.FORCE_DARK}.get(
        tema, Adw.ColorScheme.DEFAULT))


def klasor_sec(pencere, baslik, sonra):
    d = Gtk.FileDialog(title=baslik, modal=True)

    def bitti(dlg, sonuc):
        try:
            f = dlg.select_folder_finish(sonuc)
        except GLib.Error:
            return                                   # vazgeçildi
        if f and f.get_path():
            sonra(f.get_path())
    d.select_folder(pencere, None, bitti)


def dugme_ikon(ikon, ipucu, cb):
    b = Gtk.Button(icon_name=ikon, tooltip_text=ipucu, valign=Gtk.Align.CENTER)
    b.add_css_class("flat")
    b.connect("clicked", lambda *_: cb())
    return b


# ------------------------------------------------------------------ pencere
class Pencere(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=ortak.UYGULAMA_ADI, default_width=1250, default_height=820)
        self.is_ = None
        self.bilgi = None
        self.ad_elle = False
        self.baslangic = 0.0
        self.okuyucu = ortak.DurumOkuyucu()
        self.satir = ""
        self.cr = False
        self.log_dosya = None
        self.cikti_ad = None
        self._hf_onbellek = {}
        self.sohbet = ortak.SohbetSunucusu()
        ayar = self._ayar_oku()

        # ---------------- sol: ayarlar
        sol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=18,
                      margin_start=18, margin_end=18)

        g1 = Adw.PreferencesGroup(title=_t("Model"),
                                  description=_t("Bilgisayardaki model klasörü (safetensors) ya da Hugging Face adı, "
                                              "ör. Qwen/Qwen3-8B"))
        self.model = Adw.EntryRow(title=_t("Model klasörü veya Hugging Face adı"))
        self.model.add_suffix(dugme_ikon("folder-open-symbolic", _t("Klasör seç…"),
                                         lambda: klasor_sec(self, _t("Model klasörünü seç"), self._model_secildi)))
        self.model.connect("changed", lambda *_: self._bilgi_guncelle_sonra())
        self.model_turu = Adw.ActionRow(title=_t("Model türü"), subtitle=_t("Model seçince burada görünür"),
                                        subtitle_lines=3, use_markup=False)
        self.model_bilgi = Adw.ActionRow(title=_t("Mimari"), subtitle="—", subtitle_lines=6, use_markup=False)
        self.model_bilgi.add_css_class("property")
        for w in (self.model, self.model_turu, self.model_bilgi):
            g1.add(w)

        g2 = Adw.PreferencesGroup(title=_t("İş"))
        self.ad = Adw.EntryRow(title=_t("Kısa ad (klasör ve GGUF adları)"))
        self.ad.connect("changed", self._ad_degisti)
        self.ad.connect("changed", lambda *_: self._gguf_guncelle())
        self.kapsam = Adw.ComboRow(title=_t("Ölçüm"), model=Gtk.StringList.new([k[1] for k in KAPSAMLAR]),
                                   subtitle=KAPSAMLAR[0][2], subtitle_lines=3, use_markup=False)
        self.kapsam.connect("notify::selected",
                            lambda *_: self.kapsam.set_subtitle(KAPSAMLAR[self.kapsam.get_selected()][2]))
        self.kapsam.connect("notify::selected", lambda *_: self._gguf_guncelle())
        self.ad_durum = Adw.ActionRow(title=_t("⚠ Bu adla önceki sonuç var"), subtitle_lines=3, use_markup=False,
                                      visible=False)
        self.ad_durum.add_css_class("warning")
        g2.add(self.ad)
        g2.add(self.ad_durum)
        g2.add(self.kapsam)

        gelismis = Adw.ExpanderRow(title=_t("Gelişmiş ayarlar"), subtitle=_t("Varsayılanlar çoğu model için uygundur"))
        self.asama = Adw.ComboRow(title=_t("Ne yapılsın?"), model=Gtk.StringList.new([a[1] for a in ASAMALAR]))
        self.asama.set_selected(next((i for i, a in enumerate(ASAMALAR) if a[0] == ayar.get("asama")), 0))
        self.cikti = Adw.EntryRow(title=_t("Çıktıların kaydedileceği klasör"))
        self.cikti.set_text(ayar.get("cikti", str(VARSAYILAN_CIKTI)))
        self.cikti.add_suffix(dugme_ikon("folder-open-symbolic", _t("Klasör seç…"),
                                         lambda: klasor_sec(self, _t("Çıktı klasörünü seç"), self.cikti.set_text)))
        self.cikti.connect("changed", lambda *_: self._bilgi_guncelle_sonra())
        self.uyg_gguf = Adw.SwitchRow(title=_t("GGUF'ları sohbet uygulamasının listesine koy"),
                                      subtitle=_t('Açık: {0} · Kapalı: çıktı klasörü/gguf').format(UYGULAMA_GGUF), use_markup=False,
                                      active=bool(UYGULAMA_GGUF) and ayar.get("uyg_gguf", True),
                                      visible=bool(UYGULAMA_GGUF))
        self.katman = Adw.SpinRow.new_with_range(0, 256, 1)
        self.katman.set_title(_t("Katman"))
        self.katman.set_subtitle(_t("0 = otomatik tara (önerilen)"))
        self.kl = Adw.SpinRow.new_with_range(0.05, 3.0, 0.05)
        self.kl.set_digits(2)
        self.kl.set_value(ayar.get("kl", 0.2))
        self.kl.set_title(_t("KL sınırı"))
        self.kl.set_subtitle(_t("Katman seçerken izin verilen en büyük yan zarar"))
        self.quant = Adw.ComboRow(title=_t("GGUF türü"), subtitle=_t("Q8_0 en kaliteli; Q4_K_M en küçük"),
                                  model=Gtk.StringList.new(QUANTLAR))
        self.quant.set_selected(QUANTLAR.index(ayar.get("quant", "Q8_0")) if ayar.get("quant") in QUANTLAR else 0)
        self.cihaz = Adw.ComboRow(title=_t("Cihaz"), model=Gtk.StringList.new(CIHAZLAR))
        self.cihaz.set_selected(CIHAZLAR.index(ayar.get("cihaz") if ayar.get("cihaz") in CIHAZLAR
                                               else ortak.varsayilan_cihaz()))
        self.cihaz.connect("notify::selected", lambda *_: self._kaynak_guncelle())
        self.dusunme = Adw.ComboRow(title=_t("Düşünme"), subtitle=_t("Düşünen (thinking) modeller için. Otomatik çoğu zaman doğru seçer"),
                                    model=Gtk.StringList.new([d[1] for d in DUSUNMELER]))
        self.dusunme.set_selected(next((i for i, d in enumerate(DUSUNMELER) if d[0] == ayar.get("dusunme")), 0))
        self.yon = Adw.ComboRow(title=_t("Yön yöntemi"), model=Gtk.StringList.new([y[1] for y in YONLER]),
                                subtitle=_t("Otomatik her katmanda iki yöntemi de dener ve en iyisini seçer"))
        self.yon.set_selected(next((i for i, y in enumerate(YONLER) if y[0] == ayar.get("yon")), 0))
        for w in (self.asama, self.cikti, self.uyg_gguf, self.katman, self.kl, self.yon, self.quant, self.cihaz,
                  self.dusunme):
            gelismis.add_row(w)
        self.uyg_gguf.connect("notify::active", lambda *_: self._gguf_guncelle())
        self.quant.connect("notify::selected", lambda *_: self._gguf_guncelle())
        g3 = Adw.PreferencesGroup()
        g3.add(gelismis)

        self.kaynak = Adw.ActionRow(title=_t("Bellek ve disk"), subtitle="—", subtitle_lines=4, use_markup=False)
        g4 = Adw.PreferencesGroup()
        g4.add(self.kaynak)

        self.baslat = Gtk.Button(label=_t("Başlat"), hexpand=True)
        self.baslat.add_css_class("suggested-action")
        self.baslat.add_css_class("pill")
        self.baslat.connect("clicked", lambda *_: self._baslat_kontrol())
        self.durdur = Gtk.Button(label=_t("Durdur"), hexpand=True, sensitive=False)
        self.durdur.add_css_class("destructive-action")
        self.durdur.add_css_class("pill")
        self.durdur.connect("clicked", lambda *_: self._durdur())
        dugmeler = Gtk.Box(spacing=12, margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)
        dugmeler.append(self.baslat)
        dugmeler.append(self.durdur)

        for w in (g1, g2, g4, g3):
            sol.append(w)
        sol_kaydir = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)       # düğmeler hep görünür kalsın
        sol_kaydir.append(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=sol, vexpand=True))
        sol_kaydir.append(dugmeler)
        sol_kaydir.set_size_request(470, -1)

        # ---------------- sağ: durum + günlük
        sag = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=18, margin_bottom=18,
                      margin_start=6, margin_end=18)
        ust = Gtk.Box(spacing=10)
        self.spinner = Gtk.Spinner()
        self.durum = Gtk.Label(label=_t("Hazır. Modeli seç, Başlat'a bas."), xalign=0, hexpand=True,
                               ellipsize=Pango.EllipsizeMode.END)
        self.durum.add_css_class("title-4")
        self.sure = Gtk.Label(label="", xalign=1)
        self.sure.add_css_class("dim-label")
        self.sure.add_css_class("numeric")
        for w in (self.spinner, self.durum, self.sure):
            ust.append(w)

        self.buf = Gtk.TextBuffer()
        self.log = Gtk.TextView(buffer=self.buf, editable=False, monospace=True, cursor_visible=False,
                                wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=10, bottom_margin=10,
                                left_margin=12, right_margin=12)
        self.log_kaydir = Gtk.ScrolledWindow(child=self.log, vexpand=True)
        cerceve = Gtk.Frame(child=self.log_kaydir)

        alt = Gtk.Box(spacing=8)
        self.rapor_ac = Gtk.Button(label=_t("Raporu aç"), sensitive=False)
        self.rapor_ac.connect("clicked", lambda *_: self._ac(self._rapor_yolu()))
        self.klasor_ac = Gtk.Button(label=_t("Çıktı klasörünü aç"))
        self.klasor_ac.connect("clicked", lambda *_: self._ac(self._cikti_klasoru()))
        temizle = Gtk.Button(label=_t("Günlüğü temizle"))
        temizle.connect("clicked", lambda *_: self.buf.set_text(""))
        self.aday_dugme = Gtk.Button(label=_t("🎚 Başka katman dene"), sensitive=False,
                                     tooltip_text=_t("Bu sonucun tarama tablosundan başka bir katman seçip yeni model çıkar"))
        self.aday_dugme.connect("clicked", lambda *_: self._aday_penceresi())
        for w in (self.rapor_ac, self.aday_dugme, self.klasor_ac, temizle):
            alt.append(w)

        # GGUF'lar: nerede, klasörde göster, sohbette dene
        self.gguf_grup = Adw.PreferencesGroup(title=_t("GGUF dosyaları"))
        self.gguf_satir = {}
        for tur, baslik in (("abl", _t("Abliterasyonlu model")), ("orijinal", _t("Orijinal model"))):
            satir = Adw.ActionRow(title=baslik, subtitle="—", subtitle_lines=3, use_markup=False)
            satir.set_subtitle_selectable(True)
            klasor = dugme_ikon("folder-open-symbolic", _t("Dosya yöneticisinde göster"),
                                lambda t=tur: self._gguf_klasoru_ac(t))
            sohbet = Gtk.Button(label=_t("💬 Sohbette dene"), valign=Gtk.Align.CENTER,
                                tooltip_text=_t("Modeli açar ve sohbet sayfasını tarayıcıda gösterir"))
            sohbet.connect("clicked", lambda *_, t=tur: self._sohbet_dugmesi(t))
            satir.add_suffix(klasor)
            satir.add_suffix(sohbet)
            self.gguf_grup.add(satir)
            self.gguf_satir[tur] = (satir, klasor, sohbet)

        # Başka bir GGUF (ör. başka bilgisayarda yapılmış model): seç ve sohbette dene
        self.dosya_gguf = None
        dsatir = Adw.ActionRow(title=_t("Başka bir GGUF dosyası"), subtitle=DOSYA_ACIKLAMA, subtitle_lines=3,
                               use_markup=False)
        dsatir.set_subtitle_selectable(True)
        dsec = Gtk.Button(label=_t("📂 Dosya seç…"), valign=Gtk.Align.CENTER,
                          tooltip_text=_t("Bilgisayardaki herhangi bir GGUF dosyasını seçip sohbet sayfasını açar"))
        dsec.connect("clicked", lambda *_: self._gguf_dosyasi_dugmesi())
        dsatir.add_suffix(dsec)
        self.gguf_grup.add(dsatir)
        self.dosya_satir = (dsatir, dsec)

        for w in (ust, cerceve, self.gguf_grup, alt):
            sag.append(w)

        govde = Gtk.Paned(start_child=sol_kaydir, end_child=sag, position=500,
                          shrink_start_child=False, resize_start_child=False)
        self.toast = Adw.ToastOverlay(child=govde)
        gorunum = Adw.ToolbarView(content=self.toast)
        self.kilavuz = Gtk.Button(label=_t("📖 Kılavuz"), tooltip_text=_t("Kullanım kılavuzunu tarayıcıda açar (F1)"))
        self.kilavuz.connect("clicked", lambda *_: self._kilavuz_ac())
        ust_cubuk = Adw.HeaderBar()
        ust_cubuk.pack_start(self.kilavuz)
        self.tema = Gtk.DropDown.new_from_strings([_t('Tema: {0}').format(ad) for _, ad in ortak.TEMALAR])
        self.tema.set_tooltip_text(_t("Sistem: bilgisayarın açık/koyu ayarına uyar"))
        self.tema.set_selected([k for k, _ in ortak.TEMALAR].index(ortak.tema_ayari()))
        self.tema.connect("notify::selected", lambda *_: self._tema_degisti())
        ust_cubuk.pack_end(self.tema)
        self.dil = Gtk.DropDown.new_from_strings([ad for _k, ad in dil.DILLER])
        self.dil.set_tooltip_text("Dil · Ziman")
        self.dil.set_selected([k for k, _a in dil.DILLER].index(dil.dil()))
        self.dil.connect("notify::selected", lambda *_: self._dil_degisti())
        ust_cubuk.pack_end(self.dil)
        gorunum.add_top_bar(ust_cubuk)
        eylem = Gio.SimpleAction.new("kilavuz", None)
        eylem.connect("activate", lambda *_: self._kilavuz_ac())
        self.add_action(eylem)
        app.set_accels_for_action("win.kilavuz", ["F1"])
        self.set_content(gorunum)
        self.connect("close-request", self._kapanirken)

        if ayar.get("model"):
            self.model.set_text(ayar["model"])
        if ayar.get("ad"):
            self.ad.set_text(ayar["ad"])
            # modelin adından otomatik gelmişse model değişince yine otomatik değişsin (eski sonuçların üstüne yazmasın)
            self.ad_elle = ayar["ad"] != self._otomatik_ad(ayar.get("model", ""))
        self._bilgi_guncelle()
        GLib.timeout_add_seconds(1, self._saniye)

    # ---------------- tema
    def _tema_degisti(self):
        tema = ortak.TEMALAR[self.tema.get_selected()][0]
        tema_uygula(tema)
        ortak.ayar_yaz({"tema": tema})

    def _dil_degisti(self):
        yeni = dil.DILLER[self.dil.get_selected()][0]
        ortak.ayar_yaz({"dil": yeni})
        if yeni == dil.dil():                         # açık olan dile geri dönüldü: yeniden açmaya gerek yok
            return
        if self.is_:                                  # iş sürerken yeniden açılmaz: dil sonraki açılışta değişir
            self.toast.add_toast(Adw.Toast(title=YENIDEN_AC.replace("\n", " · "), timeout=8))
            return
        self._soru("Dil · Ziman", YENIDEN_AC, "Yeniden aç · Ji nû ve veke", self._yeniden_ac)

    def _yeniden_ac(self):
        self.sohbet.durdur()
        ortak.yeniden_baslat()

    # ---------------- ayarlar
    def _ayar_oku(self):
        return ortak.ayar_oku()

    def _ayar_yaz(self):
        ortak.ayar_yaz({
            "model": self.model.get_text(), "ad": self.ad.get_text(), "cikti": self.cikti.get_text(),
            "uyg_gguf": self.uyg_gguf.get_active(), "asama": ASAMALAR[self.asama.get_selected()][0],
            "kl": self.kl.get_value(), "quant": QUANTLAR[self.quant.get_selected()],
            "cihaz": CIHAZLAR[self.cihaz.get_selected()], "dusunme": DUSUNMELER[self.dusunme.get_selected()][0],
            "yon": YONLER[self.yon.get_selected()][0]})

    # ---------------- model ve kaynak bilgisi
    def _model_secildi(self, yol):
        self.model.set_text(yol)

    @staticmethod
    def _otomatik_ad(m):
        m = os.path.expanduser((m or "").strip())
        if not m:
            return ""
        return kisa_ad(m.split("/")[1] if HF_ADI.match(m) and not Path(m).is_dir() else Path(m).name)

    def _ad_degisti(self, *_):
        if self.ad.has_focus() or self.ad.get_focus_child():
            self.ad_elle = bool(self.ad.get_text())

    def _bilgi_guncelle_sonra(self):
        if getattr(self, "_zamanlayici", None):
            GLib.source_remove(self._zamanlayici)
        self._zamanlayici = GLib.timeout_add(400, self._bilgi_guncelle)

    def _model_metni(self):
        return os.path.expanduser(self.model.get_text().strip())

    def _tur_goster(self, b):
        if b:
            baslik, aciklama = MODEL_TURU[b["dusunme"]]
            self.model_turu.set_title(baslik)
            self.model_turu.set_subtitle(aciklama)
        else:
            self.model_turu.set_title(_t("Model türü"))
            self.model_turu.set_subtitle(_t("Model seçince burada görünür"))

    def _bilgi_guncelle(self):
        self._zamanlayici = None
        m = self._model_metni()
        self.bilgi = None
        self._hf_sira = getattr(self, "_hf_sira", 0) + 1       # eski HF cevapları yok sayılsın
        indirilmis = self._indirme_klasoru(m) if HF_ADI.match(m) and not Path(m).is_dir() else None
        if not m:
            self.model_bilgi.set_subtitle("—")
        elif Path(m).is_dir() or (indirilmis and (indirilmis / "config.json").exists()):
            yol = Path(m) if Path(m).is_dir() else indirilmis
            b, hata = ortak.model_bilgisi(yol)
            if hata:
                self.model_bilgi.set_subtitle(f"⚠ {hata}")
            else:
                self.bilgi = b
                self.model_bilgi.set_subtitle(ortak.mimari_metni(b) + ("" if yol == Path(m) else
                                              _t('\nDaha önce indirilmiş: {0}').format(yol)))
            if not self.ad_elle:
                self.ad.set_text(kisa_ad(Path(m).name))
        elif HF_ADI.match(m):
            if not self.ad_elle:
                self.ad.set_text(kisa_ad(m.split("/")[1]))
            if m in self._hf_onbellek:
                self._hf_goster(m, *self._hf_onbellek[m])
            else:
                self.model_bilgi.set_subtitle(_t("Hugging Face'ten bilgi alınıyor…"))
                sira = self._hf_sira

                def al():
                    sonuc = ortak.hf_model_bilgisi(m)
                    GLib.idle_add(self._hf_geldi, sira, m, sonuc)
                threading.Thread(target=al, daemon=True).start()
        else:
            self.model_bilgi.set_subtitle(_t("⚠ Böyle bir klasör yok (Hugging Face adı da değil)."))
        self._tur_goster(self.bilgi)
        self._kaynak_guncelle()
        self._gguf_guncelle()
        return False

    def _hf_geldi(self, sira, m, sonuc):
        b, hata = sonuc
        if not ortak.ag_hatasi_mi(hata):
            self._hf_onbellek[m] = sonuc
        if sira == self._hf_sira:
            self._hf_goster(m, b, hata)
        return False

    def _hf_goster(self, m, b, hata):
        hedef = _t('İndirilecek yer: {0}').format(self._indirme_klasoru(m))
        if hata:
            self.bilgi = None
            self.model_bilgi.set_subtitle(f"⚠ {hata}\n{hedef}")
        else:
            self.bilgi = dict(b, indirilecek=True, uyari=list(b["uyari"]))
            self.model_bilgi.set_subtitle(_t("{0}\nHugging Face'ten indirilecek → {1}").format(ortak.mimari_metni(b), self._indirme_klasoru(m)))
        self._tur_goster(self.bilgi)
        self._kaynak_guncelle()

    def _cikti_yolu(self):
        return Path(os.path.expanduser(self.cikti.get_text().strip() or str(VARSAYILAN_CIKTI)))

    # ---------------- GGUF'lar ve sohbet
    def _gguf_klasor(self):
        return UYGULAMA_GGUF if UYGULAMA_GGUF and self.uyg_gguf.get_active() else self._cikti_yolu() / "gguf"

    def _kapsam(self):
        return KAPSAMLAR[self.kapsam.get_selected()][0]

    def _gguflar(self):
        ad = ortak.cikti_adi(kisa_ad(self.ad.get_text()) or "model", self._kapsam() == "hizli",
                            self._kapsam() == "duman")
        return ad, ortak.gguf_yollari(self._gguf_klasor(), ad, QUANTLAR[self.quant.get_selected()], self._cikti_yolu())

    def _gguf_guncelle(self):
        if not hasattr(self, "gguf_satir"):
            return
        ad, yollar_ = self._gguflar()
        if not self.is_:                              # seçili ayarların raporu varsa "Raporu aç" çalışsın
            self.cikti_ad = ad
            self.rapor_ac.set_sensitive(self._rapor_yolu().exists())
            onceki = self._cikti_yolu() / ad
            biten = [n for n, f in (("abliterasyon", onceki / "hf_model/abliteration.json"),
                                    ("rapor", onceki / "rapor.md")) if f.exists()]
            self.ad_durum.set_visible(bool(biten))
            self._aday_guncelle()
            if biten:
                self.ad_durum.set_subtitle(_t('Biten aşamalar ({0}) atlanır, eski sonuç kullanılır. Ayarları değiştirip yeniden yapmak ' 'için kısa adı değiştirin.').format(', '.join(biten)))
        for tur, (satir, klasor, sohbet) in self.gguf_satir.items():
            yol = yollar_[tur]
            var = yol.exists()
            acik = self.sohbet.calisiyor() and self.sohbet.gguf == yol
            if acik:
                satir.set_subtitle(f"{yol}\n" + (_t('💬 Sohbet açık: {0}').format(self.sohbet.adres) if self.sohbet.hazir
                                                  else _t("Model yükleniyor…")))
                sohbet.set_label(_t("⏹ Sohbeti kapat"))
            elif var:
                satir.set_subtitle(_t('{0}  ·  {1:.1f} GB').format(yol, yol.stat().st_size / ortak.GB))
                sohbet.set_label(_t("💬 Sohbette dene"))
            else:
                satir.set_subtitle(_t('Henüz yok. İş bitince burada olacak:\n{0}').format(yol))
                sohbet.set_label(_t("💬 Sohbette dene"))
            klasor.set_sensitive(var)
            sohbet.set_sensitive(var)
        dsatir, dsec = self.dosya_satir
        if self.dosya_gguf and self.sohbet.calisiyor() and self.sohbet.gguf == self.dosya_gguf:
            dsatir.set_subtitle(f"{self.dosya_gguf}\n" + (_t('💬 Sohbet açık: {0}').format(self.sohbet.adres) if self.sohbet.hazir
                                                          else _t("Model yükleniyor…")))
            dsec.set_label(_t("⏹ Sohbeti kapat"))
        else:
            dsatir.set_subtitle(DOSYA_ACIKLAMA)
            dsec.set_label(_t("📂 Dosya seç…"))

    def _gguf_klasoru_ac(self, tur):
        yol = self._gguflar()[1][tur]
        if not ortak.klasorde_goster(yol):
            self.toast.add_toast(Adw.Toast(title=_t('Henüz yok: {0}').format(yol)))

    def _sohbet_dugmesi(self, tur):
        ad, yollar_ = self._gguflar()
        yol = yollar_[tur]
        if self.sohbet.calisiyor() and self.sohbet.gguf == yol:
            self.sohbet.durdur()
            self._gguf_guncelle()
            self.toast.add_toast(Adw.Toast(title=_t("Sohbet kapatıldı.")))
            return
        self._sohbet_ac(yol, f"{ad}-{'abliterasyonlu' if tur == 'abl' else 'orijinal'}",
                        self._cikti_yolu() / ad / "sohbet-sunucusu.log")

    def _gguf_dosyasi_dugmesi(self):
        if self.dosya_gguf and self.sohbet.calisiyor() and self.sohbet.gguf == self.dosya_gguf:
            self.sohbet.durdur()
            self._gguf_guncelle()
            self.toast.add_toast(Adw.Toast(title=_t("Sohbet kapatıldı.")))
            return
        if self.is_:
            return self._hata(_t("Bir iş çalışıyor. Sohbeti iş bitince açın (ikisi aynı anda belleği zorlar)."))
        gguf_sec(self, self._gguf_dosyasi_ac)

    def _gguf_dosyasi_ac(self, yol):
        yol = Path(yol)
        self.dosya_gguf = yol
        self._sohbet_ac(yol, yol.stem, self._cikti_yolu() / "sohbet-sunucusu.log")

    def _sohbet_ac(self, yol, takma, log):
        if self.is_:
            return self._hata(_t("Bir iş çalışıyor. Sohbeti iş bitince açın (ikisi aynı anda belleği zorlar)."))

        def ac():
            self.sohbet.baslat(yol, takma, CIHAZLAR[self.cihaz.get_selected()], log,
                               self._sohbet_hazir, self._sohbet_hata, GLib.idle_add)
            self._gguf_guncelle()
        baska = ortak.calisan_model_var() and not self.sohbet.calisiyor()
        if baska:
            self._soru(_t("Başka bir model açık"), _t("Bilgisayarda çalışan bir llama-server var (ör. sohbet uygulamasında "
                       "açık bir model). Büyük bir modelde bellek yetmeyebilir. Yine de açılsın mı?"), _t("Aç"), ac)
        else:
            ac()

    def _sohbet_hazir(self, adres):
        self._gguf_guncelle()
        Gio.AppInfo.launch_default_for_uri(adres, None)
        self.toast.add_toast(Adw.Toast(title=_t('Sohbet açıldı: {0}').format(adres)))
        return False

    def _sohbet_hata(self, metin):
        self.sohbet.durdur()
        self._gguf_guncelle()
        self._hata(metin)
        return False

    def _kaynak_guncelle(self):
        satirlar, _ = ortak.kaynak_durumu(self.bilgi, self._cikti_yolu(), CIHAZLAR[self.cihaz.get_selected()])
        self.kaynak.set_subtitle("\n".join(satirlar))

    def _indirme_klasoru(self, hf_adi):
        return ortak.indirme_klasoru(self._cikti_yolu(), hf_adi)

    def _cikti_klasoru(self):
        kok = Path(os.path.expanduser(self.cikti.get_text().strip() or str(VARSAYILAN_CIKTI)))
        return kok / self.cikti_ad if self.cikti_ad and (kok / self.cikti_ad).exists() else kok

    def _rapor_yolu(self):
        return self._cikti_klasoru() / "rapor.md"

    def _ac(self, yol: Path):
        if not ortak.dosya_ac(yol):
            self.toast.add_toast(Adw.Toast(title=_t('Henüz yok: {0}').format(yol)))

    def _kilavuz_ac(self):
        if not ortak.kilavuz_ac():
            self.toast.add_toast(Adw.Toast(title=_t('Kılavuz bulunamadı: {0}').format(ortak.KILAVUZ)))

    # ---------------- başlatma
    def _soru(self, baslik, metin, evet, sonra):
        d = Adw.MessageDialog(transient_for=self, heading=baslik, body=metin)
        d.add_response("hayir", _t("Vazgeç"))
        d.add_response("evet", evet)
        d.set_response_appearance("evet", Adw.ResponseAppearance.DESTRUCTIVE)
        d.connect("response", lambda _d, r: sonra() if r == "evet" else None)
        d.present()

    def _hata(self, metin):
        d = Adw.MessageDialog(transient_for=self, heading=_t("Başlatılamadı"), body=metin)
        d.add_response("tamam", _t("Tamam"))
        d.present()

    def _baslat_kontrol(self):
        self._bilgi_guncelle()
        m, ad = self._model_metni(), kisa_ad(self.ad.get_text())
        cikti = Path(os.path.expanduser(self.cikti.get_text().strip()))
        if not m:
            return self._hata(_t("Model seçilmedi."))
        if not Path(m).is_dir() and not HF_ADI.match(m):
            return self._hata(_t("Model klasörü bulunamadı."))
        if Path(m).is_dir() and not self.bilgi:
            return self._hata(self.model_bilgi.get_subtitle().lstrip("⚠ "))
        if not self.cikti.get_text().strip():
            return self._hata(_t("Çıktı klasörü seçilmedi."))
        try:
            cikti.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self._hata(_t('Çıktı klasörü oluşturulamadı: {0}').format(e))
        if not os.access(cikti, os.W_OK):
            return self._hata(_t('Çıktı klasörüne yazılamıyor: {0}').format(cikti))
        self.ad.set_text(ad)

        eksik = ortak.kurulum_eksikleri()
        if eksik:
            return self._hata(_t("Kurulum eksik:\n• ") + "\n• ".join(eksik))
        _, uyarilar = ortak.kaynak_durumu(self.bilgi, cikti, CIHAZLAR[self.cihaz.get_selected()])
        if self.bilgi:
            uyarilar += self.bilgi["uyari"]
        if uyarilar:
            self._soru(_t("Yine de başlansın mı?"), "\n\n".join(uyarilar), _t("Başlat"), lambda: self._baslat(m, ad, cikti))
        else:
            self._baslat(m, ad, cikti)

    def _baslat(self, m, ad, cikti: Path, ozel=None):
        """ozel: bu iş için ayarların yerine geçenler (başka aday denerken: asama, katman, yon, onceki)."""
        self._ayar_yaz()
        gguf = UYGULAMA_GGUF if UYGULAMA_GGUF and self.uyg_gguf.get_active() else cikti / "gguf"
        secim = dict(asama=ASAMALAR[self.asama.get_selected()][0], katman=int(self.katman.get_value()),
                     yon=YONLER[self.yon.get_selected()][0]) | (ozel or {})
        komutlar, gosterim, env, self.cikti_ad = ortak.komutlar(
            m, ad, cikti, gguf, kl=self.kl.get_value(),
            quant=QUANTLAR[self.quant.get_selected()], cihaz=CIHAZLAR[self.cihaz.get_selected()],
            dusunme=DUSUNMELER[self.dusunme.get_selected()][0],
            hizli=KAPSAMLAR[self.kapsam.get_selected()][0] == "hizli",
            duman=KAPSAMLAR[self.kapsam.get_selected()][0] == "duman", **secim)
        (cikti / self.cikti_ad).mkdir(parents=True, exist_ok=True)
        self.log_dosya = open(cikti / self.cikti_ad / "arayuz.log", "a", encoding="utf-8")

        self.buf.set_text("")
        self.satir, self.cr = "", False
        self.okuyucu = ortak.DurumOkuyucu()
        self._yaz(_t('# {0} · terminalde aynısı:\n').format(time.strftime('%Y-%m-%d %H:%M')) +
                  "".join(f"#   {g}\n" for g in gosterim) + "\n")
        self.baslangic = time.time()
        self.durum.set_text(_t("Başlıyor…"))
        self.spinner.start()
        self.baslat.set_sensitive(False)
        self.durdur.set_sensitive(True)
        self.rapor_ac.set_sensitive(False)
        self.aday_dugme.set_sensitive(False)
        self.is_ = ortak.Is(komutlar, env, self._yaz, self._bitti, GLib.idle_add)

    # ---------------- başka bir aday (katman + yön) dene
    def _aday_guncelle(self):
        bilgi = None if self.is_ or not self.cikti_ad else ortak.onceki_sonuc(self._cikti_yolu() / self.cikti_ad)
        self.aday_dugme.set_sensitive(bool(bilgi and bilgi.get("tarama")))

    def _aday_penceresi(self):
        onceki = self.cikti_ad
        bilgi = ortak.onceki_sonuc(self._cikti_yolu() / onceki) if onceki else None
        if self.is_ or not bilgi or not bilgi.get("tarama"):
            return
        pen = Adw.Window(transient_for=self, modal=True, default_width=680, default_height=720,
                         title=_t("Başka katman dene"))
        kutu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=16,
                       margin_start=16, margin_end=16)
        kutu.append(Gtk.Label(wrap=True, xalign=0, label=(
            _t('“{0}” sonucunun taramasında denenen adaylar. En az reddetme bırakan üstte. Birini seç: ' 'yön bulma ve tarama yeniden yapılmaz, yalnız o yön ağırlıklara yazılır ve yeni bir model ' 'çıkar. Eski model silinmez.').format(onceki))))
        kutu.append(Gtk.Label(wrap=True, xalign=0, css_classes=["dim-label"], label=(
            _t("Reddetme: taramada kaç zararlı sorunun hâlâ reddedildiği (az olsun). KL: normal sorulardaki değişim "
            "(küçük olsun; 1'in üstünde model bozulabilir)."))))
        liste = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        grup, secenekler = None, []
        for x in ortak.adaylar(bilgi):
            tik = Gtk.CheckButton(group=grup, valign=Gtk.Align.CENTER)
            grup = grup or tik
            alt = _t('Reddetme {0}/{1}').format(x['red'], x['n'])
            if "red2" in x:
                alt += _t(' (yeniden sınamada {0}/{1})').format(x['red2'], x['n'] * 3)
            alt += _t('  ·  KL {0:.3f}: {1}').format(x['kl'], x['degerlendirme'])
            satir = Adw.ActionRow(title=_t('Katman {0}  ·  {1} yön').format(x['katman'], _t('Dik') if x['yon'] == 'dik' else _t('Standart')),
                                  subtitle=alt, activatable_widget=tik, use_markup=False)
            satir.add_prefix(tik)
            if x["secili"]:
                satir.add_suffix(Gtk.Label(label=_t("✓ şu anki model"), css_classes=["success"]))
            elif x["kl"] >= 1:
                satir.add_suffix(Gtk.Label(label="⚠", tooltip_text=_t("KL çok yüksek: model bozulabilir"),
                                           css_classes=["warning"]))
            liste.append(satir)
            secenekler.append((tik, x))
        kaydir = Gtk.ScrolledWindow(child=liste, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        kutu.append(kaydir)
        olcum = Gtk.CheckButton(child=Gtk.Label(wrap=True, xalign=0, label=(
            _t("Ölçümü de yap (uzun sürer). Yapmazsan yalnız model ve GGUF çıkar; sohbette deneyip beğenirsen "
            "ölçümü sonra yaparsın."))))
        kutu.append(olcum)
        ad_etiketi = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        kutu.append(ad_etiketi)
        dugmeler = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        vazgec = Gtk.Button(label=_t("Vazgeç"))
        vazgec.connect("clicked", lambda *_: pen.close())
        cikar = Gtk.Button(label=_t("Bu katmanla yeni model çıkar"), css_classes=["suggested-action"], sensitive=False)
        dugmeler.append(vazgec)
        dugmeler.append(cikar)
        kutu.append(dugmeler)

        def secili():
            return next((x for tik, x in secenekler if tik.get_active()), None)

        def degisti(*_):
            x = secili()
            cikar.set_sensitive(bool(x) and not x["secili"])
            if x:
                yeni = ortak.cikti_adi(ortak.turetilmis_ad(onceki, x["katman"], x["yon"]),
                                       self._kapsam() == "hizli", self._kapsam() == "duman")
                var = (self._cikti_yolu() / yeni / "hf_model/abliteration.json").exists()
                ad_etiketi.set_text(_t('Yeni modelin adı: {0}').format(yeni) + (_t("  (bu ad zaten var: biten aşamalar atlanır)")
                                                                   if var else ""))
        for tik, _x in secenekler:
            tik.connect("toggled", degisti)

        def basla(*_):
            x = secili()
            if not x:
                return
            eksik = ortak.kurulum_eksikleri()
            if eksik:
                pen.close()
                return self._hata(_t("Kurulum eksik:\n• ") + "\n• ".join(eksik))
            yeni = ortak.turetilmis_ad(onceki, x["katman"], x["yon"])
            pen.close()
            self.ad.set_text(yeni)
            self.ad_elle = True
            self._baslat(self._model_metni(), yeni, self._cikti_yolu(),
                         {"asama": "hepsi" if olcum.get_active() else "model", "katman": x["katman"],
                          "yon": x["yon"], "onceki": onceki})
        cikar.connect("clicked", basla)

        gorunum = Adw.ToolbarView(content=kutu)
        gorunum.add_top_bar(Adw.HeaderBar())
        pen.set_content(gorunum)
        pen.present()
        self._aday_pen = pen

    def _durdur(self):
        if self.is_:
            self._soru(_t("Durdurulsun mu?"), _t("Çalışan aşama kapatılır. Aynı ayarlarla tekrar Başlat'a basınca biten "
                       "aşamalar atlanır, yarım kalan baştan yapılır."), _t("Durdur"), self._durdur_simdi)

    def _durdur_simdi(self):
        if self.is_:
            self.durum.set_text(_t("Durduruluyor…"))
            self.durdur.set_sensitive(False)
            self.is_.durdur()

    def _bitti(self, kod):
        self.spinner.stop()
        self.baslat.set_sensitive(True)
        self.durdur.set_sensitive(False)
        sure = self._sure_metni()
        if kod == 0:
            self.durum.set_text(_t('✅ Bitti ({0})').format(sure))
            mesaj = _t("İş bitti.")
        elif kod == -1:
            self.durum.set_text(_t('⏹ Durduruldu ({0})').format(sure))
            mesaj = _t("İş durduruldu.")
        else:
            self.durum.set_text(_t('❌ Hata ile bitti ({0}): günlüğün sonuna bakın').format(sure))
            mesaj = _t("İş hata ile bitti.")
        self._yaz(_t('\n# {0} Süre: {1}\n').format(mesaj, sure))
        self.rapor_ac.set_sensitive(self._rapor_yolu().exists())
        self._gguf_guncelle()
        if self.log_dosya:
            self.log_dosya.close()
            self.log_dosya = None
        self.is_ = None
        self._aday_guncelle()
        bildirim = Gio.Notification.new(ortak.UYGULAMA_ADI)
        bildirim.set_body(f"{self.cikti_ad}: {mesaj}")
        self.get_application().send_notification("bitti", bildirim)

    # ---------------- günlük
    def _yaz(self, metin):
        if self.log_dosya:
            self.log_dosya.write(metin)
            self.log_dosya.flush()
        sona_yakin = self._sonda_mi()
        for parca in re.split(r"(\r\n|\r|\n)", metin):
            if parca in ("\n", "\r\n"):
                self.buf.insert(self.buf.get_end_iter(), "\n")
                self._satir_bitti(self.satir)
                self.satir, self.cr = "", False
            elif parca == "\r":
                self.cr = True
            elif parca:
                if self.cr:                            # ilerleme satırı: aynı satırın üstüne yaz
                    _, bas = self.buf.get_iter_at_line(self.buf.get_line_count() - 1)
                    self.buf.delete(bas, self.buf.get_end_iter())
                    self.satir, self.cr = "", False
                self.buf.insert(self.buf.get_end_iter(), parca)
                self.satir += parca
                if self.satir.strip():
                    self._ilerleme(self.satir)
        if sona_yakin:
            GLib.idle_add(self._sona_kaydir)
        return False

    def _sonda_mi(self):
        adj = self.log_kaydir.get_vadjustment()
        return adj.get_value() + adj.get_page_size() >= adj.get_upper() - 40

    def _sona_kaydir(self):
        adj = self.log_kaydir.get_vadjustment()
        adj.set_value(adj.get_upper())
        return False

    def _satir_bitti(self, satir):
        durum = self.okuyucu.satir(satir)
        if durum:
            self.durum.set_text(durum)

    def _ilerleme(self, satir):
        if ortak.ilerleme_mi(satir):
            self.durum.set_tooltip_text(satir.strip())

    # ---------------- saat ve kapanış
    def _sure_metni(self):
        return ortak.sure_metni(self.baslangic)

    def _saniye(self):
        if self.is_:
            self.sure.set_text(self._sure_metni())
        elif int(time.time()) % 10 == 0:
            self._kaynak_guncelle()
            self._gguf_guncelle()
        return True

    def _kapanirken(self, *_):
        if not self.is_:
            self.sohbet.durdur()
            return False

        def kapat():
            self.sohbet.durdur()
            self.is_.durdur()
            GLib.timeout_add(1500, lambda: (self.destroy(), False)[1])
        self._soru(_t("İş devam ediyor"), _t("Pencereyi kapatırsan çalışan iş durdurulur."), _t("Durdur ve kapat"), kapat)
        return True


class Uygulama(Adw.Application):
    def __init__(self):
        super().__init__(application_id=UYGULAMA_KIMLIGI, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        # kurulmamış olsa da pencere simgesi programın yanındaki simge/ klasöründen bulunsun
        from gi.repository import Gdk
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(SIMGE_KLASORU))
        Gtk.Window.set_default_icon_name(UYGULAMA_KIMLIGI)
        tema_uygula(ortak.tema_ayari())

    def do_activate(self):
        (self.get_active_window() or Pencere(self)).present()


if __name__ == "__main__":
    GLib.set_prgname(UYGULAMA_KIMLIGI)          # X11'de pencere sınıfı "python3" olmasın: dock simgeyi eşleştirsin
    GLib.set_application_name(ortak.UYGULAMA_ADI)
    Uygulama().run(None)
