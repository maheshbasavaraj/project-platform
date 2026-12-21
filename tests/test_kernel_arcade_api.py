"""API contract tests for the Kernel Arcade FastAPI wrapper (``platform_app/kernel_arcade.py``).

The wrapper delegates puzzle generation and grading to ``kernel_arcade_core`` (authored in
parallel from docs/KERNEL_ARCADE_INTEGRATION.md). Tests about the wrapper itself — token
scheme, 400 semantics, leaderboard, static floor — run against a Node-faithful fake core
monkeypatched onto the router, so they do not depend on that file. The final group and the
golden-vector replay exercise the real core when it is present.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from platform_app import kernel_arcade as ka

DEV_SECRET = "kernel-arcade-dev-secret-change-me"
MODES = ("scheduler", "memory", "disk", "alloc", "deadlock", "vm", "fs", "sync", "lockdown")

#: One representative algorithm per mode (all values accepted by the reference game floor).
MODE_ALGORITHM = {
    "scheduler": "sjf",
    "memory": "lru",
    "disk": "sstf",
    "alloc": "best",
    "deadlock": "avoidance",
    "vm": "fifo",
    "fs": "indexed",
    "sync": "peterson",
    "lockdown": "binary",
}

#: The puzzle fields each mode's session carries (server.js /api/session), besides
#: algorithm/level/mode and the signed player/createdAt.
MODE_SESSION_FIELDS: dict[str, set[str]] = {
    "scheduler": {"processes"},
    "memory": {"refString", "frames"},
    "disk": {"requests", "head"},
    "deadlock": {"allocation", "max", "available"},
    "vm": {"frames", "maxPage", "refs", "access", "shared"},
    "fs": {"diskSize", "disk", "files"},
    "sync": {"puzzle"},
    "lockdown": {"puzzle"},
    "alloc": {"holes", "reqSizes"},
}

#: The per-mode ``expected*`` extra on the /api/submit result (server.js).
MODE_RESULT_EXTRA = {
    "scheduler": "expected",
    "memory": "expected",
    "disk": "expectedOrder",
    "deadlock": "expected",
    "vm": "expected",
    "fs": "expectedBlocks",
    "sync": "expected",
    "lockdown": "expected",
    "alloc": "expectedHoles",
}

STATIC_DIR = Path(ka.__file__).resolve().parent / "kernel_arcade_static"
STATIC_ASSETS = ("app.js", "algos.js", "audio.js", "style.css", "ka-embed.css", "ka-embed.js")

#: Digests of the game floor copied from F:/AI Projects/_refs/Kernel-Arcade-ref/
#: web/public/game/. Deliberate local edits: index.html (fetch shim), style.css
#: (self-hosted fonts; 44px refresh target, welcome padding for the help FAB,
#: BACK TO HUB link styling .hub-open), app.js (mission-error alert() calls routed
#: through the shared PlatformToast). If the floor is updated on purpose, refresh
#: these digests.
GAME_FLOOR_SHA256 = {
    "algos.js": "2a63ce07e46689258ee1eacd7f175f66c2ac26eac3171bbf11e9092fabab139a",
    "app.js": "704ca66d93d1dbaab088f5fa5b307df2e782b72aea09c0702f5fadb115dc866d",
    "audio.js": "379fa3f4508cb3cac74ebc840449a87191bdd3ef5a8c51f5f4cdbb7e7fa9f356",
    "ka-embed.css": "ba27b232983717f285965ec04ae993f9658164b4d2bb3f83c610c68fb2319e71",
    "ka-embed.js": "a539312df58b302310ad811306e07623abe8c76cc918a00b31aea1121822993e",
    "style.css": "bf4bc2265fd3647dcd5a8da0159e0a1202a8e785b40ec2f5d7063c9e8d06dccc",
}

#: The fetch shim from docs/KERNEL_ARCADE_INTEGRATION.md lives in mount.js (item 90
#: moved it out of index.html so the CSP no longer needs 'unsafe-inline' for scripts).
FETCH_SHIM_JS = (
    "/* platform mount: game floor lives under /kernel-arcade/ */"
    "(function(){var f=window.fetch.bind(window);window.fetch=function(u,o){"
    'if(typeof u==="string"&&u.indexOf("/api/")===0)u="/kernel-arcade"+u;return f(u,o);};})();'
)

BAD_SESSION_BODY = {"error": "Invalid game session."}


# ----------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own scores file and the documented dev signing secret."""
    monkeypatch.setenv("KA_SCORES_PATH", str(tmp_path / "kernel_arcade_scores.json"))
    monkeypatch.delenv("KA_SESSION_SECRET", raising=False)
    monkeypatch.delenv("PLATFORM_SESSION_SECRET", raising=False)
    return tmp_path


class FakeCore:
    """Node-faithful stand-in for ``kernel_arcade_core`` (shapes copied from server.js)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.next_result: dict[str, Any] | None = None
        self.last_result: dict[str, Any] | None = None

    def create_session_payload(self, mode: str, algorithm: str, level: int, player: dict) -> dict:
        payload: dict[str, Any] = {"player": player, "algorithm": algorithm, "level": level, "mode": mode}
        if mode == "scheduler":
            payload["processes"] = [
                {"id": "P1", "arrival": 0, "burst": 4, "priority": 2},
                {"id": "P2", "arrival": 1, "burst": 2, "priority": 1},
            ]
        elif mode == "memory":
            payload.update({"refString": [1, 2, 3, 1, 2, 4], "frames": 3 + level})
        elif mode == "disk":
            payload.update({"requests": [98, 183, 37, 122], "head": 53})
        elif mode == "deadlock":
            payload.update(
                {"allocation": [[0, 1, 0], [2, 0, 0]], "max": [[7, 5, 3], [3, 2, 2]], "available": [3, 3, 2]}
            )
        elif mode == "vm":
            payload.update(
                {"frames": 3, "maxPage": 7, "refs": [1, 2, 3, 1], "access": [[1, 0], [0, 1]], "shared": []}
            )
        elif mode == "fs":
            payload.update(
                {
                    "diskSize": 8,
                    "disk": [0, 0, 0, 0, 1, 0, 0, 0],
                    "files": [{"name": "a.txt", "blocks": 2}, {"name": "b.txt", "blocks": 1}],
                }
            )
        elif mode == "sync":
            payload["puzzle"] = {"algo": algorithm, "prompt": "which primitive?"}
        elif mode == "lockdown":
            payload["puzzle"] = {"kind": algorithm if algorithm in ("mutex", "binary", "counting") else "mutex"}
            payload["algorithm"] = payload["puzzle"]["kind"]
        elif mode == "alloc":
            payload.update({"holes": [{"id": 1, "size": 100}, {"id": 2, "size": 50}], "reqSizes": [60, 40]})
        else:
            raise ValueError(f"unknown mode {mode!r}")
        return payload

    def session_response_fields(self, session: dict) -> dict:
        return {key: value for key, value in session.items() if key not in ("player", "createdAt")}

    def grade_submission(self, session: dict, actions: list, elapsed: float, hints: int) -> dict:
        self.calls.append({"session": session, "actions": actions, "elapsed": elapsed, "hints": hints})
        if self.next_result is not None:
            self.last_result = dict(self.next_result)
            return dict(self.next_result)
        mode = session["mode"]
        hints_used = max(0, min(int(hints or 0), 50))
        hint_penalty = hints_used * 40
        result = {
            "name": session["player"].get("name", "Anonymous"),
            "usn": session["player"].get("usn", ""),
            "score": max(0, 200 - hint_penalty),
            "correct": 2,
            "total": 3,
            "elapsed": elapsed,
            "at": int(time.time() * 1000),
            "algorithm": session["algorithm"],
            "level": session["level"],
            "mode": mode,
            "hintsUsed": hints_used,
            "hintPenalty": hint_penalty,
            **FAKE_EXTRAS[mode],
        }
        self.last_result = result
        return dict(result)


FAKE_EXTRAS: dict[str, dict[str, Any]] = {
    "scheduler": {"expected": [{"id": "P2"}, {"id": "P1"}], "bestStreak": 2},
    "memory": {"totalFaults": 2, "expected": [{"hit": True}]},
    "disk": {"seekTotal": 120, "expectedOrder": [1, 2]},
    "deadlock": {"expected": [True]},
    "vm": {"faults": 1, "expected": [{"hit": False}]},
    "fs": {"expectedBlocks": [[0, 1]]},
    "sync": {"expected": ["acquire"]},
    "lockdown": {"expected": ["acquire"]},
    "alloc": {"expectedHoles": [1, 2]},
}


@pytest.fixture
def fake_core(monkeypatch):
    core = FakeCore()
    monkeypatch.setattr(ka, "MODES", MODES)
    monkeypatch.setattr(ka, "create_session_payload", core.create_session_payload)
    monkeypatch.setattr(ka, "session_response_fields", core.session_response_fields)
    monkeypatch.setattr(ka, "grade_submission", core.grade_submission)
    return core


@pytest.fixture
def real_core(monkeypatch):
    """Patch the real core module into the router, or skip when it has not been written yet."""
    core = pytest.importorskip("platform_app.kernel_arcade_core", reason="kernel_arcade_core is not available")
    for name in ("MODES", "create_session_payload", "session_response_fields", "grade_submission"):
        monkeypatch.setattr(ka, name, getattr(core, name))
    return core


# ------------------------------------------------------- independent Node scheme


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _node_sign_raw(body: bytes, secret: str = DEV_SECRET) -> str:
    encoded = _b64(body)
    return f"{encoded}.{_b64(hmac.new(secret.encode('utf-8'), encoded.encode('ascii'), hashlib.sha256).digest())}"


def _node_sign(payload: Any, secret: str = DEV_SECRET) -> str:
    """Token exactly as server.js builds it: base64url(JSON) + "." + base64url(HMAC-SHA256)."""
    return _node_sign_raw(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), secret)


def _verify_node_style(token: str, secret: str = DEV_SECRET) -> dict:
    """Check a router-issued token without using the router's own verifier."""
    parts = token.split(".")
    assert len(parts) == 2, "token must be body.sig"
    body, sig = parts
    expected = _b64(hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest())
    assert hmac.compare_digest(sig, expected), "signature does not match the documented Node scheme"
    assert "=" not in body and "=" not in sig, "base64url must be unpadded"
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8"))


def _token_payload(token: str) -> dict:
    body = token.split(".", 1)[0]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8"))


def _session_payload(**overrides: Any) -> dict:
    """A complete, currently-valid scheduler session payload for direct token signing."""
    payload: dict[str, Any] = {
        "player": {"name": "Asha", "usn": "1RV21CS001"},
        "processes": [{"id": "P1", "arrival": 0, "burst": 4, "priority": 2}],
        "algorithm": "fcfs",
        "level": 1,
        "mode": "scheduler",
        "createdAt": int(time.time() * 1000),
    }
    payload.update(overrides)
    return payload


def _submit(client: TestClient, token: Any, *, actions: Any = None, elapsed: Any = 12, hints: Any = 0):
    body = {"sessionId": token, "actions": [] if actions is None else actions, "elapsed": elapsed, "hints": hints}
    return client.post("/api/submit", json=body)


def _make_result(score: int, elapsed: float, name: str = "Asha", **extra: Any) -> dict:
    result = {
        "name": name,
        "usn": "1RV21CS001",
        "score": score,
        "correct": 3,
        "total": 4,
        "elapsed": elapsed,
        "at": 1_700_000_000_000,
        "algorithm": "fcfs",
        "level": 1,
        "mode": "scheduler",
        "expected": [],
        "bestStreak": 1,
        "hintsUsed": 0,
        "hintPenalty": 0,
    }
    result.update(extra)
    return result


def _submit_result(client: TestClient, core: FakeCore, result: dict) -> dict:
    """Drive a real POST /api/submit through the fake core and return the recorded result."""
    core.next_result = result
    response = _submit(client, _node_sign(_session_payload(mode=result["mode"])), elapsed=result["elapsed"])
    assert response.status_code == 200, response.text
    return response.json()


# ------------------------------------------------------------ module metadata


def test_app_metadata_and_health(fake_core):
    assert ka.app.title == "Kernel Arcade — OS Arcade"
    assert ka.app.version == "0.1.0"
    response = TestClient(ka.app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "module": "kernel-arcade", "version": "0.1.0", "modes": 9}


def test_session_ttl_is_six_hours():
    assert ka.SESSION_TTL_MS == 6 * 60 * 60 * 1000


# ------------------------------------------------------------------- sessions


@pytest.mark.parametrize("mode", MODES)
def test_session_response_matches_node_shape(fake_core, mode):
    client = TestClient(ka.app)
    algorithm = MODE_ALGORITHM[mode]
    player = {"name": "Asha Rao", "usn": "1RV21CS001"}
    before = int(time.time() * 1000)
    response = client.post(
        "/api/session", json={"player": player, "algorithm": algorithm, "level": 1, "mode": mode}
    )
    after = int(time.time() * 1000)
    assert response.status_code == 201
    body = response.json()

    base = {"algorithm", "level", "mode"}
    assert set(body) == base | {"id"} | MODE_SESSION_FIELDS[mode]
    assert body["mode"] == mode
    assert body["algorithm"] == algorithm
    assert body["level"] == 1
    assert "player" not in body and "createdAt" not in body
    assert isinstance(body["id"], str) and body["id"]

    payload = _verify_node_style(body["id"])
    assert set(payload) == base | {"player", "createdAt"} | MODE_SESSION_FIELDS[mode]
    assert payload["player"] == player
    assert payload["mode"] == mode and payload["algorithm"] == algorithm and payload["level"] == 1
    assert isinstance(payload["createdAt"], int) and before <= payload["createdAt"] <= after
    assert {key: value for key, value in payload.items() if key not in ("player", "createdAt")} == {
        key: value for key, value in body.items() if key != "id"
    }


def test_session_defaults_match_node(fake_core):
    client = TestClient(ka.app)
    body = client.post("/api/session", json={}).json()
    assert body["mode"] == "scheduler"
    assert body["algorithm"] == "fcfs"
    assert body["level"] == 1
    assert _token_payload(body["id"])["player"] == {"name": "Anonymous", "usn": ""}

    # No body at all still gets Node's destructuring defaults.
    empty = client.post("/api/session")
    assert empty.status_code == 201
    assert empty.json()["mode"] == "scheduler"

    # Without mode the game floor posts the scheduler session; unknown algorithms pass through echoed.
    scheduler = client.post("/api/session", json={"player": {"name": "Asha"}, "algorithm": "fcfs", "level": 1})
    assert scheduler.status_code == 201 and scheduler.json()["mode"] == "scheduler"
    custom = client.post("/api/session", json={"mode": "scheduler", "algorithm": "round-robin-42"})
    assert custom.status_code == 201 and custom.json()["algorithm"] == "round-robin-42"


def test_session_player_is_trimmed_and_bounded(fake_core):
    client = TestClient(ka.app)
    response = client.post(
        "/api/session",
        json={"player": {"name": "  " + "N" * 200, "usn": "U" * 200}, "algorithm": "fcfs", "mode": "scheduler"},
    )
    assert response.status_code == 201
    player = _token_payload(response.json()["id"])["player"]
    assert player["name"] == "N" * 80
    assert player["usn"] == "U" * 80

    blank = client.post("/api/session", json={"player": {"name": "   ", "usn": None}, "mode": "scheduler"})
    assert _token_payload(blank.json()["id"])["player"] == {"name": "Anonymous", "usn": ""}

    null_player = client.post("/api/session", json={"player": None, "mode": "scheduler"})
    assert null_player.status_code == 201
    assert _token_payload(null_player.json()["id"])["player"]["name"] == "Anonymous"


def test_unknown_mode_is_rejected(fake_core):
    response = TestClient(ka.app).post("/api/session", json={"mode": "bogus"})
    assert response.status_code == 422
    assert "bogus" in response.text


# ---------------------------------------------------------------- session tokens


def test_submit_accepts_independently_signed_node_token(fake_core):
    client = TestClient(ka.app)
    payload = _session_payload()
    token = _node_sign(payload)
    response = _submit(client, token, actions=["P1"], elapsed=12.5, hints=2)
    assert response.status_code == 200
    assert fake_core.calls[-1]["session"] == payload
    assert response.json() == fake_core.last_result
    assert response.headers["cache-control"] == "no-store"


def test_submit_rejects_token_signed_with_another_secret(fake_core):
    client = TestClient(ka.app)
    token = _node_sign(_session_payload(), secret="some-other-secret")
    response = _submit(client, token)
    assert response.status_code == 400
    assert response.json() == BAD_SESSION_BODY
    assert fake_core.calls == []


def test_session_secret_env_precedence(monkeypatch, fake_core):
    client = TestClient(ka.app)
    payload = _session_payload()

    monkeypatch.setenv("PLATFORM_SESSION_SECRET", "platform-secret")
    platform_token = _node_sign(payload, secret="platform-secret")
    assert _submit(client, platform_token).status_code == 200
    assert _submit(client, _node_sign(payload, secret=DEV_SECRET)).status_code == 400

    monkeypatch.setenv("KA_SESSION_SECRET", "ka-secret")
    ka_token = _node_sign(payload, secret="ka-secret")
    assert _submit(client, ka_token).status_code == 200
    assert _submit(client, platform_token).status_code == 400

    # Tokens the router issues in this configuration verify with the same env secret.
    issued = client.post("/api/session", json={"mode": "scheduler"})
    assert issued.status_code == 201
    assert _verify_node_style(issued.json()["id"], secret="ka-secret")["mode"] == "scheduler"


def test_submit_rejects_expired_token_but_accepts_fresh_one(fake_core):
    client = TestClient(ka.app)
    now = int(time.time() * 1000)
    expired = _node_sign(_session_payload(createdAt=now - ka.SESSION_TTL_MS - 1000))
    fresh = _node_sign(_session_payload(createdAt=now - ka.SESSION_TTL_MS + 60_000))

    rejected = _submit(client, expired)
    assert rejected.status_code == 400
    assert rejected.json() == BAD_SESSION_BODY
    assert _submit(client, fresh).status_code == 200


def test_submit_rejects_tampered_tokens(fake_core):
    client = TestClient(ka.app)
    payload = _session_payload()
    token = _node_sign(payload)
    body, sig = token.split(".")

    taller = _b64(json.dumps({**payload, "level": 2}, separators=(",", ":")).encode("utf-8"))
    flipped = sig[:-1] + ("A" if sig[-1] != "A" else "B")
    for bad in (f"{taller}.{sig}", f"{body}.{flipped}", f"{body}.{sig}x", f"{body}=.{sig}"):
        response = _submit(client, bad)
        assert response.status_code == 400
        assert response.json() == BAD_SESSION_BODY


@pytest.mark.parametrize(
    "bad",
    [None, "", "abc", "abc.", ".abc", "a.b.c", "abc.def", "eyJhIjogMX0=", 123, 4.5, ["a"], {"sessionId": "x"}],
)
def test_submit_rejects_malformed_session_ids(fake_core, bad):
    client = TestClient(ka.app)
    response = client.post("/api/submit", json={"sessionId": bad, "actions": []})
    assert response.status_code == 400
    assert response.json() == BAD_SESSION_BODY

    missing = client.post("/api/submit", json={"actions": []})
    empty = client.post("/api/submit")
    assert missing.status_code == 400 and missing.json() == BAD_SESSION_BODY
    assert empty.status_code == 400 and empty.json() == BAD_SESSION_BODY
    assert fake_core.calls == []


def test_submit_rejects_validly_signed_but_unusable_bodies(fake_core):
    client = TestClient(ka.app)
    for raw in (b"not json at all", b"[1,2,3]", b'"scheduler"', b"null", b"", b"{} trailing"):
        response = _submit(client, _node_sign_raw(raw))
        assert response.status_code == 400, raw
        assert response.json() == BAD_SESSION_BODY
    assert fake_core.calls == []


def test_signed_payload_without_created_at_is_accepted_like_node(fake_core):
    """Node compares ``Date.now() - undefined > 6h`` (NaN, so false): no createdAt means no expiry."""
    client = TestClient(ka.app)
    payload = _session_payload()
    payload.pop("createdAt")
    response = _submit(client, _node_sign(payload))
    assert response.status_code == 200
    assert "createdAt" not in fake_core.calls[-1]["session"]


# --------------------------------------------------------------------- submit


@pytest.mark.parametrize("actions", [None, "P1", {"0": "P1"}, {"id": "P1"}, 5, 5.5, True])
def test_submit_rejects_non_list_actions(fake_core, actions):
    client = TestClient(ka.app)
    token = _node_sign(_session_payload())
    response = client.post("/api/submit", json={"sessionId": token, "actions": actions})
    assert response.status_code == 400
    assert response.json() == BAD_SESSION_BODY

    omitted = client.post("/api/submit", json={"sessionId": token})
    assert omitted.status_code == 400 and omitted.json() == BAD_SESSION_BODY
    assert fake_core.calls == []
    assert client.get("/api/leaderboard").json() == []


def test_submit_forwards_actions_and_coerces_numbers(fake_core):
    client = TestClient(ka.app)
    token = _node_sign(_session_payload())
    response = client.post(
        "/api/submit", json={"sessionId": token, "actions": ["P1", "P2"], "elapsed": "12.5", "hints": "2"}
    )
    assert response.status_code == 200
    call = fake_core.calls[-1]
    assert call["actions"] == ["P1", "P2"]
    assert call["elapsed"] == 12.5 and isinstance(call["elapsed"], float)
    assert call["hints"] == 2 and isinstance(call["hints"], int)

    # Garbage numbers degrade to 0 like JS `Number(x) || 0` instead of failing validation.
    junk = client.post("/api/submit", json={"sessionId": token, "actions": [], "elapsed": "soon", "hints": None})
    assert junk.status_code == 200
    assert fake_core.calls[-1]["elapsed"] == 0.0
    assert fake_core.calls[-1]["hints"] == 0


def test_submit_returns_the_core_result_verbatim(fake_core):
    client = TestClient(ka.app)
    expected = _make_result(
        321,
        12.5,
        name="Asha",
        mode="memory",
        algorithm="lru",
        totalFaults=2,
        expected=[{"hit": True, "page": 1}],
        hintsUsed=1,
        hintPenalty=50,
    )
    fake_core.next_result = expected
    response = _submit(client, _node_sign(_session_payload(mode="memory", algorithm="lru")), elapsed=12.5, hints=1)
    assert response.status_code == 200
    assert response.json() == expected
    assert response.headers["cache-control"] == "no-store"


# ---------------------------------------------------------------- leaderboard


def test_leaderboard_is_empty_before_any_submission(fake_core):
    response = TestClient(ka.app).get("/api/leaderboard")
    assert response.status_code == 200
    assert response.json() == []


def test_leaderboard_orders_by_score_then_elapsed_and_caps_at_twenty(fake_core):
    client = TestClient(ka.app)
    submitted = []
    for index in range(22):
        score = 1000 - (index % 7) * 50  # repeated scores force the elapsed tie-break
        elapsed = 30 - (index % 5)
        result = _make_result(score, elapsed, name=f"Player{index}")
        assert _submit_result(client, fake_core, result)["score"] == score
        submitted.append(result)

    board = client.get("/api/leaderboard").json()
    assert len(board) == 20
    expected = sorted(submitted, key=lambda row: (-row["score"], row["elapsed"]))[:20]
    assert [(row["name"], row["score"], row["elapsed"]) for row in board] == [
        (row["name"], row["score"], row["elapsed"]) for row in expected
    ]
    assert [row["score"] for row in board] == sorted((row["score"] for row in board), reverse=True)
    for earlier, later in zip(board, board[1:], strict=False):
        if earlier["score"] == later["score"]:
            assert earlier["elapsed"] <= later["elapsed"]
    assert board[0]["score"] == max(row["score"] for row in submitted)

    # The two lowest-scoring runs fell off the board; nothing better was dropped.
    kept = {row["name"] for row in board}
    dropped = [row for row in submitted if row["name"] not in kept]
    assert len(dropped) == 2
    assert all(row["score"] <= min(kept_row["score"] for kept_row in board) for row in dropped)


def test_leaderboard_persists_to_configured_path_and_fresh_client(fake_core, tmp_path):
    client = TestClient(ka.app)
    _submit_result(client, fake_core, _make_result(250, 20, name="Asha"))
    _submit_result(client, fake_core, _make_result(400, 15, name="Ravi"))

    scores_file = tmp_path / "kernel_arcade_scores.json"
    assert scores_file.is_file()
    stored = json.loads(scores_file.read_text(encoding="utf-8"))
    board = client.get("/api/leaderboard").json()
    assert stored == board
    assert [row["name"] for row in board] == ["Ravi", "Asha"]
    assert board[0]["score"] == 400 and board[0]["elapsed"] == 15
    # The record is the submitted result as-is (Node stores the result minus nothing).
    assert board[0]["usn"] == "1RV21CS001"
    assert board[0]["mode"] == "scheduler" and board[0]["algorithm"] == "fcfs"
    # A brand-new client (a new app instance) re-reads the same file.
    assert TestClient(ka.app).get("/api/leaderboard").json() == board


def test_leaderboard_survives_module_reload(fake_core):
    client = TestClient(ka.app)
    _submit_result(client, fake_core, _make_result(111, 9, name="Asha"))
    board = client.get("/api/leaderboard").json()
    assert len(board) == 1

    importlib.reload(ka)
    try:
        assert TestClient(ka.app).get("/api/leaderboard").json() == board
    finally:
        # Other tests patch the core onto `ka`; make sure the reloaded module still exposes the API.
        assert hasattr(ka, "app") and callable(ka.verify_session)


@pytest.mark.parametrize("content", ["{not json", '{"rows": []}', "null", '"[]"', "42", "", "\x00\x01"])
def test_leaderboard_tolerates_corrupt_files(fake_core, tmp_path, content):
    (tmp_path / "kernel_arcade_scores.json").write_text(content, encoding="utf-8")
    response = TestClient(ka.app).get("/api/leaderboard")
    assert response.status_code == 200
    assert response.json() == []


def test_leaderboard_ignores_non_records_and_resorts_oversized_files(fake_core, tmp_path):
    rows: list[Any] = [{"name": f"P{index}", "score": index, "elapsed": 10} for index in range(30)]
    rows += [1, "junk", None, {"score": "not a number", "elapsed": "nope"}, {"score": 99}]
    (tmp_path / "kernel_arcade_scores.json").write_text(json.dumps(rows), encoding="utf-8")
    board = TestClient(ka.app).get("/api/leaderboard").json()
    assert len(board) == 20
    assert [row["score"] for row in board] == [99] + list(range(29, 10, -1))


def test_leaderboard_creates_missing_parent_directories(fake_core, tmp_path, monkeypatch):
    nested = tmp_path / "deep" / "nested" / "scores.json"
    monkeypatch.setenv("KA_SCORES_PATH", str(nested))
    client = TestClient(ka.app)
    _submit_result(client, fake_core, _make_result(90, 5, name="Asha"))
    assert nested.is_file()
    assert client.get("/api/leaderboard").json()[0]["name"] == "Asha"


def test_leaderboard_accepts_a_directory_for_ka_scores_path(fake_core, tmp_path, monkeypatch):
    monkeypatch.setenv("KA_SCORES_PATH", str(tmp_path))
    client = TestClient(ka.app)
    _submit_result(client, fake_core, _make_result(77, 5, name="Asha"))
    assert (tmp_path / "kernel_arcade_scores.json").is_file()
    assert [row["name"] for row in client.get("/api/leaderboard").json()] == ["Asha"]


def test_submit_succeeds_when_the_board_cannot_be_written(fake_core, tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("KA_SCORES_PATH", str(blocker / "scores.json"))
    client = TestClient(ka.app)
    result = _submit_result(client, fake_core, _make_result(150, 8, name="Asha"))
    assert result["score"] == 150
    assert client.get("/api/leaderboard").json() == []


def test_record_score_keeps_the_board_consistent_under_threads():
    def worker(index: int) -> None:
        ka.record_score(_make_result(index, 20, name=f"T{index}"))

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(24)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    board = ka.read_leaderboard()
    assert len(board) == 20
    assert [row["score"] for row in board] == list(range(23, 3, -1))
    stored = json.loads(Path(ka._scores_path()).read_text(encoding="utf-8"))
    assert stored == board


# --------------------------------------------------------------------- static


def test_static_index_is_served_with_the_fetch_shim_before_app_js():
    client = TestClient(ka.app)
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert "KERNEL ARCADE" in html
    assert '<script src="audio.js"></script>' in html
    assert '<script src="algos.js"></script>' in html
    assert '<script src="mount.js"></script>' in html
    assert "<script>" not in html, "item 90: no inline scripts in the shipped page"
    shim_at = html.index('<script src="mount.js"></script>')
    app_at = html.index('<script src="app.js"></script>')
    assert shim_at < app_at, "the fetch shim must run before app.js starts calling the API"
    mount = client.get("/mount.js")
    assert mount.status_code == 200
    assert "".join(mount.text.split()) == "".join(FETCH_SHIM_JS.split())
    assert "theme.js" in html and client.get("/theme.js").status_code == 200


@pytest.mark.parametrize("name", STATIC_ASSETS)
def test_static_assets_are_served(name):
    response = TestClient(ka.app).get(f"/{name}")
    assert response.status_code == 200
    assert len(response.content) > 0
    expected_type = "javascript" if name.endswith(".js") else "text/css"
    assert expected_type in response.headers["content-type"]


@pytest.mark.parametrize("name,digest", sorted(GAME_FLOOR_SHA256.items()))
def test_game_floor_assets_are_unmodified_copies(name, digest):
    assert hashlib.sha256((STATIC_DIR / name).read_bytes()).hexdigest() == digest


def test_app_js_still_calls_the_three_api_routes_under_the_shim():
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    for route in ("/api/session", "/api/submit", "/api/leaderboard"):
        assert f"fetch('{route}'" in app_js


# ------------------------------------------------- real core (when it is present)


@pytest.mark.parametrize("mode", MODES)
def test_real_core_session_shape_matches_node(real_core, mode):
    client = TestClient(ka.app)
    algorithm = MODE_ALGORITHM[mode]
    response = client.post(
        "/api/session",
        json={"player": {"name": "Asha", "usn": "1RV21CS001"}, "algorithm": algorithm, "level": 1, "mode": mode},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    base = {"algorithm", "level", "mode"}
    assert set(body) == base | {"id"} | MODE_SESSION_FIELDS[mode]
    assert body["mode"] == mode and body["level"] == 1
    assert "player" not in body and "createdAt" not in body

    payload = _verify_node_style(body["id"])
    assert set(payload) == base | {"player", "createdAt"} | MODE_SESSION_FIELDS[mode]
    assert payload["player"] == {"name": "Asha", "usn": "1RV21CS001"}
    assert body["algorithm"] == payload["algorithm"] and body["algorithm"]
    if mode not in ("sync", "lockdown"):  # those two normalise an unknown algorithm to a known one
        assert body["algorithm"] == algorithm


@pytest.mark.parametrize("mode", MODES)
def test_real_core_session_can_be_submitted(real_core, mode):
    client = TestClient(ka.app)
    session = client.post(
        "/api/session",
        json={
            "player": {"name": "Asha", "usn": "1RV21CS001"},
            "algorithm": MODE_ALGORITHM[mode],
            "level": 1,
            "mode": mode,
        },
    )
    assert session.status_code == 201, session.text
    started = session.json()
    response = client.post(
        "/api/submit", json={"sessionId": started["id"], "actions": [], "elapsed": 5, "hints": 0}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == mode
    assert result["name"] == "Asha" and result["usn"] == "1RV21CS001"
    assert result["algorithm"] == started["algorithm"]
    assert result["level"] == 1 and result["elapsed"] == 5
    assert isinstance(result["score"], int) and result["score"] >= 0
    assert isinstance(result["total"], int) and result["total"] >= 0
    assert MODE_RESULT_EXTRA[mode] in result
    assert result["hintsUsed"] == 0 and result["hintPenalty"] == 0


# ------------------------------------------------------ golden Node vector replay

VECTORS_PATH = Path(__file__).resolve().parent / "fixtures" / "kernel_arcade_vectors.json"
VECTOR_SKIP_REASON = "golden vectors not captured yet (tests/fixtures/kernel_arcade_vectors.json missing)"


@pytest.mark.skipif(not VECTORS_PATH.exists(), reason=VECTOR_SKIP_REASON)
def test_node_golden_vectors_replay(real_core, monkeypatch):
    vectors = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))
    assert isinstance(vectors, list) and vectors, "vector file must be a non-empty list"
    assert set(MODE_RESULT_EXTRA) <= {vector["mode"] for vector in vectors}
    client = TestClient(ka.app)

    for vector in vectors:
        mode = vector["mode"]
        label = f"{mode}/{vector['algorithm']}"
        # Tokens expire six hours after createdAt, so a committed vector must be replayed at
        # its own capture instant rather than at wall-clock now.
        created_at = _token_payload(vector["token"]).get("createdAt")
        assert isinstance(created_at, (int, float)), f"{label}: the Node token carries no createdAt"
        monkeypatch.setattr(ka, "_now_ms", lambda created_at=created_at: int(created_at))

        response = client.post(
            "/api/submit",
            json={
                "sessionId": vector["token"],
                "actions": vector["actions"],
                "elapsed": vector["elapsed"],
                "hints": vector["hints"],
            },
        )
        assert response.status_code == 200, (
            f"{label}: Node-issued token rejected ({response.text}); token scheme or secret mismatch"
        )
        result = response.json()
        expected = vector["node_result"]

        for key in ("score", "correct", "total", "elapsed", "mode", "algorithm"):
            assert result.get(key) == expected.get(key), (
                f"{label}: {key} {result.get(key)!r} != Node {expected.get(key)!r}"
            )
        for key in ("name", "usn", "level", "hintsUsed", "hintPenalty"):
            if key in expected:
                assert result.get(key) == expected[key], f"{label}: {key} differs from Node"
        extra_key = MODE_RESULT_EXTRA[mode]
        assert extra_key in expected, f"{label}: node_result lacks {extra_key}"
        assert result.get(extra_key) == expected[extra_key], f"{label}: {extra_key} differs from Node"
