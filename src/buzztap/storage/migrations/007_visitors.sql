-- People other than the owner who messaged the News bot.

CREATE TABLE visitors (
    user_id       INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    username      TEXT NOT NULL DEFAULT '',
    first_seen_at TEXT NOT NULL,
    notified_at   TEXT
);
