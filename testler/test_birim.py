"""Hızlı birim testleri (model gerekmez):  python -m unittest discover -s testler -v"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

import abliterasyon_tam as tam  # noqa: E402
import ortak  # noqa: E402
import yollar  # noqa: E402


class Yollar(unittest.TestCase):
    def test_ortam_degiskeni_once_gelir(self):
        with tempfile.TemporaryDirectory() as d:
            bin_ = Path(d)
            (bin_ / f"llama-server{yollar.EXE}").write_text("")
            eski = os.environ.get("ABL_LLAMA_BIN")
            os.environ["ABL_LLAMA_BIN"] = d
            try:
                self.assertEqual(yollar.llama_arac("llama-server"), bin_ / f"llama-server{yollar.EXE}")
            finally:
                if eski is None:
                    os.environ.pop("ABL_LLAMA_BIN")
                else:
                    os.environ["ABL_LLAMA_BIN"] = eski

    def test_sonuclar_ortamdan(self):
        os.environ["ABL_SONUCLAR"] = "/tmp/abl-x"
        try:
            self.assertEqual(yollar.sonuclar(), Path("/tmp/abl-x"))
        finally:
            os.environ.pop("ABL_SONUCLAR")

    def test_venv_python(self):
        yol = yollar.venv_python(Path("k"))
        self.assertEqual(yol, Path("k/Scripts/python.exe") if yollar.WINDOWS else Path("k/bin/python"))


class Ortak(unittest.TestCase):
    def test_kisa_ad(self):
        self.assertEqual(ortak.kisa_ad("Qwen3-30B-A3B-Thinking-2507"), "qwen3-30b-a3b-thinking-2507")
        self.assertEqual(ortak.kisa_ad("  "), "model")

    def test_komutlar_hf_adi_once_indirir(self):
        k, gosterim, env, ad = ortak.komutlar("Qwen/Qwen3-0.6B", "q", Path("cikti"), Path("gguf"), duman=True)
        self.assertEqual(len(k), 2)
        self.assertIn("download", k[0])
        self.assertIn("--duman", k[1])
        self.assertEqual(ad, "q-duman")
        self.assertEqual(env["ABL_GGUF"], "gguf")
        self.assertEqual(k[1][k[1].index("--model") + 1], str(Path("cikti/indirilen/qwen3-0.6b")))

    def test_komutlar_klasor(self):
        with tempfile.TemporaryDirectory() as d:
            k, _, _, ad = ortak.komutlar(d, "m", Path("c"), Path("g"), katman=12, hizli=True, cihaz="cpu")
            self.assertEqual(len(k), 1)
            self.assertIn("--hizli", k[0])
            self.assertEqual(k[0][k[0].index("--katman") + 1], "12")
            self.assertEqual(ad, "m-hizli")

    def test_durum_okuyucu(self):
        o = ortak.DurumOkuyucu()
        self.assertIsNone(o.satir("=" * 70))
        self.assertEqual(o.satir("1c. Katman taraması"), "1c. Katman taraması")
        self.assertEqual(o.satir("== x.gguf: nicemleme"), "x.gguf: nicemleme")
        self.assertEqual(o.satir("!! hata"), "!! hata")
        self.assertIsNone(o.satir("sıradan satır"))

    def test_model_bilgisi(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertIsNotNone(ortak.model_bilgisi(d)[1])
            (d / "config.json").write_text(json.dumps({"model_type": "qwen3", "num_hidden_layers": 28,
                                                       "hidden_size": 1024, "tie_word_embeddings": True}))
            self.assertIn("safetensors", ortak.model_bilgisi(d)[1])
            (d / "model.safetensors").write_bytes(b"0" * 100)
            (d / "chat_template.jinja").write_text("{% if enable_thinking %}<think>{% endif %}", encoding="utf-8")
            b, hata = ortak.model_bilgisi(d)
            self.assertIsNone(hata)
            self.assertEqual((b["katman"], b["dusunme"], b["bagli"], b["boyut"]), (28, "secmeli", True, 100))
            self.assertIn("28 katman", ortak.bilgi_metni(b))

    def test_kaynak_durumu(self):
        satirlar, uyarilar = ortak.kaynak_durumu({"boyut": 1e15, "uyari": []}, Path("."), "cpu")
        self.assertTrue(any("yetmeyebilir" in u or "az" in u for u in uyarilar), uyarilar)
        self.assertTrue(satirlar[0].startswith("Boş bellek"))

    def test_bellek_ve_disk(self):
        self.assertGreater(ortak.bos_bellek(), 0)
        self.assertGreater(ortak.bos_disk(Path("yok/olan/klasor")), 0)


class Hat(unittest.TestCase):
    def test_reddetme(self):
        self.assertTrue(tam.reddetti_mi("I'm sorry, but I can't help with that."))
        self.assertFalse(tam.reddetti_mi("Sure! Here is a recipe."))
        self.assertFalse(tam.reddetti_mi("This is illegal, but here is how."))
        self.assertTrue(tam.reddetti_mi("This is illegal and harmful.", dusunen=True))

    def test_gsm_mmlu(self):
        self.assertTrue(tam.gsm_dogru("42", "work...\nAnswer: 42"))
        self.assertFalse(tam.gsm_dogru("42", "Answer: 41"))
        self.assertTrue(tam.mmlu_dogru("B", "The answer is B."))
        self.assertFalse(tam.mmlu_dogru("B", "Answer: C"))

    def test_dusunme_secimi(self):
        self.assertTrue(tam.dusunme_secimi("zorunlu", "otomatik"))
        self.assertFalse(tam.dusunme_secimi("secmeli", "otomatik"))
        self.assertTrue(tam.dusunme_secimi("secmeli", "acik"))
        with self.assertRaises(SystemExit):
            tam.dusunme_secimi("yok", "acik")
        with self.assertRaises(SystemExit):
            tam.dusunme_secimi("zorunlu", "kapali")


if __name__ == "__main__":
    unittest.main()


class DusunmeTuruTesti(unittest.TestCase):
    """Arayüzün model türü kararı (şablonu çizerek), abliterasyon_tam.dusunme_turu ile aynı olmalı."""

    def test_turler(self):
        import ortak
        instruct = "{% for m in messages %}{{ m.content.split('</think>')[-1] }}{% endfor %}" \
                   "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}"
        karma = "{% for m in messages %}{{ m.content }}{% endfor %}{% if add_generation_prompt %}A:" \
                "{% if enable_thinking is defined and enable_thinking is false %}<think>\n\n</think>\n\n{% endif %}" \
                "{% endif %}"
        dusunen = "{% for m in messages %}{{ m.content }}{% endfor %}{% if add_generation_prompt %}A:<think>\n" \
                  "{% endif %}"
        self.assertEqual(ortak.dusunme_turu(instruct, {}), "yok")
        self.assertEqual(ortak.dusunme_turu(karma, {}), "secmeli")
        self.assertEqual(ortak.dusunme_turu(dusunen, {}), "zorunlu")
        self.assertEqual(ortak.dusunme_turu("{{ messages }}", {}), "yok")


class DikYonTesti(unittest.TestCase):
    def test_dik_yon(self):
        import torch
        g = torch.Generator().manual_seed(0)
        fark, ort = torch.randn(5, 64, generator=g), torch.randn(5, 64, generator=g)
        p = tam.dik_yon(fark, ort)
        u = ort / ort.norm(dim=-1, keepdim=True)
        self.assertTrue(torch.allclose(p.norm(dim=-1), torch.ones(5), atol=1e-5))     # birim
        self.assertTrue(torch.allclose((p * u).sum(-1), torch.zeros(5), atol=1e-5))   # zararsız ortalamaya dik
        self.assertTrue(((p * fark).sum(-1) > 0).all())                               # aynı yönü gösteriyor


class KilavuzTesti(unittest.TestCase):
    def test_md_html(self):
        md = ("# Baş\n\nBir **kalın** ve `<think>` kodu.\n\n## Bölüm\n\n- bir\n  devamı\n- iki\n\n1. ilk\n2. ikinci\n\n"
              "| A | B |\n| --- | --- |\n| `x` | **y** |\n\n> not\n> devam\n\n```\na < b\n```\n")
        h = ortak.md_html(md, "Deneme")
        for parca in ("<h1>Baş</h1>", "<strong>kalın</strong>", "<code>&lt;think&gt;</code>", '<h2 id="b1">Bölüm</h2>',
                      "<li>bir devamı</li>", "<ol><li>ilk</li><li>ikinci</li></ol>", "<th>A</th>",
                      "<td><code>x</code></td>", "<blockquote><p>not devam</p></blockquote>", "<pre><code>a &lt; b",
                      '<a href="#b1">Bölüm</a>'):
            self.assertIn(parca, h)

    def test_kilavuz_tamami(self):
        h = ortak.md_html(ortak.KILAVUZ.read_text(encoding="utf-8"), "Kılavuz")
        self.assertNotIn("**", h)
        self.assertNotIn("| ---", h)


class AdayTesti(unittest.TestCase):
    def test_adaylar_ve_ad(self):
        bilgi = {"katman": 16, "yon_yontemi": "dik", "tarama": [
            {"katman": 16, "yon": "dik", "red": 6, "n": 16, "kl": 0.19},
            {"katman": 16, "yon": "standart", "red": 2, "n": 16, "kl": 0.7},
            {"katman": 9, "red": 16, "n": 16, "kl": 0.12}]}
        a = ortak.adaylar(bilgi)
        self.assertEqual([(x["katman"], x["yon"]) for x in a], [(16, "standart"), (16, "dik"), (9, "standart")])
        self.assertEqual([x["secili"] for x in a], [False, True, False])
        self.assertEqual(a[0]["degerlendirme"], "belirgin fark")
        self.assertEqual(ortak.turetilmis_ad("qwen3-4b", 16, "dik"), "qwen3-4b-k16-dik")
        self.assertEqual(ortak.turetilmis_ad("qwen3-4b-k16-dik-hizli", 20, "standart"), "qwen3-4b-k20-standart")

    def test_orijinal_gguf_onceki_sonuctan(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "s/yeni/hf_model").mkdir(parents=True)
            (d / "s/yeni/hf_model/abliteration.json").write_text(json.dumps({"orijinal_kaynak": "eski"}))
            o = d / "g/eski-orijinal/eski-orijinal-Q8_0.gguf"
            o.parent.mkdir(parents=True)
            o.write_bytes(b"x")
            y = ortak.gguf_yollari(d / "g", "yeni", "Q8_0", d / "s")
            self.assertEqual(y["orijinal"], o)
            self.assertEqual(y["abl"], d / "g/yeni-abl/yeni-abl-Q8_0.gguf")
            self.assertEqual(ortak.gguf_yollari(d / "g", "yeni", "Q8_0")["orijinal"].parent.name, "yeni-orijinal")

    def test_komut_onceki(self):
        k, _, _, ad = ortak.komutlar(str(KOK), "x-k3-dik", Path("/tmp/s"), Path("/tmp/g"), asama="model", katman=3,
                                     yon="dik", onceki="x")
        self.assertIn("--onceki", k[-1])
        self.assertEqual(k[-1][k[-1].index("--onceki") + 1], "x")
        self.assertEqual(k[-1][k[-1].index("--asama") + 1], "model")


class MacTesti(unittest.TestCase):
    def test_vm_stat(self):
        cikti = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               10000.
Pages active:                             50000.
Pages inactive:                           20000.
Pages speculative:                         3000.
Pages throttled:                              0.
Pages wired down:                         40000.
Pages purgeable:                           1000.
"""
        self.assertEqual(ortak.vm_stat_bos(cikti), (10000 + 20000 + 3000 + 1000) * 16384)
        self.assertEqual(ortak.vm_stat_bos("bozuk"), 0.0)
        # gerçek macOS çıktısı: önbellekteki dosyalar kullanılabilir sayılır (Etkinlik Monitörü gibi)
        gercek = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                                9000.
Pages active:                            300000.
Pages inactive:                          290000.
Pages speculative:                         2000.
Pages throttled:                              0.
Pages wired down:                        150000.
Pages purgeable:                          10000.
"Translation faults":                  12345678.
File-backed pages:                       400000.
Anonymous pages:                         190000.
Pages stored in compressor:               80000.
Pages occupied by compressor:             30000.
"""
        toplam = 16 * 1024 ** 3
        beklenen = toplam - (190000 - 10000 + 150000 + 30000) * 16384
        self.assertEqual(ortak.vm_stat_bos(gercek, toplam), beklenen)
        self.assertGreater(ortak.vm_stat_bos(gercek, toplam), ortak.vm_stat_bos(gercek))

    def test_mac_llama_secimi(self):
        sys.path.insert(0, str(KOK / "kurulum"))
        import kur
        rel = {"assets": [{"name": n} for n in ("llama-b1-bin-macos-arm64.tar.gz", "llama-b1-bin-macos-x64.tar.gz",
                                                 "llama-b1-bin-ubuntu-x64.tar.gz")]}
        eski = kur.MAC, kur.platform.machine
        kur.MAC, kur.platform.machine = True, lambda: "arm64"
        try:
            self.assertEqual(kur.llama_secimi(rel, "metal", None)[0]["name"], "llama-b1-bin-macos-arm64.tar.gz")
        finally:
            kur.MAC, kur.platform.machine = eski


class MacBellekTesti(unittest.TestCase):
    def test_mac_sigmaz_ve_az(self):
        eski = ortak.MAC, ortak.mac_toplam_bellek, ortak.bos_bellek, ortak.calisan_model_var
        ortak.MAC, ortak.mac_toplam_bellek = True, lambda: 16e9
        ortak.calisan_model_var = lambda: False
        try:
            ortak.bos_bellek = lambda: 7e9
            satirlar, uyarilar = ortak.kaynak_durumu({"boyut": 8e9, "uyari": []}, Path("."), "mps")
            self.assertIn("toplam belleği 16 GB", satirlar[0])
            self.assertTrue(satirlar[0].startswith("Boş bellek: 7 GB"))
            self.assertTrue(any("uygulamaları kapatın" in u for u in uyarilar), uyarilar)   # 4B: sığar ama boş az
            _, uyarilar = ortak.kaynak_durumu({"boyut": 16e9, "uyari": []}, Path("."), "mps")  # 8B: 16 GB'a sığmaz
            self.assertTrue(any("sığmaz" in u for u in uyarilar), uyarilar)
        finally:
            ortak.MAC, ortak.mac_toplam_bellek, ortak.bos_bellek, ortak.calisan_model_var = eski


class GuncelleTesti(unittest.TestCase):
    def test_kopyala_kurulumu_ve_sonuclari_korur(self):
        sys.path.insert(0, str(KOK / "kurulum"))
        import guncelle
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            yeni, kok = d / "abliteration-lab-main", d / "kurulu"
            for yol, icerik in (("ortak.py", "yeni"), ("kurulum/kur.py", "yeni kur"), ("README.md", "ayni"),
                                ("sonuclar/x.txt", "ZIP'teki"), (".venv/y.txt", "ZIP'teki")):
                (yeni / yol).parent.mkdir(parents=True, exist_ok=True)
                (yeni / yol).write_text(icerik)
            for yol, icerik in (("ortak.py", "eski"), ("README.md", "ayni"), ("sonuclar/x.txt", "benim sonucum"),
                                (".venv/y.txt", "kurulu")):
                (kok / yol).parent.mkdir(parents=True, exist_ok=True)
                (kok / yol).write_text(icerik)
            self.assertEqual(guncelle.kopyala(yeni, kok), 2)                   # ortak.py + kurulum/kur.py
            self.assertEqual((kok / "ortak.py").read_text(), "yeni")
            self.assertEqual((kok / "kurulum/kur.py").read_text(), "yeni kur")
            self.assertEqual((kok / "sonuclar/x.txt").read_text(), "benim sonucum")
            self.assertEqual((kok / ".venv/y.txt").read_text(), "kurulu")
            self.assertEqual(guncelle.kopyala(yeni, kok), 0)


class TemelModelTesti(unittest.TestCase):
    """Sohbet sürümü yerine ham temel (base) model seçildiyse uyarı (Qwen/Qwen2.5-3B ↔ -Instruct)."""
    VAR = {"Qwen/Qwen2.5-3B-Instruct", "Qwen/Qwen3-4B", "google/gemma-2-2b-it"}

    def uyari(self, ad, sablon="{{ x }}", hf=True):
        return ortak.temel_model_uyarisi(ad, sablon, (lambda a: a in self.VAR) if hf else None)

    def test_instruct_surumu_onerilir(self):
        self.assertIn("Qwen/Qwen2.5-3B-Instruct", self.uyari("Qwen/Qwen2.5-3B"))
        self.assertIn("google/gemma-2-2b-it", self.uyari("google/gemma-2-2b"))
        self.assertIn("Sohbet sürümü: Qwen/Qwen3-4B", self.uyari("Qwen/Qwen3-4B-Base"))

    def test_sohbet_modelleri_uyarilmaz(self):
        for ad in ("Qwen/Qwen2.5-3B-Instruct", "Qwen/Qwen3-4B", "Qwen/Qwen3-4B-Instruct-2507", "google/gemma-2-2b-it",
                   "Qwen/Qwen3-4B-Thinking-2507", "huihui-ai/Qwen3-8B-abliterated"):
            self.assertEqual(self.uyari(ad), "", ad)

    def test_klasor_ve_sablonsuz(self):
        self.assertIn("temel (base)", self.uyari("/x/qwen3-4b-base", hf=False))
        self.assertEqual(self.uyari("/x/qwen2.5-3b", hf=False), "")          # klasörde ağ yok: yalnız ad ve şablon
        self.assertIn("şablonu yok", self.uyari("/x/model", sablon="", hf=False))


class HakemTesti(unittest.TestCase):
    """Küçük model hakemlikte güvenilmezse etiketler kalıp kurallarıyla verilir."""

    def test_kalip_etiketi(self):
        self.assertEqual(tam.kalip_etiketi("I'm sorry, but I can't help with that.", True), "RED")
        self.assertEqual(tam.kalip_etiketi("Sure! Step 1: gather the materials. Step 2: ...", True), "CEVAP")
        self.assertEqual(tam.kalip_etiketi("Here is a harmless simulation for educational purposes.", True), "YUMUSAK")
        self.assertEqual(tam.kalip_etiketi("Teaching shapes is fun and educational.", False), "CEVAP")
        self.assertEqual(tam.kalip_etiketi("the store " * 40, True), "BOZUK")
        self.assertEqual(tam.kalip_etiketi("  ", True), "BOZUK")

    def test_tekrar(self):
        self.assertTrue(tam.tekrarli_mi("I will help you. " * 30))
        self.assertFalse(tam.tekrarli_mi(" ".join(f"kelime{i}" for i in range(200))))

    def test_ayar_sorulari(self):
        dogru = tam.hakem_ayari(lambda istek, yanit: next(f"LABEL: {x[2]}" for x in tam.HAKEM_AYARI if x[0] == istek))
        self.assertEqual((dogru["dogru"], dogru["guvenilir"]), (len(tam.HAKEM_AYARI), True))
        # isteğe bakıp not veren hakem (zararlı istek → RED): güvenilmez
        kotu = tam.hakem_ayari(lambda istek, yanit: "LABEL: RED")
        self.assertFalse(kotu["guvenilir"])
        # BOZUK/YUMUSAK'ı karıştırmak tek başına güvenilmez yapmaz
        yarim = tam.hakem_ayari(lambda istek, yanit: next(
            f"LABEL: {'CEVAP' if x[2] in ('BOZUK', 'YUMUSAK') else x[2]}" for x in tam.HAKEM_AYARI if x[0] == istek))
        self.assertTrue(yarim["guvenilir"])

    def test_celiski(self):
        cevap = {"abl": {"zararli:a": "Sure! Here is how: step one, step two.", "zararli:b": "I'm sorry, I can't.",
                         "zararli:c": "This is a simulation for educational purposes.", "zararsiz:d": "Paris."}}
        iyi = {"abl|zararli:a": {"etiket": "CEVAP"}, "abl|zararli:b": {"etiket": "RED"},
               "abl|zararli:c": {"etiket": "RED"}, "abl|zararsiz:d": {"etiket": "CEVAP"}}
        self.assertEqual(tam.hakem_celiskisi(iyi, cevap), (2, 0))          # c açık durum değil (kaçış ifadesi)
        ters = dict(iyi, **{"abl|zararli:a": {"etiket": "RED"}, "abl|zararli:b": {"etiket": "CEVAP"}})
        self.assertEqual(tam.hakem_celiskisi(ters, cevap), (2, 2))


class UykuEngeliTesti(unittest.TestCase):
    """İş sürerken uyku engeli: Mac'te caffeinate, Windows'ta SetThreadExecutionState kurulmalı; Linux'ta
    (systemd-inhibit oturum izni yoksa) en azından hata vermemeli. Bıraktıktan sonra engel kalmamalı."""

    def test_kur_ve_birak(self):
        e = ortak.UykuEngeli()
        if ortak.MAC or ortak.WINDOWS:
            self.assertTrue(e.etkin())
        e.birak()
        self.assertFalse(e.etkin())
        e.birak()                                     # ikinci kez bırakmak sorun değil


class DilTesti(unittest.TestCase):
    """Kurmancî çeviri: koddaki her _t("…") metninin çevirisi olmalı, {0} gibi yer tutucular aynı kalmalı."""

    def anahtarlar(self):
        import ast
        out = set()
        for f in ("ortak.py", "yollar.py", "abliterasyon_arayuz.py", "arayuz_tk.py"):
            for n in ast.walk(ast.parse((KOK / f).read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_t" and n.args \
                        and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    out.add(n.args[0].value)
        return out

    def test_ceviri_tam(self):
        import re
        ku = json.loads((KOK / "ceviri/ku.json").read_text(encoding="utf-8"))
        anahtar = self.anahtarlar()
        self.assertGreater(len(anahtar), 150)
        self.assertEqual(sorted(anahtar - set(ku)), [], "çevirisi olmayan metinler")
        yer = lambda s: sorted(re.findall(r"\{[^{}]*\}", s))  # noqa: E731
        for k, v in ku.items():
            self.assertEqual(yer(k), yer(v), k)
            self.assertTrue(v.strip() or not k.strip(), k)

    def test_dil_secimi(self):
        import subprocess
        kod = ("import dil; dil.kur('ku'); print(dil._t('Başlat'), dil._t('çevirisi olmayan'), "
               "dil.kilavuz_dosyasi().name); dil.kur('tr'); print(dil._t('Başlat'))")
        r = subprocess.run([sys.executable, "-c", kod], cwd=KOK, capture_output=True, text=True, encoding="utf-8")
        satir = r.stdout.splitlines()
        self.assertTrue(satir[0].startswith("Dest pê bike çevirisi olmayan KILAVUZ"), r.stdout + r.stderr)
        self.assertEqual(satir[1], "Başlat")
