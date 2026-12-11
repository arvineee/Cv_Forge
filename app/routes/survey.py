"""Public CVForge job-seeker research survey."""
import re
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, abort
from flask_login import current_user
from app.models import db, SurveyResponse, SurveyQuestion, utcnow

survey_bp = Blueprint("survey", __name__)

COUNTIES = [
    "Mombasa", "Kwale", "Kilifi", "Tana River", "Lamu", "Taita-Taveta",
    "Garissa", "Wajir", "Mandera", "Marsabit", "Isiolo", "Meru",
    "Tharaka-Nithi", "Embu", "Kitui", "Machakos", "Makueni", "Nyandarua",
    "Nyeri", "Kirinyaga", "Murang'a", "Kiambu", "Turkana", "West Pokot",
    "Samburu", "Trans Nzoia", "Uasin Gishu", "Elgeyo-Marakwet", "Nandi",
    "Baringo", "Laikipia", "Nakuru", "Narok", "Kajiado", "Kericho",
    "Bomet", "Kakamega", "Vihiga", "Bungoma", "Busia", "Siaya", "Kisumu",
    "Homa Bay", "Migori", "Kisii", "Nyamira", "Nairobi",
]

QUESTIONS = [
    {"id":"q1","number":1,"section":"About you","text":"Which category best describes you?","type":"radio","required":True,"options":[
        "Currently unemployed and looking for a job","Recent graduate","Final-year student","Employed but looking for another job","Employed and looking for career advancement","Self-employed or running a business","Other"]},
    {"id":"q2","number":2,"section":"About you","text":"Which county do you currently live in?","type":"select","required":False,"options":COUNTIES+["Outside Kenya","Prefer not to say"]},
    {"id":"q3","number":3,"section":"About you","text":"What is your highest level of education?","type":"radio","required":True,"options":["KCSE","Certificate","Diploma","Higher Diploma","Bachelor's degree","Master's degree","PhD","Other"]},
    {"id":"q4","number":4,"section":"About you","text":"Which industry are you interested in working in? Select all that apply.","type":"checkbox","required":True,"options":["Healthcare and medical","Information Technology","Finance and accounting","Engineering and construction","Education","Business and administration","Hospitality and tourism","Sales and marketing","Government and public service","NGO and development sector","Manufacturing","Other"]},
    {"id":"q5","number":5,"section":"Job search experience","text":"How long have you been searching for a job?","type":"radio","required":True,"options":["Less than one month","1–3 months","4–6 months","7–12 months","More than one year","Not currently searching"]},
    {"id":"q6","number":6,"section":"Job search experience","text":"Approximately how many jobs have you applied for in the last three months?","type":"radio","required":True,"options":["None","1–5","6–10","11–20","21–50","More than 50"]},
    {"id":"q7","number":7,"section":"Job search experience","text":"What is your biggest challenge when applying for jobs?","type":"radio","required":True,"options":["Creating a professional CV","Finding relevant job opportunities","My CV does not get shortlisted","Matching my CV to specific job descriptions","Writing cover letters","Preparing for interviews","Lack of relevant experience","Knowing where to find legitimate jobs","Other"]},
    {"id":"q8","number":8,"section":"Job search experience","text":"Have you ever applied for many jobs without receiving interview invitations?","type":"radio","required":True,"options":["Yes, frequently","Yes, occasionally","No","I have not applied for jobs yet"]},
    {"id":"q9","number":9,"section":"Job search experience","text":"How do you currently create or improve your CV? Select all that apply.","type":"checkbox","required":True,"options":["Microsoft Word","Google Docs","Canva","Online CV builder","ChatGPT or other AI tools","Professional CV writer","I use an old CV without making changes","Other"]},
    {"id":"q10","number":10,"section":"CV and career tools","text":"Have you heard about Applicant Tracking Systems (ATS), which employers may use to screen CVs?","type":"radio","required":True,"options":["Yes, and I understand how they work","Yes, but I do not understand them well","I have heard about them but know very little","No, this is my first time hearing about them"]},
    {"id":"q11","number":11,"section":"CV and career tools","text":"Which tools would be most useful to you? Select all that apply.","type":"checkbox","required":True,"options":["Professional CV creation","CV improvement and rewriting","ATS compatibility checking","Matching my CV to a job description","Cover letter generation","Job discovery and job alerts","Interview preparation","Career guidance","Application tracking","Other"]},
    {"id":"q12","number":12,"section":"CV and career tools","text":"What frustrates you most about existing CV-building or job-search platforms?","type":"paragraph","required":False},
    {"id":"q13","number":13,"section":"CV and career tools","text":"If you could improve one thing about your job application experience, what would it be?","type":"paragraph","required":True},
    {"id":"q14","number":14,"section":"Willingness to pay","text":"Have you ever paid for a CV-writing service or career-related tool?","type":"radio","required":True,"options":["Yes","No","I considered it but could not afford it"]},
    {"id":"q15","number":15,"section":"Willingness to pay","text":"Would you consider paying for a tool that helps you create a professional CV and improve its relevance to specific job applications?","type":"radio","required":True,"options":["Definitely yes","Probably yes","Not sure","Probably not","Definitely not"]},
    {"id":"q16","number":16,"section":"Willingness to pay","text":"What would you consider a reasonable price for a professionally improved CV?","type":"radio","required":True,"options":["Free only","KSh 100–300","KSh 301–500","KSh 501–1,000","KSh 1,001–1,500","More than KSh 1,500"]},
    {"id":"q17","number":17,"section":"Willingness to pay","text":"Which payment option would you prefer?","type":"radio","required":True,"options":["M-Pesa","Debit or credit card","Bank transfer","Mobile money","Prefer free services"]},
    {"id":"q18","number":18,"section":"Willingness to pay","text":"What would convince you that a CV or career platform is worth paying for? Select all that apply.","type":"checkbox","required":True,"options":["Professional CV templates","Better ATS compatibility","More relevant job recommendations","Improved chances of getting shortlisted","Easy-to-use platform","Affordable pricing","Positive reviews and testimonials","Successful results from other users","Other"]},
    {"id":"q19","number":19,"section":"Optional follow-up","text":"Would you be willing to participate in a short online conversation to help us understand your job-search experience better?","type":"radio","required":True,"options":["Yes","No"]},
    {"id":"q20","number":20,"section":"Optional follow-up","text":"If yes, please provide your email address or WhatsApp number.","type":"text","required":False},
]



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

@survey_bp.route("/research/job-seeker-survey", methods=["GET", "POST"])
def job_seeker_survey():
    questions = get_survey_questions()
    if request.method == "POST":
        # Honeypot field: real users never see or fill this.
        if request.form.get("website", "").strip():
            abort(400)
        if request.form.get("research_consent") != "yes":
            flash("Please confirm the research consent notice before submitting.", "error")
            return render_template("survey/job_seeker.html", questions=questions,
                                   answers=request.form, marketing_opt_in=False), 400
        if session.get("cvforge_survey_submitted"):
            flash("A response has already been submitted from this browser. Thank you.", "info")
            return redirect(url_for("survey.survey_thanks"))
        user_id = current_user.id if current_user.is_authenticated else None
        if user_id and SurveyResponse.query.filter_by(user_id=user_id).first():
            flash("Our records show that you have already completed this survey. Thank you.", "info")
            return redirect(url_for("survey.survey_thanks"))

        answers = {}
        errors = []
        for q in questions:
            if q["type"] == "checkbox":
                value = request.form.getlist(q["id"])
            else:
                value = (request.form.get(q["id"]) or "").strip()
            if q["required"] and not value:
                errors.append(q["number"])
            if q.get("options"):
                allowed = set(q["options"])
                values = value if isinstance(value, list) else ([value] if value else [])
                if any(v not in allowed for v in values):
                    abort(400)
            if isinstance(value, str) and len(value) > 4000:
                errors.append(q["number"])
            answers[q["id"]] = value

        contact = (answers.get("q20") or "").strip()
        if answers.get("q19") == "Yes" and contact:
            if len(contact) > 180:
                errors.append(20)
            elif not ("@" in contact and re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", contact)
                      or len(re.sub(r"\D", "", contact)) >= 7):
                errors.append(20)
        if errors:
            flash("Please complete the required questions and check your answers.", "error")
            return render_template("survey/job_seeker.html", questions=questions,
                                   answers=request.form, marketing_opt_in=False), 400

        marketing_opt_in = request.form.get("marketing_opt_in") == "yes"
        if answers.get("q19") != "Yes":
            answers["q20"] = ""

        response = SurveyResponse(
            user_id=user_id,
            answers=answers,
            contact_detail=answers.get("q20") or None,
            followup_willing=answers.get("q19") == "Yes",
            research_consent_at=utcnow(),
            marketing_opt_in=marketing_opt_in,
            source=(request.args.get("source") or request.form.get("source") or "direct")[:80],
        )
        db.session.add(response)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            if user_id and SurveyResponse.query.filter_by(user_id=user_id).first():
                return redirect(url_for("survey.survey_thanks"))
            raise
        session["cvforge_survey_submitted"] = True
        return redirect(url_for("survey.survey_thanks"))

    if current_user.is_authenticated and SurveyResponse.query.filter_by(user_id=current_user.id).first():
        already_submitted = True
    else:
        already_submitted = bool(session.get("cvforge_survey_submitted"))
    return render_template("survey/job_seeker.html", questions=questions,
                           already_submitted=already_submitted, answers={},
                           marketing_opt_in=False)


@survey_bp.route("/research/job-seeker-survey/thanks")
def survey_thanks():
    return render_template("survey/thanks.html")
