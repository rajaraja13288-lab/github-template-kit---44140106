# Meeting Notes Action Item Extractor (AI-34)

A Streamlit application that reads meeting-notes CSV files and uses the Groq API to produce three-line meeting summaries, action items, and open questions without an assigned owner.

## Dataset

The sample dataset is `data/meeting_notes.csv`. It contains 100 synthetic records and the required columns:

- `meeting_id`
- `meeting_date`
- `team`
- `attendees` (semicolon-separated names)
- `notes`

## Features

- CSV upload, required-column validation, and data preview.
- Meeting counts by team and meeting-date filtering using Pandas.
- Groq-powered extraction of `task`, `owner`, `due_date`, and `priority`.
- Three-line summary for each meeting.
- Detection of unresolved open questions without an owner.
- Owner and due-date filters for the combined action tracker.
- CSV download of the filtered action tracker.
- Clear handling of missing API keys, API errors, malformed JSON, and invalid input files.

## Requirements

- Python 3.10 or later recommended.
- A Groq API key.

## Run locally in VS Code

1. Open this folder in VS Code.
2. Create and activate a virtual environment:

   **Windows PowerShell**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and put your real key in the `GROQ_API_KEY` value.
5. Start the app:
   ```bash
   streamlit run app.py
   ```
6. Open the local URL printed in the terminal (normally `http://localhost:8501`).

## Groq model

The default model is `llama-3.3-70b-versatile`. The app uses the official Groq Python SDK. To change the model, set the `GROQ_MODEL` environment variable to an active model available to your Groq account.

## Important validation rules

- The AI's suggested owner is accepted only if that person appears in the corresponding row's `attendees` list. Otherwise the app stores `Unassigned`.
- The app accepts only real dates in explicit `YYYY-MM-DD` format. Missing, relative, ambiguous, or invalid dates are stored as `Not stated`.
- Priority values outside `High`, `Medium`, and `Low` are stored as `Not stated`.
- Pandas performs all counts, tables, and filters. The model is not used for arithmetic or filtering.
- Each Groq request receives only the required five meeting fields for a batch of up to five rows, not the entire CSV.

## API key security

Never put a real API key in Python source code or commit it to GitHub. For local development, use `.env` (ignored by Git). For Streamlit Community Cloud, add `GROQ_API_KEY` in the app's Secrets settings.

## Project structure

```text
meeting-notes-action-extractor/
├── app.py
├── validation.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── data/
│   └── meeting_notes.csv
├── prompts/
│   ├── meeting_analysis_prompt.txt
│   └── prompt_change_v2.txt
└── tests/
    └── test_validation.py
```

## Testing

Run validation tests with:

```bash
python -m unittest discover -s tests -v
```

The test log records automated validation checks. Separately run the Streamlit app with a valid Groq key and compare at least 10 AI-extracted items with the source notes before submitting the project.
