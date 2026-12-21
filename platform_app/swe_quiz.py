"""FastAPI replacement for SWE Quiz's Express/Prisma API and Next UI."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "SWE_QUIZ" / "scenarios_simpler_plus_extras.json"
STATIC = ROOT / "platform_app" / "swe_quiz_static"

#: Hard limits on what a single submission may carry (see IMPROVEMENTS #46).
MAX_SELECTION_KEYS = 200
MAX_SELECTION_CHARS = 128
#: Default and maximum page size for list endpoints (see IMPROVEMENTS #75).
MAX_PAGE_SIZE = 100
#: Furthest ``offset`` a list request may ask for; stops deep-scan abuse.
MAX_OFFSET = 10_000

TAGS_METADATA = [
    {"name": "meta", "description": "Module health and metadata."},
    {
        "name": "scenarios",
        "description": "Browse scenario summaries and load one playable scenario (scores stripped).",
    },
    {
        "name": "submissions",
        "description": "Grade a submission and read a saved graded submission back.",
    },
    {"name": "frontend", "description": "The SWE Quiz single-page app shell and its client-side routes."},
]


def slugify_option(value: str, index: int) -> str:
    """Return the stable option id derived from its label."""
    return _slug(value, index)


def _slug(value: str, index: int) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or f"option-{index}"
    return base[:45]


def _load_scenarios() -> dict[str, dict[str, Any]]:
    raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    result: dict[str, dict[str, Any]] = {}
    for item in raw:
        questions = []
        for q_index, question in enumerate(item.get("questions", [])):
            options = []
            used: set[str] = set()
            for option_index, option in enumerate(question.get("options", [])):
                option_id = _slug(str(option.get("option", "")), option_index)
                if option_id in used:
                    option_id = f"{option_id}-{option_index}"
                used.add(option_id)
                options.append(
                    {
                        "id": option_id,
                        "label": option.get("option", ""),
                        "rating": option.get("rating", "Poor"),
                        "score": float(option.get("score", 0)),
                        "justification": option.get("justification", ""),
                    }
                )
            questions.append(
                {
                    "id": question.get("id", f"question-{q_index}"),
                    "prompt": question.get("prompt", "Choose an option."),
                    "options": options,
                }
            )
        result[item["id"]] = {
            "id": item["id"],
            "title": item.get("title", "Untitled scenario"),
            "difficulty": item.get("level", "unknown"),
            "description": {
                "summary": item.get("summary", ""),
                "objectives": item.get("objectives", []),
                "key_priorities": item.get("key_priorities", []),
                "user_stories": item.get("user_stories", []),
                "scale_and_performance": item.get("scale_and_performance", {}),
                "security_and_compliance": item.get("security_and_compliance", {}),
            },
            "questions": questions,
        }
    return result


SCENARIOS = _load_scenarios()
from platform_app.store import store  # noqa: E402

app = FastAPI(
    title="SWE Quiz",
    description=(
        "Scored scenario quiz for software-engineering trade-offs. Each scenario carries "
        "A–D design decisions rated 1–5; submissions are graded and stored in SQLite."
    ),
    version="0.3.0",
    openapi_tags=TAGS_METADATA,
)


class HealthOut(BaseModel):
    """``GET /api/health`` response."""

    status: str
    service: str


class ScenarioSummaryOut(BaseModel):
    """Compact scenario row used by the list screen."""

    id: str
    title: str
    difficulty: str
    summary: str
    question_count: int


class ScenarioListOut(BaseModel):
    """Paged list of scenario summaries; ``total`` counts before slicing."""

    scenarios: list[ScenarioSummaryOut]
    total: int
    limit: int
    offset: int


class ScenarioDescriptionOut(BaseModel):
    """Background material for a scenario (no scores)."""

    summary: str
    objectives: list[str] = []
    key_priorities: list[str]
    user_stories: list[str]
    scale_and_performance: dict[str, Any]
    security_and_compliance: dict[str, Any]


class OptionOut(BaseModel):
    """Playable option: id + label only (scores stay server-side)."""

    id: str
    label: str


class QuestionOut(BaseModel):
    """One decision prompt with its playable options."""

    id: str
    prompt: str
    options: list[OptionOut]


class ScenarioOut(BaseModel):
    """Playable scenario: description plus questions, without grading data."""

    id: str
    title: str
    difficulty: str
    description: ScenarioDescriptionOut
    questions: list[QuestionOut]


class OptionReasonOut(BaseModel):
    """One option of a graded question, with the reason it is weaker (or best)."""

    id: str
    label: str
    rating: str
    score: float
    justification: str
    is_best: bool = False
    is_selected: bool = False


class FeedbackEntryOut(BaseModel):
    """Per-question grading outcome, including the best answer for review."""

    question_id: str
    selected_option_id: str | None
    selected_option_label: str
    rating: str
    score: float
    is_best: bool
    justification: str
    best_option_id: str | None = None
    best_option_label: str | None = None
    best_rating: str | None = None
    best_score: float | None = None
    best_justification: str | None = None
    options: list[OptionReasonOut] = []


class SubmissionResultOut(BaseModel):
    """``POST /api/scenarios/{scenario_id}/submit`` response."""

    submission_id: str
    score: float
    max_score: float
    percent: int
    feedback: dict[str, FeedbackEntryOut]


class SubmissionOut(BaseModel):
    """A stored graded submission, enriched with derived totals."""

    id: str
    scenario_id: str
    score: float
    selections: dict[str, str]
    feedback: dict[str, Any]
    created_at: float
    max_score: float
    percent: int
    decisions: int


class SubmissionDetailOut(BaseModel):
    """Saved submission plus the scenario it was graded against."""

    submission: SubmissionOut
    scenario: ScenarioOut


class SubmissionIn(BaseModel):
    """Body of ``POST /api/scenarios/{id}/submit``.

    ``selections`` maps question id -> option id; unknown ids are ignored later.
    ``question_ids`` is optional and scopes grading to a subset (practice mode).
    """

    selections: dict[str, str] = Field(default_factory=dict)
    question_ids: list[str] | None = None

    @field_validator("selections")
    @classmethod
    def _cap_selections(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > MAX_SELECTION_KEYS:
            raise ValueError(f"selections may contain at most {MAX_SELECTION_KEYS} keys")
        for question_id, option_id in value.items():
            if len(question_id) > MAX_SELECTION_CHARS:
                raise ValueError(f"question id exceeds {MAX_SELECTION_CHARS} characters")
            if len(option_id) > MAX_SELECTION_CHARS:
                raise ValueError(f"option id exceeds {MAX_SELECTION_CHARS} characters")
        return value

    @field_validator("question_ids")
    @classmethod
    def _cap_question_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(value) > MAX_SELECTION_KEYS:
            raise ValueError(f"question_ids may contain at most {MAX_SELECTION_KEYS} keys")
        return value


def _best_option(question: dict[str, Any]) -> dict[str, Any] | None:
    """Return the highest-scoring option of a question (first one on a tie)."""
    options = question.get("options") or []
    if not options:
        return None
    return max(options, key=lambda option: option["score"])


def _public_option(option: dict[str, Any]) -> dict[str, str]:
    return {"id": option["id"], "label": option["label"]}


def _option_reasons(
    question: dict[str, Any], selected_id: str | None, best_id: str | None = None
) -> list[dict[str, Any]]:
    """Every option of a graded question with its rating and justification (#63).

    Shown only after grading: it carries the scores, so it must never ride on the
    pre-submission scenario payload.
    """
    return [
        {
            "id": option["id"],
            "label": option["label"],
            "rating": option["rating"],
            "score": option["score"],
            "justification": option["justification"],
            "is_best": option["id"] == best_id,
            "is_selected": option["id"] == selected_id,
        }
        for option in question.get("options") or []
    ]


def _public_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "difficulty": scenario["difficulty"],
        "description": scenario["description"],
        "questions": [
            {
                "id": question["id"],
                "prompt": question["prompt"],
                "options": [_public_option(option) for option in question["options"]],
            }
            for question in scenario["questions"]
        ],
    }


def _summary(scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "difficulty": scenario["difficulty"],
        "summary": scenario["description"]["summary"],
        "question_count": len(scenario["questions"]),
    }


@app.get(
    "/api/health",
    tags=["meta"],
    summary="SWE Quiz health",
    description="Liveness probe for the SWE Quiz module.",
    response_model=HealthOut,
)
def health() -> dict[str, str]:
    return {"status": "ok", "service": "swe-quiz"}


@app.get(
    "/api/scenarios",
    tags=["scenarios"],
    summary="List scenario summaries (paged)",
    description=(
        "Returns scenario summaries with `total`, `limit` and `offset` pagination metadata. "
        "`limit` defaults to and may not exceed 100; a larger `limit` is rejected with 422. "
        "The response keeps the `scenarios` key the existing frontend already reads."
    ),
    response_model=ScenarioListOut,
)
def list_scenarios(
    limit: int = Query(
        default=MAX_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
        description="Page size (1–100, default 100).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        le=MAX_OFFSET,
        description="Number of scenarios to skip (0–10000, default 0).",
    ),
) -> dict[str, Any]:
    rows = [_summary(scenario) for scenario in SCENARIOS.values()]
    total = len(rows)
    page = rows[offset : offset + limit]
    return {"scenarios": page, "total": total, "limit": limit, "offset": offset}


@app.get(
    "/api/scenarios/{scenario_id}",
    tags=["scenarios"],
    summary="Load one playable scenario",
    description="Returns the scenario description and questions without any scores or grading data.",
    response_model=ScenarioOut,
    responses={404: {"description": "Scenario not found"}},
)
def get_scenario(scenario_id: str) -> dict[str, Any]:
    scenario = SCENARIOS.get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return _public_scenario(scenario)


@app.post(
    "/api/scenarios/{scenario_id}/submit",
    tags=["submissions"],
    summary="Grade a submission for a scenario",
    description=(
        "Grades the selected option per question and persists the submission. Unknown "
        "question/option ids and extra payload keys are ignored; malformed bodies or "
        "oversized selections are rejected with 422."
    ),
    response_model=SubmissionResultOut,
    responses={404: {"description": "Scenario not found"}},
)
def submit_scenario(scenario_id: str, body: SubmissionIn) -> dict[str, Any]:
    """Grade a submission.

    Unknown question ids, unknown option ids and extra payload keys are ignored;
    malformed bodies or oversized selections are rejected with 422 by FastAPI.
    """
    scenario = SCENARIOS.get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")

    questions = scenario["questions"]
    if body.question_ids is not None:
        wanted = set(body.question_ids)
        questions = [question for question in questions if question["id"] in wanted]

    score = 0.0
    feedback: dict[str, Any] = {}
    for question in questions:
        question_id = question["id"]
        selected_id = body.selections.get(question_id)
        selected = next(
            (option for option in question["options"] if option["id"] == selected_id),
            None,
        )
        best = _best_option(question)
        best_fields: dict[str, Any] = {}
        if best is not None:
            best_fields = {
                "best_option_id": best["id"],
                "best_option_label": best["label"],
                "best_rating": best["rating"],
                "best_score": best["score"],
                "best_justification": best["justification"],
            }
        if selected is None:
            feedback[question_id] = {
                "question_id": question_id,
                "selected_option_id": None,
                "selected_option_label": "No answer",
                "rating": "Poor",
                "score": 0.0,
                "is_best": False,
                "justification": "Choose an option so the trade-off can be evaluated.",
                "options": _option_reasons(question, None, best["id"] if best else None),
                **best_fields,
            }
            continue
        score += selected["score"]
        feedback[question_id] = {
            "question_id": question_id,
            "selected_option_id": selected["id"],
            "selected_option_label": selected["label"],
            "rating": selected["rating"],
            "score": selected["score"],
            "is_best": selected["id"] == best["id"] if best is not None else False,
            "justification": selected["justification"],
            "options": _option_reasons(question, selected["id"], best["id"] if best else None),
            **best_fields,
        }

    submission_id = store.save_submission(
        scenario_id=scenario_id,
        score=score,
        selections=body.selections,
        feedback=feedback,
    )
    max_score = sum(entry.get("best_score", 0.0) for entry in feedback.values())
    return {
        "submission_id": submission_id,
        "score": score,
        "max_score": max_score,
        "percent": _percent(score, max_score),
        "feedback": feedback,
    }


def _percent(score: float, max_score: float) -> int:
    """Integer share of the best possible score, 0 when nothing is scorable."""
    if not max_score:
        return 0
    return max(0, round(100 * score / max_score))


@app.get(
    "/api/submissions/{submission_id}",
    tags=["submissions"],
    summary="Read a saved submission",
    description="Returns the graded submission (with derived max_score/percent/decisions) and its scenario.",
    response_model=SubmissionDetailOut,
    responses={404: {"description": "Submission not found"}},
)
def get_submission(submission_id: str) -> dict[str, Any]:
    submission = store.get_submission(submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    feedback = submission.get("feedback") or {}
    max_score = sum(float(entry.get("best_score", 0.0)) for entry in feedback.values())
    enriched = {
        **submission,
        "max_score": max_score,
        "percent": _percent(submission["score"], max_score),
        "decisions": len(feedback),
    }
    return {"submission": enriched, "scenario": _public_scenario(SCENARIOS[submission["scenario_id"]])}


if STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="swe-quiz-static")


@app.get(
    "/",
    tags=["frontend"],
    summary="Serve the SWE Quiz single-page app",
    response_class=HTMLResponse,
)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get(
    "/{full_path:path}",
    tags=["frontend"],
    summary="Serve the single-page app for client-side routes",
    description="Unknown non-`api/`, non-`static/` paths fall through to the SPA shell; `api/*` stays 404.",
    response_class=HTMLResponse,
    responses={404: {"description": "Unknown API or static path"}},
)
def frontend_routes(full_path: str) -> FileResponse:
    if full_path.startswith("api/") or full_path.startswith("static/"):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(STATIC / "index.html")
