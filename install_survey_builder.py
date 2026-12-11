#!/usr/bin/env python3
from pathlib import Path
import sys
ROOT=Path.cwd()
needed=["app/models.py","app/routes/survey.py","app/__init__.py","app/templates/admin/research_survey.html"]
missing=[x for x in needed if not (ROOT/x).exists()]
if missing:
    print("Run from CVForge project root. Missing:",", ".join(missing)); sys.exit(1)
def rd(p): return (ROOT/p).read_text(encoding="utf-8")
def wr(p,s): (ROOT/p).write_text(s,encoding="utf-8")

m=rd("app/models.py")
if "class SurveyQuestion(db.Model):" not in m:
    m += '''

class SurveyQuestion(db.Model):
    __tablename__ = "survey_questions"
    id = db.Column(db.Integer, primary_key=True)
    question_key = db.Column(db.String(40), unique=True, nullable=False, index=True)
    section = db.Column(db.String(120), nullable=False, default="General")
    text = db.Column(db.String(1000), nullable=False)
    question_type = db.Column(db.String(20), nullable=False, default="text")
    options = db.Column(db.JSON, nullable=True)
    is_required = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
'''
    wr("app/models.py",m)

bundle=Path(__file__).parent/"app/routes/survey_builder_admin.py"
if not bundle.exists(): print("Missing bundled admin route file"); sys.exit(1)
(ROOT/"app/routes/survey_builder_admin.py").write_text(bundle.read_text(encoding="utf-8"),encoding="utf-8")

i=rd("app/__init__.py")
marker="from app.routes.admin import admin_bp"
if "import app.routes.survey_builder_admin" not in i:
    if marker not in i: print("Cannot locate admin blueprint import"); sys.exit(1)
    i=i.replace(marker,marker+"\n    import app.routes.survey_builder_admin")
    wr("app/__init__.py",i)

s=rd("app/routes/survey.py")
if "def get_survey_questions():" not in s:
    marker="from app.models import db, SurveyResponse, utcnow"
    if marker not in s: print("Cannot locate survey imports"); sys.exit(1)
    s=s.replace(marker,"from app.models import db, SurveyResponse, SurveyQuestion, utcnow")
    helper='''

def get_survey_questions():
    try:
        rows=SurveyQuestion.query.filter_by(is_active=True).order_by(
            SurveyQuestion.sort_order.asc(),SurveyQuestion.id.asc()).all()
        if rows:
            return [{"id":r.question_key,"number":n,"section":r.section,"text":r.text,
                     "type":("radio" if r.question_type=="yesno" else r.question_type),"required":r.is_required,"options":list(r.options or [])}
                    for n,r in enumerate(rows,1)]
    except Exception:
        current_app.logger.exception("Could not load managed survey questions")
    return QUESTIONS
'''
    route='@survey_bp.route("/research/job-seeker-survey", methods=["GET", "POST"])'
    if route not in s: print("Cannot locate public survey route"); sys.exit(1)
    s=s.replace(route,helper+"\n"+route)
    s=s.replace('def job_seeker_survey():\n    if request.method == "POST":',
                'def job_seeker_survey():\n    questions = get_survey_questions()\n    if request.method == "POST":')
    a=s.index("def job_seeker_survey():"); b=s.index('@survey_bp.route("/research/job-seeker-survey/thanks")')
    body=s[a:b].replace("for q in QUESTIONS:","for q in questions:").replace("questions=QUESTIONS","questions=questions")
    s=s[:a]+body+s[b:]
    wr("app/routes/survey.py",s)

t=rd("app/templates/admin/research_survey.html")
if "admin.survey_questions" not in t:
    needle='<a href="{{ survey_url }}" target="_blank" rel="noopener"'
    link = """<a href="{{ url_for('admin.survey_questions') }}" class="rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white">Manage questions</a>\n      """
    if needle in t: t=t.replace(needle,link+needle)
    else: t=t.replace('<div class="mx-auto max-w-6xl space-y-6">', """<div class="mx-auto max-w-6xl space-y-6">\n  <a href="{{ url_for('admin.survey_questions') }}">Manage questions</a>""")
    wr("app/templates/admin/research_survey.html",t)

p=ROOT/"app/templates/survey/job_seeker.html"
if p.exists():
    h=p.read_text(encoding="utf-8")
    if "q.type == 'rating'" not in h:
        mark="        {% elif q.type == 'paragraph' %}"
        rating='''        {% elif q.type == 'rating' %}
          <div class="flex flex-wrap gap-4">
            {% for score in [1, 2, 3, 4, 5] %}
            <label class="flex items-center gap-2 text-sm"><input type="radio" name="{{ q.id }}" value="{{ score }}" {% if q.required %}required{% endif %}>{{ score }}</label>
            {% endfor %}
          </div>
'''
        if mark in h: p.write_text(h.replace(mark,rating+mark),encoding="utf-8")
print("Survey Builder installer completed. Follow docs/INSTALL_SURVEY_BUILDER.md")
