# CVForge Job Intelligence Network

## Supported collection methods
- **RSS / Atom XML**: conventional job-board feeds.
- **JSON**: JSON arrays or common `jobs`, `data`, `results`, `items`, `vacancies`, or `records` envelopes.
- **Career pages (HTML)**: Schema.org `JobPosting` JSON-LD embedded in employer career pages.

HTML collection intentionally relies on structured JobPosting metadata. A generic HTML page without structured job records is not safely or reliably interpreted as a vacancy feed. Prefer an official feed/API or obtain permission before adding a source.

## Admin setup
Open Admin → Job Sources and add the source URL, collection method, country, location, profession and sync interval. URLs must be HTTPS, resolve to public IP addresses, and must not redirect. This protects the application from SSRF and unsafe internal-network requests.

## Scheduled collection
The existing `flask sync-job-feeds` command remains the scheduled entry point. Each source's configured sync interval is respected. The admin **Sync all now** action forces a manual refresh.

## Existing database upgrade
Back up the database, then apply the matching SQL migration:
- SQLite: `migrations_manual/006_expand_job_source_types_sqlite.sql`
- PostgreSQL: `migrations_manual/006_expand_job_source_types_postgresql.sql`

Existing RSS sources are retained and default to `source_type='rss'`. No job listings, users, or alert preferences are deleted.

## Notes
- Job records continue to be normalized into `JobOpportunity`.
- Existing profession classification, duplicate detection, expiry handling and job-alert delivery remain in use.
- JSON field names supported include `title/name/job_title`, `url/link/apply_url/application_url`, `description/summary/content/job_description`, company/employer fields, publication dates, expiry dates and location.
- For best quality, prefer official employer feeds or APIs and use the original application URL.
