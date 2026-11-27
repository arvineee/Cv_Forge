# Admin-managed RSS/Atom job sources

Admins can manage job feeds at **Admin Panel → Job Sources** (`/admin/job-sources`). Add an HTTPS RSS or Atom URL, set its country/location and optional employment type, then use Test & Add. The feed is checked before saving; the optional force-save checkbox is for a feed URL you have independently verified when the initial check is temporarily unavailable.

- **Sync all now** imports from every active source.
- **Test** checks a source without importing its listings.
- **Pause/Resume** controls whether scheduled syncs fetch it.
- **Remove** stops future syncs and deactivates listings imported from that source.
- Scheduled imports continue through `flask sync-job-feeds`; keep the existing server timer/scheduler enabled.

The importer accepts HTTPS feeds only, rejects private/non-public DNS destinations, does not follow redirects, and limits feed responses to 2 MB and 200 entries per sync. Review publisher terms and preserve original listing attribution.

## Database migration

For an existing SQLite deployment, back up the database and apply `migrations_manual/005_admin_job_feed_sources_sqlite.sql`. For PostgreSQL, use `migrations_manual/005_admin_job_feed_sources_postgresql.sql`. Fresh installs using `db.create_all()` create the table automatically.

Legacy `JOB_FEEDS_JSON` feeds remain supported. Use **Import into Job sources** to move them into the admin-managed list, then remove the legacy feed variables only after confirming the imported sources work.
