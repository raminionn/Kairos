import cv2
import numpy as np

from product.repair import (
    closeup, find_green_quads, palette_color, paste_screen, paste_screens,
    screen_ssim, studio,
)

CORNERS = np.float32([[300, 100], [520, 140], [500, 520], [280, 480]])  # TL, TR, BR, BL, tilted


def scene_with_green_quad():
    img = np.full((600, 800, 3), 128, np.uint8)
    cv2.fillPoly(img, [CORNERS.astype(np.int32)], (0, 255, 0))
    return img, CORNERS


def checkerboard_with_text(w, h):
    yy, xx = np.mgrid[:h, :w]
    img = (((xx // 30 + yy // 30) % 2) * 200 + 30).astype(np.uint8)
    img = np.dstack([img, img, img]).copy()
    cv2.putText(img, "APP", (40, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 0, 0), 6)
    return img


def test_find_quad_on_tilted_green_screen():
    img, corners = scene_with_green_quad()
    (q,) = find_green_quads(img)
    assert np.abs(q - corners).max() <= 3


def test_no_green_returns_none():
    assert find_green_quads(np.full((600, 800, 3), 128, np.uint8)) == []


def test_small_green_speck_returns_none():
    img = np.full((600, 800, 3), 128, np.uint8)
    img[10:20, 10:20] = (0, 255, 0)
    assert find_green_quads(img) == []


def test_paste_then_ssim_high_and_no_green_left():
    img, corners = scene_with_green_quad()
    shot = checkerboard_with_text(390, 844)
    out = paste_screen(img, corners, shot)
    assert screen_ssim(out, corners, shot) > 0.9
    assert find_green_quads(out) == []


def test_ssim_low_for_wrong_screenshot():
    img, corners = scene_with_green_quad()
    out = paste_screen(img, corners, checkerboard_with_text(390, 844))
    other = np.full((844, 390, 3), 240, np.uint8)
    cv2.putText(other, "LOGIN", (20, 400), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 0), 6)
    assert screen_ssim(out, corners, other) < 0.5


def test_several_screens_hero_first_then_left_to_right():
    img = np.full((600, 900, 3), 128, np.uint8)
    img[350:550, 650:850] = (0, 255, 0)  # small, right
    img[100:500, 300:600] = (0, 255, 0)  # hero
    img[350:550, 50:250] = (0, 255, 0)  # small, left
    hero, left, right = find_green_quads(img)
    assert hero[:, 0].min() == 300 and left[:, 0].min() == 50 and right[:, 0].min() == 650


def test_paste_screens_fills_all_and_reuses_screens():
    img = np.full((600, 900, 3), 128, np.uint8)
    img[100:500, 300:600] = (0, 255, 0)
    img[350:550, 50:250] = (0, 255, 0)
    out, ssim = paste_screens(img, [checkerboard_with_text(300, 400)])
    assert find_green_quads(out) == [] and ssim > 0.8
    assert paste_screens(np.full((600, 900, 3), 128, np.uint8), [img]) is None


def test_long_web_page_keeps_its_top():
    img = np.full((600, 900, 3), 128, np.uint8)
    img[100:400, 100:600] = (0, 255, 0)  # landscape 5:3 screen
    page = np.zeros((3000, 1000, 3), np.uint8)
    page[:600] = (255, 0, 0)  # first section red, rest black
    out, _ = paste_screens(img, [page])
    assert (out[150:350, 150:550, 0] > 200).mean() > 0.95


def test_rounded_corners_keep_background():
    img = np.full((600, 800, 3), 128, np.uint8)
    cv2.rectangle(img, (300, 100), (500, 500), (0, 255, 0), -1)
    img[100:106, 300:306] = 128  # cut a corner, like a rounded phone screen
    out = paste_screen(img, np.float32([[300, 100], [500, 100], [500, 500], [300, 500]]), np.zeros((400, 200, 3), np.uint8))
    assert (out[100, 300] == 128).all() and (out[300, 400] == 0).all()


def test_studio_is_4_5_with_real_pixels_and_backdrop():
    src = np.full((300, 200, 3), 255, np.uint8)
    mask = np.zeros((300, 200), bool)
    mask[50:250, 50:150] = True
    src[mask] = (200, 30, 30)
    out = studio(src, mask, (229, 233, 236))
    h, w = out.shape[:2]
    assert abs(w / h - 0.8) < 0.01 and h == 250  # item is 80% of the height, never upscaled
    assert tuple(out[2, 2]) == (229, 233, 236)
    assert tuple(out[h // 2, w // 2]) == (200, 30, 30)


def test_palette_color_is_the_main_colour():
    src = np.full((100, 100, 3), (20, 160, 60), np.uint8)
    mask = np.ones((100, 100), bool)
    assert palette_color(src, mask) == (20, 160, 60)


def test_closeup_is_4_5_crop_at_item_centre():
    src = np.zeros((1000, 800, 3), np.uint8)
    mask = np.zeros((1000, 800), bool)
    mask[100:900, 100:700] = True
    src[490:510, 390:410] = 255  # print at the centre
    out = closeup(src, mask)
    assert out.shape[:2] == (375, 300) and out.max() == 255
