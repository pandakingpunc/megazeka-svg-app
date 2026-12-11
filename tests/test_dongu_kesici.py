"""Döngü kesici ve onarım birim testleri (gerçek Colab ham döngü örnekleriyle)."""

import json
from pathlib import Path

import pytest

from megazeka_svg_app.dongu_kesici import (
    DONGU_CHAR_LIM,
    DONGU_MIN_COVER,
    DONGU_TINY_LIM,
    dongu_sebebi,
    kapali_mi,
    onar,
)
from megazeka_svg_app.svg_guvenlik import svg_render, svg_temizle

FIXTURE_YOL = Path(__file__).parent / "fixtures" / "colab_dongu_ornekleri.json"


@pytest.fixture(scope="module")
def colab_ornekleri():
    return json.loads(FIXTURE_YOL.read_text(encoding="utf-8"))


def test_esikler_egitim_ile_ayni():
    assert DONGU_CHAR_LIM == 2000
    assert DONGU_TINY_LIM == 40
    assert DONGU_MIN_COVER == 120


def test_temiz_svg_yanlis_alarm_vermez():
    temiz = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><path d="M10 10H118V118H10Z" fill="#e11"/></svg>'
    assert kapali_mi(temiz)
    assert dongu_sebebi(temiz) == ""
    assert onar(temiz) == temiz


@pytest.mark.parametrize("tur", ["tekrar", "kucuk_adim", "uzunluk"])
def test_colab_gercek_dongu_yakala_ve_onar(colab_ornekleri, tur):
    ham = colab_ornekleri[tur]["raw_prefix"]
    assert not kapali_mi(ham)
    assert dongu_sebebi(ham) == tur

    def _render_dene(svg_str):
        t = svg_temizle(svg_str)
        assert t.gecerli
        return svg_render(t.svg, boyut=128)

    onarilan = onar(ham, render_fn=_render_dene)
    assert kapali_mi(onarilan)
    temiz = svg_temizle(onarilan)
    assert temiz.gecerli
    img = svg_render(temiz.svg, boyut=128)
    assert img.size == (128, 128)
