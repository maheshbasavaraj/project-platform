#!/usr/bin/env python3
"""Content audit for the SWE Quiz scenario bank (IMPROVEMENTS #50).

Checks the raw JSON that ``platform_app/swe_quiz.py`` loads and reports:

* missing option justifications (or empty option labels)
* duplicate option ids inside a question (after the same slugging the API uses)
* rating / score mismatches (Best=3, Good=2, Acceptable=1, Poor=0 or -1)
* empty prompts, empty titles, duplicate scenario / question ids
* questions with fewer than two options

Usage::

    python scripts/audit_quiz.py [--path FILE] [--json] [--quiet]

Exits 0 when the bank is clean, 1 when any problem is found, 2 when the file
cannot be read or is not valid JSON. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "SWE_QUIZ" / "scenarios_simpler_plus_extras.json"

#: Ratings the quiz understands and the scores each one may legally carry.
RATING_SCORES: dict[str, set[float]] = {
    "Best": {3},
    "Good": {2},
    "Acceptable": {1},
    "Poor": {0, -1},
}
MIN_OPTIONS = 2
MIN_OBJECTIVES = 2
MAX_OBJECTIVES = 3


def _slug(value: str, index: int) -> str:
    """Mirror of ``swe_quiz._slug`` so duplicate ids are detected like the API does."""
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or f"option-{index}"
    return base[:45]


def _option_ids(labels: list[str]) -> list[str]:
    """Raw slugs, before the dedupe suffix the API loader adds, so collisions surface."""
    return [_slug(label, index) for index, label in enumerate(labels)]


def audit(data: Any) -> list[str]:
    """Return a list of human-readable problems; empty list means the bank is clean."""
    problems: list[str] = []
    if not isinstance(data, list) or not data:
        return ["top level: expected a non-empty list of scenarios"]

    seen_scenarios: set[str] = set()
    for s_index, scenario in enumerate(data):
        where = f"scenario[{s_index}]"
        if not isinstance(scenario, dict):
            problems.append(f"{where}: not an object")
            continue
        scenario_id = str(scenario.get("id") or "").strip()
        if not scenario_id:
            problems.append(f"{where}: missing id")
        else:
            where = f"scenario {scenario_id!r}"
            if scenario_id in seen_scenarios:
                problems.append(f"{where}: duplicate scenario id")
            seen_scenarios.add(scenario_id)

        if not str(scenario.get("title") or "").strip():
            problems.append(f"{where}: empty title")
        if not str(scenario.get("level") or "").strip():
            problems.append(f"{where}: empty level")

        objectives = scenario.get("objectives")
        if not isinstance(objectives, list):
            problems.append(f"{where}: objectives is not a list (need {MIN_OBJECTIVES}-{MAX_OBJECTIVES})")
        else:
            clean_objectives = [str(o).strip() for o in objectives if str(o or "").strip()]
            if not (MIN_OBJECTIVES <= len(clean_objectives) <= MAX_OBJECTIVES):
                problems.append(
                    f"{where}: {len(clean_objectives)} objective(s), need {MIN_OBJECTIVES}-{MAX_OBJECTIVES}"
                )

        questions = scenario.get("questions")
        if not isinstance(questions, list) or not questions:
            problems.append(f"{where}: no questions")
            continue

        seen_questions: set[str] = set()
        for q_index, question in enumerate(questions):
            qwhere = f"{where} / question[{q_index}]"
            if not isinstance(question, dict):
                problems.append(f"{qwhere}: not an object")
                continue
            question_id = str(question.get("id") or "").strip()
            if not question_id:
                problems.append(f"{qwhere}: missing question id")
            else:
                qwhere = f"{where} / question {question_id!r}"
                if question_id in seen_questions:
                    problems.append(f"{qwhere}: duplicate question id")
                seen_questions.add(question_id)

            if not str(question.get("prompt") or "").strip():
                problems.append(f"{qwhere}: empty prompt")

            options = question.get("options")
            if not isinstance(options, list):
                problems.append(f"{qwhere}: options is not a list")
                continue
            if len(options) < MIN_OPTIONS:
                problems.append(f"{qwhere}: only {len(options)} option(s), need at least {MIN_OPTIONS}")

            labels: list[str] = []
            for o_index, option in enumerate(options):
                owhere = f"{qwhere} / option[{o_index}]"
                if not isinstance(option, dict):
                    problems.append(f"{owhere}: not an object")
                    continue
                label = str(option.get("option") or "").strip()
                labels.append(label)
                if not label:
                    problems.append(f"{owhere}: empty option label")
                if not str(option.get("justification") or "").strip():
                    problems.append(f"{owhere} ({label or 'no label'}): missing justification")

                rating = str(option.get("rating") or "").strip()
                raw_score = option.get("score")
                if rating not in RATING_SCORES:
                    problems.append(f"{owhere} ({label or 'no label'}): unknown rating {rating!r}")
                    continue
                try:
                    score = float(raw_score)  # type: ignore[arg-type]
                except (TypeError, ValueError):
                    problems.append(f"{owhere} ({label or 'no label'}): non-numeric score {raw_score!r}")
                    continue
                if score not in RATING_SCORES[rating]:
                    expected = " or ".join(str(int(v)) for v in sorted(RATING_SCORES[rating]))
                    problems.append(
                        f"{owhere} ({label or 'no label'}): rating {rating!r} with score {raw_score!r} "
                        f"(expected {expected})"
                    )

            ids = _option_ids(labels)
            duplicates = sorted({option_id for option_id in ids if ids.count(option_id) > 1})
            if duplicates:
                problems.append(f"{qwhere}: duplicate option ids {duplicates}")

    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit the SWE Quiz scenario bank.")
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH, help="scenario JSON to audit")
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("--quiet", action="store_true", help="print only problems")
    args = parser.parse_args(argv)

    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"audit_quiz: file not found: {args.path}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"audit_quiz: cannot read {args.path}: {exc}", file=sys.stderr)
        return 2

    problems = audit(data)
    scenarios = len(data) if isinstance(data, list) else 0
    questions = sum(len(s.get("questions") or []) for s in data if isinstance(s, dict)) if isinstance(data, list) else 0
    options = sum(len(q.get("options") or []) for s in data if isinstance(s, dict)
                  for q in (s.get("questions") or []) if isinstance(q, dict)) if isinstance(data, list) else 0

    if args.json:
        print(json.dumps(
            {"path": str(args.path), "ok": not problems, "scenarios": scenarios,
             "questions": questions, "options": options, "problems": problems},
            indent=2, ensure_ascii=False,
        ))
    else:
        if not (args.quiet and not problems):
            print(f"audit_quiz: {scenarios} scenarios · {questions} questions · {options} options")
        if problems:
            print(f"FAIL — {len(problems)} problem(s):")
            for problem in problems:
                print(f"  - {problem}")
        elif not args.quiet:
            print("OK — no problems found")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
