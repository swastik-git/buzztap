"""The branded 1080x1350 image card. News photos are never reused."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from buzztap.drafting.copy_rules import shorten
from buzztap.drafting.layout import Fonts, Style

WIDTH, HEIGHT = 1080, 1350
MARGIN = 80
JPEG_QUALITY = 88
ACCENT_BAR_HEIGHT = 24
TITLE_SIZES = range(84, 55, -4)  # auto-fit 84 down to 56 pixels
MAX_TITLE_LINES = 5
SUB_SIZE = 40
POINT_SIZE = 36
_POINT_GAP = 22
_BULLET = 14
_INDENT = 40
FOOTER_SIZE = 30
MAX_FOOTER_CHARS = 56
_TITLE_TOP = 260
_TITLE_TOP_WITH_POINTS = 170
_SUB_GAP = 48
_FOOTER_TOP = HEIGHT - 190


@dataclass(frozen=True)
class Brand:
    """Colours and handle from settings."""

    background: str
    accent: str
    text: str
    handle: str


@dataclass(frozen=True)
class CardText:
    """What goes on a card."""

    title: str
    subtitle: str
    publisher: str
    date: datetime
    points: tuple[str, ...] = ()


class CardRenderer:
    """Implements the drafter's `CardMaker` interface."""

    def __init__(self, fonts_dir: Path, output_dir: Path, brand: Brand) -> None:
        """Cards are written below `output_dir/YYYY/MM/`."""
        self._fonts = Fonts(fonts_dir)
        self._output = output_dir
        self._brand = brand

    def render(self, card: CardText) -> tuple[Path, str]:
        """Draw a card.

        Returns:
            The file path and its path relative to the output folder.

        Raises:
            OSError: A font is missing or the file cannot be written.
        """
        image = Image.new("RGB", (WIDTH, HEIGHT), self._brand.background)
        canvas = ImageDraw.Draw(image)
        canvas.rectangle((0, 0, WIDTH, ACCENT_BAR_HEIGHT), fill=self._brand.accent)
        top = _TITLE_TOP_WITH_POINTS if card.points else _TITLE_TOP
        bottom = self._draw_title(canvas, card.title, top)
        bottom = self._draw_subtitle(canvas, card.subtitle, bottom + _SUB_GAP)
        self._draw_points(canvas, card.points, bottom + _SUB_GAP)
        self._draw_footer(canvas, card)
        relative = f"{card.date:%Y/%m}/{uuid.uuid4().hex}.jpg"
        path = self._output / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, "JPEG", quality=JPEG_QUALITY, optimize=True)
        return path, relative

    def _draw_title(self, canvas: ImageDraw.ImageDraw, title: str, top: int) -> int:
        width = WIDTH - 2 * MARGIN
        for size in TITLE_SIZES:
            style = Style(size, "Bold", self._brand.text, 1.2)
            lines = self._fonts.wrap(title, style, width)
            if len(lines) <= MAX_TITLE_LINES:
                break
        return self._fonts.draw(canvas, lines[:MAX_TITLE_LINES], style, (MARGIN, top))

    def _draw_subtitle(self, canvas: ImageDraw.ImageDraw, text: str, top: int) -> int:
        style = Style(SUB_SIZE, "Regular", self._brand.text, 1.4)
        lines = self._fonts.wrap(text, style, WIDTH - 2 * MARGIN)
        room = max((_FOOTER_TOP - top) // int(SUB_SIZE * style.line_spacing), 0)
        return self._fonts.draw(canvas, lines[:room], style, (MARGIN, top))

    def _draw_points(self, canvas: ImageDraw.ImageDraw, points: tuple[str, ...], top: int) -> None:
        """Bulleted facts; a point that would reach the footer is left out whole."""
        style = Style(POINT_SIZE, "SemiBold", self._brand.text, 1.35)
        line_height = int(POINT_SIZE * style.line_spacing)
        for point in points:
            lines = self._fonts.wrap(point, style, WIDTH - 2 * MARGIN - _INDENT)
            if top + len(lines) * line_height > _FOOTER_TOP - _POINT_GAP:
                return
            square = top + (POINT_SIZE - _BULLET)
            canvas.rectangle(
                (MARGIN, square - 4, MARGIN + _BULLET, square - 4 + _BULLET), self._brand.accent
            )
            top = self._fonts.draw(canvas, lines, style, (MARGIN + _INDENT, top)) + _POINT_GAP

    def _draw_footer(self, canvas: ImageDraw.ImageDraw, card: CardText) -> None:
        canvas.rectangle((MARGIN, _FOOTER_TOP, MARGIN + 120, _FOOTER_TOP + 8), self._brand.accent)
        source = shorten(f"Source: {card.publisher} · {card.date:%d %b %Y}", MAX_FOOTER_CHARS)
        width = WIDTH - 2 * MARGIN
        for text, colour, top in (
            (source, self._brand.text, _FOOTER_TOP + 36),
            (self._brand.handle, self._brand.accent, _FOOTER_TOP + 90),
        ):
            style = Style(FOOTER_SIZE, "SemiBold", colour)
            self._fonts.draw(canvas, self._fonts.wrap(text, style, width)[:1], style, (MARGIN, top))
