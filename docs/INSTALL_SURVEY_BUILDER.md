# CVForge Survey Builder installation

This ZIP is a code overlay for the CVForge source paths reviewed for `arvineee/Cv_Forge`. Back up your project and database first.

## Install
1. Copy `install_survey_builder.py` and the included `app/` directory into your CVForge project root, preserving paths.
2. Activate your project's virtual environment.
3. Run from the project root:

```bash
python install_survey_builder.py
```

4. Review the changes with `git diff`.

## Database migration
With the production environment/configuration loaded, run:

```bash
flask db migrate -m "add admin survey question builder"
flask db upgrade
```

Inspect the generated migration first. It should create only `survey_questions`. Do not drop or recreate your database.

## Use
Open Admin → Research Survey → Manage questions (`/admin/research-survey/questions`). The first visit copies the existing questions into the new table. You can add, edit, reorder, hide/publish and delete questions. Questions with existing answers are archived instead of physically deleted.

Supported types: short text, long text, single choice, multiple choice, dropdown, rating 1–5 and yes/no. The public survey reads active database questions.

This overlay is based on the reviewed repository snapshot. If your VPS source differs or the installer cannot find a marker, stop and inspect before deploying.
