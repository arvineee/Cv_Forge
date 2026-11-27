CREATE TABLE IF NOT EXISTS job_feed_sources (
  id SERIAL PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  url VARCHAR(1000) NOT NULL UNIQUE,
  country VARCHAR(80) NOT NULL DEFAULT 'Kenya',
  location VARCHAR(180),
  employment_type VARCHAR(60),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  last_synced_at TIMESTAMP WITHOUT TIME ZONE,
  last_status VARCHAR(20),
  last_message VARCHAR(300),
  last_entry_count INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_job_feed_sources_is_active ON job_feed_sources (is_active);
