"""Explainable, no-AI CV-to-vacancy relevance scoring for job discovery.

This is a discovery aid, not a hiring probability or an ATS prediction. It uses
only information explicitly present in the user's saved CV and the vacancy text.
"""
import re
from collections.abc import Mapping

from app.services.job_taxonomy import classify_profession

STOP_WORDS = {
    "about", "above", "after", "again", "against", "also", "among", "and", "any", "are", "because",
    "been", "before", "being", "below", "between", "both", "but", "can", "could", "each", "from",
    "have", "having", "into", "its", "more", "most", "must", "only", "other", "our", "over",
    "role", "shall", "should", "such", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "those", "through", "under", "upon", "very", "what", "when", "where",
    "which", "while", "will", "with", "within", "without", "work", "working", "you", "your", "years",
    "experience", "responsibilities", "requirements", "qualification", "qualifications", "candidate",
    "applicant", "position", "job", "employer", "company", "team", "successful", "ability", "knowledge",
}


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _flatten(value):
    """Flatten common CV JSON shapes without exposing private contact details."""
    out = []
    if isinstance(value, str):
        if value.strip():
            out.append(value.strip())
    elif isinstance(value, Mapping):
        for key, item in value.items():
            if str(key).casefold() in {"email", "phone", "photo", "linkedin", "portfolio", "github", "address", "full_name"}:
                continue
            out.extend(_flatten(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            out.extend(_flatten(item))
    return out


def _terms(text):
    words = re.findall(r"[a-z][a-z0-9+#.-]{1,}", (text or "").casefold())
    return {w.strip(".-") for w in words if len(w.strip(".-")) > 2 and w not in STOP_WORDS}


def _cv_profile(resume):
    personal = resume.personal_info if isinstance(resume.personal_info, dict) else {}
    title = _clean(personal.get("job_title"))
    summary = _clean(resume.professional_summary)
    skill_items = _flatten(resume.skills)
    experience_items = _flatten(resume.work_experience)
    education_items = _flatten(resume.education)
    certification_items = _flatten(resume.certifications)
    skill_phrases = {_clean(x).casefold() for x in skill_items if len(_clean(x)) > 1}
    profile_text = " ".join([title, summary] + experience_items + education_items + certification_items + skill_items)
    profession = classify_profession(title, summary + " " + " ".join(experience_items))
    return {
        "title": title,
        "profession": profession,
        "skills": skill_phrases,
        "terms": _terms(profile_text),
        "experience_terms": _terms(" ".join(experience_items)),
    }


def score_job_for_resume(resume, job):
    """Return a 0-100 relevance estimate and concise evidence for one vacancy."""
    profile = _cv_profile(resume)
    job_title = _clean(getattr(job, "title", ""))
    job_text = " ".join([job_title, _clean(getattr(job, "description", ""))])
    job_terms = _terms(job_text)
    job_profession = _clean(getattr(job, "profession", "")) or classify_profession(job_title, job_text)

    # Explicit CV skill phrases are the strongest signal; token overlap is
    # deliberately capped so generic vocabulary cannot dominate the score.
    matched_skills = sorted(skill for skill in profile["skills"] if skill and skill in job_text.casefold())
    skill_tokens = set()
    for skill in profile["skills"]:
        skill_tokens.update(_terms(skill))
    token_overlap = profile["terms"] & job_terms
    specific_overlap = skill_tokens & job_terms

    skill_score = min(45, round(45 * len(specific_overlap) / max(1, min(len(skill_tokens), 12)))) if skill_tokens else 0
    if not skill_tokens:
        skill_score = min(25, round(25 * len(token_overlap) / max(1, min(len(profile["terms"]), 25))))
    elif not matched_skills and specific_overlap:
        skill_score = min(skill_score, 30)

    profession_match = bool(profile["profession"] != "Other" and profile["profession"] == job_profession)
    profession_score = 25 if profession_match else 0

    title_terms = _terms(profile["title"])
    vacancy_title_terms = _terms(job_title)
    title_overlap = title_terms & vacancy_title_terms
    title_score = min(20, round(20 * len(title_overlap) / max(1, len(title_terms)))) if title_terms else 0

    experience_overlap = profile["experience_terms"] & job_terms
    experience_score = min(10, round(10 * len(experience_overlap) / max(1, min(len(profile["experience_terms"]), 10)))) if profile["experience_terms"] else 0

    # CV education/certification language can contribute a small signal.
    education_terms = _terms(" ".join(_flatten(resume.education) + _flatten(resume.certifications)))
    education_overlap = education_terms & job_terms
    education_score = min(5, round(5 * len(education_overlap) / max(1, min(len(education_terms), 10)))) if education_terms else 0

    score = max(0, min(100, profession_score + skill_score + title_score + experience_score + education_score))
    reasons = []
    if profession_match:
        reasons.append(f"Profession aligns: {job_profession}")
    if matched_skills:
        reasons.append("CV skills found: " + ", ".join(matched_skills[:5]))
    elif specific_overlap:
        reasons.append(f"{len(specific_overlap)} skill-related terms overlap")
    if title_overlap:
        reasons.append("Related role wording: " + ", ".join(sorted(title_overlap)[:4]))
    if not reasons:
        reasons.append("Limited direct evidence found; review the vacancy manually")
    return {
        "score": score,
        "profession_match": profession_match,
        "matched_skills": matched_skills[:8],
        "reasons": reasons[:3],
        "label": "Strong alignment" if score >= 70 else "Potential fit" if score >= 45 else "Lower alignment",
    }
