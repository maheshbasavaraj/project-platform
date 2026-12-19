"""Pure-Python port of the Kernel Arcade grading and simulation logic.

Everything here mirrors the Node reference implementation
(``F:/AI Projects/_refs/Kernel-Arcade-ref``):

* ``server.js`` — generators, graders, session payloads, ``/api/submit`` scoring.
* ``web/public/game/algos.js`` — bankers, demand paging, file allocation,
  synchronization and lockdown simulators.

No FastAPI / I/O imports: the module is pure functions plus the ``MODES`` and
``HINT_COST`` tables. JSON field names stay exactly as the browser expects them
(``refString``, ``maxPage``, ``expectedOrder``, ``expectedHoles``, ...).

JS semantics preserved on purpose:

* ``Math.floor`` -> ``int(random.random() * n)`` (never ``round``), and
  ``math.floor(x / 2)`` for the elapsed-time bonus.
* ``===`` (strict equality) is implemented by ``_strict_eq`` so ``"1"`` never
  matches ``1`` and booleans never match numbers, exactly like the graders.
* ``Number(x)`` coercion (``Number("3") === 3``, ``Number(null) === 0``) is
  implemented by ``_js_number`` because the disk / alloc / fs graders rely on it.
* ``val || null`` is ``x if x else None``.
* Random draws go through the stdlib ``random`` module (seed it in tests).
"""

from __future__ import annotations

import math
import random
import re
import time
from typing import Any

MODES = ("scheduler", "memory", "disk", "alloc", "deadlock", "vm", "fs", "sync", "lockdown")

# Points deducted per hint, per mode (server.js HINT_COST).
HINT_COST = {
    "scheduler": 75,
    "memory": 50,
    "disk": 60,
    "alloc": 40,
    "deadlock": 40,
    "vm": 40,
    "fs": 40,
    "sync": 40,
    "lockdown": 40,
}

_MAX_HINTS = 50
_DEFAULT_HINT_COST = 40
_SECOND = 1000.0

# ==================== JS HELPERS ====================

_INT_RE = re.compile(r"^[+-]?\d+$")


def _strict_eq(a: Any, b: Any) -> bool:
    """JS ``===`` for JSON-shaped values (no bool/int/str coercion)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    return bool(a == b)


def _js_number(value: Any) -> float:
    """JS ``Number(value)`` for JSON-shaped values (NaN when not numeric)."""
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return 0
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return 0
        low = text.lower()
        if low in ("infinity", "+infinity"):
            return math.inf
        if low == "-infinity":
            return -math.inf
        try:
            if _INT_RE.match(text):
                return int(text)
            if low.startswith(("0x", "-0x", "+0x")):
                return int(text, 16)
            return float(text)
        except ValueError:
            return math.nan
    if isinstance(value, list):
        if not value:
            return 0
        if len(value) == 1:
            return _js_number(value[0])
        return math.nan
    return math.nan


def _is_integer(value: Any) -> bool:
    """JS ``Number.isInteger`` for an already-coerced number."""
    if isinstance(value, bool):
        return True
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer()
    return False


def _js_num_or(value: Any, default: float) -> Any:
    """JS ``Number(value) || default`` (NaN and 0 are falsy)."""
    number = _js_number(value)
    if isinstance(number, float) and math.isnan(number):
        return default
    if number == 0:
        return default
    return number


def _js_str(value: Any) -> str:
    """JS ``String(value)`` for JSON-shaped values."""
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
        if value.is_integer() and abs(value) < 1e21:
            return str(int(value))
        return repr(value)
    if isinstance(value, list):
        return ",".join("" if item is None else _js_str(item) for item in value)
    return "[object Object]"


def _finite(value: Any, default: float = 0) -> Any:
    """Coerce a JSON value to a finite number (NaN / Infinity -> default)."""
    number = _js_number(value)
    if isinstance(number, float) and not math.isfinite(number):
        return default
    return number


def _int_like(value: Any, default: int = 1) -> int:
    """Best-effort integer for generator sizing (level, etc.)."""
    number = _js_number(value)
    if isinstance(number, float) and not math.isfinite(number):
        return default
    if isinstance(number, bool):
        return int(number)
    return int(number)


def _normalize_int(number: Any) -> Any:
    """Turn integral floats (2.0 from JSON) into ints so text output matches JS."""
    if isinstance(number, float) and number.is_integer():
        return int(number)
    return number


def _sorted_by_id(items: list[dict], *keys: str) -> list[dict]:
    return sorted(items, key=lambda item: tuple(item.get(k) for k in keys))


# ==================== CPU SCHEDULING ====================


def workload(algorithm: str = "fcfs", count: int = 6) -> list[dict]:
    processes = [
        {
            "id": f"P{i + 1}",
            "arrival": 0 if i == 0 else int(random.random() * 8),
            "burst": 2 + int(random.random() * 7),
            "priority": 1 + int(random.random() * 5),
        }
        for i in range(count)
    ]
    processes.sort(key=lambda p: (p["arrival"], p["id"]))
    # Display order shuffled — the player must find the right one, not read it top-down.
    random.shuffle(processes)
    if algorithm == "sjf":
        # Make sure there are clear short/long jobs.
        for i, proc in enumerate(processes):
            if i % 3 == 0:
                proc["burst"] = 1 + int(random.random() * 3)
            elif i % 3 == 1:
                proc["burst"] = 8 + int(random.random() * 5)
    return processes


def _drop_identity(items: list[dict], target: dict) -> None:
    for i, item in enumerate(items):
        if item is target:
            del items[i]
            return


def expected_order_fcfs(processes: list[dict]) -> list[dict]:
    remaining = list(processes)
    order: list[dict] = []
    now = 0
    while remaining:
        ready = [p for p in remaining if p["arrival"] <= now]
        if not ready:
            now = min(p["arrival"] for p in remaining)
            continue
        ready.sort(key=lambda p: (p["arrival"], p["id"]))
        nxt = ready[0]
        order.append({"id": nxt["id"], "burst": nxt["burst"], "arrival": nxt["arrival"]})
        now += nxt["burst"]
        _drop_identity(remaining, nxt)
    return order


def expected_order_sjf(processes: list[dict]) -> list[dict]:
    remaining = list(processes)
    order: list[dict] = []
    now = 0
    while remaining:
        ready = [p for p in remaining if p["arrival"] <= now]
        if not ready:
            now = min(p["arrival"] for p in remaining)
            continue
        # SJF: shortest burst time first.
        ready.sort(key=lambda p: (p["burst"], p["arrival"], p["id"]))
        nxt = ready[0]
        order.append({"id": nxt["id"], "burst": nxt["burst"], "arrival": nxt["arrival"]})
        now += nxt["burst"]
        _drop_identity(remaining, nxt)
    return order


def expected_order_rr(processes: list[dict], quantum: int = 3) -> list[dict]:
    remaining = [{**p, "remaining": p["burst"]} for p in processes]
    order: list[dict] = []
    now = 0
    queue: list[dict] = []
    queued: set = set()
    completed: set = set()

    while len(completed) < len(processes):
        # Add newly arrived processes to the queue.
        for proc in remaining:
            if proc["arrival"] <= now and proc["id"] not in queued and proc["id"] not in completed:
                queue.append(proc)
                queued.add(proc["id"])

        if not queue:
            # Advance time to the next arrival.
            now = min(p["arrival"] for p in processes if p["id"] not in completed)
            continue

        current = queue.pop(0)
        exec_time = min(quantum, current["remaining"])
        order.append({
            "id": current["id"],
            "burst": exec_time,
            "arrival": current["arrival"],
            "preempted": current["remaining"] > quantum,
        })
        current["remaining"] -= exec_time
        now += exec_time

        # Add processes that arrived during execution.
        for proc in remaining:
            if (proc["arrival"] <= now and proc["id"] not in queued
                    and proc["id"] not in completed and proc is not current):
                queue.append(proc)
                queued.add(proc["id"])

        if current["remaining"] > 0:
            queue.append(current)
        else:
            completed.add(current["id"])
    return order


def expected_order_priority(processes: list[dict]) -> list[dict]:
    remaining = list(processes)
    order: list[dict] = []
    now = 0
    # JS compares `a.priority - b.priority`; a missing priority yields NaN and the
    # comparator falls through to arrival then id, so missing priorities sort like FCFS.
    has_priority = all(isinstance(p.get("priority"), (int, float)) and not isinstance(p.get("priority"), bool)
                       for p in processes)
    while remaining:
        ready = [p for p in remaining if p["arrival"] <= now]
        if not ready:
            now = min(p["arrival"] for p in remaining)
            continue
        # Priority: lower number = higher priority.
        if has_priority:
            ready.sort(key=lambda p: (p["priority"], p["arrival"], p["id"]))
        else:
            ready.sort(key=lambda p: (p["arrival"], p["id"]))
        nxt = ready[0]
        entry = {
            "id": nxt["id"],
            "burst": nxt["burst"],
            "arrival": nxt["arrival"],
        }
        if nxt.get("priority") is not None:
            entry["priority"] = nxt["priority"]
        order.append(entry)
        now += nxt["burst"]
        _drop_identity(remaining, nxt)
    return order


def expected_order(processes: list[dict], algorithm: str = "fcfs") -> list[dict]:
    if algorithm == "sjf":
        return expected_order_sjf(processes)
    if algorithm == "rr":
        return expected_order_rr(processes)
    if algorithm == "priority":
        return expected_order_priority(processes)
    return expected_order_fcfs(processes)


# ==================== MEMORY MANAGEMENT ====================


def generate_reference_string(length: int = 20, max_page: int = 7) -> list[int]:
    refs: list[int] = []
    current = int(random.random() * max_page) + 1
    for _ in range(length):
        refs.append(current)
        # 60% chance to stay near current, 40% random jump.
        if random.random() < 0.6:
            current = max(1, min(max_page, current + int(random.random() * 3) - 1))
        else:
            current = int(random.random() * max_page) + 1
    return refs


def page_replacement_fifo(ref_string: list[int], frames: int) -> dict:
    memory: list[int] = []
    order: list[int] = []  # insertion order for FIFO
    faults: list[int] = []
    steps: list[dict] = []

    for idx, page in enumerate(ref_string):
        hit = page in memory
        victim = None
        if not hit:
            if len(memory) < frames:
                memory.append(page)
                order.append(page)
            else:
                victim = order.pop(0)
                memory[memory.index(victim)] = page
                order.append(page)
            faults.append(idx)
        steps.append({
            "page": page,
            "memory": list(memory),
            "hit": hit,
            "victim": victim,
            "faultCount": len(faults),
        })
    return {"steps": steps, "totalFaults": len(faults), "algorithm": "FIFO"}


def page_replacement_lru(ref_string: list[int], frames: int) -> dict:
    memory: list[int] = []
    recent_use: dict[int, int] = {}
    faults: list[int] = []
    steps: list[dict] = []

    for idx, page in enumerate(ref_string):
        hit = page in memory
        victim = None
        if not hit:
            if len(memory) < frames:
                memory.append(page)
            else:
                # Least recently used (ties keep the earlier slot, like the JS reduce).
                lru = memory[0]
                for candidate in memory:
                    if recent_use[candidate] < recent_use[lru]:
                        lru = candidate
                victim = lru
                memory[memory.index(victim)] = page
            faults.append(idx)
        recent_use[page] = idx
        steps.append({
            "page": page,
            "memory": list(memory),
            "hit": hit,
            "victim": victim,
            "faultCount": len(faults),
        })
    return {"steps": steps, "totalFaults": len(faults), "algorithm": "LRU"}


def page_replacement_optimal(ref_string: list[int], frames: int) -> dict:
    memory: list[int] = []
    faults: list[int] = []
    steps: list[dict] = []

    for idx, page in enumerate(ref_string):
        hit = page in memory
        victim = None
        if not hit:
            if len(memory) < frames:
                memory.append(page)
            else:
                # Page used farthest in the future (or never). The JS loop keeps
                # scanning after a never-used page, so the LAST such page wins.
                farthest = -1
                victim = memory[0]
                for candidate in memory:
                    tail = ref_string[idx + 1:]
                    next_use = tail.index(candidate) if candidate in tail else -1
                    if next_use == -1:
                        victim = candidate
                        farthest = math.inf
                    elif next_use > farthest:
                        farthest = next_use
                        victim = candidate
                memory[memory.index(victim)] = page
            faults.append(idx)
        steps.append({
            "page": page,
            "memory": list(memory),
            "hit": hit,
            "victim": victim,
            "faultCount": len(faults),
        })
    return {"steps": steps, "totalFaults": len(faults), "algorithm": "OPTIMAL"}


def page_replacement_clock(ref_string: list[int], frames: int) -> dict:
    memory: list[int] = []
    ref_bits: list[int] = []
    clock_hand = 0
    faults: list[int] = []
    steps: list[dict] = []

    for idx, page in enumerate(ref_string):
        hit = page in memory
        victim = None
        if hit:
            ref_bits[memory.index(page)] = 1
        else:
            if len(memory) < frames:
                memory.append(page)
                ref_bits.append(1)
            else:
                # Sweep until a reference bit of 0 is found.
                while True:
                    if ref_bits[clock_hand] == 0:
                        victim = memory[clock_hand]
                        memory[clock_hand] = page
                        ref_bits[clock_hand] = 1
                        clock_hand = (clock_hand + 1) % frames
                        break
                    ref_bits[clock_hand] = 0
                    clock_hand = (clock_hand + 1) % frames
            faults.append(idx)
        steps.append({
            "page": page,
            "memory": list(memory),
            "refBits": list(ref_bits),
            "clockHand": clock_hand,
            "hit": hit,
            "victim": victim,
            "faultCount": len(faults),
        })
    return {"steps": steps, "totalFaults": len(faults), "algorithm": "CLOCK"}


def page_replacement(ref_string: list[int], frames: int, algorithm: str = "fifo") -> dict:
    if algorithm == "lru":
        return page_replacement_lru(ref_string, frames)
    if algorithm == "optimal":
        return page_replacement_optimal(ref_string, frames)
    if algorithm == "clock":
        return page_replacement_clock(ref_string, frames)
    return page_replacement_fifo(ref_string, frames)


# ==================== DISK SCHEDULING ====================


def generate_disk_requests(count: int = 8, max: int = 199) -> list[int]:
    seen: set[int] = set()
    while len(seen) < count:
        seen.add(5 + int(random.random() * (max - 10)))
    values = list(seen)
    # Shuffled — a sorted strip would leak the FCFS answer.
    random.shuffle(values)
    return values


def disk_fcfs(requests: list[int], head: int) -> dict:
    return {"order": list(requests)}


def disk_sstf(requests: list[int], head: int) -> dict:
    remaining = list(requests)
    order: list[int] = []
    pos = head
    while remaining:
        remaining.sort(key=lambda r: (abs(r - pos), r))
        nxt = remaining.pop(0)
        order.append(nxt)
        pos = nxt
    return {"order": order}


def disk_scan(requests: list[int], head: int, max: int = 199, direction: str = "up") -> dict:
    """SCAN as graded by server.js: boundary travel is not a request, so the
    boundary track never appears in the answer list."""
    up = sorted((r for r in requests if r >= head))
    down = sorted((r for r in requests if r < head), reverse=True)
    order = [*up, *down] if direction == "up" else [*down, *up]
    return {"order": order}


def disk_schedule(requests: list[int], head: int, algorithm: str) -> dict:
    if algorithm == "sstf":
        return disk_sstf(requests, head)
    if algorithm == "scan":
        return disk_scan(requests, head)
    return disk_fcfs(requests, head)


def total_seek(head: int, order: list) -> int:
    pos = head
    total = 0
    for track in order:
        total += abs(track - pos)
        pos = track
    return total


# ==================== MEMORY ALLOCATION ====================


def generate_alloc_puzzle(hole_count: int = 5, req_count: int = 5) -> dict:
    holes = [
        {"id": i, "size": 20 + int(random.random() * 180)}
        for i in range(hole_count)
    ]
    # Shuffled — hole size order shouldn't hint first-fit.
    random.shuffle(holes)
    req_sizes = [10 + int(random.random() * 90) for _ in range(req_count)]
    return {"holes": holes, "reqSizes": req_sizes}


def allocate_holes(holes_in: list[dict], req_sizes: list[int], strategy: str) -> dict:
    holes = [{**h} for h in holes_in]
    steps: list[dict] = []
    for req in req_sizes:
        chosen = None
        if strategy == "first":
            chosen = next((h for h in holes if h["size"] >= req), None)
        elif strategy == "best":
            fits = sorted((h for h in holes if h["size"] >= req), key=lambda h: (h["size"], h["id"]))
            chosen = fits[0] if fits else None
        else:  # worst
            fits = sorted((h for h in holes if h["size"] >= req), key=lambda h: (-h["size"], h["id"]))
            chosen = fits[0] if fits else None
        result = None
        if chosen is not None:
            chosen["size"] -= req
            result = {"holeId": chosen["id"], "leftover": chosen["size"]}
            if chosen["size"] == 0:
                _drop_identity(holes, chosen)
        steps.append({"req": req, "holeId": result["holeId"] if result else None})
    return {"steps": steps, "finalHoles": [{**h} for h in holes]}


# ==================== GENERATORS FOR THE NEW MODES ====================


def generate_deadlock_puzzle() -> dict:
    n, m = 4, 3
    max_matrix = [[1 + int(random.random() * 5) for _ in range(m)] for _ in range(n)]
    allocation = [[int(random.random() * (v + 1)) for v in row] for row in max_matrix]
    used = [sum(row[j] for row in allocation) for j in range(m)]
    total = [max(row[j] for row in allocation) + used[j] + int(random.random() * 3) for j in range(m)]
    available = [max(0, total[j] - used[j]) for j in range(m)]
    return {"allocation": allocation, "max": max_matrix, "available": available}


def generate_vm_puzzle(level: int) -> dict:
    lvl = _js_number(level)
    if isinstance(lvl, float) and not math.isfinite(lvl):
        lvl = 1
    frames = int(3 + min(2, lvl - 1))
    max_page = 8
    # ~15% of references address a page outside the process's valid range so the
    # PROTECTION FAULT choice is a live answer (not just decoration).
    refs: list[int] = []
    for _ in range(16):
        if random.random() < 0.15:
            refs.append(max_page + 1 + int(random.random() * 2))
        else:
            refs.append(int(random.random() * max_page))
    access = ["W" if random.random() < 0.35 else "R" for _ in refs]
    # Two distinct shared pages (drawn from the legal references) so COPY-ON-WRITE
    # can come up more than once in a run.
    legal_refs = [p for p in refs if p < max_page]
    shared: list[int] = []
    if legal_refs:
        for _ in range(2):
            page = legal_refs[int(random.random() * len(legal_refs))]
            if page not in shared:
                shared.append(page)
    return {"frames": frames, "maxPage": max_page, "refs": refs, "access": access, "shared": shared}


def generate_fs_puzzle(strategy: str = "indexed") -> dict:
    disk_size = 24
    file_count = 4
    files = [{"id": i + 1, "size": 2 + int(random.random() * 3)} for i in range(file_count)]

    def need(file: dict) -> int:
        return file["size"] + 1 if strategy == "indexed" else file["size"]

    total_need = sum(need(f) for f in files)
    used_target = max(1, min(4 + int(random.random() * 3), disk_size - total_need - 1))
    # Scatter used blocks, then require that plain first-fit still places every
    # file in order; reshuffle if it cannot.
    for _ in range(400):
        disk = [True] * disk_size
        for _ in range(used_target):
            disk[int(random.random() * disk_size)] = False
        probe = list(disk)
        ok = True
        for file in files:
            step = file_alloc_sim(probe, [file], strategy)["steps"][0]
            if not step or not step["blocks"]:
                ok = False
                break
            for block in step["blocks"]:
                probe[block] = False
        if ok:
            return {"diskSize": disk_size, "disk": disk, "files": files}
    # Fallback (first-fit always succeeds here): pack the files in order.
    disk = [False] * disk_size
    pos = 0
    for file in files:
        k = need(file)
        for d in range(k):
            disk[pos + d] = True
        pos += k
    return {"diskSize": disk_size, "disk": disk, "files": files}


_SYNC_ALGOS = ("critical", "peterson", "hardware", "mutex", "semaphore")
_PETERSON_PROG = ("flagT", "turn", "check", "cs", "flagF", "rem")


def generate_sync_puzzle(algorithm: str) -> dict:
    algo = algorithm if algorithm in _SYNC_ALGOS else "critical"
    for _ in range(300):
        puzzle: dict
        if algo == "critical":
            ops = ("enter", "exit", "work", "work")
            events = []
            for _ in range(8):
                proc = int(random.random() * 2)
                events.append({"p": proc, "op": ops[int(random.random() * len(ops))]})
            puzzle = {"events": events}
        elif algo == "peterson":
            pc = [0, 0]
            flag = [False, False]
            turn = None
            schedule: list[dict] = []
            guard = 0
            while len(schedule) < 44 and guard < 700:
                guard += 1
                proc = int(random.random() * 2)
                other = 1 - proc
                ins = _PETERSON_PROG[pc[proc]]
                blocked = ins == "check" and flag[other] and _strict_eq(turn, other)
                # Record the check either way: a spinning process is exactly the
                # case worth asking about. Only a process that got through advances.
                last = schedule[-1] if schedule else None
                if not (blocked and last and last["p"] == proc and last["ins"] == "check"):
                    schedule.append({"p": proc, "ins": ins})
                if ins == "flagT":
                    flag[proc] = True
                elif ins == "turn":
                    turn = other
                elif ins == "flagF":
                    flag[proc] = False
                if not blocked:
                    pc[proc] = (pc[proc] + 1) % len(_PETERSON_PROG)
            puzzle = {"schedule": schedule}
        elif algo == "hardware":
            ops_hw = []
            for _ in range(8):
                proc = int(random.random() * 2)
                ops_hw.append({"p": proc, "kind": "tsl" if random.random() < 0.72 else "release"})
            puzzle = {"ops": ops_hw}
        elif algo == "mutex":
            ops_mx = []
            for _ in range(8):
                proc = int(random.random() * 2)
                ops_mx.append({"p": proc, "kind": "acquire" if random.random() < 0.55 else "release"})
            puzzle = {"ops": ops_mx}
        else:
            # The JS object literal evaluates `initial` before `ops`.
            initial = int(random.random() * 3)
            ops_sem = []
            for _ in range(8):
                proc = int(random.random() * 2)
                ops_sem.append({"p": proc, "kind": "P" if random.random() < 0.5 else "V"})
            puzzle = {"initial": initial, "ops": ops_sem}
        # Reject puzzles whose answers never vary.
        keys = {step["answerKey"] for step in sync_sim(algo, puzzle)["steps"]}
        want = 3 if algo == "mutex" else 2
        if len(keys) >= want:
            return {"algo": algo, "puzzle": puzzle}
    fallback = {
        "critical": {"events": [
            {"p": 0, "op": "work"}, {"p": 0, "op": "enter"}, {"p": 1, "op": "work"}, {"p": 1, "op": "enter"},
            {"p": 0, "op": "exit"}, {"p": 0, "op": "work"}, {"p": 1, "op": "exit"}, {"p": 0, "op": "enter"}]},
        "peterson": {"schedule": [
            {"p": 0, "ins": "flagT"}, {"p": 0, "ins": "turn"}, {"p": 0, "ins": "check"}, {"p": 1, "ins": "flagT"},
            {"p": 1, "ins": "turn"}, {"p": 1, "ins": "check"}, {"p": 0, "ins": "cs"}, {"p": 1, "ins": "check"},
            {"p": 0, "ins": "flagF"}, {"p": 1, "ins": "check"}, {"p": 1, "ins": "cs"}, {"p": 1, "ins": "flagF"}]},
        "hardware": {"ops": [
            {"p": 0, "kind": "tsl"}, {"p": 1, "kind": "tsl"}, {"p": 1, "kind": "tsl"}, {"p": 0, "kind": "release"},
            {"p": 1, "kind": "tsl"}, {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"},
            {"p": 0, "kind": "tsl"}]},
        "mutex": {"ops": [
            {"p": 0, "kind": "acquire"}, {"p": 1, "kind": "acquire"}, {"p": 0, "kind": "acquire"},
            {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"}, {"p": 1, "kind": "acquire"},
            {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"}]},
        "semaphore": {"initial": 1, "ops": [
            {"p": 0, "kind": "P"}, {"p": 1, "kind": "P"}, {"p": 0, "kind": "P"}, {"p": 0, "kind": "V"},
            {"p": 1, "kind": "V"}, {"p": 0, "kind": "P"}, {"p": 1, "kind": "V"}, {"p": 0, "kind": "V"}]},
    }
    return {"algo": algo, "puzzle": fallback[algo]}


_LOCKDOWN_THREADS = ("T1", "T2", "T3", "T4")
_LOCKDOWN_KINDS = ("mutex", "binary", "counting")

_LOCKDOWN_FALLBACK = {
    "mutex": [
        {"t": "T1", "op": "enter"}, {"t": "T1", "op": "enter"}, {"t": "T2", "op": "enter"},
        {"t": "T1", "op": "leave"}, {"t": "T2", "op": "enter"}, {"t": "T3", "op": "leave"},
        {"t": "T2", "op": "leave"}, {"t": "T4", "op": "enter"}],
    "binary": [
        {"t": "T1", "op": "enter"}, {"t": "T2", "op": "enter"}, {"t": "T1", "op": "leave"},
        {"t": "T3", "op": "leave"}, {"t": "T2", "op": "enter"}, {"t": "T2", "op": "leave"},
        {"t": "T4", "op": "enter"}, {"t": "T4", "op": "leave"}],
    "counting": [
        {"t": "T1", "op": "enter"}, {"t": "T2", "op": "enter"}, {"t": "T3", "op": "enter"},
        {"t": "T4", "op": "leave"}, {"t": "T1", "op": "leave"}, {"t": "T4", "op": "enter"},
        {"t": "T2", "op": "leave"}, {"t": "T3", "op": "leave"}, {"t": "T4", "op": "leave"}],
}


def generate_lockdown_puzzle(kind: str) -> dict:
    k = kind if kind in _LOCKDOWN_KINDS else "mutex"
    units = 2 + int(random.random() * 2) if k == "counting" else 1
    threads = list(_LOCKDOWN_THREADS)
    for _ in range(400):
        script: list[dict] = []
        held: dict[str, int] = {}
        queue: list[str] = []
        value = units
        for _ in range(10):
            holders = list(held.keys())
            idle = [x for x in threads if x not in held]
            roll = random.random()
            if roll < 0.14 and idle:
                t = idle[int(random.random() * len(idle))]
                op = "leave"  # illegal: leave without holding
            elif roll < 0.22 and k == "mutex" and holders:
                t = holders[0]
                op = "enter"  # illegal: non-recursive re-lock
            elif holders and roll < 0.62:
                t = holders[int(random.random() * len(holders))]
                op = "leave"  # legal release
            else:
                t = threads[int(random.random() * len(threads))]
                op = "enter"  # arrival
            script.append({"t": t, "op": op})
            # Advance the canonical line so the next request sees real state.
            if op == "enter":
                if held.get(t, 0) > 0 and k == "mutex":
                    pass  # refused, state unchanged
                elif value > 0:
                    value -= 1
                    held[t] = held.get(t, 0) + 1
                else:
                    queue.append(t)
            elif t in held:
                left = held[t] - 1
                if left > 0:
                    held[t] = left
                else:
                    del held[t]
                value += 1
                if queue:
                    woken = queue.pop(0)
                    value -= 1
                    held[woken] = held.get(woken, 0) + 1
        sim = lockdown_sim(k, {"kind": k, "units": units, "threads": threads, "script": script})
        keys = {step["answerKey"] for step in sim["steps"]}
        legal = sum(1 for s in sim["steps"] if s["answerKey"] in ("acquire", "release"))
        if len(keys) >= 3 and legal >= 3:
            return {"kind": k, "units": units, "threads": threads, "script": script}
    return {"kind": k, "units": units, "threads": threads, "script": _LOCKDOWN_FALLBACK[k]}


# ==================== SESSION PAYLOAD ====================


def create_session_payload(mode: str = "scheduler", algorithm: str = "fcfs", level: Any = 1,
                           player: Any = None) -> dict:
    """The dict the session token signs: ``player`` + puzzle fields + ``algorithm``,
    ``level``, ``mode``. The router adds ``createdAt`` (ms) before signing."""
    lvl = _js_number(level)
    if isinstance(lvl, float) and not math.isfinite(lvl):
        lvl = 1

    if mode == "memory":
        frames = int(3 + lvl)
        ref_string = generate_reference_string(20, 7)
        return {"player": player, "refString": ref_string, "frames": frames,
                "algorithm": algorithm, "level": level, "mode": mode}
    if mode == "disk":
        head = 20 + int(random.random() * 100)
        requests = generate_disk_requests(8)
        return {"player": player, "requests": requests, "head": head,
                "algorithm": algorithm, "level": level, "mode": mode}
    if mode == "deadlock":
        puzzle = generate_deadlock_puzzle()
        return {"player": player, "allocation": puzzle["allocation"], "max": puzzle["max"],
                "available": puzzle["available"], "algorithm": algorithm, "level": level, "mode": mode}
    if mode == "vm":
        puzzle = generate_vm_puzzle(level)
        return {"player": player, "frames": puzzle["frames"], "maxPage": puzzle["maxPage"],
                "refs": puzzle["refs"], "access": puzzle["access"], "shared": puzzle["shared"],
                "algorithm": algorithm, "level": level, "mode": mode}
    if mode == "fs":
        puzzle = generate_fs_puzzle(algorithm)
        return {"player": player, "diskSize": puzzle["diskSize"], "disk": puzzle["disk"],
                "files": puzzle["files"], "algorithm": algorithm, "level": level, "mode": mode}
    if mode == "sync":
        generated = generate_sync_puzzle(algorithm)
        return {"player": player, "puzzle": generated["puzzle"], "algorithm": generated["algo"],
                "level": level, "mode": mode}
    if mode == "lockdown":
        puzzle = generate_lockdown_puzzle(algorithm)
        return {"player": player, "puzzle": puzzle, "algorithm": puzzle["kind"],
                "level": level, "mode": mode}
    if mode == "alloc":
        puzzle = generate_alloc_puzzle()
        return {"player": player, "holes": puzzle["holes"], "reqSizes": puzzle["reqSizes"],
                "algorithm": algorithm, "level": level, "mode": mode}
    # scheduler (and any unknown mode falls through to it, like server.js)
    processes = workload(algorithm)
    return {"player": player, "processes": processes, "algorithm": algorithm, "level": level, "mode": mode}


def session_response_fields(session: dict) -> dict:
    """What the browser gets after ``id``: the payload minus ``player`` (and ``createdAt``)."""
    return {key: value for key, value in session.items() if key not in ("player", "createdAt")}


# ==================== ALGOS.JS: LOCKDOWN ====================


def _lockdown_option_order(index: int) -> list[str]:
    """Deterministic option shuffle. JS multiplies beyond 2**53, so the float
    rounding of the LCG step is reproduced explicitly."""
    out = ["acquire", "block", "release", "reject"]
    seed = float(((index + 1) * 2654435761) % 2147483647)
    for j in (3, 2, 1):
        seed = (seed * 1103515245.0 + 12345.0) % 2147483648.0
        r = int(seed) % (j + 1)
        out[j], out[r] = out[r], out[j]
    return out


def lockdown_sim(kind: str, puzzle: dict) -> dict:
    k = kind if kind in _LOCKDOWN_KINDS else "mutex"
    pz = puzzle if isinstance(puzzle, dict) else {}
    default_units = 3 if k == "counting" else 1
    units = max(1, _normalize_int(_js_num_or(pz.get("units"), default_units)))
    script = pz.get("script") if isinstance(pz.get("script"), list) else []
    if k == "mutex":
        api = {"acquire": "lock(m)", "release": "unlock(m)"}
        zone = "the critical section"
    else:
        api = {"acquire": "P(S)  (wait)", "release": "V(S)  (signal)"}
        zone = "the single resource" if k == "binary" else "the resource pool"

    value = units
    held: dict[str, int] = {}
    queue: list[str] = []
    errors = 0
    trace: list[str] = []
    steps: list[dict] = []

    for i, ev in enumerate(script):
        ev = ev if isinstance(ev, dict) else {}
        t = _js_str(ev.get("t"))
        op = "leave" if _strict_eq(ev.get("op"), "leave") else "enter"
        holders = list(held.keys())
        before = value
        if k == "mutex":
            state_line = "Mutex: " + ("held by " + holders[0] if holders and holders[0] else "free")
        else:
            state_line = f"Free permits: {_js_str(value)}/{_js_str(units)}"
        queue_line = "Queue: " + (" → ".join(queue) if queue else "empty")

        owns = held.get(t, 0) > 0
        if op == "enter":
            if owns and k == "mutex":
                answer_key = "reject"
                explain = (t + " already owns the mutex. A plain mutex is not recursive, so a second lock() by the"
                           " owner is an error — if it were granted the thread would wait for itself forever.")
            elif value > 0:
                answer_key = "acquire"
                explain = (f"A unit is free, so {api['acquire']} succeeds: {t} enters {zone} and the free count"
                           f" goes {_js_str(before)} → {_js_str(before - 1)}.")
            else:
                answer_key = "block"
                explain = ("No unit is free. Granting " + t + " entry now would take the count below zero — the very"
                           " bug the primitive exists to prevent. " + t + " joins the queue and waits.")
        elif owns:
            answer_key = "release"
            if queue:
                explain = (
                    t + " owns the mutex and releases it; ownership passes straight to " + queue[0]
                    + ", the head of the queue, so no second thread can slip in first."
                    if k == "mutex"
                    else t + " returns its permit and " + queue[0] + " is woken and takes that unit immediately,"
                              " so the free count does not actually grow."
                )
            else:
                explain = (
                    t + " owns the mutex, so unlock() is legal: the mutex becomes free again."
                    if k == "mutex"
                    else f"{t} holds a unit, so {api['release']} is legal: the free count rises"
                         f" {_js_str(before)} → {_js_str(before + 1)}."
                )
        else:
            answer_key = "reject"
            explain = (
                t + " does not own the mutex, so unlock() must be refused. Ownership is exactly what separates a"
                    " mutex from a binary semaphore."
                if k == "mutex"
                else t + " never called " + api["acquire"] + ", so " + api["release"] + " here invents a permit."
                         " Every wait must be matched by exactly one signal from the same thread."
            )

        view = {
            "kind": k,
            "units": units,
            "value": value,
            "holders": [{"t": name, "n": held[name]} for name in holders],
            "queue": list(queue),
            "owner": (holders[0] if holders else None) if k == "mutex" else None,
        }
        labels = {
            "acquire": {
                "label": api["acquire"],
                "desc": "take the mutex if nobody owns it" if k == "mutex" else "take a permit if one is free",
            },
            "block": {
                "label": "block " + t,
                "desc": "park " + t + " on the queue until a unit frees up",
            },
            "release": {
                "label": api["release"],
                "desc": "give the mutex back" if k == "mutex" else "return a permit and wake a waiter",
            },
            "reject": {
                "label": "refuse the call",
                "desc": "the call is illegal — raise an error instead",
            },
        }
        options = [{"key": key, "label": labels[key]["label"], "desc": labels[key]["desc"]}
                   for key in _lockdown_option_order(i)]
        if op == "enter":
            prompt = t + " requests " + zone + ". "
        else:
            prompt = t + " reports it is leaving " + zone + ". "
        prompt += state_line + ". " + queue_line + ". What should the controller do?"

        steps.append({
            "index": len(steps),
            "prompt": prompt,
            "options": options,
            "answerKey": answer_key,
            "explain": explain,
            "view": view,
            "trace": list(trace),
        })

        # Replay the canonical call so the next request sees the real state.
        if answer_key == "acquire":
            value -= 1
            held[t] = held.get(t, 0) + 1
            trace.append(f"{t}: {api['acquire']} → admitted (free {_js_str(value + 1)} → {_js_str(value)})")
        elif answer_key == "block":
            queue.append(t)
            trace.append(f"{t}: {api['acquire']} → queued (free {_js_str(value)})")
        elif answer_key == "release":
            held[t] -= 1
            if held[t] <= 0:
                del held[t]
            value += 1
            nxt = None
            if queue:
                nxt = queue.pop(0)
                value -= 1
                held[nxt] = held.get(nxt, 0) + 1
            handed = "handed straight to " + nxt if nxt is not None else "free again"
            trace.append(f"{t}: {api['release']} → {handed} (free {_js_str(value)})")
        else:
            errors += 1
            called = api["acquire"] if op == "enter" else api["release"]
            trace.append(f"{t}: {called} → REFUSED (illegal, {errors} so far)")

    return {"steps": steps}


# ==================== ALGOS.JS: DEADLOCK AVOIDANCE ====================


def bankers_safe(allocation: list[list[int]], max_: list[list[int]], available: list[int]) -> dict:
    n = len(allocation)
    m = len(available)
    need = [[max_[i][j] - allocation[i][j] for j in range(len(allocation[i]))] for i in range(n)]
    work = list(available)
    finish = [False] * n
    seq: list[int] = []
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if finish[i]:
                continue
            if all(need[i][j] <= work[j] for j in range(len(need[i]))):
                for j in range(m):
                    work[j] += allocation[i][j]
                finish[i] = True
                seq.append(i)
                progress = True
    return {"safe": all(finish), "seq": seq}


def bankers_request(allocation: list[list[int]], max_: list[list[int]], available: list[int],
                    pid: int, req: list[int]) -> dict:
    m = len(available)
    need = [[max_[i][j] - allocation[i][j] for j in range(len(allocation[i]))] for i in range(len(allocation))]
    if any(req[j] > need[pid][j] for j in range(len(req))):
        return {"grant": False, "reason": "exceeds-need", "seq": []}
    if any(req[j] > available[j] for j in range(len(req))):
        return {"grant": False, "reason": "not-available", "seq": []}
    alloc2 = [list(row) for row in allocation]
    for j in range(m):
        alloc2[pid][j] += req[j]
    avail2 = [available[j] - req[j] for j in range(m)]
    chk = bankers_safe(alloc2, max_, avail2)
    return {"grant": chk["safe"], "reason": "safe" if chk["safe"] else "unsafe", "seq": chk["seq"]}


# ==================== ALGOS.JS: DEMAND PAGING ====================


def demand_paging_sim(pages: int, frames: int, refs: list[int], opts: dict) -> dict:
    opts = opts if isinstance(opts, dict) else {}
    access = opts.get("access") if isinstance(opts.get("access"), list) else []
    max_page = opts.get("maxPage")
    valid = [False] * pages
    resident: list[int] = []
    fifo: list[int] = []
    shared = list(opts.get("shared") or [])
    steps: list[dict] = []

    for idx, page in enumerate(refs):
        is_write = idx < len(access) and _strict_eq(access[idx], "W")
        legal = page >= 0 and max_page is not None and page < max_page
        hit: Any = None
        fault = None
        if not legal:
            hit = False
            fault = "PROT"
        elif valid[page]:
            if is_write and page in shared:
                hit = False
                fault = "COW"
                shared.pop(shared.index(page))
            else:
                hit = True
                fault = None
        else:
            hit = False
            fault = "PURE"
            if len(resident) < frames:
                resident.append(page)
                fifo.append(page)
                valid[page] = True
            else:
                victim = fifo.pop(0)
                valid[victim] = False
                resident[resident.index(victim)] = page
                fifo.append(page)
                valid[page] = True
        steps.append({
            "page": page,
            "access": access[idx] if idx < len(access) else None,
            "hit": hit,
            "fault": fault,
            "frames": list(resident),
        })
    return {"steps": steps}


# ==================== ALGOS.JS: FILE ALLOCATION ====================


def file_alloc_sim(disk: list, files: list[dict], strategy: str) -> dict:
    free = [i for i, f in enumerate(disk) if f]
    free_set = set(free)
    steps: list[dict] = []
    for file in files:
        chosen: list[int] | None = None
        if strategy == "contiguous":
            run_start = -1
            for st in range(0, len(disk) - file["size"] + 1):
                ok = True
                for k in range(file["size"]):
                    if (st + k) not in free_set:
                        ok = False
                        break
                if ok:
                    run_start = st
                    break
            chosen = [run_start + k for k in range(file["size"])] if run_start >= 0 else None
        elif strategy == "linked":
            chosen = free[:file["size"]] if len(free) >= file["size"] else None
        else:  # indexed: 1 index block + N data blocks
            chosen = free[:file["size"] + 1] if len(free) >= file["size"] + 1 else None
        if chosen:
            for block in chosen:
                free_set.discard(block)
                free.pop(free.index(block))
        steps.append({"fileId": file["id"], "size": file["size"], "blocks": chosen})
    return {"steps": steps}


def fs_placement_ok(disk: list, blocks: Any, file: dict, strategy: str) -> bool:
    if not isinstance(blocks, list) or not file:
        return False
    need = file["size"] + 1 if strategy == "indexed" else file["size"]
    if len(blocks) != need:
        return False
    seen: set[int] = set()
    for block in blocks:
        n = _js_number(block)
        if not _is_integer(n) or n < 0 or n >= len(disk):
            return False
        n = int(n)
        if not disk[n]:  # block is already in use
            return False
        if n in seen:  # same block picked twice
            return False
        seen.add(n)
    if strategy == "contiguous":
        ordered = sorted(seen)
        for k in range(1, len(ordered)):
            if ordered[k] != ordered[k - 1] + 1:
                return False
    return True


# ==================== ALGOS.JS: SYNCHRONIZATION ====================


def sync_sim(algorithm: str, puzzle: dict) -> dict:
    steps: list[dict] = []
    trace: list[str] = []
    pz = puzzle if isinstance(puzzle, dict) else {}

    def push(payload: dict) -> None:
        entry = {"index": len(steps), "trace": list(trace)}
        entry.update(payload)
        steps.append(entry)

    # ---------- The Critical-Section Problem ----------
    if algorithm == "critical":
        who: list = []
        for ev in pz.get("events") or []:
            before = list(who)
            if ev["op"] == "enter":
                key = "ok" if not before else "violation"
                explain = (
                    "The critical section was empty, so P" + _js_str(ev["p"]) + " may enter."
                    " Mutual exclusion holds."
                    if not before
                    else "P" + _js_str(ev["p"]) + " enters while P" + " and P".join(_js_str(x) for x in before)
                         + (" " + ("is" if len(before) == 1 else "are"))
                         + " still inside. Two processes share the critical section — mutual exclusion is violated."
                )
                who.append(ev["p"])
            elif ev["op"] == "exit":
                holds = ev["p"] in before
                key = "ok" if holds else "violation"
                explain = (
                    "P" + _js_str(ev["p"]) + " leaves the critical section, so it becomes free for the other process."
                    if holds
                    else "P" + _js_str(ev["p"]) + " exits without ever holding the lock — an illegal, unbalanced"
                         " release."
                )
                if holds:
                    who = [x for x in who if x != ev["p"]]
            else:
                key = "ok"
                explain = ("P" + _js_str(ev["p"]) + " is doing ordinary work outside the critical section."
                           " No shared data is touched, so this is always legal.")
            op_upper = _js_str(ev["op"]).upper()
            push({
                "event": ev["op"],
                "p": ev["p"],
                "prompt": "P" + _js_str(ev["p"]) + " executes " + op_upper + ". Is this legal?",
                "options": [
                    {"key": "ok", "label": "LEGAL", "desc": "Mutual exclusion still holds"},
                    {"key": "violation", "label": "VIOLATION",
                     "desc": "Two inside at once, or an unbalanced exit"},
                ],
                "answerKey": key,
                "explain": explain,
                "state": [
                    {"k": "Critical section",
                     "v": ("P" + ", P".join(_js_str(x) for x in before) + " inside") if before else "empty"},
                    {"k": "Event", "v": "P" + _js_str(ev["p"]) + " " + op_upper},
                ],
            })
            trace.append("P" + _js_str(ev["p"]) + " " + op_upper)

    # ---------- Peterson's Solution ----------
    if algorithm == "peterson":
        flag = [False, False]
        turn: Any = None
        inside: list = []
        for ev in pz.get("schedule") or []:
            p = ev["p"]
            o = 1 - p
            ins = ev["ins"]
            if ins == "flagT":
                flag[p] = True
            elif ins == "turn":
                turn = o  # process i sets turn = j
            elif ins == "cs":
                inside.append(p)
            elif ins == "flagF":
                flag[p] = False
                inside = [x for x in inside if x != p]
            if ins == "check":
                blocked = flag[o] and _strict_eq(turn, o)
                push({
                    "event": "check",
                    "p": p,
                    "prompt": "P" + _js_str(p) + " reaches its while-loop: while (flag[" + _js_str(o) + "] && turn == "
                              + _js_str(o) + "). Does it get into the critical section?",
                    "options": [
                        {"key": "enter", "label": "ENTERS", "desc": "The loop condition is false, so it proceeds"},
                        {"key": "wait", "label": "SPINS",
                         "desc": "The loop condition is true, so it keeps waiting"},
                    ],
                    "answerKey": "wait" if blocked else "enter",
                    "explain": (
                        "flag[" + _js_str(o) + "] is true AND turn is " + _js_str(o) + ", so the condition holds and P"
                        + _js_str(p) + " spins. It cannot enter until P" + _js_str(o)
                        + " clears its flag or turn changes."
                        if blocked
                        else "Either flag[" + _js_str(o) + "] is false, or turn is " + _js_str(p) + " instead of "
                             + _js_str(o) + ". The condition is false, so P" + _js_str(p)
                             + " enters the critical section."
                    ),
                    "state": [
                        {"k": "flag[0]", "v": _js_str(flag[0])},
                        {"k": "flag[1]", "v": _js_str(flag[1])},
                        {"k": "turn", "v": "—" if turn is None else _js_str(turn)},
                        {"k": "Critical section",
                         "v": ("P" + ", P".join(_js_str(x) for x in inside)) if inside else "empty"},
                    ],
                })
            trace.append("P" + _js_str(p) + " " + _js_str(ins))

    # ---------- Hardware support: test-and-set / swap ----------
    if algorithm == "hardware":
        lock = 0
        holder: Any = None
        for op in pz.get("ops") or []:
            p = op["p"]
            if op["kind"] == "tsl":
                busy = lock == 1
                key = "busy" if busy else "acquired"
                event = "tsl"
                opts = [
                    {"key": "acquired", "label": "ACQUIRES",
                     "desc": "TSL returned 0 — this process now holds the lock"},
                    {"key": "busy", "label": "SPINS", "desc": "TSL returned 1 — the lock was already taken"},
                ]
                explain = (
                    "The lock was already 1, so TSL returns 1 (and writes 1 again). P" + _js_str(p)
                    + " sees 1 and must keep spinning."
                    if busy
                    else "The lock was 0, so TSL returns 0 and writes 1 in one indivisible step. P" + _js_str(p)
                         + " sees 0 and now owns the lock."
                )
                if not busy:
                    lock = 1
                    holder = p
            else:
                mine = _strict_eq(holder, p)
                key = "freed" if mine else "error"
                event = "release"
                opts = [
                    {"key": "freed", "label": "FREED", "desc": "The lock becomes 0 again"},
                    {"key": "error", "label": "ERROR", "desc": "Releasing a lock this process does not hold"},
                ]
                explain = (
                    "P" + _js_str(p) + " holds the lock, so storing 0 releases it. The next TSL will now return 0."
                    if mine
                    else "P" + _js_str(p) + " does not hold the lock, so this release is illegal — it would free a"
                         " lock another process is using."
                )
                if mine:
                    lock = 0
                    holder = None
            push({
                "event": event,
                "p": p,
                "prompt": "P" + _js_str(p) + " executes the atomic "
                          + ("TSL lock" if op["kind"] == "tsl" else "STORE lock, #0 (release)")
                          + " instruction. What happens?",
                "options": opts,
                "answerKey": key,
                "explain": explain,
                "state": [
                    {"k": "lock", "v": _js_str(lock)},
                    {"k": "Held by", "v": "nobody" if holder is None else "P" + _js_str(holder)},
                    {"k": "Operation",
                     "v": "P" + _js_str(p) + " " + ("TSL lock" if op["kind"] == "tsl" else "release")},
                ],
            })
            trace.append("P" + _js_str(p) + " " + _js_str(op["kind"]).upper())
        push({
            "event": "concept",
            "p": None,
            "prompt": "P0 and P1 execute TSL lock at exactly the same instant. Can both acquire the lock?",
            "options": [
                {"key": "no", "label": "NO", "desc": "TSL is one indivisible instruction"},
                {"key": "yes", "label": "YES", "desc": "Both could read 0 before either writes 1"},
            ],
            "answerKey": "no",
            "explain": "TSL reads the old value and writes 1 in a single indivisible step, so only one process can"
                       " ever observe 0. The other must see 1 and spin. That atomicity is exactly what hardware"
                       " support buys you.",
            "state": [
                {"k": "lock", "v": _js_str(lock)},
                {"k": "Held by", "v": "nobody" if holder is None else "P" + _js_str(holder)},
                {"k": "Operation", "v": "P0 and P1 TSL simultaneously"},
            ],
        })

    # ---------- Mutex locks ----------
    if algorithm == "mutex":
        holder = None
        for op in pz.get("ops") or []:
            p = op["p"]
            if op["kind"] == "acquire":
                if holder is None:
                    key = "acquired"
                elif _strict_eq(holder, p):
                    key = "error"
                else:
                    key = "block"
                opts = [
                    {"key": "acquired", "label": "ACQUIRES", "desc": "The mutex was free"},
                    {"key": "block", "label": "BLOCKS", "desc": "Someone else holds it, so this call waits"},
                    {"key": "error", "label": "ERROR", "desc": "This process already holds the mutex"},
                ]
                if key == "acquired":
                    explain = ("The mutex was free, so P" + _js_str(p) + " acquires it. Any other acquire() now"
                               " blocks.")
                    holder = p
                elif key == "block":
                    explain = ("P" + _js_str(holder) + " already holds the mutex, so P" + _js_str(p)
                               + " blocks until it is released.")
                else:
                    explain = ("P" + _js_str(p) + " already holds the mutex. A plain non-recursive mutex cannot be"
                               " acquired twice — that is a programming error, not a wait.")
            else:
                key = "freed" if _strict_eq(holder, p) else "error"
                opts = [
                    {"key": "freed", "label": "FREES", "desc": "The holder releases the mutex"},
                    {"key": "error", "label": "ERROR", "desc": "Release without holding it"},
                ]
                if key == "freed":
                    explain = ("P" + _js_str(p) + " holds the mutex, so release() frees it and a blocked process may"
                               " now acquire it.")
                    holder = None
                else:
                    where = "(it is free)" if holder is None else ("(P" + _js_str(holder) + " holds it)")
                    explain = ("P" + _js_str(p) + " does not hold the mutex " + where + ", so this release is"
                               " illegal.")
            push({
                "event": op["kind"],
                "p": p,
                "prompt": "P" + _js_str(p) + " calls " + _js_str(op["kind"]) + "() on the mutex. What happens?",
                "options": opts,
                "answerKey": key,
                "explain": explain,
                "state": [
                    {"k": "Mutex", "v": "free" if holder is None else "held by P" + _js_str(holder)},
                    {"k": "Operation", "v": "P" + _js_str(p) + " " + _js_str(op["kind"]) + "()"},
                ],
            })
            trace.append("P" + _js_str(p) + " " + _js_str(op["kind"]) + "()")

    # ---------- Semaphores ----------
    if algorithm == "semaphore":
        s = _normalize_int(_js_num_or(pz.get("initial"), 0))
        blocked = 0
        for op in pz.get("ops") or []:
            p = op["p"]
            before = s
            if op["kind"] == "P":
                if before > 0:
                    after = before - 1
                    explain = ("S is " + _js_str(before) + " (greater than 0), so P" + _js_str(p) + " decrements it to"
                               " " + _js_str(after) + " and continues immediately.")
                else:
                    after = before
                    blocked += 1
                    explain = ("S is 0, so P" + _js_str(p) + " cannot continue — it blocks and joins the queue."
                               " S stays 0.")
            else:
                if blocked > 0:
                    blocked -= 1
                    after = before
                    explain = ("S is " + _js_str(before) + ". The signal wakes one blocked process, which immediately"
                               " consumes that unit, so S stays " + _js_str(before) + ".")
                else:
                    after = before + 1
                    explain = ("No process is waiting, so V increments S from " + _js_str(before) + " to "
                               + _js_str(after) + ".")
            s = after
            # Wrong options: up to two other plausible values, de-duplicated in order.
            wrong = []
            for candidate in (before, after - 1, after + 1):
                if candidate >= 0 and candidate != after and candidate not in wrong:
                    wrong.append(candidate)
            wrong = wrong[:2]
            options = [
                {"key": "s" + _js_str(v), "label": "S = " + _js_str(v), "desc": ""}
                for v in sorted([after, *wrong])
            ]
            push({
                "event": op["kind"],
                "p": p,
                "prompt": "P" + _js_str(p) + " calls "
                          + ("P(S)  (wait)" if op["kind"] == "P" else "V(S)  (signal)")
                          + " while S = " + _js_str(before) + ". What is S afterwards?",
                "options": options,
                "answerKey": "s" + _js_str(after),
                "explain": explain,
                "state": [
                    {"k": "Semaphore S", "v": _js_str(before)},
                    {"k": "Blocked", "v": _js_str(blocked)},
                    {"k": "Operation", "v": "P" + _js_str(p) + " " + _js_str(op["kind"]) + "(S)"},
                ],
            })
            trace.append("P" + _js_str(p) + " " + _js_str(op["kind"]) + "(S)")

    return {"steps": steps}


# ==================== GRADING ====================


def _time_bonus(elapsed: Any, cap: int) -> int:
    return max(0, cap - math.floor(elapsed / 2))


def _grade_scheduler(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    algorithm = session.get("algorithm") or "fcfs"
    expected = expected_order(session.get("processes") or [], algorithm)
    total = len(expected)
    correct = 0
    streak = 0
    best_streak = 0
    for index, proc_id in enumerate(actions):
        if index < total and _strict_eq(proc_id, expected[index]["id"]):
            correct += 1
            streak += 1
            best_streak = max(best_streak, streak)
        else:
            streak = 0
    perfect = correct == total
    base_score = max(0, correct * 100 + (500 if perfect else 0) + (best_streak * 25 if best_streak >= 3 else 0)
                     + _time_bonus(elapsed, 250) - (len(actions) - correct) * 50)
    return correct, total, base_score, {"expected": expected, "bestStreak": best_streak}


def _grade_memory(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    expected = page_replacement(session.get("refString") or [], session.get("frames"),
                                session.get("algorithm") or "fifo")
    steps = expected["steps"]
    total = len(steps)
    correct = 0
    for index, action in enumerate(actions):
        if index >= total:
            continue
        step = steps[index]
        act = action if isinstance(action, dict) else {}
        if _strict_eq(step["hit"], act.get("hit")) and (
            step["hit"] or step["victim"] is None or _strict_eq(step["victim"], act.get("victim"))
        ):
            correct += 1
    perfect = correct == total
    base_score = max(0, correct * 50 + (300 if perfect else 0) + _time_bonus(elapsed, 200)
                     - (total - correct) * 30)
    return correct, total, base_score, {"totalFaults": expected["totalFaults"], "expected": expected}


def _grade_disk(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    optimal_order = disk_schedule(session.get("requests") or [], session.get("head"),
                                  session.get("algorithm"))["order"]
    total = len(optimal_order)
    correct = 0
    for index, track in enumerate(actions):
        if index < total and _js_number(track) == _js_number(optimal_order[index]):
            correct += 1
    perfect = correct == total
    seek = total_seek(session.get("head"), optimal_order)
    base_score = max(0, correct * 60 + (350 if perfect else 0) + _time_bonus(elapsed, 250))
    return correct, total, base_score, {"seekTotal": seek, "expectedOrder": optimal_order}


def _grade_deadlock(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    allocation = session.get("allocation") or []
    max_matrix = session.get("max") or []
    available = session.get("available") or []
    work_alloc = [list(row) for row in allocation]
    work_avail = list(available)
    total = len(actions)
    correct = 0
    for act in actions:
        act = act if isinstance(act, dict) else {}
        chk = bankers_request(work_alloc, max_matrix, work_avail, act.get("pid"), act.get("req"))
        if bool(chk["grant"]) == bool(act.get("grant")):
            correct += 1
        if chk["grant"] and act.get("grant"):
            req = act.get("req")
            for j in range(len(work_avail)):
                work_alloc[act.get("pid")][j] += req[j]
                work_avail[j] -= req[j]
    perfect = correct == total
    base_score = max(0, correct * 90 + (450 if perfect else 0) + _time_bonus(elapsed, 220)
                     - (total - correct) * 45)
    # server.js computes `expected` from the post-loop work state (replayed as-is).
    expected = [
        bankers_request(work_alloc, max_matrix, work_avail,
                        (a if isinstance(a, dict) else {}).get("pid"),
                        (a if isinstance(a, dict) else {}).get("req"))["grant"]
        for a in actions
    ]
    return correct, total, base_score, {"expected": expected}


def _grade_vm(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    steps = demand_paging_sim(16, session.get("frames"), session.get("refs") or [], {
        "access": session.get("access"),
        "shared": session.get("shared"),
        "maxPage": session.get("maxPage"),
    })["steps"]
    total = len(steps)
    correct = 0
    for index, action in enumerate(actions):
        if index >= total:
            continue
        step = steps[index]
        act = action if isinstance(action, dict) else {}
        if _strict_eq(act.get("hit"), step["hit"]) and (act.get("fault") or None) == (step["fault"] or None):
            correct += 1
    perfect = correct == total
    faults = sum(1 for s in steps if not s["hit"])
    base_score = max(0, correct * 55 + (400 if perfect else 0) + _time_bonus(elapsed, 200)
                     - (total - correct) * 25)
    return correct, total, base_score, {"faults": faults, "expected": steps}


def _grade_fs(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    original_disk = session.get("disk") or []
    files = session.get("files") or []
    strategy = session.get("algorithm")
    disk = [bool(v) for v in original_disk]
    total = len(files)
    correct = 0
    for index, blocks in enumerate(actions):
        if index >= total:
            continue
        file = files[index]
        if not file:
            continue
        if fs_placement_ok(disk, blocks, file, strategy):
            correct += 1
        # The selection consumes its blocks whether or not it was legal.
        if isinstance(blocks, list):
            for b in blocks:
                n = _js_number(b)
                if _is_integer(n) and 0 <= n < len(disk):
                    disk[int(n)] = False
    perfect = correct == total
    base_score = max(0, correct * 80 + (420 if perfect else 0) + _time_bonus(elapsed, 220)
                     - (total - correct) * 35)
    expected_blocks = [s["blocks"] for s in file_alloc_sim(original_disk, files, strategy)["steps"]]
    return correct, total, base_score, {"expectedBlocks": expected_blocks}


def _grade_keyed(steps: list[dict], actions: list, elapsed: Any, *, rate: int, perfect_bonus: int,
                 penalty: int, time_cap: int) -> tuple[int, int, int, dict]:
    """Shared scoring for sync / lockdown (actions are answer keys)."""
    total = len(steps)
    correct = 0
    for index, key in enumerate(actions):
        if index < total and _strict_eq(key, steps[index]["answerKey"]):
            correct += 1
    perfect = correct == total
    base_score = max(0, correct * rate + (perfect_bonus if perfect else 0) + _time_bonus(elapsed, time_cap)
                     - (total - correct) * penalty)
    return correct, total, base_score, {"expected": [s["answerKey"] for s in steps]}


def _grade_sync(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    steps = sync_sim(session.get("algorithm"), session.get("puzzle") or {})["steps"]
    return _grade_keyed(steps, actions, elapsed, rate=70, perfect_bonus=400, penalty=35, time_cap=200)


def _grade_lockdown(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    puzzle = session.get("puzzle") or {}
    steps = lockdown_sim(puzzle.get("kind") if isinstance(puzzle, dict) else None, puzzle)["steps"]
    return _grade_keyed(steps, actions, elapsed, rate=70, perfect_bonus=400, penalty=35, time_cap=200)


def _grade_alloc(session: dict, actions: list, elapsed: Any) -> tuple[int, int, int, dict]:
    steps = allocate_holes(session.get("holes") or [], session.get("reqSizes") or [],
                           session.get("algorithm"))["steps"]
    total = len(steps)
    correct = 0
    for index, hole_id in enumerate(actions):
        if index < total and _js_number(hole_id) == steps[index]["holeId"]:
            correct += 1
    perfect = correct == total
    base_score = max(0, correct * 70 + (400 if perfect else 0) + _time_bonus(elapsed, 200)
                     - (total - correct) * 40)
    return correct, total, base_score, {"expectedHoles": [s["holeId"] for s in steps]}


_GRADERS = {
    "memory": _grade_memory,
    "disk": _grade_disk,
    "deadlock": _grade_deadlock,
    "vm": _grade_vm,
    "fs": _grade_fs,
    "sync": _grade_sync,
    "lockdown": _grade_lockdown,
    "alloc": _grade_alloc,
}


def grade_submission(session: dict, actions: list, elapsed: float, hints: int, now_ms: int | None = None) -> dict:
    """The exact JSON body ``POST /api/submit`` returns in server.js."""
    actions = list(actions)
    elapsed_num = _finite(elapsed, 0)
    mode = session.get("mode")
    grader = _GRADERS.get(mode, _grade_scheduler)
    correct, total, base_score, extra = grader(session, actions, elapsed_num)

    # Hints cost points per use; deducted server-side so they count in the final score.
    hints_used = max(0, min(_js_num_or(hints, 0), _MAX_HINTS))
    hint_penalty = hints_used * (HINT_COST.get(mode) or _DEFAULT_HINT_COST)
    score = max(0, base_score - hint_penalty)
    extra = {**extra, "hintsUsed": hints_used, "hintPenalty": hint_penalty}

    player = session.get("player") if isinstance(session.get("player"), dict) else {}
    name = _js_str(player.get("name") or "Anonymous")[:30]
    usn = _js_str(player.get("usn") or "")[:30]
    at = int(time.time() * _SECOND) if now_ms is None else int(now_ms)
    result = {
        "name": name,
        "usn": usn,
        "score": score,
        "correct": correct,
        "total": total,
        "elapsed": _js_num_or(elapsed, 0),
        "at": at,
        "algorithm": session.get("algorithm"),
        "level": session.get("level"),
        "mode": mode,
    }
    result.update(extra)
    return result


__all__ = [
    "HINT_COST",
    "MODES",
    "allocate_holes",
    "bankers_request",
    "bankers_safe",
    "create_session_payload",
    "demand_paging_sim",
    "disk_fcfs",
    "disk_scan",
    "disk_schedule",
    "disk_sstf",
    "expected_order",
    "expected_order_fcfs",
    "expected_order_priority",
    "expected_order_rr",
    "expected_order_sjf",
    "file_alloc_sim",
    "fs_placement_ok",
    "generate_alloc_puzzle",
    "generate_deadlock_puzzle",
    "generate_disk_requests",
    "generate_fs_puzzle",
    "generate_lockdown_puzzle",
    "generate_reference_string",
    "generate_sync_puzzle",
    "generate_vm_puzzle",
    "grade_submission",
    "lockdown_sim",
    "page_replacement",
    "page_replacement_clock",
    "page_replacement_fifo",
    "page_replacement_lru",
    "page_replacement_optimal",
    "session_response_fields",
    "sync_sim",
    "total_seek",
    "workload",
]
