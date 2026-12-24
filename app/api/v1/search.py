"""The search box of the handoff and patient lists."""

from sqlalchemy import or_

from app.models.patient import Patient

MAX_SEARCH = 200


def patient_matches(q: str):
    """Part of the name or the MRN, ignoring case; % and _ mean themselves. None if blank."""
    text = q.strip()
    if not text:
        return None
    return or_(Patient.name.icontains(text, autoescape=True),
               Patient.mrn.icontains(text, autoescape=True))
