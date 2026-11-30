-- Extra draft fields for the card subtitle and preview warnings (Phase 3).

ALTER TABLE drafts ADD COLUMN card_sub TEXT NOT NULL DEFAULT '';
ALTER TABLE drafts ADD COLUMN warnings TEXT NOT NULL DEFAULT '[]';

CREATE INDEX ix_drafts_news ON drafts(news_id);
