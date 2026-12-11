"""İndirici, devam ettirme (Range) ve SHA-256 doğrulama ağsız birim testleri."""

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from megazeka_svg_app.ayarlar import Ayarlar
from megazeka_svg_app.indirici import KurulumHatasi, indir, kurulum_durumu


class _DosyaSunucu:
    def __init__(self, icerik: bytes):
        self.icerik = icerik
        self.server = None
        self.thread = None

    def __enter__(self):
        veri = self.icerik

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_HEAD(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(veri)))
                self.end_headers()

            def do_GET(self):
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    bas = int(rng.split("=")[1].split("-")[0])
                    parca = veri[bas:]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {bas}-{len(veri)-1}/{len(veri)}")
                    self.send_header("Content-Length", str(len(parca)))
                    self.end_headers()
                    self.wfile.write(parca)
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(veri)))
                    self.end_headers()
                    self.wfile.write(veri)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_port}/dosya.bin"

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


def test_indir_devam_ve_sha256_dogru(tmp_path):
    veri = b"megazeka-svg-test-verisi-" * 400
    beklenen = hashlib.sha256(veri).hexdigest()
    hedef = tmp_path / "model.gguf"
    # Yarıda kalmış .part dosyasından devam
    hedef.with_name("model.gguf.part").write_bytes(veri[:100])

    olaylar = []
    with _DosyaSunucu(veri) as url, requests.Session() as oturum:
        oturum.trust_env = False
        boyut = indir(
            url,
            hedef,
            oturum,
            len(veri),
            lambda b, t, h: olaylar.append((b, t)),
            beklenen_sha256=beklenen,
        )
    assert boyut == len(veri)
    assert hedef.read_bytes() == veri
    assert olaylar[-1] == (len(veri), len(veri))


def test_indir_sha256_hatasi_dosyayi_siler(tmp_path):
    veri = b"bozuk-icerik-123456"
    hedef = tmp_path / "bozuk.gguf"
    with _DosyaSunucu(veri) as url, requests.Session() as oturum:
        oturum.trust_env = False
        with pytest.raises(KurulumHatasi, match="SHA-256"):
            indir(url, hedef, oturum, len(veri), lambda *_: None, beklenen_sha256="0" * 64)
    assert not hedef.exists()
    assert not hedef.with_name("bozuk.gguf.part").exists()


def test_yerel_yollar_agsiz_hazir(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGAZEKA_SVG_EV", str(tmp_path))
    gguf = tmp_path / "yerel.gguf"
    mmproj = tmp_path / "yerel-mmproj.gguf"
    gguf.write_bytes(b"GGUF")
    mmproj.write_bytes(b"GGUF")

    ayar = Ayarlar(yerel_gguf=str(gguf), yerel_mmproj=str(mmproj))
    motor_dir = ayar.motor_dizini / "bin"
    motor_dir.mkdir(parents=True, exist_ok=True)
    (motor_dir / "llama-server.exe").write_bytes(b"MZ")

    durumlar = kurulum_durumu(ayar)
    assert all(hazir for hazir, _ in durumlar)
