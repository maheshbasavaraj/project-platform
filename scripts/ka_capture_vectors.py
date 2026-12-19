#!/usr/bin/env python3
"""Dev-only: capture golden Kernel Arcade grading vectors from the Node reference.

Starts ``server.js`` from the Kernel-Arcade reference checkout on a random high
port (with the dev ``SESSION_SECRET`` so the issued tokens verify in Python),
asks every (mode, algorithm) combination for a session, probes the reference's
``/api/submit`` until the scenario's expected answers are known, then submits a
~70% correct / ~30% wrong action list and records the Node grading result.

Usage:
    python scripts/ka_capture_vectors.py [--ref-dir PATH] [--out PATH] [--seed N]

The output (``tests/fixtures/kernel_arcade_vectors.json``) is committed so
``tests/test_kernel_arcade.py`` can replay the exact Node-issued tokens and
actions against the Python port without needing Node at test time.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REF_DIR = Path("F:/AI Projects/_refs/Kernel-Arcade-ref")
DEFAULT_OUT = ROOT / "tests" / "fixtures" / "kernel_arcade_vectors.json"
DEV_SECRET = "kernel-arcade-dev-secret-change-me"
PLAYER = {"name": "Fixture", "usn": "FIX01"}
ELAPSED_CHOICES = [38000, 40000, 42000, 43500, 45000, 47000]

# (mode, algorithm, hints, perfect). "perfect" runs answer everything correctly
# with zero hints; the mixed runs always contain at least one wrong answer.
COMBOS = [
    ("scheduler", "fcfs", 1, False),
    ("scheduler", "sjf", 0, False),
    ("scheduler", "rr", 1, False),
    ("scheduler", "priority", 2, False),
    ("memory", "fifo", 0, True),
    ("memory", "lru", 1, False),
    ("memory", "optimal", 1, False),
    ("memory", "clock", 2, False),
    ("disk", "fcfs", 1, False),
    ("disk", "sstf", 2, False),
    ("disk", "scan", 1, False),
    ("alloc", "first", 1, False),
    ("alloc", "best", 1, False),
    ("alloc", "worst", 1, False),
    ("fs", "contiguous", 1, False),
    ("fs", "linked", 1, False),
    ("fs", "indexed", 1, False),
    ("sync", "critical", 1, False),
    ("sync", "peterson", 1, False),
    ("sync", "hardware", 1, False),
    ("sync", "mutex", 1, False),
    ("sync", "semaphore", 1, False),
    ("lockdown", "mutex", 1, False),
    ("lockdown", "binary", 1, False),
    ("lockdown", "counting", 2, False),
    ("vm", "fifo", 1, False),
    ("deadlock", "avoidance", 1, False),
]

VECTOR_KEYS = ["mode", "algorithm", "token", "session_payload", "actions", "elapsed", "hints", "node_result"]


# --------------------------------------------------------------------------- #
# Reference server lifecycle
# --------------------------------------------------------------------------- #

def pick_port() -> int:
    """Return an unused high port, preferring a random one over an ephemeral bind."""
    for _ in range(60):
        port = random.randint(20000, 60000)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def post_json(base: str, path: str, body: dict, timeout: float = 15.0) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        base + path, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def wait_ready(base: str, proc: subprocess.Popen, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"node server.js exited early ({proc.returncode}): {out.strip()}")
        try:
            with urllib.request.urlopen(base + "/api/leaderboard", timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:  # noqa: BLE001 - server not listening yet
            time.sleep(0.25)
    raise RuntimeError(f"node server.js did not become ready on {base} within {timeout}s")


def start_server(ref_dir: Path) -> tuple[subprocess.Popen, str]:
    server_js = ref_dir / "server.js"
    if not server_js.is_file():
        raise RuntimeError(f"reference server not found: {server_js}")

    last_error: Exception | None = None
    for _ in range(3):
        port = pick_port()
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, PORT=str(port), SESSION_SECRET=DEV_SECRET)
        proc = subprocess.Popen(
            ["node", "server.js"],
            cwd=str(ref_dir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            wait_ready(base, proc)
            return proc, base
        except Exception as exc:  # noqa: BLE001 - retry on another port
            last_error = exc
            stop_server(proc)
    raise RuntimeError(f"could not start node reference: {last_error}")


def stop_server(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
    finally:
        if proc.stdout:
            proc.stdout.close()


# --------------------------------------------------------------------------- #
# Building "right" and "wrong" actions from the probe's expected data
# --------------------------------------------------------------------------- #

def _scheduler_actions(payload: dict, probe: dict) -> tuple[list, list]:
    ids = [p["id"] for p in probe["expected"]]
    right = list(ids)
    wrong = []
    for i, pid in enumerate(ids):
        alt = ids[(i + 1) % len(ids)]
        wrong.append(f"{pid}-x" if alt == pid else alt)
    return right, wrong


def _memory_actions(payload: dict, probe: dict) -> tuple[list, list]:
    steps = probe["expected"]["steps"]
    right = [{"hit": s["hit"], "victim": None if s["hit"] else s["victim"]} for s in steps]
    wrong = [
        {"hit": not s["hit"], "victim": s["memory"][0] if s["hit"] and s["memory"] else None}
        for s in steps
    ]
    return right, wrong


def _disk_actions(payload: dict, probe: dict) -> tuple[list, list]:
    right = [int(track) for track in probe["expectedOrder"]]
    wrong = []
    for track in right:
        alt = next((x for x in right if x != track), track + 1)
        wrong.append(alt)
    return right, wrong


def _vm_actions(payload: dict, probe: dict) -> tuple[list, list]:
    steps = probe["expected"]
    right = [{"hit": s["hit"], "fault": s["fault"]} for s in steps]
    wrong = [{"hit": not s["hit"], "fault": None if s["fault"] else "PURE"} for s in steps]
    return right, wrong


def _fs_actions(payload: dict, probe: dict) -> tuple[list, list]:
    right = [list(blocks) if blocks is not None else None for blocks in probe["expectedBlocks"]]
    wrong = [list(blocks[:-1]) if blocks else [0] for blocks in right]
    return right, wrong


def _alloc_actions(payload: dict, probe: dict) -> tuple[list, list]:
    hole_ids = [h["id"] for h in payload["holes"]]
    right = list(probe["expectedHoles"])
    wrong = []
    for hid in right:
        alt = next((x for x in hole_ids if x != hid), None)
        if alt is None:
            alt = (hid + 1) if isinstance(hid, int) else -1
        wrong.append(alt)
    return right, wrong


_SYNC_WRONG = {
    "ok": "violation",
    "violation": "ok",
    "enter": "wait",
    "wait": "enter",
    "acquired": "busy",
    "busy": "acquired",
    "freed": "error",
    "error": "freed",
    "no": "yes",
    "yes": "no",
    "block": "acquired",
}


def _sync_wrong_key(expected: str) -> str:
    if expected in _SYNC_WRONG:
        return _SYNC_WRONG[expected]
    if expected.startswith("s") and expected[1:].isdigit():
        value = int(expected[1:])
        return f"s{value + 1 if value == 0 else value - 1}"
    return "wrong"


def _sync_actions(payload: dict, probe: dict) -> tuple[list, list]:
    right = list(probe["expected"])
    return right, [_sync_wrong_key(key) for key in right]


_LOCKDOWN_KEYS = ("acquire", "block", "release", "reject")


def _lockdown_actions(payload: dict, probe: dict) -> tuple[list, list]:
    right = list(probe["expected"])
    wrong = []
    for key in right:
        idx = _LOCKDOWN_KEYS.index(key) if key in _LOCKDOWN_KEYS else 0
        wrong.append(_LOCKDOWN_KEYS[(idx + 1) % len(_LOCKDOWN_KEYS)])
    return right, wrong


BUILDERS = {
    "scheduler": _scheduler_actions,
    "memory": _memory_actions,
    "disk": _disk_actions,
    "vm": _vm_actions,
    "fs": _fs_actions,
    "alloc": _alloc_actions,
    "sync": _sync_actions,
    "lockdown": _lockdown_actions,
}


def _deadlock_requests(payload: dict) -> list[dict]:
    allocation, maximum, available = payload["allocation"], payload["max"], payload["available"]
    m = len(available)
    need = [[maximum[i][j] - allocation[i][j] for j in range(m)] for i in range(len(allocation))]
    requests = []
    for i in range(8):
        pid = i % len(allocation)
        requests.append({"pid": pid, "req": [1 if need[pid][j] > 0 else 0 for j in range(m)]})
    return requests


def _deadlock_right_grants(base: str, token: str, requests: list[dict]) -> list[bool]:
    """Recover the canonical per-step grant for each request.

    Node's ``expected`` extra for deadlock is computed from the *final* work
    state, so it cannot be used to label individual steps. Instead replay the
    prefix with already-known grants and ask Node whether step i's grant=True
    answer scored a point; ``correct == i + 1`` means the canonical call was
    "grant".
    """
    grants: list[bool] = []
    for i in range(len(requests)):
        prefix = [
            {"pid": requests[j]["pid"], "req": requests[j]["req"], "grant": grants[j] if j < i else True}
            for j in range(i + 1)
        ]
        status, res = post_json(base, "/api/submit", {"sessionId": token, "actions": prefix, "elapsed": 0, "hints": 0})
        if status != 200:
            raise RuntimeError(f"deadlock prefix probe failed: {status} {res}")
        grants.append(res.get("correct") == i + 1)
    return grants


# --------------------------------------------------------------------------- #
# Vector capture
# --------------------------------------------------------------------------- #

def capture_vector(base: str, mode: str, algorithm: str, hints: int, perfect: bool, rng: random.Random) -> dict:
    status, session = post_json(
        base, "/api/session", {"player": PLAYER, "algorithm": algorithm, "level": 1, "mode": mode}
    )
    if status != 201:
        raise RuntimeError(f"session failed for {mode}/{algorithm}: {status} {session}")
    token = session["id"]
    payload = {k: v for k, v in session.items() if k != "id"}

    if mode == "deadlock":
        requests = _deadlock_requests(payload)
        grants = _deadlock_right_grants(base, token, requests)
        right = [{**req, "grant": grant} for req, grant in zip(requests, grants, strict=True)]
        wrong = [{**req, "grant": not grant} for req, grant in zip(requests, grants, strict=True)]
    else:
        status, probe = post_json(base, "/api/submit", {"sessionId": token, "actions": [], "elapsed": 0, "hints": 0})
        if status != 200:
            raise RuntimeError(f"probe submit failed for {mode}/{algorithm}: {status} {probe}")
        right, wrong = BUILDERS[mode](payload, probe)

    n = len(right)
    elapsed = rng.choice(ELAPSED_CHOICES)

    if perfect:
        actions = list(right)
        status, result = post_json(
            base, "/api/submit", {"sessionId": token, "actions": actions, "elapsed": elapsed, "hints": hints}
        )
        if status != 200 or result.get("correct") != result.get("total"):
            raise RuntimeError(f"perfect vector {mode}/{algorithm} was not perfect: {result}")
        return {
            "mode": mode,
            "algorithm": algorithm,
            "token": token,
            "session_payload": payload,
            "actions": actions,
            "elapsed": elapsed,
            "hints": hints,
            "node_result": result,
        }

    # ~30% wrong; for fs keep the first file correct so the wrong placement does
    # not consume the blocks every later file expected.
    candidates = list(range(1, n)) if mode == "fs" and n > 1 else list(range(n))
    k = max(1, min(len(candidates), round(n * 0.3)))
    attempts = [sorted(rng.sample(candidates, k))]
    if mode == "deadlock":
        attempts += [list(range(n)), [n - 1], [0]]

    result = None
    actions = None
    for wrong_indices in attempts:
        wrong_set = set(wrong_indices)
        actions = [wrong[i] if i in wrong_set else right[i] for i in range(n)]
        status, result = post_json(
            base, "/api/submit", {"sessionId": token, "actions": actions, "elapsed": elapsed, "hints": hints}
        )
        if status != 200:
            raise RuntimeError(f"submit failed for {mode}/{algorithm}: {status} {result}")
        if result["correct"] < result["total"]:
            break
    else:
        raise RuntimeError(f"could not build a vector with a wrong answer for {mode}/{algorithm}: {result}")

    return {
        "mode": mode,
        "algorithm": algorithm,
        "token": token,
        "session_payload": payload,
        "actions": actions,
        "elapsed": elapsed,
        "hints": hints,
        "node_result": result,
    }


# --------------------------------------------------------------------------- #
# Validation + summary
# --------------------------------------------------------------------------- #

def validate(vectors: list[dict]) -> dict:
    expected_modes = {
        "scheduler", "memory", "disk", "alloc", "fs", "sync", "lockdown", "vm", "deadlock"
    }
    assert vectors, "no vectors captured"
    for vector in vectors:
        assert list(vector.keys()) == VECTOR_KEYS, f"bad keys: {list(vector.keys())}"
        assert vector["session_payload"].get("mode") == vector["mode"]
        assert isinstance(vector["actions"], list) and vector["actions"], "empty actions"
        result = vector["node_result"]
        for key in ("score", "correct", "total", "elapsed", "mode", "algorithm", "hintsUsed", "hintPenalty"):
            assert key in result, f"node_result missing {key}"
        assert result["mode"] == vector["mode"]
        assert result["algorithm"] == vector["algorithm"]
        assert result["hintsUsed"] == vector["hints"]
        assert isinstance(result["score"], int) and result["score"] >= 0
        assert result["total"] == len(vector["actions"])
        assert 0 <= result["correct"] <= result["total"]

    successes = [v for v in vectors if v["node_result"]["correct"] == v["node_result"]["total"]]
    imperfect = [v for v in vectors if v["node_result"]["correct"] < v["node_result"]["total"]]
    assert len(successes) == 1, f"expected exactly one perfect vector, got {len(successes)}"
    assert len(imperfect) == len(vectors) - 1, "every non-perfect vector must contain a wrong answer"
    assert any(v["hints"] == 0 and v["node_result"]["correct"] < v["node_result"]["total"] for v in vectors), (
        "need a hints=0 vector that still exercises a penalty"
    )

    modes = sorted({v["mode"] for v in vectors})
    assert set(modes) == expected_modes, f"missing modes: {expected_modes - set(modes)}"
    assert len(vectors) >= 26, f"need at least 26 vectors, got {len(vectors)}"

    counts = Counter(v["mode"] for v in vectors)
    score_ranges = {}
    for mode in modes:
        scores = [v["node_result"]["score"] for v in vectors if v["mode"] == mode]
        score_ranges[mode] = {"min": min(scores), "max": max(scores)}
    return {
        "total_vectors": len(vectors),
        "modes": len(modes),
        "counts_per_mode": {mode: counts[mode] for mode in modes},
        "score_ranges_per_mode": score_ranges,
        "hints_zero_vectors": sum(1 for v in vectors if v["hints"] == 0),
        "perfect_vectors": len(successes),
        "vectors_with_wrong_answers": len(imperfect),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ref-dir", type=Path, default=DEFAULT_REF_DIR, help="Kernel-Arcade reference checkout")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="fixture JSON to write")
    parser.add_argument("--seed", type=int, default=20261219, help="seed for wrong-answer placement / elapsed pick")
    args = parser.parse_args(argv)

    rng = random.Random(args.seed)
    proc: subprocess.Popen | None = None
    vectors: list[dict] = []
    try:
        proc, base = start_server(args.ref_dir)
        print(f"node reference listening on {base}", file=sys.stderr)
        for mode, algorithm, hints, perfect in COMBOS:
            vector = capture_vector(base, mode, algorithm, hints, perfect, rng)
            vectors.append(vector)
            res = vector["node_result"]
            label = "perfect" if res["correct"] == res["total"] else "mixed"
            print(
                f"  {mode:9s} {algorithm:10s} hints={hints} {label:7s} "
                f"correct={res['correct']}/{res['total']} score={res['score']}",
                file=sys.stderr,
            )
    finally:
        stop_server(proc)

    summary = validate(vectors)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Re-read what landed on disk so the check covers the committed artifact.
    reloaded = json.loads(args.out.read_text(encoding="utf-8"))
    assert len(reloaded) == len(vectors)

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
