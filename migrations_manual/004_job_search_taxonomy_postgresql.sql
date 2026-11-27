-- CVForge job search taxonomy and expiry fields (PostgreSQL)
ALTER TABLE job_opportunities ADD COLUMN IF NOT EXISTS profession VARCHAR(80) NOT NULL DEFAULT 'Other';
ALTER TABLE job_opportunities ADD COLUMN IF NOT EXISTS employment_level VARCHAR(60);
ALTER TABLE job_opportunities ADD COLUMN IF NOT EXISTS work_mode VARCHAR(30);
ALTER TABLE job_opportunities ADD COLUMN IF NOT EXISTS expires_at TIMESTAMP;
CREATE INDEX IF NOT EXISTS ix_job_opportunities_profession ON job_opportunities(profession);
CREATE INDEX IF NOT EXISTS ix_job_opportunities_expires_at ON job_opportunities(expires_at);
