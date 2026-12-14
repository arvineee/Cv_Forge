from datetime import date

from flask import Blueprint, render_template, request

from app.models import CareerOpportunity

opportunities_bp = Blueprint("opportunities", __name__)

CATEGORIES = [
    ("scholarship", "Scholarships"),
    ("internship", "Internships"),
    ("fellowship", "Fellowships"),
    ("grant", "Grants & Research Awards"),
    ("training", "Courses & Training"),
    ("study_loan", "Study Loans"),
    ("mobility", "Staff & Academic Mobility"),
]


@opportunities_bp.route("/opportunities")
def index():
    query = CareerOpportunity.query.filter_by(status="published")

    # Hide expired opportunities automatically.
    query = query.filter(
        (CareerOpportunity.deadline.is_(None)) |
        (CareerOpportunity.deadline >= date.today())
    )

    category = (request.args.get("category") or "").strip()
    country = (request.args.get("country") or "").strip()
    search = (request.args.get("q") or "").strip()

    valid_categories = {item[0] for item in CATEGORIES}

    if category in valid_categories:
        query = query.filter_by(category=category)

    if country:
        query = query.filter(CareerOpportunity.country.ilike(f"%{country}%"))

    if search:
        term = f"%{search}%"
        query = query.filter(
            CareerOpportunity.title.ilike(term) |
            CareerOpportunity.provider.ilike(term) |
            CareerOpportunity.description.ilike(term)
        )

    opportunities = query.order_by(
        CareerOpportunity.is_featured.desc(),
        CareerOpportunity.deadline.is_(None),
        CareerOpportunity.deadline.asc(),
        CareerOpportunity.created_at.desc()
    ).all()

    countries = [
        row[0] for row in
        CareerOpportunity.query.with_entities(CareerOpportunity.country)
        .filter_by(status="published")
        .distinct()
        .order_by(CareerOpportunity.country)
        .all()
    ]

    return render_template(
        "career/opportunities.html",
        opportunities=opportunities,
        categories=CATEGORIES,
        countries=countries,
        selected_category=category,
        selected_country=country,
        search_term=search,
        today=date.today(),
    )
