"""Token estimate without a tokenizer dependency."""

_ASCII_MAX = 127
_ASCII_CHARS_PER_TOKEN = 4
# Non-Latin scripts use more tokens per character.
_OTHER_CHARS_PER_TOKEN = 2


def estimate_tokens(text: str) -> int:
    """Roughly estimate how many tokens a text uses."""
    other = sum(1 for char in text if ord(char) > _ASCII_MAX)
    return (len(text) - other) // _ASCII_CHARS_PER_TOKEN + other // _OTHER_CHARS_PER_TOKEN + 1
