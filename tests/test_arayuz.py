"""PySide6 arayüz birim testleri (ağsız, pencere gösterilmeden)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from megazeka_svg_app.arayuz import AnaPencere
from megazeka_svg_app.ayarlar import Ayarlar
from megazeka_svg_app.donanim import DonanimBilgisi


def _app():
    return QApplication.instance() or QApplication([])


def test_beta_sekmesi_varsayilan_kapali_ve_acilabilir(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGAZEKA_SVG_EV", str(tmp_path))
    _app()
    donanim = DonanimBilgisi(gpu_adi="RTX 4060", vram_gb=8.0, ram_gb=16.0, kaynak="nvidia-smi")

    # Varsayılan: beta kapalı -> yalnız 1 sekme (Görselden SVG)
    Ayarlar(beta_acik=False).kaydet()
    p1 = AnaPencere(donanim=donanim, sunucu_adresi="http://127.0.0.1:9")
    try:
        assert p1.sekmeler.count() == 1
        assert "Q5_K_M" in p1.donanim_rozeti.text()
        assert "Görselden SVG" in p1.sekmeler.tabText(0)
    finally:
        p1.close()

    # Beta açık -> 2 sekme (Görselden SVG + Yazıdan SVG Beta)
    Ayarlar(beta_acik=True, dil="tr").kaydet()
    p2 = AnaPencere(donanim=donanim, sunucu_adresi="http://127.0.0.1:9")
    try:
        assert p2.sekmeler.count() == 2
        assert "Beta" in p2.sekmeler.tabText(1)
        assert "basit ve tutarsız" in p2.beta_uyari_etiket.text()
    finally:
        p2.close()

    # Dil EN -> İngilizce metinler
    Ayarlar(beta_acik=True, dil="en").kaydet()
    p3 = AnaPencere(donanim=donanim, sunucu_adresi="http://127.0.0.1:9")
    try:
        assert p3.sekmeler.tabText(0) == "Image to SVG"
        assert p3.sekmeler.tabText(1) == "Text to SVG (Beta)"
        assert "Beta:" in p3.beta_uyari_etiket.text()
    finally:
        p3.close()
