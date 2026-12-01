import cv2
import numpy as np
import pytest

from product import gate

pytestmark = pytest.mark.gpu


def red_disk():
    img = np.full((512, 512, 3), 255, np.uint8)
    cv2.circle(img, (256, 256), 120, (200, 0, 0), -1)
    yy, xx = np.mgrid[:512, :512]
    return img, (xx - 256) ** 2 + (yy - 256) ** 2 <= 120**2


def label(text="ORGANIC HONEY"):
    img = np.full((200, 900, 3), 255, np.uint8)
    cv2.putText(img, text, (30, 130), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 0), 8)
    return img


def iou(a, b):
    return (a & b).sum() / (a | b).sum()


def test_mask_finds_red_disk_on_white():
    img, truth = red_disk()
    assert iou(gate.get_mask(img), truth) > 0.9


def test_read_text_reads_rendered_label():
    assert gate.cer("ORGANIC HONEY", gate.read_text(label())) < 0.1
