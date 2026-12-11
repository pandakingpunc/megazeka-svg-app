"""İlk açılış kurulumu: llama.cpp (Vulkan/CUDA), mmproj ve GGUF indirme + SHA-256 doğrulama."""

from __future__ import annotations

import hashlib
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

import requests

from .ayarlar import veri_dizini
from .donanim import DonanimBilgisi, donanim_algila

ADIMLAR = (
    ("motor", "Çıkarım motoru (llama.cpp)"),
    ("mmproj", "Görsel kodlayıcı (mmproj)"),
    ("model", "Megazeka-SVG modeli"),
)
AG_ZAMAN_ASIMI = (10, 30)
ARALIK = re.compile(r"bytes (\d+)-(\d+)/(\d+)")

# Bilinen SHA-256 özetleri (Bölüm A GGUF dosyaları ve llama.cpp b13171).
BEKLENEN_SHA256: dict[str, str] = {
    "llama-b13171-bin-win-vulkan-x64.zip": "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd",
    "llama-b13171-bin-win-cuda-12.4-x64.zip": "eeb76673d161f9711eccc069628d922ed2e21447f9204908a8b51c48bf07207b",
    "cudart-llama-bin-win-cuda-12.4-x64.zip": "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6",
    "megazeka-svg-v1.2-q4_k_m.gguf": "54f57f1589a33635ffd0542455076f195a7880e1f2696671c2c0c3548d9dea55",
    "megazeka-svg-v1.2-q5_k_m.gguf": "b8f379bcc3b1d8d6bdad3eb02ce8b1642c7d9b440a10355b8481e6a15a821c50",
    "megazeka-svg-v1.2-q8_0.gguf": "3b4cf328866ef94f963b4d52962e5ffec17afe8ccf0b52d8cc30490d4ee01879",
    "mmproj-megazeka-svg-v1.2-f16.gguf": "1bfe62d38d4bc3a189309e9fa39d6109de19098a85f3d99fa541a91e55fdaa39",
}


class KurulumHatasi(RuntimeError):
    pass


@dataclass(frozen=True)
class Ilerleme:
    adim: str
    durum: str
    mesaj: str
    indirilen: int = 0
    toplam: int | None = None
    hiz: float = 0.0

    def boyut_metni(self) -> str:
        toplam = "?" if self.toplam is None else f"{self.toplam / 1e6:.1f} MB"
        return f"{self.indirilen / 1e6:.1f} MB / {toplam} · {self.hiz / 1e6:.2f} MB/sn"


def dosya_hazir(yol: Path) -> bool:
    return yol.is_file() and yol.stat().st_size > 0


def sha256_hesapla(yol: Path) -> str:
    h = hashlib.sha256()
    with yol.open("rb") as f:
        for blok in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blok)
    return h.hexdigest().lower()


def sha256_dogrula(yol: Path, beklenen: str | None) -> None:
    if not beklenen:
        return
    hedef = beklenen.strip().lower()
    if hedef.startswith("sha256:"):
        hedef = hedef.split(":", 1)[1]
    gercek = sha256_hesapla(yol)
    if gercek != hedef:
        yol.unlink(missing_ok=True)
        raise KurulumHatasi(
            f"SHA-256 doğrulaması başarısız ({yol.name}): beklenen {hedef[:12]}…, bulunan {gercek[:12]}…. Dosya silindi, tekrar deneyin."
        )


def motor_yolu(ayarlar) -> Path | None:
    dizin = ayarlar.motor_dizini
    kurulum = dizin / "bin"
    for konum in (kurulum, dizin):
        aday = konum / "llama-server.exe"
        if dosya_hazir(aday):
            return aday
    if dizin.exists():
        return next(
            (aday for aday in dizin.rglob("llama-server.exe") if dosya_hazir(aday)),
            None,
        )
    return None


def mmproj_hatasi(ayarlar) -> str:
    yol = ayarlar.mmproj_yolu
    if dosya_hazir(yol):
        return ""
    if ayarlar.yerel_mmproj:
        return f"Yerel mmproj dosyası bulunamadı veya boş: {yol}"
    return "Görsel kodlayıcı (mmproj) eksik. Kurulumu çalıştırın."


def gguf_hatasi(ayarlar, donanim: DonanimBilgisi | None = None) -> str:
    yol = ayarlar.gguf_yolu(donanim)
    if dosya_hazir(yol):
        return ""
    if ayarlar.yerel_gguf:
        return f"Yerel GGUF dosyası bulunamadı veya boş: {yol}"
    return f"Megazeka-SVG modeli eksik ({yol.name}). Kurulumu çalıştırın."


def kurulum_durumu(ayarlar, donanim: DonanimBilgisi | None = None):
    m_hata = mmproj_hatasi(ayarlar)
    g_hata = gguf_hatasi(ayarlar, donanim)
    return (
        (motor_yolu(ayarlar) is not None, "İndirme gerekiyor."),
        (not m_hata, m_hata),
        (not g_hata, g_hata),
    )


def _uzunluk(deger: str | None) -> int | None:
    return int(deger) if deger and deger.isascii() and deger.isdecimal() else None


def dosya_boyutu(oturum: requests.Session, url: str) -> int | None:
    with oturum.head(
        url,
        allow_redirects=True,
        headers={"Accept-Encoding": "identity"},
        timeout=AG_ZAMAN_ASIMI,
    ) as yanit:
        if yanit.status_code in {403, 405, 501}:
            return None
        yanit.raise_for_status()
        return _uzunluk(yanit.headers.get("Content-Length"))


def indir(
    url: str,
    hedef: Path,
    oturum: requests.Session,
    toplam: int | None,
    bildir,
    *,
    beklenen_sha256: str = "",
) -> int:
    """Bir dosyayı akışla indirir, tamamlanınca SHA-256 kontrolü yapıp hedefe taşır."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    parca = hedef.with_name(hedef.name + ".part")
    konum = parca.stat().st_size if parca.exists() else 0
    if dosya_hazir(hedef):
        sha256_dogrula(hedef, beklenen_sha256)
        boyut = hedef.stat().st_size
        bildir(boyut, boyut, 0.0)
        return boyut
    if konum and toplam == konum:
        sha256_dogrula(parca, beklenen_sha256)
        parca.replace(hedef)
        bildir(konum, toplam, 0.0)
        return konum
    if toplam is not None and konum > toplam:
        konum = 0

    bildir(konum, toplam, 0.0)
    baslik = {"Accept-Encoding": "identity"}
    if konum:
        baslik["Range"] = f"bytes={konum}-"
    with oturum.get(url, headers=baslik, stream=True, timeout=AG_ZAMAN_ASIMI) as yanit:
        if yanit.status_code == 416 and konum:
            mevcut_boyut = re.fullmatch(r"bytes \*/(\d+)", yanit.headers.get("Content-Range", ""))
            if mevcut_boyut and int(mevcut_boyut[1]) == konum:
                sha256_dogrula(parca, beklenen_sha256)
                parca.replace(hedef)
                bildir(konum, konum, 0.0)
                return konum
            parca.unlink(missing_ok=True)
            return indir(url, hedef, oturum, toplam, bildir, beklenen_sha256=beklenen_sha256)
        yanit.raise_for_status()
        if yanit.status_code == 206:
            aralik = ARALIK.fullmatch(yanit.headers.get("Content-Range", ""))
            if not aralik or int(aralik[1]) != konum or int(aralik[2]) + 1 != int(aralik[3]):
                raise KurulumHatasi(f"Sunucu geçersiz bir indirme aralığı döndürdü: {hedef.name}")
            toplam = int(aralik[3])
        elif yanit.status_code == 200:
            konum = 0
            uzunluk = _uzunluk(yanit.headers.get("Content-Length"))
            toplam = uzunluk if uzunluk is not None else toplam
        else:
            raise KurulumHatasi(f"Beklenmeyen indirme yanıtı ({yanit.status_code}): {hedef.name}")

        baslangic = son_bildirim = time.monotonic()
        ilk_konum = konum
        with parca.open("ab" if konum else "wb") as dosya:
            for blok in yanit.iter_content(chunk_size=256 * 1024):
                if not blok:
                    continue
                dosya.write(blok)
                konum += len(blok)
                simdi = time.monotonic()
                if simdi - son_bildirim >= 0.25:
                    bildir(konum, toplam, (konum - ilk_konum) / max(0.001, simdi - baslangic))
                    son_bildirim = simdi
        if not konum or (toplam is not None and konum != toplam):
            raise KurulumHatasi(f"İndirme tamamlanamadı: {hedef.name}. Tekrar deneyin.")
        sha256_dogrula(parca, beklenen_sha256)
        parca.replace(hedef)
        hiz = (konum - ilk_konum) / max(0.001, time.monotonic() - baslangic)
        bildir(konum, konum, hiz)
        return konum


def _dosyalari_indir(dosyalar, oturum: requests.Session, ilerle, adim: str) -> int:
    boyutlar = [
        hedef.stat().st_size if dosya_hazir(hedef) else dosya_boyutu(oturum, url)
        for url, hedef, _sha in dosyalar
    ]
    biten = 0
    for sira, (url, hedef, beklenen_sha) in enumerate(dosyalar):
        def bildir(boyut, dosya_toplami, hiz):
            kalan = boyutlar[sira + 1:]
            toplam = None
            if dosya_toplami is not None and None not in kalan:
                toplam = biten + dosya_toplami + sum(kalan)
            ilerle(Ilerleme(adim, "calisiyor", hedef.name, biten + boyut, toplam, hiz))

        biten += indir(url, hedef, oturum, boyutlar[sira], bildir, beklenen_sha256=beklenen_sha)
    return biten


def _motor_indir(ayarlar, oturum: requests.Session, ilerle, _donanim=None) -> int:
    etiket = quote(ayarlar.llama_cpp_etiket, safe="")
    varliklar = ayarlar.motor_varliklari
    indirme_listesi = []
    for varlik in varliklar:
        url = f"https://github.com/ggml-org/llama.cpp/releases/download/{etiket}/{quote(varlik)}"
        zip_yolu = ayarlar.motor_dizini / varlik
        indirme_listesi.append((url, zip_yolu, BEKLENEN_SHA256.get(varlik, "")))

    boyut = _dosyalari_indir(indirme_listesi, oturum, ilerle, "motor")
    ilerle(Ilerleme("motor", "calisiyor", "ZIP arşivi açılıyor…", boyut, boyut))
    kurulum = ayarlar.motor_dizini / "bin"
    try:
        with TemporaryDirectory(dir=ayarlar.motor_dizini) as gecici:
            icerik = Path(gecici) / "icerik"
            icerik.mkdir(parents=True, exist_ok=True)
            for _url, zip_yolu, _sha in indirme_listesi:
                with ZipFile(zip_yolu) as arsiv:
                    arsiv.extractall(icerik)
            sunucu = next(
                (yol for yol in icerik.rglob("llama-server.exe") if dosya_hazir(yol)),
                None,
            )
            if sunucu is None:
                raise KurulumHatasi("ZIP arşivinde llama-server.exe yok. Ayarlar'dan varlığı kontrol edin.")
            if kurulum.exists():
                kurulum.replace(Path(gecici) / "eski")
            icerik.replace(kurulum)
    except BadZipFile as hata:
        for _url, zip_yolu, _sha in indirme_listesi:
            zip_yolu.unlink(missing_ok=True)
        raise KurulumHatasi("llama.cpp ZIP arşivi bozuk. Tekrar deneyin.") from hata
    for _url, zip_yolu, _sha in indirme_listesi:
        zip_yolu.unlink(missing_ok=True)
    return boyut


def _mmproj_indir(ayarlar, oturum: requests.Session, ilerle, _donanim=None) -> int:
    if ayarlar.yerel_mmproj:
        raise KurulumHatasi(mmproj_hatasi(ayarlar))
    from huggingface_hub import hf_hub_url

    ad = ayarlar.mmproj_dosya
    url = hf_hub_url(ayarlar.model_repo, ad)
    return _dosyalari_indir(
        [(url, ayarlar.mmproj_yolu, BEKLENEN_SHA256.get(ad, ""))],
        oturum,
        ilerle,
        "mmproj",
    )


def _model_indir(ayarlar, oturum: requests.Session, ilerle, donanim=None) -> int:
    if ayarlar.yerel_gguf:
        raise KurulumHatasi(gguf_hatasi(ayarlar, donanim))
    from huggingface_hub import hf_hub_url

    ad = ayarlar.model_dosya_adi(donanim)
    url = hf_hub_url(ayarlar.model_repo, ad)
    return _dosyalari_indir(
        [(url, ayarlar.gguf_yolu(donanim), BEKLENEN_SHA256.get(ad, ""))],
        oturum,
        ilerle,
        "model",
    )


@contextmanager
def _kurulum_kilidi():
    veri_dizini().mkdir(parents=True, exist_ok=True)
    with (veri_dizini() / "kurulum.lock").open("a+b") as dosya:
        try:
            if os.name == "nt":
                import msvcrt

                dosya.seek(0)
                msvcrt.locking(dosya.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(dosya.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as hata:
            raise KurulumHatasi("Başka bir kurulum çalışıyor. Bitince tekrar deneyin.") from hata
        yield


def kur(ayarlar, ilerle, donanim: DonanimBilgisi | None = None) -> None:
    ayarlar.dogrula()
    bilgi = donanim if donanim is not None else donanim_algila()
    with _kurulum_kilidi(), requests.Session() as oturum:
        isler = (_motor_indir, _mmproj_indir, _model_indir)
        for (adim, etiket), (hazir, _), islem in zip(
            ADIMLAR, kurulum_durumu(ayarlar, bilgi), isler
        ):
            if hazir:
                yerel = (adim == "model" and ayarlar.yerel_gguf) or (adim == "mmproj" and ayarlar.yerel_mmproj)
                mesaj = "Yerel dosya kullanılıyor." if yerel else "Hazır."
                ilerle(Ilerleme(adim, "hazir", mesaj))
                continue
            ilerle(Ilerleme(adim, "calisiyor", "Kurulum hazırlanıyor…"))
            try:
                boyut = islem(ayarlar, oturum, ilerle, bilgi)
            except requests.RequestException as hata:
                kod = hata.response.status_code if hata.response is not None else None
                if kod in {401, 403, 404}:
                    mesaj = f"{etiket} dosyası alınamadı (HTTP {kod}). Ayarları kontrol edip tekrar deneyin."
                else:
                    mesaj = f"{etiket} indirilemedi. İnternet bağlantısını kontrol edip tekrar deneyin."
                ilerle(Ilerleme(adim, "hata", mesaj))
                raise KurulumHatasi(mesaj) from hata
            except (KurulumHatasi, OSError, ValueError) as hata:
                ilerle(Ilerleme(adim, "hata", str(hata)))
                raise
            ilerle(Ilerleme(adim, "hazir", "Kurulum tamamlandı.", boyut, boyut))
