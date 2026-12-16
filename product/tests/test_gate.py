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


def test_clean_mask_drops_the_hanger_hook_and_stray_bits():
    import numpy as np
    from product.gate import clean_mask
    m = np.zeros((400, 300), bool)
    m[120:380, 60:240] = True      # the shirt
    m[40:120, 148:152] = True      # thin hanger hook on top
    m[385:395, 10:30] = True       # a stray bit of the floor
    out = clean_mask(m)
    assert out[200, 150] and not out[60, 150] and not out[390, 20]


def test_read_print_ignores_tags_hangers_and_background(monkeypatch):
    import numpy as np
    from product import gate
    mask = np.zeros((1000, 800), bool)
    mask[100:950, 100:700] = True
    box = lambda x0, y0, x1, y1: np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
    monkeypatch.setattr(gate, "ocr_lines", lambda img: [
        ("FLY EMIRATES", 0.95, box(250, 400, 550, 470)),  # big print on the chest: kept
        ("SIZE M", 0.9, box(380, 120, 420, 130)),         # tiny neck tag: too small
        ("HANGERCO", 0.9, box(330, 20, 470, 80)),         # on the hanger, outside the garment
        ("blurry", 0.3, box(250, 600, 550, 680)),         # low confidence
    ])
    assert gate.read_print(np.zeros((1000, 800, 3), np.uint8), mask) == "FLY EMIRATES"
