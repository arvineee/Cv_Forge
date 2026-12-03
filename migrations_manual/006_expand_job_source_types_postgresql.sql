-- CVForge multi-format job source support (PostgreSQL)
ALTER TABLE job_feed_sources ADD COLUMN IF NOT EXISTS source_type VARCHAR(20) NOT NULL DEFAULT 'rss';
ALTER TABLE job_feed_sources ADD COLUMN IF NOT EXISTS profession VARCHAR(80);
ALTER TABLE job_feed_sources ADD COLUMN IF NOT EXISTS sync_interval_minutes INTEGER NOT NULL DEFAULT 60;
