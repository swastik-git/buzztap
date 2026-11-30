"""Wrap and draw text that mixes Latin and Devanagari."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageDraw, ImageFont

LATIN_FONT = "NotoSans-Variable.ttf"
DEVANAGARI_FONT = "NotoSansDevanagari-Variable.ttf"
_DEVANAGARI = range(0x0900, 0x0980)


@dataclass(frozen=True)
class Style:
    """One text style: size and weight name of the variable font."""

    size: int
    weight: str
    colour: str
    line_spacing: float = 1.25


class Fonts:
    """Loads the bundled fonts and picks one per word."""

    def __init__(self, folder: Path) -> None:
        """`folder` holds the Noto font files."""
        self._folder = folder
        self._cache: dict[tuple[str, int, str], ImageFont.FreeTypeFont] = {}

    def for_word(self, word: str, style: Style) -> ImageFont.FreeTypeFont:
        """The Devanagari font for words that use that script, else the Latin one."""
        devanagari = any(ord(char) in _DEVANAGARI for char in word)
        name = DEVANAGARI_FONT if devanagari else LATIN_FONT
        key = (name, style.size, style.weight)
        if key not in self._cache:
            font = ImageFont.truetype(str(self._folder / name), style.size)
            font.set_variation_by_name(style.weight)
            self._cache[key] = font
        return self._cache[key]

    def width(self, words: Sequence[str], style: Style) -> float:
        """Pixel width of words set on one line."""
        if not words:
            return 0.0
        space = self.for_word(" ", style).getlength(" ")
        return sum(self.for_word(w, style).getlength(w) for w in words) + space * (len(words) - 1)

    def wrap(self, text: str, style: Style, max_width: int) -> list[list[str]]:
        """Break text into lines of words; a word longer than a line is split."""
        lines: list[list[str]] = [[]]
        for word in text.split():
            for piece in self._split_long(word, style, max_width):
                if lines[-1] and self.width([*lines[-1], piece], style) > max_width:
                    lines.append([])
                lines[-1].append(piece)
        return [line for line in lines if line]

    def draw(
        self,
        canvas: ImageDraw.ImageDraw,
        lines: Sequence[Sequence[str]],
        style: Style,
        origin: tuple[int, int],
    ) -> int:
        """Draw lines from `origin` (top left) and return the y below the last one."""
        x, y = origin
        space = self.for_word(" ", style).getlength(" ")
        baseline_offset = style.size
        for line in lines:
            cursor = float(x)
            for word in line:
                font = self.for_word(word, style)
                # Anchored on the baseline so both scripts line up.
                canvas.text(
                    (cursor, y + baseline_offset), word, font=font, fill=style.colour, anchor="ls"
                )
                cursor += font.getlength(word) + space
            y += int(style.size * style.line_spacing)
        return y

    def _split_long(self, word: str, style: Style, max_width: int) -> list[str]:
        pieces = [""]
        for char in word:
            if pieces[-1] and self.width([pieces[-1] + char], style) > max_width:
                pieces.append("")
            pieces[-1] += char
        return pieces
