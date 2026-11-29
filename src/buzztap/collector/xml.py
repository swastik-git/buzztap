"""Strict, safe XML reading for untrusted feeds."""

from xml.etree import ElementTree as ET

_FEED_ROOTS = ("rss", "feed", "RDF")


def parse_feed_xml(content: bytes) -> ET.Element | None:
    """Return the root of a well-formed feed document, else None."""
    # A DTD is the only way to declare entities, so refusing it blocks entity attacks.
    if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
        return None
    try:
        root = ET.fromstring(content)  # noqa: S314 - checked above
    except ET.ParseError:
        return None
    # Atom and RDF tags carry a namespace such as {http://www.w3.org/2005/Atom}feed.
    return root if root.tag.rpartition("}")[2] in _FEED_ROOTS else None
