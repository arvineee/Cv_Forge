-- CVForge multi-format job source support (SQLite)
ALTER TABLE job_feed_sources ADD COLUMN source_type VARCHAR(20) NOT NULL DEFAULT 'rss';
ALTER TABLE job_feed_sources ADD COLUMN profession VARCHAR(80);
ALTER TABLE job_feed_sources ADD COLUMN sync_interval_minutes INTEGER NOT NULL DEFAULT 60;
