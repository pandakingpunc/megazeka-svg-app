"""Megazeka-SVG komut satırı ve arayüz giriş noktası."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .ayarlar import Ayarlar


class TurkceArgumanlar(argparse.ArgumentParser):
    def format_usage(self):
        return super().format_usage().replace("usage:", "kullanım:", 1)

    def format_help(self):
        return super().format_help().replace("usage:", "kullanım:", 1)

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"Hata: {message}\n")


def _argumanlar(argv):
    parser = TurkceArgumanlar(
        prog="python -m megazeka_svg_app",
        description="Görselleri yerel Megazeka-SVG modeliyle temiz SVG koduna çevirin.",
        add_help=False,
    )
    parser._optionals.title = "seçenekler"
    parser.add_argument("-h", "--help", action="help", help="Bu yardım metnini göster.")
    parser.add_argument("--surum", action="version", version=f"Megazeka-SVG {__version__}")
    kip = parser.add_mutually_exclusive_group()
    kip.add_argument("--gorsel", metavar="YOL", help="Bu görseli SVG koduna çevir.")
    kip.add_argument("--metin", metavar="AÇIKLAMA", help="(Beta) Bu açıklamadan SVG kodu üret.")
    kip.add_argument("--kurulum", action="store_true", help="Eksik kurulum dosyalarını indir.")
    parser.add_argument("--cikti", metavar="YOL", help="Üretilen SVG'yi bu dosyaya yaz.")
    parser.add_argument("--gguf", metavar="YOL", help="Yerel GGUF model dosyası kullan.")
    parser.add_argument("--mmproj", metavar="YOL", help="Yerel mmproj dosyası kullan.")
    parser.add_argument("--tohum", type=int, default=None, help="Üretim tohumu (seed).")
    args = parser.parse_args(argv)
    if (args.gguf or args.mmproj or args.cikti) and not (args.gorsel or args.metin or args.kurulum):
        parser.error("--gguf, --mmproj veya --cikti ile birlikte --gorsel, --metin veya --kurulum belirtin.")
    return args


def _durum(mesaj: str) -> None:
    print(mesaj, file=sys.stderr, flush=True)


def _kurulum(ayarlar: Ayarlar) -> None:
    from .indirici import ADIMLAR, kur

    etiketler = dict(ADIMLAR)

    def bildir(olay):
        metin = f"{etiketler[olay.adim]} · {olay.mesaj}"
        if olay.indirilen or olay.toplam is not None:
            metin += f" · {olay.boyut_metni()}"
        if olay.durum != "hata":
            print(metin, flush=True)

    kur(ayarlar, bildir)


def _uret(args, ayarlar: Ayarlar) -> int:
    from .uretici import Uretici

    uretici = Uretici(ayarlar)
    try:
        if args.gorsel:
            yol = Path(args.gorsel)
            if not yol.is_file():
                raise ValueError(f"Görsel dosyası bulunamadı: {yol}")
            sonuc = uretici.gorselden_uret(yol, tohum=args.tohum, durum_bildir=_durum)
        else:
            sonuc = uretici.metinden_uret(args.metin, tohum=args.tohum, durum_bildir=_durum)
    finally:
        uretici.kapat()

    if not sonuc.svg:
        _durum(f"SVG üretilemedi: {sonuc.render_hata}")
        return 1
    if args.cikti:
        Path(args.cikti).write_text(sonuc.svg, encoding="utf-8")
        _durum(f"Kaydedildi: {args.cikti} ({sonuc.sure_sn:.1f} sn, {sonuc.token_sn:.1f} tok/sn)")
    else:
        print(sonuc.svg)
    return 0


def main(argv=None) -> int:
    for akis in (sys.stdout, sys.stderr):
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(encoding="utf-8")
    args = _argumanlar(argv)
    if not args.gorsel and not args.metin and not args.kurulum:
        from .arayuz import calistir

        return calistir()
    try:
        ayarlar = Ayarlar.oku()
        if args.gguf is not None:
            ayarlar.yerel_gguf = args.gguf.strip()
        if args.mmproj is not None:
            ayarlar.yerel_mmproj = args.mmproj.strip()
        ayarlar.dogrula()
        if args.kurulum:
            _kurulum(ayarlar)
            return 0
        return _uret(args, ayarlar)
    except KeyboardInterrupt:
        _durum("İşlem durduruldu.")
        return 130
    except (OSError, RuntimeError, ValueError, ImportError) as hata:
        _durum(f"Hata: {hata}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
