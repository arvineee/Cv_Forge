# CVForge Job Discovery — operator setup

Sprint 007 adds an RSS/Atom vacancy catalogue. It does **not** scrape job-board pages, bypass access controls, or assume that a website offers a public feed. Only feeds you have permission to consume and display should be configured.

## What is included

- Authenticated `/career/jobs` search by keyword, profession, country, county/town, experience level and work arrangement, with newest/oldest sorting.
- Automatic profession, experience-level and remote/hybrid/on-site classification, with a backfill command for existing records. Labels are heuristic and should be treated as discovery aids, not employer-confirmed data.
- Vacancy cards with original publisher links, source attribution, save-to-Career-Workspace and CV matching shortcuts.
- RSS and Atom ingestion through `flask sync-job-feeds`.
- Cross-feed deduplication by normalized canonical vacancy URL (tracking parameters and fragments are removed).
- Explicit expiry support when a feed provides a structured deadline/expiry field. Missing items are only deactivated when an operator explicitly configures `complete_snapshot: true`; never enable this for paginated or partial feeds.
- Configurable HTTPS hostname allow-list, no redirects, a 2 MB response cap, 15-second read timeout and a 200-entry per-feed processing cap.
- No AI calls are made during feed sync. CV matching uses the existing Job Match workflow when the user chooses it.

## 1. Apply the database migration

Back up the production database first. Apply exactly one script matching the live database engine:

- PostgreSQL: `migrations_manual/002_create_job_opportunities_postgresql.sql`
- SQLite: `migrations_manual/002_create_job_opportunities_sqlite.sql`

For an existing Sprint 007/008 installation, also apply the new profession/expiry migration once:
- PostgreSQL: `migrations_manual/004_job_search_taxonomy_postgresql.sql`
- SQLite: `migrations_manual/004_job_search_taxonomy_sqlite.sql`

Do not run both database-engine variants. Back up the production database first. The base `job_opportunities` table must already exist before migration 004.

## 2. Configure sources on Ubuntu

Add these values to the existing production environment file (do not replace the file):

```dotenv
JOB_FEED_ALLOWED_DOMAINS=www.ajiraplex.com,jubajobs.com
JOB_FEEDS_JSON=[{"name":"AjiraPlex Kenya Jobs","url":"https://www.ajiraplex.com/partners/jobs/feed.rss?country=KE&limit=50&page=1&partner=cvforge&theme=teal&title=Jobs+in+Kenya","country":"Kenya","location":"Kenya","complete_snapshot":false},{"name":"JubaJobs Regional Jobs","url":"https://jubajobs.com/feed/jobs","country":"International","location":"Africa / International","complete_snapshot":false}]
```

The two sample feed URLs are published by their respective providers: AjiraPlex offers a Kenya-filtered RSS feed and documents that only published, approved, open vacancies are included; JubaJobs publishes a jobs RSS feed for partner websites. JubaJobs is a regional source, not Kenya-only, so it is labelled International in this example. See https://www.ajiraplex.com/partners/jobs and https://jubajobs.com/partners. Configure only feeds whose terms permit your intended use. `JOB_FEED_ALLOWED_DOMAINS` must list the feed hosts. Keep the domain list narrow. The feed URL must use HTTPS and redirects are rejected.

MyJobMag Kenya also documents summarized, detailed and aggregate RSS feeds at https://www.myjobmag.co.ke/feeds/. Copy the exact feed URL supplied by MyJobMag before adding it; do not guess an endpoint.

A source may be RSS or Atom. Feed entries should expose title, link, and description/summary/content. Author/creator is used as the employer label when available; otherwise the UI says “See original listing”. Do not assume every feed has company, salary, location, closing date or employment type fields.

## 3. Test manually before scheduling

From the project directory, with the production virtual environment activated:

```bash
flask sync-job-feeds
flask classify-job-listings
flask expire-job-listings
```

Run the sync once manually, inspect the reported counts and logs, then visit `https://cvforge.site/career/jobs` with a test account. Confirm original links, duplicates, text rendering and save-to-workspace behaviour.

## 4. Schedule on Ubuntu

After manual verification, add a cron entry for the actual Linux service user. Replace paths and service account placeholders with the values used by the VPS:

```cron
15 */4 * * * cd /srv/cvforge/current && /srv/cvforge/venv/bin/flask sync-job-feeds >> /var/log/cvforge/job-feed-sync.log 2>&1
30 3 * * * cd /srv/cvforge/current && /srv/cvforge/venv/bin/flask expire-job-listings >> /var/log/cvforge/job-feed-expiry.log 2>&1
```

Create the log directory with restricted permissions and configure log rotation. Do not run the command concurrently from multiple schedulers. The importer is idempotent for the same canonical listing URL. Run `flask classify-job-listings` after applying migration 004 to backfill the profession filters for older records. The expiry command only removes listings with an explicit parsed deadline; it does not guess expiry based on age.

## Security and editorial controls

- Configure only publisher-approved feeds and preserve source attribution/linking.
- Review publisher terms and applicable copyright/database rights before enabling a source.
- The importer fetches only allow-listed HTTPS feed hosts, rejects redirects, checks DNS answers are public IP addresses, and caps feed size.
- This is not a substitute for a managed egress firewall. For higher assurance, restrict outbound traffic from the worker to the approved feed hosts at the VPS/network layer.
- Imported vacancies can expire or be removed at the publisher. The listing page tells users to verify the original source; CVForge does not guarantee vacancy availability.
- No automatic email alerts are sent in this sprint.

## Rollback

Stop the cron entry first. Revert the application release. The new table can be left unused safely; drop it only after confirming no later release depends on it and after taking a fresh backup. No user application records are altered by this migration.
