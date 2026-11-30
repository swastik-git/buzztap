import pytest

from buzztap.scoring.opportunity import ScoreParts, ai_score, opportunity_score, passes_gates
from buzztap.sources.loader import load_sources
from tests.factories import SOURCES_PATH


@pytest.fixture(scope="module")
def weights():
    return load_sources(SOURCES_PATH).config.score_weights


def parts(**overrides) -> ScoreParts:
    values = {
        "usefulness": 80,
        "content_potential": 60,
        "momentum": 40,
        "novelty": 100,
        "credibility": 75,
        "monetisation": 50,
        "india_angle": False,
        **overrides,
    }
    return ScoreParts(**values)


def test_opportunity_score_uses_the_yaml_weights(weights):
    # 35*80 + 10*60 + 15*40 + 15*100 + 10*75 + 10*50 = 6750
    assert opportunity_score(parts(), weights) == 68
    assert opportunity_score(parts(india_angle=True), weights) == 72
    full = parts(
        usefulness=100,
        content_potential=100,
        momentum=100,
        novelty=100,
        credibility=100,
        monetisation=100,
        india_angle=True,
    )
    assert opportunity_score(full, weights) == 100


def test_ai_score_scales_the_ai_factors(weights):
    assert ai_score(90, 45, weights) == 80
    assert ai_score(100, 100, weights) == 100


@pytest.mark.parametrize(
    ("useful", "credible", "passes"),
    [(40, 30, True), (39, 100, False), (100, 29, False)],
)
def test_gates(useful, credible, passes):
    assert passes_gates(useful, credible, min_useful=40, min_credible=30) is passes
