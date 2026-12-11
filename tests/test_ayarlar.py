"""Ayar saklama, doğrulama ve sürüm göçü birim testleri."""

import json

import pytest

from megazeka_svg_app.ayarlar import AYAR_SURUMU, VARSAYILAN_LLAMA_ETIKET, VARSAYILAN_REPO, Ayarlar


def test_ayar_kaydet_ve_oku(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGAZEKA_SVG_EV", str(tmp_path))
    a = Ayarlar(kuantizasyon="Q5_K_M", gpu_katman=30, sicaklik=0.65, en_cok_token=1536, beta_acik=True, dil="en")
    a.dogrula()
    a.kaydet()

    okunan = Ayarlar.oku()
    assert okunan.kuantizasyon == "Q5_K_M"
    assert okunan.gpu_katman == 30
    assert okunan.sicaklik == pytest.approx(0.65)
    assert okunan.en_cok_token == 1536
    assert okunan.beta_acik is True
    assert okunan.dil == "en"


def test_ayar_gocu_eski_sema(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGAZEKA_SVG_EV", str(tmp_path))
    eski = {
        "model_repo": "KULLANICI/megazeka-svg-GGUF",
        "model_dosya": "megazeka-svg-v1.2-q8_0.gguf",
        "llama_cpp_etiket": "b12844",
        "beta": True,
        "temperature": 0.5,
        "max_tokens": 1024,
        "language": "en-US",
    }
    (tmp_path / "ayarlar.json").write_text(json.dumps(eski), encoding="utf-8")

    okunan = Ayarlar.oku()
    assert okunan.ayar_surumu == AYAR_SURUMU
    assert okunan.model_repo == VARSAYILAN_REPO
    assert okunan.kuantizasyon == "Q8_0"
    assert okunan.llama_cpp_etiket == VARSAYILAN_LLAMA_ETIKET
    assert okunan.beta_acik is True
    assert okunan.sicaklik == pytest.approx(0.5)
    assert okunan.en_cok_token == 1024
    assert okunan.dil == "en"


def test_ayar_dogrulama_hatalari():
    with pytest.raises(ValueError):
        Ayarlar(kuantizasyon="Q2_K").dogrula()
    with pytest.raises(ValueError):
        Ayarlar(sicaklik=3.0).dogrula()
    with pytest.raises(ValueError):
        Ayarlar(yerel_gguf="model.bin").dogrula()
    with pytest.raises(ValueError):
        Ayarlar(dil="de").dogrula()
