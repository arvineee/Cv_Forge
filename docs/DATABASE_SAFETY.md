# CVForge database safety and recovery

This add-on installs database backup commands and a six-hour systemd timer. It does not drop tables, reset the database, or create a replacement empty database when the configured SQLite file is missing.

## Install

1. Make a copy of the project folder and database before changing anything.
2. Extract this ZIP into the CVForge project root (merge the included `app/` and `scripts/` folders).
3. From the project root, run:

   ```bash
   python install_database_safety.py
   python -m py_compile app/services/database_safety.py app/__init__.py
   ```

4. Activate the same virtual environment used by Gunicorn, then test a manual backup:

   ```bash
   flask --app run.py db-backup
   flask --app run.py db-backup-list
   ```

5. Install the automatic six-hour timer:

   ```bash
   bash scripts/install_backup_timer.sh
   ```

The timer stores backups in `../cvforge-backups` relative to the project directory and prunes backups older than 30 days. Change `DATABASE_BACKUP_DIR` in the systemd service if you want another location. Ensure that directory is writable by the CVForge service user.

## Commands

- `flask --app run.py db-backup` — create a timestamped backup. SQLite uses SQLite's online backup API and checks integrity. PostgreSQL uses `pg_dump`.
- `flask --app run.py db-backup-list` — list backups.
- `flask --app run.py db-backup-prune --keep-days 30` — remove older backups.
- `flask --app run.py db-restore /path/to/backup.sqlite3` — interactively restore a SQLite backup. It creates a safety copy of the current database first. Add `--yes` only when you intentionally want to skip the confirmation prompt.

PostgreSQL backups are created with `pg_dump`; this add-on intentionally does not automate destructive PostgreSQL restores. Use a reviewed `pg_restore` recovery procedure.

## Important recovery behaviour

If the SQLite database file is missing, `db-backup` fails with an explicit error instead of making a blank database. Stop Gunicorn, inspect `db-backup-list`, restore a known-good backup, then start the service and verify login, CV records, billing records and admin access.

## What this does not protect against

A backup stored on the same VPS can still be lost if the VPS or its disk is destroyed. For real disaster recovery, copy backups off-server (for example to a separate storage account or another server) and periodically test a restore. Keep `.env`, payment secrets and user uploads protected separately; this tool backs up the database only.

Never run `flask db downgrade`, delete the database, or run `db.create_all()` as a recovery shortcut unless you have a deliberate, reviewed recovery plan.
