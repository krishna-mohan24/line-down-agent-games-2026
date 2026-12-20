# Judging · The Agent Games 2026

How the judges score each team, and what the slate and the demo must show so they can. Build for this from the
first hour: a criterion with no evidence in the deck or the demo scores low however good the code is.

## The rubric

Judges rate five categories from 1 to 5 stars: **1** Needs improvement · **2** Developing · **3** Good ·
**4** Very good · **5** Excellent.

| # | Category | The judges' question | Cues |
|---|----------|----------------------|------|
| 01 | **Business Case** | How practical, meaningful and applicable is the solution for a real-world enterprise problem? | Valuable. Relevant. Practical. |
| 02 | **Solution Approach** | How well did they approach solving the business case using their primary tracks? | Right approach. Effective track use. |
| 03 | **Architectural Approach** | How well did they approach solving the technical challenges in their primary tracks? | Sound design. Clear trade-offs. Reliable execution. |
| 04 | **Agentic UX** | How well did they design their conversational agent experience for end-user adoption? | Easy to use. Easy to trust. |
| 05 | **Overall Presentation** | How well were they able to articulate their challenge, approach, solution and demo in the given time? | Clear story. Clear demo. On time. |

**Primary technical tracks:** Knowledge & Context · Intelligence & Reasoning · Integration & Control ·
Experience & Interaction. **Use at least 2 of your assigned primary focus areas**; additional focus areas may be
included.

## What each category needs to see, and where

| Category | Evidence the judges need | Slides | Captured in |
|----------|--------------------------|--------|-------------|
| 01 Business Case | A named enterprise role with a real, recurring problem; its cost in numbers with a source; KPIs with today's baseline and a target; why it is practical to adopt (data exists, fits current systems, a person stays in control). | Problem, KPIs, Workflow | vision.md → Users and Their Pain, Success Measures |
| 02 Solution Approach | Why agents are the right tool here (not a form, a script or one prompt); each agent's job; **each built focus area doing real work** in the solution, not decorating it. | Team, Solution, Workflow | vision.md → Focus Areas; slate-brief §3 |
| 03 Architectural Approach | The deployed design on Google Cloud and the logical design; for each built focus area, the hard technical problem, how it was solved, the **trade-off** (chose X over Y, because Z) and **evidence it works reliably** (eval results, guardrail tests, failure handling, measured). | Architecture on Google Cloud, Logical Architecture, Challenges and Trade-offs | plan.md → Decisions; build-log → Decided, Problem → fix, Result |
| 04 Agentic UX | Where users meet the agent and how they start; how it keeps them oriented (streaming, progress, clear next step); how it earns trust (sources shown, says "not found", explains before it acts, a person approves costly actions, easy to correct or undo). Shown live, not only claimed. | Agentic UX, Demo | vision.md → Agentic UX; slate-brief §6 |
| 05 Overall Presentation | One story told in order: challenge → approach → solution → demo, with the same persona throughout; a demo that follows one scenario and lands on the moments the slides promised; finishing inside the strict 5-minute slot. | Whole deck, Demo | slate-brief §11 |

## Rules for the slate

These are enforced or checked by `slates/tools/slate.py check` where noted; the rest the AI applies when writing the deck
(see [slates/AGENTS.md](slates/AGENTS.md)).

1. **Ten required sections, in order** (`check` fails if one is missing): team and focus areas · business problem ·
   solution with AI agents · KPIs · changed workflow · agentic UX · architecture on Google Cloud · logical
   architecture · technical challenges and trade-offs · live demonstration.
2. **Show the tracks where the work is.** Each built focus area appears on the Solution slide as the focus of at least
   one agent and has a row on the Challenges and Trade-offs slide (`check` warns if not). Name the area out loud when
   you get to it: judges score "effective track use".
3. **Every number has a source.** Measured numbers say where they came from; anything else is a target or
   **Sample data**, said so in the notes. A made-up number presented as real costs credibility in every category.
4. **Trade-offs are explicit.** At least one per built focus area, in the form "chose X over Y because Z", taken from
   the plan's Decisions table and the build log.
5. **Reliability is evidence, not adjectives.** Prefer "12 of 14 eval cases pass (measured, `codebase/agents/evals/`)" to
   "robust". Show what happens when it fails: a guardrail block, a "not found", a retry.
6. **Agentic UX is shown, not told.** The UX slide names concrete trust and ease features, and the demo's
   watch-moments include at least one of them happening live.
7. **One persona, one scenario.** The person on the Problem slide is the persona on the Workflow slide and the user in
   the Demo.
8. **Demo safety.** A live URL and a backup recording (`check` warns if either is missing). Rehearse the demo path end
   to end on the deployed dev environment, not localhost.
9. **On time: the presentation is strictly 5 minutes, demo included.** Plan for 4:30 so a slow click does not cost
   you the ending. Every slide gets one spoken point; the detail stays on the slide and in the speaker notes, where
   judges can read it in the published slate. Budget:

   | Slides | Time | Ends by |
   |--------|------|---------|
   | Cover and team | 0:20 | 0:20 |
   | Business problem | 0:30 | 0:50 |
   | Solution with AI agents | 0:30 | 1:20 |
   | KPIs and changed workflow | 0:30 | 1:50 |
   | Agentic UX (the demo proves it) | 0:15 | 2:05 |
   | Architecture on Google Cloud and logical | 0:25 | 2:30 |
   | Challenges and trade-offs | 0:30 | 3:00 |
   | Live demo | 1:30 | 4:30 |
   | Buffer | 0:30 | 5:00 |

   For the demo: one scenario, at most three moments, everything preloaded (signed in, data seeded, tab open, prompts
   ready to paste, not typed). If the live app stalls for more than 10 seconds, switch to the backup recording.
   Rehearse the whole talk with a timer at least twice, demo included, and record the time in slate-brief §11.
10. **No drafts.** Every slide has `"draft": false` before judging (`check` warns on draft slides).
