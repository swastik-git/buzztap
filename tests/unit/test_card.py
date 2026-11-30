from dataclasses import replace
from datetime import UTC, datetime

import pytest
from PIL import Image

from buzztap.drafting.card import HEIGHT, WIDTH, Brand, CardRenderer, CardText
from buzztap.drafting.layout import DEVANAGARI_FONT, LATIN_FONT, Fonts, Style
from tests.factories import ROOT

FONTS = ROOT / "assets" / "fonts"
BRAND = Brand("#111111", "#FF5A1F", "#FFFFFF", "@buzztap")


def render(tmp_path, title, subtitle="A short line", publisher="theverge.com"):
    card = CardText(title, subtitle, publisher, datetime(2026, 11, 30, tzinfo=UTC))
    return CardRenderer(FONTS, tmp_path, BRAND).render(card)


@pytest.mark.parametrize(
    "title",
    [
        "Notion adds voice notes",
        "नोशन में अब आवाज़ से नोट्स",
        "ChatGPT अब हिन्दी में",
        "Supercalifragilisticexpialidocious" * 3,
        "long title words " * 30,
    ],
)
def test_card_is_a_branded_jpeg(tmp_path, title):
    path, relative = render(tmp_path, title, "sub " * 80, "p" * 200)
    assert relative.startswith("2026/11/") and path == tmp_path / relative
    with Image.open(path) as image:
        assert (image.format, image.size) == ("JPEG", (WIDTH, HEIGHT))
        red, green, blue = image.getpixel((10, 10))
        assert red > 220 and 60 < green < 120 and blue < 70  # accent bar
    assert path.stat().st_size < 8_000_000


@pytest.mark.parametrize("title", ["Short title", "long title words " * 30])
def test_points_are_drawn_only_when_they_fit(tmp_path, title):
    plain = CardText(title, "sub " * 40, "a.com", datetime(2026, 11, 30, tzinfo=UTC))
    pointed = replace(plain, points=("First fact", "Second fact " * 6, "Third fact"))
    path, _ = CardRenderer(FONTS, tmp_path, BRAND).render(pointed)
    with Image.open(path) as image:
        assert image.size == (WIDTH, HEIGHT)
        # The footer's accent line is never painted over.
        assert image.getpixel((100, HEIGHT - 186))[0] > 220


def test_each_script_gets_its_font():
    fonts = Fonts(FONTS)
    style = Style(60, "Bold", "#fff")
    assert fonts.for_word("ChatGPT", style).path.endswith(LATIN_FONT)
    assert fonts.for_word("हिन्दी", style).path.endswith(DEVANAGARI_FONT)


def test_lines_fit_the_width():
    fonts = Fonts(FONTS)
    style = Style(60, "Bold", "#fff")
    lines = fonts.wrap("नया फीचर launches today " * 6, style, 600)
    assert len(lines) > 1
    assert all(fonts.width(line, style) <= 600 for line in lines)


def test_missing_font_is_an_error(tmp_path):
    card = CardText("t", "s", "p", datetime(2026, 11, 30, tzinfo=UTC))
    with pytest.raises(OSError, match=r"resource|open"):
        CardRenderer(tmp_path, tmp_path, BRAND).render(card)
