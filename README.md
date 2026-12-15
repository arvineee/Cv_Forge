# CVForge AI

AI-powered CV and resume builder for job seekers worldwide (built in Kenya) — guided step-by-step CV wizard with inline AI writing help, CV parsing and AI revamp, ATS scoring, cover letter generation, PDF/DOCX export, public CV sharing, and card payments (Paystack) plus M-Pesa for customers in Kenya. Flask, deployed on a VPS at https://cvforge.site.

## Quick Setup

```bash
pip install -r requirements.txt
pip install intasend-python   # for M-Pesa / card payments
cp .env.example .env          # fill in your keys — see Environment Variables below

# Initialize DB and seed default data
flask db-init

# Apply migrations (required after pulling recent changes —
# new PageVisit table, new UserSettings/User columns, new
# PricingPlan.allow_public_link column)
flask db upgrade

# Create your admin account
flask create-admin

# Run
flask run
```

## Environment Variables

| Variable | Required for | Notes |
|---|---|---|
| `SECRET_KEY` | Everything | Flask session/CSRF signing |
| `SQLALCHEMY_DATABASE_URI` | Everything | Defaults to local SQLite |
| `GEMINI_API_KEY` | AI features | CV assist, revamp, ATS, AI Career Coach, support chat |
| `GEMINI_MODEL` | AI features | Verify against Google's current model list before deploying |
| `GEMINI_DAILY_LIMIT` / `GEMINI_FREE_USER_DAILY_LIMIT` | AI features | Platform-wide / fallback daily caps; paid plan limits come from `PricingPlan` |
| `INTASEND_SECRET_KEY` / `INTASEND_PUBLISHABLE_KEY` | Payments | From `sandbox.intasend.com` (testing) or `payment.intasend.com` (live) — these are **separate accounts**, not a toggle |
| `INTASEND_ENV` | Payments | `sandbox` or `production` — must match which dashboard your keys came from |
| `INTASEND_WEBHOOK_CHALLENGE` | Payments | Static string you set in the IntaSend webhook config — must match exactly |
| `MAIL_USERNAME` / `MAIL_PASSWORD` / `MAIL_DEFAULT_SENDER` | Email | Verification, password reset, Pro nudge emails. **SMTP is blocked on PythonAnywhere's free tier** — see Known Issues |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Google login | OAuth credentials |
| `UPLOAD_FOLDER` | CV uploads | Absolute or relative path for uploaded CV files |

## CLI Commands

| Command | Description |
|---|---|
| `flask db-init` | Create tables + seed plans & templates |
| `flask create-admin` | Create an admin user interactively |
| `flask create-user` | Create any user with options |
| `flask create-user --admin --plan pro` | Create pro admin non-interactively |
| `flask promote-admin user@email.com` | Grant admin to existing user |
| `flask set-plan user@email.com pro` | Set plan (slug must match an active `PricingPlan` row — see note below) |
| `flask set-plan user@email.com pro --days 365` | Set plan for 1 year |
| `flask reset-password user@email.com` | Reset a user's password |
| `flask list-users` | List all users |
| `flask list-users --plan pro` | Filter by plan |
| `flask list-users --admin-only` | List admins only |
| `flask seed-plans` | Seed default pricing plans |
| `flask seed-templates` | Seed 12 default CV templates |
| `flask stats` | Print platform stats |
| `flask send-nudges` | Email free-tier users an occasional Pro-upgrade reminder (capped, opt-out respected) — schedule daily via PythonAnywhere Tasks |
| `flask prune-visits` | Delete visitor-tracking rows older than 90 days |

> **Note on plan slugs:** there is currently no `"free"` plan row in the pricing table — the live catalog starts at `basic` (KES 50/month), then `pro`, then `premium`. New users still default to the string `"free"` on `User.plan` at signup, but since no plan row resolves for that slug, they simply have no active paid plan until they subscribe. Access to the dashboard and CV wizard is unrestricted either way — see **Pay-to-Download Model** below for what's actually gated.

## Admin Panel Routes

- `/admin/` — Dashboard
- `/admin/growth` — Founder growth dashboard: registration, CV activation, paid-customer conversion, and successful revenue grouped by currency
- `/admin/users` — User management (includes impersonate, audit-logged)
- `/admin/pricing` — Edit pricing plans (name, price, features, limits, and per-plan toggles for DOCX export, version history, AI Career Coach, and public CV sharing)
- `/admin/templates` — Manage CV templates (add/edit/enable/disable)
- `/admin/payments` — Payment history (M-Pesa + card)
- `/admin/visitors` — Site visitor tracking: page views, unique visitors, top pages, per-day breakdown
- `/admin/nudges` — Manually trigger the free-tier upgrade nudge email batch

## Key Features

- **Guided CV Wizard** — step-by-step, one section per page (personal info → summary → work experience → education → skills → certifications → review), with an inline "Enhance with AI" pass on the sections that benefit from it. This is now the default CV creation flow; the older single-page builder still exists underneath but isn't the primary entry point.
- **AI Revamp** (Gemini) — rewrites summary, work experience, and skills; preserves job titles and bullet structure rather than flattening to prose
- **AI Career Coach** (Premium) — at the wizard's review step, gives a direct, line-by-line critique of the finished CV: what's weak, what's missing, exactly how to fix it. Lower tiers see a rule-based (non-AI) gaps checklist at the same step instead, with an upgrade nudge.
- **Paid Career Tools** — CV creation/editing, CV uploads and revamps, AI writing, ATS checking, CV-to-job matching, cover letters, interview preparation, personalized job discovery, job alerts and the Career Workspace require an active paid plan. Server-side route gates reuse `User.has_paid_plan` and the configured plan limits. Free access is limited to browsing all public vacancy listings, viewing job details and following the employer's original application link. The public ATS landing page is informational; it does not run a free analysis.
- **Public CV Sharing** — a shareable, no-login-required public link per CV (`cv.toggle_public`), gated behind an active paid plan (`_plan_allows_public_link()` in `cv.py`) and further controllable per-tier via each plan's `allow_public_link` flag in `/admin/pricing`. The public CV page itself doubles as a growth funnel — real name/role in the page's meta description for link-preview cards, plus a plans CTA banner.
- **ATS Checker** — score a saved CV, or upload a file directly with no job description required for a general audit; add a job description for a targeted match analysis
- **Cover Letter Generator** — tone-adjustable, resume-aware
- **Export** — PDF and DOCX, both gated behind an active paid plan; DOCX is additionally restricted to plans with `allow_docx` set. DOCX generator has full section parity with PDF (certifications, achievements, languages, interests, awards, projects, publications, volunteer, references)
- **Payments** — M-Pesa (STK Push) via IntaSend; debit/credit cards via Paystack hosted checkout (see `PAYSTACK_SETUP.md`). Prices and charges are in KES; no multi-currency pricing. An IntaSend card route still exists in `billing.py` but is not linked from the pricing pages.
- **Email verification gate** — new email/password signups can't log in until they verify their email (`auth.login` blocks unverified users and offers a resend link via `auth.resend_verification`, which is email-based rather than login-gated so a stuck user can still request a new link). Google OAuth signups are pre-verified by Google and skip this gate.
- **AI Support Chat** — Gemini-powered, grounded in a static product-facts block so it won't invent pricing or features; rate-limited by IP since it's reachable without login
- **Admin visitor tracking** — lightweight page-view log with truncated IPs, not a full analytics replacement
- **Free-tier nudge emails** — capped, respects newsletter opt-out, run via scheduled CLI command

## Production deployment (VPS)

The production site runs on your VPS at **https://cvforge.site**. Keep the current VPS service layout, virtual environment, reverse proxy and process manager; do not copy PythonAnywhere deployment instructions into production. The application is designed to run as a Flask app behind Gunicorn and Nginx (or the equivalent reverse proxy already configured on the server).

Before deploying a release:

1. Back up the production database and the complete uploads directory.
2. Confirm the target Git commit and inspect the release diff.
3. Deploy application code without replacing `.env`, `instance/`, the production database, user uploads, or persistent payment settings.
4. Activate the existing virtual environment and install only the reviewed dependency changes from `requirements.txt`.
5. Run database migrations only when a release explicitly includes one. Sprint 006 adds no database schema changes.
6. Restart the existing Gunicorn/systemd service and verify `https://cvforge.site`, login, CV creation, ATS analysis, payments and webhooks.
7. Check Nginx/Gunicorn logs and keep the previous release available for rollback.

Set `SITE_URL=https://cvforge.site` in the VPS environment. Keep `SECRET_KEY`, payment credentials, Gemini credentials, SMTP credentials and OAuth secrets outside Git. Use HTTPS and ensure the reverse proxy forwards the original host and scheme correctly.

A generic VPS runbook is included in `VPS_DEPLOYMENT.md`. Paths and service names are intentionally placeholders: confirm the actual VPS configuration before running commands. No changes in this archive have been deployed to the live server.

## Payment methods on/off

Admin -> **Payment methods** switches Paystack and IntaSend on or off for *new* checkouts. Nothing is disconnected: keys, webhooks and callbacks stay live, so payments already in progress still confirm. The state is stored in `instance/payment_settings.json` (survives deploys, no migration). With IntaSend off and Paystack on, the pay button reads "card or M-Pesa" because Paystack's checkout also offers M-Pesa (enable it on the Paystack dashboard).

## Known Issues / Caveats

- **Email delivery depends on VPS/network configuration** — verify outbound SMTP access, provider credentials, SPF, DKIM and DMARC for `cvforge.site`; use an authenticated email API if outbound SMTP is restricted.
- **SQLite strips tzinfo on read-back**, even on `DateTime(timezone=True)` columns. The app's convention is naive UTC via `models.utcnow()` on write, and `models._make_aware()` before any comparison against a DB-read datetime. Follow this pattern for any new expiry/timestamp field, or you'll hit `TypeError: can't compare offset-naive and offset-aware datetimes`.
- **`with_for_update()` row locking in the webhook handler is a no-op on SQLite** — it only actually prevents concurrent double-processing on Postgres/MySQL. The `status == "active"` idempotency check still helps in the meantime.
- **IntaSend sandbox and live are separate accounts** (`sandbox.intasend.com` vs `payment.intasend.com`), not a dashboard toggle. Mismatched keys/env produce a confusing `authentication_failed: Invalid token for sandbox environment` error rather than a clear "wrong account" message — `IntaSendService` logs its resolved mode (`SANDBOX`/`LIVE`) on every init to make this easier to catch.
- **`GEMINI_MODEL`** — verify the configured model id is available to your Google AI project and region before deploying. The application uses Google's supported `google-genai` Python SDK.
- **Blueprint modules live under `app/routes/`** (e.g. `app/routes/cv.py`, `app/routes/dashboard.py`, `app/routes/auth.py`), not directly under `app/`. Cross-file imports between blueprints must use the full `app.routes.<module>` path — a plain `from app.cv import ...` will raise `ModuleNotFoundError` in production even though it may look fine locally depending on your `sys.path`.
- **No `"free"` plan row currently exists** in the pricing table (see CLI Commands note above) — don't assume `PricingPlan.query.filter_by(slug="free")` will resolve to anything.
- **`User.is_premium` only recognizes `"pro"`/`"premium"`**, not `"basic"` — a paying Basic subscriber is never `is_premium`. Anything gating a feature on "has the user paid at all" should use `_has_active_paid_plan()` in `cv.py`, not `is_premium`.

## Prior Audit Summary

An earlier pass fixed: unified AI service imports, missing `cv.restore_version` route, a broken `{% include %}`-in-comment template bug, missing-field crashes on public CV pages, XSS-safe cover letter rendering, timezone-aware usage counting, webhook HMAC verification, CSRF-protected admin impersonation, deprecated `.query.get()` calls, a redundant `is_pro` flag, explicit version ordering, an admin-editable `PricingPlan` model, and `BytesIO`-based cover letter downloads. Full CLI tooling (`create-user`, `seed-plans`, `seed-templates`, `stats`, etc.) and 12 seeded CV templates were also added in that pass.

A later pass added the guided CV wizard, AI Career Coach, per-plan public-link sharing, and shifted monetization to the paid career-tools model described above; fixed a missing CSRF token on the admin nudges form; and reworked the email-verification flow so unverified users can no longer log in at all (previously verification was optional after registration).



## International SEO / public site address

Set `SITE_URL` (for example `https://cvforgeai.com`) in the environment so canonical links, Open Graph URLs, the sitemap, `robots.txt` and JSON-LD always use your public domain, even when the site is also reachable on another host such as `cvforge.pythonanywhere.com`. If it is blank, the address of each incoming request is used.

Public marketing copy that is shared between a page and its structured data (FAQs, default title/description/keywords) lives in `app/services/site_content.py`. Sitemap pages and robots rules are in `app/routes/seo.py`.

## Deployment automation

The repository contains historical PythonAnywhere deployment helpers. They are not the production deployment path for `cvforge.site`. Do not run `scripts/pa_deploy.py` against the live VPS. Configure VPS-specific CI/CD only after confirming the server's deployment user, project directory, service unit, backup policy and rollback procedure.


## Sprint 003 — Activation and first-value tracking

The CV wizard now records a distinct `cv_completed` milestone when a user opens the review step with the minimum useful CV content present: a full name, at least one work or education entry, and at least one skill. This is a product activation milestone, not a guarantee that the CV is error-free or ready for every job application.

The first successful PDF/DOCX generation for a resume is recorded separately as `cv_first_download`; ordinary downloads continue to be recorded as `cv_download`. The dashboard includes a getting-started checklist that guides users from starting a CV to completing its core sections and downloading the file.

These events reuse `ActivityLog`; no database migration is required. The checklist focuses on the most recently updated CV. Follow-up marketing emails are intentionally not sent by this sprint.

## Sprint 004 — Career insights

The member dashboard includes a career-insights panel based on the user's own ATS report history. It displays the latest score, change from the previous report, missing keywords, improvement suggestions, and recent score history. Users can return to the ATS checker to run another job-specific analysis. No database migration is required. Missing keywords are prompts to review, not skills users should claim unless accurate.


## Sprint 006 — Job Match workspace

The Career Workspace now includes a private CV-to-job comparison flow at `/career/match`. A signed-in user selects one of their own saved CVs, enters optional role/company labels, and pastes a job description. The existing ATS analysis service returns a match estimate, ATS score, matched/missing keywords, potential skills gaps and recommendations. Each analysis is saved to the existing `JobMatch` model and appears in recent analysis history. A user can save an analysed opportunity into their existing Career Workspace application tracker.

The feature does not scrape job boards or claim that a score predicts an employer's decision. It does not add a database table or migration. Job descriptions are limited to 8,000 characters and analysis uses the existing ATS usage limit.


## Job Discovery (Sprint 007)

CVForge includes a public job board at `/career/jobs` and paid personalized discovery at `/career/jobs/personalized`. Listings are imported only from operator-configured RSS/Atom feeds; no HTML scraping or automatic third-party job-board integration is assumed. See `JOB_DISCOVERY_SETUP.md` for the database migration, Ubuntu cron setup, feed allow-list and editorial/security requirements.

Production deployment target: Ubuntu VPS at `https://cvforge.site`. See `VPS_DEPLOYMENT.md` and preserve the live environment file, database, uploads and persistent instance data during releases.


## Sprint 008: Personalised Job Alerts
See `SPRINT_008_JOB_ALERTS.md` for saved searches, migration and Ubuntu deployment steps.


## Career discovery and refreshed CV design studio

The public `/jobs` directory lets visitors browse all active vacancy listings and open job details without first creating an account. CV-to-job matching, CV creation, cover letters and interview practice are paid tools. The original employer application link remains available without a CVForge purchase. Job listings continue to depend on configured, approved RSS/Atom sources.

The `/templates/` gallery includes searchable designs with generated PDF previews. The template picker uses the same previews. `flask seed-templates` adds missing layouts and refreshes only known original default accent colours; administrator-customised colours are preserved. `python tools/build_thumbnails.py` regenerates the previews after a PDF layout change.

For online application portals, recommend a clean single-column design as the default. Two-column/sidebar designs remain available for users who prefer a more visual CV and for direct sharing with recruiters.
