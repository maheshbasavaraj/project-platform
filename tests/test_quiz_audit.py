"""Content audit for the SWE Quiz bank (IMPROVEMENTS #50)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_quiz  # noqa: E402

DATA_PATH = ROOT / "SWE_QUIZ" / "scenarios_simpler_plus_extras.json"


def test_shipped_bank_passes_the_audit():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    assert audit_quiz.audit(data) == []


def test_cli_exits_zero_on_the_shipped_bank():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_quiz.py")],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "OK" in result.stdout


@pytest.fixture()
def broken_bank(tmp_path):
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    bank = copy.deepcopy(data[:1])
    question = bank[0]["questions"][0]
    question["prompt"] = "   "
    question["options"][0]["justification"] = ""
    question["options"][1]["rating"] = "Best"
    question["options"][1]["score"] = 1
    question["options"][2]["option"] = question["options"][3]["option"]
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    return path


def test_cli_reports_each_problem_class_and_exits_non_zero(broken_bank):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_quiz.py"), "--path", str(broken_bank)],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    out = result.stdout
    assert "missing justification" in out
    assert "duplicate option ids" in out
    assert "rating 'Best' with score 1" in out
    assert "empty prompt" in out


def test_cli_json_report_is_machine_readable(broken_bank):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_quiz.py"), "--path", str(broken_bank), "--json"],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["ok"] is False
    assert report["scenarios"] == 1
    assert len(report["problems"]) >= 4


def test_cli_missing_file_exits_two(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_quiz.py"), "--path", str(tmp_path / "nope.json")],
        capture_output=True, text=True,
    )
    assert result.returncode == 2


def test_duplicate_scenario_and_question_ids_are_reported():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    bank = copy.deepcopy(data[:1])
    bank[0]["questions"].append(copy.deepcopy(bank[0]["questions"][0]))
    bank.append(copy.deepcopy(bank[0]))
    problems = audit_quiz.audit(bank)
    assert any("duplicate scenario id" in p for p in problems)
    assert any("duplicate question id" in p for p in problems)
