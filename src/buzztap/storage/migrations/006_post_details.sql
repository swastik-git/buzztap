-- Card key points and the article a draft was written from.

ALTER TABLE drafts ADD COLUMN card_points TEXT NOT NULL DEFAULT '[]';
ALTER TABLE drafts ADD COLUMN source_url TEXT NOT NULL DEFAULT '';
