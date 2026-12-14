"""
CVForge AI - Admin Blueprint

Includes:
- Impersonate (POST+CSRF, audit logged)
- Pricing plan & template management
- Manual plan activation for approved payment claims or goodwill extensions
- Manual payment claims review (approve runs the same _handle_payment_success
  path as a real webhook, so state never drifts)
- Broadcast email to filtered users with a two-step preview/confirm
"""
import re
from datetime import timedelta
import csv
import io
import threading
from urllib.parse import quote
from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app, abort, jsonify, Response
from flask_login import login_required, current_user
from functools import wraps
from app.models import (db, User, Payment, Subscription, ActivityLog, AIUsage, Template,
                        PricingPlan, Offer, OfferRedemption, Feedback,
                        ManualPaymentClaim, BroadcastEmail, Notification, JobFeedSource, JobOpportunity, CareerOpportunity, SurveyResponse, UserSettings, utcnow)

admin_bp = Blueprint("admin", __name__)


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ── Dashboard ─────────────────────────────────────────────────────

@admin_bp.route("/")
@login_required
@admin_required
def index():
    total_users = User.query.count()
    pro_users = User.query.filter_by(plan="pro").count()
    premium_users = User.query.filter_by(plan="premium").count()
    total_revenue = db.session.query(
        db.func.sum(Payment.amount)
    ).filter_by(status="success").scalar() or 0
    daily_ai_usage = AIUsage.get_total_daily_count()

    from app.services.nudge_service import get_nudge_candidates
    nudge_due_count = len(get_nudge_candidates())
    pending_claims = ManualPaymentClaim.query.filter_by(status="pending").count()
    job_sources_total = JobFeedSource.query.count()
    job_sources_active = JobFeedSource.query.filter_by(is_active=True).count()
    job_sources_healthy = JobFeedSource.query.filter_by(is_active=True, last_status="ok").count()
    live_jobs = JobOpportunity.query.filter_by(is_active=True).count()
    job_sources_attention = JobFeedSource.query.filter(
        JobFeedSource.is_active.is_(True),
        JobFeedSource.last_status.in_(("error", "blocked"))
    ).count()

    return render_template("admin/index.html",
                           total_users=total_users,
                           pro_users=pro_users,
                           premium_users=premium_users,
                           total_revenue=total_revenue,
                           daily_ai_usage=daily_ai_usage,
                           nudge_due_count=nudge_due_count,
                           pending_claims=pending_claims,
                           job_sources_total=job_sources_total,
                           job_sources_active=job_sources_active,
                           job_sources_healthy=job_sources_healthy,
                           job_sources_attention=job_sources_attention,
                           live_jobs=live_jobs)


# ── Users ─────────────────────────────────────────────────────────

@admin_bp.route("/users")
@login_required
@admin_required
def users():
    page = request.args.get("page", 1, type=int)
    q = request.args.get("q", "").strip()
    query = User.query
    if q:
        query = query.filter(
            db.or_(User.email.ilike(f"%{q}%"),
                   User.first_name.ilike(f"%{q}%"),
                   User.last_name.ilike(f"%{q}%"))
        )
    pagination = query.order_by(User.created_at.desc()).paginate(page=page, per_page=50)
    return render_template("admin/users.html", pagination=pagination, q=q)


@admin_bp.route("/users/<int:user_id>/impersonate", methods=["POST"])
@login_required
@admin_required
def impersonate(user_id):
    from flask import session
    from flask_login import login_user
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash("You are already signed in as that user.", "info")
        return redirect(url_for("admin.users"))
    if not user.is_active:
        flash("That account is deactivated, so it can't be impersonated.", "warning")
        return redirect(url_for("admin.users"))
    # FIX: impersonation previously left no audit trail at all — no record
    # of which admin did it, or who they became. Log it before switching
    # sessions, while current_user is still the admin.
    db.session.add(ActivityLog(
        user_id=current_user.id, action="admin_impersonate_start",
        resource_type="user", resource_id=user.id,
        ip_address=request.remote_addr,
        details={"admin_email": current_user.email, "target_email": user.email},
    ))
    db.session.commit()
    admin_id = current_user.id
    login_user(user)
    # Remember who to go back to. login_user() keeps the session, so this key
    # survives the switch; stop_impersonation() reads and clears it.
    session["impersonator_id"] = admin_id
    flash(f"Impersonating {user.email}. Use 'Stop impersonating' in the banner to return.", "warning")
    return redirect(url_for("dashboard.index"))


@admin_bp.route("/stop-impersonation", methods=["POST"])
@login_required
def stop_impersonation():
    """Return to the admin who started impersonating. Deliberately NOT behind
    admin_required: while impersonating, current_user is the target user."""
    from flask import session
    from flask_login import login_user
    admin_id = session.pop("impersonator_id", None)
    admin = db.session.get(User, admin_id) if admin_id else None
    if not admin or not admin.is_admin or not admin.is_active:
        flash("There is no impersonation to stop.", "info")
        return redirect(url_for("dashboard.index"))

    target_email = current_user.email
    db.session.add(ActivityLog(
        user_id=admin.id, action="admin_impersonate_stop",
        resource_type="user", resource_id=current_user.id,
        ip_address=request.remote_addr,
        details={"admin_email": admin.email, "target_email": target_email},
    ))
    db.session.commit()
    login_user(admin)
    flash(f"Stopped impersonating {target_email}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@login_required
@admin_required
def toggle_user_active(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    user.is_active = not user.is_active
    db.session.commit()
    flash(f"User {'activated' if user.is_active else 'deactivated'}.", "success")
    return redirect(url_for("admin.users"))


# ── Payments ──────────────────────────────────────────────────────

@admin_bp.route("/payments")
@login_required
@admin_required
def payments():
    payments = Payment.query.order_by(Payment.created_at.desc()).limit(200).all()
    return render_template("admin/payments.html", payments=payments)


@admin_bp.route("/payment-methods", methods=["GET", "POST"])
@login_required
@admin_required
def payment_methods():
    """Switch Paystack / IntaSend on or off for NEW checkouts. Nothing is
    disconnected: keys, webhooks and callbacks stay live, so payments already
    in progress still confirm."""
    from app.services.payment_settings import PROVIDERS, all_status, set_enabled

    if request.method == "POST":
        provider = request.form.get("provider", "")
        if provider not in PROVIDERS:
            abort(400)
        enabled = request.form.get("enabled") == "1"
        set_enabled(provider, enabled)
        db.session.add(ActivityLog(
            user_id=current_user.id, action="admin_toggle_payment_provider",
            resource_type="payment_provider", resource_id=None,
            ip_address=request.remote_addr,
            details={"provider": provider, "enabled": enabled},
        ))
        db.session.commit()
        flash(f"{PROVIDERS[provider]['label']} is now {'ON' if enabled else 'OFF'} for new payments.",
              "success" if enabled else "warning")
        return redirect(url_for("admin.payment_methods"))

    status = all_status()
    configured = {
        "paystack": bool((current_app.config.get("PAYSTACK_SECRET_KEY") or "").strip()),
        "intasend": bool((current_app.config.get("INTASEND_SECRET_KEY") or "").strip()),
    }
    return render_template("admin/payment_methods.html", providers=PROVIDERS,
                           status=status, configured=configured)


# ── Pricing Plans ─────────────────────────────────────────────────

@admin_bp.route("/pricing")
@login_required
@admin_required
def pricing():
    plans = PricingPlan.query.order_by(PricingPlan.sort_order).all()
    return render_template("admin/pricing.html", plans=plans)


PLAN_PERIODS = ("week", "month", "year", "forever")
PLAN_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,19}$")
PROTECTED_SLUGS = {"free"}          # code treats this slug specially


def _int_field(form, name, default, lo, hi, label, errors):
    raw = (form.get(name) or "").strip()
    if raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        errors.append(f"{label} must be a whole number.")
        return default
    if not lo <= value <= hi:
        errors.append(f"{label} must be between {lo} and {hi}.")
        return default
    return value


def _plan_in_use(slug: str) -> bool:
    """True if anything refers to this slug: subscriptions, users or offers."""
    if Subscription.query.filter_by(plan=slug).first() or User.query.filter_by(plan=slug).first():
        return True
    return any(slug in (o.plan_slugs or []) for o in Offer.query.all())


def _plan_form_values(form, existing=None):
    """Validate the pricing form. Returns (data, errors); nothing is written."""
    errors = []
    name = (form.get("name") or "").strip()
    if not name:
        errors.append("Plan name is required.")
    elif len(name) > 50:
        errors.append("Plan name must be 50 characters or fewer.")

    slug = (form.get("slug") or "").strip().lower()
    if existing is not None and slug != existing.slug and _plan_in_use(existing.slug):
        # Subscriptions, users and offers store the slug as text, so renaming a
        # plan that has been used would orphan them.
        errors.append(f"The slug '{existing.slug}' is already used by subscriptions, users or "
                      "offers and can't be renamed. Create a new plan and deactivate this one instead.")
        slug = existing.slug
    elif existing is not None and existing.slug in PROTECTED_SLUGS and slug != existing.slug:
        errors.append(f"The '{existing.slug}' slug can't be changed.")
        slug = existing.slug
    elif not PLAN_SLUG_RE.match(slug):
        errors.append("Slug must be 2-20 characters: lowercase letters, numbers, '-' or '_'.")
    else:
        clash = PricingPlan.query.filter_by(slug=slug).first()
        if clash and (existing is None or clash.id != existing.id):
            errors.append(f"A plan with the slug '{slug}' already exists.")

    price = _int_field(form, "price_kes", 0, 0, 1_000_000, "Price", errors)
    period = form.get("billing_period") or "month"
    if period not in PLAN_PERIODS:
        errors.append("Choose a valid billing period.")
        period = "month"
    if price > 0 and period == "forever":
        errors.append("A paid plan needs a weekly, monthly or yearly period, not 'Free (no payment)'.")
    if price == 0 and period != "forever" and slug != "free":
        errors.append("A plan with price 0 should use the 'Free (no payment)' period.")

    data = dict(
        slug=slug, name=name, price_kes=price, billing_period=period,
        is_active=bool(form.get("is_active")), is_popular=bool(form.get("is_popular")),
        sort_order=_int_field(form, "sort_order", 0, -1000, 1000, "Sort order", errors),
        features=[f.strip()[:200] for f in (form.get("features") or "").splitlines() if f.strip()][:30],
        daily_cv_limit=_int_field(form, "daily_cv_limit", 3, 0, 100000, "Daily CV limit", errors),
        daily_cover_letter_limit=_int_field(form, "daily_cover_letter_limit", 3, 0, 100000,
                                            "Daily cover letter limit", errors),
        daily_ats_limit=_int_field(form, "daily_ats_limit", 5, 0, 100000, "Daily ATS limit", errors),
        allow_docx=bool(form.get("allow_docx")),
        allow_version_history=bool(form.get("allow_version_history")),
        allow_career_coach=bool(form.get("allow_career_coach")),
        allow_public_link=bool(form.get("allow_public_link")),
    )
    return data, errors


def _render_plan_form(plan, data):
    """Re-show the form with what the admin typed, so a validation error doesn't wipe it."""
    from types import SimpleNamespace
    return render_template("admin/pricing_form.html", plan=plan, draft=SimpleNamespace(**data)), 400


@admin_bp.route("/pricing/new", methods=["GET", "POST"])
@login_required
@admin_required
def pricing_new():
    if request.method == "POST":
        data, errors = _plan_form_values(request.form)
        if errors:
            for e in errors:
                flash(e, "error")
            return _render_plan_form(None, data)
        plan = PricingPlan(**data)
        db.session.add(plan)
        db.session.commit()
        flash(f"Plan '{plan.name}' created.", "success")
        return redirect(url_for("admin.pricing"))
    return render_template("admin/pricing_form.html", plan=None, draft=None)


@admin_bp.route("/pricing/<int:plan_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def pricing_edit(plan_id):
    plan = db.session.get(PricingPlan, plan_id)
    if not plan:
        abort(404)

    if request.method == "POST":
        data, errors = _plan_form_values(request.form, existing=plan)
        if errors:
            for e in errors:
                flash(e, "error")
            return _render_plan_form(plan, data)
        for key, value in data.items():
            setattr(plan, key, value)
        db.session.commit()
        flash(f"Plan '{plan.name}' updated.", "success")
        return redirect(url_for("admin.pricing"))

    return render_template("admin/pricing_form.html", plan=plan, draft=None)


@admin_bp.route("/pricing/<int:plan_id>/delete", methods=["POST"])
@login_required
@admin_required
def pricing_delete(plan_id):
    plan = db.session.get(PricingPlan, plan_id)
    if not plan:
        abort(404)
    if plan.slug in PROTECTED_SLUGS:
        flash(f"The '{plan.slug}' plan can't be deleted.", "error")
    elif _plan_in_use(plan.slug):
        # Deleting would leave paying users and past payments pointing at a plan
        # that no longer exists. Hiding it keeps history intact.
        plan.is_active = False
        db.session.commit()
        flash(f"'{plan.name}' has subscribers or payment history, so it was deactivated "
              "instead of deleted. It no longer appears to customers.", "warning")
    else:
        db.session.delete(plan)
        db.session.commit()
        flash("Plan deleted.", "info")
    return redirect(url_for("admin.pricing"))


# ── Templates ─────────────────────────────────────────────────────

@admin_bp.route("/templates")
@login_required
@admin_required
def templates():
    templates = Template.query.order_by(Template.sort_order).all()
    return render_template("admin/templates.html", templates=templates)


@admin_bp.route("/templates/new", methods=["GET", "POST"])
@login_required
@admin_required
def template_new():
    if request.method == "POST":
        t = Template(
            name=request.form.get("name", "").strip(),
            slug=request.form.get("slug", "").lower().strip().replace(" ", "-"),
            description=request.form.get("description", "").strip(),
            category=request.form.get("category", "professional"),
            is_premium=bool(request.form.get("is_premium")),
            is_active=bool(request.form.get("is_active", True)),
            sort_order=int(request.form.get("sort_order", 0)),
            accent_color=request.form.get("accent_color", "#2563eb"),
            font_style=request.form.get("font_style", "modern"),
        )
        db.session.add(t)
        db.session.commit()
        flash(f"Template '{t.name}' created.", "success")
        return redirect(url_for("admin.templates"))
    return render_template("admin/template_form.html", template=None)


@admin_bp.route("/templates/<int:template_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def template_edit(template_id):
    t = db.session.get(Template, template_id)
    if not t:
        abort(404)

    if request.method == "POST":
        t.name = request.form.get("name", t.name).strip()
        t.slug = request.form.get("slug", t.slug).lower().strip().replace(" ", "-")
        t.description = request.form.get("description", t.description).strip()
        t.category = request.form.get("category", t.category)
        t.is_premium = bool(request.form.get("is_premium"))
        t.is_active = bool(request.form.get("is_active"))
        t.sort_order = int(request.form.get("sort_order", t.sort_order))
        t.accent_color = request.form.get("accent_color", t.accent_color)
        t.font_style = request.form.get("font_style", t.font_style)
        db.session.commit()
        flash(f"Template '{t.name}' updated.", "success")
        return redirect(url_for("admin.templates"))

    return render_template("admin/template_form.html", template=t)


@admin_bp.route("/templates/<int:template_id>/toggle", methods=["POST"])
@login_required
@admin_required
def template_toggle(template_id):
    t = db.session.get(Template, template_id)
    if not t:
        abort(404)
    t.is_active = not t.is_active
    db.session.commit()
    flash(f"Template {'activated' if t.is_active else 'deactivated'}.", "success")
    return redirect(url_for("admin.templates"))


# ── Pro-upgrade nudges ───────────────────────────────────────────

@admin_bp.route("/nudges", methods=["GET", "POST"])
@login_required
@admin_required
def nudges():
    from app.services.nudge_service import (
        get_nudge_candidates, send_pro_upgrade_nudges,
        NUDGE_INTERVAL_DAYS, REGISTERED_GRACE_DAYS, MAX_NUDGES,
    )

    if request.method == "POST":
        result = send_pro_upgrade_nudges()
        db.session.add(ActivityLog(
            user_id=current_user.id, action="admin_send_nudges",
            resource_type="user", resource_id=None,
            ip_address=request.remote_addr, details=result,
        ))
        db.session.commit()
        msg = f"Sent {result['sent']} upgrade reminder email{'s' if result['sent'] != 1 else ''}."
        if result["failed"]:
            msg += f" {result['failed']} failed — check logs."
        flash(msg, "success" if not result["failed"] else "warning")
        return redirect(url_for("admin.nudges"))

    candidates = get_nudge_candidates()
    return render_template("admin/nudges.html",
                           candidates=candidates,
                           interval_days=NUDGE_INTERVAL_DAYS,
                           grace_days=REGISTERED_GRACE_DAYS,
                           max_nudges=MAX_NUDGES)


# ── Visitors ──────────────────────────────────────────────────────

@admin_bp.route("/visitors")
@login_required
@admin_required
def visitors():
    from datetime import timedelta
    from app.models import PageVisit
    from sqlalchemy import func

    days = request.args.get("days", 7, type=int)
    cutoff = utcnow() - timedelta(days=days)

    recent = (PageVisit.query.filter(PageVisit.created_at >= cutoff)
              .order_by(PageVisit.created_at.desc()).limit(200).all())

    total_views = PageVisit.query.filter(PageVisit.created_at >= cutoff).count()
    unique_visitors = (db.session.query(func.count(func.distinct(PageVisit.session_id)))
                        .filter(PageVisit.created_at >= cutoff).scalar()) or 0
    logged_in_visits = (PageVisit.query.filter(PageVisit.created_at >= cutoff,
                                                PageVisit.user_id.isnot(None)).count())

    top_pages = (db.session.query(PageVisit.path, func.count(PageVisit.id).label("views"))
                 .filter(PageVisit.created_at >= cutoff)
                 .group_by(PageVisit.path)
                 .order_by(func.count(PageVisit.id).desc())
                 .limit(15).all())

    daily = (db.session.query(func.date(PageVisit.created_at).label("day"),
                               func.count(PageVisit.id).label("views"))
             .filter(PageVisit.created_at >= cutoff)
             .group_by("day")
             .order_by("day")
             .all())

    return render_template("admin/visitors.html",
                           recent=recent, total_views=total_views,
                           unique_visitors=unique_visitors,
                           logged_in_visits=logged_in_visits,
                           top_pages=top_pages, daily=daily, days=days)


# ── Growth dashboard ──────────────────────────────────────────────

@admin_bp.route("/growth")
@login_required
@admin_required
def growth():
    """Founder-facing acquisition, activation and revenue snapshot.

    Uses existing User, ActivityLog and Payment records; no schema migration
    or third-party analytics dependency is required. Revenue is grouped by
    currency so future multi-currency transactions are never added together.
    """
    from datetime import timedelta
    from sqlalchemy import func

    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90):
        days = 30
    cutoff = utcnow() - timedelta(days=days)

    signups = User.query.filter(User.created_at >= cutoff).count()
    activated_users = (db.session.query(func.count(func.distinct(User.id)))
        .join(ActivityLog, ActivityLog.user_id == User.id)
        .filter(User.created_at >= cutoff,
                ActivityLog.action == "cv_create",
                ActivityLog.created_at >= cutoff).scalar()) or 0

    paid_customers = (db.session.query(func.count(func.distinct(User.id)))
        .join(Payment, Payment.user_id == User.id)
        .filter(User.created_at >= cutoff,
                Payment.status == "success",
                Payment.created_at >= cutoff).scalar()) or 0

    revenue_rows = (db.session.query(Payment.currency, func.sum(Payment.amount))
        .filter(Payment.status == "success", Payment.created_at >= cutoff)
        .group_by(Payment.currency).all())
    revenue_by_currency = [
        {"currency": currency or "KES", "amount": int(amount or 0)}
        for currency, amount in revenue_rows
    ]

    signup_daily = (db.session.query(func.date(User.created_at).label("day"),
                                      func.count(User.id).label("count"))
        .filter(User.created_at >= cutoff)
        .group_by("day").order_by("day").all())

    activation_rate = round((activated_users / signups) * 100, 1) if signups else 0
    paid_conversion = round((paid_customers / signups) * 100, 1) if signups else 0

    return render_template(
        "admin/growth.html", days=days, signups=signups,
        activated_users=activated_users, paid_customers=paid_customers,
        revenue_by_currency=revenue_by_currency, signup_daily=signup_daily,
        activation_rate=activation_rate, paid_conversion=paid_conversion,
    )


# ── Conversion analytics ──────────────────────────────────────────

@admin_bp.route("/conversion")
@login_required
@admin_required
def conversion():
    """Signup-cohort conversion and acquisition analytics."""
    from app.services.growth_analytics import build_growth_report

    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90):
        days = 30
    report = build_growth_report(days)

    metrics = list(report.get("funnel", []))
    metrics.extend(report.get("funnel_rates", []))
    metrics.append({
        "label": "Registration → paid customer",
        "rate": report.get("paid_conversion", 0),
    })
    return render_template(
        "admin/conversion.html",
        days=days,
        metrics=metrics,
        acquisition_sources=report.get("acquisition_sources", []),
        acquisition_campaigns=report.get("acquisition_campaigns", []),
    )


# ── Unit economics ────────────────────────────────────────────────

@admin_bp.route("/unit-economics")
@login_required
@admin_required
def unit_economics():
    """Read-only revenue and AI usage baseline."""
    from app.services.unit_economics import build_unit_economics_report

    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90):
        days = 30
    report = build_unit_economics_report(days)
    return render_template("admin/unit_economics.html", **report)


# ── Offers (time-limited discounts) ───────────────────────────────

def _offer_form_values(form):
    """
    Validate admin input. Returns (data, errors). Prices are never touched
    here; an offer only describes a discount that applies while it's live.
    """
    from app.services.pricing import parse_local_datetime
    errors = []
    name = form.get("name", "").strip()
    public_label = form.get("public_label", "").strip()
    if not name:
        errors.append("Internal name is required.")
    if not public_label:
        errors.append("Public label is required (e.g. 'Launch week: 30% off').")
    if len(public_label) > 120:
        errors.append("Public label must be 120 characters or fewer.")

    discount_type = form.get("discount_type", "percent")
    if discount_type not in ("percent", "fixed"):
        errors.append("Discount type must be percent or fixed.")
    try:
        discount_value = int(form.get("discount_value", "0"))
    except ValueError:
        discount_value = 0
        errors.append("Discount value must be a whole number.")
    if discount_type == "percent" and not (1 <= discount_value <= 90):
        errors.append("Percent discount must be between 1 and 90.")
    if discount_type == "fixed" and discount_value < 1:
        errors.append("Fixed discount must be at least KES 1.")

    slugs = [s for s in form.getlist("plan_slugs") if s]
    plan_slugs = slugs or None  # none ticked = every paid plan

    try:
        starts_at = parse_local_datetime(form.get("starts_at"))
        ends_at = parse_local_datetime(form.get("ends_at"))
    except ValueError:
        starts_at = ends_at = None
        errors.append("Start or end date is not a valid date and time.")
    if starts_at and ends_at and ends_at <= starts_at:
        errors.append("End must be after start.")

    max_raw = (form.get("max_redemptions") or "").strip()
    max_redemptions = None
    if max_raw:
        try:
            max_redemptions = int(max_raw)
            if max_redemptions < 1:
                errors.append("Maximum redemptions must be at least 1 (or leave blank).")
        except ValueError:
            errors.append("Maximum redemptions must be a whole number.")

    data = dict(
        name=name, public_label=public_label, discount_type=discount_type,
        discount_value=discount_value, plan_slugs=plan_slugs,
        starts_at=starts_at, ends_at=ends_at, max_redemptions=max_redemptions,
        is_active=bool(form.get("is_active")),
    )
    return data, errors


@admin_bp.route("/offers")
@login_required
@admin_required
def offers():
    from app.services.pricing import offer_status, redemption_count
    rows = []
    for o in Offer.query.order_by(Offer.created_at.desc()).all():
        redeemed = OfferRedemption.query.filter_by(offer_id=o.id, status="redeemed").all()
        rows.append({
            "offer": o,
            "status": offer_status(o),
            "seats_used": redemption_count(o),
            "paid_count": len(redeemed),
            "kes_given_away": sum(r.base_amount - r.charged_amount for r in redeemed),
        })
    return render_template("admin/offers.html", rows=rows)


@admin_bp.route("/offers/new", methods=["GET", "POST"])
@login_required
@admin_required
def offer_new():
    paid_plans = PricingPlan.query.filter(PricingPlan.price_kes > 0).order_by(PricingPlan.sort_order).all()
    if request.method == "POST":
        data, errors = _offer_form_values(request.form)
        if not errors:
            offer = Offer(**data)
            db.session.add(offer)
            db.session.commit()
            flash(f"Offer '{offer.name}' created.", "success")
            return redirect(url_for("admin.offers"))
        for e in errors:
            flash(e, "error")
        return render_template("admin/offer_form.html", offer=None, paid_plans=paid_plans, form=request.form)
    return render_template("admin/offer_form.html", offer=None, paid_plans=paid_plans, form=None)


@admin_bp.route("/offers/<int:offer_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def offer_edit(offer_id):
    offer = db.session.get(Offer, offer_id)
    if not offer:
        abort(404)
    paid_plans = PricingPlan.query.filter(PricingPlan.price_kes > 0).order_by(PricingPlan.sort_order).all()
    if request.method == "POST":
        data, errors = _offer_form_values(request.form)
        if not errors:
            for k, v in data.items():
                setattr(offer, k, v)
            db.session.commit()
            flash(f"Offer '{offer.name}' updated.", "success")
            return redirect(url_for("admin.offers"))
        for e in errors:
            flash(e, "error")
        return render_template("admin/offer_form.html", offer=offer, paid_plans=paid_plans, form=request.form)
    return render_template("admin/offer_form.html", offer=offer, paid_plans=paid_plans, form=None)


@admin_bp.route("/offers/<int:offer_id>/void", methods=["POST"])
@login_required
@admin_required
def offer_void(offer_id):
    """Void: the offer stops applying immediately and prices revert to base."""
    offer = db.session.get(Offer, offer_id)
    if not offer:
        abort(404)
    offer.is_active = False
    db.session.add(ActivityLog(
        user_id=current_user.id, action="admin_offer_void",
        resource_type="offer", resource_id=offer.id,
        ip_address=request.remote_addr, details={"name": offer.name},
    ))
    db.session.commit()
    flash(f"Offer '{offer.name}' voided. Prices have reverted to base.", "info")
    return redirect(url_for("admin.offers"))


@admin_bp.route("/offers/<int:offer_id>/restore", methods=["POST"])
@login_required
@admin_required
def offer_restore(offer_id):
    offer = db.session.get(Offer, offer_id)
    if not offer:
        abort(404)
    offer.is_active = True
    db.session.commit()
    flash(f"Offer '{offer.name}' is active again (dates and seat limit still apply).", "success")
    return redirect(url_for("admin.offers"))


# ── Feedback review ───────────────────────────────────────────────

@admin_bp.route("/feedback")
@login_required
@admin_required
def feedback():
    from app.routes.feedback import CATEGORIES
    status = request.args.get("status", "new")
    category = request.args.get("category", "")
    q = Feedback.query
    if status != "all":
        q = q.filter_by(status=status)
    if category:
        q = q.filter_by(category=category)
    items = q.order_by(Feedback.created_at.desc()).limit(200).all()
    counts = dict(db.session.query(Feedback.status, db.func.count(Feedback.id))
                  .group_by(Feedback.status).all())
    avg_rating = db.session.query(db.func.avg(Feedback.rating)).filter(Feedback.rating.isnot(None)).scalar()
    return render_template("admin/feedback.html", items=items, status=status,
                           category=category, categories=CATEGORIES, counts=counts,
                           avg_rating=round(avg_rating, 1) if avg_rating else None)


@admin_bp.route("/feedback/<int:item_id>", methods=["POST"])
@login_required
@admin_required
def feedback_update(item_id):
    item = db.session.get(Feedback, item_id)
    if not item:
        abort(404)
    new_status = request.form.get("status", item.status)
    if new_status in ("new", "reviewed", "resolved"):
        item.status = new_status
    item.admin_note = (request.form.get("admin_note", item.admin_note or "").strip() or None)
    db.session.commit()
    flash("Feedback updated.", "success")
    return redirect(request.referrer or url_for("admin.feedback"))


# ── Manual plan activation ───────────────────────────────────────

@admin_bp.route("/manual-plan", methods=["GET", "POST"])
@login_required
@admin_required
def manual_plan():
    """Give an admin a single place to find a user and set their plan
    directly, e.g. after approving a manual payment claim or granting
    a goodwill extension."""
    email = (request.args.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first() if email else None
    plans = PricingPlan.query.order_by(PricingPlan.sort_order).all()

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        plan_slug = request.form.get("plan", "free")
        try:
            days = int(request.form.get("days", 30))
        except (TypeError, ValueError):
            days = 30
        # Server-side bounds: the form's min/max is client-only, and a zero or
        # negative value would set an already-expired plan while telling the
        # user it was activated.
        days = max(1, min(days, 3650))
        note = (request.form.get("note") or "").strip()

        user = User.query.filter_by(email=email).first()
        if not user:
            flash(f"No user found with email '{email}'.", "error")
            return redirect(url_for("admin.manual_plan"))

        allowed_plans = {"free", "basic", "pro", "premium"} | {p.slug for p in plans}
        if plan_slug not in allowed_plans:
            flash("Invalid plan.", "error")
            return redirect(url_for("admin.manual_plan", email=email))

        from datetime import datetime, timezone, timedelta
        user.plan = plan_slug
        if plan_slug == "free":
            user.plan_expires_at = None
        else:
            user.plan_expires_at = datetime.now(timezone.utc) + timedelta(days=days)

        db.session.add(ActivityLog(
            user_id=current_user.id, action="admin_manual_set_plan",
            resource_type="user", resource_id=user.id,
            ip_address=request.remote_addr,
            details={"plan": plan_slug, "days": days, "note": note},
        ))
        db.session.add(Notification(
            user_id=user.id,
            title="Your plan has been updated",
            message=f"An administrator set your plan to '{plan_slug}'."
                    + (f" Note: {note}" if note else ""),
            type="success", action_url="/billing/",
        ))
        db.session.commit()

        from app.services.email_service import send_plan_changed_email
        try:
            send_plan_changed_email(user, plan_slug, days, note)
        except Exception as e:
            current_app.logger.warning(f"Plan-changed email failed for user {user.id}: {e}")

        flash(f"{user.email} set to '{plan_slug}' for {days} day(s).", "success")
        return redirect(url_for("admin.manual_plan", email=user.email))

    return render_template("admin/manual_plan.html", user=user, plans=plans, email=email)


# ── Manual payment claims ────────────────────────────────────────

@admin_bp.route("/claims")
@login_required
@admin_required
def claims():
    status = request.args.get("status", "pending")
    q = ManualPaymentClaim.query
    if status != "all":
        q = q.filter_by(status=status)
    items = q.order_by(ManualPaymentClaim.created_at.desc()).limit(200).all()
    counts = dict(db.session.query(
        ManualPaymentClaim.status, db.func.count(ManualPaymentClaim.id)
    ).group_by(ManualPaymentClaim.status).all())
    return render_template("admin/claims.html", items=items, status=status, counts=counts)


@admin_bp.route("/claims/<int:claim_id>/approve", methods=["POST"])
@login_required
@admin_required
def claim_approve(claim_id):
    claim = db.session.get(ManualPaymentClaim, claim_id)
    if not claim:
        abort(404)
    if claim.status != "pending":
        flash(f"That claim was already {claim.status}.", "info")
        return redirect(url_for("admin.claims"))

    note = (request.form.get("admin_note") or "").strip()

    # Reuse the exact same activation path as a real webhook, so the
    # subscription, user plan, payment row and offer redemption are all
    # kept consistent — no risk of a manual approval drifting from the
    # normal payment flow.
    from app.routes.webhooks import _handle_payment_success

    # Fall back to the linked subscription's reference if the claim row's own
    # reference is empty, so a valid claim isn't left unactivated.
    reference = claim.reference or (
        claim.subscription.payment_reference if claim.subscription else None
    )
    activated = False
    if reference:
        activated = _handle_payment_success({
            "reference": reference,
            "checkout_request_id": reference,
            "transaction_id": f"MANUAL-{claim.id}",
        })

    claim.status = "approved"
    claim.admin_note = note or None
    claim.reviewed_by = current_user.id
    claim.reviewed_at = utcnow()
    db.session.add(ActivityLog(
        user_id=current_user.id, action="admin_claim_approve",
        resource_type="manual_payment_claim", resource_id=claim.id,
        ip_address=request.remote_addr,
        details={"reference": reference, "activated": bool(activated)},
    ))
    # Only tell the user their plan is active if it actually is. When nothing
    # matched, the admin finishes via Manual Plan, which notifies the user
    # itself — so we don't send a false "activated" message here.
    if activated:
        db.session.add(Notification(
            user_id=claim.user_id,
            title="Payment confirmed",
            message="We verified your payment and activated your plan."
                    + (f" {note}" if note else ""),
            type="success", action_url="/billing/",
        ))
    db.session.commit()

    if activated:
        try:
            from app.services.email_service import send_claim_approved_email
            user = db.session.get(User, claim.user_id)
            if user:
                send_claim_approved_email(user, claim, note)
        except Exception as e:
            current_app.logger.warning(f"Claim-approved email failed for claim {claim.id}: {e}")

    if activated:
        flash("Claim approved and plan activated.", "success")
    else:
        flash("Claim marked approved, but no pending subscription matched the reference. "
              "You may need to set the plan manually via Manual Plan.", "warning")
    return redirect(url_for("admin.claims"))


@admin_bp.route("/claims/<int:claim_id>/reject", methods=["POST"])
@login_required
@admin_required
def claim_reject(claim_id):
    claim = db.session.get(ManualPaymentClaim, claim_id)
    if not claim:
        abort(404)
    if claim.status != "pending":
        flash(f"That claim was already {claim.status}.", "info")
        return redirect(url_for("admin.claims"))

    note = (request.form.get("admin_note") or "").strip()

    claim.status = "rejected"
    claim.admin_note = note or None
    claim.reviewed_by = current_user.id
    claim.reviewed_at = utcnow()
    db.session.add(ActivityLog(
        user_id=current_user.id, action="admin_claim_reject",
        resource_type="manual_payment_claim", resource_id=claim.id,
        ip_address=request.remote_addr,
        details={"reference": claim.reference, "note": note},
    ))
    db.session.add(Notification(
        user_id=claim.user_id,
        title="We couldn't verify your payment",
        message=note or "Please contact support with your M-Pesa confirmation message.",
        type="warning", action_url="/support",
    ))
    db.session.commit()

    try:
        from app.services.email_service import send_claim_rejected_email
        user = db.session.get(User, claim.user_id)
        if user:
            send_claim_rejected_email(user, claim, note)
    except Exception as e:
        current_app.logger.warning(f"Claim-rejected email failed for claim {claim.id}: {e}")

    flash("Claim rejected. The user has been notified.", "info")
    return redirect(url_for("admin.claims"))


# ── Broadcast email to users ─────────────────────────────────────

# ── Broadcast sending (background) ────────────────────────────────

BROADCAST_STALE_AFTER = timedelta(minutes=30)
BROADCAST_PROGRESS_EVERY = 10


def _broadcast_state(row):
    """('sending'|'done'|'interrupted', total) for a BroadcastEmail row, derived
    from its activity-log markers."""
    started = (ActivityLog.query
               .filter_by(action="admin_broadcast_started", resource_type="broadcast_email",
                          resource_id=row.id).first())
    finished = (ActivityLog.query
                .filter_by(action="admin_broadcast", resource_type="broadcast_email",
                           resource_id=row.id).first())
    total = (started.details or {}).get("total") if started else None
    if finished or not started:
        return "done", total
    age = utcnow() - _naive(started.created_at)
    return ("interrupted" if age > BROADCAST_STALE_AFTER else "sending"), total


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _recent_broadcasts():
    return BroadcastEmail.query.order_by(BroadcastEmail.created_at.desc()).limit(20).all()


def _broadcast_in_progress() -> bool:
    cutoff = utcnow() - BROADCAST_STALE_AFTER
    recent = (ActivityLog.query
              .filter(ActivityLog.action == "admin_broadcast_started",
                      ActivityLog.created_at >= cutoff).all())
    for entry in recent:
        done = (ActivityLog.query
                .filter_by(action="admin_broadcast", resource_type="broadcast_email",
                           resource_id=entry.resource_id).first())
        if not done:
            return True
    return False


def _run_broadcast(app, row_id, user_ids, subject, body, admin_id, audience):
    """Send to every user over ONE SMTP connection, saving progress as it goes.
    Runs in a background thread so the admin's request returns immediately
    instead of timing out on a long list."""
    from flask_mail import Mail
    from app.services.email_service import send_broadcast_email

    with app.app_context():
        sent = failed = 0
        row = db.session.get(BroadcastEmail, row_id)
        try:
            configured = bool(app.config.get("MAIL_USERNAME"))
            conn_cm = Mail(app).connect() if configured else None
            conn = conn_cm.__enter__() if conn_cm else None
            try:
                for n, uid in enumerate(user_ids, 1):
                    user = db.session.get(User, uid)
                    try:
                        ok = bool(user) and send_broadcast_email(user, subject, body, conn=conn)
                    except Exception as e:
                        app.logger.warning(f"Broadcast failed for user {uid}: {e}")
                        ok = False
                    sent += 1 if ok else 0
                    failed += 0 if ok else 1
                    if n % BROADCAST_PROGRESS_EVERY == 0:
                        row.recipient_count, row.failed_count = sent, failed
                        db.session.commit()
            finally:
                if conn_cm:
                    conn_cm.__exit__(None, None, None)
        except Exception as e:           # SMTP connect failure etc.
            app.logger.error(f"Broadcast {row_id} aborted: {e}")
            failed = len(user_ids) - sent
        finally:
            row.recipient_count, row.failed_count = sent, failed
            db.session.add(ActivityLog(
                user_id=admin_id, action="admin_broadcast",
                resource_type="broadcast_email", resource_id=row_id,
                details={"audience": audience, "sent": sent, "failed": failed},
            ))
            db.session.commit()
            db.session.remove()


@admin_bp.route("/broadcast/<int:row_id>/status")
@login_required
@admin_required
def broadcast_status(row_id):
    row = db.session.get(BroadcastEmail, row_id)
    if not row:
        abort(404)
    state, total = _broadcast_state(row)
    return jsonify({"state": state, "total": total, "sent": row.recipient_count or 0,
                    "failed": row.failed_count or 0})


@admin_bp.route("/broadcast", methods=["GET", "POST"])
@login_required
@admin_required
def broadcast():
    """Send a plain-text announcement to a filtered set of users.
    Two-step: POST with preview_only=1 renders a preview + recipient
    count; then confirm sends. Audience filter is stored so it's clear
    who received each message."""
    if request.method == "POST":
        subject = (request.form.get("subject") or "").strip()
        body = (request.form.get("body") or "").strip()
        audience = request.form.get("audience", "all")
        preview_only = bool(request.form.get("preview_only"))

        if not subject or not body:
            flash("Subject and message are required.", "error")
            return redirect(url_for("admin.broadcast"))

        if audience not in ("all", "free", "paid", "verified", "newsletter"):
            audience = "all"

        q = User.query.filter(User.is_active.is_(True))
        if audience == "free":
            q = q.filter(User.plan == "free")
        elif audience == "paid":
            q = q.filter(User.plan != "free", User.plan_expires_at > utcnow())
        elif audience == "verified":
            q = q.filter(User.is_verified.is_(True))
        elif audience == "newsletter":
            from app.models import UserSettings
            q = q.join(UserSettings, UserSettings.user_id == User.id).filter(
                UserSettings.email_newsletter.is_(True)
            )

        recipients = q.order_by(User.created_at.asc()).all()

        if preview_only:
            recent_rows = _recent_broadcasts()
            _recent_states = {b.id: _broadcast_state(b) for b in recent_rows}
            return render_template("admin/broadcast.html",
                                   recent=recent_rows, states=_recent_states,
                                   preview_subject=subject,
                                   preview_body=body,
                                   preview_count=len(recipients),
                                   subject=subject, body=body, audience=audience)

        if _broadcast_in_progress():
            flash("Another broadcast is still sending. Wait for it to finish first.", "warning")
            return redirect(url_for("admin.broadcast"))
        if not recipients:
            flash("No users match that audience.", "warning")
            return redirect(url_for("admin.broadcast"))

        row = BroadcastEmail(
            subject=subject, body=body, audience=audience,
            sent_by=current_user.id, recipient_count=0, failed_count=0,
        )
        db.session.add(row)
        db.session.flush()
        # "Started" marker. Progress lives in the existing recipient_count and
        # failed_count columns; this row records the total and the start time,
        # and the "finished" row below closes it. No new columns needed.
        db.session.add(ActivityLog(
            user_id=current_user.id, action="admin_broadcast_started",
            resource_type="broadcast_email", resource_id=row.id,
            ip_address=request.remote_addr,
            details={"audience": audience, "total": len(recipients)},
        ))
        db.session.commit()

        recipient_ids = [u.id for u in recipients]
        app_obj = current_app._get_current_object()
        if app_obj.config.get("BROADCAST_SYNC"):       # tests
            _run_broadcast(app_obj, row.id, recipient_ids, subject, body, current_user.id, audience)
        else:
            import threading
            threading.Thread(
                target=_run_broadcast,
                args=(app_obj, row.id, recipient_ids, subject, body, current_user.id, audience),
                daemon=True, name=f"broadcast-{row.id}",
            ).start()

        flash(f"Broadcast started for {len(recipient_ids)} user(s). Progress shows below; "
              "you can leave this page.", "success")
        return redirect(url_for("admin.broadcast"))

    recent = _recent_broadcasts()
    return render_template("admin/broadcast.html",
                           recent=recent, states={b.id: _broadcast_state(b) for b in recent},
                           preview_subject=None, preview_body=None,
                           preview_count=None, subject="", body="", audience="all")



# ── Job-seeker research survey ─────────────────────────────────────

def _send_survey_invites(app_obj, broadcast_id, recipient_ids, survey_url, admin_id):
    """Send a survey invitation only to active, verified newsletter subscribers."""
    with app_obj.app_context():
        sent = failed = 0
        row = db.session.get(BroadcastEmail, broadcast_id)
        try:
            from flask_mail import Mail
            from app.services.email_service import send_broadcast_email
            body = (
                "We're researching the real challenges people face when searching and applying for jobs. "
                "Your experience can help us improve CV creation, job matching and career tools.\\n\\n"
                "The survey takes about 3–5 minutes. Participation is voluntary and you do not need to "
                "sign in to complete it.\\n\\n"
                f"Take the survey: {survey_url}\\n\\n"
                "Thank you,\\nCVForge Team\\n\\n"
                "You are receiving this invitation because your CVForge account has email updates enabled. "
                "You can change your email preferences in your account settings."
            )
            conn_cm = Mail(app_obj).connect()
            conn = conn_cm.__enter__()
            try:
                for user_id in recipient_ids:
                    user = db.session.get(User, user_id)
                    try:
                        still_opted_in = bool(user and user.settings and user.settings.email_newsletter)
                        if still_opted_in and send_broadcast_email(
                            user, "Help shape better career tools – CVForge research survey",
                            body, conn=conn
                        ):
                            sent += 1
                        else:
                            failed += 1
                    except Exception as exc:
                        app_obj.logger.warning("Survey invitation failed for user %s: %s", user_id, exc)
                        failed += 1
                    if (sent + failed) % 25 == 0:
                        row.recipient_count = sent
                        row.failed_count = failed
                        db.session.commit()
            finally:
                conn_cm.__exit__(None, None, None)
        except Exception:
            app_obj.logger.exception("Survey invitation campaign failed")
            failed = max(failed, len(recipient_ids) - sent)
        finally:
            row.recipient_count = sent
            row.failed_count = failed
            db.session.add(ActivityLog(
                user_id=admin_id, action="admin_survey_invites_sent",
                resource_type="survey_invitation", resource_id=broadcast_id,
                details={"sent": sent, "failed": failed, "targeted": len(recipient_ids)},
            ))
            db.session.commit()
            db.session.remove()


@admin_bp.route("/research-survey", methods=["GET", "POST"])
@login_required
@admin_required
def research_survey():
    from app.routes.survey import QUESTIONS
    survey_url = url_for("survey.job_seeker_survey", _external=True)
    whatsapp_survey_url = survey_url + "?source=whatsapp_group"
    share_text = (
        "CVForge is conducting a short job-seeker research survey. "
        "Share your experience with CVs, job applications and career tools. "
        "It takes about 3–5 minutes, and no account is required. "
        f"Take part here: {whatsapp_survey_url}"
    )
    facebook_share_url = "https://www.facebook.com/sharer/sharer.php?u=" + quote(survey_url + "?source=facebook")
    linkedin_share_url = "https://www.linkedin.com/sharing/share-offsite/?url=" + quote(survey_url + "?source=linkedin")

    eligible_query = User.query.join(
        UserSettings, UserSettings.user_id == User.id
    ).filter(
        User.is_active.is_(True),
        User.is_verified.is_(True),
        UserSettings.email_newsletter.is_(True),
    )
    eligible_count = eligible_query.count()

    if request.method == "POST":
        if request.form.get("confirm_send") != "yes":
            flash("Please confirm that you want to send the survey invitation.", "warning")
            return redirect(url_for("admin.research_survey"))
        if not current_app.config.get("MAIL_USERNAME"):
            flash("Email is not configured. Configure SMTP before sending invitations.", "error")
            return redirect(url_for("admin.research_survey"))
        if eligible_count == 0:
            flash("There are no active, verified users with email updates enabled.", "warning")
            return redirect(url_for("admin.research_survey"))

        recipients = eligible_query.order_by(User.created_at.asc()).all()
        recipient_ids = [u.id for u in recipients]
        row = BroadcastEmail(
            subject="Help shape better career tools – CVForge research survey",
            body=share_text,
            audience="survey_registered",
            sent_by=current_user.id,
            recipient_count=0,
            failed_count=0,
        )
        db.session.add(row)
        db.session.flush()
        db.session.add(ActivityLog(
            user_id=current_user.id,
            action="admin_survey_invites_started",
            resource_type="survey_invitation",
            resource_id=row.id,
            details={"targeted": len(recipient_ids)},
        ))
        db.session.commit()

        app_obj = current_app._get_current_object()
        threading.Thread(
            target=_send_survey_invites,
            args=(app_obj, row.id, recipient_ids, survey_url, current_user.id),
            daemon=True,
            name=f"survey-invites-{row.id}",
        ).start()
        flash(f"Survey invitation campaign started for {len(recipient_ids)} opted-in registered user(s).", "success")
        return redirect(url_for("admin.research_survey"))

    total_responses = SurveyResponse.query.count()
    registered_responses = SurveyResponse.query.filter(SurveyResponse.user_id.isnot(None)).count()
    anonymous_responses = total_responses - registered_responses
    recent = SurveyResponse.query.order_by(SurveyResponse.created_at.desc()).limit(10).all()
    campaigns = BroadcastEmail.query.filter(
        BroadcastEmail.audience == "survey_registered"
    ).order_by(BroadcastEmail.created_at.desc()).limit(5).all()

    # Lightweight response analysis for the highest-value product questions.
    from collections import Counter
    response_rows = SurveyResponse.query.with_entities(SurveyResponse.answers).all()
    def answer_counts(question_id):
        counter = Counter()
        for item in response_rows:
            value = (item[0] or {}).get(question_id)
            if isinstance(value, list):
                counter.update(value)
            elif value:
                counter[value] += 1
        return counter.most_common(8)

    challenge_insights = answer_counts("q7")
    feature_insights = answer_counts("q11")
    pricing_insights = answer_counts("q16")
    willingness_insights = answer_counts("q15")

    return render_template(
        "admin/research_survey.html",
        survey_url=survey_url,
        share_text=share_text,
        whatsapp_url="https://wa.me/?text=" + quote(share_text),
        facebook_share_url=facebook_share_url,
        linkedin_share_url=linkedin_share_url,
        eligible_count=eligible_count,
        total_responses=total_responses,
        registered_responses=registered_responses,
        anonymous_responses=anonymous_responses,
        recent=recent,
        campaigns=campaigns,
        questions=QUESTIONS,
        challenge_insights=challenge_insights,
        feature_insights=feature_insights,
        pricing_insights=pricing_insights,
        willingness_insights=willingness_insights,
    )


@admin_bp.route("/research-survey/export")
@login_required
@admin_required
def research_survey_export():
    rows = SurveyResponse.query.order_by(SurveyResponse.created_at.asc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["response_id", "submitted_at", "respondent_type", "source",
                     "followup_willing", "contact_detail", "marketing_opt_in"] +
                    [f"Q{i}" for i in range(1, 21)])

    def safe_cell(value):
        value = "" if value is None else str(value)
        # Prevent spreadsheet formula execution from user-supplied free text.
        if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value

    for row in rows:
        answers = row.answers or {}
        values = [
            row.id, row.created_at.isoformat() if row.created_at else "",
            "registered" if row.user_id else "anonymous", row.source,
            row.followup_willing, row.contact_detail or "", row.marketing_opt_in,
            *[", ".join(answers.get(f"q{i}", [])) if isinstance(answers.get(f"q{i}"), list)
              else answers.get(f"q{i}", "") for i in range(1, 21)]
        ]
        writer.writerow([safe_cell(value) for value in values])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=cvforge-survey-responses.csv"}
    )


# ── Job source management ──────────────────────────────────────────

@admin_bp.route("/job-sources", methods=["GET", "POST"])
@login_required
@admin_required
def job_sources():
    from app.services.job_discovery import (
        normalize_feed_url, check_feed, sync_one_source, import_env_sources,
        sync_job_feeds,
    )

    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        if action == "bulk_add":
            # One source per line: name | type(rss/json/html) | URL | country | profession
            lines = (request.form.get("bulk_sources") or "").splitlines()[:100]
            added = skipped = 0
            from urllib.parse import urlparse
            for line in lines:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                parts = [part.strip() for part in line.split("|")]
                if len(parts) < 3:
                    skipped += 1
                    continue
                name, source_type, raw_url = parts[:3]
                country = parts[3] if len(parts) > 3 and parts[3] else "Kenya"
                profession = parts[4] if len(parts) > 4 and parts[4] else None
                if source_type.lower() not in ("rss", "json", "html"):
                    skipped += 1
                    continue
                try:
                    feed_url = normalize_feed_url(raw_url)
                except ValueError:
                    skipped += 1
                    continue
                if JobFeedSource.query.filter_by(url=feed_url).first():
                    skipped += 1
                    continue
                # Bulk operations only validate URL syntax here; the scheduled
                # importer performs DNS/public-host and content validation safely.
                host = (urlparse(feed_url).hostname or "").lower()
                allowed = {x.strip().lower() for x in (current_app.config.get("JOB_FEED_ALLOWED_DOMAINS") or "").split(",") if x.strip()}
                if host:
                    allowed.add(host)
                    current_app.config["JOB_FEED_ALLOWED_DOMAINS"] = ",".join(sorted(allowed))
                db.session.add(JobFeedSource(
                    name=(name or host)[:120], url=feed_url, country=country[:80],
                    source_type=source_type.lower(), profession=(profession or "")[:80] or None,
                    is_active=True, sync_interval_minutes=60, last_status="pending",
                    last_message="Queued for first scheduled validation and import",
                    last_entry_count=0))
                added += 1
            db.session.commit()
            flash(f"Bulk import complete: {added} source(s) queued; {skipped} skipped. Use Sync all now to validate and import vacancies.", "success" if added else "warning")
            return redirect(url_for("admin.job_sources"))
        if action == "add":
            raw_url = (request.form.get("url") or "").strip()
            try:
                feed_url = normalize_feed_url(raw_url)
            except ValueError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("admin.job_sources"))
            existing = JobFeedSource.query.filter_by(url=feed_url).first()
            if existing:
                flash("That feed URL is already registered.", "warning")
                return redirect(url_for("admin.job_sources"))
            source_type = (request.form.get("source_type") or "rss").strip().lower()
            if source_type not in ("rss", "json", "html"):
                abort(400)
            check = check_feed(feed_url, source_type)
            if not check.get("ok") and request.form.get("force") != "1":
                flash("Feed test failed: " + str(check.get("message") or "Unknown feed error") + ". You can save it only if you have verified the URL.", "danger")
                return redirect(url_for("admin.job_sources"))
            from urllib.parse import urlparse
            host = (urlparse(feed_url).hostname or "").lower()
            allowed = {x.strip().lower() for x in (current_app.config.get("JOB_FEED_ALLOWED_DOMAINS") or "").split(",") if x.strip()}
            if host and host not in allowed:
                allowed.add(host)
                current_app.config["JOB_FEED_ALLOWED_DOMAINS"] = ",".join(sorted(allowed))
            source = JobFeedSource(
                name=(request.form.get("name") or "").strip()[:120] or host[:120],
                url=feed_url, country=(request.form.get("country") or "Kenya").strip()[:80] or "Kenya",
                location=(request.form.get("location") or "").strip()[:180] or None,
                employment_type=(request.form.get("employment_type") or "").strip()[:60] or None,
                source_type=source_type,
                profession=(request.form.get("profession") or "").strip()[:80] or None,
                sync_interval_minutes=max(5, min(1440, request.form.get("sync_interval_minutes", 60, type=int))),
                is_active=True,
                last_status="ok" if check.get("ok") else "error",
                last_message=(check.get("message") or "Feed saved; first sync pending")[:300],
                last_entry_count=int(check.get("entries") or 0),
            )
            db.session.add(source)
            db.session.add(ActivityLog(user_id=current_user.id, action="admin_add_job_feed", resource_type="job_feed_source", ip_address=request.remote_addr, details={"name": source.name, "url": source.url}))
            db.session.commit()
            if request.form.get("sync_now") == "1" and check.get("ok"):
                result = sync_one_source(source)
                flash(f"Added {source.name}. Imported {result.get('created', 0)} new and updated {result.get('updated', 0)} vacancies.", "success")
            else:
                flash(f"Added {source.name} to approved job sources.", "success")
            return redirect(url_for("admin.job_sources"))
        if action in ("test", "toggle", "delete"):
            source_id = request.form.get("id", type=int)
            source = db.session.get(JobFeedSource, source_id) if source_id else None
            if not source:
                abort(404)
            if action == "test":
                result = check_feed(source.url, getattr(source, "source_type", "rss") or "rss")
                source.last_synced_at = utcnow()
                source.last_status = "ok" if result.get("ok") else "error"
                source.last_message = (result.get("message") or "Feed checked")[:300]
                source.last_entry_count = int(result.get("entries") or 0)
                db.session.commit()
                flash(f"{source.name}: {source.last_message}", "success" if result.get("ok") else "danger")
            elif action == "toggle":
                source.is_active = not source.is_active
                db.session.commit()
                flash(f"{source.name} {'resumed' if source.is_active else 'paused'}.", "success")
            else:
                JobOpportunity.query.filter_by(source_url=source.url).update({JobOpportunity.is_active: False}, synchronize_session=False)
                db.session.delete(source)
                db.session.commit()
                flash("Job source removed. Previously imported vacancies have been deactivated.", "success")
            return redirect(url_for("admin.job_sources"))
        if action == "sync":
            result = sync_job_feeds(force=True)
            flash(f"Sync complete: {result['created']} new, {result['updated']} updated, {result['errors']} feed errors.", "success" if not result["errors"] else "warning")
            return redirect(url_for("admin.job_sources"))
        if action == "import_env":
            count = import_env_sources()
            flash(f"Imported {count} environment-configured feed(s).", "success")
            return redirect(url_for("admin.job_sources"))
        abort(404)

    sources = JobFeedSource.query.order_by(JobFeedSource.created_at.desc()).all()
    env_feeds, _ = __import__("app.services.job_discovery", fromlist=["_load_env_feed_config"])._load_env_feed_config()
    known = {s.url for s in sources}
    env_pending = [f for f in env_feeds if f.get("url") not in known]
    live_count = JobOpportunity.query.filter_by(is_active=True).count()
    return render_template("admin/job_sources.html", sources=sources, live_count=live_count, env_pending=env_pending)


# ── Scholarship and career opportunity management ──────────────────
@admin_bp.route("/opportunities", methods=["GET", "POST"])
@login_required
@admin_required
def career_opportunities():
    from datetime import date

    categories = [
        ("scholarship", "Scholarship"),
        ("internship", "Internship"),
        ("fellowship", "Fellowship"),
        ("grant", "Grant / Research Award"),
        ("training", "Course / Training"),
        ("study_loan", "Study Loan"),
        ("mobility", "Staff / Academic Mobility"),
    ]

    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        item_id = request.form.get("id", type=int)
        item = db.session.get(CareerOpportunity, item_id) if item_id else None

        if action in ("save", "publish"):
            if action == "save" and item is None:
                item = CareerOpportunity(
                    title="",
                    provider="",
                    category="scholarship",
                    description="",
                    application_url="",
                    country="International",
                    status="draft",
                )

            if action == "publish" and item is None:
                abort(404)

            title = (request.form.get("title") or "").strip()
            provider = (request.form.get("provider") or "").strip()
            category = (request.form.get("category") or "").strip()
            description = (request.form.get("description") or "").strip()
            application_url = (request.form.get("application_url") or "").strip()
            country = (request.form.get("country") or "International").strip()
            deadline_text = (request.form.get("deadline") or "").strip()

            if not all([title, provider, category, description, application_url]):
                flash("Please complete all required fields.", "danger")
                return redirect(url_for("admin.career_opportunities", edit=item.id if item and item.id else None))

            if category not in {c[0] for c in categories}:
                abort(400)

            if not application_url.startswith(("https://", "http://")):
                flash("Application URL must start with https:// or http://.", "danger")
                return redirect(url_for("admin.career_opportunities", edit=item.id if item and item.id else None))

            try:
                deadline = date.fromisoformat(deadline_text) if deadline_text else None
            except ValueError:
                flash("Please enter a valid deadline.", "danger")
                return redirect(url_for("admin.career_opportunities", edit=item.id if item and item.id else None))

            if action == "publish" and deadline and deadline < date.today():
                flash("This deadline has passed. Keep the opportunity as a draft or update its deadline.", "danger")
                return redirect(url_for("admin.career_opportunities", edit=item.id))

            item.title = title[:255]
            item.provider = provider[:180]
            item.category = category
            item.description = description
            item.eligibility = (request.form.get("eligibility") or "").strip() or None
            item.country = country[:100] or "International"
            item.study_level = (request.form.get("study_level") or "").strip() or None
            item.funding_type = (request.form.get("funding_type") or "").strip() or None
            item.funding_amount = (request.form.get("funding_amount") or "").strip() or None
            item.deadline = deadline
            item.application_url = application_url[:1000]
            item.source_url = (request.form.get("source_url") or "").strip() or None
            item.source_name = (request.form.get("source_name") or "").strip() or None
            item.is_featured = request.form.get("is_featured") == "1"
            item.status = "published" if action == "publish" else "draft"

            if item.status == "published" and not item.published_at:
                item.published_at = utcnow()

            db.session.add(item)
            db.session.commit()
            flash("Opportunity published." if action == "publish" else "Draft saved.", "success")
            return redirect(url_for("admin.career_opportunities"))

        if not item:
            abort(404)

        if action == "toggle":
            item.status = "draft" if item.status == "published" else "published"
            if item.status == "published":
                from datetime import date as date_type
                if item.deadline and item.deadline < date_type.today():
                    flash("Cannot publish an opportunity with a past deadline.", "danger")
                    return redirect(url_for("admin.career_opportunities"))
                item.published_at = utcnow()
            db.session.commit()
            flash("Opportunity status updated.", "success")

        elif action == "feature":
            item.is_featured = not item.is_featured
            db.session.commit()
            flash("Featured setting updated.", "success")

        elif action == "delete":
            db.session.delete(item)
            db.session.commit()
            flash("Opportunity deleted.", "success")
        else:
            abort(400)

        return redirect(url_for("admin.career_opportunities"))

    edit_id = request.args.get("edit", type=int)
    editing = db.session.get(CareerOpportunity, edit_id) if edit_id else None
    opportunities = CareerOpportunity.query.order_by(
        CareerOpportunity.updated_at.desc()
    ).all()

    return render_template(
        "admin/opportunities.html",
        opportunities=opportunities,
        categories=categories,
        editing=editing,
    )
