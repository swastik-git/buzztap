from buzztap.drafting.post_format import CaptionParts, compose_caption


def test_empty_pieces_are_left_out():
    caption = compose_caption(CaptionParts("Hook", "Summary."), "")
    assert caption == "🔥 Hook\n\nSummary.\n\n📌 Source: the publisher"
