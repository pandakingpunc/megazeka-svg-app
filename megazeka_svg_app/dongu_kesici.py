"""Döngü kesici ve yarım SVG onarımı.

megazeka-svg/colab/dongu_kesici.py ile birebir aynı eşikler ve algoritma:
  - uzunluk    : <svg ...> kısmı 2.000 karakteri aştı ve kapanmadı
  - tekrar     : son kısım aynı parçanın en az 3 kez, toplam >= 120 karakter birebir tekrarı
  - kucuk_adim : harf araya girmeden >= 40 ardışık (x,y) çifti |dx|,|dy| <= 1
"""

from __future__ import annotations

import re

DONGU_CHAR_LIM = 2000
DONGU_TINY_LIM = 40
DONGU_MIN_COVER = 120

_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_NUM_BLOCK_RE = re.compile(r"(?:-?\d+(?:\.\d+)?(?:[ ,]+|$))+")


def _svg_kismi(text: str) -> tuple[str, int]:
    i = text.find("<svg")
    return (text[i:], i) if i >= 0 else ("", -1)


def periyot_bul(s: str, min_p: int = 6, max_p: int = 300, min_cover: int = DONGU_MIN_COVER) -> tuple[int, int]:
    """Sondaki birebir tekrarın (periyot, tekrar sayısı); yoksa (0, 0)."""
    n = len(s)
    for p in range(min_p, min(max_p, n // 3) + 1):
        reps = max(3, -(-min_cover // p))
        if p * reps > n:
            break
        unit = s[n - p:]
        if s[n - p * reps:] == unit * reps:
            k = reps
            while n - p * (k + 1) >= 0 and s[n - p * (k + 1): n - p * k] == unit:
                k += 1
            return p, k
    return 0, 0


def kucuk_adim_kosusu(s: str, tail: int = 1500) -> tuple[int, int]:
    """(en uzun küçük adım koşusu, koşunun s içindeki başlangıç karakteri)."""
    off = max(0, len(s) - tail)
    best, best_start = 0, -1
    for m in _NUM_BLOCK_RE.finditer(s[off:]):
        nums = [(float(x.group(0)), off + m.start() + x.start()) for x in _NUM_RE.finditer(m.group(0))]
        pts = [(nums[j][0], nums[j + 1][0], nums[j][1]) for j in range(0, len(nums) - 1, 2)]
        run, run_start = 0, -1
        for a, b in zip(pts, pts[1:]):
            if abs(a[0] - b[0]) <= 1 and abs(a[1] - b[1]) <= 1:
                if run == 0:
                    run_start = a[2]
                run += 1
                if run > best:
                    best, best_start = run, run_start
            else:
                run = 0
    return best, best_start


def dongu_sebebi(text: str) -> str:
    """Üretilen metin döngüde mi? Sebep ('uzunluk' / 'tekrar' / 'kucuk_adim') ya da ''."""
    s, _ = _svg_kismi(text)
    if not s:
        return "uzunluk" if len(text) > 3 * DONGU_CHAR_LIM else ""
    if "</svg>" in s:
        return ""
    if len(s) > DONGU_CHAR_LIM:
        return "uzunluk"
    if periyot_bul(s)[0]:
        return "tekrar"
    if kucuk_adim_kosusu(s)[0] >= DONGU_TINY_LIM:
        return "kucuk_adim"
    return ""


def kapali_mi(text: str) -> bool:
    s, _ = _svg_kismi(text)
    return bool(s) and "</svg>" in s


def _kesim_noktasi(s: str) -> int:
    """Döngünün başladığı yer: o noktadan sonrası atılır."""
    cut = min(len(s), DONGU_CHAR_LIM)
    p, k = periyot_bul(s)
    if p:
        cut = min(cut, len(s) - p * (k - 1))  # tekrarın ilk birimi kalır
    run, start = kucuk_adim_kosusu(s)
    if run >= DONGU_TINY_LIM // 2 and start >= 0:
        cut = min(cut, start)
    return cut


def _kapat(s: str) -> str:
    """Yarım kalan SVG'yi kapatır: açık path'in d özniteliğini ve etiketini kapatıp </svg> ekler."""
    last_open = s.rfind("<path")
    last_close = s.rfind("/>")
    if last_open > last_close:
        tag = s[last_open:]
        if 'd="' in tag and tag.count('"') % 2 == 1:
            fills = re.findall(r'fill="(#[0-9a-fA-F]{3,8}|[a-z]+)"', s[:last_open])
            fill = fills[-1] if fills else "#000"
            return s + f'" fill="{fill}"/></svg>'
        return s[:last_open] + "</svg>"
    return s + "</svg>"


def onar_adaylari(text: str) -> list[str]:
    """Onarım adayları (en çok şekli koruyandan en sadeye). Sözdizimi geçerli ilk aday seçilir."""
    s, _ = _svg_kismi(text)
    if not s or "</svg>" in s:
        return [text]
    s = s[: _kesim_noktasi(s)]
    s = re.sub(r"[\s,]*-?[\d.]*$", "", s)  # yarım kalmış son sayıyı at
    adaylar = []
    cur = s
    for _ in range(8):  # komut argüman sayısı tutmazsa sondan sayı silerek dene
        cur = cur.rstrip(" ,")
        adaylar.append(_kapat(cur.rstrip("MLHVCSQTAZmlhvcsqtaz ,")))
        cur2 = re.sub(r"[\s,]*-?\d+(?:\.\d+)?$", "", cur)
        if cur2 == cur:
            break
        cur = cur2
    lp = s.rfind("<path")
    if lp > 0:
        adaylar.append(s[:lp] + "</svg>")  # son path'i tamamen at
    return adaylar


def onar(text: str, render_fn=None) -> str:
    """Döngülü çıktıyı kesip kapatır. render_fn verilirse render olan ilk aday seçilir."""
    adaylar = onar_adaylari(text)
    if render_fn is None:
        return adaylar[0]
    for a in adaylar:
        try:
            render_fn(a)
            return a
        except Exception:
            continue
    return adaylar[-1]
