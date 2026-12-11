"""VRAM/RAM tabanlı otomatik kuantizasyon seçimi birim testleri."""

import pytest

from megazeka_svg_app.donanim import kuantizasyon_sec


@pytest.mark.parametrize(
    "vram_gb,ram_gb,beklenen_q,beklenen_tam_gpu,beklenen_cpu",
    [
        (24.0, 32.0, "Q8_0", True, False),
        (12.0, 32.0, "Q8_0", True, False),
        (8.0, 16.0, "Q5_K_M", True, False),
        (6.0, 16.0, "Q4_K_M", False, False),  # kısmi GPU
        (4.0, 16.0, "Q4_K_M", False, False),  # kısmi GPU
        (None, 16.0, "Q4_K_M", False, True),  # GPU yok -> CPU
        (None, None, "Q4_K_M", False, True),  # GPU ve RAM yok -> CPU
    ],
)
def test_kuantizasyon_secimi(vram_gb, ram_gb, beklenen_q, beklenen_tam_gpu, beklenen_cpu):
    secim = kuantizasyon_sec(vram_gb, ram_gb, gpu_adi="Test GPU" if vram_gb else "")
    assert secim.kuantizasyon == beklenen_q
    if beklenen_tam_gpu:
        assert secim.gpu_katman == 99
        assert not secim.kismi_gpu
    elif beklenen_cpu:
        assert secim.gpu_katman == 0
        assert not secim.kismi_gpu
    else:
        assert 0 < secim.gpu_katman < 42
        assert secim.kismi_gpu
    assert beklenen_q in secim.neden_tr
    assert beklenen_q in secim.neden_en


def test_sekiz_gb_mesaj_bicimi():
    secim = kuantizasyon_sec(8.0, 16.0)
    assert secim.kuantizasyon == "Q5_K_M"
    assert "8 GB" in secim.neden_tr
    assert "Q5_K_M" in secim.neden_tr
    # Gerçek Windows DXGI raporlaması (8 GB kartta ~7,77 GB) yine Q5_K_M seçmeli
    secim_dxgi = kuantizasyon_sec(7.77, 16.0, gpu_adi="AMD Radeon RX 7600")
    assert secim_dxgi.kuantizasyon == "Q5_K_M"
    assert secim_dxgi.gpu_katman == 99
