"""Uygulama ayarları: kullanıcı klasöründe JSON saklama, doğrulama ve sürüm göçü."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

from .donanim import (
    KUANTIZASYON_DOSYALARI,
    MMPROJ_DOSYA,
    DonanimBilgisi,
    ModelSecimi,
    donanim_algila,
    kuantizasyon_sec,
)

AYAR_SURUMU = 1
VARSAYILAN_REPO = "pandakingpunc/megazeka-svg-GGUF"
VARSAYILAN_LLAMA_ETIKET = "b13171"
ARKAPLAN_VARLIKLARI: dict[str, tuple[str, ...]] = {
    "vulkan": (f"llama-{VARSAYILAN_LLAMA_ETIKET}-bin-win-vulkan-x64.zip",),
    "cuda": (
        f"llama-{VARSAYILAN_LLAMA_ETIKET}-bin-win-cuda-12.4-x64.zip",
        "cudart-llama-bin-win-cuda-12.4-x64.zip",
    ),
}


def veri_dizini() -> Path:
    ozel = os.environ.get("MEGAZEKA_SVG_EV")
    if ozel:
        return Path(ozel).expanduser().resolve()
    yerel = os.environ.get("LOCALAPPDATA")
    return Path(yerel or Path.home() / ".local" / "share") / "MegazekaSVG"


def guvenli_ad(ad: str, alan: str, uzanti: str = "") -> None:
    if (
        not ad
        or ad in {".", ".."}
        or ad[-1] in {".", " "}
        or any(harf in '<>:"/\\|?*' or ord(harf) < 32 for harf in ad)
        or not ad.lower().endswith(uzanti)
        or PureWindowsPath(ad).is_reserved()
    ):
        raise ValueError(f"{alan} geçersiz: {ad!r}")


@dataclass
class Ayarlar:
    ayar_surumu: int = AYAR_SURUMU
    kuantizasyon: str = "otomatik"  # otomatik | Q4_K_M | Q5_K_M | Q8_0
    gpu_katman: int = -1  # -1 = otomatik, 0 = CPU, 1..9999 = elle
    motor_arkaplan: str = "vulkan"  # vulkan | cuda
    sicaklik: float = 0.7
    en_cok_token: int = 2048
    beta_acik: bool = False
    dil: str = "tr"  # tr | en
    model_repo: str = VARSAYILAN_REPO
    mmproj_dosya: str = MMPROJ_DOSYA
    yerel_gguf: str = ""
    yerel_mmproj: str = ""
    llama_cpp_etiket: str = VARSAYILAN_LLAMA_ETIKET
    llama_cpp_varlik: str = f"llama-{VARSAYILAN_LLAMA_ETIKET}-bin-win-vulkan-x64.zip"

    def etkin_secim(self, donanim: DonanimBilgisi | None = None) -> ModelSecimi:
        bilgi = donanim if donanim is not None else donanim_algila()
        oto = kuantizasyon_sec(bilgi.vram_gb, bilgi.ram_gb, bilgi.gpu_adi)
        kuant = oto.kuantizasyon if self.kuantizasyon == "otomatik" else self.kuantizasyon
        katman = oto.gpu_katman if self.gpu_katman < 0 else self.gpu_katman
        if self.kuantizasyon == "otomatik":
            return ModelSecimi(
                kuantizasyon=kuant,
                gpu_katman=katman,
                kismi_gpu=oto.kismi_gpu if self.gpu_katman < 0 else (0 < katman < 42),
                neden_tr=oto.neden_tr,
                neden_en=oto.neden_en,
            )
        return ModelSecimi(
            kuantizasyon=kuant,
            gpu_katman=katman,
            kismi_gpu=0 < katman < 42,
            neden_tr=f"Elle seçildi → {kuant}",
            neden_en=f"Manually selected → {kuant}",
        )

    def model_dosya_adi(self, donanim: DonanimBilgisi | None = None) -> str:
        secim = self.etkin_secim(donanim)
        return KUANTIZASYON_DOSYALARI[secim.kuantizasyon]

    @property
    def motor_varliklari(self) -> tuple[str, ...]:
        if self.motor_arkaplan == "cuda":
            return (
                f"llama-{self.llama_cpp_etiket}-bin-win-cuda-12.4-x64.zip",
                "cudart-llama-bin-win-cuda-12.4-x64.zip",
            )
        return (self.llama_cpp_varlik or f"llama-{self.llama_cpp_etiket}-bin-win-vulkan-x64.zip",)

    @property
    def motor_dizini(self) -> Path:
        return veri_dizini() / "motor" / f"llama-{self.llama_cpp_etiket}-{self.motor_arkaplan}"

    def gguf_yolu(self, donanim: DonanimBilgisi | None = None) -> Path:
        if self.yerel_gguf:
            return Path(self.yerel_gguf).expanduser().resolve()
        repo = self.model_repo.split("/")
        return veri_dizini().joinpath("modeller", "svg", *repo, self.model_dosya_adi(donanim))

    @property
    def mmproj_yolu(self) -> Path:
        if self.yerel_mmproj:
            return Path(self.yerel_mmproj).expanduser().resolve()
        repo = self.model_repo.split("/")
        return veri_dizini().joinpath("modeller", "svg", *repo, self.mmproj_dosya)

    def dogrula(self) -> None:
        if self.kuantizasyon not in {"otomatik", "Q4_K_M", "Q5_K_M", "Q8_0"}:
            raise ValueError(f"Geçersiz kuantizasyon: {self.kuantizasyon!r}")
        if not isinstance(self.gpu_katman, int) or not (-1 <= self.gpu_katman <= 9999):
            raise ValueError("GPU katman sayısı -1 (otomatik) ile 9999 arasında olmalı.")
        if self.motor_arkaplan not in {"vulkan", "cuda"}:
            raise ValueError("Motor arka planı 'vulkan' veya 'cuda' olmalı.")
        if not (0.0 <= float(self.sicaklik) <= 2.0):
            raise ValueError("Sıcaklık 0,0 ile 2,0 arasında olmalı.")
        if not isinstance(self.en_cok_token, int) or not (128 <= self.en_cok_token <= 8192):
            raise ValueError("En çok token 128 ile 8192 arasında olmalı.")
        if self.dil not in {"tr", "en"}:
            raise ValueError("Dil 'tr' veya 'en' olmalı.")
        guvenli_ad(self.llama_cpp_etiket, "llama.cpp etiketi")
        guvenli_ad(self.llama_cpp_varlik, "llama.cpp ZIP dosya adı", ".zip")
        if self.yerel_gguf:
            if Path(self.yerel_gguf).suffix.lower() != ".gguf":
                raise ValueError("Yerel model için bir .gguf dosyası seçin.")
        else:
            repo = self.model_repo.split("/")
            if len(repo) not in {1, 2}:
                raise ValueError("Hugging Face repo adını kullanıcı/repo biçiminde yazın.")
            for parca in repo:
                guvenli_ad(parca, "Hugging Face repo adı")
        if self.yerel_mmproj:
            if Path(self.yerel_mmproj).suffix.lower() != ".gguf":
                raise ValueError("Yerel mmproj için bir .gguf dosyası seçin.")
        else:
            guvenli_ad(self.mmproj_dosya, "mmproj dosya adı", ".gguf")

    @classmethod
    def goc_uygula(cls, veri: dict) -> dict:
        """Eski ayar şemalarını güncel şemaya taşır."""
        guncel = dict(veri)
        # Eski/taslak alan adları varsa taşı
        if "model_dosya" in guncel and "kuantizasyon" not in guncel:
            ad = str(guncel.get("model_dosya") or "").lower()
            if "q8_0" in ad:
                guncel["kuantizasyon"] = "Q8_0"
            elif "q5_k_m" in ad:
                guncel["kuantizasyon"] = "Q5_K_M"
            elif "q4_k_m" in ad:
                guncel["kuantizasyon"] = "Q4_K_M"
            else:
                guncel["kuantizasyon"] = "otomatik"
        if "beta" in guncel and "beta_acik" not in guncel:
            guncel["beta_acik"] = bool(guncel["beta"])
        if "temperature" in guncel and "sicaklik" not in guncel:
            guncel["sicaklik"] = guncel["temperature"]
        if "max_tokens" in guncel and "en_cok_token" not in guncel:
            guncel["en_cok_token"] = guncel["max_tokens"]
        if "language" in guncel and "dil" not in guncel:
            guncel["dil"] = str(guncel["language"]).lower()[:2]
        # Eski yer tutucu repo adı varsa yayındaki repoya geçir
        if guncel.get("model_repo") in {"KULLANICI/megazeka-svg-GGUF", "KULLANICI/Megazeka-SVG-GGUF"}:
            guncel["model_repo"] = VARSAYILAN_REPO
        # Eski llama.cpp etiketi (ör. b12844) varsa güncel etikete geçir
        if guncel.get("ayar_surumu", 0) < AYAR_SURUMU:
            if guncel.get("llama_cpp_etiket") == "b12844":
                guncel["llama_cpp_etiket"] = VARSAYILAN_LLAMA_ETIKET
                guncel["llama_cpp_varlik"] = f"llama-{VARSAYILAN_LLAMA_ETIKET}-bin-win-vulkan-x64.zip"
        guncel["ayar_surumu"] = AYAR_SURUMU
        return guncel

    @classmethod
    def oku(cls) -> "Ayarlar":
        yol = veri_dizini() / "ayarlar.json"
        varsayilan = cls()
        try:
            ham = json.loads(yol.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return varsayilan
        except (OSError, ValueError) as hata:
            raise ValueError(f"Ayarlar okunamadı ({yol}): {hata}") from hata
        if not isinstance(ham, dict):
            raise ValueError(f"Ayarlar bir JSON nesnesi olmalı ({yol}).")
        veri = cls.goc_uygula(ham)
        for alan in fields(cls):
            deger = veri.get(alan.name, getattr(varsayilan, alan.name))
            if alan.name in {"ayar_surumu", "gpu_katman", "en_cok_token"}:
                if type(deger) is int:
                    setattr(varsayilan, alan.name, deger)
            elif alan.name == "sicaklik":
                if isinstance(deger, (int, float)) and not isinstance(deger, bool):
                    varsayilan.sicaklik = float(deger)
            elif alan.name == "beta_acik":
                if isinstance(deger, bool):
                    varsayilan.beta_acik = deger
            elif isinstance(deger, str):
                setattr(varsayilan, alan.name, deger)
        return varsayilan

    def kaydet(self) -> None:
        yol = veri_dizini() / "ayarlar.json"
        yol.parent.mkdir(parents=True, exist_ok=True)
        gecici = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=yol.parent, delete=False) as dosya:
                gecici = Path(dosya.name)
                json.dump(asdict(self), dosya, ensure_ascii=False, indent=2)
                dosya.write("\n")
            gecici.replace(yol)
        finally:
            if gecici is not None:
                gecici.unlink(missing_ok=True)
