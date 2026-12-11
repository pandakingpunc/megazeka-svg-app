"""Eğitim ve değerlendirme defterleriyle birebir aynı istem şablonları ve görsel ön işleme.

Kaynak: megazeka-svg/colab/notebook_olustur_v11.py ve notebook_olustur_v12.py,
görsel boyutlandırma: megazeka-svg/megazeka_svg/normalize.py (_composite_white_square).
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

MODEL_GORSEL_BOYUTU = 128

# colab/notebook_olustur_v11.py ile birebir aynı
IMAGE_PROMPTS = (
    "Convert this image to SVG code.",
    "Bu görseli SVG koduna çevir.",
    "Vectorize this image as a clean 128x128 SVG.",
    "Bu resmi sade bir 128x128 SVG olarak çiz.",
)

# colab/notebook_olustur_v12.py ile birebir aynı
TEXT_PROMPTS_EN = (
    "Draw this as SVG: {caption}",
    "Create a clean 128x128 SVG for: {caption}",
    "Generate SVG code depicting: {caption}",
)

TEXT_PROMPTS_TR = (
    "Bunu SVG olarak çiz: {caption}",
    "Şunun için sade bir 128x128 SVG kodu yaz: {caption}",
    "Aşağıdaki açıklamayı SVG olarak çiz: {caption}",
)

# Ölçümlerde kullanılan birincil istemler
GORSEL_ISTEM_EN = IMAGE_PROMPTS[0]
GORSEL_ISTEM_TR = IMAGE_PROMPTS[1]
METIN_ISTEM_EN = TEXT_PROMPTS_EN[0]
METIN_ISTEM_TR = TEXT_PROMPTS_TR[0]


def gorsel_istem_metni(dil: str = "tr") -> str:
    """Görselden SVG üretimi için eğitimde görülen talimat metni."""
    if (dil or "tr").lower().startswith("en"):
        return GORSEL_ISTEM_EN
    return GORSEL_ISTEM_TR


def metin_istem_metni(aciklama: str, dil: str = "tr") -> str:
    """Yazıdan SVG (Beta) üretimi için eğitimde görülen talimat metni."""
    temiz = (aciklama or "").strip()
    if not temiz:
        raise ValueError("Açıklama boş olamaz.")
    sablon = METIN_ISTEM_EN if (dil or "tr").lower().startswith("en") else METIN_ISTEM_TR
    return sablon.format(caption=temiz)


def gorsel_onisle(girdi: str | Path | bytes | Image.Image, boyut: int = MODEL_GORSEL_BOYUTU) -> Image.Image:
    """Görseli modelin eğitimde gördüğü 128×128 beyaz zeminli RGB kareye getirir.

    megazeka_svg/normalize.py içindeki ``_composite_white_square`` ile aynı mantık:
    en-boy oranını koruyarak uzun kenarı ``boyut`` yapar, RGBA'yı beyaz tuvale ortalar, RGB döner.
    """
    if isinstance(girdi, Image.Image):
        img = girdi
    elif isinstance(girdi, (bytes, bytearray)):
        img = Image.open(io.BytesIO(girdi))
    else:
        img = Image.open(Path(girdi))

    rgba = img.convert("RGBA")
    w, h = rgba.size
    if w <= 0 or h <= 0:
        raise ValueError("Görsel boyutları geçersiz.")

    if w != boyut or h != boyut:
        if max(w, h) != boyut:
            olcek = boyut / float(max(w, h))
            nw = max(1, int(round(w * olcek)))
            nh = max(1, int(round(h * olcek)))
            rgba = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
            w, h = rgba.size

    tuval = Image.new("RGBA", (boyut, boyut), (255, 255, 255, 255))
    ox = (boyut - w) // 2
    oy = (boyut - h) // 2
    tuval.alpha_composite(rgba, dest=(ox, oy))
    return tuval.convert("RGB")


def gorsel_data_url(img: Image.Image) -> str:
    """PIL görüntüsünü base64 PNG data URL'ye çevirir."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def gorsel_mesajlari(girdi: str | Path | bytes | Image.Image, dil: str = "tr", istem_metni: str | None = None) -> list[dict]:
    """OpenAI-uyumlu /v1/chat/completions görsel→SVG mesaj listesi (önce görsel, sonra metin)."""
    islenmis = gorsel_onisle(girdi, boyut=MODEL_GORSEL_BOYUTU)
    metin = istem_metni if istem_metni is not None else gorsel_istem_metni(dil)
    return [
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": gorsel_data_url(islenmis)}},
                {"type": "text", "text": metin},
            ],
        }
    ]


def metin_mesajlari(aciklama: str, dil: str = "tr", istem_metni: str | None = None) -> list[dict]:
    """OpenAI-uyumlu /v1/chat/completions metin→SVG mesaj listesi."""
    metin = istem_metni if istem_metni is not None else metin_istem_metni(aciklama, dil)
    return [{"role": "user", "content": metin}]
