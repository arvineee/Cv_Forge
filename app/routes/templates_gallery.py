"""CVForge AI - Templates Gallery Blueprint"""
from flask import Blueprint, render_template, request
from flask_login import current_user
from sqlalchemy import or_
from app.models import db, Template

templates_gallery_bp = Blueprint("templates_gallery", __name__)


@templates_gallery_bp.route("/")
def index():
    category = request.args.get("category", "all")
    search = (request.args.get("q") or "").strip()[:80]
    q = Template.query.filter_by(is_active=True)
    if category != "all":
        q = q.filter_by(category=category)
    if search:
        needle = f"%{search}%"
        q = q.filter(or_(Template.name.ilike(needle),
                          Template.description.ilike(needle),
                          Template.category.ilike(needle)))
    templates = q.order_by(Template.sort_order, Template.name).all()
    categories = db.session.query(Template.category).distinct().all()
    categories = [c[0] for c in categories]
    # The dashboard layout needs a signed-in user, so visitors get the public page.
    page = "index.html" if current_user.is_authenticated else "public.html"
    return render_template(f"templates_gallery/{page}",
                           templates=templates,
                           categories=categories,
                           active_category=category,
                           search_query=search)

