# DSDS — 100 core-mechanic improvements (simple)

Scope: only the loop that matters — **see the structure → act on it → decide → see the cost → remember it → come back**. No social features, no class codes, no leaderboards, no shop, no new units beyond what feeds the loop. Plain HTML/CSS/JS, no build step, no framework.

## A. Core loop — one decision per screen (1–10)
1. Single screen per decision: story on the left, options on the right; no scrolling on a laptop.
2. Drop the "briefing" click: the first decision is visible on load; the story sits in the prompt.
3. Rewrite each stage's story to ≤ 2 sentences.
4. Cap every option at ≤ 25 words.
5. Top stepper "Decision 3 of 8" with clickable dots to revisit answered steps.
6. Bottom progress bar for the whole case.
7. Enter always means "next"; focus lands on the first option automatically.
8. Show a quiet "Saved ✓" after each answer (server session already exists).
9. Home shows a Continue card: "Class Marks List — step 3 of 8".
10. "~4 min" label on every case card and step.

## B. Show the structure — the thing that makes it not boring (11–20)
11. A visualizer panel in every decision showing the current structure (array slots, stack tray, queue line, hash buckets, heap tree, linked nodes).
12. State comes from the stage: e.g. array renders the 6 marks with index labels 0–5.
13. Highlight the part the operation touches (index, top, front, head, bucket).
14. Pointer chips: top / front / rear / head / tail / size, updated per stage.
15. After answering, animate the operation for the chosen option (shift boxes, rewire arrows, sift up/down).
16. Feedback shows a 3-frame strip: before → operation → after.
17. Panel header shows the operation and N ("insert at index 1 · n = 6").
18. Expand toggle for the panel on small screens.
19. Pure SVG/DOM rendering, no canvas library, works offline.
20. Step-through controls ◀ ▶ to scrub the after-answer animation.

## C. Let the student operate the structure (21–30)
21. "Try it" step before the options: do the operation yourself once.
22. Array: drag a value into a slot; the rest shift.
23. Array: click the first index that has to move on insert-middle.
24. Stack: push/pop buttons on the panel.
25. Queue: enqueue/dequeue buttons showing front/rear.
26. Hash map: type a key → watch the bucket index appear.
27. Heap: click the two nodes that should swap in sift-up.
28. Linked list: click the pointer that must be rewired.
29. Undo/redo inside the sandbox.
30. Sandbox tab: same panel, free operations, no score.

## D. Cost is the lesson — make it visible (31–40)
31. Live operation counter beside each option after answering (shifts, comparisons).
32. Cost badge on each option: O(1), O(n), O(log n).
33. Scale slider N = 10 → 1 000 → 1 000 000, bars resize live.
34. "What it means for 10 000 students" line under the counter.
35. Compare chosen option vs best option on two mini panels side by side.
36. Complexity sheet builds itself from the student's answered decisions.
37. Sparkline of touch-count across the 8 decisions of the case.
38. Rough memory column (bytes per element) next to the counter.
39. Worst-case note when the chosen structure degrades (hash collisions, full array).
40. End-of-case line: "your choices moved ~1.4 M items; the best path moves 6".

## E. Feedback — short, specific, immediate (41–50)
41. Inline result under the clicked option: ✓/✗ + one sentence; no modal.
42. Always show "Best answer: C — …" with its reason (already built).
43. "Why the others are weaker" one line per wrong option, collapsed.
44. Name the trap when the student falls into it (from `traps` in the case).
45. Star score 0–5 per decision plus a plain sentence.
46. Neutral wording: "not yet" / "costly here", never "wrong".
47. Two lines by default; "more" expands the full rationale.
48. Tie the rule to the story ("marks had to shift because an array is contiguous").
49. "Remember this" one-liner saved to a Notes list.
50. Recap card: 8 decisions, your pattern, 2 rules to remember.

## F. Progress and continuity (51–60)
51. Home leads with one big Start/Continue button for the next unfinished case.
52. Unlock the next unit at ≥ 60% or all decisions answered.
53. Case card shows best score and attempts.
54. Unit mastery dots: 6 units, ✓ / ◐ / ○.
55. Report ends with one CTA: "Next unit: Stacks →".
56. Track bar on home: "3 of 6 worlds done".
57. "Reset this case" only (never wipe everything).
58. Last 5 attempts per case listed on the card.
59. Hub DSDS block resumes the last case.
60. Deep link with a step: `/dsds/play/ds_arrays?step=4`.

## G. Review and replay (61–70)
61. Report puts "Replay the N you scored < 3" as the first button.
62. Missed decisions return after 1 / 3 / 7 days (spaced queue).
63. Review list across cases with a count badge on the home card.
64. Replay shuffles option order.
65. Replay runs only the missed decisions.
66. Optional "say it in your own words" box after a miss (unscored).
67. Compare current attempt vs previous attempt per decision.
68. Daily drill: 5 decisions from completed units.
69. Second-pass mode: no hints, one shot.
70. Export missed decisions as JSON/Markdown.

## H. Light motivation only (71–80)
71. Daily streak (a case or a drill counts).
72. One streak freeze, earned by a perfect case.
73. XP: 5/3/1 per Best/Good/Partial decision.
74. One rank per unit (six ranks total).
75. Ten badges only: first case, first perfect, no-hint, 25/50/100 decisions, all worlds, 3-day streak, replay-all-missed, sandbox explorer, scale-slider user.
76. Soft click/chime/thud with a persisted mute toggle.
77. Confetti only on a perfect case.
78. Mascot with 3 reactions (Best / Partial / Trap).
79. Progress ring on the home card.
80. "Track complete" banner after all 6 units.

## I. Speed, phone, access (81–90)
81. Local-first answers with background sync to `/api/cases/{id}/session`.
82. Phone layout: options sticky at the bottom, panel above, 44px targets.
83. A–D / Enter / H / R shortcuts with a visible legend (mostly built).
84. aria-live on the result and on each visualizer step ("moved 4 items").
85. Screen-reader text version of the current structure state.
86. Reduced motion: jump straight to the final frame.
87. Focus moves to Continue after grading.
88. Self-hosted fonts, inline critical CSS, no external requests.
89. If the API fails mid-case: keep working locally, retry badge on home.
90. Typography floor: 16px body, 1.6 line-height, AA contrast.

## J. Content that feeds the mechanics (91–100)
91. Add `structure` + `stage → visualizer state` fields to the case model.
92. Every decision declares: operation, n, expected cost, touched indices.
93. Second case per unit (6 → 12) so replay has variety.
94. Unit 7 Trees/BST (insert, search, in-order).
95. Unit 8 Tries (autocomplete).
96. Unit 9 Graphs (BFS vs DFS on friend suggestions).
97. Unit 0 Big-O warm-up (cost intuition before structures).
98. Capstone case: LRU cache = hash map + doubly linked list.
99. Kannada strings for prompts and feedback (same mechanics).
100. Teacher lesson plan per unit built around the sandbox.

## Suggested build order

1. **Week 1 (the real jump):** 11, 12, 13, 15, 31, 32, 41, 43, 1, 2 — a structure you can see, a cost you can see, feedback that is short.
2. **Week 2:** 21, 22, 14, 20, 33, 50, 62, 63.
3. **Week 3:** 3–5, 51–55, 71–74, 91, 92, 93.

---

# Repos that can be used

## Your own repos (already in the workspace)

| Repo | URL | What DSDS can take from it |
|---|---|---|
| `project-platform` | https://github.com/maheshbasavaraj/project-platform | Hub, shared CSS tokens, platform API, security middleware, CI, `tests/test_hub_world.py` patterns |
| `dsds` | https://github.com/maheshbasavaraj/dsds | DSDS itself — `dsds/cases/*.py` (6 cases), `dsds/web/` (app, serialize, store, static), `dsds/tests/` |
| `game_MCP` | https://github.com/maheshbasavaraj/game_MCP | MCP tools + Ollama generation — can generate extra practice cases or a "sandbox game" from a DSDS case prompt |
| `SWE_QUIZ` | https://github.com/maheshbasavaraj/SWE_QUIZ | The 35-scenario / 151-question bank and its rating+justification schema — reusable shape for DSDS explanations |

## Open-source repos worth pulling from

| Repo | License | Stars | Use for DSDS |
|---|---|---|---|
| https://github.com/vkaravir/JSAV | JS algovisualisation library behind OpenDSA — check licence | — | **Best fit for items 11–20.** Vanilla JS, no build step, has Array/Stack/Queue/List/Tree/Graph structures, animations, and proficiency exercises where the student clicks the structure |
| https://github.com/OpenDSA/OpenDSA | Open courseware | — | Reference for the "proficiency exercise" pattern (student manipulates the structure, auto-graded) — mirrors DSDS's decision→operate loop |
| https://github.com/algorithm-visualizer/tracers.js | MIT | ~79 | Lightweight tracer API (`Array1DTracer`, `Array2DTracer`, `GraphTracer`) if you want a command-log style visualizer |
| https://github.com/algorithm-visualizer/algorithm-visualizer | MIT | ~49.7k | Whole reference app (React, too heavy to embed) — source of ideas for the panel layout |
| https://github.com/trekhleb/javascript-algorithms | MIT | — | Content: per-structure READMEs, operation tables (access/search/insert/delete), code for code tabs and `expected_cost` fields |
| https://github.com/VedAnt-1004/algovision | MIT | — | Generator-based step engine with O(1) back/forward snapshots — copy the idea for item 20 (step-through controls) |
| https://github.com/subhm2004/Data_Structure_Visualizer | MIT | — | 18 small visualizers (array, list, stack, queue, heap, hashmap, trie, BST) — reference for per-structure layouts |
| https://github.com/Mohit211205/DSA-Visualizer | — | 0 | 57 visualizers with quiz mode + complexity calculator — reference for the cost panel (items 31–36) |
| https://github.com/CubeStar1/dsa-visualizer | — | — | React/Next reference for tree and heap drawings |
| https://github.com/JayPant/DS-Visualizer | — | 0 | D3-based array/list/tree drawings — reference only |
| https://github.com/catdad/canvas-confetti | ISC | ~12.9k | Item 77 confetti — one file, vendorable, or skip and keep CSS pixels |
| https://github.com/kamranahmedse/driver.js | MIT | ~25.6k | Onboarding tour / spotlight for the first run (5 KB, no deps) |
| https://github.com/open-spaced-repetition/ts-fsrs | MIT | ~922 | Item 62 spaced review queue — FSRS scheduler; for DSDS either bundle it or port the ~60-line SM-2-lite version into `dsds/web/store.py` |

### Recommended picks (smallest set, biggest effect)
1. **JSAV** for the visualizer core (11–20) — or a 150-line custom SVG panel per structure if you want zero new code style.
2. **trekhleb/javascript-algorithms** for the operation/cost tables behind `expected_cost` and code tabs (92, 97).
3. **canvas-confetti** (77) and **driver.js** (first-run) — both one-file, optional.
4. **ts-fsrs / SM-2-lite** for the spaced review queue (62–63).
5. **OpenDSA** as the pedagogy reference for "operate the structure to prove proficiency" (items 21–30).
