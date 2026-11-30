"""The layout of an Instagram caption: hook, summary, key points, reason and question."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CaptionParts:
    """The named pieces of a caption; empty ones are left out."""

    hook: str
    summary: str
    points: tuple[str, ...] = ()
    why: str = ""
    question: str = ""


@dataclass(frozen=True)
class _Headings:
    points: str
    why: str


_ENGLISH = _Headings("Key points", "Why it matters")
_HINDI = _Headings("मुख्य बातें", "क्यों ज़रूरी है")


def compose_caption(parts: CaptionParts, publisher: str, *, hindi: bool = False) -> str:
    """Join the pieces into a caption that ends with the source.

    "Source:" stays in English in both languages.
    """
    headings = _HINDI if hindi else _ENGLISH
    bullets = "\n".join(f"✅ {point}" for point in parts.points)
    blocks = [
        f"🔥 {parts.hook}",
        parts.summary,
        f"{headings.points}\n{bullets}" if bullets else "",
        f"💡 {headings.why}: {parts.why}" if parts.why else "",
        f"💬 {parts.question}" if parts.question else "",
        f"📌 Source: {publisher or 'the publisher'}",
    ]
    return "\n\n".join(block for block in blocks if block)
