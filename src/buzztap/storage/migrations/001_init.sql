-- Base schema from build plan Section 5. Never edit this file once applied: add 002_*.sql.

CREATE TABLE news (
    id                INTEGER PRIMARY KEY,
    dedupe_key        TEXT NOT NULL UNIQUE,
    query             TEXT,
    title             TEXT NOT NULL,
    geo               TEXT,
    source_feed       TEXT,
    query_id          TEXT,
    edition           TEXT,            -- global | india | trends_us | trends_in | direct
    source_domain     TEXT,
    source_tier       TEXT,
    india_angle       INTEGER NOT NULL DEFAULT 0,
    flags             TEXT,            -- JSON
    matched_keywords  TEXT,            -- JSON
    traffic_label     TEXT,
    approx_traffic    INTEGER,
    pub_at            TEXT,
    first_seen_at     TEXT NOT NULL,
    news_items        TEXT,            -- JSON [{title,url,source,snippet}]
    language          TEXT,
    rule_score        INTEGER,
    ai_score          INTEGER,
    final_score       INTEGER,
    usefulness        INTEGER,
    content_potential INTEGER,
    momentum          INTEGER,
    novelty           INTEGER,
    credibility       INTEGER,
    monetisation      INTEGER,
    platform          TEXT,            -- X | IG | BOTH | NONE
    category          TEXT,
    hook_reason       TEXT,
    risk_flags        TEXT,            -- JSON
    is_major_update   INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'NEW',
    status_changed_at TEXT
);

CREATE INDEX ix_news_status ON news(status);
CREATE INDEX ix_news_first_seen ON news(first_seen_at);
CREATE INDEX ix_news_query_id ON news(query_id);

CREATE TABLE drafts (
    id            INTEGER PRIMARY KEY,
    news_id       INTEGER NOT NULL REFERENCES news(id),
    x_text        TEXT,
    ig_caption    TEXT,
    hashtags      TEXT,
    card_title    TEXT,
    card_path     TEXT,
    card_url      TEXT,
    alt_text      TEXT,
    model_used    TEXT,
    status        TEXT NOT NULL,
    tg_message_id INTEGER,
    created_at    TEXT NOT NULL
);

CREATE TABLE posts (
    id             INTEGER PRIMARY KEY,
    draft_id       INTEGER REFERENCES drafts(id),
    news_id        INTEGER NOT NULL REFERENCES news(id),
    dedupe_key     TEXT NOT NULL,
    headline       TEXT,
    platform       TEXT NOT NULL,
    status         TEXT NOT NULL,      -- PUBLISHING | POSTED | FAILED | SHARED_LINK
    external_id    TEXT,
    permalink      TEXT,
    posted_at      TEXT,
    cooldown_until TEXT,
    error          TEXT
);

CREATE INDEX ix_posts_dedupe_key ON posts(dedupe_key);
CREATE INDEX ix_posts_cooldown ON posts(cooldown_until);

CREATE TABLE llm_usage (
    day        TEXT NOT NULL,          -- UTC date
    provider   TEXT NOT NULL,
    model      TEXT NOT NULL,
    requests   INTEGER NOT NULL DEFAULT 0,
    tokens_in  INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, provider, model)
);

CREATE TABLE kv (
    key   TEXT PRIMARY KEY,            -- ig_token, ig_token_expires_at, paused, last_digest_at ...
    value TEXT
);

CREATE TABLE alert_log (
    key          TEXT PRIMARY KEY,     -- alert rate limiting
    last_sent_at TEXT NOT NULL
);

CREATE TABLE feed_stats (
    day             TEXT NOT NULL,
    query_id        TEXT NOT NULL,
    fetched         INTEGER NOT NULL DEFAULT 0,
    new_after_dedupe INTEGER NOT NULL DEFAULT 0,
    blocked         INTEGER NOT NULL DEFAULT 0,
    shortlisted     INTEGER NOT NULL DEFAULT 0,
    approved        INTEGER NOT NULL DEFAULT 0,
    errors          INTEGER NOT NULL DEFAULT 0,
    last_http       TEXT,
    PRIMARY KEY (day, query_id)
);
