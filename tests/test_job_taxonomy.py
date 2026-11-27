from app.services.job_taxonomy import classify_profession, classify_level, classify_work_mode


def test_healthcare_roles_are_classified():
    assert classify_profession("Clinical Officer") == "Healthcare"
    assert classify_profession("Registered Nurse", "Provide inpatient nursing care") == "Healthcare"


def test_technology_and_finance_roles_are_classified():
    assert classify_profession("Senior Python Developer") == "Information Technology"
    assert classify_profession("Finance and Accounts Assistant") == "Finance & Accounting"


def test_unrelated_roles_are_not_forced_into_a_profession():
    assert classify_profession("General Worker", "") == "Other"


def test_level_and_work_mode_are_inferred():
    assert classify_level("Clinical Attachment Intern") == "Internship"
    assert classify_work_mode("Remote Customer Support Officer") == "Remote"
    assert classify_work_mode("Hybrid HR Manager") == "Hybrid"
