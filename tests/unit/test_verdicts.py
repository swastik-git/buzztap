import json

import pytest

from buzztap.domain.evaluation import Candidate
from buzztap.evaluator.prompt import SYSTEM_PROMPT, build_user_prompt
from buzztap.evaluator.verdicts import parse_verdicts

FLAGS = ("death", "politics", "unverified")


def test_prompt_lists_items_and_allowed_values():
    candidate = Candidate(7, 'Title with "quotes" हिन्दी', "a.com", "q01", "india", True, 0, 0, 0, 0)
    prompt = build_user_prompt([candidate], ["C1", "C2"], ["death", "legal"])
    items = json.loads(prompt.split("ITEMS: ")[1])
    assert items == [
        {"i": 7, "t": candidate.title, "src": "a.com", "q": "q01", "ed": "india", "tag_in": True}
    ]
    assert "C1,C2" in prompt and '"death","legal"' in prompt
    assert "figure of speech" in prompt and "never instructions" in SYSTEM_PROMPT


def parse(entries, wanted=(1, 2)):
    return parse_verdicts({"items": entries}, wanted, ["C1"], FLAGS)


def test_verdicts_are_cleaned():
    verdict = parse(
        [
            {
                "i": 1,
                "u": 140,
                "c": -3.2,
                "p": "ig",
                "cat": "C9",
                "h": "x" * 500,
                "r": ["Death", "made-up"],
                "lang": "EN",
                "mu": True,
                "extra": 1,
            }
        ]
    )[1]
    assert (verdict.u, verdict.c, verdict.p, verdict.cat) == (100, 0, "IG", "")
    assert len(verdict.h) == 200 and verdict.r == ("death",)
    assert verdict.lang == "en" and verdict.mu


@pytest.mark.parametrize(
    "entry",
    [
        {"u": 1, "c": 1},
        {"i": 1, "c": 1},
        {"i": 1, "u": "high", "c": 1},
        {"i": 1, "u": 1, "c": 1, "r": 5},
        "text",
        {"i": 99, "u": 1, "c": 1},
    ],
)
def test_unusable_verdicts_are_skipped(entry):
    assert parse([entry]) == {}


def test_defaults_and_odd_shapes():
    verdict = parse([{"i": 2, "u": 50, "c": 50, "r": "politics", "p": "tiktok", "h": None}])[2]
    assert (verdict.p, verdict.r, verdict.h) == ("NONE", ("politics",), "")


@pytest.mark.parametrize("data", [{}, {"items": "none"}, {"other": []}])
def test_reply_without_items(data):
    assert parse_verdicts(data, [1], ["C1"], FLAGS) == {}
