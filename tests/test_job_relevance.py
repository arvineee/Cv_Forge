from types import SimpleNamespace

from app.services.job_relevance import score_job_for_resume


def test_relevance_rewards_matching_profession_and_skills():
    cv = SimpleNamespace(
        personal_info={"job_title": "Clinical Officer"},
        professional_summary="Clinical officer experienced in primary healthcare and emergency care.",
        skills=["patient assessment", "emergency care", "clinical documentation", "triage"],
        work_experience=[{"role": "Clinical Officer", "description": "Patient assessment and emergency care in outpatient department."}],
        education=[{"qualification": "Diploma in Clinical Medicine"}],
        certifications=["Basic Life Support"],
    )
    matching_job = SimpleNamespace(
        title="Clinical Officer",
        profession="Healthcare",
        description="Provide patient assessment, emergency care, triage and clinical documentation. Diploma in Clinical Medicine required.",
    )
    unrelated_job = SimpleNamespace(
        title="Senior Accountant",
        profession="Finance & Accounting",
        description="Prepare financial statements, reconcile accounts and manage tax compliance.",
    )

    good = score_job_for_resume(cv, matching_job)
    weak = score_job_for_resume(cv, unrelated_job)

    assert good["score"] > weak["score"]
    assert good["profession_match"] is True
    assert "patient assessment" in good["matched_skills"]
    assert 0 <= good["score"] <= 100


def test_relevance_handles_cv_without_skills_or_title():
    cv = SimpleNamespace(
        personal_info={}, professional_summary="", skills=[],
        work_experience=[], education=[], certifications=[],
    )
    job = SimpleNamespace(title="Office Assistant", profession="Administration", description="Support daily office operations.")
    result = score_job_for_resume(cv, job)
    assert result["score"] == 0
    assert result["label"] == "Lower alignment"
