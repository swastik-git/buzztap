from buzztap.common.clock import from_iso, to_iso
from buzztap.common.text import normalise, strip_html
from tests.factories import FakeClock


def test_normalise_keeps_indian_vowel_marks():
    assert normalise("  Hello,   WORLD! n8n ") == "hello world n8n"
    assert normalise("हिन्दी: नया!") == "हिन्दी नया"


def test_strip_html():
    assert strip_html("<a href='x'>A&nbsp;&amp;&nbsp;B</a>  <b>c</b>") == "A & B c"


def test_timestamps_round_trip():
    now = FakeClock()()
    assert from_iso(to_iso(now)) == now
