"""Paketlenmiş (PyInstaller) uygulamanın giriş noktası: argüman yoksa arayüz, varsa komut satırı modu."""

import sys

from megazeka_svg_app.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
