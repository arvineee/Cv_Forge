# CVForge Project Review & Design Update

## Scope and design update

All 98 HTML templates were inventoried individually and checked for valid Jinja syntax. Their inheritance chain was traced to the shared public layout (`base.html`), workspace layout (`base_dashboard.html`), or CV wizard layout (`cv/_wizard_base.html`). The shared design system in `app/static/css/app.css` is now loaded globally after Tailwind, so the public site, account pages, CV builder, ATS workspace, career workspace, billing pages and admin screens receive the same design foundation.

### Visual system changes

- Activated the existing CVForge design system that was present but not linked by the main layout.
- Added DM Sans and Bricolage Grotesque typography with system-font fallbacks.
- Standardised the brand palette around deep navy, professional blue and restrained orange accents.
- Refined desktop and mobile workspace navigation, active states, page canvas and mobile navigation elevation.
- Added consistent table, form, focus, surface, responsive overflow and reduced-motion treatments.
- Updated theme colour and stylesheet cache versions.
- Preserved the existing page-specific layouts, forms, URLs, Jinja variables and route bindings.

## HTML template-by-template inventory

| # | Template | Layout / role |
|---:|---|---|
| 1 | `app/templates/_offer_banner.html` | `Included partial / component` |
| 2 | `app/templates/_payment_methods.html` | `Included partial / component` |
| 3 | `app/templates/_progress.html` | `Included partial / component` |
| 4 | `app/templates/_public_footer.html` | `Included partial / component` |
| 5 | `app/templates/_public_nav.html` | `Included partial / component` |
| 6 | `app/templates/about.html` | `base.html` |
| 7 | `app/templates/admin/broadcast.html` | `base_dashboard.html` |
| 8 | `app/templates/admin/claims.html` | `base_dashboard.html` |
| 9 | `app/templates/admin/conversion.html` | `base_dashboard.html` |
| 10 | `app/templates/admin/feedback.html` | `base_dashboard.html` |
| 11 | `app/templates/admin/growth.html` | `base_dashboard.html` |
| 12 | `app/templates/admin/index.html` | `base_dashboard.html` |
| 13 | `app/templates/admin/job_sources.html` | `base_dashboard.html` |
| 14 | `app/templates/admin/manual_plan.html` | `base_dashboard.html` |
| 15 | `app/templates/admin/nudges.html` | `base_dashboard.html` |
| 16 | `app/templates/admin/offer_form.html` | `base_dashboard.html` |
| 17 | `app/templates/admin/offers.html` | `base_dashboard.html` |
| 18 | `app/templates/admin/payment_methods.html` | `base_dashboard.html` |
| 19 | `app/templates/admin/payments.html` | `base_dashboard.html` |
| 20 | `app/templates/admin/pricing.html` | `base_dashboard.html` |
| 21 | `app/templates/admin/pricing_form.html` | `base_dashboard.html` |
| 22 | `app/templates/admin/template_form.html` | `base_dashboard.html` |
| 23 | `app/templates/admin/templates.html` | `base_dashboard.html` |
| 24 | `app/templates/admin/unit_economics.html` | `base_dashboard.html` |
| 25 | `app/templates/admin/users.html` | `base_dashboard.html` |
| 26 | `app/templates/admin/visitors.html` | `base_dashboard.html` |
| 27 | `app/templates/ats/_report_partial.html` | `Included partial / component` |
| 28 | `app/templates/ats/index.html` | `base_dashboard.html` |
| 29 | `app/templates/ats/report.html` | `base_dashboard.html` |
| 30 | `app/templates/auth/_shell.html` | `base.html` |
| 31 | `app/templates/auth/forgot_password.html` | `base.html` |
| 32 | `app/templates/auth/login.html` | `base.html` |
| 33 | `app/templates/auth/register.html` | `base.html` |
| 34 | `app/templates/auth/resend_verification.html` | `base.html` |
| 35 | `app/templates/auth/reset_password.html` | `base.html` |
| 36 | `app/templates/base.html` | `Standalone / included fragment` |
| 37 | `app/templates/base_dashboard.html` | `base.html` |
| 38 | `app/templates/billing/credits.html` | `base_dashboard.html` |
| 39 | `app/templates/billing/index.html` | `base_dashboard.html` |
| 40 | `app/templates/billing/payments.html` | `base_dashboard.html` |
| 41 | `app/templates/billing/plans.html` | `base.html` |
| 42 | `app/templates/billing/success.html` | `base_dashboard.html` |
| 43 | `app/templates/career/applications.html` | `base_dashboard.html` |
| 44 | `app/templates/career/insights.html` | `base_dashboard.html` |
| 45 | `app/templates/career/job_alerts.html` | `base_dashboard.html` |
| 46 | `app/templates/career/job_detail.html` | `base.html` |
| 47 | `app/templates/career/jobs.html` | `base_dashboard.html` |
| 48 | `app/templates/career/jobs_public.html` | `base.html` |
| 49 | `app/templates/career/match.html` | `base_dashboard.html` |
| 50 | `app/templates/cover_letter/list.html` | `base_dashboard.html` |
| 51 | `app/templates/cover_letter/new.html` | `base_dashboard.html` |
| 52 | `app/templates/cover_letter/view.html` | `base_dashboard.html` |
| 53 | `app/templates/cv/_template_picker.html` | `Included partial / component` |
| 54 | `app/templates/cv/_wizard_base.html` | `base_dashboard.html` |
| 55 | `app/templates/cv/builder.html` | `base_dashboard.html` |
| 56 | `app/templates/cv/fill_gaps.html` | `base_dashboard.html` |
| 57 | `app/templates/cv/list.html` | `base_dashboard.html` |
| 58 | `app/templates/cv/new.html` | `base_dashboard.html` |
| 59 | `app/templates/cv/public.html` | `base.html` |
| 60 | `app/templates/cv/revamp.html` | `base_dashboard.html` |
| 61 | `app/templates/cv/start.html` | `base_dashboard.html` |
| 62 | `app/templates/cv/upload.html` | `base_dashboard.html` |
| 63 | `app/templates/cv/versions.html` | `base_dashboard.html` |
| 64 | `app/templates/cv/wizard_awards.html` | `cv/_wizard_base.html` |
| 65 | `app/templates/cv/wizard_certifications.html` | `cv/_wizard_base.html` |
| 66 | `app/templates/cv/wizard_education.html` | `cv/_wizard_base.html` |
| 67 | `app/templates/cv/wizard_languages.html` | `cv/_wizard_base.html` |
| 68 | `app/templates/cv/wizard_personal_info.html` | `cv/_wizard_base.html` |
| 69 | `app/templates/cv/wizard_professional_summary.html` | `cv/_wizard_base.html` |
| 70 | `app/templates/cv/wizard_projects.html` | `cv/_wizard_base.html` |
| 71 | `app/templates/cv/wizard_references.html` | `cv/_wizard_base.html` |
| 72 | `app/templates/cv/wizard_review.html` | `cv/_wizard_base.html` |
| 73 | `app/templates/cv/wizard_skills.html` | `cv/_wizard_base.html` |
| 74 | `app/templates/cv/wizard_work_experience.html` | `cv/_wizard_base.html` |
| 75 | `app/templates/cv_examples/_footer.html` | `Included partial / component` |
| 76 | `app/templates/cv_examples/_header.html` | `Included partial / component` |
| 77 | `app/templates/cv_examples/detail.html` | `base.html` |
| 78 | `app/templates/cv_examples/index.html` | `base.html` |
| 79 | `app/templates/dashboard/index.html` | `base_dashboard.html` |
| 80 | `app/templates/dashboard/onboarding.html` | `base_dashboard.html` |
| 81 | `app/templates/dashboard/profile.html` | `base_dashboard.html` |
| 82 | `app/templates/errors/403.html` | `base.html` |
| 83 | `app/templates/errors/404.html` | `base.html` |
| 84 | `app/templates/errors/500.html` | `base.html` |
| 85 | `app/templates/feedback/_form.html` | `Included partial / component` |
| 86 | `app/templates/feedback/dashboard.html` | `base_dashboard.html` |
| 87 | `app/templates/feedback/public.html` | `base.html` |
| 88 | `app/templates/free_ats/page.html` | `base.html` |
| 89 | `app/templates/guide/_prompt.html` | `Included partial / component` |
| 90 | `app/templates/guide/index.html` | `base.html` |
| 91 | `app/templates/landing.html` | `base.html` |
| 92 | `app/templates/pricing.html` | `base.html` |
| 93 | `app/templates/privacy.html` | `base.html` |
| 94 | `app/templates/support/index.html` | `base.html` |
| 95 | `app/templates/templates_gallery/_grid.html` | `Included partial / component` |
| 96 | `app/templates/templates_gallery/index.html` | `base_dashboard.html` |
| 97 | `app/templates/templates_gallery/public.html` | `base.html` |
| 98 | `app/templates/terms.html` | `base.html` |

## Python source inventory

All Python source files in the application, route, service, script and test trees were syntax-compiled. Application behaviour and data models were intentionally preserved during this visual pass; no database migrations or payment/authentication logic were rewritten.

| # | Python file | Area |
|---:|---|---|
| 1 | `app/__init__.py` | Application core / scripts |
| 2 | `app/ai_service.py` | Application core / scripts |
| 3 | `app/cli.py` | Application core / scripts |
| 4 | `app/models.py` | Application core / scripts |
| 5 | `app/routes/__init__.py` | Routes |
| 6 | `app/routes/admin.py` | Routes |
| 7 | `app/routes/api.py` | Routes |
| 8 | `app/routes/ats.py` | Routes |
| 9 | `app/routes/auth.py` | Routes |
| 10 | `app/routes/billing.py` | Routes |
| 11 | `app/routes/cover_letter.py` | Routes |
| 12 | `app/routes/cv.py` | Routes |
| 13 | `app/routes/cv_examples.py` | Routes |
| 14 | `app/routes/dashboard.py` | Routes |
| 15 | `app/routes/feedback.py` | Routes |
| 16 | `app/routes/free_ats.py` | Routes |
| 17 | `app/routes/guide.py` | Routes |
| 18 | `app/routes/main.py` | Routes |
| 19 | `app/routes/seo.py` | Routes |
| 20 | `app/routes/support.py` | Routes |
| 21 | `app/routes/templates_gallery.py` | Routes |
| 22 | `app/routes/webhooks.py` | Routes |
| 23 | `app/services/__init__.py` | Services |
| 24 | `app/services/acquisition_tracking.py` | Services |
| 25 | `app/services/ai_credits.py` | Services |
| 26 | `app/services/ats_lite.py` | Services |
| 27 | `app/services/conversion_tracking.py` | Services |
| 28 | `app/services/cv_diff.py` | Services |
| 29 | `app/services/cv_examples.py` | Services |
| 30 | `app/services/cv_parser.py` | Services |
| 31 | `app/services/cv_preview.py` | Services |
| 32 | `app/services/docx_service.py` | Services |
| 33 | `app/services/email_service.py` | Services |
| 34 | `app/services/entitlements.py` | Services |
| 35 | `app/services/growth_analytics.py` | Services |
| 36 | `app/services/intasend_service.py` | Services |
| 37 | `app/services/job_alerts.py` | Services |
| 38 | `app/services/job_discovery.py` | Services |
| 39 | `app/services/job_relevance.py` | Services |
| 40 | `app/services/job_taxonomy.py` | Services |
| 41 | `app/services/manual_content.py` | Services |
| 42 | `app/services/manual_mailing.py` | Services |
| 43 | `app/services/manual_pdf.py` | Services |
| 44 | `app/services/nudge_service.py` | Services |
| 45 | `app/services/payment_integrity.py` | Services |
| 46 | `app/services/payment_settings.py` | Services |
| 47 | `app/services/paystack_service.py` | Services |
| 48 | `app/services/pdf_service.py` | Services |
| 49 | `app/services/photo_service.py` | Services |
| 50 | `app/services/pricing.py` | Services |
| 51 | `app/services/section_intelligence.py` | Services |
| 52 | `app/services/site_content.py` | Services |
| 53 | `app/services/storage.py` | Services |
| 54 | `app/services/template_catalog.py` | Services |
| 55 | `app/services/unit_economics.py` | Services |
| 56 | `app/services/upload_validation.py` | Services |
| 57 | `app/services/visitor_tracking.py` | Services |
| 58 | `config.py` | Configuration / entry point |
| 59 | `run.py` | Configuration / entry point |
| 60 | `scripts/pa_deploy.py` | Application core / scripts |
| 61 | `tests/__init__.py` | Tests |
| 62 | `tests/_load.py` | Tests |
| 63 | `tests/test_admin_features.py` | Tests |
| 64 | `tests/test_app_smoke.py` | Tests |
| 65 | `tests/test_ats_lite.py` | Tests |
| 66 | `tests/test_config_defaults.py` | Tests |
| 67 | `tests/test_cv_diff.py` | Tests |
| 68 | `tests/test_cv_examples.py` | Tests |
| 69 | `tests/test_deploy_protection.py` | Tests |
| 70 | `tests/test_docx_layouts.py` | Tests |
| 71 | `tests/test_free_ats_page.py` | Tests |
| 72 | `tests/test_international.py` | Tests |
| 73 | `tests/test_job_relevance.py` | Tests |
| 74 | `tests/test_job_sources_and_shell.py` | Tests |
| 75 | `tests/test_job_taxonomy.py` | Tests |
| 76 | `tests/test_layout_templates.py` | Tests |
| 77 | `tests/test_manual.py` | Tests |
| 78 | `tests/test_offers_app.py` | Tests |
| 79 | `tests/test_offers_logic.py` | Tests |
| 80 | `tests/test_payment_settings.py` | Tests |
| 81 | `tests/test_photo_service.py` | Tests |
| 82 | `tests/test_progress_browser.py` | Tests |
| 83 | `tests/test_revamp_validation.py` | Tests |
| 84 | `tests/test_review_fixes.py` | Tests |
| 85 | `tests/test_seo_keywords.py` | Tests |
| 86 | `tests/test_sprint003_conversion.py` | Tests |
| 87 | `tests/test_sprint005_payment_app.py` | Tests |
| 88 | `tests/test_sprint005_payment_integrity.py` | Tests |
| 89 | `tests/test_sprint006_growth.py` | Tests |
| 90 | `tests/test_sprint007_unit_economics.py` | Tests |
| 91 | `tests/test_templates.py` | Tests |
| 92 | `tests/test_upload_validation.py` | Tests |

## Validation

- `python -m compileall -q app config.py run.py scripts` — passed.
- `python -m unittest tests.test_templates tests.test_layout_templates -v` — 10 tests passed, including Jinja parsing for every HTML template and PDF layout/preview checks.
- Full pytest collection could not run in this environment because Flask is not installed and outbound package installation is unavailable. This is an environment limitation, not a reported application test failure.

## Release hygiene

The release ZIP excludes local `.env` credentials, the local SQLite database, Git history, Python bytecode/cache directories, editor swap files, backup copies and the unrelated `clinic_debt` directory. `.env.example`, migrations, tests, documentation and deployment files are retained.

## Deployment note

Upload and extract this archive over the existing source tree, but do not overwrite production `.env` values, database files, uploaded user documents or existing migration history. Restart the application service after deployment and verify the landing page, sign-in, dashboard, CV builder, ATS, job search and billing screens.
