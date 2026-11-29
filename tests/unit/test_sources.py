import copy

import pytest
import yaml

from buzztap.sources.holder import SourcesHolder
from buzztap.sources.loader import SourcesError, load_sources, summarise
from tests.factories import SOURCES_PATH


@pytest.fixture(scope="module")
def raw() -> dict:
    return yaml.safe_load(SOURCES_PATH.read_text(encoding="utf-8"))


def write(tmp_path, data):
    path = tmp_path / "sources.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def changed(raw, path, value) -> dict:
    data = copy.deepcopy(raw)
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return data


def test_real_file_is_valid():
    loaded = load_sources(SOURCES_PATH)
    cfg = loaded.config
    editions = [q.edition for q in cfg.active_queries]
    assert (len(cfg.categories), len(cfg.rss_queries), len(editions)) == (14, 33, 25)
    assert (editions.count("global"), editions.count("india")) == (21, 4)
    assert {"share price", "betting"} <= set(cfg.exclusion_terms)
    assert "_note" not in cfg.intent_boosts and cfg.intent_boosts["n8n"] == 20
    assert cfg.source_tiers.scores.press_wire == 30 and cfg.low_value_penalty == 15
    assert "series a" in loaded.funding_only.drop_if_any
    assert "how to" in loaded.academic_only.unless_any
    assert "queries: 33 total, 25 active" in summarise(loaded)
    # Every category with an active query can qualify its own stories.
    assert not any("no P0/P1 keywords" in warning for warning in loaded.warnings)


@pytest.mark.parametrize(
    ("path", "value", "expected"),
    [
        (["rss_queries", 4, "category"], "C99", "rss_queries[4].category: unknown category 'C99'"),
        (["keywords", 0, "category"], "C99", "keywords[0].category"),
        (["score_weights", "novelty"], 20, "must add up to 100"),
        (["mix", "india_share"], 0.5, "must equal 1"),
        (["rss_queries", 1, "id"], "q01", "id 'q01' is used 2 times"),
        (["keywords", 1, "keyword"], "ChatGPT", "'chatgpt' is listed 2 times"),
        (["rss_queries", 0, "query"], "changed when:1d", "q= does not equal"),
        (["rss_queries", 0, "edition"], "india", "locale does not match"),
        (["rss_queries", 0, "url"], "https://example.com/rss", "must start with"),
        (["rss_queries", 0, "prority"], "P0", "rss_queries[0].prority"),
        (["rss_queries", 0, "priority"], "P9", "rss_queries[0].priority"),
        (["rss_queries", 0, "refresh_minutes"], 0, "refresh_minutes"),
        (["rules", "funding_only"], "drop funding news", "rules.funding_only"),
        (["rules", "academic_only"], "drop if title has ( ) AND no (a) term", "non-empty"),
        (["block_keywords", "crypto"], [], "block_keywords.crypto"),
        (["surprise"], 1, "surprise"),
    ],
)
def test_broken_files_fail_with_readable_errors(tmp_path, raw, path, value, expected):
    with pytest.raises(SourcesError) as caught:
        load_sources(write(tmp_path, changed(raw, path, value)))
    assert expected in str(caught.value)


def test_url_error_suggests_a_url_that_passes(tmp_path, raw):
    data = changed(raw, ["rss_queries", 0, "query"], '("Sora" OR "Veo") when:1d')
    with pytest.raises(SourcesError) as caught:
        load_sources(write(tmp_path, data))
    data["rss_queries"][0]["url"] = str(caught.value).split("Use: ")[1].split()[0]
    load_sources(write(tmp_path, data))


def test_every_problem_is_reported_at_once(tmp_path, raw):
    data = changed(raw, ["score_weights", "novelty"], 20)
    data["keywords"][0]["category"] = "C99"
    with pytest.raises(SourcesError) as caught:
        load_sources(write(tmp_path, data))
    assert len(caught.value.errors) == 2


def test_quality_warnings(tmp_path, raw):
    data = changed(raw, ["direct_feeds", "feeds", 0, "enabled"], True)
    data["rss_queries"][0]["refresh_minutes"] = 5
    data["weak_keywords"].append("chatgpt")
    data["keywords"] = [k for k in data["keywords"] if k["category"] != "C11"]
    warnings = "\n".join(load_sources(write(tmp_path, data)).warnings)
    for expected in ("P2 keywords", "C11", "chatgpt", "q01", "direct feed"):
        assert expected in warnings


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"a: [1,\nb: 2", "YAML syntax error: line"),
        (b"- just\n- a list", "must be a mapping"),
        (b"\xff\xfe\xfd", "UTF-8"),
    ],
)
def test_malformed_files(tmp_path, content, expected):
    path = tmp_path / "sources.yaml"
    path.write_bytes(content)
    with pytest.raises(SourcesError, match=expected):
        load_sources(path)


def test_missing_file(tmp_path):
    with pytest.raises(SourcesError, match="cannot read"):
        load_sources(tmp_path / "nope.yaml")


def test_holder_needs_a_load_first(tmp_path):
    with pytest.raises(RuntimeError):
        _ = SourcesHolder(tmp_path / "x.yaml").current


def test_failed_reload_keeps_last_good_config(tmp_path, raw):
    path = write(tmp_path, raw)
    holder = SourcesHolder(path)
    good = holder.load().sha256

    path.write_text("not: [valid", encoding="utf-8")
    ok, message = holder.reload()
    assert not ok and "YAML syntax error" in message
    assert holder.current.sha256 == good

    write(tmp_path, changed(raw, ["rss_queries", 0, "active"], False))
    ok, message = holder.reload()
    assert ok and "(changed)" in message and "24 active" in message
