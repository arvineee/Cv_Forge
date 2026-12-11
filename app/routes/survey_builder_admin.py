"""Database-backed survey question management."""
from flask import render_template,request,redirect,url_for,flash,abort
from flask_login import login_required
from app.models import db,SurveyQuestion,SurveyResponse
from app.routes.admin import admin_bp,admin_required
from app.routes.survey import QUESTIONS
TYPES={"text","paragraph","radio","checkbox","select","rating","yesno"}

def seed():
    if SurveyQuestion.query.count(): return
    for q in QUESTIONS:
        kind=q["type"] if q["type"] in TYPES else "text"
        db.session.add(SurveyQuestion(question_key=q["id"],section=q.get("section") or "General",
            text=q["text"],question_type=kind,options=q.get("options") or (["Yes","No"] if kind=="yesno" else []),
            is_required=bool(q.get("required")),is_active=True,sort_order=int(q.get("number") or 0)))
    db.session.commit()

@admin_bp.route("/research-survey/questions",methods=["GET","POST"])
@login_required
@admin_required
def survey_questions():
    seed()
    if request.method=="POST":
        action=request.form.get("action","save")
        qid=request.form.get("question_id",type=int)
        row=db.session.get(SurveyQuestion,qid) if qid else None
        if action=="save":
            question=(request.form.get("text") or "").strip()
            section=(request.form.get("section") or "General").strip()[:120]
            kind=request.form.get("question_type","text")
            opts=[v.strip()[:250] for v in request.form.get("options","").splitlines() if v.strip()]
            if not question or len(question)>1000 or kind not in TYPES:
                flash("Enter a valid question and answer type.","danger")
            elif kind in {"radio","checkbox","select"} and len(opts)<2:
                flash("Choice questions require at least two options, one per line.","danger")
            else:
                if kind=="yesno": opts=["Yes","No"]
                if kind=="rating": opts=["1","2","3","4","5"]
                new=row is None
                if new:
                    highest=0
                    for (key,) in db.session.query(SurveyQuestion.question_key).all():
                        try: highest=max(highest,int(key[1:]) if key.startswith("q") else 0)
                        except (ValueError,TypeError): pass
                    row=SurveyQuestion(question_key="q"+str(highest+1),sort_order=SurveyQuestion.query.count()+1)
                    db.session.add(row)
                row.text=question; row.section=section or "General"; row.question_type=kind
                row.options=opts; row.is_required=request.form.get("is_required")=="yes"
                db.session.commit(); flash("Question added." if new else "Question updated.","success")
        elif action=="toggle":
            if not row: abort(404)
            row.is_active=not row.is_active; db.session.commit(); flash("Visibility updated.","success")
        elif action=="delete":
            if not row: abort(404)
            used=any(row.question_key in (x.answers or {}) for x in SurveyResponse.query.with_entities(SurveyResponse.answers).all())
            if used:
                row.is_active=False; flash("Question has saved responses and was archived.","warning")
            else:
                db.session.delete(row); flash("Question deleted.","success")
            db.session.commit()
        elif action in {"up","down"}:
            if not row: abort(404)
            all_rows=SurveyQuestion.query.order_by(SurveyQuestion.sort_order,SurveyQuestion.id).all()
            idx=all_rows.index(row); j=idx-1 if action=="up" else idx+1
            if 0<=j<len(all_rows):
                other=all_rows[j]; row.sort_order,other.sort_order=other.sort_order,row.sort_order; db.session.commit()
        return redirect(url_for("admin.survey_questions"))
    questions=SurveyQuestion.query.order_by(SurveyQuestion.sort_order,SurveyQuestion.id).all()
    return render_template("admin/survey_questions.html",questions=questions,response_count=SurveyResponse.query.count())
