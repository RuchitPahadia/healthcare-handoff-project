"""What people are called. The pages and the receiver check must use the same words.

A receiver is asked "Who owns the pending test?" and has to recognise the name they read
on the page, so every name shown anywhere comes from `labels`.
"""

import unicodedata
from collections import Counter
from typing import Dict

from sqlalchemy.orm import Session

from app.domain.receiver_check import normalise
from app.domain.text import visible_length
from app.models.user import User

MAX_NAME = 100
NAME_RULE = (
    "Use 1 to 100 characters with at least one letter, all letters from one alphabet, "
    "and no @, brackets or invisible characters"
)


def _shows(character: str) -> bool:
    """False for whatever a reader cannot see. The "a" gives an accent something to sit on."""
    return visible_length("a" + character) > 1


def _alphabets(text: str) -> set:
    """{"LATIN"}, {"DEVANAGARI"} and so on, from the names Unicode gives the letters."""
    return {unicodedata.name(c, "?").split()[0] for c in text
            if unicodedata.category(c) in ("Lu", "Ll", "Lt", "Lo")}


def clean_name(text: str) -> str:
    """One line of plain text. Raises ValueError with NAME_RULE.

    Brackets and @ are kept for `labels`: nobody can call themselves "Meera Iyer (doctor)".
    Latin letters may not be mixed with others, because a Cyrillic "e" looks like ours.
    """
    name = " ".join(unicodedata.normalize("NFKC", text).split())
    alphabets = _alphabets(name)
    if (
        not 1 <= len(name) <= MAX_NAME
        or not all(c.isspace() or _shows(c) for c in text + name)
        or any(c in "@<>" or unicodedata.category(c) in ("Ps", "Pe") for c in name)
        or not alphabets
        or ("LATIN" in alphabets and len(alphabets) > 1)
    ):
        raise ValueError(NAME_RULE)
    return name


def _compared(name: str) -> str:
    """As the check compares names, and without what nobody can see: old accounts are
    called by their address, which may hold such characters."""
    return normalise("".join(c for c in name if c.isspace() or _shows(c)))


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
        count = Counter(map(_compared, shown.values()))
        shown.update({u.id: longer(u) for u in users if count[_compared(shown[u.id])] > 1})
    return shown
