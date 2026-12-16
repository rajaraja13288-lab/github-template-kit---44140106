from __future__ import annotations

from datetime import date
import re
from typing import Any


def parse_attendees(attendees: str) -> list[str]:
    """Split semicolon-separated attendees and ignore empty entries."""
    if not isinstance(attendees, str):
        return []
    return [name.strip() for name in attendees.split(";") if name.strip()]


def validate_owner(candidate: Any, attendees: str) -> str:
    """Accept an owner only when that exact person is listed as an attendee."""
    if candidate is None:
        return "Unassigned"
    candidate_text = str(candidate).strip()
    if not candidate_text or candidate_text.lower() in {"unassigned", "none", "null", "not stated"}:
        return "Unassigned"
    for attendee in parse_attendees(attendees):
        if attendee.casefold() == candidate_text.casefold():
            return attendee
    return "Unassigned"


def validate_due_date(candidate: Any) -> str:
    """Return a valid explicit YYYY-MM-DD date, otherwise 'Not stated'."""
    if candidate is None:
        return "Not stated"
    candidate_text = str(candidate).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate_text):
        return "Not stated"
    try:
        return date.fromisoformat(candidate_text).isoformat()
    except ValueError:
        return "Not stated"


def normalize_priority(candidate: Any) -> str:
    if candidate is None:
        return "Not stated"
    value = str(candidate).strip().casefold()
    priorities = {"high": "High", "medium": "Medium", "low": "Low"}
    return priorities.get(value, "Not stated")
