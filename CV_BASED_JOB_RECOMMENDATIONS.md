# CV-based job recommendations

The `/career/jobs` page can compare vacancies with a user's saved CV without calling an AI provider or consuming AI credits.

## How to use

1. Sign in and create or update a CV with an accurate job title, skills, work history, education and certifications.
2. Open **Find opportunities**.
3. Select the CV to use in the new CV matching selector.
4. Choose **Best CV match first** to rank the available listings, or keep newest/oldest sorting to see scores without changing the date order.

## Scoring signals

The explainable 0–100 relevance estimate combines profession alignment, skills and keyword overlap, job-title wording, work-experience evidence, and education/certification wording. The card displays a short explanation of the evidence it found.

The score is not an AI assessment, ATS score, hiring probability, guarantee of eligibility, or prediction of an employer's decision. Missing words do not prove missing competence. Users should only add skills or experience to a CV when they can substantiate them.

## Technical notes

- Matching is performed locally in the Flask application from structured CV fields and the vacancy title/description.
- It does not send CV content to a third-party AI provider.
- It does not persist extra CV-derived profiles or scores in the database.
- For relevance sorting, the route scores up to 250 active matching listings and displays the top 60.
- No schema migration or new environment variable is required.
