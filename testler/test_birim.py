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
