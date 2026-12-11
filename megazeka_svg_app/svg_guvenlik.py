"""SVG güvenlik temizleyici ve güvenli render yardımcıları.

megazeka-svg/megazeka_svg/normalize.py ile aynı güvenlik kurallarını uygular:
  - script, foreignObject, iframe, image, style, use, filter, mask, clipPath,
    gradyan, animasyon ve metin öğeleri atılır;
  - href / xlink:href, on* olay işleyicileri, url(...) ve dış bağlantılar
    (http:, https:, javascript:, data:, file:) kaldırılır;
  - XXE / ağ erişimi kapalı lxml ayrıştırıcısı kullanılır.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import numpy as np
from lxml import etree
from PIL import Image

SVG_NS = "http://www.w3.org/2000/svg"
_SVG_BLOCK_RE = re.compile(r"<svg\b[^>]*>.*?</svg>", re.DOTALL | re.IGNORECASE)

# megazeka_svg/normalize.py FORBIDDEN_TAGS ile uyumlu + <a> güvenlik için eklendi
YASAKLI_ETIKETLER = frozenset(
    {
        "text",
        "tspan",
        "textpath",
        "tref",
        "image",
        "lineargradient",
        "radialgradient",
        "meshgradient",
        "filter",
        "mask",
        "clippath",
        "use",
        "style",
        "pattern",
        "foreignobject",
        "script",
        "animate",
        "animatetransform",
        "animatemotion",
        "animatecolor",
        "set",
        "switch",
        "marker",
        "symbol",
        "audio",
        "video",
        "canvas",
        "iframe",
        "a",
    }
)

IZINLI_ETIKETLER = frozenset(
    {
        "svg",
        "g",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polygon",
        "polyline",
    }
)

IZINLI_OZNITELIKLER = frozenset(
    {
        "viewbox",
        "width",
        "height",
        "d",
        "fill",
        "fill-rule",
        "fill-opacity",
        "stroke",
        "stroke-width",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-dasharray",
        "stroke-dashoffset",
        "stroke-opacity",
        "opacity",
        "transform",
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "points",
    }
)

YASAKLI_OZNITELIKLER = frozenset({"filter", "mask", "clip-path", "href", "src", "style"})
_TEHLIKELI_DEGER_RE = re.compile(
    r"(?:url\s*\(|javascript\s*:|vbscript\s*:|data\s*:|https?\s*:|file\s*:|//|expression\s*\()",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TemizlemeSonucu:
    svg: str | None
    hata: str = ""
    cikarilanlar: tuple[str, ...] = ()

    @property
    def gecerli(self) -> bool:
        return bool(self.svg) and not self.hata


def _yerel_ad(etiket: object) -> str:
    if not isinstance(etiket, str):
        return ""
    if "}" in etiket:
        return etiket.rsplit("}", 1)[1].lower()
    return etiket.lower()


def svg_cikar(metin: str) -> str:
    """Ham model çıktısından ilk <svg ...>...</svg> bloğunu çıkarır."""
    if not metin:
        return ""
    m = _SVG_BLOCK_RE.search(metin)
    return m.group(0).strip() if m else metin.strip()


def _temiz_eleman(elem: etree._Element, cikarilanlar: list[str], kok: bool = False) -> etree._Element | None:
    if not isinstance(elem.tag, str):
        return None
    ad = _yerel_ad(elem.tag)
    if ad in YASAKLI_ETIKETLER:
        cikarilanlar.append(f"tag:{ad}")
        return None
    if ad not in IZINLI_ETIKETLER:
        cikarilanlar.append(f"tag:{ad}")
        return None
    if kok and ad != "svg":
        return None

    yeni = etree.Element(f"{{{SVG_NS}}}{ad}", nsmap={None: SVG_NS} if kok else None)
    for k, v in elem.attrib.items():
        if not isinstance(k, str):
            continue
        lk = _yerel_ad(k)
        deger = (v or "").strip()
        if lk.startswith("on") or lk in YASAKLI_OZNITELIKLER or lk not in IZINLI_OZNITELIKLER:
            cikarilanlar.append(f"attr:{lk}")
            continue
        if _TEHLIKELI_DEGER_RE.search(deger):
            cikarilanlar.append(f"val:{lk}")
            continue
        hedef_ad = "viewBox" if lk == "viewbox" else lk
        yeni.set(hedef_ad, deger)

    if kok and "viewBox" not in yeni.attrib:
        yeni.set("viewBox", "0 0 128 128")

    for cocuk in elem:
        temiz_cocuk = _temiz_eleman(cocuk, cikarilanlar, kok=False)
        if temiz_cocuk is not None:
            yeni.append(temiz_cocuk)

    return yeni


def svg_temizle(ham_metin: str) -> TemizlemeSonucu:
    """Ham model çıktısını çıkarır, XML ve güvenlik kurallarıyla temizler."""
    svg_metin = svg_cikar(ham_metin)
    if not svg_metin:
        return TemizlemeSonucu(svg=None, hata="Boş çıktı.")

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        huge_tree=False,
        recover=False,
        remove_comments=True,
        remove_pis=True,
    )
    try:
        kok = etree.fromstring(svg_metin.encode("utf-8"), parser=parser)
    except Exception as exc:
        return TemizlemeSonucu(svg=None, hata=f"Geçersiz SVG/XML: {exc}")

    if _yerel_ad(kok.tag) != "svg":
        return TemizlemeSonucu(svg=None, hata="Kök öğe <svg> değil.")

    cikarilanlar: list[str] = []
    temiz_kok = _temiz_eleman(kok, cikarilanlar, kok=True)
    if temiz_kok is None:
        return TemizlemeSonucu(svg=None, hata="Güvenli SVG oluşturulamadı.", cikarilanlar=tuple(cikarilanlar))

    svg_str = etree.tostring(temiz_kok, encoding="unicode")
    return TemizlemeSonucu(svg=svg_str, hata="", cikarilanlar=tuple(cikarilanlar))


def _beyaz_tuval(img: Image.Image, boyut: int) -> Image.Image:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    if w <= 0 or h <= 0:
        raise ValueError("Render edilen görüntü boş.")
    if w != boyut or h != boyut:
        if max(w, h) != boyut:
            olcek = boyut / float(max(w, h))
            nw = max(1, int(round(w * olcek)))
            nh = max(1, int(round(h * olcek)))
            rgba = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
            w, h = rgba.size
    tuval = Image.new("RGBA", (boyut, boyut), (255, 255, 255, 255))
    tuval.alpha_composite(rgba, dest=((boyut - w) // 2, (boyut - h) // 2))
    return tuval.convert("RGB")


def svg_render(svg: str, boyut: int = 256) -> Image.Image:
    """Temizlenmiş SVG'yi beyaz zemin üstünde boyut×boyut RGB PIL görüntüsüne çevirir."""
    if not svg or not isinstance(svg, str):
        raise ValueError("Geçersiz SVG metni.")
    import resvg_py

    png_bytes = resvg_py.svg_to_bytes(svg_string=svg, width=boyut, height=boyut, dpi=96.0)
    raw = Image.open(io.BytesIO(png_bytes))
    return _beyaz_tuval(raw, boyut)


def bos_render_mi(img: Image.Image, min_murekkep: float = 0.001) -> bool:
    """Render edilen görüntü neredeyse tamamen beyazsa True döner."""
    arr = np.asarray(img.convert("RGB"), dtype=np.uint8)
    if arr.size == 0:
        return True
    nonwhite = np.any(arr < 250, axis=-1)
    return float(np.mean(nonwhite)) < min_murekkep
