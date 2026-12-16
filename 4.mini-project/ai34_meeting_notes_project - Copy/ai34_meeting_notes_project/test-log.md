# Test Log — AI-34 Meeting Notes Action Item Extractor

## Automated validation tests

Run command: `python -m unittest discover -s tests -v`

These tests cover attendee parsing, owner validation, explicit calendar-date validation, relative-date handling, leap years, and priority normalization.

| Test input / scenario | Expected result | Result |
|---|---|---|
| Semicolon-separated attendees with extra spaces | Names parsed correctly | Pending local run |
| Owner is an attendee | Accept attendee name | Pending local run |
| Owner matches attendee with different case | Accept canonical attendee name | Pending local run |
| Owner is not an attendee | `Unassigned` | Pending local run |
| Owner is missing | `Unassigned` | Pending local run |
| Valid ISO date | Keep date | Pending local run |
| Invalid calendar date (2027-02-30) | `Not stated` | Pending local run |
| Relative date (next Friday) | `Not stated`; do not guess | Pending local run |
| Missing due date | `Not stated` | Pending local run |
| Valid leap day (2028-02-29) | Keep date | Pending local run |
| Priority `high` | Normalize to `High` | Pending local run |
| Unknown priority | `Not stated` | Pending local run |

## End-to-end AI checks still required

With a valid Groq API key, analyse at least 10 meetings and compare every extracted item against its original notes. Include at least one relative-date note and one meeting with no decisions. Record actual Pass/Fail results here. Do not mark these as passed until they have been run.

## Prompt improvement

- Version 1: `prompts/meeting_analysis_prompt.txt`
- Version 2 change: `prompts/prompt_change_v2.txt` adds a stricter test that a task must contain a clear action/commitment and deliverable; discussion topics and suggestions alone should not become tasks.
- Re-test Version 2 against the same 10+ meeting inputs and record whether precision improved, worsened, or stayed the same. The result is intentionally left pending until a real Groq comparison is run.
