import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation import normalize_priority, parse_attendees, validate_due_date, validate_owner


class ValidationTests(unittest.TestCase):
    def test_split_attendees(self):
        self.assertEqual(parse_attendees("Arun; Priya ; ;Karthik"), ["Arun", "Priya", "Karthik"])

    def test_owner_exact_attendee(self):
        self.assertEqual(validate_owner("Priya", "Arun;Priya;Karthik"), "Priya")

    def test_owner_case_insensitive(self):
        self.assertEqual(validate_owner("priya", "Arun;Priya"), "Priya")

    def test_owner_not_attendee(self):
        self.assertEqual(validate_owner("Rahul", "Arun;Priya"), "Unassigned")

    def test_owner_missing(self):
        self.assertEqual(validate_owner(None, "Arun;Priya"), "Unassigned")

    def test_valid_iso_date(self):
        self.assertEqual(validate_due_date("2027-01-08"), "2027-01-08")

    def test_invalid_calendar_date(self):
        self.assertEqual(validate_due_date("2027-02-30"), "Not stated")

    def test_relative_date_not_guessed(self):
        self.assertEqual(validate_due_date("next Friday"), "Not stated")

    def test_missing_date(self):
        self.assertEqual(validate_due_date(None), "Not stated")

    def test_valid_leap_day(self):
        self.assertEqual(validate_due_date("2028-02-29"), "2028-02-29")

    def test_priority_normalization(self):
        self.assertEqual(normalize_priority("high"), "High")

    def test_unknown_priority(self):
        self.assertEqual(normalize_priority("Urgent"), "Not stated")


if __name__ == "__main__":
    unittest.main()
