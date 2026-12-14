"""CVForge database backup, integrity-check and SQLite restore commands.

Backups are stored outside the application/repository by default.
SQLite uses its online backup API so a live database can be copied safely.
PostgreSQL backups use pg_dump; restore is deliberately manual for safety.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy.engine import make_url


def _backup_dir() -> Path:
    configured = current_app.config.get("DATABASE_BACKUP_DIR") or os.environ.get("DATABASE_BACKUP_DIR")
    if configured:
        path = Path(configured).expanduser()
    else:
        path = Path(current_app.instance_path) / "database_backups"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _database_url():
    from app.models import db
    return db.engine.url


def _sqlite_path(url) -> Path:
    raw = url.database
    if not raw or raw == ":memory:":
        raise click.ClickException("SQLite database path is not a persistent file.")
    path = Path(raw)
    if not path.is_absolute():
        # Flask-SQLAlchemy resolves relative sqlite paths against instance_path.
        path = Path(current_app.instance_path) / path
    return path.resolve()


def _make_backup() -> Path:
    url = _database_url()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target_dir = _backup_dir()
    if url.get_backend_name() == "sqlite":
        source = _sqlite_path(url)
        if not source.is_file():
            raise click.ClickException(
                f"Database file is missing: {source}. No empty database was created. "
                "Check backups and restore deliberately before starting the service."
            )
        target = target_dir / f"cvforge-{stamp}.sqlite3"
        src_conn = sqlite3.connect(str(source), timeout=30)
        dst_conn = sqlite3.connect(str(target))
        try:
            src_conn.backup(dst_conn)
            result = dst_conn.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise click.ClickException(f"Backup integrity check failed: {result}")
        finally:
            dst_conn.close()
            src_conn.close()
        return target

    if url.get_backend_name() in {"postgresql", "postgres"}:
        target = target_dir / f"cvforge-{stamp}.dump"
        env = os.environ.copy()
        if url.password:
            env["PGPASSWORD"] = url.password

        command = [
            "pg_dump",
            "--host", url.host or "127.0.0.1",
            "--port", str(url.port or 5432),
            "--username", url.username or "",
            "--dbname", url.database,
            "--format=custom",
            "--no-owner",
            "--file", str(target),
        ]

        proc = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
        )
        env.pop("PGPASSWORD", None)
        if proc.returncode:
            target.unlink(missing_ok=True)
            raise click.ClickException("pg_dump failed: " + (proc.stderr.strip() or "unknown error"))
        return target

    raise click.ClickException(f"Automatic backups are not configured for database type: {url.get_backend_name()}")


def register_database_safety_cli(app):
    @app.cli.command("db-backup")
    @with_appcontext
    def db_backup():
        """Create and verify a timestamped database backup."""
        target = _make_backup()
        click.secho(f"Backup created and verified: {target}", fg="green")

    @app.cli.command("db-backup-list")
    @with_appcontext
    def db_backup_list():
        """List available CVForge database backups."""
        files = sorted(_backup_dir().glob("cvforge-*"), reverse=True)
        if not files:
            click.echo("No backups found.")
            return
        for item in files:
            click.echo(f"{item.name}\t{item.stat().st_size} bytes")

    @app.cli.command("db-backup-prune")
    @click.option("--keep-days", default=30, show_default=True, type=click.IntRange(min=1))
    @with_appcontext
    def db_backup_prune(keep_days):
        """Delete backups older than the retention window."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
        removed = 0
        for item in _backup_dir().glob("cvforge-*"):
            modified = datetime.fromtimestamp(item.stat().st_mtime, timezone.utc)
            if modified < cutoff and item.is_file():
                item.unlink()
                removed += 1
        click.echo(f"Removed {removed} backup(s); retained the last {keep_days} days.")

    @app.cli.command("db-restore")
    @click.argument("backup_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--yes", is_flag=True, help="Confirm replacement of the current SQLite database.")
    @with_appcontext
    def db_restore(backup_file, yes):
        """Restore a SQLite backup. Creates a safety copy before replacement."""
        url = _database_url()
        if url.get_backend_name() != "sqlite":
            raise click.ClickException("This restore command is SQLite-only. For PostgreSQL, use pg_restore after a DBA-reviewed recovery plan.")
        if backup_file.suffix not in {".sqlite3", ".db"}:
            raise click.ClickException("Choose a .sqlite3 or .db backup file.")
        check = sqlite3.connect(f"file:{backup_file.resolve()}?mode=ro", uri=True)
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise click.ClickException(f"Selected backup failed integrity check: {result}")
        finally:
            check.close()
        destination = _sqlite_path(url)
        if not yes:
            click.confirm(f"Replace {destination} with {backup_file.resolve()}? A safety backup will be made first", abort=True)
        if destination.exists():
            safety = _make_backup()
            click.echo(f"Current database safety copy: {safety}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_name(destination.name + ".restore-tmp")
        shutil.copy2(backup_file, temp)
        verify = sqlite3.connect(str(temp))
        try:
            result = verify.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise click.ClickException(f"Restored copy failed integrity check: {result}")
        finally:
            verify.close()
        os.replace(temp, destination)
        click.secho(f"Database restored: {destination}. Restart the CVForge service.", fg="green")
