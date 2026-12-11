"""Üretim istemlerinin eğitim/ölçüm defterleriyle birebir aynı olduğu ve görsel ön işleme testleri."""

from PIL import Image

from megazeka_svg_app.istem import (
    GORSEL_ISTEM_EN,
    GORSEL_ISTEM_TR,
    IMAGE_PROMPTS,
    METIN_ISTEM_EN,
    METIN_ISTEM_TR,
    MODEL_GORSEL_BOYUTU,
    TEXT_PROMPTS_EN,
    TEXT_PROMPTS_TR,
    gorsel_istem_metni,
    gorsel_mesajlari,
    gorsel_onisle,
    metin_istem_metni,
    metin_mesajlari,
)


def test_istemler_egitim_defterleriyle_birebir():
    # colab/notebook_olustur_v11.py ve notebook_olustur_v12.py'deki kesin metinler
    assert IMAGE_PROMPTS == (
        "Convert this image to SVG code.",
        "Bu görseli SVG koduna çevir.",
        "Vectorize this image as a clean 128x128 SVG.",
        "Bu resmi sade bir 128x128 SVG olarak çiz.",
    )
    assert TEXT_PROMPTS_EN == (
        "Draw this as SVG: {caption}",
        "Create a clean 128x128 SVG for: {caption}",
        "Generate SVG code depicting: {caption}",
    )
    assert TEXT_PROMPTS_TR == (
        "Bunu SVG olarak çiz: {caption}",
        "Şunun için sade bir 128x128 SVG kodu yaz: {caption}",
        "Aşağıdaki açıklamayı SVG olarak çiz: {caption}",
    )
    assert gorsel_istem_metni("en") == GORSEL_ISTEM_EN == "Convert this image to SVG code."
    assert gorsel_istem_metni("tr") == GORSEL_ISTEM_TR == "Bu görseli SVG koduna çevir."
    assert metin_istem_metni("kırmızı bir kalp", "tr") == "Bunu SVG olarak çiz: kırmızı bir kalp"
    assert metin_istem_metni("a red heart", "en") == "Draw this as SVG: a red heart"
    assert METIN_ISTEM_TR == "Bunu SVG olarak çiz: {caption}"
    assert METIN_ISTEM_EN == "Draw this as SVG: {caption}"


def test_gorsel_onisle_128_beyaz_kare():
    # 200x100 saydam kenarlı RGBA görsel -> 128x128 beyaz zeminli RGB
    ham = Image.new("RGBA", (200, 100), (220, 30, 30, 255))
    islenmis = gorsel_onisle(ham)
    assert islenmis.mode == "RGB"
    assert islenmis.size == (MODEL_GORSEL_BOYUTU, MODEL_GORSEL_BOYUTU)
    # Üst/alt boşluk beyaz olmalı, orta kırmızı olmalı
    assert islenmis.getpixel((64, 5)) == (255, 255, 255)
    assert islenmis.getpixel((64, 64)) == (220, 30, 30)


def test_mesaj_sirasi_once_gorsel_sonra_metin():
    img = Image.new("RGB", (64, 64), (0, 128, 255))
    msgs = gorsel_mesajlari(img, dil="en")
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    icerik = msgs[0]["content"]
    assert icerik[0]["type"] == "image_url"
    assert icerik[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert icerik[1] == {"type": "text", "text": "Convert this image to SVG code."}

    t_msgs = metin_mesajlari("mavi bir daire", dil="tr")
    assert t_msgs == [{"role": "user", "content": "Bunu SVG olarak çiz: mavi bir daire"}]
