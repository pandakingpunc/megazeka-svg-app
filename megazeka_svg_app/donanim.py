"""Ekran kartı belleği (VRAM) / RAM algılama ve otomatik kuantizasyon seçimi.

İlk açılışta ekran kartı belleğini algılar:
  1. NVIDIA GPU: nvidia-smi
  2. Diğer GPU'lar (AMD / Intel / yedek NVIDIA): Windows DXGI (dxgi.dll)
  3. GPU bulunamazsa: sistem RAM'i

Model + mmproj + bağlam (~1 GB) payını bırakarak sığan en yüksek kaliteyi seçer;
ekran kartına tam sığmıyorsa Q4_K_M + kısmi GPU katmanı ya da CPU önerir.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
from dataclasses import dataclass

# Gerçek dosya boyutları (GB); Bölüm A dönüşümünden sonra güncellenir.
KUANTIZASYON_DOSYALARI: dict[str, str] = {
    "Q4_K_M": "megazeka-svg-v1.2-q4_k_m.gguf",
    "Q5_K_M": "megazeka-svg-v1.2-q5_k_m.gguf",
    "Q8_0": "megazeka-svg-v1.2-q8_0.gguf",
}
MMPROJ_DOSYA = "mmproj-megazeka-svg-v1.2-f16.gguf"

# Gerçek dosya boyutları (GiB, Bölüm A GGUF çıktılarından).
KUANTIZASYON_BOYUT_GB: dict[str, float] = {
    "Q4_K_M": 4.965,
    "Q5_K_M": 5.359,
    "Q8_0": 7.454,
}
MMPROJ_BOYUT_GB: float = 0.922
BAGLAM_VE_PAY_GB: float = 1.0
TOPLAM_KATMAN: int = 42  # Gemma 4 E4B dil modeli katman sayısı


@dataclass(frozen=True)
class DonanimBilgisi:
    gpu_adi: str = ""
    vram_gb: float | None = None
    ram_gb: float | None = None
    kaynak: str = "yok"  # nvidia-smi | dxgi | ram | yok


@dataclass(frozen=True)
class ModelSecimi:
    kuantizasyon: str  # Q8_0 | Q5_K_M | Q4_K_M
    gpu_katman: int  # 99 = tümü GPU, 1..41 = kısmi GPU, 0 = CPU
    kismi_gpu: bool
    neden_tr: str
    neden_en: str


def _sistem_ram_gb() -> float | None:
    if os.name == "nt":
        try:
            durum = (ctypes.c_uint64 * 8)()
            ctypes.cast(durum, ctypes.POINTER(ctypes.c_uint32))[0] = ctypes.sizeof(durum)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(durum)):
                return round(durum[1] / (1024 ** 3), 2)
        except Exception:
            return None
    else:
        try:
            bayt = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
            return round(bayt / (1024 ** 3), 2)
        except Exception:
            return None
    return None


def _nvidia_smi_algila() -> tuple[str, float] | None:
    try:
        cikti = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).decode("utf-8", errors="replace")
    except Exception:
        return None
    en_iyi: tuple[str, float] | None = None
    for satir in cikti.splitlines():
        parcalar = [p.strip() for p in satir.split(",")]
        if len(parcalar) < 2:
            continue
        try:
            mb = float(parcalar[1])
        except ValueError:
            continue
        gb = round(mb / 1024.0, 2)
        if en_iyi is None or gb > en_iyi[1]:
            en_iyi = (parcalar[0], gb)
    return en_iyi


def _dxgi_algila() -> tuple[str, float] | None:
    """Windows DXGI ile tüm donanım ekran kartlarının (NVIDIA/AMD/Intel) VRAM'ini okur."""
    if os.name != "nt":
        return None
    try:
        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_uint32),
                ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        class LUID(ctypes.Structure):
            _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]

        class DXGI_ADAPTER_DESC1(ctypes.Structure):
            _fields_ = [
                ("Description", ctypes.c_wchar * 128),
                ("VendorId", ctypes.c_uint32),
                ("DeviceId", ctypes.c_uint32),
                ("SubSysId", ctypes.c_uint32),
                ("Revision", ctypes.c_uint32),
                ("DedicatedVideoMemory", ctypes.c_size_t),
                ("DedicatedSystemMemory", ctypes.c_size_t),
                ("SharedSystemMemory", ctypes.c_size_t),
                ("AdapterLuid", LUID),
                ("Flags", ctypes.c_uint32),
            ]

        # IID_IDXGIFactory1 = {770aae78-f26f-4dba-a829-253c83d1b387}
        iid = GUID(
            0x770AAE78,
            0xF26F,
            0x4DBA,
            (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87),
        )
        dxgi = ctypes.windll.dxgi
        factory = ctypes.c_void_p()
        hr = dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory))
        if hr != 0 or not factory.value:
            return None

        # COM vtable yardımcısı
        def _vtable(ptr):
            return ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

        f_vt = _vtable(factory)
        # IDXGIFactory1: IUnknown(0..2), IDXGIObject(3..6), IDXGIFactory(7..11), EnumAdapters1=12
        enum_adapters1 = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)
        )(f_vt[12])
        release_f = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(f_vt[2])

        en_iyi: tuple[str, float] | None = None
        try:
            idx = 0
            while idx < 16:
                adapter = ctypes.c_void_p()
                hr_a = enum_adapters1(factory, idx, ctypes.byref(adapter))
                if hr_a != 0 or not adapter.value:
                    break
                a_vt = _vtable(adapter)
                # IDXGIAdapter1: IUnknown(0..2), IDXGIObject(3..6), IDXGIAdapter(7..9), GetDesc1=10
                get_desc1 = ctypes.WINFUNCTYPE(
                    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(DXGI_ADAPTER_DESC1)
                )(a_vt[10])
                release_a = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(a_vt[2])
                try:
                    desc = DXGI_ADAPTER_DESC1()
                    if get_desc1(adapter, ctypes.byref(desc)) == 0:
                        # DXGI_ADAPTER_FLAG_SOFTWARE = 2 (Microsoft Basic Render Driver vb.)
                        if not (desc.Flags & 2) and desc.DedicatedVideoMemory > 0:
                            gb = round(desc.DedicatedVideoMemory / (1024 ** 3), 2)
                            ad = desc.Description.strip()
                            if en_iyi is None or gb > en_iyi[1]:
                                en_iyi = (ad, gb)
                finally:
                    release_a(adapter)
                idx += 1
        finally:
            release_f(factory)
        return en_iyi
    except Exception:
        return None


def donanim_algila() -> DonanimBilgisi:
    """Sistemdeki en yüksek VRAM'li ekran kartını ve toplam RAM'i algılar."""
    ram = _sistem_ram_gb()
    nv = _nvidia_smi_algila()
    if nv is not None:
        return DonanimBilgisi(gpu_adi=nv[0], vram_gb=nv[1], ram_gb=ram, kaynak="nvidia-smi")
    dx = _dxgi_algila()
    if dx is not None:
        return DonanimBilgisi(gpu_adi=dx[0], vram_gb=dx[1], ram_gb=ram, kaynak="dxgi")
    return DonanimBilgisi(gpu_adi="", vram_gb=None, ram_gb=ram, kaynak="ram" if ram else "yok")


def _gb_etiket(gb: float) -> str:
    yuvarlak = round(gb)
    if abs(gb - yuvarlak) <= 0.25:
        return f"{int(yuvarlak)} GB"
    return f"{gb:.1f} GB"


def kuantizasyon_sec(
    vram_gb: float | None,
    ram_gb: float | None = None,
    gpu_adi: str = "",
    *,
    boyutlar_gb: dict[str, float] | None = None,
    mmproj_gb: float = MMPROJ_BOYUT_GB,
    pay_gb: float = BAGLAM_VE_PAY_GB,
) -> ModelSecimi:
    """VRAM (yoksa RAM) bilgisine göre sığan en yüksek kaliteli kuantizasyon ve GPU katmanını seçer.

    Kural:
      gerekli(q) = boyut(q) + mmproj_gb + pay_gb
      En yüksek kaliteden başlayarak (Q8_0 -> Q5_K_M -> Q4_K_M) VRAM >= gerekli(q) olan ilkini seçer.
      Hiçbiri VRAM'e tam sığmıyorsa Q4_K_M + kısmi GPU katmanı (VRAM >= 3 GB) veya CPU (VRAM < 3 GB).
      GPU yoksa RAM'e bakar: Q4_K_M + CPU (gpu_katman=0).
    """
    boyutlar = boyutlar_gb or KUANTIZASYON_BOYUT_GB

    if vram_gb is None or vram_gb <= 0:
        if ram_gb is not None and ram_gb > 0:
            ram_et = _gb_etiket(ram_gb)
            return ModelSecimi(
                kuantizasyon="Q4_K_M",
                gpu_katman=0,
                kismi_gpu=False,
                neden_tr=f"Ekran kartı bulunamadı ({ram_et} RAM) → Q4_K_M (CPU)",
                neden_en=f"No GPU detected ({ram_et} RAM) → Q4_K_M (CPU)",
            )
        return ModelSecimi(
            kuantizasyon="Q4_K_M",
            gpu_katman=0,
            kismi_gpu=False,
            neden_tr="Ekran kartı bulunamadı → Q4_K_M (CPU)",
            neden_en="No GPU detected → Q4_K_M (CPU)",
        )

    vram_et = _gb_etiket(vram_gb)
    gpu_ek = f" ({gpu_adi})" if gpu_adi else ""

    for q in ("Q8_0", "Q5_K_M", "Q4_K_M"):
        gerekli = boyutlar[q] + mmproj_gb + pay_gb
        if vram_gb >= gerekli:
            return ModelSecimi(
                kuantizasyon=q,
                gpu_katman=99,
                kismi_gpu=False,
                neden_tr=f"{vram_et} ekran kartı{gpu_ek} bulundu → {q}",
                neden_en=f"{vram_et} GPU{gpu_ek} detected → {q}",
            )

    # Q4_K_M bile tam sığmıyor: kısmi GPU katmanı ya da CPU
    kullanilabilir = vram_gb - mmproj_gb - pay_gb
    if kullanilabilir >= 1.0:
        oran = min(0.85, kullanilabilir / max(1.0, boyutlar["Q4_K_M"]))
        katman = max(8, min(TOPLAM_KATMAN - 2, int(round(TOPLAM_KATMAN * oran))))
        return ModelSecimi(
            kuantizasyon="Q4_K_M",
            gpu_katman=katman,
            kismi_gpu=True,
            neden_tr=f"{vram_et} ekran kartı{gpu_ek} bulundu → Q4_K_M (kısmi GPU: {katman} katman)",
            neden_en=f"{vram_et} GPU{gpu_ek} detected → Q4_K_M (partial GPU: {katman} layers)",
        )

    return ModelSecimi(
        kuantizasyon="Q4_K_M",
        gpu_katman=0,
        kismi_gpu=False,
        neden_tr=f"{vram_et} ekran kartı{gpu_ek} yetersiz → Q4_K_M (CPU)",
        neden_en=f"{vram_et} GPU{gpu_ek} too small → Q4_K_M (CPU)",
    )
