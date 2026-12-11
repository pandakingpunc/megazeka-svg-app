"""SVG güvenlik temizliği ve render birim testleri."""

from megazeka_svg_app.svg_guvenlik import bos_render_mi, svg_render, svg_temizle


def test_guvenli_svg_korunur_ve_cizilir():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><path d="M20 20H108V108H20Z" fill="#1e88e5"/></svg>'
    sonuc = svg_temizle(svg)
    assert sonuc.gecerli
    assert not sonuc.cikarilanlar
    img = svg_render(sonuc.svg, boyut=128)
    assert img.size == (128, 128)
    assert not bos_render_mi(img)


def test_script_href_dis_baglanti_temizlenir():
    zararli = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'viewBox="0 0 128 128" onload="alert(1)">'
        '<script>alert("xss")</script>'
        '<foreignObject><iframe src="https://evil.example"></iframe></foreignObject>'
        '<image href="https://evil.example/a.png" width="128" height="128"/>'
        '<use xlink:href="https://evil.example/x.svg#id"/>'
        '<a href="javascript:alert(2)"><path d="M10 10H50V50H10Z" fill="#000"/></a>'
        '<path d="M20 20H100V100H20Z" fill="#2e7d32" onclick="steal()" filter="url(#f)"/>'
        '</svg>'
    )
    sonuc = svg_temizle(zararli)
    assert sonuc.gecerli
    temiz = sonuc.svg.lower()
    for yasak in ("<script", "onload", "onclick", "href", "foreignobject", "iframe", "javascript:", "https://", "url("):
        assert yasak not in temiz
    assert "<path" in temiz
    assert len(sonuc.cikarilanlar) >= 6
    img = svg_render(sonuc.svg, boyut=128)
    assert not bos_render_mi(img)


def test_bos_render_algilanir():
    bos = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"></svg>'
    sonuc = svg_temizle(bos)
    assert sonuc.gecerli
    img = svg_render(sonuc.svg, boyut=128)
    assert bos_render_mi(img)


def test_bozuk_xml_reddedilir():
    sonuc = svg_temizle("<svg><path d='M0 0'")
    assert not sonuc.gecerli
    assert sonuc.hata
