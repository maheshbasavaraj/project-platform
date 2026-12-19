"""Kernel Arcade pure core: parity with the Node reference (server.js + algos.js).

Every golden value in this file was captured from the Node reference
(``F:/AI Projects/_refs/Kernel-Arcade-ref``) with fixed inputs, so the port is
pinned to Node's exact output — step traces, victim choices, hole picks, option
orders and the ``/api/submit`` score arithmetic.

The first group of tests is a direct port of the reference ``test.js``; the
``verify.js`` session-shape checks are ported as payload-key assertions.
"""

from __future__ import annotations

import random

import pytest

from platform_app import kernel_arcade_core as ka

REFS_LONG = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]
REFS_SHORT = [7, 0, 1, 2, 0, 3]
PROCS_A = [
    {"id": "P1", "arrival": 0, "burst": 2},
    {"id": "P2", "arrival": 4, "burst": 1},
    {"id": "P3", "arrival": 1, "burst": 5},
]
PROCS_B = [
    {"id": "P1", "arrival": 0, "burst": 3, "priority": 3},
    {"id": "P2", "arrival": 0, "burst": 2, "priority": 1},
    {"id": "P3", "arrival": 2, "burst": 1, "priority": 4},
    {"id": "P4", "arrival": 2, "burst": 4, "priority": 1},
    {"id": "P5", "arrival": 5, "burst": 4, "priority": 2},
]

# ---- Node golden: page replacement on REFS_LONG with 3 frames -------------------------------
PAGE_GOLDEN = {
    "fifo": {
        "totalFaults": 15,
        "algorithm": "FIFO",
        "victims": [None, None, None, 7, None, 0, 1, 2, 3, 0, 4, None, None, 2, 3, None, None, 0, 1, 2],
        "hits": [False, False, False, False, True, False, False, False, False, False, False,
                 True, True, False, False, True, True, False, False, False],
        "lastMemory": [7, 0, 1],
    },
    "lru": {
        "totalFaults": 12,
        "algorithm": "LRU",
        "victims": [None, None, None, 7, None, 1, None, 2, 3, 0, 4, None, None, 0, None, 3, None, 2, None, None],
        "hits": [False, False, False, False, True, False, True, False, False, False, False,
                 True, True, False, True, False, True, False, True, True],
        "lastMemory": [1, 0, 7],
    },
    "optimal": {
        "totalFaults": 9,
        "algorithm": "OPTIMAL",
        "victims": [None, None, None, 7, None, 1, None, 0, None, None, 4, None, None, 3, None, None,
                    None, 2, None, None],
        "hits": [False, False, False, False, True, False, True, False, True, True, False,
                 True, True, False, True, True, True, False, True, True],
        "lastMemory": [7, 0, 1],
    },
    "clock": {
        "totalFaults": 14,
        "algorithm": "CLOCK",
        "victims": [None, None, None, 7, None, 1, None, 2, 0, None, 3, 4, None, 2, 0, 3, None, 1, None, 2],
        "hits": [False, False, False, False, True, False, True, False, False, True, False,
                 False, True, False, False, False, True, False, True, False],
        "lastMemory": [0, 7, 1],
    },
}

# ---- Node golden: full FIFO / CLOCK traces on REFS_SHORT with 3 frames ----------------------
PAGE_SHORT_FIFO_STEPS = [
    {"page": 7, "memory": [7], "hit": False, "victim": None, "faultCount": 1},
    {"page": 0, "memory": [7, 0], "hit": False, "victim": None, "faultCount": 2},
    {"page": 1, "memory": [7, 0, 1], "hit": False, "victim": None, "faultCount": 3},
    {"page": 2, "memory": [2, 0, 1], "hit": False, "victim": 7, "faultCount": 4},
    {"page": 0, "memory": [2, 0, 1], "hit": True, "victim": None, "faultCount": 4},
    {"page": 3, "memory": [2, 3, 1], "hit": False, "victim": 0, "faultCount": 5},
]
PAGE_SHORT_CLOCK_STEPS = [
    {"page": 7, "memory": [7], "refBits": [1], "clockHand": 0, "hit": False, "victim": None, "faultCount": 1},
    {"page": 0, "memory": [7, 0], "refBits": [1, 1], "clockHand": 0, "hit": False, "victim": None, "faultCount": 2},
    {"page": 1, "memory": [7, 0, 1], "refBits": [1, 1, 1], "clockHand": 0, "hit": False, "victim": None,
     "faultCount": 3},
    {"page": 2, "memory": [2, 0, 1], "refBits": [1, 0, 0], "clockHand": 1, "hit": False, "victim": 7,
     "faultCount": 4},
    {"page": 0, "memory": [2, 0, 1], "refBits": [1, 1, 0], "clockHand": 1, "hit": True, "victim": None,
     "faultCount": 4},
    {"page": 3, "memory": [2, 0, 3], "refBits": [1, 0, 1], "clockHand": 0, "hit": False, "victim": 1,
     "faultCount": 5},
]

# ---- Node golden: disk / allocation / bankers / vm / fs ------------------------------------
DISK_REQS = [98, 183, 37, 122, 14, 124, 65, 67]
DISK_GOLDEN = {
    "fcfs": {"order": [98, 183, 37, 122, 14, 124, 65, 67], "seek": 640},
    "sstf": {"order": [65, 67, 37, 14, 98, 122, 124, 183], "seek": 236},
    "scan": {"order": [65, 67, 98, 122, 124, 183, 37, 14], "seek": 299},
}
ALLOC_HOLES = [
    {"id": 0, "size": 100}, {"id": 1, "size": 500}, {"id": 2, "size": 200},
    {"id": 3, "size": 300}, {"id": 4, "size": 600},
]
ALLOC_GOLDEN = {"first": [1, 4, 1, None], "best": [3, 1, 2, 4], "worst": [4, 1, 4, None]}
BANKERS_ALLOC = [[0, 1, 0], [2, 0, 1], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
BANKERS_MAX = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]
BANKERS_AVAIL = [3, 3, 2]
VM_REFS = [0, 1, 2, 0, 9, 1, 2, 3, 1, 0, 10, 1, 2, 3, 4, 5]
VM_ACCESS = ["R", "W", "R", "W", "R", "R", "W", "R", "W", "R", "W", "R", "W", "R", "W", "R"]
VM_GOLDEN = [
    [0, "R", False, "PURE"], [1, "W", False, "PURE"], [2, "R", False, "PURE"], [0, "W", True, None],
    [9, "R", False, "PROT"], [1, "R", True, None], [2, "W", False, "COW"], [3, "R", False, "PURE"],
    [1, "W", False, "COW"], [0, "R", False, "PURE"], [10, "W", False, "PROT"], [1, "R", False, "PURE"],
    [2, "W", False, "PURE"], [3, "R", False, "PURE"], [4, "W", False, "PURE"], [5, "R", False, "PURE"],
]
FS_DISK = [True, False, True, True, True, False, True, True, True, True, True, True]
FS_FILES = [{"id": 1, "size": 2}, {"id": 2, "size": 3}, {"id": 3, "size": 1}]
FS_GOLDEN = {
    "contiguous": [[2, 3], [6, 7, 8], [0]],
    "linked": [[0, 2], [3, 4, 6], [7]],
    "indexed": [[0, 2, 3], [4, 6, 7, 8], [9, 10]],
}

# ---- Node golden: synchronization + lockdown puzzle keys -----------------------------------
SYNC_PUZZLES = {
    "critical": {"events": [
        {"p": 0, "op": "work"}, {"p": 0, "op": "enter"}, {"p": 1, "op": "enter"}, {"p": 0, "op": "exit"},
        {"p": 1, "op": "exit"}, {"p": 1, "op": "exit"}, {"p": 0, "op": "work"}, {"p": 1, "op": "enter"}]},
    "peterson": {"schedule": [
        {"p": 0, "ins": "flagT"}, {"p": 0, "ins": "turn"}, {"p": 0, "ins": "check"}, {"p": 1, "ins": "flagT"},
        {"p": 1, "ins": "turn"}, {"p": 1, "ins": "check"}, {"p": 0, "ins": "cs"}, {"p": 1, "ins": "check"},
        {"p": 0, "ins": "flagF"}, {"p": 1, "ins": "check"}, {"p": 1, "ins": "cs"}, {"p": 1, "ins": "flagF"}]},
    "hardware": {"ops": [
        {"p": 0, "kind": "tsl"}, {"p": 1, "kind": "tsl"}, {"p": 1, "kind": "tsl"}, {"p": 0, "kind": "release"},
        {"p": 1, "kind": "tsl"}, {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"}, {"p": 0, "kind": "tsl"}]},
    "mutex": {"ops": [
        {"p": 0, "kind": "acquire"}, {"p": 1, "kind": "acquire"}, {"p": 0, "kind": "acquire"},
        {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"}, {"p": 1, "kind": "acquire"},
        {"p": 0, "kind": "release"}, {"p": 1, "kind": "release"}]},
    "semaphore": {"initial": 1, "ops": [
        {"p": 0, "kind": "P"}, {"p": 1, "kind": "P"}, {"p": 0, "kind": "P"}, {"p": 0, "kind": "V"},
        {"p": 1, "kind": "V"}, {"p": 0, "kind": "P"}, {"p": 1, "kind": "V"}, {"p": 0, "kind": "V"}]},
}
SYNC_KEYS = {
    "critical": ["ok", "ok", "violation", "ok", "ok", "violation", "ok", "ok"],
    "peterson": ["enter", "wait", "wait", "enter"],
    "hardware": ["acquired", "busy", "busy", "freed", "acquired", "error", "freed", "acquired", "no"],
    "mutex": ["acquired", "block", "error", "freed", "error", "acquired", "error", "freed"],
    "semaphore": ["s0", "s0", "s0", "s0", "s0", "s0", "s0", "s1"],
}
LOCK_MUTEX_PUZZLE = {
    "kind": "mutex", "units": 1, "threads": ["T1", "T2"],
    "script": [{"t": "T1", "op": "enter"}, {"t": "T1", "op": "enter"}, {"t": "T2", "op": "leave"},
               {"t": "T2", "op": "enter"}, {"t": "T1", "op": "leave"}],
}
LOCK_COUNTING_PUZZLE = {
    "kind": "counting", "units": 2, "threads": ["T1", "T2", "T3", "T4"],
    "script": [{"t": "T1", "op": "enter"}, {"t": "T2", "op": "enter"}, {"t": "T3", "op": "enter"},
               {"t": "T1", "op": "leave"}, {"t": "T4", "op": "enter"}],
}
# Node's deterministic option shuffle (LCG, including the double rounding past 2**53).
LOCK_MUTEX_OPTION_ORDER = [
    ["block", "reject", "release", "acquire"],
    ["block", "release", "reject", "acquire"],
    ["block", "release", "reject", "acquire"],
    ["block", "reject", "release", "acquire"],
    ["block", "release", "reject", "acquire"],
]


# ==================== REFERENCE test.js PORTS ====================


def test_fcfs_selects_ready_processes_by_arrival_time_and_waits_for_future_arrivals():
    order = ka.expected_order(PROCS_A)
    assert [p["id"] for p in order] == ["P1", "P3", "P2"]


def test_lockdown_mutex_owner_only_release_and_no_recursive_lock():
    steps = ka.lockdown_sim("mutex", LOCK_MUTEX_PUZZLE)["steps"]
    assert [s["answerKey"] for s in steps] == ["acquire", "reject", "reject", "block", "release"]


def test_lockdown_counting_semaphore_n_permits_extra_waiter_blocks_release_wakes_it():
    steps = ka.lockdown_sim("counting", LOCK_COUNTING_PUZZLE)["steps"]
    assert [s["answerKey"] for s in steps] == ["acquire", "acquire", "block", "release", "block"]
    assert [h["t"] for h in steps[3]["view"]["holders"]] == ["T1", "T2"], "two permits, so T3 must wait"
    assert [h["t"] for h in steps[4]["view"]["holders"]] == ["T2", "T3"], (
        "release hands the permit straight to the queued waiter")
    assert steps[4]["view"]["queue"] == [], "queue drains after the handoff"


def test_lockdown_generator_always_produces_a_gradable_script_with_a_real_spread_of_calls():
    for kind in ("mutex", "binary", "counting"):
        for _ in range(25):
            puzzle = ka.generate_lockdown_puzzle(kind)
            steps = ka.lockdown_sim(puzzle["kind"], puzzle)["steps"]
            assert len(steps) >= 4, f"{kind}: expected steps"
            for st in steps:
                assert any(o["key"] == st["answerKey"] for o in st["options"]), (
                    f"{kind}: answerKey must be selectable")
            kinds = {s["answerKey"] for s in steps}
            assert len(kinds) >= 2, f"{kind}: puzzle should not be a single call repeated"


def test_lockdown_generator_echoes_and_falls_back_for_unknown_kind():
    assert ka.generate_lockdown_puzzle("counting")["kind"] == "counting"
    assert ka.generate_lockdown_puzzle("nope")["kind"] == "mutex"
    assert set(ka.generate_lockdown_puzzle("counting")) == {"kind", "units", "threads", "script"}
    assert 2 <= ka.generate_lockdown_puzzle("counting")["units"] <= 3


# ==================== SCHEDULER ====================


def test_expected_order_matches_node_golden():
    assert [p["id"] for p in ka.expected_order(PROCS_B, "fcfs")] == ["P1", "P2", "P3", "P4", "P5"]
    assert [p["id"] for p in ka.expected_order(PROCS_B, "sjf")] == ["P2", "P3", "P1", "P4", "P5"]
    assert [p["id"] for p in ka.expected_order(PROCS_B, "priority")] == ["P2", "P4", "P5", "P1", "P3"]


def test_expected_order_rr_matches_node_golden_including_preempted_flags():
    assert ka.expected_order(PROCS_B, "rr") == [
        {"id": "P1", "burst": 3, "arrival": 0, "preempted": False},
        {"id": "P2", "burst": 2, "arrival": 0, "preempted": False},
        {"id": "P3", "burst": 1, "arrival": 2, "preempted": False},
        {"id": "P4", "burst": 3, "arrival": 2, "preempted": True},
        {"id": "P5", "burst": 3, "arrival": 5, "preempted": True},
        {"id": "P4", "burst": 1, "arrival": 2, "preempted": False},
        {"id": "P5", "burst": 1, "arrival": 5, "preempted": False},
    ]


def test_expected_order_rr_default_quantum_is_three():
    procs = [{"id": "P1", "arrival": 0, "burst": 7}, {"id": "P2", "arrival": 1, "burst": 2},
             {"id": "P3", "arrival": 2, "burst": 5}]
    assert ka.expected_order_rr(procs) == [
        {"id": "P1", "burst": 3, "arrival": 0, "preempted": True},
        {"id": "P2", "burst": 2, "arrival": 1, "preempted": False},
        {"id": "P3", "burst": 3, "arrival": 2, "preempted": True},
        {"id": "P1", "burst": 3, "arrival": 0, "preempted": True},
        {"id": "P3", "burst": 2, "arrival": 2, "preempted": False},
        {"id": "P1", "burst": 1, "arrival": 0, "preempted": False},
    ]


def test_expected_order_unknown_algorithm_defaults_to_fcfs():
    assert ka.expected_order(PROCS_B, "nope") == ka.expected_order_fcfs(PROCS_B)
    assert ka.expected_order(PROCS_B) == ka.expected_order_fcfs(PROCS_B)


def test_expected_order_priority_entry_carries_priority_field():
    assert ka.expected_order_priority(PROCS_B)[0] == {"id": "P2", "burst": 2, "arrival": 0, "priority": 1}
    assert "priority" not in ka.expected_order_fcfs(PROCS_B)[0]


def test_workload_shape_ranges_and_sjf_short_long_jobs():
    random.seed(11)
    for _ in range(20):
        procs = ka.workload("fcfs")
        assert sorted(p["id"] for p in procs) == ["P1", "P2", "P3", "P4", "P5", "P6"]
        p1 = next(p for p in procs if p["id"] == "P1")
        assert p1["arrival"] == 0
        for p in procs:
            assert 0 <= p["arrival"] <= 7
            assert 2 <= p["burst"] <= 8
            assert 1 <= p["priority"] <= 5
    random.seed(12)
    for _ in range(10):
        procs = ka.workload("sjf")
        for i, p in enumerate(procs):
            if i % 3 == 0:
                assert 1 <= p["burst"] <= 3
            elif i % 3 == 1:
                assert 8 <= p["burst"] <= 12
    assert ka.workload("fcfs", 3) and len(ka.workload("fcfs", 3)) == 3


# ==================== MEMORY ====================


@pytest.mark.parametrize("algo", ["fifo", "lru", "optimal", "clock"])
def test_page_replacement_matches_node_golden(algo):
    result = ka.page_replacement(REFS_LONG, 3, algo)
    golden = PAGE_GOLDEN[algo]
    steps = result["steps"]
    assert result["totalFaults"] == golden["totalFaults"]
    assert result["algorithm"] == golden["algorithm"]
    assert [s["victim"] for s in steps] == golden["victims"]
    assert [s["hit"] for s in steps] == golden["hits"]
    assert [s["faultCount"] for s in steps] == [
        sum(1 for h in golden["hits"][: i + 1] if not h) for i in range(len(golden["hits"]))]
    assert steps[-1]["memory"] == golden["lastMemory"]


def test_page_replacement_fifo_short_trace_matches_node_exactly():
    assert ka.page_replacement_fifo(REFS_SHORT, 3) == {
        "steps": PAGE_SHORT_FIFO_STEPS, "totalFaults": 5, "algorithm": "FIFO"}


def test_page_replacement_clock_short_trace_matches_node_exactly():
    assert ka.page_replacement_clock(REFS_SHORT, 3) == {
        "steps": PAGE_SHORT_CLOCK_STEPS, "totalFaults": 5, "algorithm": "CLOCK"}


def test_page_replacement_default_algorithm_is_fifo():
    assert ka.page_replacement(REFS_SHORT, 3) == ka.page_replacement_fifo(REFS_SHORT, 3)


def test_page_replacement_empty_reference_string():
    assert ka.page_replacement([], 3) == {"steps": [], "totalFaults": 0, "algorithm": "FIFO"}


def test_generate_reference_string_shape_and_bounds():
    random.seed(3)
    for _ in range(10):
        refs = ka.generate_reference_string(20, 7)
        assert len(refs) == 20
        assert all(1 <= p <= 7 for p in refs)
    assert len(ka.generate_reference_string()) == 20


# ==================== DISK ====================


@pytest.mark.parametrize("algo", ["fcfs", "sstf", "scan"])
def test_disk_schedule_matches_node_golden(algo):
    result = ka.disk_schedule(DISK_REQS, 53, algo)
    assert result == {"order": DISK_GOLDEN[algo]["order"]}
    assert ka.total_seek(53, result["order"]) == DISK_GOLDEN[algo]["seek"]


def test_disk_scan_omits_boundary_travel_like_server_js():
    # server.js grades SCAN without inserting the 199 / 0 boundary markers.
    assert 199 not in ka.disk_scan(DISK_REQS, 53, direction="up")["order"]
    assert ka.disk_scan([5, 199, 0, 100], 100, direction="up")["order"] == [100, 199, 5, 0]
    assert ka.disk_scan([5, 199, 0, 100], 100, direction="down")["order"] == [5, 0, 100, 199]


def test_disk_schedule_unknown_algorithm_defaults_to_fcfs():
    assert ka.disk_schedule(DISK_REQS, 53, "nope") == {"order": DISK_REQS}


def test_generate_disk_requests_unique_in_range():
    random.seed(5)
    for _ in range(10):
        reqs = ka.generate_disk_requests(8)
        assert len(reqs) == 8 and len(set(reqs)) == 8
        assert all(5 <= r <= 193 for r in reqs)


# ==================== ALLOCATION ====================


@pytest.mark.parametrize("strategy", ["first", "best", "worst"])
def test_allocate_holes_matches_node_golden(strategy):
    result = ka.allocate_holes(ALLOC_HOLES, [212, 417, 112, 426], strategy)
    assert [s["holeId"] for s in result["steps"]] == ALLOC_GOLDEN[strategy]
    assert [s["req"] for s in result["steps"]] == [212, 417, 112, 426]


def test_allocate_holes_does_not_mutate_input_and_reports_final_holes():
    holes = [{"id": 0, "size": 50}, {"id": 1, "size": 150}]
    result = ka.allocate_holes(holes, [50, 100], "first")
    assert holes == [{"id": 0, "size": 50}, {"id": 1, "size": 150}]
    assert result["steps"] == [{"req": 50, "holeId": 0}, {"req": 100, "holeId": 1}]
    # an exactly consumed hole is removed from the pool, the other keeps its leftover
    assert result["finalHoles"] == [{"id": 1, "size": 50}]
    leftover = ka.allocate_holes([{"id": 0, "size": 120}], [50], "first")
    assert leftover["finalHoles"] == [{"id": 0, "size": 70}]
    assert ka.allocate_holes([], [10], "best")["steps"] == [{"req": 10, "holeId": None}]


def test_allocate_holes_without_a_fit_yields_null():
    result = ka.allocate_holes(ALLOC_HOLES, [700], "first")
    assert result["steps"] == [{"req": 700, "holeId": None}]


def test_generate_alloc_puzzle_shape():
    random.seed(8)
    for _ in range(10):
        puzzle = ka.generate_alloc_puzzle()
        assert sorted(h["id"] for h in puzzle["holes"]) == [0, 1, 2, 3, 4]
        assert all(20 <= h["size"] <= 199 for h in puzzle["holes"])
        assert len(puzzle["reqSizes"]) == 5
        assert all(10 <= r <= 99 for r in puzzle["reqSizes"])


# ==================== DEADLOCK ====================


def test_bankers_safe_matches_node_golden():
    assert ka.bankers_safe(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL) == {"safe": True, "seq": [1, 3, 4, 0, 2]}
    assert ka.bankers_safe([[0, 0, 1], [1, 0, 0]], [[1, 0, 1], [1, 1, 0]], [0, 1, 0]) == {"safe": True, "seq": [1, 0]}
    assert ka.bankers_safe([[0, 0, 1], [1, 0, 0]], [[1, 0, 1], [1, 1, 0]], [0, 0, 0]) == {"safe": False, "seq": []}
    assert ka.bankers_safe([], [], [1, 1]) == {"safe": True, "seq": []}


def test_bankers_request_matches_node_golden():
    assert ka.bankers_request(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL, 1, [1, 0, 0]) == {
        "grant": True, "reason": "safe", "seq": [1, 3, 4, 0, 2]}
    assert ka.bankers_request(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL, 2, [0, 0, 0]) == {
        "grant": True, "reason": "safe", "seq": [1, 3, 4, 0, 2]}
    assert ka.bankers_request(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL, 1, [0, 0, 2]) == {
        "grant": False, "reason": "exceeds-need", "seq": []}
    assert ka.bankers_request(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL, 0, [7, 4, 3]) == {
        "grant": False, "reason": "not-available", "seq": []}
    assert ka.bankers_request(BANKERS_ALLOC, BANKERS_MAX, BANKERS_AVAIL, 0, [0, 3, 0]) == {
        "grant": False, "reason": "unsafe", "seq": []}
    # the granted request completes the need, so the process can finish at once
    assert ka.bankers_request([[0, 0, 1], [1, 0, 0]], [[1, 0, 1], [1, 1, 0]], [0, 1, 0], 1, [0, 1, 0]) == {
        "grant": True, "reason": "safe", "seq": [1, 0]}


def test_generate_deadlock_puzzle_shape_and_invariants():
    random.seed(21)
    for _ in range(10):
        puzzle = ka.generate_deadlock_puzzle()
        alloc, max_m, avail = puzzle["allocation"], puzzle["max"], puzzle["available"]
        assert len(max_m) == 4 and all(len(row) == 3 for row in max_m)
        assert len(alloc) == 4 and all(len(row) == 3 for row in alloc)
        assert all(1 <= v <= 5 for row in max_m for v in row)
        assert all(0 <= alloc[i][j] <= max_m[i][j] for i in range(4) for j in range(3))
        assert len(avail) == 3 and all(v >= 0 for v in avail)


# ==================== VIRTUAL MEMORY ====================


def test_demand_paging_sim_matches_node_golden():
    steps = ka.demand_paging_sim(16, 3, VM_REFS, {"access": VM_ACCESS, "shared": [1, 2], "maxPage": 8})["steps"]
    assert [[s["page"], s["access"], s["hit"], s["fault"]] for s in steps] == VM_GOLDEN


def test_demand_paging_cow_consumes_the_shared_page_once():
    steps = ka.demand_paging_sim(16, 3, [1, 1, 1], {"access": ["W", "W", "R"], "shared": [1], "maxPage": 8})["steps"]
    assert [s["fault"] for s in steps] == ["PURE", "COW", None]
    assert [s["hit"] for s in steps] == [False, False, True]


def test_demand_paging_protection_fault_does_not_touch_frames():
    steps = ka.demand_paging_sim(16, 3, [9, 0], {"access": ["R", "R"], "shared": [], "maxPage": 8})["steps"]
    assert steps[0]["fault"] == "PROT" and steps[0]["frames"] == []
    assert steps[1]["frames"] == [0]


def test_generate_vm_puzzle_shape_and_level_scaling():
    random.seed(4)
    for level, frames in ((1, 3), (2, 4), (3, 5), (9, 5)):
        puzzle = ka.generate_vm_puzzle(level)
        assert set(puzzle) == {"frames", "maxPage", "refs", "access", "shared"}
        assert puzzle["frames"] == frames
        assert puzzle["maxPage"] == 8
        assert len(puzzle["refs"]) == 16 and len(puzzle["access"]) == 16
        assert all(a in ("R", "W") for a in puzzle["access"])
        assert all(0 <= p <= 10 for p in puzzle["refs"])
        assert len(puzzle["shared"]) == len(set(puzzle["shared"])) <= 2
        assert all(0 <= p < 8 for p in puzzle["shared"])


# ==================== FILE SYSTEM ====================


@pytest.mark.parametrize("strategy", ["contiguous", "linked", "indexed"])
def test_file_alloc_sim_matches_node_golden(strategy):
    steps = ka.file_alloc_sim(FS_DISK, FS_FILES, strategy)["steps"]
    assert [s["blocks"] for s in steps] == FS_GOLDEN[strategy]
    assert [s["fileId"] for s in steps] == [1, 2, 3]
    assert [s["size"] for s in steps] == [2, 3, 1]


def test_file_alloc_sim_reports_null_when_the_disk_cannot_fit():
    files = [{"id": 1, "size": 3}, {"id": 2, "size": 1}]
    steps = ka.file_alloc_sim([True, True, False, False], files, "linked")["steps"]
    assert steps[0]["blocks"] is None
    assert steps[1]["blocks"] == [0]


def test_fs_placement_ok_rules_match_node():
    disk = FS_DISK  # blocks 1 and 5 are used
    ok = lambda blocks, size, strategy: ka.fs_placement_ok(disk, blocks, {"id": 1, "size": size}, strategy)  # noqa: E731
    assert ok([2, 3, 4], 3, "contiguous") is True
    assert ok([2, 4, 6], 3, "contiguous") is False   # gap
    assert ok([0, 1, 2], 3, "contiguous") is False   # block 1 is in use
    assert ok([2, 3], 3, "contiguous") is False      # wrong count
    assert ok(["2", "3", "4"], 3, "contiguous") is True   # Number() coercion
    assert ok([2, 2, 3], 3, "contiguous") is False   # duplicate block
    assert ok([2.5, 3, 4], 3, "contiguous") is False  # not an integer
    assert ok([True, 2, 3], 2, "linked") is False    # Number(true) === 1, which is in use
    assert ok(None, 3, "linked") is False
    assert ok([2, 3, 12], 3, "contiguous") is False  # out of range
    assert ok([-1, 2, 3], 3, "contiguous") is False
    assert ok([{}], 1, "linked") is False
    assert ok([2, 3, 4, 6], 4, "linked") is True
    assert ok([4, 2, 7, 6], 4, "linked") is True     # any order
    assert ok([2, 3, 4, 6], 3, "indexed") is True   # 1 index block + 3 data, index need not be adjacent
    assert ok([2, 3, 4, 5], 3, "indexed") is False  # block 5 is in use
    assert ok([2, 3, 4], 3, "indexed") is False
    assert ok([], 0, "linked") is True
    assert ok(["", "2"], 2, "linked") is True        # Number("") === 0
    assert ok(["abc", 2], 2, "linked") is False
    assert ka.fs_placement_ok(disk, [2, 3], None, "contiguous") is False


def test_generate_fs_puzzle_is_solvable_with_first_fit_for_every_strategy():
    random.seed(17)
    for strategy in ("contiguous", "linked", "indexed"):
        for _ in range(8):
            puzzle = ka.generate_fs_puzzle(strategy)
            assert puzzle["diskSize"] == 24
            assert len(puzzle["disk"]) == 24 and all(isinstance(b, bool) for b in puzzle["disk"])
            assert [f["id"] for f in puzzle["files"]] == [1, 2, 3, 4]
            assert all(2 <= f["size"] <= 4 for f in puzzle["files"])
            probe = list(puzzle["disk"])
            for file in puzzle["files"]:
                step = ka.file_alloc_sim(probe, [file], strategy)["steps"][0]
                assert step["blocks"], f"{strategy}: first-fit must place file {file}"
                assert ka.fs_placement_ok(probe, step["blocks"], file, strategy)
                for block in step["blocks"]:
                    probe[block] = False
    assert set(ka.generate_fs_puzzle()) == {"diskSize", "disk", "files"}


# ==================== SYNCHRONIZATION ====================


@pytest.mark.parametrize("algo", ["critical", "peterson", "hardware", "mutex", "semaphore"])
def test_sync_sim_matches_node_golden(algo):
    steps = ka.sync_sim(algo, SYNC_PUZZLES[algo])["steps"]
    assert [s["answerKey"] for s in steps] == SYNC_KEYS[algo]
    assert [s["index"] for s in steps] == list(range(len(steps)))
    for step in steps:
        assert any(o["key"] == step["answerKey"] for o in step["options"]), f"{algo}: key must be selectable"


def test_sync_sim_unknown_algorithm_produces_no_steps():
    assert ka.sync_sim("bogus", {"events": []}) == {"steps": []}


def test_sync_sim_trace_grows_per_question():
    steps = ka.sync_sim("critical", SYNC_PUZZLES["critical"])["steps"]
    assert steps[0]["trace"] == []
    assert steps[1]["trace"] == ["P0 WORK"]
    # the trace of a step is the history *before* that step's event
    assert steps[-1]["trace"] == ["P0 WORK", "P0 ENTER", "P1 ENTER", "P0 EXIT", "P1 EXIT", "P1 EXIT", "P0 WORK"]


def test_sync_sim_mutex_blocks_and_errors_like_the_reference():
    steps = ka.sync_sim("mutex", SYNC_PUZZLES["mutex"])["steps"]
    assert steps[1]["explain"].startswith("P0 already holds the mutex, so P1 blocks")
    assert steps[2]["answerKey"] == "error"
    assert steps[4]["state"][0] == {"k": "Mutex", "v": "free"}


def test_generate_sync_puzzle_for_every_algorithm():
    random.seed(29)
    for algo in ("critical", "peterson", "hardware", "mutex", "semaphore"):
        want = 3 if algo == "mutex" else 2
        for _ in range(15):
            generated = ka.generate_sync_puzzle(algo)
            assert generated["algo"] == algo
            steps = ka.sync_sim(generated["algo"], generated["puzzle"])["steps"]
            assert len(steps) >= 4
            assert len({s["answerKey"] for s in steps}) >= want
            for step in steps:
                assert any(o["key"] == step["answerKey"] for o in step["options"])
    fallback = ka.generate_sync_puzzle("nope")
    assert fallback["algo"] == "critical"
    assert set(fallback["puzzle"]) == {"events"} and len(fallback["puzzle"]["events"]) == 8


def test_generate_peterson_puzzle_uses_documented_instruction_set():
    random.seed(30)
    generated = ka.generate_sync_puzzle("peterson")
    schedule = generated["puzzle"]["schedule"]
    assert 1 <= len(schedule) <= 44
    assert all(ev["p"] in (0, 1) for ev in schedule)
    assert all(ev["ins"] in ("flagT", "turn", "check", "cs", "flagF", "rem") for ev in schedule)


# ==================== LOCKDOWN ====================


def test_lockdown_option_order_matches_node_lcg_order():
    steps = ka.lockdown_sim("mutex", LOCK_MUTEX_PUZZLE)["steps"]
    assert [[o["key"] for o in s["options"]] for s in steps] == LOCK_MUTEX_OPTION_ORDER


def test_lockdown_sim_defers_to_mutex_for_unknown_kind_and_defaults_units():
    steps = ka.lockdown_sim("nope", {"script": [{"t": "T1", "op": "enter"}, {"t": "T1", "op": "leave"}]})["steps"]
    assert [s["answerKey"] for s in steps] == ["acquire", "release"]
    assert steps[0]["view"]["kind"] == "mutex"
    # counting defaults to 3 permits when units is absent
    counting = ka.lockdown_sim("counting", {"script": [{"t": "T1", "op": "enter"}]})
    assert counting["steps"][0]["view"]["units"] == 3


def test_lockdown_sim_counts_nested_permits_and_release_hands_off():
    steps = ka.lockdown_sim("counting", {
        "kind": "counting", "units": 3, "threads": ["T1"],
        "script": [{"t": "T1", "op": "enter"}, {"t": "T1", "op": "enter"}, {"t": "T1", "op": "enter"},
                   {"t": "T1", "op": "leave"}, {"t": "T1", "op": "leave"}, {"t": "T1", "op": "leave"},
                   {"t": "T1", "op": "leave"}],
    })["steps"]
    assert [s["answerKey"] for s in steps] == ["acquire", "acquire", "acquire", "release", "release", "release",
                                               "reject"]
    assert steps[2]["view"]["holders"] == [{"t": "T1", "n": 2}]
    assert steps[2]["view"]["value"] == 1
    assert steps[3]["view"]["value"] == 0
    assert steps[6]["explain"].startswith("T1 never called P(S)  (wait), so V(S)  (signal) here invents a permit.")


def test_lockdown_sim_prompt_and_trace_text():
    steps = ka.lockdown_sim("mutex", LOCK_MUTEX_PUZZLE)["steps"]
    assert steps[0]["prompt"] == ("T1 requests the critical section. Mutex: free. Queue: empty. "
                                 "What should the controller do?")
    assert steps[3]["prompt"] == ("T2 requests the critical section. Mutex: held by T1. Queue: empty. "
                                  "What should the controller do?")
    assert steps[1]["trace"] == ["T1: lock(m) → admitted (free 1 → 0)"]
    assert steps[3]["trace"][-1] == "T2: unlock(m) → REFUSED (illegal, 2 so far)"
    assert steps[4]["trace"][-1] == "T2: lock(m) → queued (free 0)"


# ==================== SESSION PAYLOAD (verify.js shape checks) ====================

MODE_PAYLOAD_KEYS = {
    "scheduler": {"player", "processes", "algorithm", "level", "mode"},
    "memory": {"player", "refString", "frames", "algorithm", "level", "mode"},
    "disk": {"player", "requests", "head", "algorithm", "level", "mode"},
    "alloc": {"player", "holes", "reqSizes", "algorithm", "level", "mode"},
    "deadlock": {"player", "allocation", "max", "available", "algorithm", "level", "mode"},
    "vm": {"player", "frames", "maxPage", "refs", "access", "shared", "algorithm", "level", "mode"},
    "fs": {"player", "diskSize", "disk", "files", "algorithm", "level", "mode"},
    "sync": {"player", "puzzle", "algorithm", "level", "mode"},
    "lockdown": {"player", "puzzle", "algorithm", "level", "mode"},
}
# verify.js: every mode with its REAL dropdown default.
MODE_DEFAULTS = {
    "scheduler": ("fcfs", ["processes"]),
    "memory": ("fifo", ["refString", "frames"]),
    "disk": ("fcfs", ["requests", "head"]),
    "alloc": ("first", ["holes", "reqSizes"]),
    "deadlock": ("avoidance", ["allocation", "max", "available"]),
    "vm": ("fifo", ["frames", "maxPage", "refs", "access", "shared"]),
    "fs": ("contiguous", ["diskSize", "disk", "files"]),
    "sync": ("critical", ["puzzle"]),
    "lockdown": ("mutex", ["puzzle"]),
}


def test_modes_table_lists_the_nine_game_modes():
    assert ka.MODES == ("scheduler", "memory", "disk", "alloc", "deadlock", "vm", "fs", "sync", "lockdown")
    assert len(set(ka.MODES)) == 9
    assert set(ka.HINT_COST) == set(ka.MODES)


@pytest.mark.parametrize("mode", list(MODE_DEFAULTS))
def test_create_session_payload_echoes_algorithm_and_mode_and_carries_dropdown_keys(mode):
    algorithm, keys = MODE_DEFAULTS[mode]
    player = {"name": "T", "usn": "U"}
    payload = ka.create_session_payload(mode, algorithm, 1, player)
    assert set(payload) == MODE_PAYLOAD_KEYS[mode]
    assert payload["player"] == player
    assert payload["mode"] == mode
    assert payload["level"] == 1
    assert "createdAt" not in payload
    for key in keys:
        assert payload[key] is not None, f"{mode} payload must carry {key}"
    if mode not in ("sync", "lockdown"):
        assert payload["algorithm"] == algorithm

    response = ka.session_response_fields(payload)
    assert set(response) == MODE_PAYLOAD_KEYS[mode] - {"player"}
    assert "player" not in response and "createdAt" not in response
    assert {**{"id": "tok"}, **response} == {k: v for k, v in {**{"id": "tok"}, **payload}.items() if k != "player"}


def test_session_response_fields_strips_created_at_and_player():
    session = {"player": {"name": "T"}, "createdAt": 1700000000000, "frames": 4, "algorithm": "fifo",
               "level": 1, "mode": "memory", "refString": [1, 2]}
    assert ka.session_response_fields(session) == {
        "frames": 4, "algorithm": "fifo", "level": 1, "mode": "memory", "refString": [1, 2]}


def test_session_payload_sync_and_lockdown_resolve_their_algorithm():
    assert ka.create_session_payload("sync", "bogus", 1, {})["algorithm"] == "critical"
    assert ka.create_session_payload("lockdown", "bogus", 1, {})["algorithm"] == "mutex"
    counting = ka.create_session_payload("lockdown", "counting", 2, {})
    assert counting["algorithm"] == "counting" and counting["puzzle"]["kind"] == "counting"


def test_session_payload_defaults_match_the_node_route_defaults():
    payload = ka.create_session_payload()
    assert payload["mode"] == "scheduler" and payload["algorithm"] == "fcfs" and payload["level"] == 1
    assert len(payload["processes"]) == 6


# ==================== GRADE_SUBMISSION ====================


def _perfect_deadlock_actions(session):
    alloc = [list(row) for row in session["allocation"]]
    avail = list(session["available"])
    actions = []
    for i in range(3):
        pid = i % 4
        req = [1, 0, 0]
        grant = ka.bankers_request(alloc, session["max"], avail, pid, req)["grant"]
        actions.append({"pid": pid, "req": req, "grant": grant})
        if grant:
            for j in range(3):
                alloc[pid][j] += req[j]
                avail[j] -= req[j]
    return actions


def _perfect_actions(session):
    mode = session["mode"]
    if mode == "scheduler":
        return [p["id"] for p in ka.expected_order(session["processes"], session["algorithm"])]
    if mode == "memory":
        expected = ka.page_replacement(session["refString"], session["frames"], session["algorithm"])
        return [{"hit": s["hit"], "victim": s["victim"]} for s in expected["steps"]]
    if mode == "disk":
        return list(ka.disk_schedule(session["requests"], session["head"], session["algorithm"])["order"])
    if mode == "alloc":
        alloc = ka.allocate_holes(session["holes"], session["reqSizes"], session["algorithm"])
        return [s["holeId"] for s in alloc["steps"]]
    if mode == "deadlock":
        return _perfect_deadlock_actions(session)
    if mode == "vm":
        steps = ka.demand_paging_sim(16, session["frames"], session["refs"], {
            "access": session["access"], "shared": session["shared"], "maxPage": session["maxPage"]})["steps"]
        return [{"hit": s["hit"], "fault": s["fault"]} for s in steps]
    if mode == "fs":
        sim = ka.file_alloc_sim(session["disk"], session["files"], session["algorithm"])
        return [s["blocks"] for s in sim["steps"]]
    if mode == "sync":
        return [s["answerKey"] for s in ka.sync_sim(session["algorithm"], session["puzzle"])["steps"]]
    if mode == "lockdown":
        return [s["answerKey"] for s in ka.lockdown_sim(session["puzzle"]["kind"], session["puzzle"])["steps"]]
    raise AssertionError(mode)


MODE_EXTRA_KEYS = {
    "scheduler": {"expected", "bestStreak"},
    "memory": {"totalFaults", "expected"},
    "disk": {"seekTotal", "expectedOrder"},
    "alloc": {"expectedHoles"},
    "deadlock": {"expected"},
    "vm": {"faults", "expected"},
    "fs": {"expectedBlocks"},
    "sync": {"expected"},
    "lockdown": {"expected"},
}
BASE_RESULT_KEYS = {"name", "usn", "score", "correct", "total", "elapsed", "at", "algorithm", "level", "mode",
                    "hintsUsed", "hintPenalty"}


@pytest.mark.parametrize("mode", list(MODE_DEFAULTS))
def test_grade_submission_perfect_run_scores_full_marks(mode):
    algorithm, _ = MODE_DEFAULTS[mode]
    player = {"name": "Asha", "usn": "1RV21CS001"}
    # alloc puzzles may contain an unplaceable request (holeId null), and Node can never mark
    # a null hole correct, so pick a seed that produces a fully placeable puzzle.
    session = None
    for seed in range(200):
        random.seed(seed)
        candidate = ka.create_session_payload(mode, algorithm, 1, player)
        if mode != "alloc" or all(s["holeId"] is not None for s in
                                  ka.allocate_holes(candidate["holes"], candidate["reqSizes"], algorithm)["steps"]):
            session = candidate
            break
    assert session is not None, f"{mode}: no solvable puzzle found"
    actions = _perfect_actions(session)
    result = ka.grade_submission(session, actions, 1000, 0, now_ms=1700000000123)

    assert set(result) == BASE_RESULT_KEYS | MODE_EXTRA_KEYS[mode]
    assert result["correct"] == result["total"] == len(actions)
    assert result["name"] == "Asha" and result["usn"] == "1RV21CS001"
    assert result["mode"] == mode and result["level"] == 1
    assert result["elapsed"] == 1000 and result["at"] == 1700000000123
    assert result["hintsUsed"] == 0 and result["hintPenalty"] == 0
    assert result["score"] > 0

    empty = ka.grade_submission(session, [], 0, 0, now_ms=1)
    assert empty["correct"] == 0 and empty["score"] >= 0
    if mode == "deadlock":
        assert empty["total"] == 0     # deadlock totals follow the submitted action list
    else:
        assert empty["total"] == len(actions)


def test_grade_submission_memory_perfect_score_and_hint_penalty():
    session = {"player": {"name": "A", "usn": "U"}, "refString": REFS_SHORT, "frames": 3,
               "algorithm": "fifo", "level": 1, "mode": "memory"}
    actions = [{"hit": s["hit"], "victim": s["victim"]} for s in PAGE_SHORT_FIFO_STEPS]
    result = ka.grade_submission(session, actions, 0, 0, now_ms=5)
    # 6 * 50 + 300 perfect + 200 time bonus - 0 misses
    assert result["correct"] == result["total"] == 6
    assert result["score"] == 800
    assert result["expected"]["totalFaults"] == 5 and result["totalFaults"] == 5
    assert result["expected"]["algorithm"] == "FIFO"
    assert [s["memory"] for s in result["expected"]["steps"]] == [s["memory"] for s in PAGE_SHORT_FIFO_STEPS]

    with_hints = ka.grade_submission(session, actions, 0, 2, now_ms=5)
    assert with_hints["hintsUsed"] == 2 and with_hints["hintPenalty"] == 100
    assert with_hints["score"] == 700


def test_grade_submission_memory_hit_does_not_need_victim_and_uses_strict_equality():
    session = {"player": {"name": "A", "usn": "U"}, "refString": REFS_SHORT, "frames": 3,
               "algorithm": "fifo", "level": 1, "mode": "memory"}
    steps = PAGE_SHORT_FIFO_STEPS
    actions = [{"hit": s["hit"], "victim": s["victim"]} for s in steps]
    actions[3] = {"hit": False, "victim": 9}      # wrong victim on a fault is a miss
    actions[4] = {"hit": True, "victim": 99}      # victim is ignored on a hit
    assert ka.grade_submission(session, actions, 0, 0)["correct"] == 5
    # JS `===`: hit must be a real boolean, not 1 / 0
    loose = [{"hit": 1 if s["hit"] else 0, "victim": s["victim"]} for s in steps]
    assert ka.grade_submission(session, loose, 0, 0)["correct"] == 0
    # fewer actions than steps only grades the prefix
    assert ka.grade_submission(session, actions[:2], 0, 0)["correct"] == 2


def test_grade_submission_scheduler_streak_and_extra_action_penalty():
    session = {"player": {"name": "A", "usn": "U"}, "processes": PROCS_B, "algorithm": "fcfs",
               "level": 1, "mode": "scheduler"}
    perfect = ["P1", "P2", "P3", "P4", "P5"]
    result = ka.grade_submission(session, perfect, 0, 0)
    # 5*100 + 500 perfect + 5*25 streak + 250 time bonus - 0 misses
    assert result["correct"] == result["total"] == 5
    assert result["bestStreak"] == 5
    assert result["score"] == 1375
    assert [p["id"] for p in result["expected"]] == perfect

    # three in a row, then a miss, then the rest: bestStreak 3, one wrong
    mix = ["P1", "P2", "P3", "P5", "P5"]
    mixed = ka.grade_submission(session, mix, 600, 1)
    # 4*100 + 0 perfect + 3*25 streak + max(0, 250-300)=0 - 1*50 miss - 75 hint
    assert mixed["correct"] == 4 and mixed["bestStreak"] == 3
    assert mixed["score"] == 425 - 75

    # extra actions beyond the expected list count as misses in the penalty term
    extra = ka.grade_submission(session, perfect + ["P1", "P2"], 0, 0)
    assert extra["correct"] == 5 and extra["score"] == 500 + 500 + 125 + 250 - 2 * 50


def test_grade_submission_disk_coerces_track_numbers():
    session = {"player": {"name": "A", "usn": "U"}, "requests": DISK_REQS, "head": 53,
               "algorithm": "sstf", "level": 1, "mode": "disk"}
    order = DISK_GOLDEN["sstf"]["order"]
    str_actions = [str(t) for t in order]   # Number(track) === Number(expected)
    result = ka.grade_submission(session, str_actions, 500, 0)
    assert result["correct"] == result["total"] == 8
    assert result["expectedOrder"] == order and result["seekTotal"] == 236
    # 8*60 + 350 perfect + max(0, 250-250) = 830
    assert result["score"] == 830
    assert ka.grade_submission(session, order[:-1] + [order[-1] + 1], 500, 0)["correct"] == 7


def test_grade_submission_alloc_coerces_hole_ids_and_scores_misses():
    session = {"player": {"name": "A", "usn": "U"}, "holes": ALLOC_HOLES,
               "reqSizes": [212, 417, 112, 426], "algorithm": "best", "level": 1, "mode": "alloc"}
    expected = ALLOC_GOLDEN["best"]
    result = ka.grade_submission(session, [str(h) for h in expected], 0, 0)
    assert result["correct"] == 4 and result["score"] == 4 * 70 + 400 + 200
    assert result["expectedHoles"] == expected
    # unknown algorithm falls through to worst-fit, exactly like the JS else branch
    other = ka.grade_submission({**session, "algorithm": "nope"}, [str(h) for h in ALLOC_GOLDEN["worst"]], 0, 0)
    assert other["expectedHoles"] == ALLOC_GOLDEN["worst"]
    # the last worst-fit request does not fit any hole -> expectedHoles has null, and
    # Number(null) === 0 never equals null, so Node can only award 3 of 4 here
    assert other["correct"] == 3


def test_grade_submission_sync_and_lockdown_use_the_replay_answers():
    sync_session = {"player": {"name": "A"}, "algorithm": "peterson", "level": 1, "mode": "sync",
                    "puzzle": SYNC_PUZZLES["peterson"]}
    result = ka.grade_submission(sync_session, SYNC_KEYS["peterson"], 0, 0)
    assert result["correct"] == result["total"] == 4
    assert result["expected"] == SYNC_KEYS["peterson"]
    assert result["score"] == 4 * 70 + 400 + 200
    assert ka.grade_submission(sync_session, ["wait", "wait", "wait", "wait"], 0, 0)["correct"] == 2

    lock_session = {"player": {"name": "A"}, "algorithm": "counting", "level": 1, "mode": "lockdown",
                    "puzzle": LOCK_COUNTING_PUZZLE}
    locked = ka.grade_submission(lock_session, ["acquire", "acquire", "block", "release", "block"], 0, 0)
    assert locked["correct"] == 5 and locked["expected"] == ["acquire", "acquire", "block", "release", "block"]
    # lockdown grades against puzzle.kind, not session.algorithm
    assert ka.grade_submission({**lock_session, "algorithm": "mutex"}, ["acquire"] * 5, 0, 0)["correct"] == 2


def test_grade_submission_vm_compares_hit_and_fault_with_falsy_null():
    session = {"player": {"name": "A"}, "frames": 3, "maxPage": 8, "refs": VM_REFS, "access": VM_ACCESS,
               "shared": [1, 2], "algorithm": "fifo", "level": 1, "mode": "vm"}
    actions = [{"hit": h, "fault": f} for _, _, h, f in VM_GOLDEN]
    result = ka.grade_submission(session, actions, 0, 0)
    assert result["correct"] == result["total"] == 16
    assert result["faults"] == 14
    assert result["score"] == 16 * 55 + 400 + 200
    # `(act.fault || null)` — an empty string counts as "no fault"
    sloppy = [{"hit": h, "fault": (f or "")} for _, _, h, f in VM_GOLDEN]
    assert ka.grade_submission(session, sloppy, 0, 0)["correct"] == 16
    # a missing fault field matches only the steps that had no fault
    assert ka.grade_submission(session, [{"hit": h} for _, _, h, _ in VM_GOLDEN], 0, 0)["correct"] == 2


def test_grade_submission_fs_grades_against_replayed_disk_and_reports_expected_blocks():
    session = {"player": {"name": "A"}, "diskSize": 24, "disk": FS_DISK, "files": FS_FILES,
               "algorithm": "contiguous", "level": 1, "mode": "fs"}
    result = ka.grade_submission(session, FS_GOLDEN["contiguous"], 0, 0)
    assert result["correct"] == result["total"] == 3
    assert result["expectedBlocks"] == FS_GOLDEN["contiguous"]
    assert result["score"] == 3 * 80 + 420 + 220
    # an illegal pick still consumes its blocks, so the next file sees them used
    actions = [[2, 3], [2, 3, 4], [6]]   # file 2 asks for blocks the previous pick consumed
    partial = ka.grade_submission(session, actions, 0, 0)
    assert partial["correct"] == 2
    # session.disk is not mutated by grading
    assert session["disk"] == FS_DISK


def test_grade_submission_deadlock_expected_reflects_post_loop_state():
    random.seed(99)
    session = ka.create_session_payload("deadlock", "avoidance", 1, {"name": "A"})
    actions = _perfect_deadlock_actions(session)
    result = ka.grade_submission(session, actions, 0, 0)
    assert result["correct"] == result["total"] == 3
    assert result["score"] == 3 * 90 + 450 + 220
    assert len(result["expected"]) == 3
    # expected is recomputed on the final work state, mirroring server.js
    alloc = [list(r) for r in session["allocation"]]
    avail = list(session["available"])
    for act in actions:
        if act["grant"]:
            for j in range(3):
                alloc[act["pid"]][j] += act["req"][j]
                avail[j] -= act["req"][j]
    assert result["expected"] == [
        ka.bankers_request(alloc, session["max"], avail, a["pid"], a["req"])["grant"] for a in actions]
    # `!!grant` comparison: a truthy "no" string counts as a yes
    truthy = [{**a, "grant": "no" if not a["grant"] else "yes"} for a in actions]
    assert ka.grade_submission(session, truthy, 0, 0)["correct"] == 3


def test_grade_submission_hint_clamping_and_score_floor():
    session = {"player": {"name": "A"}, "processes": PROCS_A, "algorithm": "fcfs", "level": 1, "mode": "scheduler"}
    clamped = ka.grade_submission(session, [], 0, 60)
    assert clamped["hintsUsed"] == 50 and clamped["hintPenalty"] == 50 * 75
    assert clamped["score"] == 0
    assert ka.grade_submission(session, [], 0, -4)["hintsUsed"] == 0
    assert ka.grade_submission(session, [], 0, "3")["hintsUsed"] == 3
    assert ka.grade_submission(session, [], 0, None)["hintsUsed"] == 0
    # each mode uses its own hint price
    assert ka.grade_submission({**session, "mode": "memory", "refString": REFS_SHORT, "frames": 3},
                               [], 0, 1)["hintPenalty"] == 50
    assert ka.grade_submission({**session, "mode": "disk", "requests": DISK_REQS, "head": 53},
                               [], 0, 1)["hintPenalty"] == 60


def test_grade_submission_elapsed_coercion_and_time_bonus():
    session = {"player": {"name": "A"}, "processes": PROCS_A, "algorithm": "fcfs", "level": 1, "mode": "scheduler"}
    actions = ["P1", "P3", "P2"]
    # string elapsed goes through Number(); floor(elapsed / 2) drives the bonus
    as_string = ka.grade_submission(session, actions, "100", 0)
    assert as_string["elapsed"] == 100
    assert as_string["score"] == 3 * 100 + 500 + 3 * 25 + 200
    slow = ka.grade_submission(session, actions, 1000, 0)
    assert slow["score"] == 300 + 500 + 75
    assert ka.grade_submission(session, actions, None, 0)["elapsed"] == 0
    assert ka.grade_submission(session, actions, 0.0, 0)["elapsed"] == 0


def test_grade_submission_player_field_defaults_and_truncation():
    session = {"player": {"name": "", "usn": None}, "processes": PROCS_A, "mode": "scheduler"}
    result = ka.grade_submission(session, [], 0, 0)
    assert result["name"] == "Anonymous" and result["usn"] == ""
    long_player = {"name": "N" * 40, "usn": "U" * 40}
    result = ka.grade_submission({**session, "player": long_player}, [], 0, 0)
    assert result["name"] == "N" * 30 and result["usn"] == "U" * 30
    nameless = ka.grade_submission({"processes": PROCS_A, "mode": "scheduler"}, [], 0, 0)
    assert nameless["name"] == "Anonymous" and nameless["usn"] == ""


def test_grade_submission_unknown_mode_falls_through_to_scheduler():
    session = {"player": {"name": "A"}, "processes": PROCS_A, "algorithm": "fcfs", "mode": "mystery"}
    result = ka.grade_submission(session, ["P1", "P3", "P2"], 0, 0)
    assert result["correct"] == 3 and result["mode"] == "mystery"
    assert result["expected"] == ka.expected_order_fcfs(PROCS_A)
    assert ka.grade_submission(session, ["P1", "P3", "P2"], 0, 1)["hintPenalty"] == 40


def test_grade_submission_does_not_mutate_session_or_actions():
    random.seed(101)
    session = ka.create_session_payload("deadlock", "avoidance", 1, {"name": "A"})
    snapshot = {k: v for k, v in session.items()}
    actions = _perfect_deadlock_actions(session)
    actions_snapshot = [dict(a) for a in actions]
    ka.grade_submission(session, actions, 10, 1)
    assert session == snapshot
    assert actions == actions_snapshot
