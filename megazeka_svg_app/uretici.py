"""llama-server yönetimi ve akışlı SVG üretimi (canlı döngü kesici + onarım + güvenlik temizliği)."""

from __future__ import annotations

import atexit
import json
import random
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image

from .ayarlar import Ayarlar, veri_dizini
from .donanim import DonanimBilgisi, donanim_algila
from .dongu_kesici import dongu_sebebi, kapali_mi, onar
from .indirici import gguf_hatasi, mmproj_hatasi, motor_yolu
from .istem import gorsel_mesajlari, metin_mesajlari
from .svg_guvenlik import bos_render_mi, svg_render, svg_temizle

# Colab ölçümüyle birebir aynı örnekleme sabitleri
VARSAYILAN_TOP_P = 0.95
VARSAYILAN_TOP_K = 64
VARSAYILAN_REPEAT_PENALTY = 1.05


@dataclass(frozen=True)
class UretimSonucu:
    ham_metin: str
    svg: str | None
    onizleme: Image.Image | None
    dongu_sebep: str
    onarildi: bool
    bos_render: bool
    render_hata: str
    cikarilan_guvenlik: tuple[str, ...]
    token_sayisi: int
    sure_sn: float
    tohum: int

    @property
    def token_sn(self) -> float:
        return self.token_sayisi / max(0.001, self.sure_sn)


def _bos_port() -> int:
    with socket.socket() as soket:
        soket.bind(("127.0.0.1", 0))
        return soket.getsockname()[1]


def _bilinmeyen_webui_bayragi(log: str) -> bool:
    return any(
        "--no-webui" in satir
        and any(s in satir for s in ("unknown", "unrecognized", "invalid argument", "invalid option"))
        for satir in log.lower().splitlines()
    )


class Uretici:
    def __init__(
        self,
        ayarlar: Ayarlar,
        *,
        donanim: DonanimBilgisi | None = None,
        sunucu_adresi: str | None = None,
    ):
        self.ayarlar = ayarlar
        self.donanim = donanim
        self.log_yolu = veri_dizini() / "llama-server.log"
        self.surec = None
        self.adres = sunucu_adresi.rstrip("/") if sunucu_adresi else None
        self._harici_sunucu = bool(sunucu_adresi)
        self._log_konumu = 0
        self._kilit = threading.Lock()
        self._kapatiliyor = threading.Event()
        self._iptal = threading.Event()
        atexit.register(self.kapat)

    def iptal_et(self) -> None:
        self._iptal.set()

    def _baslat(self, exe: Path, gguf: Path, mmproj: Path, katman: int, webui_bayragi: bool):
        port = _bos_port()
        komut = [
            str(exe),
            "-m",
            str(gguf),
            "--mmproj",
            str(mmproj),
            "--jinja",
            "-ngl",
            str(katman),
            "-c",
            "4096",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ]
        if webui_bayragi:
            komut.append("--no-webui")
        with self._kilit:
            self._acik_mi()
            self.log_yolu.parent.mkdir(parents=True, exist_ok=True)
            with self.log_yolu.open("ab") as log:
                self._log_konumu = log.tell()
                self.surec = subprocess.Popen(
                    komut,
                    cwd=exe.parent,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            self.adres = f"http://127.0.0.1:{port}"
            return self.surec

    def _acik_mi(self) -> None:
        if self._kapatiliyor.is_set() or self._iptal.is_set():
            raise InterruptedError("Üretim durduruldu.")

    def _log_sonu(self) -> str:
        try:
            with self.log_yolu.open("rb") as log:
                konum = max(self._log_konumu, log.seek(0, 2) - 8192)
                log.seek(konum)
                satirlar = log.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        return "\n".join(satirlar[-12:])

    def _sureci_durdur(self) -> None:
        with self._kilit:
            surec, self.surec = self.surec, None
            if surec is None or surec.poll() is not None:
                return
            surec.terminate()
            try:
                surec.wait(timeout=2)
            except subprocess.TimeoutExpired:
                surec.kill()
                surec.wait()

    def kapat(self) -> None:
        self._kapatiliyor.set()
        self._sureci_durdur()
        atexit.unregister(self.kapat)

    def _saglik_bekle(self, oturum: requests.Session, surec, son_zaman: float) -> str:
        while time.monotonic() < son_zaman:
            self._acik_mi()
            if surec.poll() is not None:
                return f"llama-server.exe kapandı (kod {surec.returncode})."
            try:
                timeout = max(0.05, min(0.8, son_zaman - time.monotonic()))
                with oturum.get(self.adres + "/health", timeout=timeout) as yanit:
                    if yanit.status_code == 200 and surec.poll() is None:
                        return ""
            except requests.RequestException:
                pass
            self._kapatiliyor.wait(0.25)
        return "llama-server.exe 150 saniye içinde hazır olmadı."

    def _sunucuyu_hazirla(self, oturum: requests.Session, bildir) -> None:
        self._acik_mi()
        if self._harici_sunucu and self.adres:
            return
        surec = self.surec
        if surec is not None and surec.poll() is None:
            return
        bilgi = self.donanim if self.donanim is not None else donanim_algila()
        hata_g = gguf_hatasi(self.ayarlar, bilgi)
        if hata_g:
            raise RuntimeError(hata_g)
        hata_m = mmproj_hatasi(self.ayarlar)
        if hata_m:
            raise RuntimeError(hata_m)
        exe = motor_yolu(self.ayarlar)
        if exe is None:
            raise RuntimeError("llama-server.exe bulunamadı. Kurulumu çalıştırın.")

        secim = self.ayarlar.etkin_secim(bilgi)
        katman = secim.gpu_katman
        gguf = self.ayarlar.gguf_yolu(bilgi).resolve()
        mmproj = self.ayarlar.mmproj_yolu.resolve()
        webui_bayragi = True
        son_zaman = time.monotonic() + 150
        if bildir:
            bildir("Çıkarım motoru başlatılıyor…")
        while True:
            try:
                surec = self._baslat(exe.resolve(), gguf, mmproj, katman, webui_bayragi)
            except InterruptedError:
                raise
            except OSError as hata:
                raise RuntimeError(f"llama-server.exe başlatılamadı: {hata}") from hata
            hata = self._saglik_bekle(oturum, surec, son_zaman)
            if not hata:
                return
            erken_kapandi = surec.poll() is not None
            self._sureci_durdur()
            log = self._log_sonu()
            if erken_kapandi and time.monotonic() < son_zaman:
                if webui_bayragi and _bilinmeyen_webui_bayragi(log):
                    webui_bayragi = False
                    continue
                if katman > 0:
                    katman = 0
                    if bildir:
                        bildir("GPU ile başlatılamadı. Çıkarım motoru CPU ile deneniyor…")
                    continue
            raise RuntimeError(f"{hata}\nGünlük: {self.log_yolu}\n{log}".rstrip())

    def _akisli_cagir(
        self,
        oturum: requests.Session,
        mesajlar: list[dict],
        *,
        tohum: int,
        parca_bildir=None,
    ) -> tuple[str, str, int]:
        """Akışlı /v1/chat/completions çağrısı; döngü algılanınca akışı anında keser."""
        istek = {
            "messages": mesajlar,
            "temperature": float(self.ayarlar.sicaklik),
            "top_p": VARSAYILAN_TOP_P,
            "top_k": VARSAYILAN_TOP_K,
            "repeat_penalty": VARSAYILAN_REPEAT_PENALTY,
            "max_tokens": int(self.ayarlar.en_cok_token),
            "seed": int(tohum),
            "stream": True,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        biriken: list[str] = []
        dongu_sebep = ""
        token_sayisi = 0
        parca_sayaci = 0

        try:
            with oturum.post(
                self.adres + "/v1/chat/completions",
                json=istek,
                stream=True,
                timeout=(10, 300),
            ) as yanit:
                if not yanit.ok:
                    ayrinti = yanit.text.strip()[:600]
                    raise RuntimeError(f"Çıkarım motoru HTTP {yanit.status_code} hatası verdi: {ayrinti}")

                ctype = (yanit.headers.get("Content-Type") or "").lower()
                if "application/json" in ctype:
                    # Akışsız JSON yanıtı döndüren sahte/özel sunucu uyumu
                    veri = yanit.json()
                    metin = veri["choices"][0]["message"]["content"] or ""
                    usage = veri.get("usage") or {}
                    tok = int(usage.get("completion_tokens") or max(1, len(metin) // 4))
                    sebep = dongu_sebebi(metin)
                    if parca_bildir:
                        parca_bildir(metin, tok)
                    return metin, sebep, tok

                for ham_satir in yanit.iter_lines(decode_unicode=True):
                    self._acik_mi()
                    if not ham_satir:
                        continue
                    satir = ham_satir.strip()
                    if not satir.startswith("data:"):
                        continue
                    yuk = satir[5:].strip()
                    if yuk == "[DONE]":
                        break
                    try:
                        olay = json.loads(yuk)
                    except ValueError:
                        continue
                    secenekler = olay.get("choices") or []
                    if not secenekler:
                        usage = olay.get("usage") or {}
                        if usage.get("completion_tokens"):
                            token_sayisi = int(usage["completion_tokens"])
                        continue
                    delta = secenekler[0].get("delta") or {}
                    icerik = delta.get("content") or ""
                    if icerik:
                        biriken.append(icerik)
                        parca_sayaci += 1
                        token_sayisi += 1
                        metin_simdi = "".join(biriken)
                        if parca_bildir:
                            parca_bildir(metin_simdi, token_sayisi)
                        # Her 8 parçada bir (veya uzun metinde) döngü denetimi
                        if parca_sayaci % 8 == 0 or len(metin_simdi) > 1950:
                            sebep = dongu_sebebi(metin_simdi)
                            if sebep:
                                dongu_sebep = sebep
                                break
                        if kapali_mi(metin_simdi):
                            # </svg> tamamlandıysa gereksiz devamı kes
                            break
                    if secenekler[0].get("finish_reason") == "length":
                        metin_simdi = "".join(biriken)
                        if not kapali_mi(metin_simdi) and not dongu_sebep:
                            dongu_sebep = dongu_sebebi(metin_simdi) or "maks"
                        break
        except requests.RequestException as hata:
            log = self._log_sonu()
            raise RuntimeError(f"Çıkarım motoruyla bağlantı kurulamadı: {hata}\n{log}".rstrip()) from hata

        tam_metin = "".join(biriken)
        if not dongu_sebep and not kapali_mi(tam_metin):
            dongu_sebep = dongu_sebebi(tam_metin)
        return tam_metin, dongu_sebep, token_sayisi

    def _isle_ve_uret(
        self,
        mesajlar: list[dict],
        *,
        tohum: int | None = None,
        durum_bildir=None,
        parca_bildir=None,
        render_boyutu: int = 256,
    ) -> UretimSonucu:
        self._iptal.clear()
        secilen_tohum = int(tohum) if tohum is not None else random.randint(1, 2_000_000_000)
        t0 = time.perf_counter()
        with requests.Session() as oturum:
            oturum.trust_env = False
            self._sunucuyu_hazirla(oturum, durum_bildir)
            ham, dongu_sebep, token_sayisi = self._akisli_cagir(
                oturum,
                mesajlar,
                tohum=secilen_tohum,
                parca_bildir=parca_bildir,
            )
        sure_sn = time.perf_counter() - t0

        aday_metin = ham
        onarildi = False
        if not kapali_mi(aday_metin):
            def _guvenli_render_dene(svg_str: str):
                temiz = svg_temizle(svg_str)
                if not temiz.gecerli:
                    raise ValueError(temiz.hata)
                return svg_render(temiz.svg, boyut=128)

            onarilan = onar(aday_metin, render_fn=_guvenli_render_dene)
            if onarilan != aday_metin:
                aday_metin = onarilan
                onarildi = True

        temiz = svg_temizle(aday_metin)
        onizleme = None
        bos = False
        render_hata = ""
        if not temiz.gecerli:
            render_hata = temiz.hata
        else:
            try:
                onizleme = svg_render(temiz.svg, boyut=render_boyutu)
                bos = bos_render_mi(onizleme)
            except Exception as exc:
                render_hata = str(exc)

        return UretimSonucu(
            ham_metin=ham,
            svg=temiz.svg,
            onizleme=onizleme,
            dongu_sebep=dongu_sebep,
            onarildi=onarildi,
            bos_render=bos,
            render_hata=render_hata,
            cikarilan_guvenlik=temiz.cikarilanlar,
            token_sayisi=token_sayisi,
            sure_sn=sure_sn,
            tohum=secilen_tohum,
        )

    def gorselden_uret(
        self,
        gorsel: str | Path | bytes | Image.Image,
        *,
        tohum: int | None = None,
        durum_bildir=None,
        parca_bildir=None,
        istem_metni: str | None = None,
        render_boyutu: int = 256,
    ) -> UretimSonucu:
        mesajlar = gorsel_mesajlari(gorsel, dil=self.ayarlar.dil, istem_metni=istem_metni)
        return self._isle_ve_uret(
            mesajlar,
            tohum=tohum,
            durum_bildir=durum_bildir,
            parca_bildir=parca_bildir,
            render_boyutu=render_boyutu,
        )

    def metinden_uret(
        self,
        aciklama: str,
        *,
        tohum: int | None = None,
        durum_bildir=None,
        parca_bildir=None,
        istem_metni: str | None = None,
        render_boyutu: int = 256,
    ) -> UretimSonucu:
        mesajlar = metin_mesajlari(aciklama, dil=self.ayarlar.dil, istem_metni=istem_metni)
        return self._isle_ve_uret(
            mesajlar,
            tohum=tohum,
            durum_bildir=durum_bildir,
            parca_bildir=parca_bildir,
            render_boyutu=render_boyutu,
        )
