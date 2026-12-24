"""What people are called. The pages and the receiver check must use the same words.

A receiver is asked "Who owns the pending test?" and has to recognise the name they read
on the page, so every name shown anywhere comes from `labels`.
"""

import unicodedata
from collections import Counter
from typing import Dict

from sqlalchemy.orm import Session

from app.domain.receiver_check import normalise
from app.models.user import User

MAX_NAME = 100
NAME_RULE = (
    "Use 1 to 100 characters with at least one letter, and no @, brackets or invisible characters"
)


def clean_name(text: str) -> str:
    """One line of plain text. Raises ValueError with NAME_RULE.

    Brackets and @ are kept for `labels`: nobody can call themselves "Meera Iyer (doctor)".
    """
    if any(unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn") and not c.isspace() for c in text):
        raise ValueError(NAME_RULE)
    name = " ".join(unicodedata.normalize("NFKC", text).split())
    if not 1 <= len(name) <= MAX_NAME or not any(c.isalpha() for c in name) \
            or any(c in name for c in "@()[]{}<>"):
        raise ValueError(NAME_RULE)
    return name


def labels(db: Session) -> Dict[str, str]:
    """{user id: name to show}, for everyone, in the order of their email addresses.

    People whose names read the same to the check get their role added, and their address
    if that is not enough. Everyone is compared, not only the people on one page: a page
    that saw one "Meera Iyer" would otherwise not match a check that knows two. Accounts
    that are switched off count too, so switching one off changes nobody's name.
    """
    users = db.query(User.id, User.display_name, User.role, User.email).order_by(User.email).all()
    shown = {u.id: u.display_name for u in users}
    for longer in (lambda u: f"{u.display_name} ({u.role.value})",
                   lambda u: f"{u.display_name} ({u.email})"):
        count = Counter(normalise(name) for name in shown.values())
        shown.update({u.id: longer(u) for u in users if count[normalise(shown[u.id])] > 1})
    return shown
