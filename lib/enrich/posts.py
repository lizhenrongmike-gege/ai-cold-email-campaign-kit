"""Retrieval seam for Phase B: a scraped/retrieved Post, plus authorship verification so a web item
is only ever attributed to the target person when it is genuinely theirs."""
import re
from dataclasses import dataclass


@dataclass
class Post:
    text: str
    author: str = ""
    url: str = ""
    date: str = ""
    source: str = ""     # company_linkedin | person_linkedin | web


def _handle(linkedin_url):
    m = re.search(r"/in/([^/?#]+)", linkedin_url or "")
    return (m.group(1) if m else "").lower()


def is_authored_by(post, person_name, person_linkedin=""):
    name = (person_name or "").strip().lower()
    if name and name == (post.author or "").strip().lower():
        return True
    handle = _handle(person_linkedin)
    if handle and handle in (post.url or "").lower():
        return True
    return False
