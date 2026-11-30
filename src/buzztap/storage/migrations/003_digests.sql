-- Digests sent to Telegram and the owner's votes (Phase 2, discovery quality gate).

CREATE TABLE digests (
    id      INTEGER PRIMARY KEY,
    sent_at TEXT                      -- NULL until Telegram accepts the message
);

CREATE TABLE digest_items (
    digest_id INTEGER NOT NULL REFERENCES digests(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    news_id   INTEGER NOT NULL REFERENCES news(id),
    PRIMARY KEY (digest_id, position)
);

CREATE TABLE votes (
    news_id  INTEGER PRIMARY KEY REFERENCES news(id),
    vote     INTEGER NOT NULL CHECK (vote IN (-1, 1)),
    voted_at TEXT NOT NULL
);

CREATE INDEX ix_digests_sent_at ON digests(sent_at);
