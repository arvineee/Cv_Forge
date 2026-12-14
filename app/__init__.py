"""
CVForge AI - Application Factory
Includes Flask-WTF CSRF protection, IP-based rate limiting (see routes/auth.py),
errorhandler for 403/404/500, and CLI commands for admin management.
"""
import click
from flask import Flask, render_template, abort, request
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_migrate import Migrate

from app.models import db, User, Profile, UserSettings, PricingPlan, Template

login_manager = LoginManager()
csrf = CSRFProtect()
migrate = Migrate()


def create_app(config_object=None):
    app = Flask(__name__)

    # ── Config ────────────────────────────────────────────────────
    if config_object:
        app.config.from_object(config_object)
    else:
        from config import Config
        app.config.from_object(Config)

    # ── Proxy fix for PythonAnywhere ──────────────────────────────
    # PA sits behind nginx — trust X-Forwarded-For and X-Forwarded-Proto
    # so sessions, CSRF, and url_for() all behave correctly
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # ── Extensions ────────────────────────────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "error"

    # ── Blueprints ────────────────────────────────────────────────
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.cv import cv_bp
    from app.routes.cover_letter import cover_letter_bp
    from app.routes.ats import ats_bp
    from app.routes.billing import billing_bp
    from app.routes.admin import admin_bp
    from app.routes import survey_builder_admin
    from app.routes.webhooks import webhooks_bp
    from app.routes.templates_gallery import templates_gallery_bp
    from app.routes.api import api_bp
    from app.routes.support import support_bp
    from app.routes.seo import seo_bp
    from app.routes.feedback import feedback_bp
    from app.routes.survey import survey_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(cv_bp, url_prefix="/cv")
    app.register_blueprint(cover_letter_bp, url_prefix="/cover-letter")
    app.register_blueprint(ats_bp, url_prefix="/ats")
    app.register_blueprint(billing_bp, url_prefix="/billing")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(webhooks_bp, url_prefix="/webhooks")
    # FIX: CSRFProtect (initialized above) protects ALL POST routes by
    # default, including this one. But /webhooks/lipana receives POSTs from
    # Lipana's servers, not from a browser session — it will never carry a
    # CSRF token. Without this exemption, real payment webhooks were very
    # likely being rejected with 400 Bad Request, and subscriptions would
    # never activate. HMAC signature verification (already implemented in
    # webhooks.py) is the correct auth mechanism for this endpoint instead.
    csrf.exempt(webhooks_bp)
    app.register_blueprint(templates_gallery_bp, url_prefix="/templates")
    app.register_blueprint(api_bp, url_prefix="/api/v1")
    app.register_blueprint(support_bp)
    app.register_blueprint(seo_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(survey_bp)
    from app.routes.guide import guide_bp
    app.register_blueprint(guide_bp)
    from app.routes.cv_examples import cv_examples_bp
    app.register_blueprint(cv_examples_bp, url_prefix="/cv-examples")
    from app.routes.opportunities import opportunities_bp
    from app.routes.free_ats import free_ats_bp
    app.register_blueprint(free_ats_bp)
    app.register_blueprint(opportunities_bp)

    # ── Visitor tracking ─────────────────────────────────────────
    from app.services.visitor_tracking import register_visitor_tracking
    register_visitor_tracking(app)

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
            )

        # Report-only CSP is opt-in until the deployment's real third-party
        # integrations have been verified. This lets operators collect browser
        # violations without risking checkout, OAuth, AI or support widgets.
        csp_report_only = app.config.get("CONTENT_SECURITY_POLICY_REPORT_ONLY")
        if csp_report_only:
            response.headers.setdefault("Content-Security-Policy-Report-Only", csp_report_only)

        # Cache only Flask-served static assets. Dynamic HTML, account pages,
        # payment flows and generated documents retain their existing policy.
        if request.endpoint == "static" and response.status_code == 200:
            response.cache_control.public = True
            response.cache_control.max_age = int(app.config.get("STATIC_ASSET_MAX_AGE", 86400))
        return response

    # ── Pro-upgrade nudge scheduler (optional, in-process) ─────────
    # Off by default — the admin panel's "Send reminders now" button
    # (/admin/nudges) and/or a PythonAnywhere Scheduled Task calling
    # `flask send-nudges` are the safer defaults on the free tier,
    # since PA can restart/reload the web app process at any time and
    # an in-process APScheduler job doesn't survive that. Turn this on
    # only if you're on a tier where the process stays up reliably, or
    # accept that a missed day just means the next run catches up
    # (get_nudge_candidates() is cumulative, not "today only").
    if app.config.get("ENABLE_NUDGE_SCHEDULER"):
        import os
        # Guard against the Flask reloader starting this twice in debug.
        if os.environ.get("WERKZEUG_RUN_MAIN") != "true" or not app.debug:
            from apscheduler.schedulers.background import BackgroundScheduler

            def _run_nudges():
                with app.app_context():
                    from app.services.nudge_service import send_pro_upgrade_nudges
                    try:
                        sent = send_pro_upgrade_nudges()
                        app.logger.info(f"Nudge scheduler: sent {sent} reminder email(s).")
                    except Exception as e:
                        app.logger.error(f"Nudge scheduler failed: {e}")

            scheduler = BackgroundScheduler(daemon=True)
            scheduler.add_job(_run_nudges, "interval",
                              hours=app.config.get("NUDGE_SCHEDULER_INTERVAL_HOURS", 24),
                              id="pro_upgrade_nudges", replace_existing=True)
            scheduler.start()

    # ── Error handlers ────────────────────────────────────────────
    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(e):
        app.logger.error(f"500 error: {e}")
        return render_template("errors/500.html"), 500

    # ── CLI commands ──────────────────────────────────────────────
    _register_cli(app)
    from app.services.database_safety import register_database_safety_cli
    register_database_safety_cli(app)

    return app



@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ─────────────────────────────────────────────────────────────────
# CLI COMMANDS
# ─────────────────────────────────────────────────────────────────

def _register_cli(app: Flask):

    from app.cli import register_cli as _register_scheduled_task_cli
    _register_scheduled_task_cli(app)

    @app.cli.command("create-user")
    @click.option("--email", prompt="Email address", help="User email")
    @click.option("--password", prompt=True, hide_input=True,
                  confirmation_prompt=True, help="Password")
    @click.option("--first-name", default="", prompt="First name (optional, press Enter to skip)")
    @click.option("--last-name", default="", prompt="Last name (optional, press Enter to skip)")
    @click.option("--admin", is_flag=True, default=False, help="Grant admin privileges")
    @click.option("--plan", default="free", type=click.Choice(["free", "pro", "premium"]),
                  help="Subscription plan")
    @click.option("--verify", is_flag=True, default=True, help="Mark email as verified")
    def create_user(email, password, first_name, last_name, admin, plan, verify):
        """Create a new user account from the CLI."""
        if User.query.filter_by(email=email.lower().strip()).first():
            click.secho(f"✗ User with email '{email}' already exists.", fg="red")
            return

        user = User(
            email=email.lower().strip(),
            first_name=first_name.strip() or None,
            last_name=last_name.strip() or None,
            is_admin=admin,
            is_verified=verify,
            plan=plan,
        )
        user.set_password(password)

        if plan != "free":
            from datetime import datetime, timezone, timedelta
            user.plan_expires_at = datetime.now(timezone.utc) + timedelta(days=30)

        db.session.add(user)
        db.session.flush()
        db.session.add(Profile(user_id=user.id))
        db.session.add(UserSettings(user_id=user.id))
        db.session.commit()

        click.secho(f"\n✓ User created successfully!", fg="green")
        click.echo(f"  ID:      {user.id}")
        click.echo(f"  Email:   {user.email}")
        click.echo(f"  Name:    {user.full_name}")
        click.echo(f"  Plan:    {user.plan}")
        click.echo(f"  Admin:   {user.is_admin}")
        click.echo(f"  Verified:{user.is_verified}")

    @app.cli.command("create-admin")
    @click.option("--email", prompt="Admin email")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    @click.option("--first-name", default="Admin", prompt="First name")
    @click.option("--last-name", default="User", prompt="Last name")
    def create_admin(email, password, first_name, last_name):
        """Shortcut to create an admin user with premium plan."""
        if User.query.filter_by(email=email.lower().strip()).first():
            click.secho(f"✗ User '{email}' already exists.", fg="red")
            return

        from datetime import datetime, timezone, timedelta
        user = User(
            email=email.lower().strip(),
            first_name=first_name,
            last_name=last_name,
            is_admin=True,
            is_verified=True,
            plan="premium",
            plan_expires_at=datetime.now(timezone.utc) + timedelta(days=36500),  # 100 years
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        db.session.add(Profile(user_id=user.id))
        db.session.add(UserSettings(user_id=user.id))
        db.session.commit()
        click.secho(f"\n✓ Admin '{user.email}' created (ID {user.id}).", fg="green")

    @app.cli.command("promote-admin")
    @click.argument("email")
    def promote_admin(email):
        """Grant admin privileges to an existing user by email."""
        user = User.query.filter_by(email=email.lower()).first()
        if not user:
            click.secho(f"✗ No user found with email '{email}'.", fg="red")
            return
        user.is_admin = True
        db.session.commit()
        click.secho(f"✓ {user.email} is now an admin.", fg="green")

    @app.cli.command("set-plan")
    @click.argument("email")
    @click.argument("plan", type=click.Choice(["free", "pro", "premium"]))
    @click.option("--days", default=30, help="Days until plan expires")
    def set_plan(email, plan, days):
        """Set a user's subscription plan."""
        user = User.query.filter_by(email=email.lower()).first()
        if not user:
            click.secho(f"✗ No user found with email '{email}'.", fg="red")
            return
        from datetime import datetime, timezone, timedelta
        user.plan = plan
        if plan != "free":
            user.plan_expires_at = datetime.now(timezone.utc) + timedelta(days=days)
        else:
            user.plan_expires_at = None
        db.session.commit()
        click.secho(f"✓ {user.email} plan set to '{plan}' ({days} days).", fg="green")

    @app.cli.command("reset-password")
    @click.argument("email")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def reset_password(email, password):
        """Reset a user's password from the CLI."""
        user = User.query.filter_by(email=email.lower()).first()
        if not user:
            click.secho(f"✗ No user found with email '{email}'.", fg="red")
            return
        user.set_password(password)
        db.session.commit()
        click.secho(f"✓ Password reset for {user.email}.", fg="green")

    @app.cli.command("list-users")
    @click.option("--plan", default=None, type=click.Choice(["free", "pro", "premium"]))
    @click.option("--admin-only", is_flag=True, default=False)
    def list_users(plan, admin_only):
        """List all users in the database."""
        q = User.query
        if plan:
            q = q.filter_by(plan=plan)
        if admin_only:
            q = q.filter_by(is_admin=True)
        users = q.order_by(User.created_at.desc()).all()
        if not users:
            click.echo("No users found.")
            return
        click.echo(f"\n{'ID':<6} {'Email':<35} {'Name':<25} {'Plan':<10} {'Admin':<6} {'Active'}")
        click.echo("-" * 95)
        for u in users:
            click.echo(f"{u.id:<6} {u.email:<35} {u.full_name:<25} {u.plan:<10} {str(u.is_admin):<6} {u.is_active}")
        click.echo(f"\nTotal: {len(users)}")

    @app.cli.command("seed-plans")
    def seed_plans():
        """Seed default pricing plans into the database."""
        if PricingPlan.query.count() > 0:
            click.secho("Plans already exist. Use the admin panel to edit them.", fg="yellow")
            return
        plans = [
            PricingPlan(
                slug="free", name="Free", price_kes=0, billing_period="forever",
                sort_order=1, is_active=True, is_popular=False,
                features=["Build and preview CVs", "3 AI CV generations/day",
                          "3 ATS checks/day", "5 templates"],
                daily_cv_limit=3, daily_cover_letter_limit=3, daily_ats_limit=3,
                allow_docx=False, allow_version_history=False, allow_career_coach=False,
                allow_public_link=False,
            ),
            PricingPlan(
                slug="pro", name="Pro", price_kes=799, billing_period="month",
                sort_order=2, is_active=True, is_popular=True,
                features=["Unlimited AI generations", "All 15+ templates", "PDF & DOCX download",
                          "Version history", "ATS optimizer", "Priority support"],
                daily_cv_limit=999, daily_cover_letter_limit=999, daily_ats_limit=999,
                allow_docx=True, allow_version_history=True, allow_career_coach=False,
            ),
            PricingPlan(
                slug="premium", name="Premium", price_kes=1499, billing_period="month",
                sort_order=3, is_active=True, is_popular=False,
                features=["Everything in Pro", "AI Career Coach", "Salary estimator",
                          "LinkedIn bio generator", "Early access to new features",
                          "Dedicated support"],
                daily_cv_limit=999, daily_cover_letter_limit=999, daily_ats_limit=999,
                allow_docx=True, allow_version_history=True, allow_career_coach=True,
            ),
        ]
        db.session.bulk_save_objects(plans)
        db.session.commit()
        click.secho("✓ 3 default pricing plans created.", fg="green")

    @app.cli.command("seed-templates")
    def seed_templates():
        """Seed default CV templates. Adds only missing slugs, so it is safe to re-run."""
        from app.services.template_catalog import LAYOUT_TEMPLATES, DEFAULT_PALETTE_REFRESH
        existing_rows = {t.slug: t for t in Template.query.all()}
        existing = set(existing_rows)
        if existing:
            added = [Template(**t) for t in LAYOUT_TEMPLATES if t["slug"] not in existing]
            refreshed = 0
            for slug, (legacy_color, refined_color) in DEFAULT_PALETTE_REFRESH.items():
                row = existing_rows.get(slug)
                if row and (row.accent_color or "").lower() == legacy_color.lower():
                    row.accent_color = refined_color
                    refreshed += 1
            if added:
                db.session.add_all(added)
            db.session.commit()
            if added or refreshed:
                click.secho(f"✓ Added {len(added)} template(s); refined {refreshed} default colour(s).", fg="green")
            else:
                click.secho("Templates are up to date. Administrator customisations were preserved.", fg="yellow")
            return
        templates = [
            Template(slug="classic-navy", name="Classic Navy", category="professional",
                     description="Clean, timeless design with navy accents. Best for corporate roles.",
                     is_premium=False, sort_order=1, accent_color="#31536F", font_style="classic"),
            Template(slug="modern-blue", name="Modern Blue", category="professional",
                     description="Contemporary layout with blue accents. Great for tech and finance.",
                     is_premium=False, sort_order=2, accent_color="#315A78", font_style="modern"),
            Template(slug="minimal-gray", name="Minimal Gray", category="minimal",
                     description="Ultra-clean minimal design. ATS-optimized, zero clutter.",
                     is_premium=False, sort_order=3, accent_color="#475569", font_style="minimal"),
            Template(slug="creative-teal", name="Creative Teal", category="creative",
                     description="Bold creative layout with teal accents. Ideal for designers and marketers.",
                     is_premium=True, sort_order=4, accent_color="#397C78", font_style="modern"),
            Template(slug="executive-black", name="Executive Black", category="executive",
                     description="Premium executive design. Dark header, serif typography.",
                     is_premium=True, sort_order=5, accent_color="#273444", font_style="classic"),
            Template(slug="emerald-fresh", name="Emerald Fresh", category="professional",
                     description="Fresh green palette. Modern and approachable for all industries.",
                     is_premium=False, sort_order=6, accent_color="#39745F", font_style="modern"),
            Template(slug="purple-bold", name="Purple Bold", category="creative",
                     description="Bold purple design for creative professionals who stand out.",
                     is_premium=True, sort_order=7, accent_color="#625B78", font_style="modern"),
            Template(slug="warm-terracotta", name="Warm Terracotta", category="creative",
                     description="Earthy warm tones. Unique and memorable for creative roles.",
                     is_premium=True, sort_order=8, accent_color="#9A684C", font_style="classic"),
            Template(slug="clean-white", name="Clean White", category="minimal",
                     description="Pure white, high contrast. Maximum ATS compatibility.",
                     is_premium=False, sort_order=9, accent_color="#475569", font_style="minimal"),
            Template(slug="rose-modern", name="Rose Modern", category="creative",
                     description="Elegant rose accent with modern typography. Great for HR and education.",
                     is_premium=True, sort_order=10, accent_color="#95616B", font_style="modern"),
            Template(slug="tech-dark", name="Tech Dark", category="technical",
                     description="Dark theme with code-inspired typography. Built for developers.",
                     is_premium=True, sort_order=11, accent_color="#4A7385", font_style="modern"),
            Template(slug="two-column-pro", name="Two Column Pro", category="professional",
                     description="Two-column layout maximizes space. Ideal for senior professionals.",
                     is_premium=True, sort_order=12, accent_color="#31536F", font_style="modern"),
        ]
        templates += [Template(**t) for t in LAYOUT_TEMPLATES]
        db.session.bulk_save_objects(templates)
        db.session.commit()
        click.secho(f"✓ {len(templates)} templates seeded.", fg="green")

    @app.cli.command("set-thumbnails")
    def set_thumbnails():
        """Link each template to its gallery preview image, if one exists. Safe to re-run."""
        import os
        folder = os.path.join(app.root_path, "static", "templates")
        updated = 0
        for t in Template.query.all():
            filename = f"{t.slug}.png"
            if os.path.isfile(os.path.join(folder, filename)):
                url = f"/static/templates/{filename}"
                if t.thumbnail_url != url:
                    t.thumbnail_url = url
                    updated += 1
        db.session.commit()
        click.secho(f"✓ Preview images linked to {updated} template(s).", fg="green")

    @app.cli.command("db-init")
    def db_init():
        """Create all tables and seed default data. Run once on fresh install."""
        click.echo("Creating database tables...")
        db.create_all()
        click.secho("✓ Tables created.", fg="green")

        from flask import current_app
        ctx_app = current_app._get_current_object()
        runner = ctx_app.test_cli_runner()
        runner.invoke(args=["seed-plans"])
        runner.invoke(args=["seed-templates"])
        runner.invoke(args=["set-thumbnails"])
        click.secho("\n✓ Database initialized. Run 'flask create-admin' to create your admin account.", fg="green")

    @app.cli.command("stats")
    def stats():
        """Print quick platform statistics."""
        from app.models import Resume, CoverLetter, AIUsage
        click.echo("\n── CVForge Platform Stats ──────────────────")
        click.echo(f"  Users:         {User.query.count()}")
        click.echo(f"  Pro/Premium:   {User.query.filter(User.plan.in_(['pro','premium'])).count()}")
        click.echo(f"  Resumes:       {Resume.query.count()}")
        click.echo(f"  Cover Letters: {CoverLetter.query.count()}")
        click.echo(f"  AI calls today:{AIUsage.get_total_daily_count()}")
        click.echo("────────────────────────────────────────────\n")



