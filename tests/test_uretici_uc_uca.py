"""Sahte llama-server yanıtlarıyla uçtan uca akışlı üretim, döngü kesme ve güvenlik testleri."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image

from megazeka_svg_app.ayarlar import Ayarlar
from megazeka_svg_app.uretici import Uretici

FIXTURE_YOL = Path(__file__).parent / "fixtures" / "colab_dongu_ornekleri.json"


class _SahteLlamaServer:
    def __init__(self, parcalar: list[str]):
        self.parcalar = parcalar
        self.son_istek = None
        self.gonderilen_parca = 0
        self.server = None
        self.thread = None

    def __enter__(self):
        dis = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                if self.path == "/health":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"status":"ok"}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                uzunluk = int(self.headers.get("Content-Length", "0"))
                govde = self.rfile.read(uzunluk).decode("utf-8")
                dis.son_istek = json.loads(govde)

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.end_headers()
                try:
                    for p in dis.parcalar:
                        dis.gonderilen_parca += 1
                        satir = "data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) + "\n\n"
                        self.wfile.write(satir.encode("utf-8"))
                        self.wfile.flush()
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    @property
    def adres(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


def test_gorselden_svg_uc_uca():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><path d="M16 16H112V112H16Z" fill="#d32f2f"/></svg>'
    parcalar = [svg[i : i + 16] for i in range(0, len(svg), 16)]
    img = Image.new("RGB", (200, 150), (211, 47, 47))

    with _SahteLlamaServer(parcalar) as sunucu:
        uretici = Uretici(Ayarlar(dil="en"), sunucu_adresi=sunucu.adres)
        try:
            gelen_parcalar = []
            sonuc = uretici.gorselden_uret(
                img,
                tohum=42,
                parca_bildir=lambda m, n: gelen_parcalar.append(n),
            )
        finally:
            uretici.kapat()

    assert sonuc.svg is not None
    assert sonuc.onizleme is not None
    assert not sonuc.bos_render
    assert sonuc.render_hata == ""
    assert not sonuc.onarildi
    assert len(gelen_parcalar) == len(parcalar)
    assert sunucu.son_istek["seed"] == 42
    assert sunucu.son_istek["top_p"] == 0.95
    assert sunucu.son_istek["top_k"] == 64
    assert sunucu.son_istek["repeat_penalty"] == 1.05
    assert sunucu.son_istek["chat_template_kwargs"] == {"enable_thinking": False}
    assert sunucu.son_istek["messages"][0]["content"][1]["text"] == "Convert this image to SVG code."


def test_metinden_svg_beta_uc_uca():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><path d="M64 14L110 110H18Z" fill="#2e7d32"/></svg>'
    with _SahteLlamaServer([svg]) as sunucu:
        uretici = Uretici(Ayarlar(dil="tr", beta_acik=True), sunucu_adresi=sunucu.adres)
        try:
            sonuc = uretici.metinden_uret("yeşil bir üçgen", tohum=7)
        finally:
            uretici.kapat()

    assert sonuc.svg is not None
    assert sonuc.onizleme is not None
    assert not sonuc.bos_render
    assert sunucu.son_istek["messages"] == [{"role": "user", "content": "Bunu SVG olarak çiz: yeşil bir üçgen"}]


def test_akis_sirasi_dongu_kesilir_ve_onarilir():
    ornekler = json.loads(FIXTURE_YOL.read_text(encoding="utf-8"))
    dongulu = ornekler["tekrar"]["raw_full"] + " 12 34" * 500
    parcalar = [dongulu[i : i + 24] for i in range(0, len(dongulu), 24)]

    with _SahteLlamaServer(parcalar) as sunucu:
        uretici = Uretici(Ayarlar(), sunucu_adresi=sunucu.adres)
        try:
            sonuc = uretici.metinden_uret("test döngü", tohum=99)
        finally:
            uretici.kapat()

    assert sonuc.dongu_sebep in {"tekrar", "uzunluk", "kucuk_adim"}
    assert sonuc.onarildi
    assert sonuc.svg is not None and "</svg>" in sonuc.svg
    assert sonuc.onizleme is not None
    assert sonuc.render_hata == ""
    assert len(sonuc.ham_metin) < len(dongulu)  # akış erken kesildi


def test_zararli_svg_onizlemeden_once_temizlenir():
    zararli = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" onload="bad()">'
        '<script>evil()</script>'
        '<path d="M10 10H110V110H10Z" fill="#000" href="https://evil.example"/>'
        '</svg>'
    )
    with _SahteLlamaServer([zararli]) as sunucu:
        uretici = Uretici(Ayarlar(), sunucu_adresi=sunucu.adres)
        try:
            sonuc = uretici.metinden_uret("kare", tohum=1)
        finally:
            uretici.kapat()

    assert sonuc.svg is not None
    assert "<script" not in sonuc.svg.lower()
    assert "href" not in sonuc.svg.lower()
    assert "onload" not in sonuc.svg.lower()
    assert sonuc.cikarilan_guvenlik
    assert sonuc.onizleme is not None
