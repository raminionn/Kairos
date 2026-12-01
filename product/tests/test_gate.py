import numpy as np
import pytest
from PIL import Image

from product.gate import cer, crop, label_text, load_image


def disk_mask(size, r, centre):
    yy, xx = np.mgrid[:size, :size]
    return (xx - centre[0]) ** 2 + (yy - centre[1]) ** 2 <= r * r


def solid(rgb, shape):
    return np.full((*shape, 3), rgb, np.uint8)


def test_cer_identical_and_one_error():
    assert cer("ORGANIC HONEY", "organic  honey") == 0
    assert cer("HONEY", "HONFY") == pytest.approx(0.2)


def test_crop_whites_out_background():
    img = solid((10, 20, 30), (100, 100))
    m = disk_mask(100, 20, (50, 50))
    c = crop(img, m)
    assert c.shape[:2] == (41, 41)
    assert (c[0, 0] == 255).all() and (c[20, 20] == (10, 20, 30)).all()


def test_load_image_rgba_png(tmp_path):
    p = tmp_path / "a.png"
    Image.new("RGBA", (40, 20), (255, 0, 0, 128)).save(p)
    img = load_image(p)
    assert img.shape == (20, 40, 3) and img.dtype == np.uint8


def test_load_image_applies_exif_rotation(tmp_path):
    p = tmp_path / "a.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 CW
    Image.new("RGB", (40, 20), (0, 255, 0)).save(p, exif=exif)
    assert load_image(p).shape == (40, 20, 3)


def test_label_text_ignores_stray_ocr_noise():
    # A label-free jar gave OCR "7"; treating it as label text failed every image.
    assert label_text("7") == ""
    assert label_text(" - . ") == ""
    assert label_text("a1") == ""


def test_label_text_keeps_real_labels():
    assert label_text("ORGANIC HONEY 500g") == "ORGANIC HONEY 500g"
    assert label_text("  ABC ") == "ABC"
