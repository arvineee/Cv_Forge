"""Deterministic profession taxonomy for CVForge job discovery.

Classification is intentionally conservative: a listing is assigned a profession
only when its title or text contains a clear role/industry signal.
"""
import re

PROFESSIONS = {
    "Healthcare": ["clinical officer", "medical officer", "doctor", "physician", "nurse", "nursing", "pharmacist", "pharmacy", "medical laboratory", "lab technologist", "radiographer", "radiology", "dentist", "clinical", "public health", "healthcare", "health care", "midwife", "physiotherapist", "nutritionist"],
    "Education": ["teacher", "teaching", "lecturer", "tutor", "trainer", "education", "school principal", "academic", "curriculum"],
    "Information Technology": ["software", "developer", "programmer", "data analyst", "data scientist", "cybersecurity", "network engineer", "it support", "information technology", "systems administrator", "product manager", "ux designer", "ui designer", "cloud engineer"],
    "Engineering": ["engineer", "engineering", "technician", "mechanical", "electrical", "civil works", "structural", "maintenance engineer", "quantity surveyor"],
    "Finance & Accounting": ["accountant", "accounting", "finance", "auditor", "audit", "tax", "credit officer", "banking", "treasury", "actuary"],
    "Administration": ["administrator", "administration", "office assistant", "office manager", "secretary", "receptionist", "records officer", "executive assistant"],
    "Human Resources": ["human resources", "hr officer", "hr manager", "recruitment", "talent acquisition", "people operations", "payroll"],
    "Sales & Marketing": ["sales", "marketing", "brand", "communications", "public relations", "business development", "digital marketing", "social media", "customer acquisition"],
    "NGO & Development": ["programme officer", "program officer", "project officer", "project manager", "monitoring and evaluation", "m&e", "ngo", "non-profit", "humanitarian", "community development", "grants officer", "social worker"],
    "Hospitality & Tourism": ["hotel", "hospitality", "chef", "cook", "waiter", "waitress", "tourism", "travel consultant", "housekeeper", "front office"],
    "Legal": ["lawyer", "legal", "advocate", "paralegal", "compliance counsel", "legal officer"],
    "Customer Service": ["customer service", "customer care", "call centre", "contact centre", "customer support", "client service"],
    "Logistics & Transport": ["driver", "logistics", "transport", "supply chain", "procurement", "warehouse", "fleet", "shipping", "dispatcher"],
    "Construction & Property": ["construction", "architect", "foreman", "site supervisor", "real estate", "property manager", "land surveyor", "mason", "plumber", "electrician"],
    "Agriculture": ["agriculture", "agronomist", "farmer", "agribusiness", "veterinary", "livestock", "horticulture", "fisheries"],
    "Security": ["security guard", "security officer", "investigator", "loss prevention", "safety officer", "occupational health and safety", "hse officer"],
    "Media & Creative": ["journalist", "editor", "writer", "content creator", "graphic designer", "photographer", "video editor", "producer", "creative"],
    "Science & Research": ["researcher", "research assistant", "scientist", "laboratory", "biologist", "chemist", "statistician", "economist"],
}

LEVELS = {
    "Internship": ["intern", "internship", "attachment"],
    "Graduate / Entry level": ["graduate trainee", "graduate", "entry level", "junior", "trainee", "assistant"],
    "Mid-level": ["officer", "specialist", "analyst", "coordinator", "supervisor"],
    "Senior / Management": ["senior", "lead", "principal", "manager", "head of", "director", "chief", "executive"],
}


def _normal(value):
    return re.sub(r"[^a-z0-9+#]+", " ", (value or "").casefold()).strip()


def classify_profession(title, description="", supplied=""):
    supplied_norm = _normal(supplied)
    for profession in PROFESSIONS:
        if supplied_norm == _normal(profession):
            return profession
    title_norm = _normal(title)
    text_norm = title_norm + " " + _normal(description[:2500])
    # Prefer title matches and longer phrases; do not let a generic word in the
    # description override a more meaningful title match.
    matches = []
    for profession, terms in PROFESSIONS.items():
        for term in terms:
            needle = _normal(term)
            if needle and re.search(r"(?:^| )" + re.escape(needle) + r"(?:$| )", title_norm):
                matches.append((3, len(needle), profession))
            elif needle and re.search(r"(?:^| )" + re.escape(needle) + r"(?:$| )", text_norm):
                matches.append((1, len(needle), profession))
    return sorted(matches, reverse=True)[0][2] if matches else "Other"


def classify_level(title, description=""):
    title_norm = _normal(title)
    for level, terms in LEVELS.items():
        if any(_normal(term) in title_norm for term in terms):
            return level
    return "Experienced" if any(x in _normal(description[:1500]) for x in ("years of experience", "minimum of 5 years", "at least 5 years")) else "Not specified"


def classify_work_mode(title, description=""):
    text = _normal((title or "") + " " + (description or "")[:2500])
    if any(x in text for x in ("remote", "work from home", "home based", "fully distributed")):
        return "Remote"
    if "hybrid" in text:
        return "Hybrid"
    if any(x in text for x in ("on site", "onsite", "office based")):
        return "On-site"
    return "Not specified"
