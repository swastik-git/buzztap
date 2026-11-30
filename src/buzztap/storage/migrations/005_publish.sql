-- Publishing safety (Phase 4): remember the Instagram container before publishing it.

ALTER TABLE posts ADD COLUMN container_id TEXT;

-- At most one live post per draft and platform, whatever the application does.
CREATE UNIQUE INDEX ux_posts_live ON posts(draft_id, platform) WHERE status != 'FAILED';
