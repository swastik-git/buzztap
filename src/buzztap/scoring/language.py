"""Language detection by Unicode script, with no extra dependency."""

from collections import Counter

UNKNOWN_LANGUAGE = "und"
# (first code point, last code point, language most often written in that script)
_SCRIPTS = (
    (0x0041, 0x024F, "en"),
    (0x0900, 0x097F, "hi"),
    (0x0980, 0x09FF, "bn"),
    (0x0A00, 0x0A7F, "pa"),
    (0x0A80, 0x0AFF, "gu"),
    (0x0B80, 0x0BFF, "ta"),
    (0x0C00, 0x0C7F, "te"),
    (0x0C80, 0x0CFF, "kn"),
    (0x0D00, 0x0D7F, "ml"),
    (0x0600, 0x06FF, "ar"),
    (0x0400, 0x04FF, "ru"),
    (0x3040, 0x30FF, "ja"),
    (0xAC00, 0xD7AF, "ko"),
    (0x4E00, 0x9FFF, "zh"),
)


def detect_language(text: str) -> str:
    """Return the language of the script used by most letters, or `und` if there are none."""
    counts: Counter[str] = Counter()
    for char in text:
        if not char.isalpha():
            continue
        code = ord(char)
        language = next((lang for lo, hi, lang in _SCRIPTS if lo <= code <= hi), UNKNOWN_LANGUAGE)
        counts[language] += 1
    return counts.most_common(1)[0][0] if counts else UNKNOWN_LANGUAGE
