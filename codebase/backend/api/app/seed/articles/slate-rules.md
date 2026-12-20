---
title: Rules for the slate and the 5-minute presentation
source_url: JUDGING.md
tags: slate, presentation, rules
---
# Rules for the slate and the 5-minute presentation

Every team presents with a slate: one HTML deck on Slate AI. `slates/tools/slate.py check` checks it.

## The ten rules

1. **Ten required sections, in order:** team and focus areas, business problem, solution with AI agents, KPIs,
   changed workflow, agentic UX, architecture on Google Cloud, logical architecture, technical challenges and
   trade-offs, live demonstration.
2. **Show the tracks where the work is.** Each built focus area appears on the Solution slide and has a row on the
   Challenges and Trade-offs slide.
3. **Every number has a source.** Measured numbers say where they came from. Anything else is labelled as a target or
   as sample data.
4. **Trade-offs are explicit.** Each built focus area has at least one, written as "chose X over Y because Z".
5. **Reliability is evidence, not adjectives.** For example, "12 of 14 eval cases pass (measured)".
6. **Agentic UX is shown, not told.**
7. **One persona, one scenario** from the problem slide through to the demo.
8. **Demo safety.** Have a live URL and a backup recording, and rehearse on the deployed dev environment.
9. **On time.** The slot is strictly 5 minutes, demo included; plan for 4:30. The live demo gets about 1:30, with at
   most three moments and everything preloaded. If the app stalls for more than 10 seconds, switch to the recording.
10. **No drafts.** Every slide has `"draft": false` before judging.
