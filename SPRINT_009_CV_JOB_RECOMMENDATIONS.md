# Sprint 009 — CV-based job recommendations

## Delivered
- Added explainable CV-to-vacancy relevance scoring without an AI API call.
- Added saved-CV selection to the job discovery filters.
- Added a relevance sort that ranks the strongest matches from a wider recent listing pool.
- Added score explanations for profession alignment, matched CV skills, and related role wording.
- Added tests for matching and empty-CV behaviour.
- Added deployment and scoring documentation.

## Deployment
No database migration or new environment variable is required. Deploy the updated application files and restart the web application. Existing saved CVs and job listings are used automatically.

## Validation
Python compilation, AST parsing, and isolated scoring smoke tests passed. Full Flask integration tests were not run in this environment because Flask is not installed here.
