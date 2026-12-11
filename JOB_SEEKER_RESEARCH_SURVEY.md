# CVForge Job Seeker Research Survey

## Public URL
- `/research/job-seeker-survey`
- Thank-you page: `/research/job-seeker-survey/thanks`

The survey is public and does not require an account. Authenticated respondents are associated with their account and limited to one response. Anonymous browsers are protected against repeat submissions with a session flag; clearing cookies can bypass that browser-level limit.

## Admin
- Open Admin → Job seeker research survey (`/admin/research-survey`).
- Share the public URL through WhatsApp, Facebook, LinkedIn and community groups.
- Channel links carry a `source` query parameter for basic distribution attribution.
- Email invitations are sent only to active, verified registered users whose existing `email_newsletter` preference is enabled.
- The admin dashboard shows response totals and basic summaries and provides a CSV export.

## Database migration
Run the normal Flask-Migrate upgrade after deploying:

```bash
flask db upgrade
```

Migration: `1a2b3c4d5e6f_survey_responses.py`.

## Privacy and consent
- The survey requires explicit research consent and records the consent timestamp.
- Marketing opt-in is a separate, optional checkbox.
- Contact details are optional and retained only when the respondent volunteers for follow-up.
- Do not treat survey completion as permission for marketing.
- CSV exports include contact details and must be stored and shared securely.
- The survey does not persist respondents' full IP addresses.

## External communities
The app prepares share links and invitation copy. It does not automatically post into WhatsApp/Facebook/LinkedIn groups; an administrator shares the link in communities where they are allowed to post. Do not upload or email scraped or unconsented contact lists.
