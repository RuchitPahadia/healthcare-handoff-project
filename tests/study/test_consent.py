"""The consent form covers every point of docs/PILOT_STUDY.md, on paper as in the document."""

import re
from html.parser import HTMLParser

import pytest

from app.study.place import CONSENT, ROOT

DOCUMENT = (ROOT / "docs" / "CONSENT_FORM.md").read_text(encoding="utf-8")
FORM = DOCUMENT.split("<!-- form -->")[1].split("<!-- end of form -->")[0]


class Words(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.inside = [], False

    def handle_starttag(self, tag, attrs):
        self.inside = self.inside or tag == "h2"  # after the title, which is not in the form

    def handle_data(self, data):
        if self.inside:
            self.found.append(data)


def words(text: str) -> list:
    return re.sub(r"^- |\*\*", "", text, flags=re.MULTILINE).split()


def test_the_printed_page_holds_the_same_text():
    page = Words()
    page.feed(CONSENT.read_text(encoding="utf-8"))

    assert words("".join(page.found)) == words(FORM)


@pytest.mark.parametrize("point", [
    "Student: ____", "Course and college: ____", "Contact of the student: ____",
    "Supervisor: ____", "Contact of the supervisor: ____", "about 35 minutes",
    "voluntary", "stop at any time without giving a reason", "marks", "friendship",
    "invented", "does not test your clinical ability", "Handoffs can contain mistakes",
    "At the end you are told which ones did", "Your answers, the times, your three ratings",
    "year of study", "No name is stored with the data, only a participant number",
    "kept here: ____", "can see it: ____", "deleted on: ____", "until this date: ____",
    "Signature and date: ____", "One copy is for you to keep",
])
def test_every_point_is_there(point):
    assert point in FORM


def test_the_page_needs_nothing_from_elsewhere():
    page = CONSENT.read_text(encoding="utf-8")

    assert not re.search(r"https?:|<script|<link|@import|url\(", page)
