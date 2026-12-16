from __future__ import annotations

import json
import os
import io
import re
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

from validation import normalize_priority, validate_due_date, validate_owner


# Load local .env values during development. On Streamlit Community Cloud,
# add GROQ_API_KEY in App settings > Secrets instead.
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
REQUIRED_COLUMNS = ["meeting_id", "meeting_date", "team", "attendees", "notes"]
MODEL_NAME = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
BATCH_SIZE = 5

st.set_page_config(
    page_title="Meeting Notes Action Item Extractor",
    page_icon="📝",
    layout="wide",
)


@st.cache_resource
def create_groq_client(api_key: str) -> Groq:
    """Create one reusable Groq client for this Streamlit session."""
    return Groq(api_key=api_key)


def get_api_key() -> str | None:
    """Read the Groq key from Streamlit secrets first, then from .env."""
    key = os.getenv("GROQ_API_KEY")
    try:
        key = st.secrets.get("GROQ_API_KEY") or key
    except Exception:
        # st.secrets may not exist when running locally without a secrets file.
        pass
    return key.strip() if isinstance(key, str) and key.strip() else None


def read_system_prompt() -> str:
    prompt_path = BASE_DIR / "prompts" / "meeting_analysis_prompt.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(
            "Prompt file is missing: prompts/meeting_analysis_prompt.txt"
        )
    prompt = prompt_path.read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError("The meeting analysis prompt file is empty.")
    return prompt


def parse_json_response(response_text: str) -> dict[str, Any]:
    """Parse JSON even if the model surrounds it with a Markdown code fence."""
    cleaned = response_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace < 0 or last_brace <= first_brace:
            raise ValueError("The AI response did not contain a valid JSON object.")
        parsed = json.loads(cleaned[first_brace : last_brace + 1])
    if not isinstance(parsed, dict):
        raise ValueError("The AI response must be a JSON object.")
    return parsed


def analyse_batch(client: Groq, records: list[dict[str, str]], system_prompt: str) -> dict[str, Any]:
    """Send only the five required meeting fields to Groq."""
    user_payload = {
        "meetings": [
            {column: record.get(column, "") for column in REQUIRED_COLUMNS}
            for record in records
        ]
    }
    completion = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    "Analyse these meeting records. Return exactly one result for each "
                    "meeting_id. Return JSON only, following the required schema.\n\n"
                    + json.dumps(user_payload, ensure_ascii=False)
                ),
            },
        ],
    )
    content = completion.choices[0].message.content
    if not content:
        raise ValueError("Groq returned an empty response.")
    return parse_json_response(content)


def prepare_results(
    ai_data: dict[str, Any], source_records: list[dict[str, str]]
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    """Validate model output against source attendees and real calendar dates."""
    expected_ids = {record["meeting_id"] for record in source_records}
    source_by_id = {record["meeting_id"]: record for record in source_records}

    meeting_results: list[dict[str, str]] = []
    action_rows: list[dict[str, str]] = []
    question_rows: list[dict[str, str]] = []

    returned_meetings = ai_data.get("meetings", [])
    if not isinstance(returned_meetings, list):
        raise ValueError("The AI response field 'meetings' must be a list.")

    for result in returned_meetings:
        if not isinstance(result, dict):
            continue
        meeting_id = str(result.get("meeting_id", "")).strip()
        if meeting_id not in expected_ids:
            continue

        source = source_by_id[meeting_id]
        summary = result.get("summary", "")
        if isinstance(summary, list):
            summary = "\n".join(str(line).strip() for line in summary[:3])
        else:
            summary = str(summary or "").strip()

        meeting_results.append(
            {
                "meeting_id": meeting_id,
                "meeting_date": source["meeting_date"],
                "team": source["team"],
                "summary": summary,
            }
        )

        items = result.get("action_items", [])
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                task = str(item.get("task", "")).strip()
                if not task:
                    continue
                action_rows.append(
                    {
                        "meeting_id": meeting_id,
                        "team": source["team"],
                        "task": task,
                        # Never accept a model-generated owner unless they are an attendee.
                        "owner": validate_owner(item.get("owner"), source["attendees"]),
                        # Relative or invalid dates are returned as Not stated.
                        "due_date": validate_due_date(item.get("due_date")),
                        "priority": normalize_priority(item.get("priority")),
                    }
                )

        questions = result.get("open_questions", [])
        if isinstance(questions, list):
            for question in questions:
                question_text = str(question).strip()
                if question_text:
                    question_rows.append(
                        {
                            "meeting_id": meeting_id,
                            "team": source["team"],
                            "question": question_text,
                            "owner": "Unassigned",
                        }
                    )

    return meeting_results, action_rows, question_rows


def validate_csv(uploaded_file: Any) -> pd.DataFrame:
    """Read and validate the CSV uploaded by the user."""
    if uploaded_file is None:
        raise ValueError("Please upload a CSV file.")
    try:
        file_bytes = uploaded_file.getvalue() if hasattr(uploaded_file, "getvalue") else uploaded_file.read()
        if not file_bytes:
            raise ValueError("The uploaded CSV file is empty.")
        dataframe = pd.read_csv(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ValueError(f"Could not read the CSV file: {exc}") from exc

    if dataframe.empty:
        raise ValueError("The CSV contains column headers but no meeting rows.")

    missing = [column for column in REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    dataframe = dataframe[REQUIRED_COLUMNS].copy()
    for column in REQUIRED_COLUMNS:
        dataframe[column] = dataframe[column].fillna("").astype(str).str.strip()

    if (dataframe["meeting_id"] == "").any():
        raise ValueError("Every row must have a meeting_id.")
    if dataframe["meeting_id"].duplicated().any():
        raise ValueError("meeting_id values must be unique. Please correct duplicate IDs.")
    if (dataframe["notes"] == "").all():
        raise ValueError("The notes column does not contain any meeting notes.")

    dataframe["meeting_date_parsed"] = pd.to_datetime(
        dataframe["meeting_date"], errors="coerce"
    )
    return dataframe


def build_analysis_records(dataframe: pd.DataFrame) -> list[dict[str, str]]:
    records = []
    for _, row in dataframe.iterrows():
        records.append(
            {
                "meeting_id": row["meeting_id"],
                "meeting_date": row["meeting_date"],
                "team": row["team"],
                "attendees": row["attendees"],
                "notes": row["notes"],
            }
        )
    return records


def run_analysis(
    client: Groq, selected_records: list[dict[str, str]], system_prompt: str
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], list[str]]:
    all_meetings: list[dict[str, str]] = []
    all_actions: list[dict[str, str]] = []
    all_questions: list[dict[str, str]] = []
    errors: list[str] = []

    batches = [
        selected_records[i : i + BATCH_SIZE]
        for i in range(0, len(selected_records), BATCH_SIZE)
    ]
    progress = st.progress(0.0, text="Preparing meeting analysis...")

    for index, batch in enumerate(batches, start=1):
        try:
            response = analyse_batch(client, batch, system_prompt)
            meetings, actions, questions = prepare_results(response, batch)
            all_meetings.extend(meetings)
            all_actions.extend(actions)
            all_questions.extend(questions)

            returned_ids = {row["meeting_id"] for row in meetings}
            expected_ids = {row["meeting_id"] for row in batch}
            missing_ids = sorted(expected_ids - returned_ids)
            if missing_ids:
                errors.append(
                    "No summary returned for meeting(s): " + ", ".join(missing_ids)
                )
        except Exception as exc:
            errors.append(f"Batch {index}: {type(exc).__name__}: {exc}")
        progress.progress(index / len(batches), text=f"Analysed batch {index} of {len(batches)}")

    progress.empty()
    return all_meetings, all_actions, all_questions, errors


# ------------------------------- PAGE UI ----------------------------------
st.title("Meeting Notes Action Item Extractor")
st.caption("Upload meeting notes, extract accountable action items, and review open questions.")

with st.sidebar:
    st.header("Project settings")
    st.write(f"**Groq model:** `{MODEL_NAME}`")
    st.write("**Batch size:** 5 meetings per API request")
    st.info("Owners are checked against each meeting's attendees. Invalid or relative due dates are marked Not stated.")

uploaded = st.file_uploader("Upload meeting_notes.csv", type=["csv"])

if uploaded is None:
    sample_path = BASE_DIR / "data" / "meeting_notes.csv"
    if sample_path.exists():
        st.info("No file uploaded. Showing the included sample dataset.")
        try:
            dataframe = validate_csv(sample_path.open("rb"))
        except ValueError as exc:
            st.error(str(exc))
            st.stop()
    else:
        st.warning("Upload a CSV file to begin.")
        st.stop()
else:
    try:
        dataframe = validate_csv(uploaded)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()

st.subheader("1. Dataset preview and filters")
valid_dates = dataframe["meeting_date_parsed"].dropna()
if not valid_dates.empty:
    min_date = valid_dates.min().date()
    max_date = valid_dates.max().date()
else:
    min_date = max_date = None

filter_col1, filter_col2 = st.columns([1, 2])
with filter_col1:
    available_teams = sorted(team for team in dataframe["team"].unique() if team)
    selected_teams = st.multiselect("Filter by team", available_teams, default=available_teams)
with filter_col2:
    if min_date and max_date:
        selected_range = st.date_input(
            "Meeting date range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
    else:
        selected_range = None

filtered = dataframe[dataframe["team"].isin(selected_teams)].copy()
if selected_range and isinstance(selected_range, (tuple, list)) and len(selected_range) == 2:
    start_date, end_date = selected_range
    filtered = filtered[
        filtered["meeting_date_parsed"].between(
            pd.Timestamp(start_date), pd.Timestamp(end_date), inclusive="both"
        )
    ]
elif selected_range and isinstance(selected_range, (tuple, list)) and len(selected_range) == 1:
    filtered = filtered[
        filtered["meeting_date_parsed"].dt.date == selected_range[0]
    ]

metric1, metric2, metric3 = st.columns(3)
metric1.metric("Meetings in dataset", f"{len(dataframe):,}")
metric2.metric("Filtered meetings", f"{len(filtered):,}")
metric3.metric("Teams", f"{filtered['team'].nunique():,}")

team_counts = (
    filtered.groupby("team", dropna=False)
    .size()
    .reset_index(name="meeting_count")
    .sort_values("meeting_count", ascending=False)
)
left, right = st.columns(2)
with left:
    st.markdown("**Meetings per team**")
    st.dataframe(team_counts, hide_index=True, use_container_width=True)
with right:
    st.markdown("**Meeting records**")
    st.dataframe(
        filtered.drop(columns=["meeting_date_parsed"]),
        hide_index=True,
        use_container_width=True,
    )

st.subheader("2. AI meeting analysis")
analysis_scope = st.radio(
    "Choose which filtered meetings to analyse",
    ["First 10 filtered meetings", "All filtered meetings", "Select meetings manually"],
    horizontal=True,
)
filtered_records = build_analysis_records(filtered)
if analysis_scope == "First 10 filtered meetings":
    selected_records = filtered_records[:10]
elif analysis_scope == "All filtered meetings":
    selected_records = filtered_records
else:
    selected_ids = st.multiselect(
        "Select meeting IDs",
        [record["meeting_id"] for record in filtered_records],
        default=[record["meeting_id"] for record in filtered_records[:5]],
    )
    selected_records = [r for r in filtered_records if r["meeting_id"] in selected_ids]

st.caption(f"Selected for analysis: {len(selected_records)} meeting(s). Each API request processes up to {BATCH_SIZE} meetings.")

api_key = get_api_key()
if not api_key:
    st.warning(
        "Groq API key not found. Add GROQ_API_KEY to a local .env file or "
        "Streamlit secrets before running AI analysis."
    )

button_col1, button_col2 = st.columns([1, 1])
with button_col1:
    analyse_clicked = st.button(
        "Analyse selected meetings",
        type="primary",
        disabled=not api_key or not selected_records,
        use_container_width=True,
    )
with button_col2:
    clear_clicked = st.button("Clear previous results", use_container_width=True)

if clear_clicked:
    st.session_state.pop("analysis_results", None)
    st.rerun()

if analyse_clicked:
    try:
        client = create_groq_client(api_key)
        prompt = read_system_prompt()
        with st.spinner("Contacting Groq and validating the results..."):
            meetings, actions, questions, errors = run_analysis(
                client, selected_records, prompt
            )
        st.session_state["analysis_results"] = {
            "meetings": meetings,
            "actions": actions,
            "questions": questions,
            "errors": errors,
        }
    except FileNotFoundError as exc:
        st.error(str(exc))
    except Exception as exc:
        st.error(f"Could not start the analysis: {type(exc).__name__}: {exc}")

results = st.session_state.get("analysis_results")
if results:
    st.subheader("3. Meeting summaries")
    if results["meetings"]:
        for meeting in results["meetings"]:
            with st.expander(
                f"{meeting['meeting_id']} | {meeting['team']} | {meeting['meeting_date']}"
            ):
                summary_lines = [line.strip() for line in meeting["summary"].splitlines() if line.strip()]
                if summary_lines:
                    st.write("\n".join(summary_lines[:3]))
                else:
                    st.warning("No summary was returned for this meeting.")
    else:
        st.info("No meeting summaries are available yet.")

    st.subheader("4. Combined action tracker")
    actions_df = pd.DataFrame(
        results["actions"],
        columns=["meeting_id", "team", "task", "owner", "due_date", "priority"],
    )
    if not actions_df.empty:
        owner_options = sorted(actions_df["owner"].dropna().unique().tolist())
        selected_owners = st.multiselect(
            "Filter by owner", owner_options, default=owner_options
        )
        include_no_date = st.checkbox("Include items with due date 'Not stated'", value=True)
        valid_due_dates = pd.to_datetime(
            actions_df.loc[actions_df["due_date"] != "Not stated", "due_date"],
            errors="coerce",
        ).dropna()
        date_range = None
        if not valid_due_dates.empty:
            date_range = st.date_input(
                "Filter by due date",
                value=(valid_due_dates.min().date(), valid_due_dates.max().date()),
                min_value=valid_due_dates.min().date(),
                max_value=valid_due_dates.max().date(),
                key="action_due_date_range",
            )

        action_view = actions_df[actions_df["owner"].isin(selected_owners)].copy()
        if not include_no_date:
            action_view = action_view[action_view["due_date"] != "Not stated"]
        if date_range and isinstance(date_range, (tuple, list)) and len(date_range) == 2:
            due_parsed = pd.to_datetime(action_view["due_date"], errors="coerce")
            action_view = action_view[
                due_parsed.isna()
                | due_parsed.dt.date.between(date_range[0], date_range[1])
            ]

        st.metric("Action items in filtered tracker", f"{len(action_view):,}")
        st.dataframe(action_view, hide_index=True, use_container_width=True)
        st.download_button(
            "Download action tracker as CSV",
            data=action_view.to_csv(index=False).encode("utf-8"),
            file_name="action_tracker.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.info("No action items were extracted from the analysed meetings.")

    st.subheader("5. Open questions without an owner")
    questions_df = pd.DataFrame(
        results["questions"],
        columns=["meeting_id", "team", "question", "owner"],
    )
    if questions_df.empty:
        st.success("No unassigned open questions were detected.")
    else:
        st.dataframe(questions_df, hide_index=True, use_container_width=True)

    if results["errors"]:
        with st.expander("Analysis warnings and API errors"):
            for error in results["errors"]:
                st.warning(error)

st.divider()
st.caption("AI-generated output must be reviewed before it is used as an official task tracker.")
