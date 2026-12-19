# Learning Platform — 100 engagement improvements (benchmarked)

Benchmark apps: **Kahoot/Quizizz** (timed rounds, live leaderboard, music, podium), **Duolingo** (streak, freeze, league, XP, quests, mascot, push reminders, comeback bonus), **Brilliant** (3-a-day, streak charge, no-text-heavy explanations), **LeetCode** (daily challenge, streak repair, contests, acceptance %), **Khan Academy** (mastery levels, energy points, proficiency, energy points for effort), **ClassDojo** (avatar, points, class code, parent/teacher view), **Prodigy** (adaptive world, boss battles), **Anki/Quizlet** (spaced repetition, flashcards, interleaving).

Status legend: **✓ done** = shipped or in flight in the current swarm; **DSDS-xx** = covered by `docs/DSDS_ENGAGEMENT_100.md`; **IMPROV-xx** = covered by `docs/IMPROVEMENTS.md`; **NEW** = not tracked anywhere until this file.
Scope reminder: DSDS stays simple (no social/class codes/leaderboards per the agreed scope — those items are marked platform-level or deferred).

## A. Momentum & daily habit (1–14)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 1 | Daily goal ring (e.g. 1 case or 5 questions) | Duolingo | hub header + module headers | NEW |
| 2 | Day streak counter (local midnight, grace to 04:00) | Duolingo | platform store | DSDS-71 (partial) |
| 3 | Streak freeze: 2 shields earned per week | Duolingo | platform store | NEW |
| 4 | "Comeback" welcome after a gap with 2 quick wins | Duolingo | hub | NEW |
| 5 | Streak repair: one perfect case restores yesterday | LeetCode | platform store | NEW |
| 6 | 3-a-day review cap (review ends the streak task, not endless) | Brilliant | review queue | NEW |
| 7 | Warm-up card before a case ("2 quick questions") | Brilliant | play screen | NEW |
| 8 | Daily challenge: one question per day, same for everyone | LeetCode | SWE Quiz | NEW |
| 9 | Daily drill: 5 mixed decisions from completed units | DSDS | DSDS | DSDS-68 |
| 10 | Weekly summary card (streak, best score, minutes) | Duolingo | hub / report | NEW |
| 11 | Today mark on calendar / ring | Khan | hub | NEW |
| 12 | Reminder nudge (opt-in, browser notification or inbox card) | Duolingo | platform | NEW |
| 13 | Habit chip ("you usually play around 7pm") | Duolingo | hub | NEW |
| 14 | Friend streak pair (two students, shared streak) | Duolingo | deferred (social) | NEW |

## B. Mastery & adaptation (15–28)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 15 | Mastery levels per skill: familiar / proficient / mastered | Khan | platform | NEW |
| 16 | Mastery dots per unit (✓ / ◐ / ○) | Khan | DSDS home | DSDS-54 |
| 17 | Adaptive up: 3 right in a row → harder variant | Prodigy | quiz / DSDS | NEW |
| 18 | Adaptive down: 2 misses → scaffolded variant | Prodigy | quiz / DSDS | NEW |
| 19 | Placement check (5 questions, skip known units) | Duolingo | platform | NEW |
| 20 | Effort points awarded for attempt, not only correctness | Khan | platform | NEW |
| 21 | Proficiency: student must operate the structure, not just pick | OpenDSA | DSDS sandbox | DSDS-21–30 |
| 22 | Prerequisite warning when a unit leans on an earlier one | Khan | DSDS / quiz | NEW |
| 23 | "Next best thing to learn" recommendation | Khan | hub | NEW |
| 24 | Confidence-weighted mastery (Sure + right counts more) | DSDS | DSDS | DSDS-18 ✓ in flight |
| 25 | Skill decay: mastered fades without practice | Anki | platform | NEW |
| 26 | Checkpoint quiz after two 5/5 runs instead of the full case | DSDS | DSDS | DSDS-75 |
| 27 | Speed rewarded only after accuracy is stable | Khan | quiz | NEW |
| 28 | Difficulty label per question (easy / medium / hard) | LeetCode | quiz | NEW |

## C. Feedback & explanation (29–42)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 29 | Inline ✓/✗ under the clicked option + one sentence | Kahoot/Duolingo | DSDS | DSDS-41 ✓ in flight |
| 30 | Always show "Best answer: C — why" | SWE Quiz / DSDS | both | DSDS-42 |
| 31 | Why-wrong note for each distractor | Duolingo | SWE Quiz | NEW |
| 32 | Hint ladder: nudge → clue → teaching note | Khan | DSDS | DSDS-58 |
| 33 | Worked solution after two misses | Khan | quiz / DSDS | NEW |
| 34 | Your answer vs best answer, side by side | DSDS | DSDS | DSDS-35 |
| 35 | Name the trap / misconception | DSDS | DSDS | DSDS-44 |
| 36 | "Explain it in your own words" after a miss | DSDS | DSDS | DSDS-69 |
| 37 | Confidence check before submitting (Sure / Not sure) | DSDS | DSDS | DSDS-18 |
| 38 | Calibration line ("you were sure, and wrong — that's the one to review") | DSDS | DSDS | DSDS-18/62 |
| 39 | Step-by-step replay of the student's own path | Kahoot | DSDS | DSDS-65 ✓ done |
| 40 | Neutral wording, never "wrong" | Khan | DSDS | DSDS-46 |
| 41 | "Remember this" one-liner saved to notes | Khan | DSDS | DSDS-49 |
| 42 | Report card: 2 rules + one next CTA | Khan/Duolingo | DSDS | DSDS-50, 55 |

## D. Practice, review & interleaving (43–56)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 43 | Spaced repetition queue (1 → 3 → 7 → 16 days) | Anki | DSDS | DSDS-62 ✓ in flight |
| 44 | Review badge with due count | Anki/Duolingo | DSDS home | DSDS-63 ✓ in flight (API) |
| 45 | Interleave reviews across units | Anki | review queue | NEW |
| 46 | Replay only the decisions you missed | DSDS | DSDS | DSDS-65 ✓ done |
| 47 | Unlimited practice mode (no score) | Khan | SWE Quiz | ✓ quiz has practice |
| 48 | Mistake notebook: wrong-only list | Duolingo | quiz + DSDS | NEW |
| 49 | Optional timed mode | Kahoot | quiz | NEW |
| 50 | "Second pass" mode: one shot, no hints | DSDS | DSDS | DSDS-69 |
| 51 | Immediate retry once ("try again") before revealing | Khan | quiz / DSDS | NEW |
| 52 | Random question from a past unit | LeetCode | hub | NEW |
| 53 | Bookmark / save a question for later | LeetCode | quiz | NEW |
| 54 | Endurance mode: how many correct in a row | Kahoot | quiz | NEW |
| 55 | Mixed final exam over all completed units | Khan | platform | NEW |
| 56 | Flip-card drill for definitional facts | Quizlet | quiz | NEW |

## E. Challenge, quests, competition-lite (57–70)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 57 | Timed quiz rounds with a countdown | Kahoot | quiz (opt-in) | NEW |
| 58 | Live class round / podium | Kahoot | deferred (class mode) | NEW |
| 59 | XP and levels | Duolingo | platform | NEW |
| 60 | Weekly quests ("finish 2 cases this week") | Duolingo | hub | NEW |
| 61 | Badges for milestones | ClassDojo | DSDS | DSDS-75/96 |
| 62 | Boss case at the end of a unit | Prodigy | DSDS | DSDS-98 |
| 63 | Puzzle of the week | LeetCode | quiz | NEW |
| 64 | Monthly contest | LeetCode | deferred | NEW |
| 65 | Personal bests (best score, fastest perfect run) | DSDS | DSDS | DSDS-53 |
| 66 | Percentile line ("better than 70% of today's attempts") | LeetCode | report | NEW |
| 67 | Opt-in class leaderboard | Kahoot | deferred (social) | NEW |
| 68 | Streak duel with a friend | Duolingo | deferred (social) | NEW |
| 69 | Unlockable avatar items | ClassDojo | DSDS | DSDS-79 |
| 70 | Completion badge / certificate per unit | Khan | DSDS | DSDS-80 |

## F. Progress, identity & story (71–82)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 71 | Avatar + display name | ClassDojo | platform | NEW |
| 72 | Optional grade / class label on the profile | ClassDojo | platform | NEW |
| 73 | Learning map with nodes (Mario world already exists on the hub) | Prodigy/Duolingo | hub | IMPROV hub (1–10) |
| 74 | Hub cards resume the last case | DSDS | hub | DSDS-59 |
| 75 | Cross-module XP bar | Duolingo | hub | NEW |
| 76 | Top "Continue where you left off" card | Duolingo | hub | DSDS-51 ✓ done |
| 77 | Unit completion card | DSDS | DSDS | DSDS-50 |
| 78 | Portfolio of solved cases | DSDS | DSDS | NEW |
| 79 | Share result card as an image | Duolingo | report | NEW |
| 80 | Skill tree per module | Khan | hub | NEW |
| 81 | Student-set weekly goal | Khan | platform | NEW |
| 82 | Teacher-set goal for the class | ClassDojo | deferred | NEW |

## G. Social & accountability (83–92) — outside DSDS scope, platform-level decisions

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 83 | Class code join | ClassDojo | platform | NEW (deferred) |
| 84 | Teacher dashboard (who finished, who is stuck) | ClassDojo/Khan | platform | NEW (deferred) |
| 85 | Assign a case to a class | Khan | platform | NEW (deferred) |
| 86 | Show best class answers side by side | Kahoot | platform | NEW (deferred) |
| 87 | Parent weekly summary | ClassDojo | platform | NEW (deferred) |
| 88 | Study group chat | — | — | rejected (scope) |
| 89 | Challenge link a friend can open | Duolingo | platform | NEW |
| 90 | Class heatmap of most-missed decisions | Kahoot | platform | NEW (deferred) |
| 91 | Teacher-pinned hint on a case | Khan | platform | NEW (deferred) |
| 92 | Anonymous class pulse ("most picked B") | Kahoot | platform | NEW (deferred) |

## H. Delight, onboarding & polish (93–100)

| # | Idea | Borrowed from | Lands here | Status |
|---|---|---|---|---|
| 93 | Sound effects + mute | Kahoot/Duolingo | hub | ✓ done (wave 1) |
| 94 | Confetti on a perfect case | Duolingo | DSDS | DSDS-77 |
| 95 | Mascot with 3 reactions | Duolingo | DSDS | DSDS-78 (reworked to read-aloud in v2) |
| 96 | 3-step first-run tour | Duolingo | platform | NEW |
| 97 | Streak celebration screen | Duolingo | hub | NEW |
| 98 | Loading skeletons | — | all pages | ✓ in flight (wave 2) |
| 99 | Empty states with playful copy | Duolingo | all pages | NEW |
| 100 | Printable summary / certificate | Khan/ClassDojo | report | NEW |

## Where this leaves the backlog

- **Already shipped or in the current swarm:** 29, 30 (partly), 39, 43, 44, 46, 47, 76, 93, 98; **in flight now:** 24, 29, 43, 44 (DSDS wave 1).
- **Covered by the DSDS core list** (do not duplicate): 9, 16, 21, 24, 26, 29, 30, 32, 34–37, 40–43, 46, 50, 62, 65, 69, 70, 74, 77, 94, 95.
- **Genuinely new and high-value for the next waves:** 1–5 (daily goal, streak, freeze, comeback, repair), 7 (warm-up), 8 (daily challenge), 17–18 (adaptive up/down), 25 (decay), 31 (why-wrong for quiz distractors), 33 (worked solution), 45 (interleaved review), 48 (mistake notebook), 51 (retry once), 59–60 (XP, quests), 96 (first-run tour), 99 (empty states).
- **Deliberately deferred (needs class/teacher model, outside the DSDS "keep it simple" decision):** all of G, 14, 58, 67, 68, 82.
