"""
CVForge AI - CLI Commands

Registered as Flask CLI commands so they can be scheduled via
PythonAnywhere's "Scheduled Tasks" (Tasks tab), which runs arbitrary
shell commands on a cron-like schedule. Example scheduled task command:

    cd /home/CvForge/Cv_Forge && venv/bin/flask send-nudges

Run daily. It's intentionally NOT run automatically on every request or
on app startup — nudge emails should be deliberate and scheduled, not
triggered by page traffic.

DEPENDS ON EMAIL ACTUALLY WORKING. If you're still on PythonAnywhere's
free tier (SMTP blocked) this will fail silently per-user (logged, not
crashing) until that's resolved — see email_service.py.
"""
import click
from flask.cli import with_appcontext


@click.command("send-nudges")
@with_appcontext
def send_nudges():
    """
    Email free-tier users an occasional reminder of what Pro unlocks.
    Cadence rules (deliberately conservative — this should never feel
    like spam) now live in app/services/nudge_service.py, shared with
    the "Send reminders now" button in the admin panel:
      - Only users on the free plan
      - Only users registered more than 3 days ago (give them a chance
        to actually use the free tier first)
      - Only users who haven't been nudged in the last 7 days
      - Capped at 4 nudges total, ever, per user — after that, silence
      - Respects UserSettings.email_newsletter opt-out
    """
    from app.services.nudge_service import send_pro_upgrade_nudges

    result = send_pro_upgrade_nudges()
    click.echo(
        f"Nudges: sent={result['sent']} failed={result['failed']} "
        f"(of {result['total']} candidates)"
    )


@click.command("prune-visits")
@with_appcontext
def prune_visits():
    """Delete page-visit rows older than the retention window (default 90 days)."""
    from app.services.visitor_tracking import prune_old_visits
    deleted = prune_old_visits()
    click.echo(f"Pruned {deleted} old page-visit rows.")


@click.command("send-manual-email")
@click.option("--limit", default=200, show_default=True, help="Max emails in this run.")
@click.option("--only", "only_email", default=None, help="Send to this one user only (for a test).")
@click.option("--dry-run", is_flag=True, help="Count who would be emailed; send nothing.")
@with_appcontext
def send_manual_email_cmd(limit, only_email, dry_run):
    """Email existing users a link to the user manual (once per user)."""
    from app.services.manual_mailing import send_manual_emails
    r = send_manual_emails(limit=limit, only_email=only_email, dry_run=dry_run)
    label = "Would send" if dry_run else "Manual emails"
    click.echo(f"{label}: total={r['total']} sent={r['sent']} failed={r['failed']} skipped={r['skipped']}")



@click.command("classify-job-listings")
@with_appcontext
def classify_job_listings_cmd():
    """Backfill profession, experience level and work mode for imported jobs."""
    from app.models import db, JobOpportunity
    from app.services.job_taxonomy import classify_profession, classify_level, classify_work_mode
    updated = 0
    for job in JobOpportunity.query.all():
        job.profession = classify_profession(job.title, job.description, job.profession or "")
        job.employment_level = classify_level(job.title, job.description)
        job.work_mode = classify_work_mode(job.title, job.description)
        updated += 1
    db.session.commit()
    click.echo(f"Classified {updated} job listings.")


@click.command("expire-job-listings")
@with_appcontext
def expire_job_listings_cmd():
    """Deactivate listings whose explicit application deadline has passed."""
    from datetime import datetime
    from app.models import db, JobOpportunity
    count = JobOpportunity.query.filter_by(is_active=True).filter(
        JobOpportunity.expires_at.isnot(None), JobOpportunity.expires_at < datetime.utcnow()
    ).update({JobOpportunity.is_active: False}, synchronize_session=False)
    db.session.commit()
    click.echo(f"Deactivated {count} expired vacancies.")

@click.command("send-cv-reminders")
@click.option("--dry-run", is_flag=True, help="Show eligible reminders without sending emails.")
@click.option("--limit", default=200, show_default=True, help="Maximum reminders evaluated.")
@with_appcontext
def send_cv_reminders_cmd(dry_run, limit):
    """Send 24-hour and 72-hour reminders for unfinished CVs."""
    from app.services.conversion_tracking import send_abandoned_cv_reminders
    result = send_abandoned_cv_reminders(dry_run=dry_run, limit=limit)
    click.echo(
        "CV reminders: " + ", ".join(f"{key}={value}" for key, value in result.items())
    )


def register_cli(app):
    app.cli.add_command(send_manual_email_cmd)
    app.cli.add_command(send_nudges)
    app.cli.add_command(send_cv_reminders_cmd)
    app.cli.add_command(prune_visits)
    app.cli.add_command(sync_job_feeds_cmd)
    app.cli.add_command(process_job_alerts_cmd)
    app.cli.add_command(classify_job_listings_cmd)
    app.cli.add_command(expire_job_listings_cmd)




@click.command("sync-job-feeds")
@click.option(
    "--limit",
    default=40,
    show_default=True,
    type=click.IntRange(min=1),
    help="Maximum number of feeds to process in this run.",
)
@with_appcontext
def sync_job_feeds_cmd(limit):
    """Import a batch of vacancies from approved RSS/Atom feeds."""
    from app.services.job_discovery import sync_job_feeds
    result = sync_job_feeds(limit=limit)
    click.echo("Job feeds: " + ", ".join(f"{key}={value}" for key, value in result.items()))


@click.command("process-job-alerts")
@click.option("--dry-run", is_flag=True, help="Show matches without creating notifications.")
@click.option("--limit", default=500, show_default=True, help="Maximum listings evaluated per saved alert.")
@with_appcontext
def process_job_alerts_cmd(dry_run, limit):
    """Create idempotent in-app notifications for newly matching vacancies."""
    from app.services.job_alerts import process_job_alerts
    result = process_job_alerts(dry_run=dry_run, limit=limit)
    click.echo("Job alerts: " + ", ".join(f"{key}={value}" for key, value in result.items()))
