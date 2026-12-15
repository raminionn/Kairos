"""Themes, per-point images and people (photo + logo). Renders through the real layout guard."""
import base64
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from kairos_carousel import build_from_brief
from kairos_carousel.brief import deck_from_brief
from kairos_carousel.render import THEMES, build_html

EX = Path(__file__).resolve().parents[1] / "examples"


def png_uri(color=(200, 80, 40), size=(400, 300)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def brief(**extra):
    b = json.loads((EX / "brief_flowdesk.json").read_text(encoding="utf-8"))
    b["brand"].pop("logo", None)
    b.update(extra)
    return b


def test_known_themes():
    assert set(THEMES) == {"editorial", "midnight", "notebook", "bold"}


def test_unknown_theme_is_a_plain_error():
    with pytest.raises(ValueError, match="Theme must be one of"):
        deck_from_brief(brief(theme="neon"))


def test_theme_picks_its_own_stylesheet():
    deck, brand = deck_from_brief(brief(theme="midnight"))
    html, _ = build_html(deck, {**_full(brand)})
    assert 'class="deck theme-midnight"' in html


def test_point_image_becomes_slide_media():
    b = brief()
    b["points"][0]["image"] = png_uri()
    deck, _ = deck_from_brief(b)
    slide = next(s for s in deck["slides"] if s.get("heading") == b["points"][0]["heading"])
    assert slide["media"]["kind"] == "image" and slide["media"]["src"].startswith("data:image/")


def test_person_photo_and_name_go_to_the_footer():
    b = brief()
    b["brand"].update({"person": "Morgan Maxwell", "photo": png_uri((30, 30, 30), (300, 300)), "logo": png_uri((10, 90, 200), (300, 300))})
    _, brand = deck_from_brief(b)
    assert brand["person"] == "Morgan Maxwell"
    assert brand["avatar"].startswith("data:image/") and brand["logo"].startswith("data:image/")


@pytest.mark.parametrize("theme", ["editorial", "midnight", "notebook", "bold"])
def test_every_theme_passes_the_layout_guard(theme, tmp_path):
    b = brief(theme=theme)
    b["brand"].update({"person": "Morgan Maxwell", "photo": png_uri((60, 60, 60), (300, 300))})
    b["points"][1]["image"] = png_uri()
    rep = build_from_brief(b, str(tmp_path))
    assert not rep.errors, rep.summary()
    assert (tmp_path / "carousel.pdf").exists()
    # Chromium shrinks every PDF page when print layout finds content wider than 1080 px
    # (e.g. a transform-centred cover stack). 3.125 = 0.75 pt/px / 0.24 base scale: no shrink.
    import re
    from pypdf import PdfReader
    for page in PdfReader(tmp_path / "carousel.pdf").pages:
        assert re.findall(r"([\d.]+) 0 0 \1 0 [-\d.]+ cm", page.get_contents().get_data().decode("latin1"))[0] == "3.125"


def _full(brand):
    from kairos_carousel.render import load_brand  # resolved brand, as the pipeline builds it
    return load_brand(brand)


def studio_shot(bg=(238, 240, 244), product=(20, 40, 120)):
    """A product on a plain studio background, like a shop photo."""
    im = Image.new("RGB", (400, 500), bg)
    im.paste(Image.new("RGB", (200, 300), product), (100, 100))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_cover_image_on_plain_background_is_cut_out():
    deck, _ = deck_from_brief(brief(cover_images=[studio_shot()]))
    (im,) = deck["slides"][0]["images"]
    assert im["cut"]
    out = Image.open(io.BytesIO(base64.b64decode(im["src"].split(",", 1)[1])))
    assert out.mode == "RGBA" and out.size[0] < 260 and out.getpixel((out.width // 2, out.height // 2))[3] == 255


def test_busy_cover_photo_is_kept_whole():
    noisy = Image.effect_noise((400, 500), 90).convert("RGB")
    buf = io.BytesIO()
    noisy.save(buf, "PNG")
    deck, _ = deck_from_brief(brief(cover_images=["data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()]))
    assert deck["slides"][0]["images"][0]["cut"] is False


def test_at_most_three_cover_images():
    deck, _ = deck_from_brief(brief(cover_images=[studio_shot()] * 5))
    assert len(deck["slides"][0]["images"]) == 3


@pytest.mark.parametrize("theme", sorted(THEMES))
def test_cover_images_render_in_every_theme(theme):
    deck, brand = deck_from_brief(brief(theme=theme, cover_images=[studio_shot(), studio_shot()]))
    html, _ = build_html(deck, _full(brand))
    assert "cover-media cover-media--2" in html and "has-media" in html


def test_cover_button_text_gets_an_arrow():
    deck, _ = deck_from_brief(brief(tape="Here's how"))
    assert deck["slides"][0]["tape"] == "Here's how →"


def test_overview_slide_is_opt_in():
    headings = lambda d: [s.get("heading") for s in d["slides"]]
    assert "At a glance" not in headings(deck_from_brief(brief())[0])
    assert "At a glance" in headings(deck_from_brief(brief(overview=True))[0])


def test_a_name_is_never_printed_twice():
    b = brief()
    b["brand"].update({"name": "shopname", "handle": "@shopname"})
    b.pop("series", None)
    deck, brand = deck_from_brief(b)
    html, _ = build_html(deck, _full(brand))
    assert "@shopname" not in html


def test_closing_button_has_no_you_bubble():
    deck, brand = deck_from_brief(brief())
    html, _ = build_html(deck, _full(brand))
    assert 'class="you"' not in html


def test_problem_slide_gets_its_own_design():
    deck, brand = deck_from_brief(brief(problem="You never know which kit is real."))
    html, _ = build_html(deck, _full(brand))
    assert "slide--problem" in html and 'class="problem-pic"' not in html


def test_problem_picture_goes_on_the_problem_slide():
    deck, brand = deck_from_brief(brief(problem="You never know which kit is real.", problem_image=png_uri()))
    html, _ = build_html(deck, _full(brand))
    assert "slide--problem has-picture" in html and 'class="problem-pic"' in html


def test_no_key_means_no_picture_and_no_error(monkeypatch):
    from kairos_carousel import illustrate
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(illustrate, "_key", lambda: None)
    monkeypatch.setattr(illustrate, "CACHE", Path("/nonexistent-kairos-cache"))
    deck, _ = deck_from_brief(brief(problem="You never know which kit is real.", illustrate=True))
    assert deck["slides"][1]["picture"] is None
