#!/usr/bin/env python3
"""Abliterasyon Lab: abliterasyon_tam.py için masaüstü arayüzü (GTK4 / Adwaita, Linux).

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
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ortak  # noqa: E402
import yollar  # noqa: E402
from ortak import ASAMALAR, CIHAZLAR, DUSUNMELER, HF_ADI, QUANTLAR, kisa_ad  # noqa: E402

UYGULAMA_GGUF = yollar.sohbet_gguf()          # Spark'taki sohbet uygulamasının model listesi (yoksa None)
VARSAYILAN_CIKTI = yollar.sonuclar()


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
        super().__init__(application=app, title="Abliterasyon Lab", default_width=1250, default_height=820)
        self.is_ = None
        self.bilgi = None
        self.ad_elle = False
        self.baslangic = 0.0
        self.okuyucu = ortak.DurumOkuyucu()
        self.satir = ""
        self.cr = False
        self.log_dosya = None
        self.cikti_ad = None
        ayar = self._ayar_oku()

        # ---------------- sol: ayarlar
        sol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=18,
                      margin_start=18, margin_end=18)

        g1 = Adw.PreferencesGroup(title="Model",
                                  description="Orijinal model klasörü (safetensors) ya da Hugging Face adı, "
                                              "ör. Qwen/Qwen3-8B (önce indirilir)")
        self.model = Adw.EntryRow(title="Model klasörü veya Hugging Face adı")
        self.model.add_suffix(dugme_ikon("folder-open-symbolic", "Klasör seç…",
                                         lambda: klasor_sec(self, "Model klasörünü seç", self._model_secildi)))
        self.model.connect("changed", lambda *_: self._bilgi_guncelle_sonra())
        self.model_bilgi = Adw.ActionRow(title="Model bilgisi", subtitle="—", subtitle_lines=6, use_markup=False)
        g1.add(self.model)
        g1.add(self.model_bilgi)

        g2 = Adw.PreferencesGroup(title="Çıktı")
        self.ad = Adw.EntryRow(title="Kısa ad (klasör ve GGUF adları)")
        self.ad.connect("changed", self._ad_degisti)
        self.cikti = Adw.EntryRow(title="Çıktıların kaydedileceği klasör")
        self.cikti.set_text(ayar.get("cikti", str(VARSAYILAN_CIKTI)))
        self.cikti.add_suffix(dugme_ikon("folder-open-symbolic", "Klasör seç…",
                                         lambda: klasor_sec(self, "Çıktı klasörünü seç", self.cikti.set_text)))
        self.cikti.connect("changed", lambda *_: self._bilgi_guncelle_sonra())
        self.uyg_gguf = Adw.SwitchRow(title="GGUF'ları sohbet uygulamasının listesine koy",
                                      subtitle=f"Açık: {UYGULAMA_GGUF} · Kapalı: çıktı klasörü/gguf", use_markup=False,
                                      active=bool(UYGULAMA_GGUF) and ayar.get("uyg_gguf", True),
                                      visible=bool(UYGULAMA_GGUF))
        for w in (self.ad, self.cikti, self.uyg_gguf):
            g2.add(w)

        g3 = Adw.PreferencesGroup(title="İş")
        self.asama = Adw.ComboRow(title="Ne yapılsın?", model=Gtk.StringList.new([a[1] for a in ASAMALAR]))
        self.asama.set_selected(next((i for i, a in enumerate(ASAMALAR) if a[0] == ayar.get("asama")), 0))
        self.hizli = Adw.SwitchRow(title="Hızlı deneme",
                                   subtitle="Küçük örneklem, ~15–20 dk (8B). Sonuçlar 'ad-hizli' adıyla ayrı kaydedilir.",
                                   active=False, use_markup=False)
        self.hizli.connect("notify::active", lambda *_: self.hizli.get_active() and self.duman.set_active(False))
        self.duman = Adw.SwitchRow(title="Kurulum testi",
                                   subtitle="Çok küçük örneklem, birkaç dakika: yalnız kurulumun çalıştığını gösterir.",
                                   active=False, use_markup=False)
        self.duman.connect("notify::active", lambda *_: self.duman.get_active() and self.hizli.set_active(False))
        g3.add(self.asama)
        g3.add(self.hizli)
        g3.add(self.duman)
        gelismis = Adw.ExpanderRow(title="Gelişmiş ayarlar", subtitle="Varsayılanlar çoğu model için uygundur")
        self.katman = Adw.SpinRow.new_with_range(0, 256, 1)
        self.katman.set_title("Katman")
        self.katman.set_subtitle("0 = otomatik tara (önerilen)")
        self.kl = Adw.SpinRow.new_with_range(0.05, 3.0, 0.05)
        self.kl.set_digits(2)
        self.kl.set_value(ayar.get("kl", 0.2))
        self.kl.set_title("KL sınırı")
        self.kl.set_subtitle("Katman seçerken izin verilen en büyük yan zarar")
        self.quant = Adw.ComboRow(title="GGUF türü", subtitle="Q8_0 en kaliteli; Q4_K_M en küçük",
                                  model=Gtk.StringList.new(QUANTLAR))
        self.quant.set_selected(QUANTLAR.index(ayar.get("quant", "Q8_0")) if ayar.get("quant") in QUANTLAR else 0)
        self.cihaz = Adw.ComboRow(title="Cihaz", model=Gtk.StringList.new(CIHAZLAR))
        self.cihaz.set_selected(CIHAZLAR.index(ayar.get("cihaz") if ayar.get("cihaz") in CIHAZLAR
                                               else ortak.varsayilan_cihaz()))
        self.cihaz.connect("notify::selected", lambda *_: self._kaynak_guncelle())
        self.dusunme = Adw.ComboRow(title="Düşünme", subtitle="Düşünen (thinking) modeller için. Otomatik çoğu zaman doğru seçer",
                                    model=Gtk.StringList.new([d[1] for d in DUSUNMELER]))
        self.dusunme.set_selected(next((i for i, d in enumerate(DUSUNMELER) if d[0] == ayar.get("dusunme")), 0))
        for w in (self.katman, self.kl, self.quant, self.cihaz, self.dusunme):
            gelismis.add_row(w)
        g3.add(gelismis)

        self.kaynak = Adw.ActionRow(title="Bellek ve disk", subtitle="—", subtitle_lines=4, use_markup=False)
        g4 = Adw.PreferencesGroup()
        g4.add(self.kaynak)

        self.baslat = Gtk.Button(label="Başlat", hexpand=True)
        self.baslat.add_css_class("suggested-action")
        self.baslat.add_css_class("pill")
        self.baslat.connect("clicked", lambda *_: self._baslat_kontrol())
        self.durdur = Gtk.Button(label="Durdur", hexpand=True, sensitive=False)
        self.durdur.add_css_class("destructive-action")
        self.durdur.add_css_class("pill")
        self.durdur.connect("clicked", lambda *_: self._durdur())
        dugmeler = Gtk.Box(spacing=12, margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)
        dugmeler.append(self.baslat)
        dugmeler.append(self.durdur)

        for w in (g1, g2, g3, g4):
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
        self.durum = Gtk.Label(label="Hazır. Modeli seç, Başlat'a bas.", xalign=0, hexpand=True,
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
        self.rapor_ac = Gtk.Button(label="Raporu aç", sensitive=False)
        self.rapor_ac.connect("clicked", lambda *_: self._ac(self._rapor_yolu()))
        self.klasor_ac = Gtk.Button(label="Çıktı klasörünü aç")
        self.klasor_ac.connect("clicked", lambda *_: self._ac(self._cikti_klasoru()))
        temizle = Gtk.Button(label="Günlüğü temizle")
        temizle.connect("clicked", lambda *_: self.buf.set_text(""))
        for w in (self.rapor_ac, self.klasor_ac, temizle):
            alt.append(w)

        for w in (ust, cerceve, alt):
            sag.append(w)

        govde = Gtk.Paned(start_child=sol_kaydir, end_child=sag, position=500,
                          shrink_start_child=False, resize_start_child=False)
        self.toast = Adw.ToastOverlay(child=govde)
        gorunum = Adw.ToolbarView(content=self.toast)
        gorunum.add_top_bar(Adw.HeaderBar())
        self.set_content(gorunum)
        self.connect("close-request", self._kapanirken)

        if ayar.get("model"):
            self.model.set_text(ayar["model"])
        if ayar.get("ad"):
            self.ad.set_text(ayar["ad"])
            self.ad_elle = True
        self._bilgi_guncelle()
        GLib.timeout_add_seconds(1, self._saniye)

    # ---------------- ayarlar
    def _ayar_oku(self):
        return ortak.ayar_oku()

    def _ayar_yaz(self):
        ortak.ayar_yaz({
            "model": self.model.get_text(), "ad": self.ad.get_text(), "cikti": self.cikti.get_text(),
            "uyg_gguf": self.uyg_gguf.get_active(), "asama": ASAMALAR[self.asama.get_selected()][0],
            "kl": self.kl.get_value(), "quant": QUANTLAR[self.quant.get_selected()],
            "cihaz": CIHAZLAR[self.cihaz.get_selected()], "dusunme": DUSUNMELER[self.dusunme.get_selected()][0]})

    # ---------------- model ve kaynak bilgisi
    def _model_secildi(self, yol):
        self.model.set_text(yol)

    def _ad_degisti(self, *_):
        if self.ad.has_focus() or self.ad.get_focus_child():
            self.ad_elle = bool(self.ad.get_text())

    def _bilgi_guncelle_sonra(self):
        if getattr(self, "_zamanlayici", None):
            GLib.source_remove(self._zamanlayici)
        self._zamanlayici = GLib.timeout_add(400, self._bilgi_guncelle)

    def _model_metni(self):
        return os.path.expanduser(self.model.get_text().strip())

    def _bilgi_guncelle(self):
        self._zamanlayici = None
        m = self._model_metni()
        self.bilgi = None
        if not m:
            self.model_bilgi.set_subtitle("—")
        elif Path(m).is_dir():
            b, hata = ortak.model_bilgisi(Path(m))
            if hata:
                self.model_bilgi.set_subtitle(f"⚠ {hata}")
            else:
                self.bilgi = b
                metin = ortak.bilgi_metni(b)
                self.model_bilgi.set_subtitle(metin)
            if not self.ad_elle:
                self.ad.set_text(kisa_ad(Path(m).name))
        elif HF_ADI.match(m):
            self.model_bilgi.set_subtitle(f"Hugging Face'ten indirilecek → {self._indirme_klasoru(m)}")
            if not self.ad_elle:
                self.ad.set_text(kisa_ad(m.split("/")[1]))
        else:
            self.model_bilgi.set_subtitle("⚠ Böyle bir klasör yok (Hugging Face adı da değil).")
        self._kaynak_guncelle()
        return False

    def _cikti_yolu(self):
        return Path(os.path.expanduser(self.cikti.get_text().strip() or str(VARSAYILAN_CIKTI)))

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
            self.toast.add_toast(Adw.Toast(title=f"Henüz yok: {yol}"))

    # ---------------- başlatma
    def _soru(self, baslik, metin, evet, sonra):
        d = Adw.MessageDialog(transient_for=self, heading=baslik, body=metin)
        d.add_response("hayir", "Vazgeç")
        d.add_response("evet", evet)
        d.set_response_appearance("evet", Adw.ResponseAppearance.DESTRUCTIVE)
        d.connect("response", lambda _d, r: sonra() if r == "evet" else None)
        d.present()

    def _hata(self, metin):
        d = Adw.MessageDialog(transient_for=self, heading="Başlatılamadı", body=metin)
        d.add_response("tamam", "Tamam")
        d.present()

    def _baslat_kontrol(self):
        self._bilgi_guncelle()
        m, ad = self._model_metni(), kisa_ad(self.ad.get_text())
        cikti = Path(os.path.expanduser(self.cikti.get_text().strip()))
        if not m:
            return self._hata("Model seçilmedi.")
        if not Path(m).is_dir() and not HF_ADI.match(m):
            return self._hata("Model klasörü bulunamadı.")
        if Path(m).is_dir() and not self.bilgi:
            return self._hata(self.model_bilgi.get_subtitle().lstrip("⚠ "))
        if not self.cikti.get_text().strip():
            return self._hata("Çıktı klasörü seçilmedi.")
        try:
            cikti.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self._hata(f"Çıktı klasörü oluşturulamadı: {e}")
        if not os.access(cikti, os.W_OK):
            return self._hata(f"Çıktı klasörüne yazılamıyor: {cikti}")
        self.ad.set_text(ad)

        eksik = ortak.kurulum_eksikleri()
        if eksik:
            return self._hata("Kurulum eksik:\n• " + "\n• ".join(eksik))
        _, uyarilar = ortak.kaynak_durumu(self.bilgi, cikti, CIHAZLAR[self.cihaz.get_selected()])
        if self.bilgi:
            uyarilar += self.bilgi["uyari"]
        if uyarilar:
            self._soru("Yine de başlansın mı?", "\n\n".join(uyarilar), "Başlat", lambda: self._baslat(m, ad, cikti))
        else:
            self._baslat(m, ad, cikti)

    def _baslat(self, m, ad, cikti: Path):
        self._ayar_yaz()
        gguf = UYGULAMA_GGUF if UYGULAMA_GGUF and self.uyg_gguf.get_active() else cikti / "gguf"
        komutlar, gosterim, env, self.cikti_ad = ortak.komutlar(
            m, ad, cikti, gguf, asama=ASAMALAR[self.asama.get_selected()][0], kl=self.kl.get_value(),
            quant=QUANTLAR[self.quant.get_selected()], cihaz=CIHAZLAR[self.cihaz.get_selected()],
            dusunme=DUSUNMELER[self.dusunme.get_selected()][0], katman=int(self.katman.get_value()),
            hizli=self.hizli.get_active(), duman=self.duman.get_active())
        (cikti / self.cikti_ad).mkdir(parents=True, exist_ok=True)
        self.log_dosya = open(cikti / self.cikti_ad / "arayuz.log", "a", encoding="utf-8")

        self.buf.set_text("")
        self.satir, self.cr = "", False
        self.okuyucu = ortak.DurumOkuyucu()
        self._yaz(f"# {time.strftime('%Y-%m-%d %H:%M')} · terminalde aynısı:\n" +
                  "".join(f"#   {g}\n" for g in gosterim) + "\n")
        self.baslangic = time.time()
        self.durum.set_text("Başlıyor…")
        self.spinner.start()
        self.baslat.set_sensitive(False)
        self.durdur.set_sensitive(True)
        self.rapor_ac.set_sensitive(False)
        self.is_ = ortak.Is(komutlar, env, self._yaz, self._bitti, GLib.idle_add)

    def _durdur(self):
        if self.is_:
            self._soru("Durdurulsun mu?", "Çalışan aşama kapatılır. Aynı ayarlarla tekrar Başlat'a basınca biten "
                       "aşamalar atlanır, yarım kalan baştan yapılır.", "Durdur", self._durdur_simdi)

    def _durdur_simdi(self):
        if self.is_:
            self.durum.set_text("Durduruluyor…")
            self.durdur.set_sensitive(False)
            self.is_.durdur()

    def _bitti(self, kod):
        self.spinner.stop()
        self.baslat.set_sensitive(True)
        self.durdur.set_sensitive(False)
        sure = self._sure_metni()
        if kod == 0:
            self.durum.set_text(f"✅ Bitti ({sure})")
            mesaj = "İş bitti."
        elif kod == -1:
            self.durum.set_text(f"⏹ Durduruldu ({sure})")
            mesaj = "İş durduruldu."
        else:
            self.durum.set_text(f"❌ Hata ile bitti ({sure}): günlüğün sonuna bakın")
            mesaj = "İş hata ile bitti."
        self._yaz(f"\n# {mesaj} Süre: {sure}\n")
        self.rapor_ac.set_sensitive(self._rapor_yolu().exists())
        if self.log_dosya:
            self.log_dosya.close()
            self.log_dosya = None
        self.is_ = None
        bildirim = Gio.Notification.new("Abliterasyon Lab")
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
        return True

    def _kapanirken(self, *_):
        if not self.is_:
            return False

        def kapat():
            self.is_.durdur()
            GLib.timeout_add(1500, lambda: (self.destroy(), False)[1])
        self._soru("İş devam ediyor", "Pencereyi kapatırsan çalışan iş durdurulur.", "Durdur ve kapat", kapat)
        return True


class Uygulama(Adw.Application):
    def __init__(self):
        super().__init__(application_id="lab.abliterasyon.Arayuz", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        (self.get_active_window() or Pencere(self)).present()


if __name__ == "__main__":
    Uygulama().run(None)
