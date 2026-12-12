"""PySide6 masaüstü arayüzü: Görselden SVG (ana) + Yazıdan SVG (Beta) + ilk açılış kurulumu."""

from __future__ import annotations

import io
import sys
from dataclasses import replace
from pathlib import Path
from threading import Event

from PIL import Image
from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .ayarlar import Ayarlar
from .donanim import DonanimBilgisi, donanim_algila, kuantizasyon_sec
from .indirici import ADIMLAR, Ilerleme, kur, kurulum_durumu
from .istem import gorsel_onisle
from .metinler import metin as _tr
from .uretici import Uretici, UretimSonucu

GORSEL_UZANTILARI = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _dugme(yazi: str, fn) -> QPushButton:
    d = QPushButton(yazi)
    d.clicked.connect(fn)
    return d


def _etiket(yazi: str = "") -> QLabel:
    e = QLabel(yazi)
    e.setWordWrap(True)
    e.setTextFormat(Qt.TextFormat.PlainText)
    return e


def pil_to_pixmap(img: Image.Image, hedef: int = 256) -> QPixmap:
    buf = io.BytesIO()
    img.convert("RGBA").save(buf, format="PNG")
    qimg = QImage.fromData(buf.getvalue(), "PNG")
    pm = QPixmap.fromImage(qimg)
    return pm.scaled(hedef, hedef, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


class GorselBirakAlani(QLabel):
    """PNG/JPG/WebP sürükle-bırak alanı."""

    dosya_birakildi = Signal(str)
    tiklandi = Signal()

    def __init__(self, metin_str: str):
        super().__init__(metin_str)
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumHeight(88)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QLabel { border: 2px dashed #7a869a; border-radius: 8px; padding: 12px; color: #3a4250; background: #f7f8fa; }"
        )

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            for u in mime.urls():
                if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in GORSEL_UZANTILARI:
                    event.acceptProposedAction()
                    return
        if mime.hasImage():
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            for u in mime.urls():
                if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in GORSEL_UZANTILARI:
                    self.dosya_birakildi.emit(u.toLocalFile())
                    event.acceptProposedAction()
                    return
        event.ignore()

    def mouseDoubleClickEvent(self, event):
        self.tiklandi.emit()
        super().mouseDoubleClickEvent(event)


class AyarPenceresi(QDialog):
    def __init__(self, ayarlar: Ayarlar, donanim: DonanimBilgisi, parent):
        super().__init__(parent)
        self.ayarlar = ayarlar
        self.donanim = donanim
        d = ayarlar.dil
        self.setWindowTitle(_tr(d, "ayar_baslik"))
        self.resize(640, 480)

        duzen = QVBoxLayout(self)
        form = QFormLayout()
        duzen.addLayout(form)

        oto = kuantizasyon_sec(donanim.vram_gb, donanim.ram_gb, donanim.gpu_adi)
        oto_neden = oto.neden_en if d == "en" else oto.neden_tr
        donanim_etiket = _etiket(oto_neden)
        donanim_etiket.setStyleSheet("color: #1f5f99; font-weight: 600; padding-bottom: 4px;")
        duzen.insertWidget(0, donanim_etiket)

        self.kuant = QComboBox()
        self.kuant.addItem(_tr(d, "ayar_oto", secim=oto.kuantizasyon), "otomatik")
        self.kuant.addItem("Q8_0 (en yüksek kalite)", "Q8_0")
        self.kuant.addItem("Q5_K_M (dengeli)", "Q5_K_M")
        self.kuant.addItem("Q4_K_M (en düşük bellek)", "Q4_K_M")
        self.kuant.setCurrentIndex(max(0, self.kuant.findData(ayarlar.kuantizasyon)))
        form.addRow(_tr(d, "ayar_kuant"), self.kuant)

        self.katman = QSpinBox()
        self.katman.setRange(-1, 9999)
        self.katman.setValue(ayarlar.gpu_katman)
        self.katman.setSpecialValueText(_tr(d, "ayar_gpu_oto"))
        form.addRow(_tr(d, "ayar_gpu_katman"), self.katman)

        self.arkaplan = QComboBox()
        self.arkaplan.addItem("Vulkan (NVIDIA / AMD / Intel)", "vulkan")
        self.arkaplan.addItem("CUDA 12.4 (NVIDIA)", "cuda")
        self.arkaplan.setCurrentIndex(max(0, self.arkaplan.findData(ayarlar.motor_arkaplan)))
        form.addRow(_tr(d, "ayar_arkaplan"), self.arkaplan)

        self.sicaklik = QDoubleSpinBox()
        self.sicaklik.setRange(0.0, 2.0)
        self.sicaklik.setSingleStep(0.05)
        self.sicaklik.setDecimals(2)
        self.sicaklik.setValue(ayarlar.sicaklik)
        form.addRow(_tr(d, "ayar_sicaklik"), self.sicaklik)

        self.maks_token = QSpinBox()
        self.maks_token.setRange(128, 8192)
        self.maks_token.setSingleStep(128)
        self.maks_token.setValue(ayarlar.en_cok_token)
        form.addRow(_tr(d, "ayar_maks_token"), self.maks_token)

        self.beta = QCheckBox(_tr(d, "ayar_beta"))
        self.beta.setChecked(ayarlar.beta_acik)
        form.addRow("", self.beta)

        self.dil = QComboBox()
        self.dil.addItem("Türkçe", "tr")
        self.dil.addItem("English", "en")
        self.dil.setCurrentIndex(max(0, self.dil.findData(ayarlar.dil)))
        form.addRow(_tr(d, "ayar_dil"), self.dil)

        self.repo = QLineEdit(ayarlar.model_repo)
        form.addRow(_tr(d, "ayar_repo"), self.repo)

        self.etiket = QLineEdit(ayarlar.llama_cpp_etiket)
        form.addRow(_tr(d, "ayar_llama_etiket"), self.etiket)

        self.gguf = QLineEdit(ayarlar.yerel_gguf)
        gguf_satiri = QHBoxLayout()
        gguf_satiri.addWidget(self.gguf, 1)
        gguf_satiri.addWidget(_dugme(_tr(d, "ayar_gozat"), self._gguf_sec))
        form.addRow(_tr(d, "ayar_yerel_gguf"), gguf_satiri)

        self.mmproj = QLineEdit(ayarlar.yerel_mmproj)
        mmproj_satiri = QHBoxLayout()
        mmproj_satiri.addWidget(self.mmproj, 1)
        mmproj_satiri.addWidget(_dugme(_tr(d, "ayar_gozat"), self._mmproj_sec))
        form.addRow(_tr(d, "ayar_yerel_mmproj"), mmproj_satiri)

        islemler = QDialogButtonBox()
        islemler.addButton(_tr(d, "ayar_kaydet"), QDialogButtonBox.ButtonRole.AcceptRole)
        islemler.addButton(_tr(d, "ayar_iptal"), QDialogButtonBox.ButtonRole.RejectRole)
        islemler.accepted.connect(self.accept)
        islemler.rejected.connect(self.reject)
        duzen.addWidget(islemler)

    def _gguf_sec(self):
        yol, _ = QFileDialog.getOpenFileName(
            self, "GGUF", self.gguf.text(), "GGUF (*.gguf)"
        )
        if yol:
            self.gguf.setText(yol)

    def _mmproj_sec(self):
        yol, _ = QFileDialog.getOpenFileName(
            self, "mmproj GGUF", self.mmproj.text(), "GGUF (*.gguf)"
        )
        if yol:
            self.mmproj.setText(yol)

    def accept(self):
        etiket = self.etiket.text().strip()
        yeni = replace(
            self.ayarlar,
            kuantizasyon=self.kuant.currentData(),
            gpu_katman=self.katman.value(),
            motor_arkaplan=self.arkaplan.currentData(),
            sicaklik=float(self.sicaklik.value()),
            en_cok_token=int(self.maks_token.value()),
            beta_acik=self.beta.isChecked(),
            dil=self.dil.currentData(),
            model_repo=self.repo.text().strip(),
            llama_cpp_etiket=etiket,
            llama_cpp_varlik=f"llama-{etiket}-bin-win-vulkan-x64.zip",
            yerel_gguf=self.gguf.text().strip(),
            yerel_mmproj=self.mmproj.text().strip(),
        )
        try:
            yeni.dogrula()
            yeni.kaydet()
        except (ValueError, OSError) as hata:
            QMessageBox.warning(self, _tr(self.ayarlar.dil, "ayar_hata_baslik"), str(hata))
            return
        self.ayarlar = yeni
        super().accept()


class ArkaPlanIsi(QThread):
    kurulum = Signal(object)
    durum = Signal(str)
    parca = Signal(str, int)
    sonuc = Signal(object)
    hata = Signal(str)

    def __init__(self, islem, parent):
        super().__init__(parent)
        self.islem = islem
        self.durdurma = Event()

    def bildir(self, sinyal, *degerler):
        if self.durdurma.is_set():
            raise InterruptedError("İşlem durduruldu.")
        sinyal.emit(*degerler)

    def run(self):
        try:
            if not self.durdurma.is_set():
                self.islem(self)
        except InterruptedError:
            pass
        except Exception as hata:
            if not self.durdurma.is_set():
                self.hata.emit(str(hata))


class AnaPencere(QMainWindow):
    def __init__(self, *, donanim: DonanimBilgisi | None = None, sunucu_adresi: str | None = None):
        super().__init__()
        self.donanim = donanim if donanim is not None else donanim_algila()
        self.sunucu_adresi = sunucu_adresi
        self.is_parcacigi: ArkaPlanIsi | None = None
        self.kapatiliyor = False
        self.uretici: Uretici | None = None
        self.ayar_hatasi = ""
        self.secili_gorsel: Image.Image | None = None
        self.secili_gorsel_yolu: str = ""
        self.son_gorsel_svg: str = ""
        self.son_metin_svg: str = ""
        self._aktif_hedef: str = "gorsel"

        try:
            self.ayarlar = Ayarlar.oku()
        except ValueError as hata:
            self.ayarlar = Ayarlar()
            self.ayar_hatasi = str(hata)

        self.setWindowTitle(f"Megazeka-SVG {__version__}")
        self.resize(1040, 740)
        self.setMinimumSize(780, 560)

        merkez = QWidget()
        duzen = QVBoxLayout(merkez)
        duzen.setContentsMargins(16, 12, 16, 10)
        duzen.setSpacing(10)
        self.setCentralWidget(merkez)

        ust = QHBoxLayout()
        self.baslik = QLabel("Megazeka-SVG")
        yazi = self.baslik.font()
        yazi.setPointSize(16)
        yazi.setBold(True)
        self.baslik.setFont(yazi)
        ust.addWidget(self.baslik)

        self.beta_rozeti = QLabel("BETA")
        self.beta_rozeti.setStyleSheet(
            "background: #fff3e0; color: #b35c00; border-radius: 6px; padding: 4px 8px; font-size: 11px; font-weight: bold;"
        )
        ust.addWidget(self.beta_rozeti)

        self.donanim_rozeti = QLabel()
        self.donanim_rozeti.setStyleSheet(
            "background: #eaf2fb; color: #1b4f8a; border-radius: 6px; padding: 4px 10px; font-size: 12px;"
        )
        ust.addWidget(self.donanim_rozeti)
        ust.addStretch(1)
        self.kurulum_dugmesi = _dugme("", self._kurulumu_goster)
        ust.addWidget(self.kurulum_dugmesi)
        self.ayar_dugmesi = _dugme("", self._ayarlari_ac)
        ust.addWidget(self.ayar_dugmesi)
        duzen.addLayout(ust)

        self.sayfalar = QStackedWidget()
        duzen.addWidget(self.sayfalar, 1)
        self.kurulum_sayfasi = self._kurulum_sayfasini_yap()
        self.ana_sayfa = self._ana_sayfayi_yap()
        self.sayfalar.addWidget(self.kurulum_sayfasi)
        self.sayfalar.addWidget(self.ana_sayfa)

        self.durum = _etiket()
        self.durum.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.durum.setMaximumHeight(80)
        duzen.addWidget(self.durum)

        self.yapistir_kisayol = QShortcut(QKeySequence.StandardKey.Paste, self)
        self.yapistir_kisayol.activated.connect(self._kisayol_yapistir)

        self._metinleri_guncelle()
        self._beta_sekmesini_guncelle()

        hazir = self._kurulum_durumunu_goster()
        if hazir or self.sunucu_adresi:
            self._ana_sayfaya_gec()
        elif not self.ayar_hatasi:
            QTimer.singleShot(0, self._kurulumu_baslat)
        self._kontroller()

    def _t(self, anahtar: str, **kw) -> str:
        return _tr(self.ayarlar.dil, anahtar, **kw)

    def _kurulum_sayfasini_yap(self) -> QWidget:
        sayfa = QWidget()
        duzen = QVBoxLayout(sayfa)
        duzen.setContentsMargins(0, 0, 0, 0)

        self.kurulum_bilgi = _etiket()
        self.kurulum_bilgi.setStyleSheet(
            "background: #f0f6fc; border: 1px solid #c9dff5; border-radius: 6px; padding: 10px; color: #1b4f8a;"
        )
        duzen.addWidget(self.kurulum_bilgi)

        self.adimlar = {}
        self.adim_gruplari = {}
        for adim, ad in ADIMLAR:
            grup = QGroupBox(ad)
            alan = QVBoxLayout(grup)
            mesaj = _etiket()
            bar = QProgressBar()
            boyut = _etiket()
            alan.addWidget(mesaj)
            alan.addWidget(bar)
            alan.addWidget(boyut)
            duzen.addWidget(grup)
            self.adimlar[adim] = (mesaj, bar, boyut)
            self.adim_gruplari[adim] = grup

        duzen.addStretch(1)
        dugmeler = QHBoxLayout()
        dugmeler.addStretch(1)
        self.tekrar_kur = _dugme("", self._kurulumu_baslat)
        self.kurulumu_durdur = _dugme("", self._isi_durdur)
        self.devam = _dugme("", self._ana_sayfaya_gec)
        dugmeler.addWidget(self.tekrar_kur)
        dugmeler.addWidget(self.kurulumu_durdur)
        dugmeler.addWidget(self.devam)
        duzen.addLayout(dugmeler)
        return sayfa

    def _ana_sayfayi_yap(self) -> QWidget:
        sayfa = QWidget()
        duzen = QVBoxLayout(sayfa)
        duzen.setContentsMargins(0, 0, 0, 0)
        self.sekmeler = QTabWidget()
        duzen.addWidget(self.sekmeler, 1)

        self.gorsel_sekmesi = self._gorsel_sekmesini_yap()
        self.metin_sekmesi = self._metin_sekmesini_yap()
        self.sekmeler.addTab(self.gorsel_sekmesi, "")
        return sayfa

    def _gorsel_sekmesini_yap(self) -> QWidget:
        sekme = QWidget()
        duzen = QVBoxLayout(sekme)
        duzen.setSpacing(10)

        self.birak_alani = GorselBirakAlani("")
        self.birak_alani.dosya_birakildi.connect(self._gorsel_yukle_yol)
        self.birak_alani.tiklandi.connect(self._gorsel_dosya_sec)
        duzen.addWidget(self.birak_alani)

        arac = QHBoxLayout()
        self.dosya_sec_btn = _dugme("", self._gorsel_dosya_sec)
        self.yapistir_btn = _dugme("", self._panodan_yapistir)
        self.gorsel_uret_btn = _dugme("", lambda: self._gorsel_uret(yeni_tohum=False))
        self.gorsel_uret_btn.setStyleSheet("font-weight: bold; padding: 5px 14px;")
        self.gorsel_yeniden_btn = _dugme("", lambda: self._gorsel_uret(yeni_tohum=True))
        self.gorsel_durdur_btn = _dugme("", self._isi_durdur)
        arac.addWidget(self.dosya_sec_btn)
        arac.addWidget(self.yapistir_btn)
        arac.addStretch(1)
        arac.addWidget(self.gorsel_uret_btn)
        arac.addWidget(self.gorsel_yeniden_btn)
        arac.addWidget(self.gorsel_durdur_btn)
        duzen.addLayout(arac)

        self.gorsel_uyari = _etiket()
        self.gorsel_uyari.setStyleSheet(
            "background: #fff3cd; border: 1px solid #f0c36d; border-radius: 6px; padding: 8px; color: #664d03;"
        )
        self.gorsel_uyari.setVisible(False)
        duzen.addWidget(self.gorsel_uyari)

        bolme = QSplitter(Qt.Orientation.Horizontal)
        duzen.addWidget(bolme, 1)

        # Sol: yan yana orijinal & SVG önizleme
        onizleme_kutu = QWidget()
        onizleme_duzen = QHBoxLayout(onizleme_kutu)
        onizleme_duzen.setContentsMargins(0, 0, 0, 0)

        self.orijinal_grup = QGroupBox()
        ol = QVBoxLayout(self.orijinal_grup)
        self.orijinal_etiket = QLabel()
        self.orijinal_etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.orijinal_etiket.setMinimumSize(220, 220)
        self.orijinal_etiket.setStyleSheet("background: #ffffff; border: 1px solid #d5dbe3; border-radius: 4px;")
        ol.addWidget(self.orijinal_etiket, 1)

        self.svg_onizleme_grup = QGroupBox()
        sl = QVBoxLayout(self.svg_onizleme_grup)
        self.svg_onizleme_etiket = QLabel()
        self.svg_onizleme_etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.svg_onizleme_etiket.setMinimumSize(220, 220)
        self.svg_onizleme_etiket.setStyleSheet("background: #ffffff; border: 1px solid #d5dbe3; border-radius: 4px;")
        sl.addWidget(self.svg_onizleme_etiket, 1)

        onizleme_duzen.addWidget(self.orijinal_grup, 1)
        onizleme_duzen.addWidget(self.svg_onizleme_grup, 1)
        bolme.addWidget(onizleme_kutu)

        # Sağ: SVG kodu + Kopyala / Kaydet
        self.gorsel_kod_grup = QGroupBox()
        kl = QVBoxLayout(self.gorsel_kod_grup)
        self.gorsel_kod = QPlainTextEdit()
        self.gorsel_kod.setReadOnly(True)
        self.gorsel_kod.setFont(QFont("Consolas", 10))
        kl.addWidget(self.gorsel_kod, 1)
        k_alt = QHBoxLayout()
        k_alt.addStretch(1)
        self.gorsel_kopyala_btn = _dugme("", lambda: self._kopyala(self.son_gorsel_svg))
        self.gorsel_kaydet_btn = _dugme("", lambda: self._kaydet(self.son_gorsel_svg))
        k_alt.addWidget(self.gorsel_kopyala_btn)
        k_alt.addWidget(self.gorsel_kaydet_btn)
        kl.addLayout(k_alt)
        bolme.addWidget(self.gorsel_kod_grup)
        bolme.setSizes([560, 420])

        return sekme

    def _metin_sekmesini_yap(self) -> QWidget:
        sekme = QWidget()
        duzen = QVBoxLayout(sekme)
        duzen.setSpacing(10)

        self.beta_uyari_etiket = _etiket()
        self.beta_uyari_etiket.setStyleSheet(
            "background: #fff3cd; border: 1px solid #f0c36d; border-radius: 6px; padding: 8px; color: #664d03; font-weight: 600;"
        )
        duzen.addWidget(self.beta_uyari_etiket)

        self.aciklama_etiket = _etiket()
        duzen.addWidget(self.aciklama_etiket)

        satir = QHBoxLayout()
        self.aciklama_girdi = QLineEdit()
        self.aciklama_girdi.returnPressed.connect(lambda: self._metin_uret(yeni_tohum=False))
        self.metin_uret_btn = _dugme("", lambda: self._metin_uret(yeni_tohum=False))
        self.metin_uret_btn.setStyleSheet("font-weight: bold; padding: 5px 14px;")
        self.metin_yeniden_btn = _dugme("", lambda: self._metin_uret(yeni_tohum=True))
        self.metin_durdur_btn = _dugme("", self._isi_durdur)
        satir.addWidget(self.aciklama_girdi, 1)
        satir.addWidget(self.metin_uret_btn)
        satir.addWidget(self.metin_yeniden_btn)
        satir.addWidget(self.metin_durdur_btn)
        duzen.addLayout(satir)

        self.metin_uyari = _etiket()
        self.metin_uyari.setStyleSheet(
            "background: #fff3cd; border: 1px solid #f0c36d; border-radius: 6px; padding: 8px; color: #664d03;"
        )
        self.metin_uyari.setVisible(False)
        duzen.addWidget(self.metin_uyari)

        bolme = QSplitter(Qt.Orientation.Horizontal)
        duzen.addWidget(bolme, 1)

        self.metin_onizleme_grup = QGroupBox()
        ml = QVBoxLayout(self.metin_onizleme_grup)
        self.metin_onizleme_etiket = QLabel()
        self.metin_onizleme_etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.metin_onizleme_etiket.setMinimumSize(260, 260)
        self.metin_onizleme_etiket.setStyleSheet("background: #ffffff; border: 1px solid #d5dbe3; border-radius: 4px;")
        ml.addWidget(self.metin_onizleme_etiket, 1)
        bolme.addWidget(self.metin_onizleme_grup)

        self.metin_kod_grup = QGroupBox()
        kl = QVBoxLayout(self.metin_kod_grup)
        self.metin_kod = QPlainTextEdit()
        self.metin_kod.setReadOnly(True)
        self.metin_kod.setFont(QFont("Consolas", 10))
        kl.addWidget(self.metin_kod, 1)
        k_alt = QHBoxLayout()
        k_alt.addStretch(1)
        self.metin_kopyala_btn = _dugme("", lambda: self._kopyala(self.son_metin_svg))
        self.metin_kaydet_btn = _dugme("", lambda: self._kaydet(self.son_metin_svg))
        k_alt.addWidget(self.metin_kopyala_btn)
        k_alt.addWidget(self.metin_kaydet_btn)
        kl.addLayout(k_alt)
        bolme.addWidget(self.metin_kod_grup)
        bolme.setSizes([380, 560])

        return sekme

    def _metinleri_guncelle(self):
        secim = self.ayarlar.etkin_secim(self.donanim)
        neden = secim.neden_en if self.ayarlar.dil == "en" else secim.neden_tr
        self.donanim_rozeti.setText(neden)
        self.kurulum_bilgi.setText(neden)
        self.kurulum_dugmesi.setText(self._t("kurulum"))
        self.ayar_dugmesi.setText(self._t("ayarlar"))
        self.tekrar_kur.setText(self._t("tekrar_dene"))
        self.kurulumu_durdur.setText(self._t("durdur"))
        self.devam.setText(self._t("ana_ekrana_gec"))

        self.adim_gruplari["motor"].setTitle(self._t("adim_motor"))
        self.adim_gruplari["mmproj"].setTitle(self._t("adim_mmproj"))
        self.adim_gruplari["model"].setTitle(f"{self._t('adim_model')} ({secim.kuantizasyon})")

        self.sekmeler.setTabText(0, self._t("sekme_gorsel"))
        if self.sekmeler.count() > 1:
            self.sekmeler.setTabText(1, self._t("sekme_metin_beta"))

        self.birak_alani.setText(self._t("gorsel_birak"))
        self.dosya_sec_btn.setText(self._t("dosya_sec"))
        self.yapistir_btn.setText(self._t("panodan_yapistir"))
        self.gorsel_uret_btn.setText(self._t("svg_uret"))
        self.gorsel_yeniden_btn.setText(self._t("yeniden_uret"))
        self.gorsel_durdur_btn.setText(self._t("durdur"))
        self.orijinal_grup.setTitle(self._t("orijinal_gorsel"))
        self.svg_onizleme_grup.setTitle(self._t("svg_onizleme"))
        self.gorsel_kod_grup.setTitle(self._t("svg_kodu"))
        self.gorsel_kopyala_btn.setText(self._t("kopyala"))
        self.gorsel_kaydet_btn.setText(self._t("kaydet"))

        self.beta_uyari_etiket.setText(self._t("beta_uyari"))
        self.beta_rozeti.setToolTip(self._t("beta_rozet_ipucu"))
        self.aciklama_etiket.setText(self._t("aciklama_etiketi"))
        self.aciklama_girdi.setPlaceholderText(self._t("aciklama_yer_tutucu"))
        self.metin_uret_btn.setText(self._t("svg_uret"))
        self.metin_yeniden_btn.setText(self._t("yeniden_uret"))
        self.metin_durdur_btn.setText(self._t("durdur"))
        self.metin_onizleme_grup.setTitle(self._t("svg_onizleme"))
        self.metin_kod_grup.setTitle(self._t("svg_kodu"))
        self.metin_kopyala_btn.setText(self._t("kopyala"))
        self.metin_kaydet_btn.setText(self._t("kaydet"))

        if not self.durum.text():
            self.durum.setText(self._t("hazir"))

    def _beta_sekmesini_guncelle(self):
        var = self.sekmeler.indexOf(self.metin_sekmesi) >= 0
        if self.ayarlar.beta_acik and not var:
            self.sekmeler.addTab(self.metin_sekmesi, self._t("sekme_metin_beta"))
        elif not self.ayarlar.beta_acik and var:
            idx = self.sekmeler.indexOf(self.metin_sekmesi)
            self.sekmeler.removeTab(idx)

    def _kurulum_durumunu_goster(self) -> bool:
        durumlar = kurulum_durumu(self.ayarlar, self.donanim)
        hepsi_hazir = True
        for (adim, _ad), (hazir, mesaj) in zip(ADIMLAR, durumlar):
            if hazir:
                yerel = (adim == "model" and self.ayarlar.yerel_gguf) or (
                    adim == "mmproj" and self.ayarlar.yerel_mmproj
                )
                self._kurulum_olayi(
                    Ilerleme(adim, "hazir", self._t("yerel_kullaniliyor") if yerel else self._t("hazir"))
                )
            else:
                hepsi_hazir = False
                self._kurulum_olayi(Ilerleme(adim, "bekliyor", mesaj))
        if self.ayar_hatasi:
            self.durum.setText(self.ayar_hatasi)
        return hepsi_hazir

    def _kurulum_olayi(self, olay: Ilerleme):
        mesaj, bar, boyut = self.adimlar[olay.adim]
        mesaj.setText(olay.mesaj)
        if olay.durum == "hazir":
            bar.setRange(0, 100)
            bar.setValue(100)
            boyut.setText("" if not olay.toplam else f"{olay.toplam / 1e6:.1f} MB")
        elif olay.durum == "calisiyor":
            if olay.toplam:
                bar.setRange(0, 1000)
                bar.setValue(min(1000, int(olay.indirilen * 1000 / olay.toplam)))
            else:
                bar.setRange(0, 0)
            boyut.setText(olay.boyut_metni() if olay.indirilen or olay.toplam else "")
        else:
            bar.setRange(0, 100)
            bar.setValue(0)
            boyut.setText("")

    def _calisiyor_mu(self) -> bool:
        return self.is_parcacigi is not None and self.is_parcacigi.isRunning()

    def _kontroller(self):
        mesgul = self._calisiyor_mu()
        hazir = bool(self.sunucu_adresi) or all(h for h, _ in kurulum_durumu(self.ayarlar, self.donanim))
        self.kurulum_dugmesi.setEnabled(not mesgul)
        self.ayar_dugmesi.setEnabled(not mesgul)
        self.tekrar_kur.setEnabled(not mesgul)
        self.kurulumu_durdur.setEnabled(mesgul)
        self.devam.setEnabled(hazir and not mesgul)

        self.dosya_sec_btn.setEnabled(not mesgul)
        self.yapistir_btn.setEnabled(not mesgul)
        self.gorsel_uret_btn.setEnabled(not mesgul and self.secili_gorsel is not None)
        self.gorsel_yeniden_btn.setEnabled(not mesgul and self.secili_gorsel is not None)
        self.gorsel_durdur_btn.setEnabled(mesgul)
        self.gorsel_kopyala_btn.setEnabled(bool(self.son_gorsel_svg))
        self.gorsel_kaydet_btn.setEnabled(bool(self.son_gorsel_svg))

        self.metin_uret_btn.setEnabled(not mesgul)
        self.metin_yeniden_btn.setEnabled(not mesgul)
        self.metin_durdur_btn.setEnabled(mesgul)
        self.metin_kopyala_btn.setEnabled(bool(self.son_metin_svg))
        self.metin_kaydet_btn.setEnabled(bool(self.son_metin_svg))

    def _kurulumu_goster(self):
        self._kurulum_durumunu_goster()
        self.sayfalar.setCurrentWidget(self.kurulum_sayfasi)
        self._kontroller()

    def _ana_sayfaya_gec(self):
        self.sayfalar.setCurrentWidget(self.ana_sayfa)
        self._kontroller()

    def _ayarlari_ac(self):
        eski = self.ayarlar
        pencere = AyarPenceresi(self.ayarlar, self.donanim, self)
        if pencere.exec() != QDialog.DialogCode.Accepted:
            return
        self.ayarlar = pencere.ayarlar
        self.ayar_hatasi = ""
        if (
            self.uretici is not None
            and (
                eski.kuantizasyon != self.ayarlar.kuantizasyon
                or eski.gpu_katman != self.ayarlar.gpu_katman
                or eski.yerel_gguf != self.ayarlar.yerel_gguf
                or eski.yerel_mmproj != self.ayarlar.yerel_mmproj
                or eski.motor_arkaplan != self.ayarlar.motor_arkaplan
                or eski.llama_cpp_etiket != self.ayarlar.llama_cpp_etiket
            )
        ):
            self.uretici.kapat()
            self.uretici = None
        self._metinleri_guncelle()
        self._beta_sekmesini_guncelle()
        hazir = self._kurulum_durumunu_goster()
        if not hazir and not self.sunucu_adresi:
            self.sayfalar.setCurrentWidget(self.kurulum_sayfasi)
        self._kontroller()

    def _isi_baslat(self, islem, bitti_fn=None):
        if self._calisiyor_mu():
            return
        is_ = ArkaPlanIsi(islem, self)
        self.is_parcacigi = is_
        is_.kurulum.connect(self._kurulum_olayi)
        is_.durum.connect(self.durum.setText)
        is_.parca.connect(self._akis_guncelle)
        is_.sonuc.connect(self._uretim_sonucu_goster)
        is_.hata.connect(self._hata_goster)
        is_.finished.connect(lambda: self._is_bitti(bitti_fn))
        self._kontroller()
        is_.start()

    def _is_bitti(self, bitti_fn):
        self.is_parcacigi = None
        if bitti_fn and not self.kapatiliyor:
            bitti_fn()
        self._kontroller()

    def _isi_durdur(self):
        if self.is_parcacigi is not None:
            self.is_parcacigi.durdurma.set()
        if self.uretici is not None:
            self.uretici.iptal_et()
        self.durum.setText(self._t("hazir"))

    def _hata_goster(self, mesaj: str):
        self.durum.setText(mesaj)

    def _kurulumu_baslat(self):
        ayarlar = self.ayarlar
        donanim = self.donanim

        def islem(is_):
            kur(ayarlar, lambda olay: is_.bildir(is_.kurulum, olay), donanim=donanim)

        def bitti():
            if self._kurulum_durumunu_goster():
                self.durum.setText(self._t("kurulum_tamam"))
                self._ana_sayfaya_gec()

        self._isi_baslat(islem, bitti_fn=bitti)

    def _uretici_al(self) -> Uretici:
        if self.uretici is None:
            self.uretici = Uretici(
                self.ayarlar,
                donanim=self.donanim,
                sunucu_adresi=self.sunucu_adresi,
            )
        else:
            self.uretici.ayarlar = self.ayarlar
        return self.uretici

    def _gorsel_dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(
            self,
            self._t("dosya_sec"),
            "",
            "Görseller (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if yol:
            self._gorsel_yukle_yol(yol)

    def _gorsel_yukle_yol(self, yol: str):
        try:
            img = Image.open(yol).convert("RGBA")
        except Exception as exc:
            self.durum.setText(f"Görsel açılamadı: {exc}")
            return
        self.secili_gorsel = img
        self.secili_gorsel_yolu = yol
        on = gorsel_onisle(img, boyut=256)
        self.orijinal_etiket.setPixmap(pil_to_pixmap(on, 240))
        self.gorsel_uyari.setVisible(False)
        self.durum.setText(Path(yol).name)
        self._kontroller()

    def _kisayol_yapistir(self):
        if self.sayfalar.currentWidget() is self.ana_sayfa and self.sekmeler.currentWidget() is self.gorsel_sekmesi:
            self._panodan_yapistir()

    def _panodan_yapistir(self):
        pano = QApplication.clipboard()
        qimg = pano.image()
        if qimg.isNull():
            self.durum.setText(self._t("pano_gorsel_yok"))
            return
        from PySide6.QtCore import QBuffer, QIODevice

        qbuf = QBuffer()
        qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
        qimg.save(qbuf, "PNG")
        img = Image.open(io.BytesIO(bytes(qbuf.data()))).convert("RGBA")
        self.secili_gorsel = img
        self.secili_gorsel_yolu = "<clipboard>"
        on = gorsel_onisle(img, boyut=256)
        self.orijinal_etiket.setPixmap(pil_to_pixmap(on, 240))
        self.gorsel_uyari.setVisible(False)
        self.durum.setText(self._t("panodan_yapistir"))
        self._kontroller()

    def _gorsel_uret(self, *, yeni_tohum: bool):
        if self.secili_gorsel is None:
            self.durum.setText(self._t("gorsel_secin"))
            return
        self._aktif_hedef = "gorsel"
        self.gorsel_uyari.setVisible(False)
        self.gorsel_kod.clear()
        self.svg_onizleme_etiket.clear()
        img = self.secili_gorsel.copy()
        uretici = self._uretici_al()
        tohum = None if yeni_tohum else 1234

        def islem(is_):
            sonuc = uretici.gorselden_uret(
                img,
                tohum=tohum,
                durum_bildir=lambda m: is_.bildir(is_.durum, m),
                parca_bildir=lambda m, n: is_.bildir(is_.parca, m, n),
                render_boyutu=256,
            )
            is_.bildir(is_.sonuc, sonuc)

        self._isi_baslat(islem)

    def _metin_uret(self, *, yeni_tohum: bool):
        aciklama = self.aciklama_girdi.text().strip()
        if not aciklama:
            self.durum.setText(self._t("aciklama_girin"))
            return
        self._aktif_hedef = "metin"
        self.metin_uyari.setVisible(False)
        self.metin_kod.clear()
        self.metin_onizleme_etiket.clear()
        uretici = self._uretici_al()
        tohum = None if yeni_tohum else 1234

        def islem(is_):
            sonuc = uretici.metinden_uret(
                aciklama,
                tohum=tohum,
                durum_bildir=lambda m: is_.bildir(is_.durum, m),
                parca_bildir=lambda m, n: is_.bildir(is_.parca, m, n),
                render_boyutu=256,
            )
            is_.bildir(is_.sonuc, sonuc)

        self._isi_baslat(islem)

    def _akis_guncelle(self, metin_simdi: str, token: int):
        kod_kutusu = self.gorsel_kod if self._aktif_hedef == "gorsel" else self.metin_kod
        kod_kutusu.setPlainText(metin_simdi)
        self.durum.setText(self._t("uretiliyor", token=token))

    def _uretim_sonucu_goster(self, sonuc: UretimSonucu):
        gorsel_mi = self._aktif_hedef == "gorsel"
        kod_kutusu = self.gorsel_kod if gorsel_mi else self.metin_kod
        onizleme_et = self.svg_onizleme_etiket if gorsel_mi else self.metin_onizleme_etiket
        uyari_et = self.gorsel_uyari if gorsel_mi else self.metin_uyari

        svg_metin = sonuc.svg or sonuc.ham_metin
        kod_kutusu.setPlainText(svg_metin)
        if gorsel_mi:
            self.son_gorsel_svg = sonuc.svg or ""
        else:
            self.son_metin_svg = sonuc.svg or ""

        if sonuc.render_hata or sonuc.onizleme is None:
            onizleme_et.clear()
            uyari_et.setText(self._t("render_hatasi", sebep=sonuc.render_hata or "bilinmeyen"))
            uyari_et.setVisible(True)
        else:
            onizleme_et.setPixmap(pil_to_pixmap(sonuc.onizleme, 240))
            if sonuc.bos_render:
                uyari_et.setText(self._t("bos_render_uyari"))
                uyari_et.setVisible(True)
            else:
                uyari_et.setVisible(False)

        ek = ""
        if sonuc.onarildi:
            ek = self._t("dongu_onarildi", sebep=sonuc.dongu_sebep or "yarım")
        self.durum.setText(
            self._t("tamamlandi", sure=sonuc.sure_sn, hiz=sonuc.token_sn, ek=ek)
        )
        self._kontroller()

    def _kopyala(self, svg: str):
        if not svg:
            return
        QApplication.clipboard().setText(svg)
        self.durum.setText(self._t("kopyalandi"))

    def _kaydet(self, svg: str):
        if not svg:
            return
        yol, _ = QFileDialog.getSaveFileName(self, self._t("kaydet"), "megazeka.svg", "SVG (*.svg)")
        if not yol:
            return
        Path(yol).write_text(svg, encoding="utf-8")
        self.durum.setText(self._t("kaydedildi", yol=yol))

    def closeEvent(self, event):
        self.kapatiliyor = True
        if self.is_parcacigi is not None:
            self.is_parcacigi.durdurma.set()
        if self.uretici is not None:
            self.uretici.kapat()
        if self.is_parcacigi is not None and self.is_parcacigi.isRunning():
            self.is_parcacigi.wait(3000)
        super().closeEvent(event)


def calistir() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    pencere = AnaPencere()
    pencere.show()
    return app.exec()
