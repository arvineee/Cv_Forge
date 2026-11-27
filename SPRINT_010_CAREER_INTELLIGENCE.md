# Sprint 010 — Career Intelligence Dashboard

## Added

- New authenticated page at `/career/insights`.
- Added Career Insights navigation entry in the dashboard sidebar.
- CV selector uses only the signed-in user's saved CVs.
- Top vacancy recommendations reuse the existing explainable CV-to-job relevance scorer.
- Recommendations exclude listings already saved in the user's Career Workspace and exclude explicitly expired vacancies.
- Application overview shows tracked opportunities, submitted applications, interview/offer response rate, and active alerts.
- Upcoming application deadlines and interview dates are surfaced from the user's own application records.
- Recurring missing keywords are consolidated from recent job-match and ATS analyses for the selected CV.
- Empty states guide users to create a CV, run an ATS check, or broaden their search.

## Data and privacy

- No new database tables or columns; no migration required.
- No additional AI calls or AI credits are consumed.
- CV matching uses the existing local heuristic scoring service.
- All application, alert, CV and analysis queries are scoped to the authenticated user.
- Scores are described as relevance estimates, not hiring probabilities or guaranteed ATS outcomes.

## Deployment

Deploy the updated application files. No database migration is required. The page is available from the new **Career Insights** item in the dashboard sidebar, or directly at `/career/insights`.

## Validation

- Python `compileall` passed.
- Jinja template parse passed.
- Full pytest collection could not run in the build environment because Flask is not installed (`ModuleNotFoundError: No module named 'flask'`). Run the project's full test suite in its normal virtual environment before production deployment.
