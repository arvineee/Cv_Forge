-- CVForge job search taxonomy and expiry fields (SQLite)
-- Run this migration once against the existing CVForge database.
ALTER TABLE job_opportunities ADD COLUMN profession VARCHAR(80) NOT NULL DEFAULT 'Other';
ALTER TABLE job_opportunities ADD COLUMN employment_level VARCHAR(60);
ALTER TABLE job_opportunities ADD COLUMN work_mode VARCHAR(30);
ALTER TABLE job_opportunities ADD COLUMN expires_at DATETIME;
CREATE INDEX IF NOT EXISTS ix_job_opportunities_profession ON job_opportunities(profession);
CREATE INDEX IF NOT EXISTS ix_job_opportunities_expires_at ON job_opportunities(expires_at);
